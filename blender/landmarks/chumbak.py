"""Chumbak store — colourful G+2 block of stacked volumes (Indiranagar).

Coral volume on the left with Rajasthani-folk peacock panels, a teal volume on
the right with a mustard band and a big 3D owl mascot, pink/teal shopfronts,
and a brown wooden fascia carrying Chumbak's official logo as cream 3D letters.

Sign: blender/signs/chumbak/logo3d.json — extruded from a vtracer trace of the
official logo PNG (https://www.chumbak.com/cdn/shop/files/test.png, same artwork
as .../files/9-1.png). The owl mascot has no official 3D file, so it is modelled
procedurally here. Facade artwork: signs/chumbak/art.html -> art_*.png.

Local frame: plot centre at origin, shopfront facing -y, x to the right.
"""

import json
import math
import random

from mathutils import Matrix

from kit import parts

from landmarks import _hero

FOOTPRINT = (11.5, 10.0)

# Building extents (before the plot recentring in build()).
XL, XM, XR = -4.5, -1.7, 4.5  # left edge, coral/teal junction, right edge
YF, YB = -4.0, 3.0  # coral front face, back face
YT = -4.3  # teal volume front face (steps forward)
G = 0.2  # plinth top
F1 = 3.6  # ground-floor head (left block)
BAND = 4.2  # top of the ikat band
TEAL_Z0 = 4.5  # teal volume starts above the fascia
TEAL_TOP = 10.0
CORAL_TOP = 10.8

PALETTE = {
    "coral": "#E2543A",
    "teal": "#1FA38E",
    "mustard": "#E3A626",
    "pink": "#EC87A6",
}


def build(kit):
    _materials(kit)
    with kit.at(0.0, 1.0):
        _plinth(kit)
        _ground_floor(kit)
        _interior(kit)
        _coral_volume(kit)
        _teal_volume(kit)
        _fascia(kit)
        _owl(kit, 1.9, YT - 0.02, 7.55)
        _planters(kit)
        _roof(kit)


# ------------------------------------------------------------ materials ---
def _materials(kit):
    for name, hex_col in PALETTE.items():
        kit.flat(f"chumbak_{name}", hex_col, rough=0.82, bevel=True)
    kit.textured("chumbak_wood", "brown_planks_05", 1.6, tint="#E0A57C", normal_strength=0.5)
    kit.flat("chumbak_cream", "#F6E9CC", rough=0.45, bevel=False)
    kit.flat("chumbak_glass", "#B8D2D8", rough=0.03, coat=0.6, alpha=0.16)
    kit.flat("chumbak_dark_glass", "#20282E", rough=0.08, coat=0.6)
    kit.flat("chumbak_frame", "#2E7F75", rough=0.4, bevel=True)
    kit.flat("chumbak_door_frame", "#3A3F42", rough=0.35, metal=0.6)
    kit.flat("chumbak_pink_int", "#F3AEBE", rough=0.7)
    kit.flat("chumbak_floor", "#D9C3A5", rough=0.4, coat=0.3)
    kit.flat("chumbak_light", "#FFFFFF", rough=0.3, emission=("#FFF0DA", 5.0))
    kit.flat("chumbak_shelf", "#E7B84E", rough=0.5)
    kit.flat("chumbak_ball", "#63A93C", rough=0.7)
    kit.flat("chumbak_owl_body", "#A55A4B", rough=0.55, coat=0.3)
    kit.flat("chumbak_owl_wing", "#3DAE9C", rough=0.5, coat=0.3)
    kit.flat("chumbak_owl_eye", "#FAF0DC", rough=0.35, coat=0.4)
    kit.flat("chumbak_owl_iris", "#EAA93A", rough=0.35, coat=0.4)
    kit.flat("chumbak_owl_pupil", "#2A1A14", rough=0.2, coat=0.6)
    kit.flat("chumbak_owl_beak", "#E57A2B", rough=0.4)
    kit.flat("chumbak_owl_pink", "#EE9DB4", rough=0.5)
    kit.flat("chumbak_roof", "#B9B6B0", rough=0.85)
    kit.flat("chumbak_tank", "#8C8F91", rough=0.6, bevel=True)
    for i, col in enumerate(("#E8705A", "#45B5A5", "#E4B448", "#EE9DB4", "#6A3C8E", "#D8342E", "#F6E9CC", "#2F5BC0")):
        kit.flat(f"chumbak_prod{i}", col, rough=0.45, coat=0.2)


def _paint(kit, stem, a, b, height, offset=0.0):
    """Painted artwork panel (signs/chumbak/art_<stem>.png) as a decal."""
    path = kit.sign(f"art_{stem}.png", "chumbak")
    kit.image_material(path, rough=0.7, coat=0.05, name=f"chumbak_{stem}")
    return kit.decal(path, a, b, height, offset=offset, rough=0.7)


# --------------------------------------------------------------- plinth ---
def _plinth(kit):
    kit.box("concrete", -5.6, -6.2, 0.0, 5.6, 3.6, G)


# --------------------------------------------------------- ground floor ---
def _ground_floor(kit):
    box = kit.box
    teal, pink = "chumbak_teal", "chumbak_pink"
    # left block (teal) with a big side window and a front window
    wz0, wz1 = 0.75, 3.15
    sy0, sy1 = -3.3, 1.9  # side window span
    fx0, fx1 = -4.0, -2.2  # front window span
    t = 0.25
    # side wall (x = XL)
    box(teal, XL, YF, G, XL + t, YB, wz0)
    box(teal, XL, YF, wz1, XL + t, YB, F1)
    box(teal, XL, YF, wz0, XL + t, sy0, wz1)
    box(teal, XL, sy1, wz0, XL + t, YB, wz1)
    # front wall (y = YF)
    box(teal, XL, YF, G, XM, YF + t, wz0)
    box(teal, XL, YF, wz1, XM, YF + t, F1)
    box(teal, XL, YF, wz0, fx0, YF + t, wz1)
    box(teal, fx1, YF, wz0, XM, YF + t, wz1)
    # chunky dark-teal frames + glass
    _window_frame(kit, "x", XL, sy0, sy1, wz0, wz1)
    _window_frame(kit, "y", YF, fx0, fx1, wz0, wz1)
    box("chumbak_glass", XL + 0.1, sy0, wz0, XL + 0.12, sy1, wz1)
    box("chumbak_glass", fx0, YF + 0.1, wz0, fx1, YF + 0.12, wz1)

    # teal-block ground floor: pink pilasters, glass shopfront with doors
    sf = YT + 0.45  # shopfront glass line
    box(pink, XM, YT, G, XM + 0.8, sf + 0.2, 3.3)
    box(pink, 3.95, YT, G, XR, sf + 0.2, 3.3)
    box(pink, XR - 0.25, sf, G, XR, YB, TEAL_Z0)  # right side wall
    box(pink, XM, YT, 3.3, XR, sf + 0.2, TEAL_Z0)  # head behind the fascia
    gx0, gx1 = XM + 0.8, 3.95
    box("chumbak_glass", gx0, sf, G, gx1, sf + 0.02, 3.3)
    door0, door1 = 0.75, 2.55
    frame = "chumbak_door_frame"
    for x in (gx0 + 0.02, door0, (door0 + door1) / 2, door1, gx1 - 0.02):
        box(frame, x - 0.04, sf - 0.05, G, x + 0.04, sf + 0.05, 3.3)
    box(frame, gx0, sf - 0.05, 2.55, gx1, sf + 0.05, 2.63)  # transom
    box(frame, gx0, sf - 0.05, G, gx1, sf + 0.05, G + 0.12)
    box(frame, gx0, sf - 0.05, 3.22, gx1, sf + 0.05, 3.3)
    for x in (door0 + 0.72, door1 - 0.72):  # door pulls
        box("steel", x - 0.02, sf - 0.1, 0.9, x + 0.02, sf - 0.06, 1.9)
    box("concrete", door0 - 0.1, sf - 0.6, G, door1 + 0.1, sf, G + 0.06)  # threshold
    # back walls
    box(teal, XL, YB - 0.25, G, XR, YB, F1)


def _window_frame(kit, axis, plane, a0, a1, z0, z1, w=0.14, proud=0.08):
    """Chunky rectangular frame around an opening in a wall at x=plane or y=plane."""
    mat = "chumbak_frame"

    def fb(u0, u1, v0, v1):
        if axis == "x":
            kit.box(mat, plane - proud, u0, v0, plane + 0.12, u1, v1)
        else:
            kit.box(mat, u0, plane - proud, v0, u1, plane + 0.12, v1)

    fb(a0 - w, a1 + w, z0 - w, z0)
    fb(a0 - w, a1 + w, z1, z1 + w)
    fb(a0 - w, a0, z0, z1)
    fb(a1, a1 + w, z0, z1)


# ------------------------------------------------------------- interior ---
def _interior(kit):
    rng = random.Random(71)
    box = kit.box
    x0, x1, y0, y1 = XL + 0.25, XR - 0.25, YF + 0.25, YB - 0.25
    box("chumbak_floor", x0, y0, G, x1, y1, G + 0.02)
    box("chumbak_pink_int", x0, y1 - 0.05, G, x1, y1, F1)  # back wall
    box("chumbak_pink_int", x0, y0, 3.35, x1, y1, 3.45)  # ceiling
    for lx in (-3.1, -0.4, 2.4):
        for ly in (-2.4, 0.4):
            box("chumbak_light", lx - 0.5, ly - 0.5, 3.32, lx + 0.5, ly + 0.5, 3.35)
    box("chumbak_pink_int", XM - 0.05, 0.3, G, XM + 0.05, y1, 3.35)  # partial divider

    # back-wall shelving across the whole shop
    def shelf_unit(ux0, ux1, back, depth=0.4):
        for z in (0.5, 1.15, 1.8, 2.45):
            box("chumbak_shelf", ux0, back - depth, z - 0.03, ux1, back, z)
            _products(kit, rng, ux0 + 0.05, ux1 - 0.05, back - depth + 0.05, back - 0.05, z)
        for x in (ux0, ux1):
            box("chumbak_shelf", x - 0.03, back - depth, G, x + 0.03, back, 2.9)

    shelf_unit(-4.1, -2.1, y1)
    shelf_unit(-1.3, 1.2, y1)
    shelf_unit(1.4, 4.1, y1)
    # side-wall shelving in the teal shop
    with kit.at(x1, 0.0, -90):
        shelf_unit(-2.2, -0.2, 0.0, depth=0.35)

    # window display plinths (left block) with vases and cushions
    for (px, py, h, col) in ((-4.0, -2.8, 0.55, 2), (-3.9, -1.6, 0.85, 2), (-3.3, -3.45, 0.4, 0), (-2.6, -3.45, 0.7, 2)):
        box(f"chumbak_prod{col}", px - 0.25, py - 0.25, G, px + 0.25, py + 0.25, G + h)
        _vase(kit, rng, px, py, G + h)
    for i, (cx, cy) in enumerate(((-4.0, -0.4), (-4.0, 0.5), (-3.5, 0.0))):
        box(f"chumbak_prod{(5, 0, 3)[i]}", cx - 0.25, cy - 0.25, G + 0.4 + i * 0.05, cx + 0.25, cy + 0.25, G + 0.62 + i * 0.05)
    box("chumbak_prod1", -4.2, -0.8, G, -3.2, 0.9, G + 0.4)
    # centre table in the teal shop
    box("chumbak_prod1", 0.9, -1.6, G, 2.6, -0.6, G + 0.8)
    _products(kit, rng, 1.0, 2.5, -1.5, -0.7, G + 0.8)
    box("chumbak_prod3", -0.9, -2.9, G, 0.1, -2.1, G + 0.55)
    _products(kit, rng, -0.8, 0.0, -2.8, -2.2, G + 0.55)


def _vase(kit, rng, x, y, z):
    mat = f"chumbak_prod{rng.choice((0, 1, 5, 7))}"
    h = rng.uniform(0.3, 0.55)
    kit.cyl(mat, x, y, z, 0.1, h * 0.7, segs=12, r_top=0.13)
    kit.cyl(mat, x, y, z + h * 0.7, 0.13, h * 0.3, segs=12, r_top=0.05)


def _products(kit, rng, x0, x1, y0, y1, z):
    """Row of colourful mugs, boxes, vases and cushions on a shelf top at z."""
    x = x0
    while x < x1 - 0.1:
        kind = rng.random()
        mat = f"chumbak_prod{rng.randrange(8)}"
        yc = (y0 + y1) / 2 + rng.uniform(-0.04, 0.04)
        if kind < 0.35:
            w = rng.uniform(0.12, 0.28)
            kit.box(mat, x, yc - 0.1, z, x + w, yc + 0.1, z + rng.uniform(0.15, 0.4))
        elif kind < 0.7:
            w = 0.16
            kit.cyl(mat, x + w / 2, yc, z, 0.07, rng.uniform(0.1, 0.22), segs=10)
        else:
            w = 0.22
            _vase(kit, rng, x + w / 2, yc, z)
        x += w + rng.uniform(0.04, 0.12)


# ---------------------------------------------------------- coral block ---
def _coral_volume(kit):
    box = kit.box
    coral = "chumbak_coral"
    # pink ikat band wrapping the ground-floor head
    box("chumbak_pink", XL - 0.06, YF - 0.06, F1, XM, YB, BAND)
    pass  # simplified: solid colour block
    _paint(kit, "ikat_pink_short", (XL - 0.06, YF - 0.065, F1), (XM, YF - 0.065, F1), BAND - F1)
    # coral mass, with a recessed dark window strip on the side between floors
    strip0, strip1 = 7.0, 7.55
    box(coral, XL + 0.25, YF, BAND, XM, YB, CORAL_TOP)
    box(coral, XL, YF, BAND, XL + 0.25, YF + 0.25, CORAL_TOP)  # front corner pier
    box(coral, XL, YF + 0.25, BAND, XL + 0.25, YB, strip0)
    box(coral, XL, YF + 0.25, strip1, XL + 0.25, YB, CORAL_TOP)
    box("chumbak_dark_glass", XL + 0.2, YF + 0.3, strip0, XL + 0.25, YB - 0.3, strip1)
    for y in (-2.7, -1.2, 0.3, 1.8):
        box("chumbak_door_frame", XL + 0.17, y - 0.03, strip0, XL + 0.2, y + 0.03, strip1)
    # mustard peacock panel (proud) on floor 1, coral peacocks painted on floor 2
    box("chumbak_mustard", XL - 0.1, YF + 0.1, BAND + 0.1, XL, YB - 0.1, strip0 - 0.08)
    pass  # simplified: solid colour block
    pass  # simplified: solid colour block
    # triangle frieze at the top of both visible faces
    pass  # simplified: solid colour block
    _paint(kit, "frieze", (XL, YF - 0.005, CORAL_TOP - 0.4), (XM, YF - 0.005, CORAL_TOP - 0.4), 0.32)
    # tall slit window on the coral front
    sx0, sx1 = -2.75, -2.25
    box("chumbak_dark_glass", sx0, YF - 0.01, BAND + 0.35, sx1, YF + 0.05, CORAL_TOP - 0.7)
    box("chumbak_frame", sx0 - 0.06, YF - 0.06, BAND + 0.3, sx1 + 0.06, YF + 0.02, BAND + 0.37)
    # roof slab
    box("chumbak_roof", XL + 0.12, YF + 0.12, CORAL_TOP, XM - 0.12, YB - 0.12, CORAL_TOP + 0.04)
    box(coral, XL, YF, CORAL_TOP, XM, YF + 0.12, CORAL_TOP + 0.25)
    box(coral, XL, YF, CORAL_TOP, XL + 0.12, YB, CORAL_TOP + 0.25)
    box(coral, XL, YB - 0.12, CORAL_TOP, XM, YB, CORAL_TOP + 0.25)


# ----------------------------------------------------------- teal block ---
def _teal_volume(kit):
    box = kit.box
    teal, mustard = "chumbak_teal", "chumbak_mustard"
    box(teal, XM, YT, TEAL_Z0, XR, YB, TEAL_TOP)
    fy = YT - 0.005
    # mustard tulip panel on the left, pink floral band above the fascia
    tulip_x1, band_z1 = -0.3, 5.55
    box(mustard, XM, YT - 0.06, TEAL_Z0, tulip_x1, YT, 7.0)
    _paint(kit, "tulip_mustard", (XM, YT - 0.065, TEAL_Z0), (tulip_x1, YT - 0.065, TEAL_Z0), 2.5)
    box("chumbak_pink", tulip_x1, YT - 0.04, TEAL_Z0, XR, YT, band_z1)
    _paint(kit, "floral_pink", (tulip_x1, YT - 0.045, TEAL_Z0), (XR, YT - 0.045, TEAL_Z0), band_z1 - TEAL_Z0)
    # mustard band behind the owl, ikat panel on its left, medallion on its right
    mz0, mz1 = 7.0, 8.1
    box(mustard, 0.55, YT - 0.1, mz0, 3.65, YT, mz1)
    box(mustard, XM, YT - 0.1, mz0, 0.55, YT, mz1)
    _paint(kit, "ikat_teal", (XM, YT - 0.105, mz0), (0.55, YT - 0.105, mz0), mz1 - mz0)
    box("chumbak_pink", 3.65, YT - 0.12, mz0 - 0.05, XR, YT, mz1 - 0.05)
    _paint(kit, "medallion", (3.72, YT - 0.125, mz0), (XR - 0.03, YT - 0.125, mz0), mz1 - mz0 - 0.1)
    # dark vertical window strips on the right
    for z0, z1 in ((5.75, 6.85), (8.3, 9.7)):
        box("chumbak_dark_glass", 3.85, fy - 0.01, z0, 4.3, YT + 0.05, z1)
    # side window on the right face and a pink ledge wrapping the band
    box("chumbak_dark_glass", XR - 0.01, -1.0, 5.8, XR + 0.01, 1.8, 6.8)
    box("chumbak_dark_glass", XR - 0.01, -1.0, 8.3, XR + 0.01, 1.8, 9.4)
    # terrace roof
    box("chumbak_roof", XM + 0.05, YT + 0.05, TEAL_TOP, XR - 0.05, YB - 0.05, TEAL_TOP + 0.04)
    box(teal, XM, YT, TEAL_TOP, XR, YT + 0.15, TEAL_TOP + 0.2)
    box(teal, XR - 0.15, YT, TEAL_TOP, XR, YB, TEAL_TOP + 0.2)


# ---------------------------------------------------------------- sign ---
def _fascia(kit):
    z0, z1 = 3.3, 4.55
    x0, x1 = XM - 0.15, XR + 0.15
    front = YT - 0.65
    kit.box("chumbak_wood", x0, front, z0, x1, YT, z1)
    kit.box("chumbak_wood", x0 - 0.04, front - 0.04, z0 - 0.06, x1 + 0.04, front + 0.1, z0 + 0.04)
    kit.box("chumbak_wood", x0 - 0.04, front - 0.04, z1 - 0.04, x1 + 0.04, front + 0.1, z1 + 0.06)
    # official logo as extruded cream letters (owl mark + CHUMBAK wordmark)
    data = json.loads(kit.sign("logo3d.json", "chumbak").read_text())
    width = 4.7
    height = width / data["aspect"]
    lx = (x0 + x1) / 2 - width / 2
    lz = (z0 + z1) / 2 - height / 2
    depth_gain = 2.0  # thicker letters than the traced 1.2 % of width
    with kit.at(lx, front, z=lz, scale=width):
        for key in ("mark", "word"):
            part = data[key]
            verts = [(x, y * depth_gain, z) for x, y, z in part["verts"]]
            kit.mesh_object(f"chumbak_logo_{key}", verts, part["faces"], "chumbak_cream")


# ------------------------------------------------------------------ owl ---
def _owl(kit, x, wall_y, z):
    """Chumbak's owl mascot (procedural; no official 3D asset exists)."""
    s = 1.15
    with kit.at(x, wall_y - 0.34 * s, z=z, scale=s):
        body = "chumbak_owl_body"
        kit.sphere(body, 0, 0, -0.15, 1.0, segs=32, rings=16, scale=(0.82, 0.3, 1.0))
        # head bump + ear tufts
        kit.sphere(body, 0, 0.02, 0.55, 0.62, segs=28, rings=14, scale=(1.25, 0.45, 0.72))
        for side in (-1, 1):
            m = Matrix.Translation((side * 0.52, -0.02, 0.92)) @ Matrix.Rotation(side * math.radians(18), 4, "Y")
            kit.cone(body, m @ Matrix.Diagonal((1.0, 0.55, 1.0, 1.0)), 0.24, 0.03, 0.46, segs=12)
            # teal wings folded at the sides
            kit.sphere("chumbak_owl_wing", side * 0.7, -0.02, -0.35, 1.0, segs=20, rings=12, scale=(0.24, 0.22, 0.58))
            # big eyes
            ex, ez = side * 0.36, 0.5
            kit.cyl("chumbak_owl_eye", ex, -0.18, ez, 0.36, 0.13, segs=32, axis="Y")
            kit.cyl("chumbak_owl_iris", ex, -0.3, ez, 0.25, 0.04, segs=32, axis="Y")
            kit.cyl("chumbak_owl_pupil", ex, -0.33, ez, 0.15, 0.04, segs=24, axis="Y")
            kit.sphere("chumbak_owl_eye", ex + 0.06, -0.37, ez + 0.06, 0.045, segs=10, rings=6)
            # feet
            for t in (-0.08, 0.0, 0.08):
                kit.sphere("chumbak_owl_beak", side * 0.25 + t, -0.2, -1.12, 0.06, segs=10, rings=6,
                           scale=(1.0, 1.6, 0.8))
        # beak
        kit.cone("chumbak_owl_beak", Matrix.Translation((0, -0.34, 0.22)) @ Matrix.Rotation(math.pi / 2, 4, "X"),
                 0.11, 0.01, 0.2, segs=12)
        # pink belly with hearts
        kit.sphere("chumbak_owl_pink", 0, -0.2, -0.45, 1.0, segs=28, rings=12, scale=(0.5, 0.1, 0.55))
        _paint(kit, "owl_belly", (-0.48, -0.305, -0.98), (0.48, -0.305, -0.98), 0.96)


# ------------------------------------------------------------- planters ---
def _planters(kit):
    stripes = ("chumbak_coral", "chumbak_teal", "chumbak_mustard", "chumbak_pink")
    for cx in (-1.1, 3.55):
        cy = YT - 1.25
        w, d, h = 0.95, 0.6, 0.15
        for i, mat in enumerate(stripes):
            k = 0.02 * i  # slightly flared
            kit.box(mat, cx - w / 2 - k, cy - d / 2 - k, G + i * h, cx + w / 2 + k, cy + d / 2 + k, G + (i + 1) * h)
        top = G + 4 * h
        kit.box("soil", cx - w / 2 + 0.03, cy - d / 2 + 0.03, top - 0.02, cx + w / 2 + 0.03, cy + d / 2 + 0.03, top + 0.015)
        for bx, by, r in ((-0.22, 0.05, 0.2), (0.2, -0.03, 0.22), (0.0, 0.12, 0.17)):
            kit.sphere("chumbak_ball", cx + bx, cy + by, top + r * 0.8, r, segs=16, rings=10)


# ----------------------------------------------------------------- roof ---
def _roof(kit):
    box = kit.box
    _hero.materials(kit)
    img_navy = kit.sign("hero_logo.png", "chumbak")
    img_white = kit.sign("hero_logo_white.png", "chumbak")
    coral = _hero.paint(kit, "chumbak_coral", PALETTE["coral"])
    teal = _hero.paint(kit, "chumbak_teal", PALETTE["teal"])
    mustard = _hero.paint(kit, "chumbak_mustard", PALETTE["mustard"])
    pink = _hero.paint(kit, "chumbak_pink", PALETTE["pink"])
    cy = (YF + YB) / 2
    mustard_m = "hero_paint_chumbak_mustard"
    # raise the mass: teal crown storey on the coral volume (camera side), the logo board stands on it
    CZ = CORAL_TOP + 0.25
    box(teal, XL, YF, CORAL_TOP, XL + 2.4, YB, CZ + 2.0)
    box(mustard, XL - 0.1, YF - 0.1, CZ + 1.6, XL + 2.5, YB + 0.1, CZ + 2.1)
    # PRIMARY (only logo): big white official logo on a teal board, leaning towards the camera
    _hero.roof_sign(kit, img_white, XL + 1.7, cy, CZ + 2.1, 8.6, panel=teal, legs=0.2, tilt_deg=24.0, pad=0.45)
    box("hero_paint_chumbak_coral", XM - 0.1, YF + 0.12, CORAL_TOP + 0.04, XL + 2.4, YB - 0.12, CORAL_TOP + 0.08)
    # roof field: solid mustard panel with a thick coral border (no text)
    box(coral, XM + 0.15, YT + 0.2, TEAL_TOP + 0.04, 3.4, YB - 0.15, TEAL_TOP + 0.1)
    box(mustard, XM + 0.75, YT + 0.8, TEAL_TOP + 0.1, 2.8, YB - 0.75, TEAL_TOP + 0.14)
    # far (screen-up) strip only: stair hut, tank, AC, owl, planter
    hx0, hx1, hy0, hy1, htop = 3.55, 4.3, 0.4, YB - 0.1, 12.0
    box("chumbak_mustard", hx0, hy0, TEAL_TOP, hx1, hy1, htop)
    box("chumbak_roof", hx0 - 0.06, hy0 - 0.06, htop, hx1 + 0.06, hy1 + 0.06, htop + 0.1)
    box("chumbak_door_frame", hx0 - 0.03, 1.2, TEAL_TOP + 0.05, hx0 + 0.05, 1.95, TEAL_TOP + 2.1)
    parts.grey_tank(3.95, 1.65, htop + 0.1, r=0.4, h=0.7)
    for i, ay in enumerate((-0.1, -1.0)):
        parts.ac_unit(3.6, ay, TEAL_TOP + 0.04, size=0.7, seed=i)
    _hero.planter_box(kit, 3.5, -2.3, 4.2, -1.5, TEAL_TOP + 0.04, h=0.4, mat="chumbak_coral", seed=3)
    # terrace railing along the front and right edges
    z = TEAL_TOP + 0.2
    parts.railing([(XM + 0.1, YT + 0.08), (XR - 0.08, YT + 0.08), (XR - 0.08, YB - 0.1)], z, height=0.95,
                  step=1.2, mat="chumbak_door_frame", top=0.045)
    for y in (YT + 0.08,):
        kit.segment("chumbak_door_frame", (XM + 0.1, y, z + 0.5), (XR - 0.08, y, z + 0.5), 0.03, 0.03)
    kit.segment("chumbak_door_frame", (XR - 0.08, YT + 0.08, z + 0.5), (XR - 0.08, YB - 0.1, z + 0.5), 0.03, 0.03)
