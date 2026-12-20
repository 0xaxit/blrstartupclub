"""Kinara Capital — glass-box G+1 office with a red stand-off logo fascia.

Local frame: plot centre at origin, street front toward −y. Black mullion grid
over full-height glazing, white floor band and roof fascia carrying the official
logo as extruded 3D letters (signs/kinara/kinara_logo.blend, built from the
official SVG by signs/kinara/build_sign.py). Marigold toran swagged under the
fascia, red slanted blade fins on the front-left corner, white entrance portal
with a red-carpeted flight and steel handrails, planters, rooftop plant.
"""

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from kit import parts

from landmarks import _hero

FOOTPRINT = (14.4, 13.4)

# building shell (glass line)
X0, X1 = -5.0, 5.0
Y0, Y1 = -4.2, 4.8
PLINTH = 0.15
FLOOR = 0.75  # ground-floor level (top of the white skirting)
BAND_Z = (4.1, 4.55)
FASCIA_Z = (7.5, 9.85)
ROOF_Z = 9.05
FASCIA_OUT = 0.45
MULL_W = 0.2
MULL_D = 0.22

# entrance portal (front, right of centre)
DOOR_X = (1.55, 3.35)
PORTAL_T = 0.36
PORTAL_TOP = 3.75
LANDING_Y = -5.05
STEPS = 4
TREAD = 0.34

LOGO_BLEND = "kinara_logo.blend"
LOGO_WIDTH = 4.6
LOGO_DEPTH = 0.12
LOGO_STANDOFF = 0.06
LOGO_CX = 1.45

_LOGO_CACHE = {}


def _materials(kit):
    kit.flat("kinara_red", "#B3121F", rough=0.3, coat=0.4, bevel=True)
    kit.flat("kinara_logo_red", "#CA202F", rough=0.28, coat=0.5)
    kit.flat("kinara_logo_grey", "#676868", rough=0.32, coat=0.4)
    kit.flat("kinara_white", "#EFEFEC", rough=0.45, bevel=True)
    kit.flat("hero_mullion_dark", "#17181A", rough=0.38, metal=0.35, bevel=True)
    kit.flat("kinara_glass", "#8A9AA0", rough=0.03, metal=0.8, coat=0.8)
    kit.flat("kinara_door_glass", "#6F8288", rough=0.03, metal=0.35, coat=0.8)
    kit.flat("kinara_ceiling", "#E9E6DF", rough=0.8)
    kit.flat("kinara_carpet", "#B8141C", rough=0.95)
    kit.flat("kinara_marigold", "#F28A1A", rough=0.85)
    kit.flat("kinara_marigold_yellow", "#F6C21C", rough=0.85)
    kit.flat("kinara_rose", "#C81E3A", rough=0.8)
    kit.flat("kinara_pink", "#B0206A", rough=0.8)
    kit.flat("kinara_violet", "#5B3A9E", rough=0.8)
    kit.flat("kinara_leaf", "#2E6B24", rough=0.6, coat=0.3)
    kit.flat("kinara_twine", "#8A6A3A", rough=0.9)


def build(kit):
    _materials(kit)
    _hero.materials(kit)
    _plinth(kit)
    _shell(kit)
    _mullions(kit)
    _entrance(kit)
    _fins(kit)
    _planters(kit)
    _roof(kit)
    _logo(kit)
    _hero_signs(kit)
    _garland(kit, random.Random(44))


# ------------------------------------------------------------ helpers ---
def _tube(kit, mat, a, b, r, segs=10):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r, d.length, segs=segs)


def _prism_x(kit, mat, pts_yz, x0, x1):
    """Prism from a CCW (y, z) profile extruded along local x from x0 to x1."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    left = [bm.verts.new(m @ Vector((x0, y, z))) for y, z in pts_yz]
    right = [bm.verts.new(m @ Vector((x1, y, z))) for y, z in pts_yz]
    bm.faces.new(list(reversed(left)))
    bm.faces.new(right)
    n = len(pts_yz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((left[i], left[j], right[j], right[i]))


# ------------------------------------------------------------- plinth ---
def _plinth(kit):
    hx = FOOTPRINT[0] / 2
    kit.box("concrete", -hx, -FOOTPRINT[1] / 2, 0.0, hx, Y1 + 1.2, PLINTH)
    # white skirting the glass box sits on
    kit.box("kinara_white", X0 - 0.12, Y0 - 0.12, PLINTH, X1 + 0.12, Y1 + 0.12, FLOOR)


# -------------------------------------------------------------- shell ---
def _shell(kit):
    box = kit.box
    # glass volume (reads as full-height glazing behind the mullions)
    box("hero_glass_dark", X0, Y0, FLOOR, X1, Y1, FASCIA_Z[0])
    # ceiling soffits just behind the glass so the floor plates read through
    box("kinara_ceiling", X0 + 0.05, Y0 + 0.05, BAND_Z[0] - 0.3, X1 - 0.05, Y1 - 0.05, BAND_Z[0])
    # white floor band
    e = 0.24
    box("kinara_white", X0 - e, Y0 - e, BAND_Z[0], X1 + e, Y1 + e, BAND_Z[1])
    # thick roof fascia (hollow parapet ring)
    f = FASCIA_OUT
    z0, z1 = FASCIA_Z
    t = 0.35
    box("kinara_white", X0 - f, Y0 - f, z0, X1 + f, Y0 - f + t, z1)
    box("kinara_white", X0 - f, Y1 + f - t, z0, X1 + f, Y1 + f, z1)
    box("kinara_white", X0 - f, Y0 - f + t, z0, X0 - f + t, Y1 + f - t, z1)
    box("kinara_white", X1 + f - t, Y0 - f + t, z0, X1 + f, Y1 + f - t, z1)
    # soffit under the fascia overhang and the roof slab
    box("kinara_white", X0 - f + t, Y0 - f + t, z0, X1 + f - t, Y1 + f - t, ROOF_Z - 0.12)
    box("concrete", X0 - f + t, Y0 - f + t, ROOF_Z - 0.12, X1 + f - t, Y1 + f - t, ROOF_Z)
    # coping line on the parapet
    kit.flat("kinara_coping", "#D9D9D5", rough=0.6)
    c = 0.04
    for a, b in (((X0 - f - c, Y0 - f - c), (X1 + f + c, Y0 - f + t)),
                 ((X0 - f - c, Y1 + f - t), (X1 + f + c, Y1 + f + c)),
                 ((X0 - f - c, Y0 - f + t), (X0 - f + t, Y1 + f - t)),
                 ((X1 + f - t, Y0 - f + t), (X1 + f + c, Y1 + f - t))):
        box("kinara_coping", a[0], a[1], z1, b[0], b[1], z1 + 0.06)


def _mullions(kit):
    box = kit.box
    w, d = MULL_W / 2, MULL_D
    floors = ((FLOOR, BAND_Z[0], 3.0), (BAND_Z[1], FASCIA_Z[0], 6.35))
    front_x = [X0 + i * (X1 - X0) / 5 for i in range(6)]
    side_y = [Y0 + i * (Y1 - Y0) / 5 for i in range(6)]
    for za, zb, transom in floors:
        # front and back faces
        for y_face, out in ((Y0, -1), (Y1, 1)):
            ya, yb = sorted((y_face, y_face + out * d))
            for x in front_x:
                if y_face == Y0 and DOOR_X[0] - 0.4 < x < DOOR_X[1] + 0.4 and za < 1.0:
                    continue
                box("hero_mullion_dark", x - w, ya, za, x + w, yb, zb)
            for z in (za + 0.06, transom, zb - 0.06):
                box("hero_mullion_dark", X0 - w, ya, z - 0.07, X1 + w, yb, z + 0.07)
        # side faces
        for x_face, out in ((X0, -1), (X1, 1)):
            xa, xb = sorted((x_face, x_face + out * d))
            for y in side_y:
                box("hero_mullion_dark", xa, y - w, za, xb, y + w, zb)
            for z in (za + 0.06, transom, zb - 0.06):
                box("hero_mullion_dark", xa, Y0 - w, z - 0.07, xb, Y1 + w, z + 0.07)


# ----------------------------------------------------------- entrance ---
def _entrance(kit):
    box = kit.box
    xa, xb = DOOR_X
    t = PORTAL_T
    yf = Y0 - 0.55  # portal front face
    # white portal frame
    box("kinara_white", xa - t, yf, FLOOR, xa, Y0 + 0.02, PORTAL_TOP)
    box("kinara_white", xb, yf, FLOOR, xb + t, Y0 + 0.02, PORTAL_TOP)
    box("kinara_white", xa - t, yf, PORTAL_TOP - t - 0.1, xb + t, Y0 + 0.02, PORTAL_TOP)
    # reveal lining
    box("kinara_ceiling", xa, yf + 0.05, PORTAL_TOP - t - 0.12, xb, Y0, PORTAL_TOP - t - 0.1)
    # double glass doors, recessed
    yd = Y0 - 0.2
    top = PORTAL_TOP - t - 0.1
    mid = (xa + xb) / 2
    box("kinara_door_glass", xa, yd - 0.02, FLOOR, xb, yd + 0.02, top)
    for x0, x1 in ((xa, mid), (mid, xb)):
        box("steel", x0, yd - 0.05, FLOOR, x0 + 0.06, yd + 0.03, top)
        box("steel", x1 - 0.06, yd - 0.05, FLOOR, x1, yd + 0.03, top)
        box("steel", x0, yd - 0.05, top - 0.08, x1, yd + 0.03, top)
        box("steel", x0, yd - 0.05, FLOOR, x1, yd + 0.03, FLOOR + 0.12)
    for hx in (mid - 0.12, mid + 0.12):
        kit.cyl("steel", hx, yd - 0.13, FLOOR + 0.75, 0.018, 0.7, segs=10)
        for hz in (FLOOR + 0.82, FLOOR + 1.38):
            _tube(kit, "steel", (hx, yd - 0.13, hz), (hx, yd - 0.02, hz), 0.012, segs=6)
    # landing + steps (concrete) with red carpet runner
    sx0, sx1 = xa - 0.1, xb + 0.1
    box("concrete", sx0 - 0.25, LANDING_Y, PLINTH, sx1 + 0.25, yf + 0.02, FLOOR)
    rise = (FLOOR - PLINTH) / STEPS
    for i in range(STEPS - 1):
        y_back = LANDING_Y
        y_front = LANDING_Y - (STEPS - 1 - i) * TREAD
        box("concrete", sx0, y_front, PLINTH, sx1, y_back, PLINTH + rise * (i + 1))
    cw = 1.15
    cx0, cx1 = mid - cw / 2, mid + cw / 2
    ct = 0.012
    box("kinara_carpet", cx0, LANDING_Y, FLOOR, cx1, yd - 0.05, FLOOR + ct)
    for i in range(STEPS):
        z_top = PLINTH + rise * (i + 1)
        y_front = LANDING_Y - (STEPS - 1 - i) * TREAD
        y_back = y_front + TREAD if i < STEPS - 1 else LANDING_Y
        if i < STEPS - 1:
            box("kinara_carpet", cx0, y_front, z_top, cx1, y_back, z_top + ct)
        box("kinara_carpet", cx0, y_front - ct, z_top - rise, cx1, y_front, z_top + ct)
    y_foot = LANDING_Y - (STEPS - 1) * TREAD
    box("kinara_carpet", cx0, y_foot - 0.55, PLINTH, cx1, y_foot, PLINTH + ct)
    # steel handrails both sides: sloped rail over the flight, level on the landing
    h = 0.92
    for x in (sx0 + 0.07, sx1 - 0.07):
        foot = Vector((x, y_foot - 0.1, PLINTH))
        head = Vector((x, LANDING_Y, FLOOR))
        end = Vector((x, yf - 0.02, FLOOR))
        for p in (foot, head, end):
            kit.cyl("steel", p.x, p.y, p.z, 0.028, h, segs=10)
        mid_post = (foot + head) / 2
        kit.cyl("steel", mid_post.x, mid_post.y, mid_post.z, 0.022, h, segs=10)
        up = Vector((0, 0, h))
        _tube(kit, "steel", foot + up, head + up, 0.026)
        _tube(kit, "steel", head + up, end + up, 0.026)
        _tube(kit, "steel", foot + up * 0.5, head + up * 0.5, 0.014, segs=6)
        _tube(kit, "steel", head + up * 0.5, end + up * 0.5, 0.014, segs=6)
        kit.sphere("steel", foot.x, foot.y, foot.z + h, 0.034, segs=10, rings=6)


# --------------------------------------------------------------- fins ---
FINS = (
    (0.0, 0.8, 2.0, 0.8, 0.2, 0.28),
    (0.7, 0.9, 3.6, 1.2, 0.0, 0.3),
    (1.5, 0.8, 2.6, 0.9, 0.3, 0.28),
    (2.3, 0.7, 1.2, 0.0, 0.05, 0.26),
)
FIN_LINE_START = (X0 - 0.5, Y0 - 1.0)
FIN_LINE_DIR = (-0.12, 1.0)
FIN_YAW = 28.0


def _fins(kit):
    """Red blade fins: sawtooth of slanted blades, turned to face the front-left corner."""
    dx, dy = FIN_LINE_DIR
    n = math.hypot(dx, dy)
    dx, dy = dx / n, dy / n
    for along, w, h, lean, side, th in FINS:
        bx = FIN_LINE_START[0] + dx * along - dy * side
        by = FIN_LINE_START[1] + dy * along + dx * side
        with kit.at(bx, by, FIN_YAW):
            if lean == 0.0:
                profile = [(0.0, 0.0), (w, 0.0), (w * 0.3, h)]
            else:
                profile = [(0.0, 0.0), (w, 0.0), (w + lean, h), (lean + 0.05, h - 0.6)]
            _prism_x(kit, "kinara_red", profile, -th / 2, th / 2)
            kit.box("steel", -th / 2 - 0.03, -0.03, 0.0, th / 2 + 0.03, w + 0.03, PLINTH + 0.06)


# ----------------------------------------------------------- planters ---
def _planters(kit):
    rng = random.Random(7)
    pz = PLINTH
    for x0, x1 in ((X0 + 0.5, DOOR_X[0] - 0.75), (DOOR_X[1] + 0.75, X1 + 0.2)):
        y0, y1 = Y0 - 1.25, Y0 - 0.45
        kit.box("concrete", x0, y0, pz, x1, y1, pz + 0.5)
        kit.box("soil", x0 + 0.08, y0 + 0.08, pz + 0.3, x1 - 0.08, y1 - 0.08, pz + 0.46)
        n = max(1, round((x1 - x0) / 0.7))
        for i in range(n):
            px = x0 + (i + 0.5) * (x1 - x0) / n
            asset = "fern_02" if i % 2 == 0 else "calathea_orbifolia_01"
            kit.place(asset, px + rng.uniform(-0.1, 0.1), (y0 + y1) / 2, pz + 0.44,
                      height=rng.uniform(0.55, 0.8), variant=i, tilt=0.2)


# --------------------------------------------------------------- roof ---
CROWN_H = 3.1


def _roof(kit):
    """Red setback crown storey on the far half of the roof, with the plant on its top."""
    z = ROOF_Z
    f = 1.0 if _hero.screen_up(kit).x >= 0 else -1.0

    def xr(a, b):
        return (a, b) if f > 0 else (-b, -a)

    cx0, cx1 = xr(0.8, 4.7)
    top = z + CROWN_H
    kit.box("kinara_band", cx0, Y0 - 0.1, z, cx1, Y1 + 0.1, top)
    # dark glazed ribbon on the camera-side wall, white coping
    gx = cx0 - 0.03 if f > 0 else cx1 + 0.03
    gx0, gx1 = (gx - 0.06, gx + 0.02) if f > 0 else (gx - 0.02, gx + 0.06)
    kit.box("hero_glass_dark", min(gx0, gx1), Y0 + 0.5, z + 0.8, max(gx0, gx1), Y1 - 0.4, z + 2.2)
    kit.box("kinara_white", cx0 - 0.1, Y0 - 0.2, top, cx1 + 0.1, Y1 + 0.2, top + 0.15)
    pz = top + 0.15
    sx0, sx1 = xr(1.2, 3.0)
    _hero.solar_rows(kit, sx0, -3.6, sx1, 1.6, pz, panel_w=1.4, panel_d=0.7, gap=0.25)
    tx = (cx0 + cx1) / 2 + (0.9 * f)
    _hero.water_tanks(kit, [(tx, 3.1)], pz, r=0.5, h=0.9)
    _hero.ac_bank(kit, tx - 0.4, -3.4, 1, 2, pz, size=0.8, gap=0.25)


def _hero_signs(kit):
    """One big white-on-red roof logo inside a thick white border; red crown on the camera fascia."""
    kit.flat("kinara_band", "#A50D22", rough=0.45, coat=0.2)
    img_w = kit.sign("hero_logo_white.png", "kinara")
    f = FASCIA_OUT
    a, b, n = _hero.camera_face(kit, X0 - f, Y0 - f, X1 + f, Y1 + f)
    t = (Vector((*b, 0.0)) - Vector((*a, 0.0))).normalized()
    centre = (Vector((*a, 0.0)) + Vector((*b, 0.0))) / 2
    rot = t.to_track_quat("X", "Z").to_matrix().to_4x4()
    length = (Vector((*b, 0.0)) - Vector((*a, 0.0))).length
    zc = (FASCIA_Z[0] + FASCIA_Z[1]) / 2
    kit.obox("kinara_band", Matrix.Translation(centre + n * 0.1 + Vector((0, 0, zc))) @ rot,
             length + 0.1, 0.2, FASCIA_Z[1] - FASCIA_Z[0] + 0.2)
    ux = _hero.screen_up(kit)
    s = 1.0 if ux.x > 0 else -1.0
    # white border slab, then red panel + official white logo
    xa, xb = (-4.5, 0.6) if s > 0 else (-0.6, 4.5)
    kit.box("hero_paint_white", xa, -3.8, ROOF_Z, xb, 4.4, ROOF_Z + 0.04)
    _hero.roof_logo(kit, img_w, (xa + xb) / 2, 0.3, xb - xa - 0.5, 7.7, ROOF_Z + 0.04,
                    panel="kinara_band", pad=0.25)


# --------------------------------------------------------------- logo ---
def _logo_meshes(kit):
    if "meshes" in _LOGO_CACHE and all(m.name in bpy.data.meshes for m in _LOGO_CACHE["meshes"].values()):
        return _LOGO_CACHE["meshes"]
    path = kit.sign(LOGO_BLEND, "kinara")
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.meshes = [n for n in src.meshes if n.startswith("kinara_logo_")]
    meshes = {m.name.split("_")[-1].split(".")[0]: m for m in dst.meshes}
    _LOGO_CACHE["meshes"] = meshes
    return meshes


def _logo(kit):
    """Stand-off extruded letters from the official SVG on the front fascia."""
    meshes = _logo_meshes(kit)
    face_y = Y0 - FASCIA_OUT
    height = LOGO_WIDTH * 44 / 117
    zc = (FASCIA_Z[0] + FASCIA_Z[1]) / 2
    local = (
        Matrix.Translation((LOGO_CX, face_y - LOGO_STANDOFF, zc - height / 2))
        @ Matrix.Diagonal((LOGO_WIDTH, LOGO_DEPTH, LOGO_WIDTH, 1.0))
    )
    m = kit.xf() @ local
    for key, mesh in meshes.items():
        mat = "kinara_logo_red" if key == "red" else "kinara_logo_grey"
        bm = kit.bm_for(mat)
        verts = [bm.verts.new(m @ v.co) for v in mesh.vertices]
        for poly in mesh.polygons:
            try:
                bm.faces.new([verts[i] for i in poly.vertices])
            except ValueError:
                pass
    # stand-off pins, hidden behind the letters
    for x in (-0.35, 0.0, 0.35):
        kit.box("steel", LOGO_CX + x * LOGO_WIDTH - 0.02, face_y - LOGO_STANDOFF, zc - 0.02,
                LOGO_CX + x * LOGO_WIDTH + 0.02, face_y, zc + 0.02)


# ------------------------------------------------------------ garland ---
FLOWER_MATS = ("kinara_marigold", "kinara_marigold", "kinara_marigold_yellow", "kinara_marigold",
               "kinara_marigold_yellow", "kinara_rose", "kinara_marigold", "kinara_rose",
               "kinara_marigold_yellow", "kinara_pink", "kinara_violet")


def _swag(xa, xb, z, sag, n):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = xa + (xb - xa) * t
        c = math.cosh((t - 0.5) * 2.2)
        pts.append((x, z - sag * (math.cosh(1.1) - c) / (math.cosh(1.1) - 1.0)))
    return pts


def _garland(kit, rng):
    """Marigold toran swagged across the upper glazing, below the fascia."""
    y = Y0 - MULL_D - 0.12
    z_hook = FASCIA_Z[0] - 0.05
    bays = [X0 + i * (X1 - X0) / 5 for i in range(6)]
    step = 0.1
    r = 0.062
    for xa, xb in zip(bays, bays[1:]):
        sag = 0.55
        n = int((xb - xa) / step * 1.12)
        pts = _swag(xa, xb, z_hook, sag, n)
        for i, (x, z) in enumerate(pts):
            for k in range(3):
                ang = k * math.tau / 3 + i * 0.9
                ox, oz = math.cos(ang) * r * 0.9, math.sin(ang) * r * 0.9
                mat = FLOWER_MATS[rng.randrange(len(FLOWER_MATS))]
                s = rng.uniform(0.85, 1.15)
                kit.sphere(mat, x + ox * 0.4, y + math.sin(ang) * r * 0.6, z + oz,
                           r * s, segs=7, rings=4, scale=(1, 1, 0.8))
            if i % 6 == 3:
                _leaf(kit, x, y - 0.03, z - 0.08, rng)
    for xh in bays:
        for j in range(6):
            mat = FLOWER_MATS[rng.randrange(len(FLOWER_MATS))]
            kit.sphere(mat, xh, y, z_hook - 0.06 - j * 0.085, r * 1.05, segs=7, rings=4)
        _leaf(kit, xh - 0.06, y - 0.03, z_hook - 0.62, rng, hang=True)
        _leaf(kit, xh + 0.06, y - 0.03, z_hook - 0.62, rng, hang=True)
        kit.sphere("kinara_marigold", xh, y, z_hook - 0.62, r * 1.4, segs=8, rings=5)
    # mango-leaf toran strip along the fascia underside
    x = X0
    while x < X1:
        _leaf(kit, x, y + 0.05, z_hook - 0.02, rng, hang=True, length=0.2)
        x += 0.16


def _leaf(kit, x, y, z, rng, hang=False, length=0.14):
    """Flattened ellipsoid leaf; hanging leaves point straight down."""
    tilt = rng.uniform(-0.4, 0.4)
    if hang:
        mtx = Matrix.Translation((x, y, z - length / 2)) @ Matrix.Rotation(tilt * 0.4, 4, "Y")
    else:
        mtx = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.pi / 2 + tilt, 4, "Y")
    mtx = mtx @ Matrix.Diagonal((length * 0.28, 0.012, length / 2, 1.0))
    bmesh.ops.create_uvsphere(kit.bm_for("kinara_leaf"), u_segments=6, v_segments=4, radius=1.0,
                              matrix=kit.xf() @ mtx)
