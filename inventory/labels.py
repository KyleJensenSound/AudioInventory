"""Label layout and PDF output for Brother P-Touch tape labels.

Each label becomes one PDF page whose height equals the tape width (e.g. 12 mm)
and whose length fits the content. Text is set in Lexend, the app's typeface,
which is embedded in the PDF so it prints the same everywhere.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field, asdict

from . import code128, fonts

PT_PER_MM = 72.0 / 25.4
MM_PER_PT = 25.4 / 72.0

# Default printable height per tape width (mm). P-Touch printers cannot print
# to the very edge of the tape; these values leave a safe margin.
TAPE_PRINT_HEIGHT = {6: 3.8, 9: 6.4, 12: 8.5, 18: 14.0, 24: 18.0}

TEXT_FONT = fonts.FAMILY


def _metrics(bold: bool) -> fonts.TrueTypeMetrics:
    return fonts.metrics(700 if bold else 400)


def text_width_mm(text: str, size_pt: float, bold: bool = False) -> float:
    m = _metrics(bold)
    # Measure what the PDF will actually show: characters outside Windows-1252 print as "?"
    shown = text.encode("cp1252", "replace").decode("cp1252")
    return sum(m.width(ch) for ch in shown) / 1000.0 * size_pt * MM_PER_PT


@dataclass
class LabelSettings:
    tape_mm: float = 12.0
    print_height_mm: float = 8.5
    layout: str = "side"          # "side" = barcode left, text right; "stacked" = text under barcode
    module_mm: float = 0.282      # narrowest bar; 0.282 mm = 2 dots at 180 dpi / 4 dots at 360 dpi
    margin_mm: float = 2.0        # blank tape before and after the label content
    max_text_mm: float = 40.0     # longest the text block may get before shrinking / wrapping
    name_pt: float = 9.0
    number_pt: float = 7.5
    show_name: bool = True
    show_number: bool = True
    show_barcode: bool = True

    @classmethod
    def from_dict(cls, d: dict) -> "LabelSettings":
        s = cls()
        for k, v in (d or {}).items():
            if hasattr(s, k):
                try:
                    setattr(s, k, type(getattr(s, k))(v))
                except (TypeError, ValueError):
                    pass
        return s

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Label:
    width_mm: float
    height_mm: float
    rects: list = field(default_factory=list)   # (x, y, w, h) in mm, y from top
    texts: list = field(default_factory=list)   # (x, baseline_y, size_pt, bold, text), y from top


def _fit_lines(text: str, max_w: float, max_pt: float, min_pt: float, max_lines: int,
               bold: bool) -> tuple[list[str], float]:
    """Shrink, then wrap, then truncate text so it fits in max_w mm."""
    text = " ".join(text.split())
    if not text:
        return [], max_pt
    size = max_pt
    while size >= min_pt:
        if text_width_mm(text, size, bold) <= max_w:
            return [text], size
        size -= 0.5
    # Wrap into up to max_lines lines at the largest size that fits.
    if max_lines > 1:
        size = max_pt
        while size >= min_pt - 0.5:
            lines = _wrap(text, max_w, size, bold)
            if len(lines) <= max_lines:
                return lines, size
            size -= 0.5
    size = max(min_pt - 0.5, 5.0)
    lines = _wrap(text, max_w, size, bold)[:max_lines]
    last = lines[-1]
    while last and text_width_mm(last + "…", size, bold) > max_w:
        last = last[:-1]
    lines[-1] = last.rstrip() + "…"
    return lines, size


def _wrap(text: str, max_w: float, size: float, bold: bool) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split(" "):
        trial = (cur + " " + word).strip()
        if text_width_mm(trial, size, bold) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    # A single word longer than the line is hard-broken.
    out: list[str] = []
    for ln in lines:
        while text_width_mm(ln, size, bold) > max_w and len(ln) > 1:
            cut = len(ln)
            while cut > 1 and text_width_mm(ln[:cut], size, bold) > max_w:
                cut -= 1
            out.append(ln[:cut])
            ln = ln[cut:]
        out.append(ln)
    return out


def _barcode_rects(value: str, x: float, y: float, h: float, module: float) -> tuple[list, float]:
    rects = []
    cx = x
    for i, w in enumerate(code128.encode(value)):
        if i % 2 == 0:
            rects.append((cx, y, w * module, h))
        cx += w * module
    return rects, cx - x


def build_label(number: str, name: str, s: LabelSettings) -> Label:
    """Lay out one label. number is encoded in the barcode; name is shown as text."""
    number = (number or "").strip()
    name = (name or "").strip()
    H = s.tape_mm
    ph = min(s.print_height_mm, H)
    top = (H - ph) / 2.0
    quiet = 10 * s.module_mm
    has_bar = s.show_barcode and bool(number)
    lead = max(s.margin_mm, quiet if has_bar else 0)
    rects: list = []
    texts: list = []
    line_gap = 1.12

    if s.layout == "stacked":
        line_pt = min(s.number_pt, max(5.0, ph * PT_PER_MM * 0.3))
        caption = " · ".join(p for p in ((number if s.show_number else ""),
                                          (name if s.show_name else "")) if p)
        caption_h = line_pt * MM_PER_PT * line_gap if caption else 0.0
        bar_h = ph - caption_h - (0.3 if caption else 0)
        bar_w = 0.0
        if has_bar:
            rects, bar_w = _barcode_rects(number, lead, top, bar_h, s.module_mm)
        text_lines, size = _fit_lines(caption, max(bar_w, s.max_text_mm) if has_bar else s.max_text_mm,
                                      line_pt, 5.0, 1, False) if caption else ([], line_pt)
        text_w = max((text_width_mm(t, size) for t in text_lines), default=0.0)
        content_w = max(bar_w, text_w)
        if text_lines:
            tx = lead + (content_w - text_w) / 2.0
            baseline = top + ph - size * MM_PER_PT * 0.22
            texts.append((tx, baseline, size, False, text_lines[0]))
        trail = max(s.margin_mm, quiet if has_bar else 0)
        width = lead + content_w + trail
        # centre barcode if the caption is wider
        if has_bar and text_w > bar_w:
            shift = (text_w - bar_w) / 2.0
            rects = [(x + shift, y, w, h) for (x, y, w, h) in rects]
        return Label(round(width, 3), H, rects, texts)

    # side-by-side layout
    bar_w = 0.0
    if has_bar:
        rects, bar_w = _barcode_rects(number, lead, top, ph, s.module_mm)
    x_text = lead + bar_w + (quiet if has_bar else 0)
    blocks: list[tuple[str, float, bool]] = []  # (text, size, bold)
    num_pt = s.number_pt if s.show_number and number else 0
    avail_h_pt = ph * PT_PER_MM
    if s.show_name and name:
        room_pt = avail_h_pt - num_pt * line_gap
        max_lines = 3 if room_pt >= 3 * 5.5 * line_gap else (2 if room_pt >= 2 * 5.5 * line_gap else 1)
        max_name = min(s.name_pt, room_pt / line_gap)
        lines, size = _fit_lines(name, s.max_text_mm, max_name, 6.0, max_lines, True)
        if len(lines) > 1 and size * line_gap * len(lines) > room_pt:
            size = room_pt / (line_gap * len(lines))
        blocks.extend((ln, size, True) for ln in lines)
    if num_pt:
        nl, nsize = _fit_lines(number, s.max_text_mm, num_pt, 5.0, 1, False)
        blocks.extend((ln, nsize, False) for ln in nl)
    total_pt = sum(sz * line_gap for _, sz, _ in blocks)
    y = top + (ph - total_pt * MM_PER_PT) / 2.0
    text_w = 0.0
    for txt, sz, bold in blocks:
        y += sz * line_gap * MM_PER_PT
        texts.append((x_text, y - sz * MM_PER_PT * 0.25, sz, bold, txt))
        text_w = max(text_w, text_width_mm(txt, sz, bold))
    width = x_text + text_w + s.margin_mm if blocks else lead + bar_w + max(s.margin_mm, quiet)
    return Label(round(width, 3), H, rects, texts)


# ---------------------------------------------------------------- PDF output

def _pdf_str(text: str) -> bytes:
    raw = text.encode("cp1252", "replace")
    return b"(" + raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _page_stream(label: Label) -> bytes:
    H = label.height_mm
    out = [b"0 g"]
    for (x, y, w, h) in label.rects:
        out.append(("%.3f %.3f %.3f %.3f re f" % (
            x * PT_PER_MM, (H - y - h) * PT_PER_MM, w * PT_PER_MM, h * PT_PER_MM)).encode())
    for (x, base, size, bold, txt) in label.texts:
        out.append(b"BT /%s %.2f Tf %.3f %.3f Td %s Tj ET" % (
            b"F2" if bold else b"F1", size, x * PT_PER_MM, (H - base) * PT_PER_MM, _pdf_str(txt)))
    return b"\n".join(out)


def _embed_font(add, bold: bool) -> int:
    """Add a TrueType font (the whole file, compressed) with Windows-1252 widths; returns its object number."""
    raw = fonts.data(700 if bold else 400)
    m = _metrics(bold)
    packed = zlib.compress(raw, 9)
    file_obj = add(b"<< /Length %d /Length1 %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (
        len(packed), len(raw), packed))
    name = m.postscript_name.encode("ascii", "replace")
    desc = add(b"<< /Type /FontDescriptor /FontName /%s /Flags 32 /FontBBox [%d %d %d %d] /ItalicAngle 0 "
               b"/Ascent %d /Descent %d /CapHeight %d /StemV %d /FontFile2 %d 0 R >>" % (
                   name, *(m.scaled(v) for v in m.bbox), m.scaled(m.ascent), m.scaled(m.descent),
                   m.scaled(m.cap_height), 140 if bold else 80, file_obj))
    chars = bytes(range(32, 256)).decode("cp1252", "replace")   # 5 unused codes decode to U+FFFD: width 0
    widths = b" ".join(b"%d" % round(m.width(ch)) if ch != "\ufffd" else b"0" for ch in chars)
    return add(b"<< /Type /Font /Subtype /TrueType /BaseFont /%s /FirstChar 32 /LastChar 255 /Widths [%s] "
               b"/Encoding /WinAnsiEncoding /FontDescriptor %d 0 R >>" % (name, widths, desc))


def labels_to_pdf(labels: list[Label], rotate: int = 0) -> bytes:
    """Write one page per label. Returns PDF bytes.

    rotate=0: landscape pages (label length wide, tape width tall).
    rotate=90 / 270: portrait pages (tape width wide, label length tall) with the
    design turned clockwise / anticlockwise, as tape printers feed lengthwise.
    rotate=180: landscape, upside down.
    """
    if rotate not in (0, 90, 180, 270):
        raise ValueError("rotate must be 0, 90, 180 or 270")
    if not labels:
        raise ValueError("No labels to print")
    objs: list[bytes] = []

    def add(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    catalog = add(b"")
    pages = add(b"")
    used = {bold for lab in labels for (_, _, _, bold, _) in lab.texts}
    f1 = _embed_font(add, False) if False in used else None
    f2 = _embed_font(add, True) if True in used else None
    font_refs = b" ".join(b"/%s %d 0 R" % (n, ref) for n, ref in ((b"F1", f1), (b"F2", f2)) if ref)
    kids = []
    for lab in labels:
        W, H = lab.width_mm * PT_PER_MM, lab.height_mm * PT_PER_MM
        matrix = {0: None, 90: (0, -1, 1, 0, 0, W), 180: (-1, 0, 0, -1, W, H), 270: (0, 1, -1, 0, H, 0)}[rotate]
        stream = _page_stream(lab)
        if matrix:
            stream = (b"%g %g %g %g %.3f %.3f cm\n" % matrix) + stream
        pw, ph = (H, W) if rotate in (90, 270) else (W, H)
        content = add(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        page = add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.3f %.3f] "
                   b"/Resources << /Font << %s >> >> /Contents %d 0 R >>" % (
                       pages, pw, ph, font_refs, content))
        kids.append(page)
    objs[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R /ViewerPreferences << /PrintScaling /None >> >>" % pages
    objs[pages - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids), len(kids))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, catalog, xref)
    return bytes(out)
