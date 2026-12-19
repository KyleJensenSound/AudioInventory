"""The app's typeface, Lexend, which ships inside the app (SIL Open Font License; see fonts/OFL.txt).

register() makes the bundled font files usable by this process only, without installing
them on the computer: Tk's windows, Windows printing and so on then find "Lexend" by name.
TrueTypeMetrics reads the glyph widths the label layout and PDF output need.
"""
from __future__ import annotations

import os
import struct
import sys
import threading
from functools import lru_cache

FAMILY = "Lexend"
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FILES = {   # weight -> file
    400: "Lexend-Regular.ttf",
    600: "Lexend-SemiBold.ttf",
    700: "Lexend-Bold.ttf",
}

_lock = threading.Lock()
_registered: bool | None = None


def path(weight: int = 400) -> str:
    return os.path.join(FONT_DIR, FILES[weight])


@lru_cache(maxsize=None)
def data(weight: int = 400) -> bytes:
    with open(path(weight), "rb") as f:
        return f.read()


def register() -> bool:
    """Make the bundled fonts available to this process. Safe to call more than once."""
    global _registered
    with _lock:
        if _registered is None:
            try:
                files = [path(w) for w in sorted(FILES) if os.path.exists(path(w))]
                if not files:
                    _registered = False
                elif sys.platform.startswith("win"):
                    _registered = _register_windows(files)
                elif sys.platform == "darwin":
                    _registered = _register_mac(files)
                else:
                    _registered = _register_fontconfig(files)
            except Exception:
                _registered = False
        return _registered


def _register_windows(files: list[str]) -> bool:
    import ctypes
    from ctypes import wintypes
    FR_PRIVATE = 0x10                      # for this process only; gone when it exits
    add = ctypes.windll.gdi32.AddFontResourceExW
    add.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPVOID]
    add.restype = ctypes.c_int
    return all([add(f, FR_PRIVATE, None) > 0 for f in files])


def _register_mac(files: list[str]) -> bool:
    import ctypes
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ct = ctypes.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long,
                                                           ctypes.c_bool]
    cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    ct.CTFontManagerRegisterFontsForURL.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    ct.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool
    kCTFontManagerScopeProcess = 1
    ok = True
    for f in files:
        raw = os.fsencode(f)
        url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
        if not url:
            ok = False
            continue
        try:
            ok = bool(ct.CTFontManagerRegisterFontsForURL(url, kCTFontManagerScopeProcess, None)) and ok
        finally:
            cf.CFRelease(url)
    return ok


def _register_fontconfig(files: list[str]) -> bool:
    # Tk draws text with Xft, which takes its fonts from fontconfig: add ours to this process's set.
    import ctypes
    fc = ctypes.CDLL("libfontconfig.so.1")
    fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    fc.FcConfigAppFontAddFile.restype = ctypes.c_int
    return all([fc.FcConfigAppFontAddFile(None, os.fsencode(f)) for f in files])


# ------------------------------------------------------------------ metrics

class TrueTypeMetrics:
    """Advance widths and the few header values a PDF font descriptor needs, from a .ttf file."""

    def __init__(self, raw: bytes):
        num = struct.unpack_from(">H", raw, 4)[0]
        tables = {}
        for i in range(num):
            tag, _, off, length = struct.unpack_from(">4sIII", raw, 12 + 16 * i)
            tables[tag.decode("latin-1")] = (off, length)

        def table(tag):
            if tag not in tables:
                raise ValueError(f"font has no {tag} table")
            return tables[tag][0]

        head = table("head")
        self.units_per_em = struct.unpack_from(">H", raw, head + 18)[0]
        self.bbox = struct.unpack_from(">hhhh", raw, head + 36)
        hhea = table("hhea")
        self.ascent, self.descent = struct.unpack_from(">hh", raw, hhea + 4)
        n_metrics = struct.unpack_from(">H", raw, hhea + 34)[0]
        hmtx = table("hmtx")
        advances = [struct.unpack_from(">H", raw, hmtx + 4 * i)[0] for i in range(n_metrics)]
        self._advances = advances
        self.cap_height = self.ascent
        if "OS/2" in tables:
            os2 = tables["OS/2"][0]
            version = struct.unpack_from(">H", raw, os2)[0]
            if version >= 2:
                self.cap_height = struct.unpack_from(">h", raw, os2 + 88)[0]
        name = self._postscript_name(raw, tables)
        self.postscript_name = name or "Lexend"
        self.cmap = self._read_cmap(raw, table("cmap"))

    def advance(self, glyph: int) -> int:
        a = self._advances
        return a[glyph] if glyph < len(a) else a[-1]

    def width(self, ch: str) -> float:
        """Advance width of a character in 1/1000 em."""
        g = self.cmap.get(ord(ch), 0)
        return self.advance(g) * 1000.0 / self.units_per_em

    def scaled(self, v: int) -> int:
        return int(round(v * 1000.0 / self.units_per_em))

    @staticmethod
    def _postscript_name(raw: bytes, tables: dict) -> str | None:
        if "name" not in tables:
            return None
        base = tables["name"][0]
        count, strings = struct.unpack_from(">HH", raw, base + 2)
        for i in range(count):
            pid, eid, lid, nid, length, off = struct.unpack_from(">HHHHHH", raw, base + 6 + 12 * i)
            if nid != 6:
                continue
            s = raw[base + strings + off: base + strings + off + length]
            return s.decode("utf-16-be" if pid in (0, 3) else "latin-1", "replace")
        return None

    @staticmethod
    def _read_cmap(raw: bytes, base: int) -> dict[int, int]:
        count = struct.unpack_from(">H", raw, base + 2)[0]
        best = None
        for i in range(count):
            pid, eid, off = struct.unpack_from(">HHI", raw, base + 4 + 8 * i)
            fmt = struct.unpack_from(">H", raw, base + off)[0]
            if fmt == 12 and (pid, eid) in ((3, 10), (0, 4), (0, 6)):
                best = (12, base + off)
                break
            if fmt == 4 and (pid, eid) in ((3, 1), (0, 3), (0, 4)) and best is None:
                best = (4, base + off)
        if best is None:
            raise ValueError("font has no Unicode character map")
        fmt, sub = best
        m: dict[int, int] = {}
        if fmt == 12:
            groups = struct.unpack_from(">I", raw, sub + 12)[0]
            for i in range(groups):
                start, end, glyph = struct.unpack_from(">III", raw, sub + 16 + 12 * i)
                for c in range(start, min(end, 0x10FFFF) + 1):
                    m[c] = glyph + c - start
            return m
        seg2 = struct.unpack_from(">H", raw, sub + 6)[0]
        segs = seg2 // 2
        ends = struct.unpack_from(">%dH" % segs, raw, sub + 14)
        starts = struct.unpack_from(">%dH" % segs, raw, sub + 16 + seg2)
        deltas = struct.unpack_from(">%dh" % segs, raw, sub + 16 + 2 * seg2)
        range_base = sub + 16 + 3 * seg2
        offsets = struct.unpack_from(">%dH" % segs, raw, range_base)
        for i in range(segs):
            for c in range(starts[i], ends[i] + 1):
                if c == 0xFFFF:
                    continue
                if offsets[i] == 0:
                    g = (c + deltas[i]) & 0xFFFF
                else:
                    at = range_base + 2 * i + offsets[i] + 2 * (c - starts[i])
                    g = struct.unpack_from(">H", raw, at)[0]
                    if g:
                        g = (g + deltas[i]) & 0xFFFF
                if g:
                    m[c] = g
        return m


@lru_cache(maxsize=None)
def metrics(weight: int = 400) -> TrueTypeMetrics:
    return TrueTypeMetrics(data(weight))
