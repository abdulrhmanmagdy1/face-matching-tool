"""Generate assets/icon.ico and assets/icon.icns from the logo in assets/icon.svg.

    python packaging/make_icon.py

Pillow cannot read SVG, so the same shapes (32x32 viewBox) are drawn here.
Keep both in sync when the logo changes.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent.parent / "assets"
BLUE, WHITE = "#0165B4", "#FFFFFF"


def render(size, inset=0.0):
    """The logo at size x size px; inset is the transparent margin as a fraction of size."""
    big = size * 4  # supersample, then downscale for smooth edges
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    off = big * inset
    u = (big - 2 * off) / 32  # px per SVG unit
    d.rounded_rectangle([off, off, big - off, big - off], radius=7 * u, fill=BLUE)
    r, w = 6.5 * u, 2.5 * u
    for cx in (12, 20):
        x, y = off + cx * u, off + 16 * u
        d.ellipse([x - r - w / 2, y - r - w / 2, x + r + w / 2, y + r + w / 2], outline=WHITE, width=round(w))
    return img.resize((size, size), Image.LANCZOS)


def main():
    # Windows: full bleed. macOS: Apple's grid puts the shape at 824/1024 of the canvas.
    render(256).save(ASSETS / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    render(1024, inset=100 / 1024).save(ASSETS / "icon.icns")


if __name__ == "__main__":
    main()
