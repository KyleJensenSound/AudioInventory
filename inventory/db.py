"""SQLite storage for assets, people, lookup lists and checkout history."""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from datetime import datetime, date, timedelta

# Column layout of the asset CSV (kept identical so exports round-trip).
ASSET_COLUMNS = [
    "ASSETID", "PARENTASSET_ID", "ASSETGROUP_ID", "LOCATION_ID", "VENDOR_ID",
    "OWNER_PERSONNELGROUP_ID", "OWNER_PERSONNEL_ID", "SERVICEAGREEMENT_ID",
    "CUSTODIAN_PERSONNEL_ID", "STATUS_ID", "ASSETBARCODE", "SERIALNUMBER", "MODEL",
    "DEPARTMENT_ID", "CONDITION_ID", "SCRAPVALUE", "CURRENTVALUE", "PURCHASEPRICE",
    "ACCOUNTCODE", "PURCHASEORDERNUMBER", "ISCHECKEDOUT", "ASSETNAME", "BRAND",
    "MANUFACTURER", "AUTOBARCODE", "FIRSTNAME", "LASTNAME", "PERSONNELBARCODE",
    "ASSETTYPE", "LOCATION", "VENDOR", "STATUS", "CONDITION", "CUSTODIAN",
    "INCLUDEINAUDIT", "DEPRECIATIONMETHOD", "RECOVERYPERIOD", "DATECREATED",
    "NEXTSERVICEDUEDATE", "LASTAUDITDATE", "DATEWARRANTYEXPIRES", "DATEAUDITED",
    "DATEUPDATED", "CHECKOUTDATE", "DUEDATE", "DATEINSERVICE", "DATEPURCHASED", "NOTES",
]

PEOPLE_COLUMNS = ["PERSONNEL_ID", "FIRSTNAME", "LASTNAME", "PERSONNELBARCODE",
                  "EMAIL", "PHONE", "DEPARTMENT", "NOTES"]

HISTORY_COLUMNS = ["ASSETBARCODE", "ASSETNAME", "PERSONNELBARCODE", "CUSTODIAN",
                   "CHECKOUTDATE", "DUEDATE", "CHECKINDATE", "NOTES"]

# lookup kind -> (id column, name column)
LOOKUPS = {
    "type": ("ASSETGROUP_ID", "ASSETTYPE"),
    "location": ("LOCATION_ID", "LOCATION"),
    "status": ("STATUS_ID", "STATUS"),
    "condition": ("CONDITION_ID", "CONDITION"),
    "vendor": ("VENDOR_ID", "VENDOR"),
}
LOOKUP_BY_NAME_COL = {name: kind for kind, (_, name) in LOOKUPS.items()}

CUSTODY_COLUMNS = ["CUSTODIAN_PERSONNEL_ID", "FIRSTNAME", "LASTNAME", "PERSONNELBARCODE", "CUSTODIAN"]

DEFAULT_STATUSES = ["In Use", "In Storage", "Loaned Out", "Out For Repair"]
DEFAULT_CONDITIONS = ["New", "Good", "Fair", "Poor"]


# ------------------------------------------------------------------ dates

def fmt_datetime(dt: datetime) -> str:
    """Format like the source data: 6/6/2022 10:20:41 AM"""
    hour = dt.hour % 12 or 12
    return f"{dt.month}/{dt.day}/{dt.year} {hour}:{dt.minute:02d}:{dt.second:02d} {'AM' if dt.hour < 12 else 'PM'}"


def now_str() -> str:
    return fmt_datetime(datetime.now().replace(microsecond=0))


_DATE_FORMATS = ["%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M",
                 "%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M",
                 "%Y-%m-%d", "%d-%b-%Y", "%b %d %Y", "%B %d %Y"]


def parse_date(text: str):
    """Parse many common date spellings. Returns datetime or None."""
    text = (text or "").strip().replace(",", "")
    if not text:
        return None
    low = text.lower()
    if low == "today":
        return datetime.combine(date.today(), datetime.min.time())
    m = re.fullmatch(r"\+(\d+)\s*d?", low)
    if m:
        return datetime.combine(date.today() + timedelta(days=int(m.group(1))), datetime.min.time())
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(text, f)
        except ValueError:
            continue
    return None


def short_date(text: str) -> str:
    d = parse_date(text)
    return f"{d.month}/{d.day}/{d.year}" if d else (text or "")


def is_true(v) -> bool:
    return str(v).strip().lower() in ("true", "yes", "1", "y", "t")


def person_display(first: str, last: str) -> str:
    first, last = (first or "").strip(), (last or "").strip()
    if first and last:
        return f"{last}, {first}"
    return first or last


# ------------------------------------------------------------------ database

def _check_kind(kind: str) -> str:
    if kind not in ("asset", "person"):
        raise ValueError("kind must be 'asset' or 'person'")
    return kind


def _kind_noun(kind: str) -> str:
    return "assets" if kind == "asset" else "people"


class InventoryDB:
    def __init__(self, path: str, threaded: bool = False):
        """threaded=True lets the web server use this connection from its worker threads
        (it serialises access with its own lock)."""
        self.path = path
        # timeout: wait for the other connection (desktop app / web server) instead of failing
        self.conn = sqlite3.connect(path, timeout=10, check_same_thread=not threaded)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create()

    def data_version(self) -> int:
        """Changes whenever ANOTHER connection commits (used to auto-refresh)."""
        return self.conn.execute("PRAGMA data_version").fetchone()[0]

    def close(self):
        self.conn.close()

    # schema --------------------------------------------------------------
    def _create(self):
        cols = ",\n".join(f'"{c}" TEXT NOT NULL DEFAULT \'\'' for c in ASSET_COLUMNS[1:])
        c = self.conn
        c.executescript(f"""
        CREATE TABLE IF NOT EXISTS assets (
            "ASSETID" INTEGER PRIMARY KEY,
            {cols}
        );
        CREATE INDEX IF NOT EXISTS ix_assets_barcode ON assets(ASSETBARCODE);
        CREATE TABLE IF NOT EXISTS people (
            PERSONNEL_ID INTEGER PRIMARY KEY,
            FIRSTNAME TEXT NOT NULL DEFAULT '',
            LASTNAME TEXT NOT NULL DEFAULT '',
            PERSONNELBARCODE TEXT NOT NULL DEFAULT '',
            EMAIL TEXT NOT NULL DEFAULT '',
            PHONE TEXT NOT NULL DEFAULT '',
            DEPARTMENT TEXT NOT NULL DEFAULT '',
            NOTES TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS lookups (
            kind TEXT NOT NULL, id INTEGER NOT NULL, name TEXT NOT NULL,
            PRIMARY KEY (kind, id)
        );
        CREATE TABLE IF NOT EXISTS checkouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ASSETID INTEGER NOT NULL,
            PERSONNEL_ID INTEGER,
            CUSTODIAN TEXT NOT NULL DEFAULT '',
            CHECKOUTDATE TEXT NOT NULL DEFAULT '',
            DUEDATE TEXT NOT NULL DEFAULT '',
            CHECKINDATE TEXT NOT NULL DEFAULT '',
            NOTES TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS ix_checkouts_asset ON checkouts(ASSETID);
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            parent_id INTEGER REFERENCES folders(id),
            kind TEXT NOT NULL DEFAULT 'asset'   -- 'asset' or 'person': which tab the folder belongs to
        );
        CREATE TABLE IF NOT EXISTS folder_items (
            kind TEXT NOT NULL,            -- 'asset' or 'person'
            item_id INTEGER NOT NULL,
            folder_id INTEGER NOT NULL REFERENCES folders(id),
            PRIMARY KEY (kind, item_id)
        );
        CREATE INDEX IF NOT EXISTS ix_folder_items_folder ON folder_items(folder_id);
        """)
        if "kind" not in [r[1] for r in self.conn.execute("PRAGMA table_info(folders)")]:
            self.conn.execute("ALTER TABLE folders ADD COLUMN kind TEXT NOT NULL DEFAULT 'asset'")
            self._split_folders_by_kind()
        if not self.conn.execute("SELECT 1 FROM lookups WHERE kind='status' LIMIT 1").fetchone():
            for n in DEFAULT_STATUSES:
                self.lookup_id("status", n)
        if not self.conn.execute("SELECT 1 FROM lookups WHERE kind='condition' LIMIT 1").fetchone():
            for n in DEFAULT_CONDITIONS:
                self.lookup_id("condition", n)
        self.conn.commit()

    # meta ----------------------------------------------------------------
    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if not r:
            return default
        try:
            return json.loads(r[0])
        except ValueError:
            return default

    def set_meta(self, key, value):
        self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, json.dumps(value)))
        self.conn.commit()

    # lookups -------------------------------------------------------------
    def lookup_names(self, kind: str) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT name FROM lookups WHERE kind=? ORDER BY name COLLATE NOCASE", (kind,))]

    def lookup_id(self, kind: str, name: str, wanted_id=None) -> str:
        """Return the id for name, creating the entry if needed."""
        name = (name or "").strip()
        if not name:
            return ""
        r = self.conn.execute("SELECT id FROM lookups WHERE kind=? AND name=? COLLATE NOCASE",
                              (kind, name)).fetchone()
        if r:
            old = r[0]
            # An imported file may carry its own id for this name; adopt it when free.
            if wanted_id not in (None, "") and str(wanted_id).isdigit() and int(wanted_id) != old:
                wid = int(wanted_id)
                if not self.conn.execute("SELECT 1 FROM lookups WHERE kind=? AND id=?", (kind, wid)).fetchone():
                    idcol = LOOKUPS[kind][0]
                    self.conn.execute("UPDATE lookups SET id=? WHERE kind=? AND id=?", (wid, kind, old))
                    self.conn.execute(f'UPDATE assets SET "{idcol}"=? WHERE "{idcol}"=?', (str(wid), str(old)))
                    return str(wid)
            return str(old)
        if wanted_id not in (None, ""):
            try:
                wid = int(wanted_id)
                if not self.conn.execute("SELECT 1 FROM lookups WHERE kind=? AND id=?", (kind, wid)).fetchone():
                    self.conn.execute("INSERT INTO lookups(kind, id, name) VALUES (?,?,?)", (kind, wid, name))
                    return str(wid)
            except ValueError:
                pass
        nid = self.conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM lookups WHERE kind=?", (kind,)).fetchone()[0]
        if kind in ("type", "location") and nid < 101:
            nid = 101
        self.conn.execute("INSERT INTO lookups(kind, id, name) VALUES (?,?,?)", (kind, nid, name))
        return str(nid)

    def _apply_lookups(self, rec: dict):
        for kind, (idcol, namecol) in LOOKUPS.items():
            if namecol in rec:
                rec[idcol] = self.lookup_id(kind, rec[namecol], rec.get(idcol))

    def rename_lookup(self, kind: str, old: str, new: str):
        idcol, namecol = LOOKUPS[kind]
        new = new.strip()
        if not new:
            raise ValueError("Name cannot be empty")
        if self.conn.execute("SELECT 1 FROM lookups WHERE kind=? AND name=? COLLATE NOCASE AND name<>?",
                             (kind, new, old)).fetchone():
            raise ValueError(f'"{new}" already exists')
        self.conn.execute("UPDATE lookups SET name=? WHERE kind=? AND name=?", (new, kind, old))
        self.conn.execute(f'UPDATE assets SET "{namecol}"=? WHERE "{namecol}"=?', (new, old))
        self.conn.commit()

    def delete_lookup(self, kind: str, name: str) -> int:
        idcol, namecol = LOOKUPS[kind]
        used = self.conn.execute(f'SELECT COUNT(*) FROM assets WHERE "{namecol}"=?', (name,)).fetchone()[0]
        if used:
            raise ValueError(f'"{name}" is used by {used} asset(s); rename it or reassign them first.')
        self.conn.execute("DELETE FROM lookups WHERE kind=? AND name=?", (kind, name))
        self.conn.commit()
        return 0

    # folders -------------------------------------------------------------
    # Two separate folder trees: asset folders (kind 'asset', shown on the Assets tab)
    # and people folders (kind 'person', shown on the People tab). Folders can be nested;
    # a subfolder is always the same kind as its parent. Every asset / person sits in at
    # most one folder of its own kind.
    def folders(self, kind: str | None = None) -> list[dict]:
        if kind:
            _check_kind(kind)
            return [dict(r) for r in self.conn.execute(
                "SELECT id, name, parent_id, kind FROM folders WHERE kind=? ORDER BY name COLLATE NOCASE", (kind,))]
        return [dict(r) for r in self.conn.execute(
            "SELECT id, name, parent_id, kind FROM folders ORDER BY name COLLATE NOCASE")]

    def get_folder(self, fid) -> dict | None:
        r = self.conn.execute("SELECT id, name, parent_id, kind FROM folders WHERE id=?", (fid,)).fetchone()
        return dict(r) if r else None

    def _check_folder_name(self, name: str, parent_id, kind: str, exclude_id=None) -> str:
        name = " ".join((name or "").replace("/", "-").split())
        if not name:
            raise ValueError("Folder name cannot be empty.")
        r = self.conn.execute("SELECT id FROM folders WHERE name=? COLLATE NOCASE AND parent_id IS ? AND kind=?",
                              (name, parent_id, kind)).fetchone()
        if r and r[0] != exclude_id:
            raise ValueError(f'A folder named "{name}" already exists there.')
        return name

    def create_folder(self, name: str, parent_id=None, kind: str | None = None, commit=True) -> int:
        """New folder. A subfolder takes its parent's kind; a top-level folder is 'asset' unless kind says."""
        parent_id = int(parent_id) if parent_id else None
        if parent_id:
            parent = self.get_folder(parent_id)
            if not parent:
                raise ValueError("Parent folder not found.")
            if kind and kind != parent["kind"]:
                raise ValueError(f"That folder is for {_kind_noun(parent['kind'])}, not {_kind_noun(kind)}.")
            kind = parent["kind"]
        kind = _check_kind(kind or "asset")
        name = self._check_folder_name(name, parent_id, kind)
        cur = self.conn.execute("INSERT INTO folders(name, parent_id, kind) VALUES (?, ?, ?)", (name, parent_id, kind))
        if commit:
            self.conn.commit()
        return cur.lastrowid

    def rename_folder(self, fid, name: str):
        f = self.get_folder(fid)
        if not f:
            raise ValueError("Folder not found.")
        name = self._check_folder_name(name, f["parent_id"], f["kind"], exclude_id=f["id"])
        self.conn.execute("UPDATE folders SET name=? WHERE id=?", (name, f["id"]))
        self.conn.commit()

    def folder_descendants(self, fid) -> list[int]:
        """fid plus every folder nested inside it."""
        out, todo = [], [int(fid)]
        children: dict = {}
        for f in self.folders():
            children.setdefault(f["parent_id"], []).append(f["id"])
        while todo:
            cur = todo.pop()
            out.append(cur)
            todo.extend(children.get(cur, []))
        return out

    def move_folder(self, fid, new_parent_id):
        f = self.get_folder(fid)
        if not f:
            raise ValueError("Folder not found.")
        new_parent_id = int(new_parent_id) if new_parent_id else None
        if new_parent_id:
            parent = self.get_folder(new_parent_id)
            if not parent:
                raise ValueError("Folder not found.")
            if parent["kind"] != f["kind"]:
                raise ValueError(f"A folder of {_kind_noun(f['kind'])} can't go inside a folder of "
                                 f"{_kind_noun(parent['kind'])}.")
        if new_parent_id in self.folder_descendants(fid):
            raise ValueError("A folder cannot be moved inside itself.")
        self._check_folder_name(f["name"], new_parent_id, f["kind"], exclude_id=f["id"])
        self.conn.execute("UPDATE folders SET parent_id=? WHERE id=?", (new_parent_id, f["id"]))
        self.conn.commit()

    def delete_folder(self, fid):
        """Delete a folder and its subfolders. Their assets and people become unfiled."""
        ids = self.folder_descendants(fid)
        marks = ",".join("?" * len(ids))
        self.conn.execute(f"DELETE FROM folder_items WHERE folder_id IN ({marks})", ids)
        # children first so the parent reference never dangles
        for i in reversed(ids):
            self.conn.execute("DELETE FROM folders WHERE id=?", (i,))
        self.conn.commit()

    def _split_folders_by_kind(self):
        """One-time upgrade from the shared folder tree to separate asset and people trees.

        A folder whose contents (including subfolders) are only assets becomes an asset folder,
        only people a people folder. One holding both is split: it stays an asset folder and a
        people folder with the same name is made for its people. Empty folders go to both tabs.
        """
        folders = [dict(r) for r in self.conn.execute("SELECT id, name, parent_id FROM folders")]
        if not folders:
            return
        children: dict = {}
        for f in folders:
            children.setdefault(f["parent_id"], []).append(f)
        direct = {(r[0], r[1]) for r in self.conn.execute("SELECT DISTINCT folder_id, kind FROM folder_items")}
        has: dict = {}

        def holds(fid, kind):
            key = (fid, kind)
            if key not in has:
                has[key] = (fid, kind) in direct or any(holds(c["id"], kind) for c in children.get(fid, []))
            return has[key]

        person_id: dict = {}           # original folder id -> id of its people folder
        todo = list(children.get(None, []))
        while todo:
            f = todo.pop(0)
            fid = f["id"]
            empty = not holds(fid, "asset") and not holds(fid, "person")
            want_asset = holds(fid, "asset") or empty
            want_person = holds(fid, "person") or empty
            parent = person_id.get(f["parent_id"]) if f["parent_id"] else None
            if want_asset and want_person:
                person_id[fid] = self.conn.execute(
                    "INSERT INTO folders(name, parent_id, kind) VALUES (?, ?, 'person')", (f["name"], parent)).lastrowid
                self.conn.execute("UPDATE folder_items SET folder_id=? WHERE folder_id=? AND kind='person'",
                                  (person_id[fid], fid))
            elif want_person:
                person_id[fid] = fid
                self.conn.execute("UPDATE folders SET kind='person', parent_id=? WHERE id=?", (parent, fid))
            todo.extend(children.get(fid, []))
        self.conn.commit()

    def folder_path(self, fid, _cache=None) -> str:
        names = []
        seen = set()
        cache = _cache or {f["id"]: f for f in self.folders()}
        while fid and fid in cache and fid not in seen:
            seen.add(fid)
            names.append(cache[fid]["name"])
            fid = cache[fid]["parent_id"]
        return "/".join(reversed(names))

    def folder_paths(self, kind: str | None = None) -> dict:
        cache = {f["id"]: f for f in self.folders()}
        return {fid: self.folder_path(fid, cache) for fid, f in cache.items() if not kind or f["kind"] == kind}

    def folder_by_path(self, path: str, kind: str = "asset", create=True):
        """Find (or create) a folder of this kind from a path such as "Shows/Sister Act"."""
        kind = _check_kind(kind)
        parent = None
        for part in [p.strip() for p in (path or "").replace("\\", "/").split("/") if p.strip()]:
            r = self.conn.execute("SELECT id FROM folders WHERE name=? COLLATE NOCASE AND parent_id IS ? AND kind=?",
                                  (part, parent, kind)).fetchone()
            if r:
                parent = r[0]
            elif create:
                parent = self.create_folder(part, parent, kind=kind, commit=False)
            else:
                return None
        return parent

    def set_folder(self, kind: str, ids, folder_id, commit=True):
        """Put items (kind 'asset' or 'person') in folder_id; None removes them from any folder."""
        _check_kind(kind)
        if folder_id:
            f = self.get_folder(folder_id)
            if not f:
                raise ValueError("Folder not found.")
            if f["kind"] != kind:
                raise ValueError(f"“{f['name']}” is a folder for {_kind_noun(f['kind'])}, "
                                 f"so {_kind_noun(kind)} can't go in it.")
        for i in ids:
            if folder_id:
                self.conn.execute("INSERT OR REPLACE INTO folder_items(kind, item_id, folder_id) VALUES (?,?,?)",
                                  (kind, int(i), int(folder_id)))
            else:
                self.conn.execute("DELETE FROM folder_items WHERE kind=? AND item_id=?", (kind, int(i)))
        if commit:
            self.conn.commit()

    def folder_of(self, kind: str, item_id):
        r = self.conn.execute("SELECT folder_id FROM folder_items WHERE kind=? AND item_id=?",
                              (kind, int(item_id))).fetchone()
        return r[0] if r else None

    def folder_counts(self, kind: str) -> dict:
        """{folder_id: items directly inside}, plus key None for unfiled items."""
        out = {r[0]: r[1] for r in self.conn.execute(
            "SELECT folder_id, COUNT(*) FROM folder_items WHERE kind=? GROUP BY folder_id", (kind,))}
        table, key = ("assets", "ASSETID") if kind == "asset" else ("people", "PERSONNEL_ID")
        out[None] = self.conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {key} NOT IN (SELECT item_id FROM folder_items WHERE kind=?)",
            (kind,)).fetchone()[0]
        return out

    def _folder_sql(self, kind: str, key: str, folder):
        """SQL fragment for folder filtering: folder None = all, "unfiled", or a folder id (incl. subfolders)."""
        if folder is None or folder == "":
            return "", []
        if folder == "unfiled":
            return f" AND {key} NOT IN (SELECT item_id FROM folder_items WHERE kind=?)", [kind]
        ids = self.folder_descendants(folder)
        return (f" AND {key} IN (SELECT item_id FROM folder_items WHERE kind=? AND folder_id IN "
                f"({','.join('?' * len(ids))}))", [kind] + ids)

    def folder_map(self, kind: str) -> dict:
        """{item_id: folder path} for every filed item of this kind."""
        paths = self.folder_paths()
        return {r[0]: paths.get(r[1], "") for r in self.conn.execute(
            "SELECT item_id, folder_id FROM folder_items WHERE kind=?", (kind,))}

    def _with_folder_column(self, kind: str, key: str, rows: list[dict]) -> list[dict]:
        paths = self.folder_paths()
        where = {r[0]: r[1] for r in self.conn.execute(
            "SELECT item_id, folder_id FROM folder_items WHERE kind=?", (kind,))}
        out = []
        for r in rows:
            r = dict(r)
            r["FOLDER"] = paths.get(where.get(int(r[key])), "")
            out.append(r)
        return out

    # assets --------------------------------------------------------------
    def asset_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]

    def all_assets(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM assets ORDER BY ASSETBARCODE")]

    def get_asset(self, asset_id) -> dict | None:
        r = self.conn.execute("SELECT * FROM assets WHERE ASSETID=?", (asset_id,)).fetchone()
        return dict(r) if r else None

    def find_asset_by_barcode(self, code: str) -> dict | None:
        code = (code or "").strip()
        if not code:
            return None
        r = self.conn.execute("SELECT * FROM assets WHERE ASSETBARCODE=? COLLATE NOCASE", (code,)).fetchone()
        if not r and code.isdigit():
            r = self.conn.execute("SELECT * FROM assets WHERE ASSETID=?", (int(code),)).fetchone()
        if not r:
            r = self.conn.execute("SELECT * FROM assets WHERE SERIALNUMBER=? COLLATE NOCASE AND SERIALNUMBER<>''",
                                  (code,)).fetchone()
        return dict(r) if r else None

    def next_asset_id(self) -> int:
        return self.conn.execute("SELECT COALESCE(MAX(ASSETID), 0) + 1 FROM assets").fetchone()[0]

    def next_barcode(self) -> str:
        """Next AST####### number, following the highest existing one."""
        best, width, prefix = 0, 7, "AST"
        for (code,) in self.conn.execute("SELECT ASSETBARCODE FROM assets"):
            m = re.fullmatch(r"([A-Za-z]*)(\d+)", code or "")
            if m and m.group(1).upper() == "AST":
                n = int(m.group(2))
                if n > best:
                    best, width = n, len(m.group(2))
        if best == 0:
            best = 100
        return f"{prefix}{best + 1:0{width}d}"

    def barcode_in_use(self, code: str, exclude_id=None) -> bool:
        r = self.conn.execute("SELECT ASSETID FROM assets WHERE ASSETBARCODE=? COLLATE NOCASE", (code,)).fetchone()
        return bool(r) and (exclude_id is None or int(r[0]) != int(exclude_id))

    def save_asset(self, rec: dict, commit=True) -> int:
        """Insert or update. rec may hold any subset of ASSET_COLUMNS."""
        rec = {k: ("" if v is None else str(v).strip()) for k, v in rec.items() if k in ASSET_COLUMNS}
        aid = rec.get("ASSETID")
        existing = self.get_asset(aid) if aid else None
        if not rec.get("ASSETBARCODE") and not (existing and existing["ASSETBARCODE"]):
            rec["ASSETBARCODE"] = self.next_barcode()
            rec.setdefault("AUTOBARCODE", "Yes")
        if rec.get("ASSETBARCODE") and self.barcode_in_use(rec["ASSETBARCODE"], aid if existing else None):
            raise ValueError(f'Barcode {rec["ASSETBARCODE"]} is already used by another asset.')
        self._apply_lookups(rec)
        rec["DATEUPDATED"] = rec.get("DATEUPDATED") or now_str()
        if existing:
            sets = [k for k in rec if k != "ASSETID"]
            if sets:
                self.conn.execute(
                    "UPDATE assets SET " + ", ".join(f'"{k}"=?' for k in sets) + " WHERE ASSETID=?",
                    [rec[k] for k in sets] + [int(aid)])
            new_id = int(aid)
        else:
            new_id = int(aid) if aid else self.next_asset_id()
            rec["ASSETID"] = new_id
            defaults = {"ISCHECKEDOUT": "false", "AUTOBARCODE": "No", "INCLUDEINAUDIT": "true",
                        "DEPRECIATIONMETHOD": "Straight Line", "RECOVERYPERIOD": "5",
                        "DATECREATED": now_str()}
            for k, v in defaults.items():
                if not rec.get(k):
                    rec[k] = v
            keys = list(rec)
            self.conn.execute(
                "INSERT INTO assets (" + ", ".join(f'"{k}"' for k in keys) + ") VALUES (" +
                ", ".join("?" * len(keys)) + ")", [rec[k] for k in keys])
        if commit:
            self.conn.commit()
        return new_id

    def touch(self, rec: dict):
        rec["DATEUPDATED"] = now_str()

    def delete_assets(self, ids: list[int]):
        self.conn.executemany("DELETE FROM assets WHERE ASSETID=?", [(int(i),) for i in ids])
        self.conn.executemany("DELETE FROM checkouts WHERE ASSETID=?", [(int(i),) for i in ids])
        self.conn.executemany("DELETE FROM folder_items WHERE kind='asset' AND item_id=?", [(int(i),) for i in ids])
        self.conn.commit()

    def bulk_update(self, ids: list[int], field: str, value: str):
        if field not in ASSET_COLUMNS or field == "ASSETID":
            raise ValueError("Invalid field")
        for i in ids:
            self.save_asset({"ASSETID": i, field: value, "DATEUPDATED": now_str()}, commit=False)
        self.conn.commit()

    def search_assets(self, text="", type_="", location="", status="", custody="", folder=None) -> list[dict]:
        sql = "SELECT * FROM assets WHERE 1=1"
        args: list = []
        fsql, fargs = self._folder_sql("asset", "ASSETID", folder)
        sql += fsql
        args += fargs
        for term in (text or "").split():
            like = f"%{term}%"
            sql += (" AND (ASSETNAME LIKE ? OR ASSETBARCODE LIKE ? OR MODEL LIKE ? OR BRAND LIKE ?"
                    " OR MANUFACTURER LIKE ? OR SERIALNUMBER LIKE ? OR NOTES LIKE ? OR CUSTODIAN LIKE ?"
                    " OR ASSETTYPE LIKE ? OR LOCATION LIKE ? OR CAST(ASSETID AS TEXT)=?)")
            args += [like] * 10 + [term]
        if type_:
            sql += " AND ASSETTYPE=?"
            args.append(type_)
        if location:
            sql += " AND LOCATION=?"
            args.append(location)
        if status:
            sql += " AND STATUS=?"
            args.append(status)
        if custody in ("Checked out", "Overdue"):
            sql += " AND lower(ISCHECKEDOUT)='true'"
        elif custody == "Available":
            sql += " AND lower(ISCHECKEDOUT)<>'true'"
        rows = [dict(r) for r in self.conn.execute(sql + " ORDER BY ASSETBARCODE", args)]
        if custody == "Overdue":
            rows = [r for r in rows if is_overdue(r)]
        return rows

    # people --------------------------------------------------------------
    def all_people(self, folder=None) -> list[dict]:
        fsql, fargs = self._folder_sql("person", "p.PERSONNEL_ID", folder)
        rows = self.conn.execute("""
            SELECT p.*, (SELECT COUNT(*) FROM assets a WHERE a.CUSTODIAN_PERSONNEL_ID = CAST(p.PERSONNEL_ID AS TEXT)
                         AND lower(a.ISCHECKEDOUT)='true') AS ITEMS_OUT
            FROM people p WHERE 1=1""" + fsql + """
            ORDER BY (CASE WHEN LASTNAME='' THEN FIRSTNAME ELSE LASTNAME END) COLLATE NOCASE,
                     FIRSTNAME COLLATE NOCASE""", fargs)
        return [dict(r) for r in rows]

    def get_person(self, pid) -> dict | None:
        r = self.conn.execute("SELECT * FROM people WHERE PERSONNEL_ID=?", (pid,)).fetchone()
        return dict(r) if r else None

    def find_person(self, text: str) -> dict | None:
        """Match a scanned personnel barcode, an id, or an exact display name."""
        text = (text or "").strip()
        if not text:
            return None
        r = self.conn.execute("SELECT * FROM people WHERE PERSONNELBARCODE=? COLLATE NOCASE AND PERSONNELBARCODE<>''",
                              (text,)).fetchone()
        if not r and text.isdigit():
            r = self.conn.execute("SELECT * FROM people WHERE PERSONNEL_ID=?", (int(text),)).fetchone()
        if r:
            return dict(r)
        for p in self.all_people():
            if person_display(p["FIRSTNAME"], p["LASTNAME"]).lower() == text.lower():
                return p
            if f"{p['FIRSTNAME']} {p['LASTNAME']}".strip().lower() == text.lower():
                return p
        return None

    def next_person_barcode(self, pid: int) -> str:
        return f"PSN{pid:07d}"

    def save_person(self, rec: dict, commit=True) -> int:
        rec = {k: ("" if v is None else str(v).strip()) for k, v in rec.items() if k in PEOPLE_COLUMNS}
        if not (rec.get("FIRSTNAME") or rec.get("LASTNAME")) and not rec.get("PERSONNEL_ID"):
            raise ValueError("A person needs a first or last name.")
        pid = rec.get("PERSONNEL_ID")
        existing = self.get_person(pid) if pid else None
        code = rec.get("PERSONNELBARCODE")
        if code:
            r = self.conn.execute("SELECT PERSONNEL_ID FROM people WHERE PERSONNELBARCODE=? COLLATE NOCASE",
                                  (code,)).fetchone()
            if r and (not pid or int(r[0]) != int(pid)):
                raise ValueError(f"Personnel barcode {code} is already used.")
        if existing:
            sets = [k for k in rec if k != "PERSONNEL_ID"]
            if sets:
                self.conn.execute("UPDATE people SET " + ", ".join(f"{k}=?" for k in sets) +
                                  " WHERE PERSONNEL_ID=?", [rec[k] for k in sets] + [int(pid)])
            pid = int(pid)
        else:
            pid = int(pid) if pid else self.conn.execute(
                "SELECT MAX(COALESCE(MAX(PERSONNEL_ID), 0) + 1, 101) FROM people").fetchone()[0]
            rec["PERSONNEL_ID"] = pid
            if not rec.get("PERSONNELBARCODE"):
                rec["PERSONNELBARCODE"] = self.next_person_barcode(pid)
            keys = list(rec)
            self.conn.execute("INSERT INTO people (" + ", ".join(keys) + ") VALUES (" +
                              ", ".join("?" * len(keys)) + ")", [rec[k] for k in keys])
        # keep custodian details on held assets in step
        p = self.get_person(pid)
        self.conn.execute("""UPDATE assets SET FIRSTNAME=?, LASTNAME=?, PERSONNELBARCODE=?, CUSTODIAN=?
                             WHERE CUSTODIAN_PERSONNEL_ID=? AND lower(ISCHECKEDOUT)='true'""",
                          (p["FIRSTNAME"], p["LASTNAME"], p["PERSONNELBARCODE"],
                           person_display(p["FIRSTNAME"], p["LASTNAME"]), str(pid)))
        if commit:
            self.conn.commit()
        return pid

    def delete_person(self, pid):
        held = self.conn.execute("SELECT COUNT(*) FROM assets WHERE CUSTODIAN_PERSONNEL_ID=? AND lower(ISCHECKEDOUT)='true'",
                                 (str(pid),)).fetchone()[0]
        if held:
            raise ValueError(f"This person still has {held} item(s) checked out. Check them in first.")
        self.conn.execute("DELETE FROM people WHERE PERSONNEL_ID=?", (int(pid),))
        self.conn.execute("DELETE FROM folder_items WHERE kind='person' AND item_id=?", (int(pid),))
        self.conn.commit()

    def assets_held_by(self, pid) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM assets WHERE CUSTODIAN_PERSONNEL_ID=? AND lower(ISCHECKEDOUT)='true' ORDER BY ASSETBARCODE",
            (str(pid),))]

    # check out / in --------------------------------------------------------
    def check_out(self, asset_id, person_id, due: str = "", notes: str = "", commit=True):
        a = self.get_asset(asset_id)
        p = self.get_person(person_id)
        if not a:
            raise ValueError("Asset not found")
        if not p:
            raise ValueError("Person not found")
        if is_true(a["ISCHECKEDOUT"]):
            raise ValueError(f'{a["ASSETBARCODE"]} is already checked out to {a["CUSTODIAN"] or "someone"}.')
        due_txt = ""
        if due:
            d = parse_date(due)
            if not d:
                raise ValueError(f"Could not read the due date {due!r}. Use M/D/YYYY.")
            due_txt = fmt_datetime(d)
        ts = now_str()
        name = person_display(p["FIRSTNAME"], p["LASTNAME"])
        self.conn.execute("""UPDATE assets SET ISCHECKEDOUT='true', CUSTODIAN_PERSONNEL_ID=?, FIRSTNAME=?,
                             LASTNAME=?, PERSONNELBARCODE=?, CUSTODIAN=?, CHECKOUTDATE=?, DUEDATE=?,
                             DATEUPDATED=? WHERE ASSETID=?""",
                          (str(p["PERSONNEL_ID"]), p["FIRSTNAME"], p["LASTNAME"], p["PERSONNELBARCODE"],
                           name, ts, due_txt, ts, int(asset_id)))
        self.conn.execute("""INSERT INTO checkouts (ASSETID, PERSONNEL_ID, CUSTODIAN, CHECKOUTDATE, DUEDATE, NOTES)
                             VALUES (?,?,?,?,?,?)""", (int(asset_id), p["PERSONNEL_ID"], name, ts, due_txt, notes))
        if commit:
            self.conn.commit()

    def check_in(self, asset_id, notes: str = "", commit=True) -> dict:
        a = self.get_asset(asset_id)
        if not a:
            raise ValueError("Asset not found")
        if not is_true(a["ISCHECKEDOUT"]):
            raise ValueError(f'{a["ASSETBARCODE"]} is not checked out.')
        ts = now_str()
        self.conn.execute("""UPDATE assets SET ISCHECKEDOUT='false', CUSTODIAN_PERSONNEL_ID='', FIRSTNAME='',
                             LASTNAME='', PERSONNELBARCODE='', CUSTODIAN='', DUEDATE='', DATEUPDATED=?
                             WHERE ASSETID=?""", (ts, int(asset_id)))
        r = self.conn.execute("SELECT id, NOTES FROM checkouts WHERE ASSETID=? AND CHECKINDATE='' ORDER BY id DESC LIMIT 1",
                              (int(asset_id),)).fetchone()
        if r:
            merged = " | ".join(x for x in (r["NOTES"], notes) if x)
            self.conn.execute("UPDATE checkouts SET CHECKINDATE=?, NOTES=? WHERE id=?", (ts, merged, r["id"]))
        else:
            self.conn.execute("""INSERT INTO checkouts (ASSETID, PERSONNEL_ID, CUSTODIAN, CHECKOUTDATE, DUEDATE,
                                 CHECKINDATE, NOTES) VALUES (?,?,?,?,?,?,?)""",
                              (int(asset_id), a["CUSTODIAN_PERSONNEL_ID"] or None, a["CUSTODIAN"],
                               a["CHECKOUTDATE"], a["DUEDATE"], ts, notes))
        if commit:
            self.conn.commit()
        return a

    def history(self, open_only=False, text="") -> list[dict]:
        sql = """SELECT c.*, a.ASSETBARCODE, a.ASSETNAME, p.PERSONNELBARCODE
                 FROM checkouts c LEFT JOIN assets a ON a.ASSETID = c.ASSETID
                 LEFT JOIN people p ON p.PERSONNEL_ID = c.PERSONNEL_ID WHERE 1=1"""
        args: list = []
        if open_only:
            sql += " AND c.CHECKINDATE=''"
        for term in (text or "").split():
            sql += " AND (a.ASSETBARCODE LIKE ? OR a.ASSETNAME LIKE ? OR c.CUSTODIAN LIKE ? OR c.NOTES LIKE ?)"
            args += [f"%{term}%"] * 4
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY c.id DESC", args)]

    # CSV -----------------------------------------------------------------
    def import_assets_csv(self, path: str, replace: bool = False) -> dict:
        rows, header = read_csv(path)
        colmap = {}
        unknown = []
        folder_col = None
        upper = {c.upper(): c for c in ASSET_COLUMNS}
        for h in header:
            key = (h or "").strip().upper().replace(" ", "")
            if key in upper:
                colmap[h] = upper[key]
            elif key == "FOLDER":
                folder_col = h
            else:
                unknown.append(h)
        if "ASSETNAME" not in colmap.values() and "ASSETBARCODE" not in colmap.values():
            raise ValueError("This file has neither an ASSETNAME nor an ASSETBARCODE column; "
                             "it does not look like an asset export.")
        added = updated = skipped = 0
        errors: list[str] = []
        try:
            if replace:
                self.conn.execute("DELETE FROM assets")
                self.conn.execute("DELETE FROM checkouts")
                self.conn.execute("DELETE FROM folder_items WHERE kind='asset'")
            for n, raw in enumerate(rows, start=2):
                rec = {colmap[h]: (raw.get(h) or "").strip() for h in colmap}
                if not any(rec.values()):
                    continue
                existing = None
                if rec.get("ASSETID"):
                    if not rec["ASSETID"].isdigit():
                        rec.pop("ASSETID")
                    else:
                        existing = self.get_asset(int(rec["ASSETID"]))
                if not existing and rec.get("ASSETBARCODE"):
                    r = self.conn.execute("SELECT ASSETID FROM assets WHERE ASSETBARCODE=? COLLATE NOCASE",
                                          (rec["ASSETBARCODE"],)).fetchone()
                    if r:
                        existing = self.get_asset(r[0])
                        rec["ASSETID"] = str(r[0])
                try:
                    self._import_custodian(rec)
                    aid = self.save_asset(rec, commit=False)
                except ValueError as e:
                    skipped += 1
                    errors.append(f"Row {n}: {e}")
                    continue
                if existing:
                    updated += 1
                else:
                    added += 1
                if folder_col is not None:
                    path = (raw.get(folder_col) or "").strip()
                    self.set_folder("asset", [aid], self.folder_by_path(path, "asset") if path else None, commit=False)
                a = self.get_asset(aid)
                if is_true(a["ISCHECKEDOUT"]):
                    has_open = self.conn.execute("SELECT 1 FROM checkouts WHERE ASSETID=? AND CHECKINDATE=''",
                                                 (aid,)).fetchone()
                    if not has_open:
                        self.conn.execute("""INSERT INTO checkouts (ASSETID, PERSONNEL_ID, CUSTODIAN, CHECKOUTDATE,
                                             DUEDATE, NOTES) VALUES (?,?,?,?,?,?)""",
                                          (aid, int(a["CUSTODIAN_PERSONNEL_ID"]) if a["CUSTODIAN_PERSONNEL_ID"].isdigit() else None,
                                           a["CUSTODIAN"], a["CHECKOUTDATE"], a["DUEDATE"], "Imported from CSV"))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return {"added": added, "updated": updated, "skipped": skipped, "errors": errors, "unknown": unknown}

    def _import_custodian(self, rec: dict):
        """Make sure the custodian on an imported row exists in the people list."""
        pid = rec.get("CUSTODIAN_PERSONNEL_ID", "")
        code = rec.get("PERSONNELBARCODE", "")
        first, last = rec.get("FIRSTNAME", ""), rec.get("LASTNAME", "")
        if not (pid or code or first or last):
            return
        person = None
        if code:
            person = self.conn.execute("SELECT * FROM people WHERE PERSONNELBARCODE=? COLLATE NOCASE", (code,)).fetchone()
        if not person and pid.isdigit():
            person = self.get_person(int(pid))
        if person:
            rec["CUSTODIAN_PERSONNEL_ID"] = str(person["PERSONNEL_ID"])
            return
        if not (first or last):
            # split "Last, First" from CUSTODIAN
            cust = rec.get("CUSTODIAN", "")
            if "," in cust:
                last, first = [x.strip() for x in cust.split(",", 1)]
            else:
                first = cust
        if not (first or last):
            return
        new = {"FIRSTNAME": first, "LASTNAME": last, "PERSONNELBARCODE": code}
        if pid.isdigit() and not self.get_person(int(pid)):
            new["PERSONNEL_ID"] = pid
        rec["CUSTODIAN_PERSONNEL_ID"] = str(self.save_person(new, commit=False))

    def export_assets_csv(self, path: str, rows: list[dict] | None = None, include_folder=True) -> int:
        """include_folder adds a FOLDER column (e.g. "Shows/Sister Act") after the standard columns."""
        rows = self.all_assets() if rows is None else rows
        if include_folder:
            return write_csv(path, ASSET_COLUMNS + ["FOLDER"], self._with_folder_column("asset", "ASSETID", rows))
        return write_csv(path, ASSET_COLUMNS, rows)

    def import_people_csv(self, path: str) -> dict:
        rows, header = read_csv(path)
        upper = {h.strip().upper().replace(" ", ""): h for h in header}
        aliases = {"PERSONNEL_ID": ["PERSONNEL_ID", "PERSONNELID", "ID", "CUSTODIAN_PERSONNEL_ID"],
                   "FIRSTNAME": ["FIRSTNAME", "FIRST", "FIRST_NAME"],
                   "LASTNAME": ["LASTNAME", "LAST", "LAST_NAME", "SURNAME"],
                   "PERSONNELBARCODE": ["PERSONNELBARCODE", "BARCODE"],
                   "EMAIL": ["EMAIL", "E-MAIL"], "PHONE": ["PHONE", "PHONENUMBER", "MOBILE"],
                   "DEPARTMENT": ["DEPARTMENT", "DEPT"], "NOTES": ["NOTES", "NOTE"],
                   "FOLDER": ["FOLDER"]}
        colmap = {}
        for col, names in aliases.items():
            for nm in names:
                if nm in upper:
                    colmap[col] = upper[nm]
                    break
        if "FIRSTNAME" not in colmap and "LASTNAME" not in colmap:
            raise ValueError("The file needs a FIRSTNAME or LASTNAME column.")
        added = updated = skipped = 0
        errors = []
        for n, raw in enumerate(rows, start=2):
            rec = {c: (raw.get(h) or "").strip() for c, h in colmap.items()}
            if not (rec.get("FIRSTNAME") or rec.get("LASTNAME")):
                continue
            existing = None
            if rec.get("PERSONNELBARCODE"):
                existing = self.conn.execute("SELECT PERSONNEL_ID FROM people WHERE PERSONNELBARCODE=? COLLATE NOCASE",
                                             (rec["PERSONNELBARCODE"],)).fetchone()
            if not existing and rec.get("PERSONNEL_ID", "").isdigit():
                existing = self.conn.execute("SELECT PERSONNEL_ID FROM people WHERE PERSONNEL_ID=?",
                                             (int(rec["PERSONNEL_ID"]),)).fetchone()
            if existing:
                rec["PERSONNEL_ID"] = str(existing[0])
            elif not rec.get("PERSONNEL_ID", "").isdigit():
                rec.pop("PERSONNEL_ID", None)
            folder_path = rec.pop("FOLDER", None)
            try:
                pid = self.save_person(rec, commit=False)
                if folder_path is not None:
                    self.set_folder("person", [pid], self.folder_by_path(folder_path, "person") if folder_path else None,
                                    commit=False)
                if existing:
                    updated += 1
                else:
                    added += 1
            except ValueError as e:
                skipped += 1
                errors.append(f"Row {n}: {e}")
        self.conn.commit()
        return {"added": added, "updated": updated, "skipped": skipped, "errors": errors, "unknown": []}

    def export_people_csv(self, path: str, include_folder=True, folder=None) -> int:
        rows = self.all_people(folder)
        if include_folder:
            return write_csv(path, PEOPLE_COLUMNS + ["ITEMS_OUT", "FOLDER"],
                             self._with_folder_column("person", "PERSONNEL_ID", rows))
        return write_csv(path, PEOPLE_COLUMNS + ["ITEMS_OUT"], rows)

    def export_history_csv(self, path: str) -> int:
        return write_csv(path, HISTORY_COLUMNS, self.history())


def is_overdue(asset: dict) -> bool:
    if not is_true(asset.get("ISCHECKEDOUT")):
        return False
    d = parse_date(asset.get("DUEDATE", ""))
    return bool(d) and d.date() < date.today()


def read_csv(path: str):
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    reader = csv.DictReader(io.StringIO(text, newline=""))
    rows = list(reader)
    return rows, reader.fieldnames or []


def write_csv(path: str, columns: list[str], rows: list[dict]) -> int:
    # utf-8 with BOM so Excel on Windows and Mac opens accents correctly
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    return len(rows)
