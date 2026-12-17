#!/usr/bin/env python3
"""Draw the Audio Inventory icon and write every size the app needs.

Bars that read both as a barcode and as an audio level meter, on the app's navy colour.
Needs Pillow (pip install pillow); only used when (re)making the icon, not by the app.

    python tools/make_icon.py
Writes icons/AudioInventory.ico (Windows), icons/AudioInventory.icns (macOS), icons/icon-1024.png,
and inventory/appicon.py (the PNGs the window and the web page use).
"""
import base64
import io
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAVY_TOP, NAVY_BOTTOM = (44, 62, 96), (20, 29, 45)
ACCENT = (255, 170, 51)
WHITE = (255, 255, 255)

# (relative width, relative height); the 5th bar is the accent "level" bar
BARS_FULL = [(2, .38), (1, .58), (1, .46), (3, .78), (1, .62), (2, .96), (1, .70), (3, .84), (1, .52), (2, .64), (1, .40)]
ACCENT_INDEX = {len(BARS_FULL): 5}

# small sizes are drawn on whole pixels so the gaps stay sharp: (bar width, gap, bar heights in px)
PIXEL_BARS = {
    16: (2, 1, [5, 9, 12, 8, 5]),
    20: (2, 1, [7, 11, 14, 10, 6]),
    24: (2, 2, [8, 13, 16, 12, 7]),
    32: (2, 2, [9, 15, 19, 22, 17, 13, 8]),
}


def draw(size: int, inset: float, bars, shadow: bool) -> Image.Image:
    """inset: margin around the rounded square as a fraction of the size (macOS wants about 10%)."""
    S = size * 4                                     # draw large, then shrink: smooth edges
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    m = int(S * inset)
    box = (m, m, S - m, S - m)
    side = S - 2 * m
    radius = int(side * 0.225)
    if shadow:
        sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((m, m + S // 64, S - m, S - m + S // 64), radius, fill=(0, 0, 0, 110))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(S / 60)))
    # vertical navy gradient inside the rounded square
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = min(1, max(0, (y - m) / side))
        gd.line([(0, y), (S, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)) + (255,))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # subtle top highlight
    hl = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hl).rounded_rectangle((m, m, S - m, m + side // 2), radius, fill=28)
    img.paste(Image.new("RGBA", (S, S), WHITE + (255,)), (0, 0), Image.composite(hl, Image.new("L", (S, S), 0), mask))
    # the bars, centred on the middle line like a level meter
    if not bars:
        return img.resize((size, size), Image.LANCZOS)
    units = sum(w for w, _ in bars) + (len(bars) - 1) * 1.0      # one unit gap between bars
    width = side * 0.62
    u = width / units
    x = (S - width) / 2
    cy = S / 2
    max_h = side * 0.56
    accent = ACCENT_INDEX.get(len(bars), -1)
    for i, (w, h) in enumerate(bars):
        bw, bh = w * u, h * max_h
        r = min(bw / 2, u * 0.45)
        d.rounded_rectangle((x, cy - bh / 2, x + bw, cy + bh / 2), r, fill=ACCENT if i == accent else WHITE)
        x += bw + u
    return img.resize((size, size), Image.LANCZOS)


def draw_pixel(size: int) -> Image.Image:
    """16-32 px: the same rounded square, bars placed on exact pixels with no blending."""
    img = draw(size, 0.03, [], shadow=False)
    bw, gap, heights = PIXEL_BARS[size]
    d = ImageDraw.Draw(img)
    total = len(heights) * bw + (len(heights) - 1) * gap
    x = (size - total) // 2
    mid = len(heights) // 2
    for i, h in enumerate(heights):
        top = (size - h) // 2
        d.rectangle((x, top, x + bw - 1, top + h - 1), fill=(ACCENT if i == mid else WHITE) + (255,))
        x += bw + gap
    return img


def png_bytes(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    return b.getvalue()


def main():
    icons = os.path.join(ROOT, "icons")
    os.makedirs(icons, exist_ok=True)
    # full-bleed version for Windows, the window icon and the web; padded version for macOS
    full = {s: draw_pixel(s) if s in PIXEL_BARS else draw(s, 0.03, BARS_FULL, shadow=False)
            for s in (16, 20, 24, 32, 40, 48, 64, 128, 180, 256)}
    full[256].save(os.path.join(icons, "AudioInventory.ico"), sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)],
                   append_images=[full[s] for s in (16, 20, 24, 32, 40, 48, 64, 128)])
    mac = draw(1024, 0.098, BARS_FULL, shadow=True)
    mac.save(os.path.join(icons, "icon-1024.png"))
    mac.save(os.path.join(icons, "AudioInventory.icns"))
    for s in (16, 32, 64, 256):
        full[s].save(os.path.join(icons, f"icon-{s}.png"))
    # apple-touch-icon: iOS rounds the corners itself, so give it a square, fully opaque image
    touch = draw(180, 0.0, BARS_FULL, shadow=False)
    bg = Image.new("RGBA", (180, 180), NAVY_BOTTOM + (255,))
    touch = Image.alpha_composite(bg, touch)
    data = {"ICON_16": full[16], "ICON_32": full[32], "ICON_64": full[64], "ICON_256": full[256], "TOUCH_180": touch}
    with open(os.path.join(ROOT, "inventory", "appicon.py"), "w", encoding="utf-8") as f:
        f.write('"""The application icon as PNG data (made by tools/make_icon.py; do not edit by hand).\n\n'
                'Kept in a Python module so it is always packaged with the app."""\n\n')
        for name, im in data.items():
            f.write(f'{name} = "{base64.b64encode(png_bytes(im)).decode()}"\n')
    print("Wrote icons/ and inventory/appicon.py")


if __name__ == "__main__":
    main()
