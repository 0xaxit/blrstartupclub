"""Official Toit badge -> clean sign texture + relief layers for the hanging street badge.

Run once on m071 (Python with numpy, opencv-python-headless, scipy, Pillow, mapbox-earcut):

    ~/indiranagar/work/toit/venv3/bin/python make_badge_relief.py

Input: logo_official.png (the official badge from toit.in, 134 x 174 px).

The source is tiny, so it is upscaled as flat artwork rather than as a photo: every source
pixel gets a soft membership in the badge's ink palette (cream, gold shades, red, dark red,
black, white, grey), the memberships are upsampled and smoothed, and each output pixel takes
the winning ink. That keeps the official shapes (letterforms, skunk, ribbon, ring text) with
smooth, sharp edges instead of blurry pixels.

Each ink is then recoloured to the physical sign at 298, 100 Feet Road (photos): a dark
maroon-brown field and letters, cream ribbon and rim, the skunk in black and white. The street
sign also differs from the web badge in one detail, which is reproduced: the O and the I are
smaller and "BREWPUB" sits under them on the ribbon (stand-in font: Cinzel Bold, SIL OFL).

Outputs, next to this file:
- tex_badge.png: the recoloured badge, RGBA, 2088 px tall.
- badge_relief.json: relief layers as triangulated polygons in texture UV space (u right,
  v up, 0..1) plus their boundary loops: "plate" (whole silhouette), "ribbon", "letters"
  (T O I T with their outlines, holes kept), "skunk" (body and tail curl). landmarks/toit.py
  extrudes them into a stepped relief and maps tex_badge.png onto every front face.
"""

import json
from pathlib import Path

import cv2
import mapbox_earcut as earcut
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = Path(__file__).resolve().parent
HI = 24  # working scale
OUT = 12  # output scale (2088 px tall)
SIGMA = 38.0  # palette membership softness (RGB units)

# (source ink sampled from the official art, physical-sign colour, group)
INKS = [
    ((247, 236, 189), (236, 225, 194), "cream"),
    ((246, 242, 214), (242, 235, 214), "cream"),
    ((209, 191, 137), (214, 197, 157), "cream"),
    ((172, 143, 98), (182, 160, 120), "cream"),
    ((125, 100, 75), (132, 108, 82), "cream"),
    ((164, 34, 37), (94, 40, 31), "red"),
    ((116, 26, 27), (68, 29, 22), "red"),
    ((61, 32, 29), (44, 24, 19), "red"),
    ((8, 5, 5), (24, 18, 16), "black"),
    ((255, 255, 255), (243, 239, 231), "white"),
    ((150, 150, 150), (150, 146, 140), "white"),
]
TEXT_INK = (58, 30, 22)  # BREWPUB on the ribbon
PAINT = {  # the carved street sign's paints (photos of 298, 100 Feet Road)
    "cream": (234, 223, 196),
    "tan": (196, 170, 126),
    "field": (172, 132, 88),
    "rim": (54, 32, 23),
    "letter": (58, 30, 22),
    "fur": (24, 20, 18),
    "white": (242, 238, 230),
}
# ribbon outline traced by hand on the 134 x 174 source (px), refined against the ink map below
RIBBON = [(0.5, 93), (4, 90), (10, 84), (17, 79), (30, 74.5), (42, 70.5), (55, 67), (70, 63), (85, 60),
          (100, 57), (112, 54.5), (120, 52), (121, 46), (124, 44), (128, 45), (131, 48), (131.5, 60),
          (131.5, 100), (129, 104), (120, 106), (110, 107.5), (100, 109), (85, 111.5), (70, 114),
          (60, 117.5), (50, 121), (40, 124), (30, 127.5), (20, 131), (14, 136), (10, 142), (6, 146),
          (1, 146), (0, 120)]
SKUNK_LINE = ((0, 76), (134, 44))  # the skunk and its tail curl lie above this line
SKUNK_TOP = 21  # source rows above this are all skunk (the oval's top rim starts below)
OI_SCALE = 0.8  # the street sign's O and I are smaller than on the web badge
OVAL = (66.5, 101.0, 61.5, 73.0)  # badge oval on the source: centre x, y and radii (px)
RING = (0.585, 0.785)  # cream text band, as a fraction of the oval radii
RING_TEXT = "SENDING IT SINCE 2010"
RING_MID = 78.0  # the ring text is centred here on the arc (deg, image frame, 90 = bottom)
RING_CAP = 7.2  # ring text cap height (source px)


def memberships(src):
    rgb = src[..., :3].astype(np.float32)
    ink = np.array([s for s, _, _ in INKS], np.float32)
    d2 = ((rgb[:, :, None, :] - ink[None, None]) ** 2).sum(-1)
    w = np.exp(-d2 / (2 * SIGMA**2))
    return w / (w.sum(-1, keepdims=True) + 1e-9)


def upsample(ch, size):
    up = cv2.resize(ch, size, interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(up, (0, 0), HI * 0.6)


def poly_mask(pts, shape, scale):
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts) * scale).astype(np.int32)], 1)
    return m.astype(bool)


def main():
    src = np.array(Image.open(HERE / "logo_official.png").convert("RGBA"))
    h0, w0 = src.shape[:2]
    size = (w0 * HI, h0 * HI)
    w = memberships(src)
    ink = np.argmax(np.stack([upsample(w[..., k], size) for k in range(len(INKS))], -1), -1)
    alpha = upsample(src[..., 3].astype(np.float32) / 255, size) > 0.5
    alpha = ndimage.binary_opening(alpha, iterations=HI // 4)
    groups = np.array([g for _, _, g in INKS])
    grp = groups[ink]
    shape = alpha.shape

    # ---- ribbon: hand outline, snapped to the cream inks along its edge
    core = poly_mask(RIBBON, shape, HI)
    band = ndimage.binary_dilation(core, iterations=3 * HI) & ~ndimage.binary_erosion(core, iterations=3 * HI)
    ribbon = (ndimage.binary_erosion(core, iterations=3 * HI) | (band & (grp == "cream"))) & alpha
    ribbon = ndimage.binary_closing(ribbon, iterations=HI)
    ribbon = ndimage.binary_opening(ribbon, iterations=HI)
    lab, n = ndimage.label(ribbon)
    ribbon = lab == (1 + np.argmax(ndimage.sum(ribbon, lab, range(1, n + 1))))
    ribbon = ndimage.binary_fill_holes(ribbon)

    # ---- letters: dark inks inside the ribbon, largest four components = T O I T
    inner = ndimage.binary_erosion(ribbon, iterations=HI)
    dark = inner & ((grp == "red") | (grp == "black"))
    lab, n = ndimage.label(dark)
    sizes = ndimage.sum(dark, lab, range(1, n + 1))
    ids = [int(i) + 1 for i in np.argsort(sizes)[::-1][:4]]
    comps = sorted(ids, key=lambda i: ndimage.center_of_mass(lab == i)[1])
    # open away the web art's drop-shadow drips, then round off: crisp, even serif capitals
    # (closing first: the web art's bevel highlights inside the strokes would otherwise notch them)
    letters = [_smooth(ndimage.binary_opening(_fill_small(ndimage.binary_closing(lab == i, iterations=HI)),
                                              iterations=HI // 3), HI * 0.7) for i in comps]

    # shrink O and I toward their tops and fill the freed ribbon with the nearest ribbon ink
    freed = letters[1] | letters[2]
    ys, xs = np.nonzero(freed)
    top_y = ys.min()
    all_letters = np.any(np.stack(letters), 0)
    _, idx = ndimage.distance_transform_edt(freed | ~ribbon | all_letters, return_indices=True)
    ink_fill = ink[idx[0], idx[1]]
    ink_new = np.where(freed, ink_fill, ink)
    new_letters = [letters[0], None, None, letters[3]]
    for k in (1, 2):
        m = letters[k]
        yy, xx = np.nonzero(m)
        cx = (xx.min() + xx.max()) / 2
        mat = np.float32([[OI_SCALE, 0, cx * (1 - OI_SCALE)], [0, OI_SCALE, top_y * (1 - OI_SCALE) + 0.04 * (yy.max() - top_y)]])
        m2 = cv2.warpAffine(m.astype(np.uint8), mat, (shape[1], shape[0]), flags=cv2.INTER_NEAREST).astype(bool)
        ink2 = cv2.warpAffine(ink.astype(np.float32), mat, (shape[1], shape[0]), flags=cv2.INTER_NEAREST).astype(int)
        ink_new = np.where(m2, ink2, ink_new)
        new_letters[k] = m2
    ink = ink_new
    letters_mask = np.any(np.stack(new_letters), 0)
    # the street sign's ribbon is a plain cream band between its folded ends: clear the web art's
    # drop shadows and the halo left by the resized letters
    xx = np.arange(shape[1])[None, :]
    mid = ndimage.binary_erosion(ribbon, iterations=int(1.2 * HI)) & (xx > 12 * HI) & (xx < 121 * HI)
    ink[mid & ~letters_mask] = 0

    # ---- ring text: clear the illegible 5 px web lettering and reset it along the arc
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    cx, cy, ea, eb = OVAL[0] * HI, OVAL[1] * HI, OVAL[2] * HI, OVAL[3] * HI
    rr = np.hypot((xx - cx) / ea, (yy - cy) / eb)
    tt = np.degrees(np.arctan2((yy - cy) / eb, (xx - cx) / ea))
    band = (rr > RING[0] - 0.08) & (rr < RING[1] + 0.08) & (tt > -12) & (tt < 176) & ~ribbon
    dark = band & (ink >= 5)  # every non-cream ink: glyphs and their anti-aliasing
    lab, n = ndimage.label(dark)
    sizes = ndimage.sum(dark, lab, range(1, n + 1))
    glyphs = np.isin(lab, [i + 1 for i, a in enumerate(sizes) if a < 160 * HI * HI])
    ink[ndimage.binary_dilation(glyphs, iterations=HI // 3) & band] = 0
    ring_text = arc_text(shape, (cx, cy, ea, eb))

    # ---- BREWPUB under the O and I, set along the ribbon slope
    oi = new_letters[1] | new_letters[2]
    yy, xx = np.nonzero(oi)
    x_mid = (xx.min() + xx.max()) / 2
    y_bot = yy.max()
    slope = -(RIBBON[9][1] - RIBBON[4][1]) / (RIBBON[9][0] - RIBBON[4][0])  # ribbon rise per px
    cap = 5.2 * HI
    font = ImageFont.truetype(str(HERE / "fonts" / "Cinzel-Bold.ttf"), int(cap * 1.42))
    text = "BREWPUB"
    tw = font.getlength(text) * 1.12
    layer = Image.new("L", (int(tw) + 40, int(cap * 2)), 0)
    d = ImageDraw.Draw(layer)
    x = 20
    for ch in text:
        d.text((x, 0), ch, fill=255, font=font)
        x += font.getlength(ch) * 1.12
    layer = layer.rotate(np.degrees(np.arctan(slope)), resample=Image.BICUBIC, expand=True)
    tm = np.array(layer) > 128
    th, tw_ = tm.shape
    oy = int(y_bot + 1.0 * HI - th / 2 + cap * 0.55)
    ox = int(x_mid - tw_ / 2)
    text_mask = np.zeros(shape, bool)
    text_mask[oy:oy + th, ox:ox + tw_] = tm
    text_mask &= ribbon & ~letters_mask

    # ---- skunk and tail curl: black / white inks above the line, largest component
    (ax, ay), (bx, by) = SKUNK_LINE
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    above = yy < HI * (ay + (by - ay) * xx / (HI * (bx - ax)))
    # the skunk's back stripe reads cream-white on the tiny source: above the oval's top rim
    # (source y < SKUNK_TOP) every light ink is the stripe, painted white
    top = (yy < SKUNK_TOP * HI) & alpha
    ink[top & (grp == "cream")] = 9
    grp = groups[ink]
    sk = alpha & above & ((grp == "black") | (grp == "white")) & ~ribbon
    sk = ndimage.binary_opening(sk, iterations=HI // 3)
    lab, n = ndimage.label(sk)
    sk = lab == (1 + np.argmax(ndimage.sum(sk, lab, range(1, n + 1))))
    sk = ndimage.binary_closing(sk, iterations=HI // 2)
    sk = _fill_small(sk)

    # ---- colour: flat sign paints per region (round 3), no photo-like shade bands
    # The physical street badge is a cream and dark-brown carved sign: dark brown outer rim,
    # cream ring band with the ring text, a warm tan field (never the web badge's red), cream
    # ribbon with dark brown TOIT, the skunk in clean black and white.
    grp = groups[ink]
    rgb = np.zeros(shape + (3,), np.uint8)
    rgb[:] = PAINT["cream"]
    rgb[ink == 4] = PAINT["tan"]  # only the deepest gold shade stays a tone; the rest is flat cream
    rgb[ink == 5] = PAINT["field"]  # the web badge's bright red: field and outer band
    rgb[np.isin(ink, (6, 7))] = PAINT["rim"]  # its dark reds: outlines and shadows
    rgb[grp == "black"] = PAINT["fur"]
    free = alpha & ~ribbon & ~sk
    rgb[free & (rr >= RING[0]) & (rr < RING[1]) & (tt > -12) & (tt < 176)] = PAINT["cream"]
    edge = free & ((np.abs(rr - RING[0]) < 0.012) | (np.abs(rr - RING[1]) < 0.012)) & (tt > -12) & (tt < 176)
    rgb[edge] = PAINT["rim"]
    # ribbon: cream face, the folds (darker web inks) in tan, no stray dark shadow inks
    rib = ribbon & ~letters_mask
    rgb[rib] = PAINT["cream"]
    ends = (np.arange(shape[1])[None, :] < 14 * HI) | (np.arange(shape[1])[None, :] > 119 * HI)
    rgb[rib & ends & _smooth(np.isin(ink, (3, 4, 5, 6, 7)) & ribbon, HI * 0.8)] = PAINT["tan"]
    rgb[_smooth(ribbon, HI * 0.4) & ~ndimage.binary_erosion(ribbon, iterations=HI // 2)] = PAINT["rim"]
    rgb[letters_mask] = PAINT["letter"]
    # skunk: smoothed white (stripe, face markings) over black fur
    light = sk & ((grp == "white") | (grp == "cream")) & (ink != 10)
    rgb[sk] = PAINT["fur"]
    rgb[_smooth(light, HI * 0.35) & sk] = PAINT["white"]
    rgb[text_mask] = PAINT["letter"]
    rgb[ring_text & ~ribbon] = PAINT["letter"]
    rgba = np.dstack([rgb, (alpha * 255).astype(np.uint8)])
    out_size = (w0 * OUT, h0 * OUT)
    img = Image.fromarray(rgba, "RGBA").resize(out_size, Image.BOX)
    # bleed colour into the transparent margin so filtered edges stay clean
    arr = np.array(img)
    a = arr[..., 3] > 0
    _, idx = ndimage.distance_transform_edt(~a, return_indices=True)
    arr[..., :3] = arr[idx[0], idx[1], :3]
    Image.fromarray(arr, "RGBA").save(HERE / "tex_badge.png", optimize=True)
    Image.fromarray(arr, "RGBA").save(HERE / "tex_badge_base.png", optimize=True)  # stripe_skunk.py input

    layers = {}
    for name, m in (("plate", alpha), ("ribbon", ribbon), ("letters", letters_mask), ("skunk", sk)):
        small = cv2.resize(m.astype(np.uint8) * 255, out_size, interpolation=cv2.INTER_AREA) > 127
        layers[name] = polygons(small, eps=1.1 if name != "plate" else 1.6)
    meta = {"size": [out_size[0], out_size[1]], "layers": layers}
    (HERE / "badge_relief.json").write_text(json.dumps(meta, separators=(",", ":")))
    for name, polys in layers.items():
        print(name, len(polys), "polys", sum(len(p["tris"]) for p in polys) // 3, "tris",
              sum(len(r) for p in polys for r in p["loops"]), "edge verts")


def _smooth(m, sigma=HI * 0.45):
    return cv2.GaussianBlur(m.astype(np.float32), (0, 0), sigma) > 0.5


def arc_text(shape, ell, r=0.685, squash=0.74):
    """RING_TEXT set along the lower arc of the oval, letters upright toward the centre
    (stand-in font: Arvo Bold, SIL OFL; the badge's own ring face is unidentified)."""
    cx, cy, ea, eb = ell
    ts = np.radians(np.linspace(179.0, 1.0, 4000))
    pts = np.stack([cx + ea * r * np.cos(ts), cy + eb * r * np.sin(ts)], -1)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    cap = RING_CAP * HI
    probe = ImageFont.truetype(str(HERE / "fonts" / "Arvo-Bold.ttf"), 400)
    font_px = int(400 * cap / (probe.getbbox("S")[3] - probe.getbbox("S")[1]))
    font = ImageFont.truetype(str(HERE / "fonts" / "Arvo-Bold.ttf"), font_px)
    track = 0.02 * font_px
    widths = [font.getlength(ch) * squash for ch in RING_TEXT]
    total = sum(widths) + track * (len(RING_TEXT) - 1)
    s_mid = np.interp(np.radians(RING_MID), ts[::-1], seg[::-1])
    s0 = s_mid - total / 2
    asc = font.getbbox("S")[3]
    mask = Image.new("L", (shape[1], shape[0]), 0)
    s = s0
    for ch, w in zip(RING_TEXT, widths):
        sc = s + w / 2
        s += w + track
        if ch == " ":
            continue
        i = int(np.clip(np.searchsorted(seg, sc), 0, len(ts) - 1))
        t = ts[i]
        g = Image.new("L", (int(font.getlength(ch)) + 20, int(asc * 1.4)), 0)
        ImageDraw.Draw(g).text((10, 0), ch, fill=255, font=font)
        g = g.resize((max(1, int(g.width * squash)), g.height), Image.LANCZOS)
        ang = np.degrees(np.arctan2(eb * np.cos(t), ea * np.sin(t)))
        g = g.rotate(ang, resample=Image.BICUBIC, expand=True)
        # glyph centre sits on the arc; its baseline faces outward
        px, py = pts[i]
        mask.paste(255, (int(px - g.width / 2), int(py - g.height / 2)), g)
    return np.array(mask) > 127


def _fill_small(m, max_area=(3 * HI) ** 2):
    """Fill pinholes but keep real counters (the O's hole, the tail curl) open."""
    holes = ndimage.binary_fill_holes(m) & ~m
    lab, n = ndimage.label(holes)
    if n == 0:
        return m
    sizes = ndimage.sum(holes, lab, range(1, n + 1))
    small = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s < max_area])
    return m | small


def polygons(mask, eps):
    """Outer contours with their holes -> earcut triangles, in UV (u right, v up)."""
    h, w = mask.shape
    cs, hier = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    if hier is None:
        return out
    hier = hier[0]
    for i, c in enumerate(cs):
        if hier[i][3] != -1 or cv2.contourArea(c) < 400:
            continue
        rings = [c]
        j = hier[i][2]
        while j != -1:
            if cv2.contourArea(cs[j]) > 150:
                rings.append(cs[j])
            j = hier[j][0]
        loops = []
        for r in rings:
            p = cv2.approxPolyDP(r, eps, True)[:, 0, :].astype(np.float64)
            loops.append(p)
        verts = np.concatenate(loops)
        ends = np.cumsum([len(p) for p in loops]).astype(np.uint32)
        tris = earcut.triangulate_float64(verts, ends)
        uv = [[round(x / w, 5), round(1 - y / h, 5)] for x, y in verts]
        loops_uv, k = [], 0
        for p in loops:
            loops_uv.append(list(range(k, k + len(p))))
            k += len(p)
        out.append({"uv": uv, "tris": tris.tolist(), "loops": loops_uv})
    return out


main()
