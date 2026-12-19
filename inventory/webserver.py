"""Built-in web server: the whole application in a web browser.

Runs inside the desktop app (Server menu) or on its own:
    python AudioInventory.py --serve --port 8080

Clients open http://audioinventory.local:<port>/ (or the computer's IP address). The same
port also accepts https://, with a self-signed certificate, because browsers only allow
the camera (barcode scanning) on secure pages. Everything uses the same
database file as the desktop app; labels print on the printer(s) attached to
this computer, or download as PDF.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import socket
import sqlite3
import ssl
import tempfile
import threading
import traceback
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

from .webpage import PAGE
from . import appicon
from . import fonts
from . import mdns
from . import db as dbm
from . import labels as lab
from . import printing
from .db import InventoryDB, ASSET_COLUMNS, PEOPLE_COLUMNS, is_true, is_overdue, person_display

from . import COPYRIGHT, FOOTER, VERSION_TEXT
MAX_BODY = 64 * 1024 * 1024
READONLY_ASSET_FIELDS = {"ISCHECKEDOUT", "CUSTODIAN", "PERSONNELBARCODE", "CHECKOUTDATE", "DUEDATE",
                         "DATECREATED", "DATEUPDATED", "AUTOBARCODE", "CUSTODIAN_PERSONNEL_ID", "FIRSTNAME",
                         "LASTNAME"}
LIST_COLUMNS = ["ASSETID", "ASSETBARCODE", "ASSETNAME", "BRAND", "MODEL", "ASSETTYPE", "LOCATION", "STATUS",
                "CONDITION", "CUSTODIAN", "DUEDATE", "SERIALNUMBER", "ISCHECKEDOUT"]

PAGE_BYTES = PAGE.encode("utf-8")
_b64 = __import__("base64").b64decode
STATIC = {   # public files: the page's icons (no sign-in needed, so they show on the login screen too)
    "/favicon.png": (_b64(appicon.ICON_32), "image/png"),
    "/favicon.ico": (_b64(appicon.ICON_32), "image/png"),
    "/icon-256.png": (_b64(appicon.ICON_256), "image/png"),
    "/apple-touch-icon.png": (_b64(appicon.TOUCH_180), "image/png"),
    "/manifest.webmanifest": (json.dumps({
        "name": "Audio Inventory", "short_name": "Inventory", "start_url": "/", "display": "standalone",
        "background_color": "#f4f5f7", "theme_color": "#1f2a3d",
        "icons": [{"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
                  {"src": "/icon-256.png", "sizes": "256x256", "type": "image/png"}]}).encode(),
        "application/manifest+json"),
}
for _w in fonts.FILES:   # the app's typeface, Lexend, so browsers show the same text as the desktop app
    STATIC["/fonts/" + fonts.FILES[_w]] = (fonts.data(_w), "font/ttf")


def lan_addresses() -> list[str]:
    """IPv4 addresses other computers can reach this one on, most likely first (no traffic is sent).

    The address on the default route (the main network connection) comes first; VPN and virtual
    adapters (Hyper-V, WSL, VirtualBox) usually aren't on it. Self-assigned 169.254 addresses are
    left out, because they mean that adapter has no working network."""
    ips: list[str] = []
    for probe in ("8.8.8.8", "10.255.255.255", "192.168.255.255"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect((probe, 1))   # UDP connect only picks a route
                ips.append(s.getsockname()[0])
            finally:
                s.close()
        except OSError:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.append(info[4][0])
    except OSError:
        pass
    out = []
    for ip in ips:
        if not ip.startswith(("127.", "169.254.", "0.")) and ip not in out:
            out.append(ip)
    return out or ["127.0.0.1"]


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class _Server(ThreadingHTTPServer):
    """Plain HTTP and HTTPS on one port: a TLS connection starts with byte 0x16."""
    daemon_threads = True
    ssl_context: ssl.SSLContext | None = None

    def finish_request(self, request, client_address):
        request.settimeout(60)
        if self.ssl_context is not None:
            try:
                first = request.recv(1, socket.MSG_PEEK)
            except OSError:
                return
            if first == b"\x16":
                try:
                    tls = self.ssl_context.wrap_socket(request, server_side=True)
                except (ssl.SSLError, OSError):
                    return                       # e.g. the browser refused our certificate
                try:
                    self.RequestHandlerClass(tls, client_address, self)
                finally:
                    try:
                        tls.close()
                    except OSError:
                        pass
                return
        self.RequestHandlerClass(request, client_address, self)


class InventoryServer:
    def __init__(self, db_path: str, port: int = 8080, password: str = "", host: str = "0.0.0.0",
                 name: str = "audioinventory", https: bool = True, cert_dir: str | None = None):
        self.db_path = db_path
        self.port = int(port)
        self.password = password or ""
        self.host = host
        self.name = (name or "").strip().lower()
        self.https = https
        self.cert_dir = cert_dir
        self.https_error = ""
        self.responder: mdns.Responder | None = None
        self.lock = threading.RLock()
        self.db: InventoryDB | None = None
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.sessions: set[str] = set()
        self.writes = 0          # bumped on every change made through the web

    # lifecycle -----------------------------------------------------------
    def start(self):
        if self.httpd:
            return
        self.db = InventoryDB(self.db_path, threaded=True)
        handler = type("Handler", (RequestHandler,), {"app": self})
        try:
            self.httpd = _Server((self.host, self.port), handler)
        except OSError as e:
            self.db.close()
            self.db = None
            raise OSError(f"Port {self.port} cannot be used ({e.strerror or e}). "
                          f"Another program may be using it; try a different port.") from e
        if self.https:
            self.httpd.ssl_context = self._ssl_context()
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="web-server", daemon=True)
        self.thread.start()
        if self.name and mdns.valid_name(self.name):
            self.responder = mdns.Responder(self.name, lan_addresses)
            if not self.responder.start():
                pass                              # error kept in responder.error for the settings window

    def _ssl_context(self) -> ssl.SSLContext | None:
        from .selfcert import ensure_certificate
        try:
            if self.cert_dir is None:
                from .config import app_data_dir
                self.cert_dir = app_data_dir()
            names = [f"{self.name}.local"] if self.name else []
            names += [socket.gethostname().lower(), "localhost"]
            names = [n for n in dict.fromkeys(names) if n and all(c.isalnum() or c in "-." for c in n)]
            cert, key = ensure_certificate(self.cert_dir, names, lan_addresses() + ["127.0.0.1"])
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(cert, key)
            self.https_error = ""
            return ctx
        except Exception as e:                    # HTTPS is a bonus: plain HTTP keeps working
            self.https_error = f"HTTPS is off: {e}"
            return None

    def stop(self):
        if self.responder:
            self.responder.stop()
            self.responder = None
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        with self.lock:
            if self.db:
                self.db.close()
                self.db = None

    @property
    def running(self) -> bool:
        return self.httpd is not None

    def set_db_path(self, path: str):
        with self.lock:
            self.db_path = path
            if self.db:
                self.db.close()
                self.db = InventoryDB(path, threaded=True)
            self.writes += 1

    @property
    def https_on(self) -> bool:
        return bool(self.httpd and self.httpd.ssl_context)

    @property
    def name_working(self) -> bool:
        return bool(self.responder and self.responder.sock)

    def name_status(self) -> str:
        """One line for the settings window about the .local name."""
        if not self.name:
            return ""
        if not mdns.valid_name(self.name):
            return "The network name may only use letters, numbers and hyphens."
        r = self.responder
        if not r or not r.sock:
            return f"{self.name}.local is not available: {r.error if r else ''} Use the IP address instead."
        if r.conflict:
            return (f"Another device ({r.conflict}) also answers to {self.name}.local. "
                    "Choose a different network name.")
        return ""

    def url(self, host: str, secure: bool = False) -> str:
        scheme = "https" if secure else "http"
        default = 443 if secure else 80
        return f"{scheme}://{host}{'' if self.port == default else f':{self.port}'}/"

    def hosts(self) -> list[str]:
        return ([f"{self.name}.local"] if self.name_working else []) + lan_addresses()

    def urls(self) -> list[str]:
        return [self.url(h) for h in self.hosts()]

    def secure_url(self) -> str:
        return self.url(self.hosts()[0], secure=True) if self.https_on else ""

    def version(self) -> str:
        return f"{self.db.data_version()}.{self.writes}"


# ------------------------------------------------------------------ helpers

def asset_row(a: dict, where: dict) -> dict:
    out = {c: a.get(c, "") for c in LIST_COLUMNS}
    out["OUT"] = is_true(a.get("ISCHECKEDOUT"))
    out["OVERDUE"] = is_overdue(a)
    out["DUE"] = dbm.short_date(a["DUEDATE"]) if out["OUT"] else ""
    if not out["OUT"]:
        out["CUSTODIAN"] = ""
    out["FOLDER"] = where.get(a["ASSETID"], "")
    return out


def folder_param(v):
    if v in (None, "", "all"):
        return None
    if v == "unfiled":
        return "unfiled"
    try:
        return int(v)
    except ValueError:
        raise ApiError(400, "Bad folder")


def opt_int(v):
    if v in (None, "", "null"):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        raise ApiError(400, f"Expected a number, got {v!r}")


class RequestHandler(BaseHTTPRequestHandler):
    app: InventoryServer = None   # set per server
    server_version = "AudioInventory"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    # plumbing -------------------------------------------------------------
    def _send(self, status, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status=200, extra=None):
        self._send(status, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _file(self, data: bytes, filename: str, ctype: str):
        self._send(200, data, ctype, {"Content-Disposition":
                                      f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"})

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ApiError(413, "Upload too large")
        return self.rfile.read(n) if n else b""

    def _jbody(self) -> dict:
        raw = self._body()
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError(400, "Invalid JSON")

    def _session(self) -> str | None:
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c["ai_session"].value if "ai_session" in c else None

    def _authorised(self) -> bool:
        if not self.app.password:
            return True
        sid = self._session()
        return bool(sid) and any(hmac.compare_digest(sid, s) for s in list(self.app.sessions))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method):
        url = urlparse(self.path)
        path = url.path.rstrip("/") or "/"
        self.query = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        try:
            if method == "GET" and path in ("/", "/index.html"):
                return self._send(200, PAGE_BYTES, "text/html; charset=utf-8")
            if method == "GET" and path in STATIC:
                body, ctype = STATIC[path]
                return self._send(200, body, ctype, {"Cache-Control": "max-age=86400"})
            if not path.startswith("/api/"):
                raise ApiError(404, "Not found")
            # mutating requests must come from our own page (blocks cross-site form posts)
            if method != "GET":
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host", ""):
                    raise ApiError(403, "Cross-site request refused")
                if self.headers.get("X-Requested-With") != "AudioInventory":
                    raise ApiError(403, "Missing request header")
            if path == "/api/login" and method == "POST":
                return self.login()
            if path == "/api/session":
                return self._json({"auth": bool(self.app.password), "ok": self._authorised()})
            if not self._authorised():
                raise ApiError(401, "Please sign in")
            for m, pattern, fn in ROUTES:
                if m != method:
                    continue
                mt = re.fullmatch(pattern, path)
                if mt:
                    with self.app.lock:
                        if self.app.db is None:
                            raise ApiError(503, "Server is stopping")
                        try:
                            result = fn(self, *mt.groups())
                        except Exception:
                            try:
                                self.app.db.conn.rollback()
                            except sqlite3.Error:
                                pass
                            raise
                        if method != "GET":
                            self.app.writes += 1
                    if result is not None:
                        self._json(result)
                    return
            raise ApiError(404, "Not found")
        except ApiError as e:
            self._json({"error": str(e)}, e.status)
        except ValueError as e:
            self._json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            traceback.print_exc()
            self._json({"error": f"Server error: {e}"}, 500)

    @property
    def db(self) -> InventoryDB:
        return self.app.db

    # auth ------------------------------------------------------------------
    def login(self):
        body = self._jbody()
        if not self.app.password:
            return self._json({"ok": True})
        if not hmac.compare_digest(str(body.get("password", "")).encode(), self.app.password.encode()):
            raise ApiError(401, "Wrong password")
        sid = secrets.token_urlsafe(32)
        self.app.sessions.add(sid)
        self._json({"ok": True}, extra={"Set-Cookie": f"ai_session={sid}; HttpOnly; SameSite=Strict; Path=/"})

    # meta --------------------------------------------------------------------
    def meta(self):
        d = self.db
        return {
            "app": "Audio Inventory", "copyright": COPYRIGHT, "footer": FOOTER, "app_version": VERSION_TEXT,
            "https": self.app.https_on,
            "version": self.app.version(),
            "lookups": {k: d.lookup_names(k) for k in dbm.LOOKUPS},
            "folders": [dict(f, path=p) for f in d.folders() for p in [d.folder_path(f["id"])]],
            "folder_counts": {k: {str(fid): n for fid, n in d.folder_counts(k).items()} for k in ("asset", "person")},
            "asset_count": d.asset_count(),
            "people_count": len(d.all_people()),
            "next_barcode": d.next_barcode(),
            "label_settings": lab.LabelSettings.from_dict(d.get_meta("label_settings", {})).to_dict(),
            "label_printer": d.get_meta("label_printer", {}) or {},
            "tape_heights": lab.TAPE_PRINT_HEIGHT,
            "columns": ASSET_COLUMNS,
            "database": os.path.basename(self.app.db_path),
        }

    def version(self):
        return {"version": self.app.version()}

    # assets -----------------------------------------------------------------
    def assets(self):
        q = self.query
        rows = self.db.search_assets(q.get("q", ""), q.get("type", ""), q.get("location", ""),
                                     q.get("status", ""), q.get("custody", ""), folder=folder_param(q.get("folder")))
        where = self.db.folder_map("asset")
        return {"rows": [asset_row(a, where) for a in rows], "total": self.db.asset_count()}

    def asset_get(self, aid):
        a = self.db.get_asset(int(aid))
        if not a:
            raise ApiError(404, "Asset not found")
        a["folder_id"] = self.db.folder_of("asset", a["ASSETID"])
        a["history"] = [h for h in self.db.history() if h["ASSETID"] == a["ASSETID"]][:50]
        return a

    def _save_asset(self, aid=None):
        body = self._jbody()
        rec = {k: v for k, v in (body.get("record") or {}).items()
               if k in ASSET_COLUMNS and k not in READONLY_ASSET_FIELDS}
        if not str(rec.get("ASSETNAME", "")).strip():
            raise ApiError(400, "Please enter an item name.")
        if aid:
            if not self.db.get_asset(int(aid)):
                raise ApiError(404, "Asset not found")
            rec["ASSETID"] = int(aid)
        else:
            rec.pop("ASSETID", None)
            if rec.get("ASSETBARCODE", "").strip() in ("", self.db.next_barcode()):
                rec["AUTOBARCODE"] = "Yes"
        rec["DATEUPDATED"] = dbm.now_str()
        new_id = self.db.save_asset(rec, commit=False)
        self.db.set_folder("asset", [new_id], opt_int(body.get("folder_id")), commit=False)
        self.db.conn.commit()
        return {"id": new_id}

    def asset_create(self):
        return self._save_asset()

    def asset_update(self, aid):
        return self._save_asset(aid)

    def assets_delete(self):
        ids = [int(i) for i in self._jbody().get("ids", [])]
        self.db.delete_assets(ids)
        return {"deleted": len(ids)}

    def assets_bulk(self):
        b = self._jbody()
        field = b.get("field", "")
        if field in READONLY_ASSET_FIELDS:
            raise ApiError(400, "That field cannot be bulk edited")
        ids = [int(i) for i in b.get("ids", [])]
        self.db.bulk_update(ids, field, str(b.get("value", "")))
        return {"updated": len(ids)}

    def set_folder(self, kind):
        b = self._jbody()
        ids = [int(i) for i in b.get("ids", [])]
        self.db.set_folder(kind, ids, opt_int(b.get("folder_id")))
        return {"moved": len(ids)}

    def find_asset(self):
        a = self.db.find_asset_by_barcode(self.query.get("code", ""))
        if not a:
            raise ApiError(404, f"No asset with number {self.query.get('code', '')}")
        return asset_row(a, self.db.folder_map("asset"))

    # people -----------------------------------------------------------------
    def people(self):
        q = (self.query.get("q") or "").lower().strip()
        where = self.db.folder_map("person")
        out = []
        for p in self.db.all_people(folder_param(self.query.get("folder"))):
            name = person_display(p["FIRSTNAME"], p["LASTNAME"])
            if q and q not in f"{name} {p['PERSONNELBARCODE']} {p['EMAIL']} {p['DEPARTMENT']}".lower():
                continue
            out.append(dict(p, NAME=name, FOLDER=where.get(p["PERSONNEL_ID"], "")))
        return {"rows": out}

    def person_get(self, pid):
        p = self.db.get_person(int(pid))
        if not p:
            raise ApiError(404, "Person not found")
        p["NAME"] = person_display(p["FIRSTNAME"], p["LASTNAME"])
        p["folder_id"] = self.db.folder_of("person", p["PERSONNEL_ID"])
        where = self.db.folder_map("asset")
        p["items"] = [asset_row(a, where) for a in self.db.assets_held_by(p["PERSONNEL_ID"])]
        return p

    def _save_person(self, pid=None):
        body = self._jbody()
        rec = {k: v for k, v in (body.get("record") or {}).items() if k in PEOPLE_COLUMNS}
        if pid:
            if not self.db.get_person(int(pid)):
                raise ApiError(404, "Person not found")
            rec["PERSONNEL_ID"] = int(pid)
        else:
            rec.pop("PERSONNEL_ID", None)
        new_id = self.db.save_person(rec, commit=False)
        self.db.set_folder("person", [new_id], opt_int(body.get("folder_id")), commit=False)
        self.db.conn.commit()
        return {"id": new_id}

    def person_create(self):
        return self._save_person()

    def person_update(self, pid):
        return self._save_person(pid)

    def people_delete(self):
        ids = [int(i) for i in self._jbody().get("ids", [])]
        for i in ids:
            self.db.delete_person(i)
        return {"deleted": len(ids)}

    def find_person(self):
        p = self.db.find_person(self.query.get("q", ""))
        if not p:
            raise ApiError(404, "No person found")
        return dict(p, NAME=person_display(p["FIRSTNAME"], p["LASTNAME"]))

    # check out / in -----------------------------------------------------------
    def checkout(self):
        b = self._jbody()
        ids = [int(i) for i in b.get("ids", [])]
        pid = opt_int(b.get("person_id"))
        if not ids:
            raise ApiError(400, "No assets to check out")
        if not pid:
            raise ApiError(400, "Choose a person")
        try:
            for i in ids:
                self.db.check_out(i, pid, b.get("due", ""), b.get("notes", ""), commit=False)
            self.db.conn.commit()
        except ValueError:
            self.db.conn.rollback()
            raise
        p = self.db.get_person(pid)
        return {"count": len(ids), "person": person_display(p["FIRSTNAME"], p["LASTNAME"])}

    def checkin(self):
        b = self._jbody()
        ids = [int(i) for i in b.get("ids", [])]
        done, skipped, returned = 0, 0, []
        for i in ids:
            a = self.db.get_asset(i)
            if a and is_true(a["ISCHECKEDOUT"]):
                self.db.check_in(i, b.get("notes", ""), commit=False)
                returned.append({"ASSETBARCODE": a["ASSETBARCODE"], "ASSETNAME": a["ASSETNAME"],
                                 "CUSTODIAN": a["CUSTODIAN"]})
                done += 1
            else:
                skipped += 1
        self.db.conn.commit()
        return {"count": done, "skipped": skipped, "returned": returned}

    def history(self):
        rows = self.db.history(self.query.get("open") == "1", self.query.get("q", ""))
        for r in rows:
            r["DUE"] = dbm.short_date(r["DUEDATE"])
        return {"rows": rows}

    # folders --------------------------------------------------------------------
    def folder_create(self):
        b = self._jbody()
        kind = b.get("kind") or None
        if kind not in (None, "asset", "person"):
            raise ApiError(400, "kind must be 'asset' or 'person'")
        return {"id": self.db.create_folder(b.get("name", ""), opt_int(b.get("parent_id")), kind=kind)}

    def folder_update(self, fid):
        b = self._jbody()
        if "name" in b:
            self.db.rename_folder(int(fid), b["name"])
        if "parent_id" in b:
            self.db.move_folder(int(fid), opt_int(b["parent_id"]))
        return {"ok": True}

    def folder_delete(self, fid):
        self.db.delete_folder(int(fid))
        return {"ok": True}

    def folder_summary(self, fid):
        f = self.db.get_folder(int(fid))
        if not f:
            raise ApiError(404, "Folder not found.")
        return {"path": self.db.folder_path(int(fid)), "kind": f["kind"],
                "subfolders": len(self.db.folder_descendants(int(fid))) - 1,
                "assets": len(self.db.search_assets(folder=int(fid))),
                "people": len(self.db.all_people(int(fid)))}

    # lookups -------------------------------------------------------------------
    def lookup_add(self, kind):
        self._kind(kind)
        self.db.lookup_id(kind, self._jbody().get("name", ""))
        self.db.conn.commit()
        return {"ok": True}

    def lookup_rename(self, kind):
        self._kind(kind)
        b = self._jbody()
        self.db.rename_lookup(kind, b.get("old", ""), b.get("new", ""))
        return {"ok": True}

    def lookup_delete(self, kind):
        self._kind(kind)
        self.db.delete_lookup(kind, self._jbody().get("name", ""))
        return {"ok": True}

    def _kind(self, kind):
        if kind not in dbm.LOOKUPS:
            raise ApiError(404, "Unknown list")

    # labels -----------------------------------------------------------------------
    def _label_items(self, b) -> list:
        ids = [int(i) for i in b.get("ids", [])]
        items = []
        if b.get("kind") == "person":
            for i in ids:
                p = self.db.get_person(i)
                if p:
                    items.append((p["PERSONNELBARCODE"], person_display(p["FIRSTNAME"], p["LASTNAME"])))
        else:
            for i in ids:
                a = self.db.get_asset(i)
                if a:
                    items.append((a["ASSETBARCODE"], a["ASSETNAME"]))
            items.sort()
        if not items:
            raise ApiError(400, "Nothing to print")
        return items

    @staticmethod
    def _settings(b) -> lab.LabelSettings:
        s = lab.LabelSettings.from_dict(b.get("settings") or {})
        s.module_mm = min(max(s.module_mm, 0.1), 1.0)
        s.print_height_mm = min(max(s.print_height_mm, 2.0), s.tape_mm)
        s.name_pt = min(max(s.name_pt, 4), 40)
        s.number_pt = min(max(s.number_pt, 4), 40)
        return s

    def labels_preview(self):
        b = self._jbody()
        s = self._settings(b)
        out = []
        for num, name in self._label_items(b):
            L = lab.build_label(num, name, s)
            out.append({"width": L.width_mm, "height": L.height_mm, "rects": L.rects, "texts": L.texts,
                        "number": num, "name": name})
        return {"labels": out, "print_height": s.print_height_mm}

    def labels_pdf(self):
        b = self._jbody()
        s = self._settings(b)
        self.db.set_meta("label_settings", s.to_dict())
        data = lab.labels_to_pdf([lab.build_label(n, nm, s) for n, nm in self._label_items(b)])
        self._file(data, f"{b.get('kind') or 'asset'}-labels.pdf", "application/pdf")

    def labels_print(self):
        b = self._jbody()
        s = self._settings(b)
        name = b.get("printer") or ""
        if not name:
            raise ApiError(400, "Choose a printer")
        self.db.set_meta("label_settings", s.to_dict())
        self.db.set_meta("label_printer", {"printer": name, "media": b.get("media") or None,
                                           "flip": bool(b.get("flip"))})
        items = [lab.build_label(n, nm, s) for n, nm in self._label_items(b)]
        try:
            msg = printing.print_labels(name, b.get("media") or None, items, s, flip=bool(b.get("flip")),
                                        title=f"{len(items)} label(s)")
        except Exception as e:
            raise ApiError(500, f"Printing failed: {e}")
        return {"message": msg}

    def printers(self):
        names, default = printing.list_printers()
        return {"printers": names, "default": default}

    def printer_media(self):
        name = self.query.get("name", "")
        tape = float(self.query.get("tape") or 12)
        try:
            info = printing.printer_info(name)
        except Exception as e:
            return {"media": [], "custom": False, "note": f"Could not read the driver's sizes: {e}"}
        match = printing.pick_media(info.media, tape)
        if info.custom:
            note = f"The driver takes custom sizes: each label is sent as {tape:g} mm tape at its exact length."
        elif match:
            note = f"Automatic will use the driver's “{match.label}” size for {tape:g} mm tape."
        else:
            note = (f"⚠ The driver lists no size for {tape:g} mm tape. Is this the P-Touch printer? "
                    f"Choose the tape size by hand if it has a different name.")
        return {"media": [{"key": m.key, "label": m.label} for m in info.media], "custom": info.custom,
                "note": note}

    def printer_details(self):
        q = self.query
        return {"text": printing.diagnostics(q.get("name", ""), float(q.get("tape") or 12),
                                             float(q.get("length") or 60), q.get("media") or None)}

    # CSV / backup ----------------------------------------------------------------
    def _csv_name(self, base):
        return f"{base}-{datetime.now():%Y-%m-%d}.csv"

    def _export(self, fn, base):
        fd, path = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            fn(path)
            with open(path, "rb") as f:
                data = f.read()
        finally:
            os.remove(path)
        self._file(data, self._csv_name(base), "text/csv; charset=utf-8")

    def export_assets(self):
        q = self.query
        folder_col = q.get("folder_col", "1") == "1"
        rows = None
        if q.get("filtered") == "1":
            rows = self.db.search_assets(q.get("q", ""), q.get("type", ""), q.get("location", ""),
                                         q.get("status", ""), q.get("custody", ""), folder=folder_param(q.get("folder")))
        self._export(lambda p: self.db.export_assets_csv(p, rows, include_folder=folder_col), "Assets")

    def export_people(self):
        folder_col = self.query.get("folder_col", "1") == "1"
        self._export(lambda p: self.db.export_people_csv(p, folder_col), "People")

    def export_history(self):
        self._export(self.db.export_history_csv, "CheckoutHistory")

    def _import(self, fn):
        data = self._body()
        if not data:
            raise ApiError(400, "Empty file")
        fd, path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            return fn(path)
        finally:
            os.remove(path)

    def import_assets(self):
        replace = self.query.get("mode") == "replace"
        return self._import(lambda p: self.db.import_assets_csv(p, replace=replace))

    def import_people(self):
        return self._import(self.db.import_people_csv)

    def backup(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            dst = sqlite3.connect(path)
            with dst:
                self.db.conn.backup(dst)
            dst.close()
            with open(path, "rb") as f:
                data = f.read()
        finally:
            os.remove(path)
        self._file(data, f"inventory-backup-{datetime.now():%Y-%m-%d}.db", "application/octet-stream")


H = RequestHandler
ROUTES = [
    ("GET", r"/api/meta", H.meta),
    ("GET", r"/api/version", H.version),
    ("GET", r"/api/assets", H.assets),
    ("GET", r"/api/assets/(\d+)", H.asset_get),
    ("POST", r"/api/assets", H.asset_create),
    ("PUT", r"/api/assets/(\d+)", H.asset_update),
    ("POST", r"/api/assets/delete", H.assets_delete),
    ("POST", r"/api/assets/bulk", H.assets_bulk),
    ("POST", r"/api/(asset|person)/folder", H.set_folder),
    ("GET", r"/api/find_asset", H.find_asset),
    ("GET", r"/api/people", H.people),
    ("GET", r"/api/people/(\d+)", H.person_get),
    ("POST", r"/api/people", H.person_create),
    ("PUT", r"/api/people/(\d+)", H.person_update),
    ("POST", r"/api/people/delete", H.people_delete),
    ("GET", r"/api/find_person", H.find_person),
    ("POST", r"/api/checkout", H.checkout),
    ("POST", r"/api/checkin", H.checkin),
    ("GET", r"/api/history", H.history),
    ("POST", r"/api/folders", H.folder_create),
    ("PUT", r"/api/folders/(\d+)", H.folder_update),
    ("DELETE", r"/api/folders/(\d+)", H.folder_delete),
    ("GET", r"/api/folders/(\d+)", H.folder_summary),
    ("POST", r"/api/lookups/(\w+)", H.lookup_add),
    ("PUT", r"/api/lookups/(\w+)", H.lookup_rename),
    ("DELETE", r"/api/lookups/(\w+)", H.lookup_delete),
    ("POST", r"/api/labels/preview", H.labels_preview),
    ("POST", r"/api/labels/pdf", H.labels_pdf),
    ("POST", r"/api/labels/print", H.labels_print),
    ("GET", r"/api/printers", H.printers),
    ("GET", r"/api/printer_media", H.printer_media),
    ("GET", r"/api/printer_details", H.printer_details),
    ("GET", r"/api/export/assets", H.export_assets),
    ("GET", r"/api/export/people", H.export_people),
    ("GET", r"/api/export/history", H.export_history),
    ("POST", r"/api/import/assets", H.import_assets),
    ("POST", r"/api/import/people", H.import_people),
    ("GET", r"/api/backup", H.backup),
]


def serve_forever(db_path: str, port: int, password: str = "", name: str = "audioinventory",
                  https: bool = True):
    """Headless mode: python AudioInventory.py --serve"""
    srv = InventoryServer(db_path, port, password, name=name, https=https)
    srv.start()
    print(f"Audio Inventory web server — {VERSION_TEXT} — database: {db_path}")
    for u in srv.urls():
        print(f"  Open {u} in a web browser")
    if srv.name_status():
        print("  " + srv.name_status())
    if srv.https_on:
        print(f"  For camera barcode scanning use {srv.secure_url()}")
    elif srv.https_error:
        print("  " + srv.https_error)
    if password:
        print("  A password is required to sign in.")
    print("Press Ctrl+C to stop.")
    try:
        srv.thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop()
