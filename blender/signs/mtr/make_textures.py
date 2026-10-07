"""Prep step (run on m071): procedural surface textures for the MTR 1924 landmark.

    cd ~/indiranagar/blender/signs/mtr && \
      ~/.local/bin/uv run --no-project --with numpy --with pillow python make_textures.py

Generated here (only photo_himalaya.jpg is an external image), so no licence beyond this repo:
- tex_word_chrome.png  face of the glossy "MTR" letters: black cap, the snow-range photo print in the
                       lower half (photo_himalaya.jpg, CC BY-SA 3.0)
- tex_logo_slice.png   muted red monogram face with dark slanted reflection bands
- tex_brick.png        pale grey-white brick-pattern cladding tile of the upper block (1.2 m tile)
- tex_pavers.png       0.6 m concrete footpath slabs, faint score, sparse round studs (1.2 m tile)
- tex_wood.png         orange-brown painted gate planks, brush streaks, dirty foot (2.5 m tile)
- tex_plaster.png      chalky cream distemper, sparse rain streaks, blotches, plinth grime (3 m tile)
- tex_grime.png        RGBA grime / rain-streak overlay for wall feet and parapet drips
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
RNG = np.random.default_rng(1924)


def noise(h, w, scale, octaves=4, seed=0):
    """Tileable-ish value noise in [0, 1] (bilinear upsampled random grids)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        gh = max(2, int(h / scale * 2**o))
        gw = max(2, int(w / scale * 2**o))
        grid = rng.random((gh, gw))
        img = Image.fromarray((grid * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        out += amp * np.asarray(img, dtype=float) / 255
        total += amp
        amp *= 0.5
    return out / total


def save(arr, name):
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(HERE / name)
    print("TEX", name, arr.shape)


def word_chrome():
    """Mirror-black letter faces: glossy black top, a photographic snow range across the lower half.

    The real fascia letters are glossy black acrylic printed with a photo of a Himalayan snow range
    in their lower ~50 %: a clean skyline of snow peaks at 45-55 % height, dark rock and white snow
    below, the black cap above. We use a real photo (photo_himalaya.jpg, a crop of Carsten Nebel's
    "Panorama Kangchenjunga range from Sikkim", CC BY-SA 3.0): its blue sky is
    keyed out to the black cap, and it is cooled a touch toward the sign print's blue-white.
    """
    h, w = 512, 1024
    v = 1 - np.arange(h)[:, None] / (h - 1)  # 1 top, 0 bottom
    img = np.zeros((h, w, 3)) + np.array([7.0, 8.0, 12.0])
    # glossy acrylic: a soft sky highlight high on the face, a faint gradient
    img += (np.exp(-(((v - 0.86) / 0.025) ** 2)) * 26 + np.clip(v - 0.6, 0, 1) * 16)[..., None]
    band = int(h * 0.74)  # the photo fills the lower 74 % (its sky is keyed out)
    photo = Image.open(HERE / "photo_himalaya.jpg").convert("RGB").resize((w, band), Image.LANCZOS)
    ph = np.asarray(photo, dtype=float)
    r, g, b = ph[..., 0], ph[..., 1], ph[..., 2]
    sky = np.clip(((b - r) - 45) / 25, 0, 1) * np.clip((215 - (r + g + b) / 3) / 40, 0, 1)
    # the sky sits above the skyline only: fill every column downward from its first rock pixel
    rock = sky < 0.5
    first = np.argmax(rock, axis=0)
    rows = np.arange(band)[:, None]
    sky = np.where(rows >= first[None, :] + 2, 0.0, sky)
    lum = ph.mean(axis=2, keepdims=True)
    tone = ph * 0.22 + lum * 0.78  # near-monochrome print: black rock, white snow
    tone = tone * np.array([0.96, 0.99, 1.05])
    tone = np.clip((tone - 30) * 1.45, 0, 255)  # contrast: darker rock, bright white snow caps
    lower = img[h - band:].copy()
    img[h - band:] = lower * sky[..., None] + tone * (1 - sky[..., None])
    img = np.asarray(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5)))
    save(img, "tex_word_chrome.png")


def logo_slice():
    """Face of the fascia monogram: a deep, slightly muted red acrylic with the dark slanted
    reflection bands that slice through it in the photos (tiled once over the monogram)."""
    s = 512
    yy, xx = np.mgrid[0:s, 0:s].astype(float) / s
    base = np.array([226.0, 22.0, 40.0])
    lum = 0.92 + (noise(s, s, 200, 3, 61) - 0.5) * 0.1
    # three slanted dark bands (reflections of dark shopfronts) and a soft highlight
    t = xx * 0.95 + yy * 0.32
    dark = np.zeros((s, s))
    for c, wdt, k in ((0.3, 0.03, 0.8), (0.58, 0.018, 0.6), (0.86, 0.045, 0.75)):
        dark = np.maximum(dark, np.exp(-(((t - c) / wdt) ** 2)) * k)
    hl = np.exp(-(((t - 0.44) / 0.05) ** 2)) * 0.45 + np.exp(-(((t - 0.72) / 0.03) ** 2)) * 0.3  # glossy specular streaks
    img = base * lum[..., None] * (1 - dark[..., None]) + np.array([255.0, 150, 150]) * hl[..., None]
    save(img, "tex_logo_slice.png")


def brick():
    s = 1024  # 1.2 m
    ppm = s / 1.2
    bw, bh, joint = 0.23 * ppm, 0.076 * ppm, 0.008 * ppm
    yy, xx = np.mgrid[0:s, 0:s].astype(float)
    row = np.floor(yy / bh)
    off = (row % 2) * bw / 2
    col = np.floor((xx + off) / bw)
    fx = (xx + off) % bw
    fy = yy % bh
    mortar = (fx < joint) | (fy < joint)
    rng = np.random.default_rng(3)
    tint = rng.normal(0, 7, (int(row.max()) + 2, int(col.max()) + 3))
    base = 234 + tint[row.astype(int), col.astype(int)]
    n = noise(s, s, 90, 4, 13)
    base = base - (n - 0.5) * 22
    lum = np.where(mortar, 214 - (n - 0.5) * 10, base)
    img = np.stack([lum * 1.0, lum * 0.985, lum * 0.95], axis=-1)
    save(img, "tex_brick.png")


def pavers():
    """Footpath: 0.6 m cast concrete slabs, faintly scored 2 x 2, a few sparse round studs, worn joints."""
    s = 1024  # 1.2 m -> 2 x 2 slabs
    t = s / 2
    yy, xx = np.mgrid[0:s, 0:s].astype(float)
    fx, fy = xx % t, yy % t
    joint = (fx < 6) | (fy < 6)
    q = t / 4  # each 0.6 m slab is cast as a 4 x 4 grid of 15 cm squares
    score = (np.abs((fx + q / 2) % q - q / 2) < 1.6) | (np.abs((fy + q / 2) % q - q / 2) < 1.6)
    n = noise(s, s, 140, 5, 17)
    tile_id = (np.floor(xx / t) + 2 * np.floor(yy / t)).astype(int)
    tile_tint = np.random.default_rng(5).normal(0, 9, 4)[tile_id]
    lum = 146 + tile_tint - (n - 0.5) * 30
    lum = np.where(score, lum - 15, lum)
    # sparse round studs: 3 per slab at fixed spots, pitted dark centre and a raised rim
    for sx, sy in ((0.27, 0.3), (0.72, 0.26), (0.5, 0.74)):
        dx = fx - sx * t
        dy = fy - sy * t
        r = np.hypot(dx, dy)
        lum = np.where(r < 13, lum - 50, lum)
        lum = np.where((r >= 13) & (r < 18), lum + 12, lum)
    lum = np.where(joint, lum - 60, lum)
    stain = noise(s, s, 220, 3, 19) > 0.7
    lum = np.where(stain, lum - 8, lum)
    chips = (noise(s, s, 10, 2, 21) > 0.86) & (np.minimum(fx, fy) < 30)
    lum = np.where(chips, lum - 30, lum)
    img = np.stack([lum * 1.0, lum * 0.975, lum * 0.94], axis=-1)
    save(img, "tex_pavers.png")


def wood():
    """Painted gate planks: flat orange-brown enamel, brush streaks, sun fade, dirty foot."""
    h, w = 1024, 1024  # 2.5 m
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    streak = noise(h // 32, w, 3, 3, 29)
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)) / 255
    fade = noise(h, w, 220, 4, 31)
    lum = 0.92 + (streak - 0.5) * 0.12 + (fade - 0.5) * 0.14
    v = 1 - yy / (h - 1)
    lum *= np.where(v < 0.12, 0.6 + v * 3.3, 1.0)  # splashed, dirty foot
    base = np.array([164, 90, 50])  # faded orange-brown enamel
    faded = np.array([186, 128, 90])
    mix = np.clip((fade - 0.5) * 1.6, 0, 0.5)[..., None]
    img = (base * (1 - mix) + faded * mix) * lum[..., None]
    save(img, "tex_wood.png")


def plaster():
    """Chalky cream distemper: soft blotchy repaint patches, sparse thin rain streaks from the top,
    grey-brown grime and chipped paint along the plinth (no directional grain)."""
    s = 1024  # 3 m
    yy, xx = np.mgrid[0:s, 0:s].astype(float)
    v = 1 - yy / (s - 1)
    n = noise(s, s, 220, 5, 37)
    fine = noise(s, s, 6, 2, 38)
    base = np.array([236, 228, 204]) * (0.96 + (n - 0.5) * 0.08 + (fine - 0.5) * 0.03)[..., None]
    patch = noise(s, s, 300, 3, 39)
    base *= (1 + np.clip((patch - 0.6) * 0.25, 0, 0.05))[..., None]  # paler repainted patches
    # a few thin rain streaks hanging from the top edge (not a full-height grain)
    rng = np.random.default_rng(41)
    stain = np.zeros((s, s))
    for _ in range(9):
        cx = rng.uniform(0, s)
        wdt = rng.uniform(3, 10)
        length = rng.uniform(0.15, 0.5)
        col = np.exp(-(((xx - cx) / wdt) ** 2))
        stain = np.maximum(stain, col * np.clip((v - (1 - length)) / length, 0, 1) * rng.uniform(0.12, 0.25))
    blot = np.clip((noise(s, s, 120, 4, 42) - 0.62) * 1.2, 0, 0.12)  # damp blotches
    plinth = np.clip((0.16 - v) / 0.16, 0, 1) ** 1.3 * 0.5 * (0.6 + noise(s, s, 25, 3, 43) * 0.8)
    dark = np.clip(stain + blot + plinth, 0, 0.7)[..., None]
    img = base * (1 - dark) + np.array([110, 98, 78]) * dark
    chips = (noise(s, s, 12, 2, 47) > 0.88) & (v < 0.25)
    img[chips] = img[chips] * 0.7 + np.array([150, 140, 125]) * 0.3
    save(img, "tex_plaster.png")


def grime():
    h, w = 256, 1024
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    v = 1 - yy / (h - 1)
    n = noise(h, w, 50, 4, 53)
    streak = noise(h // 16, w, 3, 2, 59)
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)) / 255
    a = np.clip((1 - v) ** 1.6 * (0.5 + n * 0.7) + np.clip(streak - 0.6, 0, 1) * (1 - v) * 1.5, 0, 0.85)
    rgb = np.stack([np.full_like(v, 70), np.full_like(v, 58), np.full_like(v, 44)], axis=-1)
    img = np.concatenate([rgb, (a * 255)[..., None]], axis=-1)
    Image.fromarray(img.astype(np.uint8), "RGBA").save(HERE / "tex_grime.png")
    print("TEX tex_grime.png")


def noparking():
    """Context only (render_views.py): a generic blue "Parking" board (orange header) on the neighbour's gate."""
    from PIL import ImageDraw, ImageFont  # noqa: PLC0415

    w, h = 380, 380
    img = Image.new("RGB", (w, h), (238, 236, 230))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 70), fill=(232, 120, 30))
    d.rectangle((0, 70, w, h), fill=(22, 86, 170))
    font = ImageFont.truetype(str(HERE / "Archivo-Bold.ttf"), 54)
    d.text((w / 2, 170), "Parking", font=font, fill=(255, 255, 255), anchor="mm")
    d.rounded_rectangle((110, 240, 270, 340), 18, outline=(255, 255, 255), width=8)  # two-wheeler bay plate
    d.ellipse((135, 300, 175, 340), outline=(255, 255, 255), width=8)
    d.ellipse((205, 300, 245, 340), outline=(255, 255, 255), width=8)
    img.save(HERE / "tex_noparking.png")
    print("TEX tex_noparking.png")


word_chrome()
logo_slice()
brick()
pavers()
wood()
plaster()
grime()
noparking()
