"""Send labels straight to a printer driver with the right tape size.

Printing a PDF from a viewer leaves the tape / paper size to whatever the
Brother driver was last set to. Here the size is given to the driver for
every job instead:

* Windows: the label is drawn with GDI on a device context whose DEVMODE has
  the driver's own paper entry for the tape width (e.g. "12mm"), the label
  length, and landscape orientation. The size is reset for every label.
* macOS (and Linux): CUPS ``lp`` with the driver's page size for the tape. When
  the driver accepts custom sizes, each label is sent with its exact
  length (Custom.<tape>x<length>mm).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass

from . import fonts
from . import labels as lab

IS_WIN = sys.platform.startswith("win")


@dataclass
class Media:
    key: str                 # driver id (Windows paper number as text, or CUPS keyword)
    label: str               # what to show the user
    width_mm: float | None   # short side (tape width), if known
    length_mm: float | None  # long side, if fixed


@dataclass
class PrinterInfo:
    media: list              # list[Media]
    custom: bool             # driver accepts any length (CUPS Custom.WxH)
    option: str = "PageSize"  # CUPS option that carries the size


# ------------------------------------------------------------------ choosing media

def _mm_numbers(text: str) -> list[float]:
    t = text.replace(",", ".")
    out = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*mm", t, flags=re.I)]
    if not out:  # plain "12" style keywords such as "Tape12"
        out = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)", t)]
    return out


def tape_width_of(m: Media) -> float | None:
    """Best guess at the tape width a media entry stands for."""
    if m.width_mm:
        return m.width_mm
    nums = _mm_numbers(m.key + " " + m.label)
    return nums[0] if nums else None


def pick_media(media: list, tape_mm: float) -> Media | None:
    """The entry that matches the tape width; prefer continuous / shortest ones."""
    best, best_score = None, None
    for m in media:
        w = tape_width_of(m)
        if w is None or abs(w - tape_mm) > 1.6:      # 12 mm tape may be listed as 11.9 or 12.7
            continue
        text = (m.key + " " + m.label).lower()
        score = abs(w - tape_mm)
        if "custom" in text or "cont" in text or "auto" in text or "endless" in text:
            score -= 1                                # continuous tape entries first
        if m.length_mm:
            score += m.length_mm / 1000.0
        if best_score is None or score < best_score:
            best, best_score = m, score
    return best


# ------------------------------------------------------------------ public API

def list_printers() -> tuple[list[str], str | None]:
    """(printer names, default printer)."""
    try:
        return _win_list_printers() if IS_WIN else _cups_list_printers()
    except Exception:
        return [], None


def printer_info(name: str) -> PrinterInfo:
    return _win_printer_info(name) if IS_WIN else _cups_printer_info(name)


def print_labels(name: str, media_key: str | None, items: list, settings: lab.LabelSettings,
                 flip: bool = False, title: str = "Labels") -> str:
    """Print built labels. media_key None = pick automatically. Returns a status message."""
    if not items:
        raise ValueError("No labels to print")
    info = printer_info(name)
    media = None
    if media_key:
        media = next((m for m in info.media if m.key == media_key), None)
    if media is None:
        media = pick_media(info.media, settings.tape_mm)
    if IS_WIN:
        return _win_print(name, media, items, settings, flip, title)
    return _cups_print(name, info, media, items, settings, flip, title)


# ------------------------------------------------------------------ CUPS (macOS / Linux)

def _run(args: list[str]) -> str:
    r = subprocess.run(args, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{args[0]} failed")
    return r.stdout


def _cups_list_printers():
    names = [ln.strip() for ln in _run(["lpstat", "-e"]).splitlines() if ln.strip()]
    default = None
    try:
        m = re.search(r":\s*(\S+)\s*$", _run(["lpstat", "-d"]).strip())
        default = m.group(1) if m else None
    except Exception:
        pass
    return names, default


def _cups_printer_info(name: str) -> PrinterInfo:
    out = _run(["lpoptions", "-p", name, "-l"])
    choices, option = [], "PageSize"
    for line in out.splitlines():
        key, _, rest = line.partition(":")
        opt = key.split("/")[0].strip()
        if opt in ("PageSize", "media") and rest.strip():
            option = opt
            choices = rest.split()
            if opt == "PageSize":
                break
    custom = any(c.lstrip("*").startswith("Custom.") for c in choices)
    media = []
    for c in choices:
        c = c.lstrip("*")
        if c.startswith("Custom."):
            continue
        media.append(Media(c, c.replace("_", " "), None, None))
    return PrinterInfo(media, custom, option)


def _cups_print(name, info: PrinterInfo, media, items, s, flip, title) -> str:
    rotate = 270 if flip else 90     # tape runs lengthwise: page is <tape> wide, <length> tall
    common = ["-o", "print-scaling=none", "-o", "fit-to-page=false", "-t", title]
    sent = 0
    tmp = tempfile.mkdtemp(prefix="labels-")
    if info.custom:
        # Exact size per label, one job each (a P-Touch cuts between jobs).
        for i, L in enumerate(items):
            path = os.path.join(tmp, f"label-{i + 1}.pdf")
            with open(path, "wb") as f:
                f.write(lab.labels_to_pdf([L], rotate=rotate))
            size = f"Custom.{_n(L.height_mm)}x{_n(L.width_mm)}mm"
            _run(["lp", "-d", name, "-o", f"{info.option}={size}"] + common + [path])
            sent += 1
        return f"Sent {sent} label(s) to {name} at {_n(s.tape_mm)} mm tape width, each at its exact length."
    if media is None:
        raise RuntimeError(
            f"The driver for {name} lists no paper size for {_n(s.tape_mm)} mm tape. "
            f"Pick the tape size under “Tape size (driver)”, or check that this is the P-Touch printer.")
    path = os.path.join(tmp, "labels.pdf")
    with open(path, "wb") as f:
        f.write(lab.labels_to_pdf(items, rotate=rotate))
    _run(["lp", "-d", name, "-o", f"{info.option}={media.key}"] + common + [path])
    return f"Sent {len(items)} label(s) to {name} using the driver's “{media.label}” size."


def _n(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------ Windows (GDI)

if IS_WIN:
    import ctypes
    from ctypes import wintypes

    winspool = ctypes.WinDLL("winspool.drv")
    gdi32 = ctypes.WinDLL("gdi32")
    user32 = ctypes.WinDLL("user32")

    class DEVMODEW(ctypes.Structure):
        _fields_ = [
            ("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD),
            ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD),
            ("dmFields", wintypes.DWORD), ("dmOrientation", ctypes.c_short), ("dmPaperSize", ctypes.c_short),
            ("dmPaperLength", ctypes.c_short), ("dmPaperWidth", ctypes.c_short), ("dmScale", ctypes.c_short),
            ("dmCopies", ctypes.c_short), ("dmDefaultSource", ctypes.c_short), ("dmPrintQuality", ctypes.c_short),
            ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
            ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short), ("dmFormName", wintypes.WCHAR * 32),
            ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD), ("dmPelsWidth", wintypes.DWORD),
            ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
            ("dmDisplayFrequency", wintypes.DWORD), ("dmICMMethod", wintypes.DWORD),
            ("dmICMIntent", wintypes.DWORD), ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
            ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
            ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]

    class PRINTER_INFO_4W(ctypes.Structure):
        _fields_ = [("pPrinterName", wintypes.LPWSTR), ("pServerName", wintypes.LPWSTR),
                    ("Attributes", wintypes.DWORD)]

    class PRINTER_INFO_5W(ctypes.Structure):
        _fields_ = [("pPrinterName", wintypes.LPWSTR), ("pPortName", wintypes.LPWSTR),
                    ("Attributes", wintypes.DWORD), ("DeviceNotSelectedTimeout", wintypes.DWORD),
                    ("TransmissionRetryTimeout", wintypes.DWORD)]

    class DOCINFOW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_int), ("lpszDocName", wintypes.LPCWSTR),
                    ("lpszOutput", wintypes.LPCWSTR), ("lpszDatatype", wintypes.LPCWSTR),
                    ("fwType", wintypes.DWORD)]

    def _sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)
        return fn

    HANDLE = wintypes.HANDLE
    _EnumPrinters = _sig(winspool.EnumPrintersW, wintypes.BOOL, wintypes.DWORD, wintypes.LPWSTR, wintypes.DWORD,
                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                         ctypes.POINTER(wintypes.DWORD))
    _GetDefaultPrinter = _sig(winspool.GetDefaultPrinterW, wintypes.BOOL, wintypes.LPWSTR,
                              ctypes.POINTER(wintypes.DWORD))
    _OpenPrinter = _sig(winspool.OpenPrinterW, wintypes.BOOL, wintypes.LPWSTR, ctypes.POINTER(HANDLE),
                        ctypes.c_void_p)
    _ClosePrinter = _sig(winspool.ClosePrinter, wintypes.BOOL, HANDLE)
    _GetPrinter = _sig(winspool.GetPrinterW, wintypes.BOOL, HANDLE, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    _DocumentProperties = _sig(winspool.DocumentPropertiesW, ctypes.c_long, wintypes.HWND, HANDLE,
                               wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD)
    _DeviceCapabilities = _sig(winspool.DeviceCapabilitiesW, ctypes.c_int, wintypes.LPCWSTR, wintypes.LPCWSTR,
                               wintypes.WORD, ctypes.c_void_p, ctypes.c_void_p)
    _CreateDC = _sig(gdi32.CreateDCW, wintypes.HDC, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                     ctypes.c_void_p)
    _ResetDC = _sig(gdi32.ResetDCW, wintypes.HDC, wintypes.HDC, ctypes.c_void_p)
    _DeleteDC = _sig(gdi32.DeleteDC, wintypes.BOOL, wintypes.HDC)
    _StartDoc = _sig(gdi32.StartDocW, ctypes.c_int, wintypes.HDC, ctypes.POINTER(DOCINFOW))
    _EndDoc = _sig(gdi32.EndDoc, ctypes.c_int, wintypes.HDC)
    _AbortDoc = _sig(gdi32.AbortDoc, ctypes.c_int, wintypes.HDC)
    _StartPage = _sig(gdi32.StartPage, ctypes.c_int, wintypes.HDC)
    _EndPage = _sig(gdi32.EndPage, ctypes.c_int, wintypes.HDC)
    _GetDeviceCaps = _sig(gdi32.GetDeviceCaps, ctypes.c_int, wintypes.HDC, ctypes.c_int)
    _GetStockObject = _sig(gdi32.GetStockObject, wintypes.HGDIOBJ, ctypes.c_int)
    _SelectObject = _sig(gdi32.SelectObject, wintypes.HGDIOBJ, wintypes.HDC, wintypes.HGDIOBJ)
    _DeleteObject = _sig(gdi32.DeleteObject, wintypes.BOOL, wintypes.HGDIOBJ)
    _CreateFont = _sig(gdi32.CreateFontW, wintypes.HFONT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                       wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR)
    _SetBkMode = _sig(gdi32.SetBkMode, ctypes.c_int, wintypes.HDC, ctypes.c_int)
    _SetTextAlign = _sig(gdi32.SetTextAlign, wintypes.UINT, wintypes.HDC, wintypes.UINT)
    _SetTextColor = _sig(gdi32.SetTextColor, wintypes.COLORREF, wintypes.HDC, wintypes.COLORREF)
    _TextOut = _sig(gdi32.TextOutW, wintypes.BOOL, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR,
                    ctypes.c_int)
    _FillRect = _sig(user32.FillRect, ctypes.c_int, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH)

    DM_ORIENTATION, DM_PAPERSIZE, DM_PAPERLENGTH, DM_PAPERWIDTH = 0x1, 0x2, 0x4, 0x8
    DMORIENT_LANDSCAPE = 2
    DM_OUT_BUFFER, DM_IN_BUFFER = 2, 8
    DC_PAPERS, DC_PAPERSIZE, DC_PAPERNAMES = 2, 3, 16
    LOGPIXELSX, LOGPIXELSY = 88, 90
    PHYSICALWIDTH, PHYSICALHEIGHT, PHYSICALOFFSETX, PHYSICALOFFSETY = 110, 111, 112, 113
    BLACK_BRUSH, TRANSPARENT, TA_BASELINE = 4, 1, 24


def _win_list_printers():
    flags = 2 | 4   # local + network connections
    needed, count = wintypes.DWORD(), wintypes.DWORD()
    _EnumPrinters(flags, None, 4, None, 0, ctypes.byref(needed), ctypes.byref(count))
    buf = ctypes.create_string_buffer(needed.value or 1)
    if not _EnumPrinters(flags, None, 4, buf, needed, ctypes.byref(needed), ctypes.byref(count)):
        raise ctypes.WinError()
    arr = ctypes.cast(buf, ctypes.POINTER(PRINTER_INFO_4W))
    names = [arr[i].pPrinterName for i in range(count.value)]
    size = wintypes.DWORD(0)
    _GetDefaultPrinter(None, ctypes.byref(size))
    default = None
    if size.value:
        b = ctypes.create_unicode_buffer(size.value)
        if _GetDefaultPrinter(b, ctypes.byref(size)):
            default = b.value
    return names, default


def _win_open(name):
    h = HANDLE()
    if not _OpenPrinter(name, ctypes.byref(h), None):
        raise ctypes.WinError()
    return h


def _win_port(name):
    h = _win_open(name)
    try:
        need = wintypes.DWORD()
        _GetPrinter(h, 5, None, 0, ctypes.byref(need))
        buf = ctypes.create_string_buffer(need.value or 1)
        if not _GetPrinter(h, 5, buf, need, ctypes.byref(need)):
            return None
        return ctypes.cast(buf, ctypes.POINTER(PRINTER_INFO_5W))[0].pPortName
    finally:
        _ClosePrinter(h)


def _win_printer_info(name: str) -> PrinterInfo:
    port = _win_port(name)
    n = _DeviceCapabilities(name, port, DC_PAPERS, None, None)
    if n <= 0:
        return PrinterInfo([], False)
    ids = (wintypes.WORD * n)()
    _DeviceCapabilities(name, port, DC_PAPERS, ids, None)
    names = ctypes.create_unicode_buffer(64 * n + 1)
    _DeviceCapabilities(name, port, DC_PAPERNAMES, names, None)
    sizes = (wintypes.POINT * n)()
    _DeviceCapabilities(name, port, DC_PAPERSIZE, sizes, None)
    raw = ctypes.wstring_at(ctypes.addressof(names), 64 * n)
    media = []
    for i in range(n):
        label = raw[i * 64:(i + 1) * 64].split("\0", 1)[0].strip()
        w, l = sizes[i].x / 10.0, sizes[i].y / 10.0
        media.append(Media(str(ids[i]), label or f"Paper {ids[i]}", min(w, l) or None, max(w, l) or None))
    return PrinterInfo(media, False)


def _win_devmode(name: str, paper_id: int | None, tape_mm: float, length_mm: float):
    """DEVMODE for one label, merged and validated by the driver. Returns (buffer, devmode)."""
    h = _win_open(name)
    try:
        size = _DocumentProperties(None, h, name, None, None, 0)
        if size <= 0:
            raise RuntimeError("The printer driver did not return its settings.")
        buf = ctypes.create_string_buffer(size)
        if _DocumentProperties(None, h, name, buf, None, DM_OUT_BUFFER) < 0:
            raise RuntimeError("Could not read the printer driver settings.")
        dm = DEVMODEW.from_buffer(buf)
        dm.dmFields |= DM_ORIENTATION | DM_PAPERLENGTH | DM_PAPERWIDTH
        dm.dmOrientation = DMORIENT_LANDSCAPE
        if paper_id is not None:
            dm.dmFields |= DM_PAPERSIZE
            dm.dmPaperSize = paper_id
        dm.dmPaperWidth = int(round(tape_mm * 10))      # tenths of a millimetre
        dm.dmPaperLength = int(round(length_mm * 10))
        out = ctypes.create_string_buffer(size)
        if _DocumentProperties(None, h, name, out, buf, DM_IN_BUFFER | DM_OUT_BUFFER) < 0:
            raise RuntimeError("The printer driver rejected the label size.")
        return out, DEVMODEW.from_buffer(out)
    finally:
        _ClosePrinter(h)


def labels_font_face() -> str:
    """The typeface Windows printing draws label text in: the bundled Lexend, as in the PDF."""
    return fonts.FAMILY if fonts.register() else "Arial"


def _win_draw(hdc, L: lab.Label, flip: bool, tape_mm: float):
    dpx, dpy = _GetDeviceCaps(hdc, LOGPIXELSX), _GetDeviceCaps(hdc, LOGPIXELSY)
    offx, offy = _GetDeviceCaps(hdc, PHYSICALOFFSETX), _GetDeviceCaps(hdc, PHYSICALOFFSETY)
    phys_h_mm = _GetDeviceCaps(hdc, PHYSICALHEIGHT) / dpy * 25.4
    phys_w_mm = _GetDeviceCaps(hdc, PHYSICALWIDTH) / dpx * 25.4
    # centre the tape-sized design on the page the driver actually gave us
    sx = max(0.0, (phys_w_mm - L.width_mm) / 2.0)
    sy = (phys_h_mm - L.height_mm) / 2.0

    def X(mm):
        return int(round((mm + sx) / 25.4 * dpx)) - offx

    def Y(mm):
        return int(round((mm + sy) / 25.4 * dpy)) - offy

    W, H = L.width_mm, L.height_mm
    brush = _GetStockObject(BLACK_BRUSH)
    for (x, y, w, h) in L.rects:
        if flip:
            x, y = W - x - w, H - y - h
        r = wintypes.RECT(X(x), Y(y), X(x + w), Y(y + h))
        _FillRect(hdc, ctypes.byref(r), brush)
    _SetBkMode(hdc, TRANSPARENT)
    _SetTextAlign(hdc, TA_BASELINE)
    _SetTextColor(hdc, 0)
    face = labels_font_face()
    for (x, base, size, bold, txt) in L.texts:
        height = -int(round(size / 72.0 * dpy))
        angle = 1800 if flip else 0
        font = _CreateFont(height, 0, angle, angle, 700 if bold else 400, 0, 0, 0, 1, 0, 0, 4, 0, face)
        old = _SelectObject(hdc, font)
        if flip:
            x, base = W - x, H - base
        _TextOut(hdc, X(x), Y(base), txt, len(txt))
        _SelectObject(hdc, old)
        _DeleteObject(font)


def _win_print(name, media, items, s, flip, title) -> str:
    paper_id = int(media.key) if media else None
    first_buf, first_dm = _win_devmode(name, paper_id, s.tape_mm, items[0].width_mm)
    hdc = _CreateDC("WINSPOOL", name, None, ctypes.addressof(first_buf))
    if not hdc:
        raise ctypes.WinError()
    accepted = []
    try:
        di = DOCINFOW(ctypes.sizeof(DOCINFOW), title, None, None, 0)
        if _StartDoc(hdc, ctypes.byref(di)) <= 0:
            raise ctypes.WinError()
        try:
            for i, L in enumerate(items):
                buf, dm = (first_buf, first_dm) if i == 0 else _win_devmode(name, paper_id, s.tape_mm, L.width_mm)
                if i:
                    _ResetDC(hdc, ctypes.addressof(buf))
                accepted.append(dm.dmPaperLength / 10.0)
                if _StartPage(hdc) <= 0:
                    raise ctypes.WinError()
                _win_draw(hdc, L, flip, s.tape_mm)
                if _EndPage(hdc) <= 0:
                    raise ctypes.WinError()
        except Exception:
            _AbortDoc(hdc)
            raise
        _EndDoc(hdc)
    finally:
        _DeleteDC(hdc)
    msg = f"Sent {len(items)} label(s) to {name}"
    msg += f" on “{media.label}”." if media else "."
    if any(a and abs(a - L.width_mm) > 1.0 for a, L in zip(accepted, items)):
        msg += (" Note: the driver did not accept the exact label length, so labels may have extra "
                "blank tape. Set the driver's length to Auto in its Printing Preferences.")
    return msg


# ------------------------------------------------------------------ diagnostics

def diagnostics(name: str, tape_mm: float, length_mm: float, media_key: str | None = None) -> str:
    """Plain-text report of what the driver offers and accepts. Prints nothing."""
    import platform
    out = ["Audio Inventory printer report", f"System: {platform.platform()}  Python {platform.python_version()}",
           f"Printer: {name}", f"Tape width: {tape_mm:g} mm   Label length tested: {length_mm:.1f} mm", ""]
    try:
        info = printer_info(name)
    except Exception as e:
        return "\n".join(out + [f"Could not read driver sizes: {e!r}"])
    chosen = next((m for m in info.media if m.key == media_key), None) if media_key else None
    auto = pick_media(info.media, tape_mm)
    media = chosen or auto
    out.append(f"Custom sizes supported: {info.custom}")
    out.append(f"Size used: {media.label + ' (id ' + media.key + ')' if media else 'none found'}"
               f"{'  [chosen by hand]' if chosen else '  [automatic]'}")
    out.append("")
    out.append(f"Driver sizes ({len(info.media)}):")
    for m in info.media:
        dims = f"{m.width_mm:g} x {m.length_mm:g} mm" if m.width_mm and m.length_mm else ""
        out.append(f"  {m.key:>8}  {m.label}  {dims}")
    if IS_WIN:
        out.append("")
        try:
            buf, dm = _win_devmode(name, int(media.key) if media else None, tape_mm, length_mm)
            out.append("Driver accepted (DEVMODE after validation):")
            out.append(f"  dmPaperSize={dm.dmPaperSize}  dmPaperWidth={dm.dmPaperWidth / 10:g} mm  "
                       f"dmPaperLength={dm.dmPaperLength / 10:g} mm  dmOrientation={dm.dmOrientation}  "
                       f"dmFields=0x{dm.dmFields:x}  dmFormName={dm.dmFormName!r}  "
                       f"driverExtra={dm.dmDriverExtra}")
            hdc = _CreateDC("WINSPOOL", name, None, ctypes.addressof(buf))
            if hdc:
                try:
                    dx, dy = _GetDeviceCaps(hdc, LOGPIXELSX), _GetDeviceCaps(hdc, LOGPIXELSY)
                    pw, ph = _GetDeviceCaps(hdc, PHYSICALWIDTH), _GetDeviceCaps(hdc, PHYSICALHEIGHT)
                    ox, oy = _GetDeviceCaps(hdc, PHYSICALOFFSETX), _GetDeviceCaps(hdc, PHYSICALOFFSETY)
                    hr, vr = _GetDeviceCaps(hdc, 8), _GetDeviceCaps(hdc, 10)
                    out.append(f"  page {pw / dx * 25.4:.1f} x {ph / dy * 25.4:.1f} mm at {dx}x{dy} dpi; "
                               f"printable {hr / dx * 25.4:.1f} x {vr / dy * 25.4:.1f} mm, "
                               f"offset {ox / dx * 25.4:.1f}, {oy / dy * 25.4:.1f} mm")
                finally:
                    _DeleteDC(hdc)
            else:
                out.append("  CreateDC failed")
        except Exception as e:
            out.append(f"DEVMODE check failed: {e!r}")
    else:
        try:
            out += ["", "lpoptions:", _run(["lpoptions", "-p", name, "-l"]).strip()]
        except Exception as e:
            out.append(f"lpoptions failed: {e!r}")
    return "\n".join(out)
