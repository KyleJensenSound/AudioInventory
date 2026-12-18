"""Start Audio Inventory automatically when the user logs in to the computer.

    Windows  a value in HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
    Mac      a LaunchAgent: ~/Library/LaunchAgents/com.kylejensensounddesign.audioinventory.plist
    Linux    an XDG autostart entry: ~/.config/autostart/audioinventory.desktop

Each is per user and needs no administrator rights. The setting lives in the operating system
itself (not in config.json), so what the app shows is always what will really happen.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Audio Inventory"
MAC_LABEL = "com.kylejensensounddesign.audioinventory"
MINIMIZED_FLAG = "--minimized"


def mac_plist_path() -> str:
    return os.path.expanduser(f"~/Library/LaunchAgents/{MAC_LABEL}.plist")


def linux_desktop_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", "audioinventory.desktop")


def _mac_bundle() -> str | None:
    p = os.path.abspath(sys.executable)
    for _ in range(4):
        if p.endswith(".app"):
            return p
        p = os.path.dirname(p)
    return None


def launch_command(minimized: bool) -> list[str]:
    """The command that starts this copy of the app."""
    extra = [MINIMIZED_FLAG] if minimized else []
    if FROZEN:
        if IS_MAC and _mac_bundle():
            # through LaunchServices, so it opens as a normal app (Dock icon, single instance)
            return ["/usr/bin/open", "-a", _mac_bundle()] + (["--args"] + extra if extra else [])
        if not IS_WIN and os.path.realpath("/usr/bin/audioinventory") == os.path.realpath(sys.executable):
            return ["/usr/bin/audioinventory"] + extra             # the Linux package's stable path
        return [sys.executable] + extra
    exe = sys.executable
    if IS_WIN:                                                     # no console window from the source files
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        exe = w if os.path.exists(w) else exe
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "AudioInventory.py"))
    return [exe, script] + extra


def supported() -> bool:
    return IS_WIN or IS_MAC or sys.platform.startswith("linux")


# ------------------------------------------------------------------ reading the current setting

def status() -> dict:
    """{"enabled": bool, "minimized": bool}"""
    cmd = _current_command()
    return {"enabled": cmd is not None, "minimized": bool(cmd) and MINIMIZED_FLAG in cmd}


def _current_command() -> str | None:
    if IS_WIN:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                return str(winreg.QueryValueEx(k, VALUE_NAME)[0])
        except OSError:
            return None
    if IS_MAC:
        try:
            with open(mac_plist_path(), "rb") as f:
                return " ".join(plistlib.load(f).get("ProgramArguments", []))
        except (OSError, ValueError, plistlib.InvalidFileException):
            return None
    try:
        with open(linux_desktop_path(), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    if any(line.strip().lower() in ("hidden=true", "x-gnome-autostart-enabled=false") for line in lines):
        return None
    return next((line[5:] for line in lines if line.startswith("Exec=")), "")


# ------------------------------------------------------------------ changing it

def enable(minimized: bool = False):
    cmd = launch_command(minimized)
    if IS_WIN:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(cmd))
    elif IS_MAC:
        path = mac_plist_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            plistlib.dump({"Label": MAC_LABEL, "ProgramArguments": cmd, "RunAtLoad": True,
                           "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua"}, f)
    else:
        path = linux_desktop_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Audio Inventory\n"
                    "Comment=Audio equipment inventory\n"
                    f"Exec={' '.join(_desktop_quote(c) for c in cmd)}\n"
                    "Icon=audioinventory\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def disable():
    if IS_WIN:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, VALUE_NAME)
        except OSError:
            pass
        return
    path = mac_plist_path() if IS_MAC else linux_desktop_path()
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def set_enabled(on: bool, minimized: bool = False):
    if on:
        enable(minimized)
    else:
        disable()


def refresh():
    """Keep an existing entry pointing at this copy of the app (e.g. after it was moved)."""
    s = status()
    if s["enabled"]:
        enable(s["minimized"])


def _desktop_quote(arg: str) -> str:
    """Quote one Exec= argument as the Desktop Entry spec wants."""
    arg = arg.replace("%", "%%")                                   # % starts a field code in Exec=
    if arg and all(c.isalnum() or c in "/._-+=:,%" for c in arg):
        return arg
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$") + '"'

