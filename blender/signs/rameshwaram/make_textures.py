"""Painted textures for landmarks/rameshwaram.py (run on m071, plain Python + Pillow, after build_sign.py).

    python3 blender/signs/rameshwaram/make_textures.py

Writes, next to this file:
  tex_stone.png     1024 px tile = 6 m x 6 m of charcoal granite cladding: five 1.2 m courses of
                    slabs of varied width with staggered joints (ROW_JOINTS), each slab with its own
                    tone and vein speckle, thin pale grout.
  tex_wall.png      512 px tile = 4.8 m: the forecourt wall's large polished black panels (2.4 m).
  tex_band.png      512 px tile = 2 m: the name band's dark honed stone.
  tex_marigold_y/_w/_o.png  256 px tiles (0.25 m) of packed marigold heads / jasmine buds for garlands.
  tex_strand.png    256 px tile (0.66 m): banded marigold / jasmine garland strands and column sleeves.
  tex_relief.png    256 x 512 carved temple relief (the name band's end blocks), light grey stone.
  tex_valance.png   2048 x 256 px (4 m x 0.5 m) pleated marigold / jasmine valance with alpha.
  tex_rangoli.png   1024 px marigold-petal rangoli with alpha (entrance floor).
  tex_uplight.png   64 x 256 soft warm wash with alpha (above each uplight slot on the tower).
  tex_logo.png      1024 px official stacked lockup in gold on transparent (rasterised from the
                    extruded official SVG paths, halo_src.json), for the small forecourt board.
  halo_<key>.png    warm halo glow behind each halo-lit sign (mark, kn_line, en_line, the, ram,
                    cafe, kannada): the letters' silhouette dilated and blurred, amber with alpha.
                    Frame: the mesh's bbox padded by HALO_PAD x its width on every side.
  tex_menu.png      order-counter menu screens.
All art is procedural or rasterised from the official vector logo.
"""

import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
YELLOW = ((248, 214, 92), (242, 200, 64), (252, 228, 136), (238, 190, 56))  # pale lemon / cream marigold
WHITE = ((238, 234, 214), (226, 220, 196), (246, 244, 232))
ORANGE = ((236, 104, 14), (222, 84, 12), (244, 128, 24))
GOLD = (255, 192, 112)
HALO_PAD = 0.12


# Tower cladding layout, shared with landmarks/rameshwaram.py (ROW_JOINTS there; keep in sync): a 6 m
# tile of five 1.2 m courses, each course cut into slabs of varied width with its vertical joints
# staggered against the course below (joints are x positions mod 6 m).
ROW_H = 1.2
ROW_JOINTS = (
    (0.4, 1.7, 2.9, 4.3, 5.3),
    (0.0, 1.1, 2.3, 3.5, 4.8),
    (0.6, 1.6, 3.0, 4.1, 5.4),
    (0.2, 1.3, 2.4, 3.7, 4.7),
    (0.8, 2.0, 3.1, 4.4, 5.6),
)


def stone():
    """Charcoal granite cladding: courses of large slabs with varied widths and staggered vertical
    joints (ROW_JOINTS), each slab with its own tone, a faint vein and a soft top-to-bottom sheen, and
    thin lighter grout lines."""
    rng = random.Random(3)
    size = 1024
    ppm = size / 6.0
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    for r, joints in enumerate(ROW_JOINTS):
        z0, z1 = r * ROW_H, (r + 1) * ROW_H
        y0, y1 = int(size - z1 * ppm), int(size - z0 * ppm)
        edges = list(joints) + [joints[0] + 6.0]
        for a, b in zip(edges, edges[1:]):
            k = rng.randint(-13, 13)
            tint = rng.randint(-3, 5)  # some slabs a touch bluer, some warmer
            base = (82 + k - tint, 88 + k, 99 + k + tint)  # slate grey (reads mid slate under an overcast sky)
            for off in (-6.0, 0.0):  # the slab that wraps past the tile edge is drawn twice
                x0, x1 = int((a + off) * ppm), int((b + off) * ppm)
                if x1 < 0 or x0 > size:
                    continue
                d.rectangle((x0, y0, x1, y1), fill=base)
                for yy in range(y0, y1, 3):
                    t = (yy - y0) / max(1, y1 - y0)
                    c = int(6 * (1 - t))
                    d.line((x0, yy, x1, yy), fill=(base[0] + c, base[1] + c, base[2] + c))
                for _ in range(int(900 * (b - a))):
                    x, y = rng.randint(max(0, x0), min(size - 1, x1)), rng.randint(y0, y1 - 1)
                    v = rng.choice((-8, -4, 6, 10, 14))
                    d.point((x, y), fill=(base[0] + v, base[1] + v, base[2] + v))
                vx, vy = rng.randint(x0, x1), rng.randint(y0, y1)
                pts = []
                for _s in range(8):
                    vx += rng.randint(-20, 30)
                    vy += rng.randint(-8, 8)
                    pts.append((vx, vy))
                d.line(pts, fill=(base[0] + 8, base[1] + 8, base[2] + 9), width=1)
    img = img.filter(ImageFilter.GaussianBlur(0.7))
    d = ImageDraw.Draw(img)
    grout = (156, 158, 162)
    for r, joints in enumerate(ROW_JOINTS):
        y0, y1 = int(size - (r + 1) * ROW_H * ppm), int(size - r * ROW_H * ppm)
        d.rectangle((0, y0 - 1, size, y0 + 1), fill=grout)
        for j in joints:
            x = int(j * ppm)
            d.rectangle((x - 1, y0, x + 1, y1), fill=grout)
    d.rectangle((0, size - 2, size, size), fill=grout)
    img.save(HERE / "tex_stone.png")


def wall():
    rng = random.Random(5)
    size = 512
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    half = size // 2
    for i in range(2):
        for j in range(2):
            k = rng.randint(-4, 4)
            base = (22 + k, 23 + k, 26 + k)
            d.rectangle((i * half, j * half, i * half + half, j * half + half), fill=base)
            for _ in range(1500):
                x, y = rng.randint(i * half, i * half + half - 1), rng.randint(j * half, j * half + half - 1)
                v = rng.choice((-4, 4, 9))
                d.point((x, y), fill=(base[0] + v, base[1] + v, base[2] + v))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    d = ImageDraw.Draw(img)
    for c in (0, half):
        d.rectangle((c, 0, c + 2, size), fill=(74, 76, 80))
        d.rectangle((0, c, size, c + 2), fill=(74, 76, 80))
    img.save(HERE / "tex_wall.png")


def band():
    rng = random.Random(9)
    size = 512
    img = Image.new("RGB", (size, size), (30, 30, 32))
    d = ImageDraw.Draw(img)
    for _ in range(9000):
        x, y = rng.randrange(size), rng.randrange(size)
        v = rng.choice((-6, -3, 4, 8))
        d.point((x, y), fill=(30 + v, 30 + v, 33 + v))
    img = img.filter(ImageFilter.GaussianBlur(1.0))
    img.save(HERE / "tex_band.png")


def flowers(name, cols, seed, bud=False):
    """Packed flower heads that tile seamlessly (drawn with wrap-around)."""
    rng = random.Random(seed)
    size = 256
    img = Image.new("RGB", (size, size), tuple(max(0, v - 70) for v in cols[0]))
    d = ImageDraw.Draw(img)
    r = 13 if not bud else 9
    for _ in range(420 if not bud else 700):
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        c = rng.choice(cols)
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                cx, cy = x + ox, y + oy
                if -r < cx < size + r and -r < cy < size + r:
                    rr = r * rng.uniform(0.8, 1.15)
                    d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=tuple(max(0, v - 45) for v in c))
                    rr2 = rr * 0.82
                    d.ellipse((cx - rr2 - 1, cy - rr2 - 1, cx + rr2 - 1, cy + rr2 - 1), fill=c)
                    # ruffled petal ticks
                    for _k in range(5 if not bud else 2):
                        a = rng.random() * math.tau
                        px, py = cx + math.cos(a) * rr * 0.5, cy + math.sin(a) * rr * 0.5
                        s = rr * 0.25
                        dc = tuple(max(0, v - 35) for v in c)
                        d.ellipse((px - s, py - s, px + s, py + s), fill=dc)
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    img.save(HERE / name)


def strand():
    """Garland strand / column sleeve tile (0.66 m): two bands of marigold heads, one of jasmine, with a
    thin leaf line between bands (read along z by box_uv)."""
    rng = random.Random(4)
    size = 256
    img = Image.new("RGB", (size, size), (120, 80, 10))
    d = ImageDraw.Draw(img)
    bands = ((0, 85, WHITE, 8), (85, 170, YELLOW, 11), (170, 256, YELLOW, 11))
    for y0, y1, cols, r in bands:
        for _ in range(260):
            x, y = rng.uniform(0, size), rng.uniform(y0 + r * 0.6, y1 - r * 0.6)
            c = rng.choice(cols)
            for ox in (-size, 0, size):
                cx = x + ox
                d.ellipse((cx - r, y - r, cx + r, y + r), fill=tuple(max(0, v - 45) for v in c))
                d.ellipse((cx - r * 0.8 - 1, y - r * 0.8 - 1, cx + r * 0.8 - 1, y + r * 0.8 - 1), fill=c)
                for _k in range(3):
                    a = rng.random() * math.tau
                    s = r * 0.25
                    px, py = cx + math.cos(a) * r * 0.45, y + math.sin(a) * r * 0.45
                    d.ellipse((px - s, py - s, px + s, py + s), fill=tuple(max(0, v - 35) for v in c))
    for y in (0, 85, 170):
        d.rectangle((0, y, size, y + 3), fill=(58, 108, 36))
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    img.save(HERE / "tex_strand.png")


def relief():
    """Carved temple relief for the name band's end blocks: a framed column of lotus, a yali medallion
    and creeper scrolls, shaded as if lit from above (light grey granite, as on the real band)."""
    w, h = 256, 512
    img = Image.new("RGB", (w, h), (132, 129, 121))
    d = ImageDraw.Draw(img)
    hi, lo = (198, 194, 184), (62, 60, 56)

    def raised(box, shape="rect", width=0):
        x0, y0, x1, y1 = box
        f = d.rectangle if shape == "rect" else d.ellipse
        f((x0 + 3, y0 + 3, x1 + 3, y1 + 3), outline=lo, fill=None if width else lo, width=width or 1)
        f((x0 - 2, y0 - 2, x1 - 2, y1 - 2), outline=hi, fill=None if width else hi, width=width or 1)
        f(box, outline=(160, 156, 148), fill=None if width else (152, 148, 140), width=width or 1)

    raised((10, 10, w - 10, h - 10), width=8)
    raised((30, 30, w - 30, h - 30), width=4)
    # yali medallion
    raised((58, 150, w - 58, 150 + (w - 116)), shape="ellipse")
    raised((80, 172, w - 80, 172 + (w - 160)), shape="ellipse", width=5)
    cx, cy = w / 2, 150 + (w - 116) / 2
    for k in range(8):
        a = k / 8 * math.tau
        x, y = cx + math.cos(a) * 30, cy + math.sin(a) * 30
        raised((x - 8, y - 8, x + 8, y + 8), shape="ellipse")
    # lotus petals top and bottom
    for y in (60, 380):
        for k in range(5):
            x = 52 + k * 38
            d.polygon([(x - 16, y + 50), (x, y), (x + 16, y + 50)], fill=hi)
            d.polygon([(x - 12, y + 52), (x + 2, y + 8), (x + 14, y + 52)], fill=(150, 146, 138))
    # creeper scrolls
    for y in range(330, 380, 16):
        raised((44, y, w - 44, y + 8))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    img.save(HERE / "tex_relief.png")


def valance():
    """The jhalar's top valance: a continuous row of downward-pointing pleated triangles of packed
    yellow marigold edged with white jasmine, 0.5 m per triangle, over a solid yellow header rope.
    2048 x 256 px = 4 m x 0.5 m, RGBA."""
    rng = random.Random(21)
    w, h = 2048, 256
    ppm = w / 4.0
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    header = int(0.09 * ppm)
    d.rectangle((0, 0, w, header), fill=(*YELLOW[0], 255))
    tri_w = int(0.5 * ppm)
    for k in range(w // tri_w + 1):
        x0 = k * tri_w
        pts = [(x0, header), (x0 + tri_w, header), (x0 + tri_w // 2, h - 4)]
        d.polygon(pts, fill=(*WHITE[0], 255))  # jasmine edge
        inset = 12
        pts2 = [(x0 + inset * 1.6, header), (x0 + tri_w - inset * 1.6, header), (x0 + tri_w // 2, h - 4 - inset * 2.6)]
        d.polygon(pts2, fill=(*YELLOW[1], 255))
        # vertical pleats: alternating light / dark yellow lines inside the triangle
        for j in range(1, 8):
            xx = x0 + inset * 1.6 + j * (tri_w - inset * 3.2) / 8
            depth = (1 - abs(xx - (x0 + tri_w / 2)) / (tri_w / 2)) * (h - header - inset * 2.6)
            col = YELLOW[2] if j % 2 else YELLOW[3]
            d.line((xx, header, xx, header + depth), fill=(*col, 255), width=3)
    # flower-head speckle over everything opaque
    px = img.load()
    for _ in range(26000):
        x, y = rng.randrange(w), rng.randrange(h)
        r, g, b, a = px[x, y]
        if a:
            v = rng.choice((-30, -18, 12, 20))
            px[x, y] = (max(0, min(255, r + v)), max(0, min(255, g + v)), max(0, min(255, b + v // 2)), a)
    # round heads along the header rope
    for x in range(0, w, 18):
        d.ellipse((x, 2, x + 18, header - 2), outline=(*YELLOW[3], 255), width=2)
    img.save(HERE / "tex_valance.png")


def rangoli():
    """Marigold-petal rangoli: concentric petal rings, a kolam star and a white jasmine border."""
    rng = random.Random(21)
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    rings = ((490, WHITE, 11), (455, ORANGE, 14), (410, YELLOW, 14), (360, ((200, 30, 40), (180, 24, 36)), 12),
             (320, ORANGE, 13), (270, YELLOW, 12), (200, WHITE, 10), (150, ORANGE, 12), (100, YELLOW, 12),
             (50, ((200, 30, 40),), 12))
    for rad, cols, r in rings:
        n = int(math.tau * rad / (r * 1.4))
        for k in range(n):
            a = k / n * math.tau
            for dr in (-r * 0.9, 0.0, r * 0.9):
                x, y = c + math.cos(a) * (rad + dr), c + math.sin(a) * (rad + dr)
                col = rng.choice(cols)
                d.ellipse((x - r, y - r, x + r, y + r), fill=(*col, 255))
                d.ellipse((x - r * 0.4, y - r * 0.4, x + r * 0.4, y + r * 0.4),
                          fill=(*tuple(max(0, v - 50) for v in col), 255))
    # 8 petals (leaf green + orange) between the rings
    for k in range(8):
        a = k / 8 * math.tau
        for t in range(0, 110, 9):
            rr = 210 + t
            w = 34 * math.sin(t / 110 * math.pi)
            for s in (-1, 1):
                x = c + math.cos(a) * rr + math.cos(a + math.pi / 2) * w * s
                y = c + math.sin(a) * rr + math.sin(a + math.pi / 2) * w * s
                d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(58, 118, 40, 255))
        x, y = c + math.cos(a) * 265, c + math.sin(a) * 265
        d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(*ORANGE[0], 255))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    img.save(HERE / "tex_rangoli.png")


def uplight():
    w, h = 64, 256
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    for y in range(h):
        t = 1 - y / h  # 0 at top, 1 at bottom (the slot)
        for x in range(w):
            u = abs(x - w / 2) / (w / 2)
            a = max(0.0, 1 - u * u) * (t ** 1.6) * 0.75
            px[x, y] = (255, 190, 110, int(255 * a))
    img.save(HERE / "tex_uplight.png")


def _raster(tris, lo_x, hi_x, lo_z, hi_z, px_w, pad):
    """Rasterise (x, z) triangles into an L mask; returns (image, frame) with pad x width margins."""
    width = hi_x - lo_x
    fx0, fx1 = lo_x - pad * width, hi_x + pad * width
    fz0, fz1 = lo_z - pad * width, hi_z + pad * width
    s = px_w / (fx1 - fx0)
    px_h = max(8, int((fz1 - fz0) * s))
    img = Image.new("L", (px_w, px_h), 0)
    d = ImageDraw.Draw(img)
    for tri in tris:
        d.polygon([((x - fx0) * s, px_h - (z - fz0) * s) for x, z in tri], fill=255)
    return img, (fx0, fx1, fz0, fz1)


def halos_and_logo():
    src = json.loads((HERE / "halo_src.json").read_text())
    meta = json.loads((HERE / "rameshwaram_sign.json").read_text())
    frames = {}
    for key in ("mark", "kn_line", "en_line", "the", "ram", "cafe", "kannada"):
        m = meta[f"rameshwaram_sign_{key}"]
        lo_x, hi_x, lo_z, hi_z = m["min"][0], m["max"][0], m["min"][2], m["max"][2]
        mask, frame = _raster(src[key], lo_x, hi_x, lo_z, hi_z, 512, HALO_PAD)
        # a soft light spill onto the mounting face: blurred silhouette, never solid, so the crisp
        # letters stay readable in front of it
        grow = max(2, mask.size[0] // 110)
        glow = mask.filter(ImageFilter.GaussianBlur(grow * 2.5))
        k = 0.2 if key == "mark" else 0.4  # the kolam's small inner fields must stay dark
        glow = glow.point(lambda v, k=k: int(min(255, v * 1.6) * k))
        out = Image.new("RGBA", mask.size, (*GOLD, 0))
        out.putalpha(glow)
        out.save(HERE / f"halo_{key}.png")
        frames[key] = frame
    # the official lockup (mark + three lines) as a gold decal for the small forecourt board
    tris = src["mark"] + src["word"]
    m1, m2 = meta["rameshwaram_sign_mark"], meta["rameshwaram_sign_word"]
    mask, frame = _raster(tris, -0.5, 0.5, 0.0, max(m1["max"][2], m2["max"][2]), 1024, 0.05)
    logo = Image.new("RGBA", mask.size, (214, 160, 70, 0))
    logo.putalpha(mask.filter(ImageFilter.GaussianBlur(0.6)))
    logo.save(HERE / "tex_logo.png")
    frames["logo"] = frame
    (HERE / "halo_frames.json").write_text(json.dumps(frames, indent=1))


def menu():
    w, h = 1024, 256
    img = Image.new("RGB", (w, h), (12, 12, 14))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
        head = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 20)
    except OSError:
        font = head = ImageFont.load_default()
    boards = (
        ("IDLI", ("Ghee Podi Idli", "Ghee Button Idli", "Sambar Idli", "Rasam Idli")),
        ("DOSA", ("Ghee Podi Masala Dosa", "Ghee Masala Dosa", "Ghee Plain Dosa", "Open Butter Masala")),
        ("VADA", ("Medu Vada", "Sambar Vada", "Vada Sambar Dip", "Mangalore Bajji")),
        ("COFFEE / TEA", ("Filter Coffee", "Badam Milk", "Rava Kesari", "Tea")),
    )
    bw = w // len(boards)
    for i, (title, items) in enumerate(boards):
        x = i * bw
        d.rectangle((x + 6, 6, x + bw - 6, h - 6), outline=(90, 70, 30), width=3)
        d.text((x + 20, 16), title, fill=(236, 196, 110), font=head)
        for k, item in enumerate(items):
            y = 60 + k * 44
            d.text((x + 20, y), item, fill=(200, 196, 186), font=font)
            d.rectangle((x + bw - 60, y + 2, x + bw - 22, y + 16), fill=(196, 160, 90))
    img.save(HERE / "tex_menu.png")


stone()
wall()
band()
flowers("tex_marigold_y.png", YELLOW, 1)
flowers("tex_marigold_o.png", ORANGE, 2)
flowers("tex_marigold_w.png", WHITE, 3, bud=True)
strand()
relief()
rangoli()
valance()
uplight()
halos_and_logo()
menu()
print("DONE textures")
