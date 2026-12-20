"""Pixxel — white G+3 space-tech office with a navy constellation tower (Indiranagar).

Local frame: plot centre at origin, street facade toward −y. The main white
block carries three ribbon-glazed floors split by deep navy bands, a white
parapet with stand-off "pixxel" letters (official wordmark, extruded from the
media-kit PNG; see signs/pixxel/prep_logo.py), and a roof with a scale model
satellite, a dish antenna, grey tanks and AC units on the side tower.
"""

import math
import random

import bpy
from mathutils import Matrix, Vector

from kit import parts

from landmarks import _hero

FOOTPRINT = (19.0, 16.0)

# main block
MX0, MX1 = -5.0, 7.5
MY0, MY1 = -5.8, 5.2
# side tower (left)
TX0, TX1 = -8.0, -5.0
TY0 = -5.5
TOWER_TOP = 18.1

PLINTH = 0.3
GROUND_TOP = 4.0
SLAB_BAND = (GROUND_TOP, 4.8)
FLOORS = ((4.8, 7.6), (8.4, 11.2), (12.0, 14.8))  # glazing ribbons
NAVY_BANDS = ((7.3, 8.7), (10.9, 12.3))
ROOF_Z = 17.6
MULLION_STEP = 1.25


def _materials(kit):
    kit.flat("pixxel_white", "#ECECE8", rough=0.55, bevel=True)
    kit.flat("pixxel_navy", "#1F2447", rough=0.45, bevel=True)
    kit.flat("pixxel_tower", "#1A1E3E", rough=0.6, bevel=True)
    kit.flat("pixxel_logo_navy", "#1F2447", rough=0.35, coat=0.2)
    kit.flat("pixxel_dot", "#3A4276", rough=0.4)
    kit.flat("pixxel_line", "#2C3462", rough=0.5)
    kit.flat("pixxel_glass", "#7890A3", rough=0.05, metal=0.15, coat=0.6)
    kit.flat("pixxel_mullion", "#8E949A", rough=0.35, metal=0.8)
    kit.flat("pixxel_gold", "#D4A447", rough=0.28, metal=1.0)
    kit.flat("pixxel_solar", "#1E3C86", rough=0.15, metal=0.3, coat=0.8)
    kit.flat("pixxel_sat_white", "#F4F4F2", rough=0.4, bevel=True)
    kit.flat("pixxel_dark", "#2A2D33", rough=0.5, metal=0.4)


def build(kit):
    _materials(kit)
    _hero.materials(kit)
    box = kit.box
    # concrete plinth
    box("concrete", -9.2, -7.8, 0.0, 8.7, 6.4, PLINTH)

    _ground_floor(kit)
    _upper_floors(kit)
    _tower(kit)

    # parapet with the sign
    box("pixxel_white", MX0, MY0 - 0.2, 14.8, MX1 + 0.2, MY1, ROOF_Z)
    box("pixxel_white", MX0, MY0 - 0.25, ROOF_Z, MX1 + 0.25, MY1 + 0.05, ROOF_Z + 0.15)
    _logo(kit, x0=-0.9, z0=14.98, width=6.9, y_face=MY0 - 0.2 - 0.22, depth=0.22)

    _crown(kit)
    _roof(kit)


def _crown(kit):
    """Navy crown on the camera-side facade carrying the big white official logo."""
    side = _hero.camera_side(kit)
    z0, z1 = 13.2, ROOF_Z + 0.15
    if side == "+x":
        # cantilevered glass crown: dark backing, reflective curtain wall with mullion grid, navy cap
        gx = MX1 + 0.6
        kit.box("pixxel_navy", MX1 - 0.05, MY0 - 0.1, z0, gx - 0.04, MY1 + 0.1, z1)
        _hero.curtain_wall(kit, (gx, MY0 - 0.1), (gx, MY1 + 0.1), z0, z1 - 0.1, mat="hero_glass_blue",
                           mullion="hero_mullion", bay=1.1, floor=1.5)
        kit.box("pixxel_navy", MX1 - 0.05, MY0 - 0.15, z1 - 0.1, gx + 0.25, MY1 + 0.15, z1 + 0.15)
        for y in (MY0 - 0.1, MY1 + 0.1):
            kit.box("pixxel_navy", MX1 - 0.05, y - 0.08, z0, gx + 0.05, y + 0.08, z1)
        kit.box("pixxel_navy", MX1 - 0.05, MY0 - 0.1, z0 - 0.15, gx + 0.05, MY1 + 0.1, z0)
    # whole roof painted navy with one huge white official logo, upright on screen
    zr = ROOF_Z + 0.16
    kit.box("pixxel_navy", MX0, MY0, zr - 0.02, MX1, MY1, zr + 0.04)
    img2 = kit.sign("hero_logo_white.png", "pixxel")
    _hero.roof_logo(kit, img2, 3.4, -0.3, 4.4, 10.6, zr + 0.04)


# ------------------------------------------------------------ ground ---
def _ground_floor(kit):
    box = kit.box
    gy = MY0 + 0.25  # ground floor set back under the slab band
    # solid white base walls
    box("pixxel_white", MX0, gy, PLINTH, 1.4, MY1 - 0.2, GROUND_TOP)
    box("pixxel_white", 5.1, gy, PLINTH, MX1, MY1 - 0.2, GROUND_TOP)
    box("pixxel_white", 1.4, gy, 3.3, 5.1, MY1 - 0.2, GROUND_TOP)
    box("pixxel_white", 1.4, gy + 1.2, PLINTH, 5.1, MY1 - 0.2, 3.3)
    # recessed entrance: navy jambs + lintel, glazed doors set back
    box("pixxel_navy", 1.4, gy - 0.05, PLINTH, 2.1, gy + 1.2, 3.3)
    box("pixxel_navy", 4.4, gy - 0.05, PLINTH, 5.1, gy + 1.2, 3.3)
    box("pixxel_navy", 2.1, gy + 0.2, 3.0, 4.4, gy + 1.2, 3.3)
    box("pixxel_glass", 2.1, gy + 1.1, PLINTH, 4.4, gy + 1.18, 3.0)
    for x in (2.1, 2.85, 3.25, 3.65, 4.4):
        box("pixxel_navy", x - 0.04, gy + 1.05, PLINTH, x + 0.04, gy + 1.12, 3.0)
    box("pixxel_navy", 2.1, gy + 1.05, 2.45, 4.4, gy + 1.12, 2.53)
    box("pixxel_mullion", 3.18, gy + 1.0, 1.0, 3.22, gy + 1.05, 1.9)
    box("pixxel_mullion", 3.28, gy + 1.0, 1.0, 3.32, gy + 1.05, 1.9)
    box("concrete", 1.4, gy - 0.9, PLINTH, 5.1, gy + 1.2, PLINTH + 0.12)
    # white slab band above the ground floor (projects)
    y0, y1 = SLAB_BAND
    box("pixxel_white", MX0, MY0 - 0.35, y0, MX1 + 0.35, MY1 + 0.1, y1)


# ------------------------------------------------------- upper floors ---
def _upper_floors(kit):
    box = kit.box
    inset = 0.05
    for z0, z1 in FLOORS:
        # glass ribbon wrapping front, right and back
        box("hero_glass_blue", MX0, MY0 + inset, z0, MX1 - inset, MY1 - inset, z1)
        _mullions(kit, z0, z1)
    for z0, z1 in NAVY_BANDS:
        box("pixxel_navy", MX0, MY0 - 0.3, z0, MX1 + 0.3, MY1 + 0.05, z1)


def _mullions(kit, z0, z1):
    box = kit.box
    w, t = 0.06, 0.08
    # front
    n = int((MX1 - MX0) / MULLION_STEP)
    step = (MX1 - MX0) / n
    for i in range(1, n + 1):
        x = MX0 + i * step
        box("hero_mullion", x - w, MY0 - 0.02, z0, x + w * (i < n), MY0 + t, z1)
    # right side and back
    n = int((MY1 - MY0) / MULLION_STEP)
    step = (MY1 - MY0) / n
    for i in range(1, n):
        y = MY0 + i * step
        box("hero_mullion", MX1 - t, y - w, z0, MX1 + 0.02, y + w, z1)
    box("hero_mullion", MX1 - t, MY1 - t, z0, MX1 + 0.02, MY1 + 0.02, z1)
    n = int((MX1 - MX0) / MULLION_STEP)
    for i in range(1, n):
        x = MX0 + i * (MX1 - MX0) / n
        box("hero_mullion", x - w, MY1 - t, z0, x + w, MY1 + 0.02, z1)
    # sill and head rails
    for z in (z0, z1 - 0.05):
        box("pixxel_mullion", MX0, MY0 - 0.02, z, MX1 + 0.02, MY0 + t, z + 0.05)


# ------------------------------------------------------------- tower ---
def _tower(kit):
    box = kit.box
    box("pixxel_tower", TX0, TY0, PLINTH, TX1 + 0.1, MY1, TOWER_TOP)
    box("pixxel_white", TX0 - 0.05, TY0 - 0.05, TOWER_TOP, TX1 + 0.1, MY1 + 0.05, TOWER_TOP + 0.12)
    rng = random.Random(71)
    # front face: local x runs left→right, z up, outward normal −y
    with kit.at(TX0, TY0 - 0.001):
        _constellation(kit, rng, TX1 - TX0, TOWER_TOP - 0.6)
    # left face (normal −x): local x runs from back to front
    with kit.at(TX0 - 0.001, MY1, rot_deg=-90):
        _constellation(kit, rng, MY1 - TY0, TOWER_TOP - 0.6)


def _constellation(kit, rng, width, height):
    """Raised dots joined into small constellations on a face (local xz plane, front −y)."""
    pts = []
    cell = 0.95
    nx, nz = int(width / cell), int((height - 1.0) / cell)
    for i in range(nx):
        for k in range(nz):
            if rng.random() < 0.4:
                x = (i + 0.5) * width / nx + rng.uniform(-0.3, 0.3)
                z = 1.0 + (k + 0.5) * cell + rng.uniform(-0.3, 0.3)
                pts.append((x, z))
    for x, z in pts:
        r = rng.choice((0.04, 0.05, 0.07))
        kit.cyl("pixxel_dot", x, 0.0, z, r, 0.035, segs=8, axis="Y")
    for idx, (x, z) in enumerate(pts):
        if rng.random() > 0.35:
            continue
        near = sorted(pts[:idx] + pts[idx + 1:], key=lambda p: (p[0] - x) ** 2 + (p[1] - z) ** 2)
        for px, pz in near[: rng.choice((1, 1, 2))]:
            length = math.hypot(px - x, pz - z)
            if length > 1.8:
                continue
            ang = -math.atan2(pz - z, px - x)
            m = Matrix.Translation(((x + px) / 2, -0.008, (z + pz) / 2)) @ Matrix.Rotation(ang, 4, "Y")
            kit.obox("pixxel_line", m, length, 0.012, 0.014)


# -------------------------------------------------------------- sign ---
def _logo(kit, x0, z0, width, y_face, depth, mat="pixxel_logo_navy"):
    """Stand-off letters from signs/pixxel/pixxel_logo.blend (unit-width mesh)."""
    mesh = bpy.data.meshes.get("pixxel_logo")
    if mesh is None:
        path = kit.sign("pixxel_logo.blend", "pixxel")
        with bpy.data.libraries.load(str(path)) as (_src, dst):
            dst.meshes = ["pixxel_logo"]
        mesh = dst.meshes[0]
    m = kit.xf() @ Matrix((
        (width, 0, 0, x0),
        (0, 0, -depth, y_face + depth),
        (0, width, 0, z0),
        (0, 0, 0, 1),
    ))
    bm = kit.bm_for(mat)
    verts = [bm.verts.new(m @ v.co) for v in mesh.vertices]
    for poly in mesh.polygons:
        bm.faces.new([verts[i] for i in poly.vertices])


# -------------------------------------------------------------- roof ---
def _roof(kit):
    box = kit.box
    z = ROOF_Z
    # rooftop box carrying the satellite model
    bx0, by0, bx1, by1 = -4.6, 2.0, -2.0, 4.6
    box("pixxel_white", bx0, by0, z, bx1, by1, z + 2.1)
    box("pixxel_white", bx0 - 0.08, by0 - 0.08, z + 2.1, bx1 + 0.08, by1 + 0.08, z + 2.22)
    box("pixxel_mullion", bx1 - 0.9, by0 - 0.02, z + 0.2, bx1 - 0.25, by0, z + 1.9)  # hatch door
    _satellite(kit, (bx0 + bx1) / 2, (by0 + by1) / 2, z + 2.22)

    # dish antenna on a stand
    for dx, dy, ds, dr in ((-3.3, -1.6, 3.2, 90), (-4.4, -4.8, 1.0, 80)):
        _dish_antenna(kit, dx, dy, z, ds, dr)
    _mast(kit, -0.6, -4.8, z)

    # grey tanks in front of the box

    # AC condensers on the tower roof
    for i, (ax, ay) in enumerate(((-7.7, -4.9), (-6.4, -4.9), (-7.7, -3.6), (-6.4, -3.6))):
        parts.ac_unit(ax, ay, TOWER_TOP + 0.12, size=1.05, seed=i)
    parts.ac_unit(-7.3, 1.2, TOWER_TOP + 0.12, size=1.05, seed=5)

    # thin railing round the main roof
    rail = [(MX0 + 0.1, MY1 - 0.1), (MX1 - 0.05, MY1 - 0.1), (MX1 - 0.05, MY0 + 0.05), (MX0 + 0.1, MY0 + 0.05)]
    parts.railing(rail, z + 0.15, height=0.95, step=1.1, mat="pixxel_mullion", top=0.04)
    for a, b in zip(rail, rail[1:]):
        kit.segment("pixxel_mullion", (*a, z + 0.6), (*b, z + 0.6), 0.025, 0.025)


def _satellite(kit, cx, cy, z):
    """Scale model: stand, cylindrical bus with gold foil band, two solar wings, a dish."""
    kit.cyl("pixxel_dark", cx, cy, z, 0.45, 0.12, segs=24)
    kit.cyl("pixxel_dark", cx, cy, z + 0.12, 0.1, 1.0, segs=12)
    tilt = Matrix.Rotation(math.radians(-18), 4, "X") @ Matrix.Rotation(math.radians(12), 4, "Y")
    with kit.at(cx, cy, z=z + 1.9, scale=1.35):
        def on_axis(t):
            return Matrix.Translation(tilt @ Vector((0, 0, t))) @ tilt

        kit.cone("pixxel_sat_white", on_axis(0.0), 0.42, 0.42, 1.3, segs=24)
        kit.cone("pixxel_gold", on_axis(0.12), 0.435, 0.435, 0.42, segs=24)
        kit.cone("pixxel_dark", on_axis(0.7), 0.3, 0.2, 0.1, segs=24)
        kit.cone("pixxel_mullion", on_axis(-0.7), 0.25, 0.3, 0.1, segs=16)
        # solar wings along ±x, faced a little toward the street
        wing_rot = tilt @ Matrix.Rotation(math.radians(70), 4, "X")
        for side in (-1, 1):
            kit.segment("pixxel_mullion", tilt @ Vector((side * 0.42, 0, 0.1)), tilt @ Vector((side * 0.75, 0, 0.1)),
                        0.05, 0.05)
            centre = tilt @ Vector((side * 1.55, 0, 0.1))
            base = Matrix.Translation(centre) @ wing_rot
            kit.obox("pixxel_mullion", base, 1.62, 0.84, 0.03)
            for i in range(4):
                for k in range(2):
                    cell = base @ Matrix.Translation((-0.6 + i * 0.4, -0.2 + k * 0.4, 0.02))
                    kit.obox("pixxel_solar", cell, 0.37, 0.37, 0.02)
        # small dish on the bus, pointing down toward the street
        dish = Matrix.Translation(tilt @ Vector((0.0, -0.5, -0.45))) @ Matrix.Rotation(math.radians(125), 4, "X")
        kit.cone("pixxel_sat_white", dish, 0.34, 0.06, 0.14, segs=20)
        kit.segment("pixxel_mullion", tilt @ Vector((0, -0.25, -0.35)), tilt @ Vector((0, -0.45, -0.42)), 0.04, 0.04)


def _mast(kit, x, y, z):
    for dx, dy in ((-0.25, -0.25), (0.25, -0.25), (0.25, 0.25), (-0.25, 0.25)):
        kit.cyl("hero_steel", x + dx, y + dy, z, 0.04, 5.5, segs=6)
    for k in range(5):
        kit.box("hero_steel", x - 0.27, y - 0.27, z + 0.6 + k * 1.1, x + 0.27, y + 0.27, z + 0.66 + k * 1.1)
    kit.cyl("pixxel_sat_white", x, y, z + 5.5, 0.05, 1.6, segs=6)
    kit.box("pixxel_gold", x - 0.4, y - 0.04, z + 5.0, x + 0.4, y + 0.04, z + 5.08)


def _dish_antenna(kit, x, y, z, s=1.0, yaw=-35):
    with kit.at(x, y, rot_deg=0, z=z, scale=s):
        kit.box("pixxel_dark", -0.45, -0.45, 0, 0.45, 0.45, 0.25)
        kit.cyl("pixxel_sat_white", 0, 0, 0.25, 0.12, 1.2, segs=12)
        kit.cyl("pixxel_sat_white", 0, 0, 1.4, 0.2, 0.25, segs=12)
    with kit.at(x, y, rot_deg=yaw, z=z + 1.75 * s, scale=s):
        aim = Matrix.Rotation(math.radians(55), 4, "X")  # tipped toward −y (then yawed left)
        kit.cone("pixxel_sat_white", aim @ Matrix.Translation((0, 0, 0.15)), 0.25, 1.05, 0.42, segs=32)
        focus = aim @ Vector((0, 0, 1.25))
        for k in range(3):
            a = k * math.tau / 3
            rim = aim @ Vector((math.cos(a) * 0.95, math.sin(a) * 0.95, 0.3))
            kit.segment("pixxel_mullion", rim, focus, 0.03, 0.03)
        kit.cone("pixxel_gold", Matrix.Translation(focus) @ aim, 0.08, 0.05, 0.14, segs=10)
