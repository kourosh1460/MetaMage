"""Generate the MetaMage app icon (squircle + sparkle) as .ico and .png."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "assets"
S = 1024
TOP = (10, 132, 255)      # iOS blue
BOTTOM = (94, 92, 230)    # iOS indigo


def squircle_mask(size: int, radius: int) -> Image.Image:
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [0, 0, size * 4 - 1, size * 4 - 1], radius=radius * 4, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def gradient(size: int) -> Image.Image:
    g = Image.new("RGB", (1, size))
    px = g.load()
    for y in range(size):
        t = y / (size - 1)
        px[0, y] = tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
    return g.resize((size, size), Image.BICUBIC)


def sparkle_pts(cx: float, cy: float, r: float, power: float = 3.0, steps: int = 900):
    """Astroid: four sharp points on the axes, concave sides between them."""
    pts = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        c, s = math.cos(t), math.sin(t)
        pts.append((cx + r * math.copysign(abs(c) ** power, c),
                    cy + r * math.copysign(abs(s) ** power, s)))
    return pts


def draw_mark(size: int, gap: float = 0.0) -> Image.Image:
    """White glyph layer. *gap* grows the sparkle cut-out around the frame."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([206, 306, 762, 726], radius=92,
                        outline=(255, 255, 255, 255), width=44)
    d.polygon([(276, 664), (410, 508), (506, 618), (588, 522), (712, 664)],
              fill=(255, 255, 255, 240))
    d.ellipse([304, 380, 388, 464], fill=(255, 255, 255, 240))
    return layer


def build() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)

    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    base.paste(gradient(S), (0, 0))
    alpha = squircle_mask(S, 232)
    base.putalpha(alpha)

    # very soft top sheen
    sheen = Image.new("L", (S, S), 0)
    ImageDraw.Draw(sheen).ellipse([-S * 0.4, -S * 1.05, S * 1.4, S * 0.40], fill=40)
    sheen = sheen.filter(ImageFilter.GaussianBlur(70))
    white = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    white.putalpha(Image.composite(sheen, Image.new("L", (S, S), 0), alpha))
    base = Image.alpha_composite(base, white)

    # frame + mountains, with the sparkles knocked out of them
    frame = draw_mark(S)
    cut = Image.new("L", (S, S), 0)
    dc = ImageDraw.Draw(cut)
    dc.polygon(sparkle_pts(772, 300, 300), fill=255)
    dc.polygon(sparkle_pts(902, 486, 150), fill=255)
    cut = cut.filter(ImageFilter.GaussianBlur(1.0))
    frame.putalpha(Image.composite(Image.new("L", (S, S), 0),
                                   frame.getchannel("A"), cut))

    sparks = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sparks)
    ds.polygon(sparkle_pts(772, 300, 240), fill=(255, 255, 255, 255))
    ds.polygon(sparkle_pts(902, 486, 106), fill=(255, 255, 255, 255))

    icon = Image.alpha_composite(base, Image.alpha_composite(frame, sparks))

    icon.save(OUT / "icon.png")
    icon.resize((512, 512), Image.LANCZOS).save(OUT / "icon_512.png")
    icon.resize((96, 96), Image.LANCZOS).save(OUT / "icon_96.png")
    ico = OUT / "icon.ico"
    icon.save(ico, sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    return ico


if __name__ == "__main__":
    print(build())
