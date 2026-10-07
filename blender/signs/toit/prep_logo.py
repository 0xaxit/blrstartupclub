"""Prep step (run once on m071, system python3 + Pillow): official Toit logo -> sign textures.

    cd ~/indiranagar/blender/signs/toit && python3 prep_logo.py

Input: logo_official.png, the official badge from toit.in (134 x 174 px, the largest
official raster published). Outputs, next to this file:

- logo_color.png: the official full-colour badge, Lanczos-upscaled x6 with an unsharp
  mask, cropped to its ink, 1024 px tall (RGBA).
- logo_sign.png: the same artwork as a sepia duotone. The hanging street sign at 298,
  100 Feet Road is a cream / dark-brown carved relief of this exact badge, so this is a
  recolour of the official art, not a redraw.
- logo_outline.json: the badge silhouette as a polygon in badge units (height 1.0,
  origin bottom-centre, x right, y up) for the cut-out sign board, plus the aspect.

The hanging street badge itself (tex_badge.png + badge_relief.json) comes from
make_badge_relief.py, which upscales the same official art as flat inks instead.

vtracer was tried on the x6 upscale but the source is too small: it adds ragged edge
slivers, so the textures stay raster (1024 px is ~4 px/cm on a 2.4 m sign).
"""

import json
import math
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

HERE = Path(__file__).resolve().parent
UPSCALE = 6
OUT_H = 1024
DARK = (52, 32, 22)  # carved lettering, rim
CREAM = (236, 222, 190)  # sign face
OUTLINE_RAYS = 96


def upscaled():
    im = Image.open(HERE / "logo_official.png").convert("RGBA")
    big = im.resize((im.width * UPSCALE, im.height * UPSCALE), Image.LANCZOS)
    big = big.filter(ImageFilter.UnsharpMask(radius=3, percent=120, threshold=2))
    big = big.crop(big.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox())
    w = round(big.width * OUT_H / big.height)
    return big.resize((w, OUT_H), Image.LANCZOS)


def sepia(img):
    lum = img.convert("RGB").convert("L")
    lum = lum.point(lambda v: round(255 * min(1.0, max(0.0, (v / 255 - 0.08) / 0.72)) ** 0.8))
    out = ImageOps.colorize(lum, black=DARK, white=CREAM).convert("RGBA")
    out.putalpha(img.getchannel("A"))
    return out


def outline(img):
    """Star-shaped silhouette: furthest opaque pixel along rays from the ink centroid."""
    alpha = img.getchannel("A")
    w, h = alpha.size
    px = alpha.load()
    inked = [(x, y) for y in range(0, h, 2) for x in range(0, w, 2) if px[x, y] > 128]
    cx = sum(p[0] for p in inked) / len(inked)
    cy = sum(p[1] for p in inked) / len(inked)
    pts = []
    for i in range(OUTLINE_RAYS):
        ang = math.tau * i / OUTLINE_RAYS
        dx, dy = math.cos(ang), -math.sin(ang)
        r, last = 0.0, 0.0
        while True:
            x, y = int(cx + dx * r), int(cy + dy * r)
            if not (0 <= x < w and 0 <= y < h):
                break
            if px[x, y] > 128:
                last = r
            r += 1.0
        ex, ey = cx + dx * last, cy + dy * last
        # badge units: height 1, origin bottom-centre, y up
        pts.append([round((ex - w / 2) / h, 4), round((h - ey) / h, 4)])
    return {"aspect": round(w / h, 4), "points": pts}


def main():
    color = upscaled()
    color.save(HERE / "logo_color.png", optimize=True)
    sepia(color).save(HERE / "logo_sign.png", optimize=True)
    (HERE / "logo_outline.json").write_text(json.dumps(outline(color)))
    print(f"logo {color.size}")


main()
