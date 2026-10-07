"""Procedural surface textures for the Paper & Pie module and its reference renders (run on m071).

    python3 prep_textures.py      (needs numpy + Pillow)

Writes next to this file (all generated here, no external sources):
  tex_pavers.jpg      300 mm square concrete pavers (4 x 4 m tile, 13 x 13 pavers), grey-beige with
                      per-paver tone shifts, chipped arrises and dark joints, as on the 100 Feet Road
                      footpath in the photos
  tex_tactile.jpg     the same pavers with truncated-dome warning studs (the tactile strip)
  tex_grime.png       RGBA soot / splash grime rising from the foot of a white wall (alpha only at
                      the bottom), for decals along plinths, planters and parapets
  tex_streaks.png     RGBA rain streaks running down from a top edge (sign band, parapet coping)
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
RNG = np.random.default_rng(842)


def _noise(h, w, scale, octaves=4):
    out = np.zeros((h, w), np.float32)
    amp = 1.0
    for o in range(octaves):
        s = max(1, int(scale / (2 ** o)))
        small = RNG.random((h // s + 2, w // s + 2)).astype(np.float32)
        img = Image.fromarray((small * 255).astype(np.uint8)).resize((w + 2 * s, h + 2 * s), Image.BICUBIC)
        out += amp * (np.asarray(img, np.float32)[s:s + h, s:s + w] / 255 - 0.5)
        amp *= 0.5
    return out


def pavers(path, tactile=False, px=2048, n=13):
    cell = px / n
    base = np.array([176, 169, 158], np.float32)  # grey-beige concrete
    img = np.zeros((px, px, 3), np.float32)
    grain = _noise(px, px, 6, 3) * 22 + _noise(px, px, 90, 3) * 16
    for i in range(n):
        for j in range(n):
            y0, y1 = int(i * cell), int((i + 1) * cell)
            x0, x1 = int(j * cell), int((j + 1) * cell)
            tone = base * RNG.uniform(0.86, 1.08) + RNG.normal(0, 3, 3)
            img[y0:y1, x0:x1] = tone
    img += grain[..., None]
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    joint = (92, 88, 82)
    for k in range(n + 1):
        c = int(k * cell)
        d.line([(0, c), (px, c)], fill=joint, width=5)
        d.line([(c, 0), (c, px)], fill=joint, width=5)
    if tactile:
        r = cell * 0.075
        for i in range(n):
            for j in range(n):
                for a in range(4):
                    for b in range(4):
                        cx = j * cell + cell * (0.18 + a * 0.213)
                        cy = i * cell + cell * (0.18 + b * 0.213)
                        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(150, 144, 134))
                        d.ellipse((cx - r * 0.6, cy - r * 0.9, cx + r * 0.3, cy - r * 0.1), fill=(196, 190, 180))
    # scattered chips, gum spots and a few oil stains
    for _ in range(260):
        x, y = RNG.uniform(0, px, 2)
        s = RNG.uniform(2, 7)
        d.ellipse((x - s, y - s, x + s, y + s), fill=tuple(int(v) for v in RNG.uniform(70, 110, 3)))
    im = im.filter(ImageFilter.GaussianBlur(0.7))
    stains = Image.new("L", (px, px), 0)
    ds = ImageDraw.Draw(stains)
    for _ in range(9):
        x, y = RNG.uniform(0, px, 2)
        s = RNG.uniform(40, 160)
        ds.ellipse((x - s, y - s * 0.7, x + s, y + s * 0.7), fill=int(RNG.uniform(25, 60)))
    stains = stains.filter(ImageFilter.GaussianBlur(40))
    dark = Image.new("RGB", (px, px), (70, 64, 58))
    im = Image.composite(dark, im, stains)
    im.save(path, quality=88)
    print("pavers", path.name, im.size)


def grime(path, w=2048, h=512):
    """Alpha rises toward the bottom, broken up by splash noise and vertical smears."""
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]  # 0 top .. 1 bottom
    ramp = np.clip((y - 0.35) / 0.65, 0, 1) ** 1.8
    n = _noise(h, w, 64, 5) * 1.4 + _noise(h, w, 8, 2) * 0.6
    smear = _noise(1, w, 24, 3).repeat(h, 0) * 1.2
    a = np.clip(ramp * (0.55 + n + smear * (1 - ramp)), 0, 1) * 0.55
    a[-10:] = np.maximum(a[-10:], 0.5)  # damp line right at the foot
    rgb = np.zeros((h, w, 3), np.float32) + np.array([74, 66, 56], np.float32)
    rgb += _noise(h, w, 40, 3)[..., None] * 30
    out = np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(path)
    print("grime", path.name, (w, h))


def streaks(path, w=2048, h=512):
    """Thin grey rain streaks hanging from the top edge, fading and thinning with length."""
    a = np.zeros((h, w), np.float32)
    x = 0
    while x < w:
        width = int(RNG.uniform(3, 16))
        length = RNG.uniform(0.15, 0.95) * h
        strength = RNG.uniform(0.08, 0.35)
        ys = np.arange(h, dtype=np.float32)
        fade = np.clip(1 - ys / length, 0, 1) ** 1.3
        a[:, x:x + width] = np.maximum(a[:, x:x + width], (fade * strength)[:, None])
        x += int(RNG.uniform(6, 40))
    a[:6] = 0.35
    img = Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5))
    a = np.asarray(img, np.float32) / 255 * (0.8 + _noise(h, w, 30, 3))
    rgb = np.zeros((h, w, 3), np.float32) + np.array([96, 92, 86], np.float32)
    out = np.dstack([rgb, np.clip(a, 0, 1) * 255]).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(path)
    print("streaks", path.name, (w, h))


def main():
    pavers(HERE / "tex_pavers.jpg")
    pavers(HERE / "tex_tactile.jpg", tactile=True)
    grime(HERE / "tex_grime.png")
    streaks(HERE / "tex_streaks.png")


main()
