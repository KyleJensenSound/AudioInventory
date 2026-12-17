"""Let other computers reach the web server through Windows Defender Firewall.

When a program first listens on the network, Windows asks whether to allow it. If that
question is dismissed or cancelled, Windows quietly adds *block* rules for the program,
and a rebuilt .exe counts as a new program. Block rules beat allow rules, so this removes
the inbound rules that name this program, then adds one allow rule for it on the web
server's port. It needs administrator rights, so Windows shows its usual UAC prompt.
"""
from __future__ import annotations

import ctypes
import sys

RULE_NAME = "Audio Inventory web server"


def program_path() -> str:
    """The executable that owns the listening socket (the .exe, or python/pythonw.exe)."""
    return sys.executable


def netsh_commands(port: int, program: str) -> list[str]:
    prog = program.replace('"', "")
    return [
        f'netsh advfirewall firewall delete rule name="{RULE_NAME}"',
        f'netsh advfirewall firewall delete rule name=all dir=in program="{prog}"',
        f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow '
        f'program="{prog}" protocol=UDP localport=5353 profile=any enable=yes',   # audioinventory.local
        f'netsh advfirewall firewall add rule name="{RULE_NAME}" dir=in action=allow '
        f'program="{prog}" protocol=TCP localport={int(port)} profile=any enable=yes',
    ]


def cmd_parameters(port: int, program: str) -> str:
    """Arguments for cmd.exe. The rule-adding command runs last, so it sets the exit code.

    cmd /c removes the outer pair of quotes and runs the rest as typed."""
    return '/c "' + " & ".join(netsh_commands(port, program)) + '"'


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p),
                ("lpParameters", ctypes.c_wchar_p), ("lpDirectory", ctypes.c_wchar_p),
                ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p), ("lpIDList", ctypes.c_void_p),
                ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                ("dwHotKey", ctypes.c_ulong), ("hIconOrMonitor", ctypes.c_void_p),
                ("hProcess", ctypes.c_void_p)]


def allow(port: int) -> tuple[bool, str]:
    """Show the UAC prompt and add the rule. Returns (ok, message for the user)."""
    if sys.platform != "win32":
        return False, "This is only needed on Windows."
    SEE_MASK_NOCLOSEPROCESS, SW_HIDE, ERROR_CANCELLED = 0x40, 0, 1223
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = "cmd.exe"
    info.lpParameters = cmd_parameters(port, program_path())
    info.nShow = SW_HIDE
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.get_last_error()
        if err == ERROR_CANCELLED:
            return False, "Cancelled: Windows needs administrator permission to change the firewall."
        return False, f"Could not run the firewall command (Windows error {err})."
    code = ctypes.c_ulong(1)
    if info.hProcess:
        kernel32.WaitForSingleObject(info.hProcess, 30000)
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        kernel32.CloseHandle(info.hProcess)
    if code.value != 0:
        return False, ("Windows did not accept the firewall rule. Add it by hand: Windows Security > "
                       "Firewall & network protection > Allow an app through firewall.")
    return True, (f"Windows Firewall now lets other computers reach port {port} and find the "
                  "server by its .local name.\n"
                  "Try the address on the other device again.")
