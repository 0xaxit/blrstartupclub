"""100 Feet Road street furniture and clutter that the dressing pass doesn't place.

    from props import avenue_extras as ax
    fob = ax.plan_fob(ctx)                 # before dressing: where the foot-over-bridge goes (+ tree clearance)
    counts = ax.build_extras(kit, ctx)     # after dress_avenue, inside kit.layer("avenue")

- foot-over-bridge: chunky oxide-red Warren truss (2.5 m deep, plate-girder deck) over the whole road with
  stair flights on both footpaths and one long fictional vinyl hoarding band on its top chords (frontage
  art atlas); placed near s 467 so the ref_26 critic pin frames it
- extra overhead cable spans: across the road, pole to pole along the footpaths, drops to the facades
- BBMP-style striped barricades, cones and a road-work board round the road-works trench and the
  dug-up footpath (props/avenue.py road_works / dug)
- 2-3 street-food stalls (chaat cart, tender-coconut pile, petty-shop kiosk)
- valet stands, PARKING FULL boards (on the podium or a black post at the kerb) and A-frame chalkboards
- BBMP wire-mesh barricades on junction corners and traffic-police barricades by the median noses
- security guards by brand-store doors (mostly standing), huddles of 3-5 people outside cafes with their
  scooters nosed in at the kerb

`ctx` (built by district.py) is plain data: see district.avenue_extras_ctx(). All positions are
world metres along the filleted avenue line `ctx["line"]` (xy(s, t), angle(s); t > 0 = left/east).
Sign faces are generic (no brands): blender/signs/avenue_extras/*.png, made with PIL; the bilingual
(Kannada + English) barricade / board faces come from signs/avenue_extras/src/barricades.html via
`sh render.sh` (headless Chrome, then grime + palette quantise). Nothing here may stand in the first few
metres of a critic camera (avenue_dressing.camera_blocked).
"""

import math
import random
from contextlib import contextmanager
from pathlib import Path

from mathutils import Matrix, Vector

SIGN_DIR = Path(__file__).resolve().parents[1] / "signs" / "avenue_extras"
FOB_CLEAR = 6.3  # deck soffit above the road (ref_26: the span clears a bus with room to spare)
FOB_PREFER_S = 467.0  # chainage the ref_26 critic camera looks at (district.CRITIC_PINS crit_26)
STEP_RISE, STEP_RUN = 0.18, 0.28


def _mats(kit):
    from props import ghibli  # noqa: PLC0415

    ghibli.paint(kit, "ax_steel", "#6F7A80", rough=0.6)
    ghibli.paint(kit, "ax_steel_dark", "#3E4549", rough=0.6)
    ghibli.paint(kit, "ax_steel_blue", "#3D5E7E", rough=0.6)
    ghibli.paint(kit, "ax_concrete", "#A9A59C", rough=0.9)
    ghibli.paint(kit, "ax_roof", "#8FA3AE", rough=0.5)
    ghibli.paint(kit, "ax_cable", "#1A1A1A", rough=0.7)
    ghibli.paint(kit, "ax_orange", "#E8641E", rough=0.6)
    ghibli.paint(kit, "ax_white", "#EDEBE4", rough=0.7)
    ghibli.paint(kit, "ax_black", "#222222", rough=0.7)
    ghibli.paint(kit, "ax_wood", "#8A5A36", rough=0.85)
    ghibli.paint(kit, "ax_cart_blue", "#2F6DA8", rough=0.6)
    ghibli.paint(kit, "ax_tin_blue", "#3A6E9E", _grime_image(), tile=0.9, rough=0.7)  # faded, dust-caked tin
    ghibli.paint(kit, "ax_tarp_blue", "#2E5E9E", rough=0.8)
    ghibli.paint(kit, "ax_tarp_red", "#B8322A", rough=0.8)
    ghibli.paint(kit, "ax_coconut", "#6E8E2E", rough=0.8)
    ghibli.paint(kit, "ax_coconut_dry", "#A98A3E", rough=0.8)
    ghibli.paint(kit, "ax_steel_pot", "#C9CCCE", rough=0.35)
    ghibli.paint(kit, "ax_glass", "#B9D0D8", rough=0.1)
    ghibli.paint(kit, "ax_snack_a", "#D9342B", rough=0.5)
    ghibli.paint(kit, "ax_snack_b", "#F2B705", rough=0.5)
    ghibli.paint(kit, "ax_snack_c", "#1F8A4C", rough=0.5)
    ghibli.paint(kit, "ax_snack_d", "#6C3FA0", rough=0.5)
    grime = _grime_image()
    ghibli.paint(kit, "ax_orange_dirty", "#D8703E", grime, tile=0.8, rough=0.8)
    ghibli.paint(kit, "ax_white_dirty", "#D9D3C6", grime, tile=0.8, rough=0.8)
    ghibli.paint(kit, "ax_steel_dirty", "#59616A", grime, tile=1.2, rough=0.7)
    ghibli.paint(kit, "ax_fob_red", "#B0342A", grime, tile=1.5, rough=0.65)  # oxide-red FOB steel (ref_26)
    ghibli.paint(kit, "ax_fob_red_dark", "#5A231D", grime, tile=1.5, rough=0.7)
    ghibli.paint(kit, "ax_yellow_pipe", "#C99A22", grime, tile=0.8, rough=0.7)
    ghibli.paint(kit, "ax_chair_white", "#E6E2D6", rough=0.5)
    ghibli.paint(kit, "ax_chair_red", "#B5302A", rough=0.5)
    ghibli.paint(kit, "ax_juice_green", "#3C8C4A", rough=0.6)
    ghibli.paint(kit, "ax_fruit_orange", "#E88A1E", rough=0.6)
    ghibli.paint(kit, "ax_fruit_yellow", "#E6C52E", rough=0.6)
    ghibli.paint(kit, "ax_fruit_red", "#B8262B", rough=0.6)
    ghibli.paint(kit, "ax_pot", "#A0583A", _grime_image(), tile=0.6, rough=0.85)
    ghibli.paint(kit, "ax_pot_cement", "#8F8B82", _grime_image(), tile=0.6, rough=0.9)
    ghibli.paint(kit, "ax_shrub", "#4E6B34", rough=0.8)
    ghibli.paint(kit, "ax_shrub2", "#62803E", rough=0.8)
    ghibli.paint(kit, "ax_shrub3", "#3F5A2E", rough=0.8)
    kit.flat("ax_led", "#FFF6E6", rough=0.5, emission=("#FFE9C8", 6.0))
    kit.flat("ax_lamp_led", "#F4F8FF", rough=0.3, emission=("#E8F0FF", 3.0))


def _grime_image():
    """Grey painted grime (multiplied onto the base colour): road dust, scuffs, splash-back at the bottom."""
    import bpy  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    from props import ghibli  # noqa: PLC0415

    name = "ax_grime"
    if name in bpy.data.images:
        return bpy.data.images[name]
    n = 512
    rng = np.random.default_rng(401)
    img = 0.95 - 0.22 * ghibli.value_noise(n, 64, 402) ** 2 - 0.12 * np.clip(ghibli.value_noise(n, 12, 403) - 0.55, 0, 1) * 2
    img = img.astype(np.float32)
    ghibli.strokes(img, rng, 260, (6, 30), (1.5, 4), -0.18, angle=0.0, spread=math.pi)  # scuffs
    ghibli.strokes(img, rng, 120, (20, 60), (3, 8), -0.12, angle=math.pi / 2, spread=0.2)  # rain runs
    img += 0.04 * (ghibli.value_noise(n, 3, 404) - 0.5)
    return ghibli.save_image(name, np.clip(img, 0.35, 1.0), SIGN_DIR)


def _dirty_stripe():
    """Faded, dust-caked yellow/black barricade stripe with peeled reflective bands (PNG, made once)."""
    import bpy  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    from props import ghibli  # noqa: PLC0415

    path = SIGN_DIR / "ax_stripe_dirty.png"
    if path.exists():
        return path.name
    h, w = 128, 512
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    band = ((x + y) // 64) % 2 == 0
    img = np.where(band[..., None], ghibli.hex_rgb("#D9B02A"), ghibli.hex_rgb("#2A2826")).astype(np.float32)
    n1 = ghibli.value_noise(w, 32, 411)[:h, :]
    n2 = ghibli.value_noise(w, 8, 412)[:h, :]
    fade = 0.25 + 0.2 * n1
    img = img * (1 - fade[..., None] * band[..., None] * 0.6) + ghibli.hex_rgb("#C8BFA4") * (fade * band * 0.6)[..., None]
    img = img * (1 - 0.3 * (~band)[..., None]) + ghibli.hex_rgb("#5A5650") * (0.3 * (~band))[..., None]
    dust = np.clip((y / h - 0.45) * 1.8, 0, 1) * (0.5 + 0.5 * n1)  # splash-back from the bottom
    img = img * (1 - dust[..., None] * 0.7) + ghibli.hex_rgb("#8A6E52") * (dust * 0.7)[..., None]
    peel = np.clip((n2 - 0.8) * 5, 0, 1) * 0.7
    img = img * (1 - peel[..., None]) + ghibli.hex_rgb("#7A7D80") * peel[..., None]  # bare steel
    rng = np.random.default_rng(413)
    ghibli.strokes(img, rng, 30, (10, 40), (1, 2.5), -0.12, spread=math.pi)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = np.clip(img, 0, 1)
    im = bpy.data.images.new("ax_stripe_dirty_gen", w, h, alpha=False)
    im.pixels.foreach_set(rgba[::-1].ravel())
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    return path.name


def _img(kit, name, rough=0.7):
    return kit.image_material(str(SIGN_DIR / name), rough=rough, coat=0.0)


def _quad(kit, name, mat, corners, uvs=((0, 0), (1, 0), (1, 1), (0, 1))):
    """Textured quad from local corners (bottom-left, bottom-right, top-right, top-left)."""
    kit.mesh_object(name, [tuple(c) for c in corners], [(0, 1, 2, 3)], mat, uvs=[list(uvs)])


def _catenary(kit, a, b, sag, n=8, w=0.03, mat="ax_cable"):
    a, b = Vector(a), Vector(b)
    pts = []
    # per-strand slack and a lateral drift so bundles tangle and sag unevenly instead of running as a harp
    h = math.sin(a.x * 12.9898 + a.y * 78.233 + b.x * 3.7 + b.y * 1.3) * 43758.5453
    h -= math.floor(h)
    sag *= 0.8 + 0.6 * h
    drift = (h - 0.5) * 0.9
    side = Vector((-(b.y - a.y), b.x - a.x, 0.0))
    side = side.normalized() if side.length > 1e-6 else side
    for i in range(n + 1):
        t = i / n
        q = a.lerp(b, t)
        q.z -= sag * 4 * t * (1 - t)
        q += side * (drift * math.sin(math.pi * t) + 0.12 * math.sin(t * 9 + h * 6) * t * (1 - t) * 4)
        pts.append(q)
    for q0, q1 in zip(pts, pts[1:]):
        kit.segment(mat, q0, q1, w, w)


def _frame(ctx, s, t):
    """(x, y, rot_deg) at (s, t) with local x along travel and local y to the left."""
    x, y = ctx["line"].xy(s, t)
    return x, y, math.degrees(ctx["line"].angle(s))


def _face_road(ctx, s, t, side):
    """(x, y, rot) with local -y towards the road for an object on `side`."""
    x, y = ctx["line"].xy(s, t)
    a = math.degrees(ctx["line"].angle(s))
    return x, y, a if side > 0 else a + 180.0


# ================================================================ planning ===
def _busy(ctx, side, s, pad):
    """True where furniture must not go on this side's footpath."""
    if any(sd == side and a - pad < s < b + pad for sd, a, b in ctx["mouths"]):
        return True
    if any(a - pad < s < b + pad for a, b in ctx["crossings"]):
        return True
    if any(sd == side and a - pad < s < b + pad for sd, a, b in ctx["offices"]):
        return True
    if any(sd == side and abs(s - ss) < 6 + pad for ss, sd in ctx["stops"]):
        return True
    return False


def plan_fob(ctx):
    """Pick the foot-over-bridge station: 12-45 m past a junction crossing, clear of mouths, offices, bus
    stops, gantries and the metro, with the fewest kerb trees round it. Returns {s, run, clear} or None."""
    L = ctx["line"].L
    rise = ctx["zr"] + FOB_CLEAR + 0.3 - ctx["zt"]
    run = math.ceil(rise / STEP_RISE) * STEP_RUN
    best = None
    for z1, z2 in ctx["junction_zones"]:
        for d in range(12, 46, 2):
            for s in (z2 + d, z1 - d):
                if not 40 < s < L - 40:
                    continue
                spans = ((1, s - 4, s + run + 3), (-1, s - run - 3, s + 4))
                if any(_busy(ctx, side, (a + b) / 2, (b - a) / 2) for side, a, b in spans):
                    continue
                if any(abs(s - g) < 35 for g in ctx["gantry_s"]) or ctx["metro_blocked"](s):
                    continue
                trees = sum(1 for ts, sd in ctx["trees"] if abs(ts - s) < 10)
                # the ref_26 critic pin frames the bridge at s ~467: stay there whenever that station is valid
                score = trees + 0.02 * d + 0.25 * abs(s - FOB_PREFER_S)
                if best is None or score < best[0]:
                    best = (score, s)
    if best is None:
        return None
    s = best[1]
    return {"s": s, "run": run, "clear": [(1, s - 7, s + run + 3), (-1, s - run - 3, s + 7)]}


# ======================================================= foot-over-bridge ===
def _fob(kit, ctx, fob):
    from props import frontage as fr  # noqa: PLC0415

    fr.materials(kit)
    c, fw, zr, zt = ctx["c"], ctx["fw"], ctx["zr"], ctx["zt"]
    s0 = fob["s"]
    Y = c + fw - 0.5
    zd = zr + FOB_CLEAR  # deck soffit
    zf = zd + 0.3  # walking level
    hx = 1.35  # half deck width (along the road)
    th = 2.5  # truss height
    x, y, rot = _frame(ctx, s0, 0.0)
    with kit.at(x, y, rot):
        # deep plate-girder deck (0.75 m fascia) so the span reads as a bridge, not a sign gantry
        kit.box("ax_fob_red_dark", -hx - 0.12, -Y, zd - 0.45, hx + 0.12, Y, zf)
        kit.box("ax_concrete", -hx, -Y, zf, hx, Y, zf + 0.04)
        # chunky oxide-red Warren trusses on both edges, 2.5 m deep, fully visible (the ads sit above them)
        for xe in (-hx, hx):
            for zz in (zf, zf + th):
                kit.segment("ax_fob_red", (xe, -Y, zz), (xe, Y, zz), 0.3, 0.3)
            n = max(4, round(2 * Y / 2.6))
            for i in range(n + 1):
                yy = -Y + 2 * Y * i / n
                kit.segment("ax_fob_red", (xe, yy, zf), (xe, yy, zf + th), 0.18, 0.18)
                if i < n:
                    y2 = -Y + 2 * Y * (i + 1) / n
                    a, b = ((yy, zf), (y2, zf + th)) if i % 2 == 0 else ((yy, zf + th), (y2, zf))
                    kit.segment("ax_fob_red", (xe, a[0], a[1]), (xe, b[0], b[1]), 0.14, 0.14)
                    ym = (yy + y2) / 2  # secondary lattice in every panel
                    kit.segment("ax_fob_red_dark", (xe, ym, zf), (xe, ym, zf + th), 0.07, 0.07)
            for zz in (zf + 0.5, zf + 1.05):  # mesh-panel rails at hand height
                kit.segment("ax_steel_dark", (xe, -Y, zz), (xe, Y, zz), 0.04, 0.04)
        # roof sheet on top chords, cross ties
        kit.box("ax_roof", -hx - 0.35, -Y - 0.2, zf + th + 0.1, hx + 0.35, Y + 0.2, zf + th + 0.16)
        for i in range(9):
            yy = -Y + 2 * Y * i / 8
            kit.segment("ax_fob_red", (-hx, yy, zf + th + 0.05), (hx, yy, zf + th + 0.05), 0.12, 0.12)
        # columns in the footpaths
        for yy in (c + 0.6, Y - 0.25):
            for sgn in (1, -1):
                for xx in (-hx + 0.2, hx - 0.2):
                    kit.box("ax_fob_red", xx - 0.22, sgn * yy - 0.22, zt - 0.05, xx + 0.22, sgn * yy + 0.22, zd - 0.45)
                    kit.box("ax_concrete", xx - 0.35, sgn * yy - 0.35, zt - 0.05, xx + 0.35, sgn * yy + 0.35, zt + 0.35)
        # stairs: side +1 runs +x, side -1 runs -x, along the building-line edge of the footpath
        n = math.ceil((zf - zt) / STEP_RISE)
        rise = (zf - zt) / n
        for sgn in (1, -1):
            ya, yb = sgn * (Y - 1.7), sgn * Y
            ylo, yhi = min(ya, yb), max(ya, yb)
            for k in range(n):
                xa = sgn * (hx + k * STEP_RUN)
                xb = sgn * (hx + (k + 1) * STEP_RUN)
                ztop = zf - k * rise
                kit.box("ax_concrete", min(xa, xb), ylo, ztop - rise - 0.05, max(xa, xb), yhi, ztop)
            xend = sgn * (hx + n * STEP_RUN)
            for yy in (ylo, yhi):
                kit.segment("ax_fob_red_dark", (sgn * hx, yy, zf - 0.15), (xend, yy, zt - 0.1), 0.12, 0.34)
                kit.segment("ax_steel", (sgn * hx, yy, zf + 1.0), (xend, yy, zt + 1.0), 0.05, 0.05)
                for k in range(0, n, 6):
                    xx = sgn * (hx + k * STEP_RUN)
                    zz = zf - k * rise
                    kit.segment("ax_steel", (xx, yy, zz), (xx, yy, zz + 1.0), 0.04, 0.04)
            mid = sgn * (hx + n * STEP_RUN * 0.55)
            kit.box("ax_fob_red", mid - 0.15, ylo + 0.6, zt - 0.05, mid + 0.15, ylo + 0.9, zf - n * 0.55 * rise - 0.2)
        art = kit.MATS["fr_atlas_art"]
        # the big one: a long double-sided vinyl hoarding (two 2.67:1 ad cells side by side, ~5:1 overall) sitting
        # on the top chords, readable from 100 m (ref_26); flood lamps on arms over its top edge
        tw = 2 * Y - 0.6  # ref_26: the vinyl runs the full span of the bridge, footpath to footpath
        cw_ = tw / 2
        th_ = cw_ / 2.67
        zb0 = zf + th + 0.35
        for yy in [-tw / 2 + 0.4 + k * (tw - 0.8) / 7 for k in range(8)]:  # stub posts + raking struts off the top chords
            kit.box("ax_fob_red_dark", -0.1, yy - 0.1, zf + th, 0.1, yy + 0.1, zb0 + th_)
            for sgn in (1, -1):
                kit.segment("ax_fob_red_dark", (sgn * hx, yy, zf + th + 0.1), (0.0, yy, zb0 + 0.5), 0.08, 0.08)
        kit.box("ax_steel_dark", -0.16, -tw / 2 - 0.12, zb0 - 0.12, 0.16, tw / 2 + 0.12, zb0 + th_ + 0.12)
        for face, sgn in ((0, 1), (1, -1)):
            for k in range(2):
                u0, v0, u1, v1 = fr.billboard_uv((face * 2 + k) % 4)
                c0, c1 = -tw / 2 + k * cw_, -tw / 2 + (k + 1) * cw_
                ya, yb = (c0, c1) if sgn > 0 else (c1, c0)
                xq = sgn * 0.17
                _quad(kit, "ax_fob_top", art, [(xq, ya, zb0), (xq, yb, zb0), (xq, yb, zb0 + th_), (xq, ya, zb0 + th_)],
                      ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
            for k in range(9):
                ly = -tw / 2 + (k + 0.5) * tw / 9
                kit.segment("ax_steel_dark", (sgn * 0.17, ly, zb0 + th_ + 0.1), (sgn * 1.1, ly, zb0 + th_ + 0.45), 0.04, 0.04)
                kit.box("ax_led", sgn * 1.1 - 0.15, ly - 0.2, zb0 + th_ + 0.32, sgn * 1.1 + 0.15, ly + 0.2, zb0 + th_ + 0.45)
    return 1


# ========================================================== overhead cables ===
def _cables(kit, ctx, rng):
    poles = sorted(ctx["poles"], key=lambda e: e["s"])
    zt = ctx["zt"]
    n = 0
    by_side = {1: [p for p in poles if p["side"] == 1], -1: [p for p in poles if p["side"] == -1]}
    # across the road, most poles get a bundle to the nearest pole opposite
    for p in by_side[1]:
        if not by_side[-1] or rng.random() < 0.3:
            continue
        q = min(by_side[-1], key=lambda e: abs(e["s"] - p["s"]))
        if abs(q["s"] - p["s"]) > 22:
            continue
        za0, zb0 = zt + rng.uniform(6.2, 7.2), zt + rng.uniform(6.2, 7.2)
        for k in range(rng.randint(5, 11)):  # a loose bundle, not a tidy harp
            za, zb = za0 + rng.uniform(-0.35, 0.25), zb0 + rng.uniform(-0.35, 0.25)
            _catenary(kit, (p["x"] + rng.uniform(-0.1, 0.1), p["y"], za), (q["x"], q["y"] + rng.uniform(-0.1, 0.1), zb),
                      rng.uniform(0.9, 2.2), n=7, w=rng.uniform(0.018, 0.04))
        n += 1
    # along each footpath, pole to pole, 2-4 strands at different heights
    for side, ps in by_side.items():
        for p, q in zip(ps, ps[1:]):
            if q["s"] - p["s"] > 45:
                continue
            for k in range(rng.randint(2, 4)):
                z = zt + rng.uniform(5.6, 7.0)
                _catenary(kit, (p["x"], p["y"], z), (q["x"], q["y"], z + rng.uniform(-0.3, 0.3)),
                          rng.uniform(0.9, 2.1), n=8, w=rng.uniform(0.018, 0.035))
            n += 1
            for _ in range(rng.randint(1, 3)):  # service drops fanning into the buildings behind
                sm = (p["s"] + q["s"]) / 2 + rng.uniform(-8, 8)
                # onto the frontage's own plot-line bundle (props/frontage.py: 0.6 m in front of the plot, ~5.9 m up)
                bx, by = ctx["line"].xy(sm, side * (ctx["c"] + ctx["fw"] - 0.6))
                bz = zt + rng.uniform(5.6, 6.2)
                for k in range(rng.randint(2, 5)):
                    _catenary(kit, (p["x"], p["y"], zt + 6.0 + k * 0.08), (bx + rng.uniform(-0.3, 0.3), by, bz + k * 0.05),
                              rng.uniform(0.5, 1.3), n=6, w=rng.uniform(0.015, 0.025))
            if rng.random() < 0.25:  # a loose coil hanging off the pole
                for k in range(6):
                    a0, a1 = k / 6 * math.tau, (k + 1) / 6 * math.tau
                    r = 0.28
                    kit.segment("ax_cable", (p["x"] + r * math.cos(a0), p["y"], zt + 4.4 + r * math.sin(a0)),
                                (p["x"] + r * math.cos(a1), p["y"], zt + 4.4 + r * math.sin(a1)), 0.035, 0.035)
    return n


# =========================================================== pole lamps ===
def _pole_lamps(kit, ctx):
    """dress_avenue alternates street lights and cable poles, i.e. a lamp every ~60 m per side. BESCOM
    cable poles carry a bracket lamp too: add a galvanised arm + LED head on every cable pole (odd index)."""
    line, zt = ctx["line"], ctx["zt"]
    n = 0
    for i, p in enumerate(ctx["poles"]):
        if i % 2 == 0:
            continue
        a = line.angle(p["s"])
        side = p["side"]
        rx, ry = math.sin(a) * side, -math.cos(a) * side  # towards the road
        z0 = zt + 7.4
        tip = (p["x"] + rx * 1.9, p["y"] + ry * 1.9, z0 + 0.55)
        kit.segment("ax_steel", (p["x"], p["y"], z0 - 0.6), (p["x"] + rx * 0.9, p["y"] + ry * 0.9, z0 + 0.45), 0.07, 0.07)
        kit.segment("ax_steel", (p["x"] + rx * 0.85, p["y"] + ry * 0.85, z0 + 0.45), tip, 0.06, 0.06)
        m = Matrix.Translation((tip[0] + rx * 0.3, tip[1] + ry * 0.3, tip[2] - 0.05)) @ Matrix.Rotation(a, 4, "Z")
        kit.obox("ax_steel_dark", m, 0.3, 0.7, 0.1)
        kit.obox("ax_lamp_led", m @ Matrix.Translation((0, 0, -0.055)), 0.24, 0.55, 0.02)
        n += 1
    return n


# ================================================================ barricades ===
def _barricade(kit, x, y, rot, z, board=False):
    """Yellow-and-black striped steel barricade, 2 m, on two splayed feet (local x along it)."""
    stripe = _img(kit, _dirty_stripe())
    with kit.at(x, y, rot, z=z):
        for lx in (-0.9, 0.9):
            kit.box("ax_steel_dirty", lx - 0.03, -0.03, 0.0, lx + 0.03, 0.03, 1.05)
            kit.box("ax_black", lx - 0.05, -0.32, 0.0, lx + 0.05, 0.32, 0.05)
        for zz in (0.35, 1.02):
            kit.box("ax_steel_dirty", -0.95, -0.025, zz - 0.025, 0.95, 0.025, zz + 0.025)
        for sgn in (-1, 1):  # stripes on both faces
            yy = sgn * 0.03
            a, b = (-0.9, 0.9) if sgn < 0 else (0.9, -0.9)
            _quad(kit, "ax_barricade", stripe, [(a, yy, 0.5), (b, yy, 0.5), (b, yy, 0.95), (a, yy, 0.95)])
        if board:
            _quad(kit, "ax_roadwork", _img(kit, "ax_roadwork.png"),
                  [(-0.75, -0.06, 1.1), (0.75, -0.06, 1.1), (0.75, -0.06, 1.95), (-0.75, -0.06, 1.95)])
            kit.box("ax_steel_dark", -0.78, -0.05, 1.07, 0.78, -0.02, 1.98)


def _cone(kit, x, y, z, tipped=False):
    """Dusty, scuffed traffic cone with a faded reflective collar; `tipped` lies it on its side."""
    if tipped:
        m = Matrix.Translation((x, y, z + 0.14)) @ Matrix.Rotation(math.radians(80), 4, "Y")
        kit.cone("ax_orange_dirty", m, 0.16, 0.03, 0.7, segs=8)
        return
    kit.cone("ax_orange_dirty", Matrix.Translation((x, y, z + 0.37)), 0.16, 0.03, 0.7, segs=8)
    kit.cone("ax_white_dirty", Matrix.Translation((x, y, z + 0.47)), 0.105, 0.075, 0.12, segs=8, caps=False)
    kit.box("ax_black", x - 0.2, y - 0.2, z, x + 0.2, y + 0.2, z + 0.03)


def _works(kit, ctx, rng):
    line, c, zr, zt = ctx["line"], ctx["c"], ctx["zr"], ctx["zt"]
    n = 0
    for w in ctx["road_works"]:
        side, s0, s1 = w["side"], w["s0"] - 1.0, w["s1"] + 1.0
        tin = side * (w["t0"] - 0.4)
        k = 0
        s = s0 + 1.0
        while s < s1:  # the traffic side of the trench
            x, y, rot = _frame(ctx, s, tin)
            _barricade(kit, x, y, rot + rng.uniform(-6, 6), zr, board=(k == 1))
            s += 2.1
            k += 1
            n += 1
        for se in (s0, s1):  # ends, across
            for tt in (w["t0"] - 0.4, (w["t0"] + w["t1"]) / 2 - 0.2):
                x, y, rot = _frame(ctx, se, side * (tt + 0.55))
                _barricade(kit, x, y, rot + 90 + rng.uniform(-10, 10), zr)
                n += 1
        for i in range(4):  # cones leading in, against the flow
            s = s0 - 2.0 - i * 2.5 if side > 0 else s1 + 2.0 + i * 2.5
            x, y = line.xy(s, side * (w["t0"] - 0.3 - i * 0.25))
            _cone(kit, x, y, zr, tipped=(i == 2))
    for d in ctx["dug"]:
        side = d["side"]
        for s in (d["s0"] + 0.1, d["s1"] - 0.1):
            x, y, rot = _frame(ctx, s, side * (c + 1.3))
            _barricade(kit, x, y, rot + 90, zt)
            n += 1
        x, y, rot = _frame(ctx, (d["s0"] + d["s1"]) / 2, side * (c + 2.55))
        _barricade(kit, x, y, rot, zt)
        n += 1
    return n


# ================================================================== stalls ===
def _wheel(kit, x, y, z, r, axis="X"):
    kit.cyl("ax_black", x, y, z, r, 0.05, segs=10, axis=axis)


def _chaat_cart(kit, x, y, rot, z):
    """Pushcart with a glass case, steel pots, a banner and a big umbrella; local -y faces the road."""
    with kit.at(x, y, rot, z=z):
        for wx in (-0.75, 0.75):
            kit.cyl("ax_black", wx - 0.03, -0.4, 0.33, 0.33, 0.05, segs=12, axis="X")
            kit.cyl("ax_black", wx - 0.03, 0.4, 0.33, 0.33, 0.05, segs=12, axis="X")
        kit.box("ax_cart_blue", -0.8, -0.5, 0.55, 0.8, 0.5, 0.9)
        kit.box("ax_wood", -0.85, -0.55, 0.9, 0.85, 0.55, 0.94)
        kit.box("ax_glass", -0.7, 0.0, 0.94, 0.5, 0.45, 1.35)
        for i, px in enumerate((-0.55, -0.2, 0.15)):
            kit.cyl("ax_steel_pot", px, -0.28, 0.94, 0.14, 0.22 + 0.05 * i, segs=10)
        kit.cyl("ax_steel_pot", 0.62, -0.25, 0.94, 0.12, 0.3, segs=10)
        _quad(kit, "ax_chaat", _img(kit, "ax_chaat.png"),
              [(-0.8, -0.51, 0.58), (0.8, -0.51, 0.58), (0.8, -0.51, 0.88), (-0.8, -0.51, 0.88)])
        kit.cyl("ax_wood", 0.0, 0.3, 0.94, 0.03, 1.6, segs=6)
        kit.cone("ax_tarp_red", Matrix.Translation((0.0, 0.3, 2.62)), 1.25, 0.05, 0.35, segs=10)
        for hx in (-0.9, 0.9):
            kit.box("ax_wood", hx - 0.04, 0.45, 0.6, hx + 0.04, 0.95, 0.66)


def _coconut_pile(kit, x, y, rot, z, rng):
    with kit.at(x, y, rot, z=z):
        kit.box("ax_tarp_blue", -1.0, -0.6, 0.0, 1.0, 0.6, 0.02)
        for i in range(34):
            r = rng.uniform(0.11, 0.14)
            px, py = rng.uniform(-0.8, 0.8), rng.uniform(-0.45, 0.45)
            h = 0.45 * (1 - (abs(px) / 0.9) ** 2) * (1 - (abs(py) / 0.55) ** 2)
            kit.sphere("ax_coconut" if rng.random() < 0.8 else "ax_coconut_dry", px, py, r + rng.uniform(0, max(0.0, h)),
                       r, segs=7, rings=5, scale=(1.0, 0.9, 1.15))
        kit.box("ax_wood", 1.1, -0.2, 0.0, 1.5, 0.2, 0.35)  # the vendor's stool
        for i in range(3):  # husk heap
            kit.sphere("ax_coconut_dry", -1.3 + rng.uniform(-0.1, 0.1), rng.uniform(-0.3, 0.3), 0.08, 0.16, segs=6,
                       rings=4, scale=(1.4, 1.0, 0.5))


def _petty_shop(kit, x, y, rot, z, rng):
    """Tin kiosk: counter, strips of snack packets, glass jars, a tarp awning and a header board."""
    with kit.at(x, y, rot, z=z):
        kit.box("ax_tin_blue", -0.85, -0.6, 0.0, 0.85, 0.6, 0.95)
        kit.box("ax_tin_blue", -0.85, 0.5, 0.95, 0.85, 0.6, 2.2)
        for sx in (-0.85, 0.8):
            kit.box("ax_tin_blue", sx, -0.6, 0.95, sx + 0.05, 0.6, 2.2)
        kit.box("ax_tin_blue", -0.9, -0.65, 2.2, 0.9, 0.65, 2.28)
        for i in range(4):
            kit.cyl("ax_glass", -0.6 + i * 0.4, -0.45, 0.95, 0.12, 0.25, segs=8)
        mats = ("ax_snack_a", "ax_snack_b", "ax_snack_c", "ax_snack_d")
        for i in range(10):  # hanging packet strips
            px = -0.72 + i * 0.16
            kit.box(mats[rng.randrange(4)], px - 0.06, -0.55, 1.35 + rng.uniform(0, 0.2), px + 0.06, -0.53, 2.15)
        _quad(kit, "ax_petty", _img(kit, "ax_petty.png"),
              [(-0.9, -0.66, 2.28), (0.9, -0.66, 2.28), (0.9, -0.66, 2.73), (-0.9, -0.66, 2.73)])
        m = Matrix.Translation((0.0, -1.05, 2.1)) @ Matrix.Rotation(math.radians(-14), 4, "X")
        kit.obox("ax_tarp_blue", m, 2.1, 1.0, 0.02)
        # the backs and sides are papered with posters and rust; crates and a cooler crowd the side
        kit.box("ax_steel_dirty", -0.87, -0.62, 0.0, 0.87, 0.62, 0.18)
        posters = ("poster_pg.png", "poster_tuition.png", "poster_tolet.png")
        for k, (a, b) in enumerate((((0.55, 0.61), (-0.05, 0.61)), ((-0.1, 0.61), (-0.7, 0.61)))):
            img = kit.image_material(str(kit.sign(posters[(k + rng.randrange(3)) % 3], "avenue_dressing")), rough=0.8,
                                     coat=0.0)
            z0 = rng.uniform(0.9, 1.3)
            _quad(kit, "ax_poster", img, [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z0 + 0.8), (a[0], a[1], z0 + 0.8)])
        img = kit.image_material(str(kit.sign(posters[rng.randrange(3)], "avenue_dressing")), rough=0.8, coat=0.0)
        _quad(kit, "ax_poster", img, [(0.86, -0.3, 1.0), (0.86, 0.3, 1.0), (0.86, 0.3, 1.8), (0.86, -0.3, 1.8)])
        for k in range(rng.randint(2, 4)):  # stacked plastic crates
            mat = ("ax_tarp_red", "ax_cart_blue", "ax_juice_green")[rng.randrange(3)]
            kit.box(mat, -1.45, -0.25 + rng.uniform(-0.05, 0.05), k * 0.3, -0.95, 0.15, k * 0.3 + 0.28)
        kit.box("ax_white_dirty", 0.95, -0.35, 0.0, 1.55, 0.25, 0.85)  # chest cooler
        kit.box("ax_tarp_red", 0.95, -0.36, 0.55, 1.55, -0.35, 0.8)


def _juice_stall(kit, x, y, rot, z, rng):
    """Fresh-juice cart: green body, fruit pyramids in crates, a juicer, glass jars and a red umbrella."""
    with kit.at(x, y, rot, z=z):
        for wx in (-0.7, 0.7):
            kit.cyl("ax_black", wx - 0.03, 0.3, 0.3, 0.3, 0.05, segs=12, axis="X")
        kit.box("ax_juice_green", -0.8, -0.45, 0.5, 0.8, 0.45, 0.95)
        kit.box("ax_wood", -0.85, -0.5, 0.95, 0.85, 0.5, 0.99)
        fruit = ("ax_fruit_orange", "ax_fruit_yellow", "ax_fruit_red", "ax_coconut")
        for i, px in enumerate((-0.55, -0.15, 0.25)):
            kit.box("ax_wood", px - 0.18, -0.4, 0.99, px + 0.18, -0.05, 1.08)
            mat = fruit[(i + rng.randrange(4)) % 4]
            for k in range(7):
                kit.sphere(mat, px + rng.uniform(-0.13, 0.13), -0.22 + rng.uniform(-0.1, 0.1), 1.12 + 0.06 * (k > 3),
                           0.055, segs=6, rings=4)
        kit.box("ax_steel_pot", 0.45, -0.1, 0.99, 0.72, 0.2, 1.35)  # juicer
        for i in range(3):
            kit.cyl("ax_glass", -0.6 + i * 0.3, 0.25, 0.99, 0.09, 0.28, segs=8)
        kit.cyl("ax_wood", 0.0, 0.35, 0.99, 0.03, 1.6, segs=6)
        kit.cone("ax_tarp_red", Matrix.Translation((0.0, 0.35, 2.66)), 1.2, 0.05, 0.32, segs=10)


def _stalls(kit, ctx, rng):
    c, fw, zt, zr = ctx["c"], ctx["fw"], ctx["zt"], ctx["zr"]
    near = []
    for z1, z2 in ctx["junction_zones"]:
        for d in (8, 14, 20, 26, 32):
            near += [(1, z2 + d), (-1, z1 - d), (-1, z2 + d), (1, z1 - d)]
    rng.shuffle(near)
    L = ctx["line"].L
    mid = [(rng.choice((1, -1)), rng.uniform(20, L - 20)) for _ in range(40)]  # mid-block kiosks too
    near += mid
    kinds = ["chaat", "coconut", "petty", "juice", "petty", "petty", "chaat", "juice", "coconut", "petty",
             "petty", "juice", "chaat", "petty"]
    placed = []
    n = 0
    from props import avenue_dressing as dr  # noqa: PLC0415

    for side, s in near:
        if not kinds:
            break
        if _busy(ctx, side, s, 4) or dr.camera_blocked(*ctx["line"].xy(s, side * (c + 1.0)), 2.0) or any(sd == side and abs(s - ts) < 3.2 for ts, sd in ctx["trees"]) \
                or any(p["side"] == side and abs(p["s"] - s) < 2.5 for p in ctx["poles"]) \
                or any(abs(s - ps) < 28 for ps in placed) or ctx["fob_blocked"](side, s) \
                or any(sd == side and a - 3 < s < b + 3 for sd, a, b in ctx["drives"]):
            continue
        kind = kinds.pop(0)
        if kind == "chaat":
            x, y, rot = _face_road(ctx, s, side * (c + 1.15), side)
            _chaat_cart(kit, x, y, rot + rng.uniform(-8, 8), zt)
        elif kind == "coconut":
            x, y, rot = _face_road(ctx, s, side * (c - 0.75), side)
            _coconut_pile(kit, x, y, rot, zr, rng)
        elif kind == "juice":
            x, y, rot = _face_road(ctx, s, side * (c + 1.1), side)
            _juice_stall(kit, x, y, rot + rng.uniform(-8, 8), zt, rng)
        else:
            x, y, rot = _face_road(ctx, s, side * (c + fw - 0.75), side)
            _petty_shop(kit, x, y, rot, zt, rng)
        placed.append(s)
        n += 1
    return n


# ========================================================= forecourt clutter ===
def _aframe(kit, x, y, rot, z, img):
    with kit.at(x, y, rot, z=z):
        mat = _img(kit, img)
        for sgn in (-1, 1):
            yb, yt = sgn * 0.28, sgn * 0.03
            # board leaning in: bottom at |y| 0.28, top at 0.03 (local -y face shows the sign)
            xl = 0.3 * sgn  # the viewer's left edge on this face
            _quad(kit, "ax_aframe", mat, [(xl, yb, 0.02), (-xl, yb, 0.02), (-xl, yt, 0.95), (xl, yt, 0.95)])
            kit.segment("ax_wood", (-0.33, yb, 0.0), (-0.33, yt, 0.98), 0.04, 0.03)
            kit.segment("ax_wood", (0.33, yb, 0.0), (0.33, yt, 0.98), 0.04, 0.03)
        kit.box("ax_wood", -0.35, -0.04, 0.95, 0.35, 0.04, 0.99)


def _valet(kit, x, y, rot, z, full=False):
    """Valet podium with a sign, a chained key box and a beach umbrella (local -y faces the road)."""
    with kit.at(x, y, rot, z=z):
        kit.box("ax_black", -0.35, -0.25, 0.0, 0.35, 0.25, 1.05)
        kit.box("ax_wood", -0.38, -0.28, 1.05, 0.38, 0.28, 1.1)
        _quad(kit, "ax_valet", _img(kit, "ax_valet.png"),
              [(-0.34, -0.26, 0.2), (0.34, -0.26, 0.2), (0.34, -0.26, 0.54), (-0.34, -0.26, 0.54)])
        kit.cyl("ax_steel_dark", 0.55, 0.25, 0.0, 0.025, 2.2, segs=6)
        kit.cone("ax_tarp_red", Matrix.Translation((0.55, 0.25, 2.2)), 1.0, 0.04, 0.3, segs=10)
        kit.box("ax_black", 0.4, 0.1, 0.0, 0.7, 0.4, 0.04)
        if full:  # PARKING FULL board on a stand
            kit.box("ax_steel_dark", -1.05, 0.0, 0.0, -1.0, 0.05, 1.0)
            kit.box("ax_steel_dark", -0.35 - 1.1, -0.2, 0.0, 0.35 - 1.1, 0.2, 0.04)
            _quad(kit, "ax_full", _img(kit, "ax_full.png"),
                  [(-1.5, -0.02, 0.9), (-0.6, -0.02, 0.9), (-0.6, -0.02, 1.35), (-1.5, -0.02, 1.35)])


def _forecourts(kit, ctx, rng):
    c, fw, zt = ctx["c"], ctx["fw"], ctx["zt"]
    B = c + fw
    n_valet = n_frame = 0
    plots = sorted(ctx["frontage"], key=lambda p: (p["side"], p["s"]))
    rng.shuffle(plots)
    menus = ("ax_menu0.png", "ax_menu1.png", "ax_menu2.png", "ax_sale.png")
    for p in plots:
        side, s = p["side"], p["s"]
        if _busy(ctx, side, s, 2) or ctx["fob_blocked"](side, s):
            continue
        if n_valet < 5 and p["style"] in ("glass_box", "converted_bungalow", "mixed_commercial") and rng.random() < 0.5:
            ds = rng.uniform(-p["w"] / 3, p["w"] / 3)
            x, y, rot = _face_road(ctx, s + ds, side * (B - 0.55), side)
            full = rng.random() < 0.5
            _valet(kit, x, y, rot + rng.uniform(-10, 10), zt, full=full)
            n_valet += 1
            if not full:  # the black PARKING FULL board on a post out at the kerb edge (ref_14)
                x, y, rot = _face_road(ctx, s + ds + rng.uniform(-2.5, 2.5), side * (c + 0.45), side)
                from props import avenue_dressing as dr  # noqa: PLC0415

                if not dr.camera_blocked(x, y, 0.8):
                    _full_post(kit, x, y, rot + 180 + rng.uniform(-15, 15), zt)
        if n_frame < 14 and rng.random() < 0.6:
            ds = rng.uniform(-p["w"] / 2.5, p["w"] / 2.5)
            if any(sd == side and abs(s + ds - ts) < 1.5 for ts, sd in ctx["trees"]):
                continue
            x, y, rot = _face_road(ctx, s + ds, side * (B - rng.uniform(0.4, 1.0)), side)
            img = "ax_sale.png" if p["style"] in ("acp_showroom", "glass_box") and rng.random() < 0.6 else rng.choice(menus[:3])
            _aframe(kit, x, y, rot + rng.uniform(-25, 25), zt, img)
            n_frame += 1
    return n_valet, n_frame


# ======================================================= guards and hoardings ===
def _plastic_chair(kit, mat):
    """Moulded plastic chair (the guard's), seat 0.45 m, local -y is the front."""
    kit.box(mat, -0.23, -0.22, 0.42, 0.23, 0.2, 0.46)
    kit.box(mat, -0.23, 0.18, 0.46, 0.23, 0.22, 0.88)
    for lx in (-0.2, 0.2):
        for ly in (-0.19, 0.17):
            kit.box(mat, lx - 0.02, ly - 0.02, 0.0, lx + 0.02, ly + 0.02, 0.44)


def _guards(kit, ctx, rng):
    """Security guards at the brand stores: standing by the steps, or on a plastic chair at the door."""
    from props import avenue_dressing as dr  # noqa: PLC0415
    from props import people_vehicles as pv  # noqa: PLC0415

    for v in range(2):
        dr.source(kit, f"guard_stand_{v}", lambda v=v: pv.person(kit, 900 + v, pose="stand", outfit="office_m"))
        dr.source(kit, f"guard_sit_{v}", lambda v=v: (pv.person(kit, 910 + v, pose="sit", outfit="office_m", seat=0.45),
                                                      _plastic_chair(kit, "ax_chair_white" if v % 2 else "ax_chair_red")))
    c, fw, zt = ctx["c"], ctx["fw"], ctx["zt"]
    n = 0
    for p in ctx["frontage"]:
        if p["style"] not in ("glass_box", "acp_showroom", "rooftop_billboard", "mixed_commercial"):
            continue
        if rng.random() > (0.35 if p["style"] != "mixed_commercial" else 0.12):
            continue
        side, s = p["side"], p["s"] + rng.uniform(-p["w"] / 4, p["w"] / 4)
        if _busy(ctx, side, s, 1.5) or ctx["fob_blocked"](side, s):
            continue
        # by the door, not out on the path; mostly standing (a lone guard sat bolt upright in a chair on the
        # footpath read as a CG tell)
        x, y, rot = _face_road(ctx, s, side * (c + fw + rng.uniform(1.2, 2.2)), side)
        key = f"guard_{'sit' if rng.random() < 0.12 else 'stand'}_{rng.randrange(2)}"
        dr.put(kit, key, x, y, rot + rng.uniform(-35, 35), z=zt)
        n += 1
    return n


def _hoarding(kit, ctx, s, side, face, rng):
    """Roadside hoarding on a two-leg steel frame at the building line, angled to catch the traffic."""
    from props import frontage as fr  # noqa: PLC0415

    zt = ctx["zt"]
    bw = rng.uniform(9.0, 12.0)
    bh = bw / 2.67
    base = rng.uniform(5.5, 7.5)
    x, y, rot = _face_road(ctx, s, side * (ctx["c"] + ctx["fw"] + 0.6), side)
    with kit.at(x, y, rot + side * rng.uniform(12, 25), z=zt):
        for lx in (-bw / 3, bw / 3):
            kit.box("ax_steel_dirty", lx - 0.2, 0.3, 0.0, lx + 0.2, 0.7, base + bh)
            kit.segment("ax_steel_dirty", (lx, 2.2, 0.0), (lx, 0.5, base + bh * 0.5), 0.14, 0.14)
            kit.box("ax_concrete", lx - 0.45, 0.05, 0.0, lx + 0.45, 0.95, 0.3)
        kit.box("ax_steel_dirty", -bw / 2 - 0.15, -0.05, base - 0.15, bw / 2 + 0.15, 0.3, base + bh + 0.15)
        u0, v0, u1, v1 = fr.billboard_uv(face % 4)
        _quad(kit, "ax_hoarding", kit.MATS["fr_atlas_art"], [(-bw / 2, -0.06, base), (bw / 2, -0.06, base),
                                                              (bw / 2, -0.06, base + bh), (-bw / 2, -0.06, base + bh)],
              ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
        kit.box("ax_steel_dark", -bw / 2, -0.9, base - 0.35, bw / 2, -0.05, base - 0.3)  # catwalk
        for k in range(4):
            lx = -bw / 2 + (k + 0.5) * bw / 4
            kit.segment("ax_steel_dark", (lx, -0.5, base - 0.3), (lx, -1.4, base + 0.2), 0.04, 0.04)
            kit.box("ax_led", lx - 0.22, -1.55, base + 0.12, lx + 0.22, -1.3, base + 0.28)


def _hoardings(kit, ctx, rng):
    from props import frontage as fr  # noqa: PLC0415

    fr.materials(kit)
    L = ctx["line"].L
    n = 0
    s = rng.uniform(40, 90)
    while s < L - 40:
        side = 1 if n % 2 == 0 else -1
        for ds in (0, 5, -5, 10, -10, 15, -15, 20, -20, 25, -25):
            ss = s + ds
            if _busy(ctx, side, ss, 4) or ctx["fob_blocked"](side, ss) \
                    or any(sd == side and abs(ss - ts) < 2.5 for ts, sd in ctx["trees"]) \
                    or any(p["side"] == side and abs(p["s"] - ss) < 2.5 for p in ctx["poles"]) \
                    or any(f["side"] == side and f["style"] == "converted_bungalow" and abs(f["s"] - ss) < f["w"] / 2 + 6
                           for f in ctx["frontage"]):
                continue
            _hoarding(kit, ctx, ss, side, n + 1, rng)
            n += 1
            break
        s += rng.uniform(60, 110)
    return n


def _full_post(kit, x, y, rot, z):
    """Black 'PARKING FULL / ಪಾರ್ಕಿಂಗ್ ಭರ್ತಿ' board on a single post in a weighted base; face towards local +y."""
    with kit.at(x, y, rot, z=z):
        kit.cyl("ax_black", 0.0, 0.0, 0.0, 0.25, 0.07, segs=10)
        kit.cyl("ax_steel_dark", 0.0, 0.0, 0.07, 0.025, 1.05, segs=6)
        kit.box("ax_black", -0.34, -0.03, 1.0, 0.34, 0.0, 1.46)
        _quad(kit, "ax_full_kn", _img(kit, "ax_full_kn.png"),
              [(0.32, 0.005, 1.02), (-0.32, 0.005, 1.02), (-0.32, 0.005, 1.44), (0.32, 0.005, 1.44)])


def _mesh_barricade(kit, x, y, rot, z, lean=0.0):
    """BBMP yellow pipe-frame barricade (2.0 x 1.15 m) with see-through wire mesh and a bilingual header;
    two tube feet. Local x along it; `lean` tips it (deg) as they sit on the uneven kerb."""
    face = _img(kit, "ax_bbmp_mesh.png")
    with kit.at(x, y, rot, z=z):
        m = Matrix.Rotation(math.radians(lean), 4, "X")
        pts = [m @ Vector(p) for p in ((-1.0, 0, 0.12), (1.0, 0, 0.12), (1.0, 0, 1.27), (-1.0, 0, 1.27))]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            kit.segment("ax_yellow_pipe", a, b, 0.05, 0.05)
        for lx in (-0.85, 0.85):
            kit.segment("ax_yellow_pipe", m @ Vector((lx, 0, 0.12)), (lx, 0, 0.0), 0.045, 0.045)
            kit.box("ax_yellow_pipe", lx - 0.03, -0.35, 0.0, lx + 0.03, 0.35, 0.05)
        for sgn in (1, -1):  # both faces
            yy = sgn * 0.012
            c = [m @ Vector((sx, yy, zz)) for sx, zz in ((-0.98, 0.14), (0.98, 0.14), (0.98, 1.25), (-0.98, 1.25))]
            if sgn > 0:
                c = [c[1], c[0], c[3], c[2]]
            _quad(kit, "ax_bbmp_mesh", face, c)


@contextmanager
def _tilt(kit, deg, axis="X"):
    """Push a tilt (deg about local x) onto kit's transform stack for the enclosed geometry."""
    if not deg:
        yield
        return
    kit._XF.append(kit.xf() @ Matrix.Rotation(math.radians(deg), 4, axis))
    try:
        yield
    finally:
        kit._XF.pop()


def _police_barricade(kit, x, y, rot, z, board=False, lean=0.0):
    """Traffic-police steel barricade: red/white chevrons over a blue bilingual strip on a tube frame; sun-faded,
    scratched and dust-splashed (signs/avenue_dressing/ax_police_worn.png). `lean` (deg) tips a knocked one."""
    worn = Path(__file__).resolve().parents[1] / "signs" / "avenue_dressing" / "ax_police_worn.png"
    panel = kit.image_material(str(worn), rough=0.75, coat=0.0) if worn.exists() else _img(kit, "ax_police_panel.png")
    with kit.at(x, y, rot, z=z), _tilt(kit, lean):
        if lean:  # knocked askew: the frame tipped back on its feet, one foot kicked out
            kit.box("ax_black", 0.9, -0.2, 0.0, 1.0, 0.52, 0.05)
        for lx in (-0.95, 0.95):
            kit.box("ax_steel_dirty", lx - 0.03, -0.03, 0.0, lx + 0.03, 0.03, 1.12)
            kit.box("ax_black", lx - 0.05, -0.36, 0.0, lx + 0.05, 0.36, 0.05)
        kit.box("ax_steel_dirty", -1.0, -0.025, 0.2, 1.0, 0.025, 0.25)
        for sgn in (-1, 1):
            yy = sgn * 0.03
            a, b = (-0.92, 0.92) if sgn < 0 else (0.92, -0.92)
            _quad(kit, "ax_police", panel, [(a, yy, 0.45), (b, yy, 0.45), (b, yy, 1.02), (a, yy, 1.02)])
        if board:
            _quad(kit, "ax_roadwork_kn", _img(kit, "ax_roadwork_kn.png"),
                  [(-0.6, -0.07, 1.1), (0.6, -0.07, 1.1), (0.6, -0.07, 1.85), (-0.6, -0.07, 1.85)])
            kit.box("ax_steel_dark", -0.63, -0.06, 1.07, 0.63, -0.03, 1.88)


def _junction_barricades(kit, ctx, rng):
    """Ref_03: at each signal junction a few loose BBMP mesh barricades on the footpath corner and traffic-police
    barricades channelling the lane by the median nose; never a tidy line."""
    from props import avenue_dressing as dr  # noqa: PLC0415

    c, zt, zr, med = ctx["c"], ctx["zt"], ctx["zr"], ctx.get("median", 1.8)
    # baked once, placed as linked duplicates (web budget: ~45 barricades share four meshes)
    dr.source(kit, "axb_police", lambda: _police_barricade(kit, 0.0, 0.0, 0.0, 0.0))
    dr.source(kit, "axb_police_board", lambda: _police_barricade(kit, 0.0, 0.0, 0.0, 0.0, board=True))
    dr.source(kit, "axb_police_lean", lambda: _police_barricade(kit, 0.0, 0.0, 0.0, 0.0, lean=4.0))
    dr.source(kit, "axb_mesh", lambda: _mesh_barricade(kit, 0.0, 0.0, 0.0, 0.0))
    dr.source(kit, "axb_mesh_lean", lambda: _mesh_barricade(kit, 0.0, 0.0, 0.0, 0.0, lean=5.0))
    n = 0
    for z1, z2 in ctx["junction_zones"]:
        corners = [(1, z2, 1), (-1, z1, -1), (1, z1, -1), (-1, z2, 1)]
        rng.shuffle(corners)
        for side, s_edge, away in corners[: rng.choice((1, 1, 2))]:
            # a police barricade pair on the road beside the median nose, just past the zebra, angled
            s0 = s_edge + away * rng.uniform(3.5, 6.0)
            if not 10 < s0 < ctx["line"].L - 10 or ctx["fob_blocked"](side, s0):
                continue
            for k in range(rng.randint(1, 2)):
                x, y, rot = _frame(ctx, s0 + away * k * 2.3, side * (med / 2 + 0.9 + k * rng.uniform(0.3, 1.2)))
                # never the hero of a critic frame: nothing planted in the middle 40 % of a view (ref_03 / ref_09 have
                # them off to the side, half hidden by traffic)
                if dr.camera_blocked(x, y, 1.2) or dr.in_frame_centre(x, y, 0.4, 60.0):
                    continue
                key = "axb_police_board" if k == 0 and rng.random() < 0.35 else rng.choice(("axb_police", "axb_police_lean"))
                dr.put(kit, key, x, y, rot + rng.uniform(-18, 18) + (90 if k and rng.random() < 0.4 else 0), z=zr)
                n += 1
            # BBMP mesh barricades stacked loosely on the footpath corner
            sc = s_edge + away * rng.uniform(4.0, 9.0)
            if _busy(ctx, side, sc, 1.0) or any(sd == side and abs(sc - ts) < 2.2 for ts, sd in ctx["trees"]) \
                    or any(p["side"] == side and abs(p["s"] - sc) < 2.0 for p in ctx["poles"]):
                continue
            for k in range(rng.randint(1, 3)):
                x, y, rot = _frame(ctx, sc + away * k * rng.uniform(1.6, 2.2), side * (c + rng.uniform(0.5, 1.2)))
                if dr.camera_blocked(x, y, 1.2):
                    continue
                flip = rng.random() < 0.5  # the lean variant tips either way
                dr.put(kit, rng.choice(("axb_mesh", "axb_mesh_lean")), x, y, rot + rng.uniform(-14, 14) + (180 if flip else 0),
                       z=zt)
                n += 1
    return n


def _huddles(kit, ctx, rng):
    """Groups of 3-5 people standing in a loose ring outside cafés, pubs and showrooms (ref_14: the queue outside
    a bar, smokers by the door), plus the odd pair perched on a parked scooter."""
    from props import avenue_dressing as dr  # noqa: PLC0415

    c, fw, zt = ctx["c"], ctx["fw"], ctx["zt"]
    n = 0
    plots = [p for p in ctx["frontage"] if p["style"] in ("glass_box", "converted_bungalow", "mixed_commercial",
                                                          "acp_showroom")]
    rng.shuffle(plots)
    last = []
    for p in plots:
        if n >= 14:
            break
        side = p["side"]
        s = p["s"] + rng.uniform(-p["w"] / 3, p["w"] / 3)
        if _busy(ctx, side, s, 1.5) or ctx["fob_blocked"](side, s) or any(abs(s - q) < 25 for q in last) \
                or any(sd == side and abs(s - ts) < 2.0 for ts, sd in ctx["trees"]) \
                or any(q["side"] == side and abs(q["s"] - s) < 1.5 for q in ctx["poles"]):
            continue
        cx, cy = ctx["line"].xy(s, side * (c + fw - rng.uniform(0.9, 1.4)))
        k = rng.randint(3, 5)
        r = 0.45 + 0.08 * k
        a0 = rng.uniform(0, math.tau)
        for i in range(k):
            a = a0 + i * math.tau / k + rng.uniform(-0.35, 0.35)
            rr = r * rng.uniform(0.85, 1.2)
            px, py = cx + rr * math.cos(a), cy + rr * math.sin(a)
            key = f"pstand_{rng.randrange(dr.N_STAND)}" if rng.random() < 0.8 else f"ped_{rng.randrange(dr.N_PEDS)}"
            dr.put(kit, key, px, py, dr.heading_deg(cx - px, cy - py) + rng.uniform(-25, 25), z=zt)
        # their scooters, nosed in at the kerb in front of the door (ref_14: the bikes outside the bar)
        if rng.random() < 0.55:
            kx, ky, krot = _face_road(ctx, s + rng.uniform(-1.5, 1.5), side * (c + 1.0), side)
            dr.put_scooter_row(kit, rng, kx, ky, krot + rng.uniform(-8, 8), zt, rng.randint(2, 4), spacing=0.9,
                               angle=rng.uniform(55, 75))
        last.append(s)
        n += 1
    return n


# ============================================================ critic-pin set dressing ===
def _pin_station(ctx, name):
    """(s, t, g, half) of a named critic pin on the avenue line (g: +1 looking along +s), or None."""
    from props import avenue_dressing as dr  # noqa: PLC0415

    p = dr.critic_pin(name)
    if p is None:
        return None
    ex, ey, dx, dy, half = p
    line = ctx["line"]
    L = line.L
    best = min(range(int(L) + 1), key=lambda k: (line.xy(k)[0] - ex) ** 2 + (line.xy(k)[1] - ey) ** 2)
    s = min((best + i / 10 for i in range(-10, 11) if 0 <= best + i / 10 <= L),
            key=lambda q: (line.xy(q)[0] - ex) ** 2 + (line.xy(q)[1] - ey) ** 2)
    px, py = line.xy(s)
    a = line.angle(s)
    t = -(ex - px) * math.sin(a) + (ey - py) * math.cos(a)
    if abs(t) > ctx["c"] + ctx["fw"] + 8 or not 5 < s < L - 5:
        return None
    return s, t, (1 if dx * math.cos(a) + dy * math.sin(a) >= 0 else -1), half


def _wires_across(kit, ctx, rng, s, n, z0=6.2):
    """A loose bundle of n cables slung across the whole road at station s, building line to building line
    (onto the frontage plot-line bundles; props/frontage.py hangs one 0.6 m in front of each plot ~5.9 m up)."""
    B, zt = ctx["c"] + ctx["fw"] - 0.6, ctx["zt"]
    sb = s + rng.uniform(-4, 4)
    for _ in range(n):
        ax, ay = ctx["line"].xy(s + rng.uniform(-0.4, 0.4), B)
        bx, by = ctx["line"].xy(sb + rng.uniform(-0.4, 0.4), -B)
        _catenary(kit, (ax, ay, zt + z0 + rng.uniform(-0.4, 0.5)), (bx, by, zt + z0 + rng.uniform(-0.4, 0.5)),
                  rng.uniform(1.1, 2.4), n=10, w=rng.uniform(0.016, 0.03))


def _potted_edge(kit, ctx, rng, side, s0, s1):
    """A row of terracotta and cement pots with shrubs along a shop setback (ref_09's planted edge)."""
    B, zt = ctx["c"] + ctx["fw"], ctx["zt"]
    s = s0
    n = 0
    while s < s1:
        if not any(sd == side and abs(s - ts) < 1.2 for ts, sd in ctx["trees"]):
            x, y = ctx["line"].xy(s, side * (B - rng.uniform(0.35, 0.55)))
            r = rng.uniform(0.22, 0.34)
            h = rng.uniform(0.35, 0.6)
            kit.cyl(rng.choice(("ax_pot", "ax_pot", "ax_pot_cement")), x, y, zt, r * 0.8, h, segs=10, r_top=r)
            leaf = rng.choice(("ax_shrub", "ax_shrub2", "ax_shrub3"))
            for k in range(rng.randint(2, 4)):  # a lumpy shrub, not a ball
                rr = r * rng.uniform(0.8, 1.35)
                kit.sphere(leaf, x + rng.uniform(-0.15, 0.15), y + rng.uniform(-0.15, 0.15), zt + h + rr * 0.6 + k * 0.12,
                           rr, segs=8, rings=5, scale=(1.0, 1.0, rng.uniform(0.8, 1.3)))
            n += 1
        s += rng.uniform(0.75, 1.3)
    return n


def _pin_extras(kit, ctx, rng):
    """Round 4: what the reference photos show at the critic pins, in this module's terms: ref_03's sagging wires
    over the junction and the ragged BBMP barricades on the left, ref_14's PARKING FULL post at the kerb, ref_09's
    potted shop edge, ref_26's single wire across the road."""
    from props import avenue_dressing as dr  # noqa: PLC0415

    rng = random.Random(7070)  # own stream: the rest of the extras stay put
    c, zr, zt = ctx["c"], ctx["zr"], ctx["zt"]
    n = 0
    p = _pin_station(ctx, "crit_03")
    if p:
        s0, _, g, _ = p
        for a, k in ((13.0, 4), (21.0, 3), (34.0, 6)):
            _wires_across(kit, ctx, rng, s0 + g * a, k, z0=rng.uniform(6.4, 7.4))
        side = g  # the left of the frame
        base = rng.uniform(19.0, 21.0)
        for k, (dt, key) in enumerate(((0.9, "axb_mesh"), (2.9, "axb_mesh_lean"), (4.8, "axb_police_lean"))):
            x, y, rot = _frame(ctx, s0 + g * (base + k * rng.uniform(0.4, 1.2)), side * (c - dt))
            dr.put(kit, key, x, y, rot + 90 + rng.uniform(-12, 12), z=zr)
            n += 1
        x, y, rot = _frame(ctx, s0 + g * (base + 3.2), side * (c - 1.8))
        _barricade(kit, x, y, rot + 80, zr)
        n += 1
    p = _pin_station(ctx, "crit_26")
    if p:
        s0, _, g, _ = p
        _wires_across(kit, ctx, rng, s0 + g * 40.0, 2, z0=7.6)
    p = _pin_station(ctx, "crit_14")
    if p:
        s0, t0, g, _ = p
        side = 1 if t0 >= 0 else -1
        x, y, rot = _frame(ctx, s0 + g * 10.5, side * (c + 0.5))
        _full_post(kit, x, y, rot + (90 if g > 0 else -90) + rng.uniform(-20, 20), zt)
        n += 1
    p = _pin_station(ctx, "crit_09")
    if p:
        s0, t0, _, _ = p
        n += _potted_edge(kit, ctx, rng, -1 if t0 >= 0 else 1, s0 - 9.0, s0 + 12.0)
    return n


# ===================================================================== API ===
def build_extras(kit, ctx):
    """Build everything above in the current kit layer. Returns a dict of counts."""
    _mats(kit)
    rng = random.Random(ctx.get("seed", 0) * 613 + 29)
    counts = {}
    if ctx.get("fob"):
        counts["fob"] = _fob(kit, ctx, ctx["fob"])
    counts["cable_spans"] = _cables(kit, ctx, rng)
    counts["pole_lamps"] = _pole_lamps(kit, ctx)
    counts["barricades"] = _works(kit, ctx, rng)
    counts["stalls"] = _stalls(kit, ctx, rng)
    counts["valets"], counts["a_frames"] = _forecourts(kit, ctx, rng)
    counts["guards"] = _guards(kit, ctx, rng)
    counts["junction_barricades"] = _junction_barricades(kit, ctx, rng)
    counts["huddles"] = _huddles(kit, ctx, rng)
    counts["hoardings"] = _hoardings(kit, ctx, rng)
    counts["pin_extras"] = _pin_extras(kit, ctx, rng)
    return counts
