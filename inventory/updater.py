"""Check GitHub for a newer release of Audio Inventory, download it and install it.

No Tk here, so it can be tested on its own; the dialogs are in gui.py.

Settings (in config.json):
    update_check      "launch" (every start), "30days" (default) or "never"
    auto_update       True: download new versions in the background and install them
                      the next time the app starts, without asking
    update_last_check time of the last check (seconds since 1970)
    update_skip       a version the user chose to skip (no reminders for it)
    update_pending    {"version", "path"} of a downloaded installer waiting for the next start

How an update is installed:
    Windows  the release's installer (x64 or arm64, matching this app) runs with /SILENT. It
             shows its own progress bar, asks for administrator permission if the app was
             installed for all users, closes this app and starts the new version.
    Mac      the .dmg is opened, the new "Audio Inventory.app" is copied next to the running one
             once this app has quit, swapped in, and started.
    Running from the Python source files, nothing is installed: the release page is opened.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.request

from . import __version__
from .config import app_data_dir

REPO = "KyleJensenSound/AudioInventory"
API_URL = os.environ.get("AUDIOINVENTORY_UPDATE_URL", f"https://api.github.com/repos/{REPO}/releases/latest")
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"

FREQUENCIES = {                           # setting -> label shown in the settings dialog
    "launch": "Every time the program starts",
    "30days": "Every 30 days",
    "never": "Never (only when I choose Help → Check for updates)",
}
DEFAULT_FREQUENCY = "30days"
THIRTY_DAYS = 30 * 24 * 3600
TIMEOUT = 15

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))     # True in the installed app, False from the source files


class UpdateError(Exception):
    pass


# ------------------------------------------------------------------ versions and settings

def parse_version(text: str) -> tuple:
    """"v1.10.2" -> (1, 10, 2). Anything unreadable sorts as (0,)."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(p) for p in m.group(1).split(".")) if m else (0,)


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def frequency(cfg: dict) -> str:
    f = cfg.get("update_check", DEFAULT_FREQUENCY)
    return f if f in FREQUENCIES else DEFAULT_FREQUENCY


def check_due(cfg: dict, now: float | None = None) -> bool:
    """Should the app check for an update now, given the chosen frequency?"""
    f = frequency(cfg)
    if f == "never":
        return False
    if f == "launch":
        return True
    now = time.time() if now is None else now
    try:
        last = float(cfg.get("update_last_check", 0))
    except (TypeError, ValueError):
        last = 0
    return now - last >= THIRTY_DAYS or last > now    # a clock set backwards also triggers a check


def can_install() -> bool:
    """Updates install themselves only in the installed app on Windows or a Mac."""
    return FROZEN and (IS_WIN or IS_MAC)


# ------------------------------------------------------------------ talking to GitHub

def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if IS_MAC and os.path.exists("/etc/ssl/cert.pem"):
        # the app's own Python has no certificate list on a Mac; use the one macOS ships
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


def _open(url: str, accept: str):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"AudioInventory/{__version__}"})
    if url.startswith("http://"):        # tests only
        return urllib.request.urlopen(req, timeout=TIMEOUT)
    return urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_context())


def asset_wanted(name: str) -> bool:
    """Is this release file the installer for this computer?"""
    if IS_MAC:
        return name.lower().endswith(".dmg")
    if IS_WIN:
        arch = "arm64" if "arm64" in sysconfig.get_platform() else "x64"   # same kind as this app
        return name.lower().endswith(f"-{arch}.exe")
    if sys.platform.startswith("linux"):
        machine = platform.machine().lower()
        if linux_package_kind() == "arch":
            return name.lower().endswith(f"-{'aarch64' if machine in ('aarch64', 'arm64') else 'x86_64'}.pkg.tar.zst")
        return name.lower().endswith(f"_{'arm64' if machine in ('aarch64', 'arm64') else 'amd64'}.deb")
    return False


def linux_package_kind() -> str:
    """"arch" on Arch Linux and its relatives (pacman), otherwise "deb" (Debian, Ubuntu, Mint...)."""
    if os.path.exists("/etc/arch-release") or (shutil.which("pacman") and not shutil.which("dpkg")):
        return "arch"
    return "deb"


def linux_install_hint(asset_name: str) -> str:
    """The command that installs a downloaded Linux package."""
    if linux_package_kind() == "arch":
        return f"sudo pacman -U ~/Downloads/{asset_name}"
    return f"sudo apt install ~/Downloads/{asset_name}"


def latest_release(url: str = API_URL) -> dict:
    """{"version", "notes", "page", "asset": {"name", "url", "size", "sha256"} or None}."""
    try:
        with _open(url, "application/vnd.github+json") as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:                                       # noqa: BLE001 - shown to the user
        raise UpdateError(f"Couldn't reach GitHub to check for updates ({e}).") from e
    tag = data.get("tag_name") or ""
    if not tag or data.get("draft") or data.get("prerelease"):
        raise UpdateError("GitHub didn't return a release.")
    asset = None
    for a in data.get("assets") or []:
        if asset_wanted(a.get("name", "")):
            digest = a.get("digest") or ""
            asset = {"name": a["name"], "url": a["browser_download_url"], "size": int(a.get("size") or 0),
                     "sha256": digest[7:].lower() if digest.startswith("sha256:") else ""}
            break
    return {"version": tag.lstrip("vV"), "notes": readable_notes(data.get("body") or ""),
            "page": data.get("html_url") or RELEASES_PAGE, "asset": asset}


def readable_notes(body: str) -> str:
    """Release notes as plain text for the update window: without the download table (the app picks
    the right file itself) and without Markdown symbols."""
    body = re.split(r"(?m)^#{1,6}\s*Downloads\s*$", body.replace("\r", ""))[0]
    lines = []
    for line in body.splitlines():
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[*-]\s+", "• ", line)
        lines.append(re.sub(r"\*\*|__|`", "", line).rstrip())
    return "\n".join(lines).strip()


def check(cfg: dict, url: str = API_URL, now: float | None = None) -> dict | None:
    """Ask GitHub for the latest release and remember when we asked. Returns the release if it is
    newer than this version, else None."""
    rel = latest_release(url)
    cfg["update_last_check"] = time.time() if now is None else now
    return rel if is_newer(rel["version"]) else None


def updates_dir() -> str:
    d = os.path.join(app_data_dir(), "updates")
    os.makedirs(d, exist_ok=True)
    return d


def download(rel: dict, progress=None, folder: str | None = None) -> str:
    """Download the release's installer for this computer; returns its path. progress(done, total)
    is called as it goes. The file's size and, when GitHub gives one, its SHA-256 are checked."""
    asset = rel.get("asset")
    if not asset:
        raise UpdateError("This release has no installer for this computer.")
    folder = folder or updates_dir()
    path = os.path.join(folder, os.path.basename(asset["name"]))
    part = path + ".part"
    h = hashlib.sha256()
    done = 0
    try:
        with _open(asset["url"], "application/octet-stream") as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or asset.get("size") or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except Exception as e:                                       # noqa: BLE001
        _remove(part)
        raise UpdateError(f"The download failed ({e}).") from e
    if asset.get("size") and done != asset["size"]:
        _remove(part)
        raise UpdateError("The download was incomplete. Please try again.")
    if asset.get("sha256") and h.hexdigest() != asset["sha256"]:
        _remove(part)
        raise UpdateError("The downloaded file didn't match the release (checksum mismatch). Please try again.")
    os.replace(part, path)
    return path


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def clean_downloads(keep: str | None = None):
    """Delete old downloaded installers (all but keep)."""
    try:
        for n in os.listdir(updates_dir()):
            p = os.path.join(updates_dir(), n)
            if p != keep and os.path.isfile(p):
                _remove(p)
    except OSError:
        pass


# ------------------------------------------------------------------ automatic updates

def set_pending(cfg: dict, version: str, path: str):
    cfg["update_pending"] = {"version": version, "path": path}


def pending(cfg: dict) -> dict | None:
    """A downloaded update still newer than this version, or None (stale entries are cleared)."""
    p = cfg.get("update_pending")
    if isinstance(p, dict) and p.get("path") and os.path.isfile(p["path"]) and is_newer(p.get("version", "")):
        return p
    if p:
        cfg.pop("update_pending", None)
    return None


# ------------------------------------------------------------------ installing

def backup_database(db_path: str, version: str) -> str | None:
    """Copy the database before an update (new versions may convert it). Returns the copy's path."""
    if not db_path or not os.path.isfile(db_path):
        return None
    folder = os.path.join(app_data_dir(), "backups")
    os.makedirs(folder, exist_ok=True)
    stem = os.path.splitext(os.path.basename(db_path))[0]
    dest = os.path.join(folder, f"{stem}-before-{version}-{time.strftime('%Y%m%d-%H%M%S')}.db")
    src = sqlite3.connect(db_path)
    try:
        out = sqlite3.connect(dest)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    return dest


def mac_app_bundle() -> str | None:
    """The running .app folder (…/Audio Inventory.app), or None when not running from one."""
    p = os.path.abspath(sys.executable)
    for _ in range(4):
        if p.endswith(".app"):
            return p
        p = os.path.dirname(p)
    return None


MAC_SWAP_SCRIPT = r"""#!/bin/bash
# Installs an Audio Inventory update: waits for the old app to quit, swaps in the new one, starts it.
pid="$1"; dmg="$2"; target="$3"
for _ in $(seq 1 600); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
mnt=$(mktemp -d /tmp/audioinventory-update.XXXXXX)
if ! hdiutil attach -nobrowse -noautoopen -readonly -mountpoint "$mnt" "$dmg"; then open "$dmg"; exit 1; fi
src=$(find "$mnt" -maxdepth 1 -name '*.app' | head -n 1)
staging="$(dirname "$target")/.audioinventory-update.app"
rm -rf "$staging"
if [ -n "$src" ] && ditto "$src" "$staging"; then
  rm -rf "$target" && mv "$staging" "$target"
  ok=$?
else
  ok=1
fi
hdiutil detach "$mnt" -quiet || hdiutil detach "$mnt" -force -quiet
rmdir "$mnt" 2>/dev/null
if [ "$ok" = 0 ]; then open "$target"; else rm -rf "$staging"; open "$dmg"; fi
"""


def mac_can_replace(bundle: str | None) -> bool:
    return bool(bundle) and os.access(os.path.dirname(bundle), os.W_OK) and os.access(bundle, os.W_OK)


def start_install(path: str) -> str:
    """Start installing the downloaded update. The caller must quit the app right after this.

    Returns "installing" (the installer takes over and restarts the app) or "manual" (the .dmg was
    opened for the user to drag the app to Applications themselves)."""
    if IS_WIN:
        # /SILENT: progress bar only, the earlier choices (folder, all users or just me) are reused.
        # /RELAUNCH=1: the installer starts the new version when it's done.
        os.startfile(path, "open", "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RELAUNCH=1")
        return "installing"
    if IS_MAC:
        bundle = mac_app_bundle()
        if not mac_can_replace(bundle):
            subprocess.Popen(["open", path])
            return "manual"
        script = os.path.join(tempfile.gettempdir(), "audioinventory-update.sh")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAC_SWAP_SCRIPT)
        log = open(os.path.join(updates_dir(), "install.log"), "ab")
        subprocess.Popen(["/bin/bash", script, str(os.getpid()), path, bundle], stdout=log, stderr=log,
                         stdin=subprocess.DEVNULL, start_new_session=True, close_fds=True)
        return "installing"
    raise UpdateError("Automatic installing works only in the installed app on Windows or a Mac.")


def install_pending_at_launch(cfg: dict, db_path: str | None, save) -> bool:
    """Run at start-up, before the window opens. With automatic updates on and an update already
    downloaded, back up the database, start the installer and return True: the app should exit."""
    if not (cfg.get("auto_update") and can_install()):
        return False
    p = pending(cfg)
    if not p:
        save(cfg)
        return False
    try:
        backup_database(db_path, p["version"])
        start_install(p["path"])
    except Exception:                                            # noqa: BLE001 - start normally instead
        cfg.pop("update_pending", None)
        save(cfg)
        return False
    cfg.pop("update_pending", None)
    cfg["update_installed_from"] = __version__
    save(cfg)
    return True
