"""Mokobara — corner luggage store with a giant yellow cabin suitcase on the roof.

Local frame: plot centre at origin, glass storefront toward −y, the tall grey
clad side volume on the −x side, the black louvred fascia wrapping the +x
corner. Logo: official SVG wordmark extruded in signs/mokobara/prep_logo.py
(logo_mesh.json); Kannada line and "#goingplaces" neon are Chrome-rendered PNGs
(signs/mokobara/signs.html + signs.mjs).
"""

import json
import math
import random

from mathutils import Matrix, Vector

from kit import parts

from landmarks import _hero

FOOTPRINT = (12.0, 10.5)

# plan
X0, X1 = -5.2, 5.2  # building sides
Y0, Y1 = -3.4, 4.6  # storefront glass line, back wall
GX1 = -2.9  # right face of the grey side volume
OVER = 0.55  # fascia overhang past glass / right wall
# heights
BASE = 0.18  # stone ground slab
FLOOR = 0.75  # shop floor (raised plinth)
SH = 3.9  # storefront head / ceiling
FZ0, FZ1 = 4.5, 6.4  # louvred fascia
ROOF = 6.1  # roof deck
GTOP = 6.6  # grey volume top
SLAT = 0.06  # louvre depth

FRONT = Y0 - OVER - SLAT  # front face of the louvres
SIDE = X1 + OVER + SLAT  # side face of the louvres


def _materials(kit):
    kit.flat("mokobara_clad", "#6C7073", rough=0.55, bevel=True)
    kit.textured("mokobara_stone", "brushed_concrete", 1.4, tint="#C9D0D6", normal_strength=0.9)
    kit.flat("mokobara_roof", "#8E908F", rough=0.8)
    kit.flat("mokobara_joint", "#5E6163", rough=0.7)
    kit.flat("mokobara_louvre", "#161718", rough=0.42, metal=0.35)
    kit.flat("mokobara_logo_white", "#FFFFFF", rough=0.3, emission=("#FFFFFF", 0.8))
    kit.flat("mokobara_led", "#FFF3D2", rough=0.3, emission=("#FFE6A6", 7.0))
    kit.flat("mokobara_glass", "#2E4048", rough=0.02, coat=0.8, alpha=0.1)
    kit.flat("mokobara_cube_edge", "#CFE3E0", rough=0.1, coat=0.5, alpha=0.55)
    kit.flat("mokobara_frame", "#2A2C2E", rough=0.35, metal=0.8)
    kit.flat("mokobara_floor", "#D9D5CE", rough=0.22, coat=0.3)
    kit.flat("mokobara_wall", "#ECEAE5", rough=0.6)
    kit.flat("mokobara_ceiling", "#F2F1EE", rough=0.7)
    kit.flat("mokobara_strip", "#FFFFFF", rough=0.3, emission=("#FFF1DC", 10.0))
    kit.flat("mokobara_spot", "#141414", rough=0.4, metal=0.6)
    kit.flat("mokobara_spot_glow", "#FFFFFF", rough=0.3, emission=("#FFF4E0", 40.0))
    kit.flat("mokobara_yellow", "#D8C800", rough=0.3, coat=0.5, bevel=True)
    kit.flat("mokobara_case_yellow", "#E6C400", rough=0.3, coat=0.3)
    kit.flat("mokobara_orange", "#E8702E", rough=0.3, coat=0.3)
    kit.flat("mokobara_forest", "#2F4B3D", rough=0.3, coat=0.3)
    kit.flat("mokobara_green", "#3FB84A", rough=0.3, coat=0.3)
    kit.flat("mokobara_brown", "#6E4B35", rough=0.35, coat=0.3)
    kit.flat("mokobara_slate", "#5F6467", rough=0.35, coat=0.3)
    kit.flat("mokobara_ball", "#E8C800", rough=0.35, coat=0.2)
    kit.flat("mokobara_suit", "#F1F0EC", rough=0.65)
    kit.flat("mokobara_suit_grey", "#B9BBBC", rough=0.6)
    kit.flat("mokobara_visor", "#2B2418", rough=0.06, metal=0.9, coat=1.0)
    kit.flat("mokobara_flag_red", "#C8322B", rough=0.5)
    kit.flat("mokobara_plinth_white", "#F3F2EF", rough=0.45)


# ------------------------------------------------------------ helpers ---
def rrect(w, d, r, segs=3):
    """CCW rounded-rectangle outline centred on the origin."""
    r = min(r, w / 2 - 1e-3, d / 2 - 1e-3)
    pts = []
    corners = ((w / 2 - r, -(d / 2 - r), -90), (w / 2 - r, d / 2 - r, 0),
               (-(w / 2 - r), d / 2 - r, 90), (-(w / 2 - r), -(d / 2 - r), 180))
    for cx, cy, a0 in corners:
        for k in range(segs + 1):
            a = math.radians(a0 + 90 * k / segs)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def limb(kit, mat, a, b, r0, r1=None, segs=10):
    """Tapered tube between two local points."""
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r0, r1 if r1 is not None else r0, d.length, segs=segs)


def suitcase(kit, mat, cx, cy, z, w, d, h, rot=0.0, ribs=4, handle=0.0, segs=2, wheels=True, trim="rubber"):
    """Upright hard-shell spinner case; front faces local −y. (cx, cy, z) = bottom centre."""
    wh = 0.12 * h if wheels else 0.0
    r = 0.22 * min(w, d)
    e = 0.007 * h
    with kit.at(cx, cy, rot, z=z):
        z0, z1 = wh, wh + h
        kit.extrude_polygon(mat, rrect(w, d, r, segs), z0, z1)
        for i in range(ribs):
            zc = z0 + h * (0.14 + 0.72 * i / max(ribs - 1, 1))
            kit.extrude_polygon(mat, rrect(w + 2 * e, d + 2 * e, r + e, segs), zc - 0.018 * h, zc + 0.018 * h)
        # shell seam / zip line around the sides and top
        kit.box(trim, -w / 2 - e * 0.7, -0.006 * h, z0 + 0.02 * h, w / 2 + e * 0.7, 0.006 * h, z1 + e * 0.7)
        # carry handle on top
        kit.box(trim, -0.16 * w, -0.03 * d, z1 + 0.035 * h, 0.16 * w, 0.03 * d, z1 + 0.06 * h)
        for sx in (-0.16, 0.14):
            kit.box(trim, sx * w, -0.03 * d, z1, (sx + 0.02) * w, 0.03 * d, z1 + 0.06 * h)
        # telescopic handle at the back
        yb = d / 2 - 0.16 * d
        kit.box("aluminium", -0.3 * w, yb - 0.02 * h, z1 - 0.01, 0.3 * w, yb + 0.02 * h, z1 + 0.03 * h)
        if handle > 0:
            for sx in (-0.26, 0.26):
                kit.box("aluminium", sx * w - 0.012 * h, yb - 0.012 * h, z1, sx * w + 0.012 * h, yb + 0.012 * h,
                        z1 + handle)
            kit.box(trim, -0.31 * w, yb - 0.03 * h, z1 + handle, 0.31 * w, yb + 0.03 * h, z1 + handle + 0.045 * h)
        if wheels:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    wx, wy = sx * (w / 2 - 0.11 * w), sy * (d / 2 - 0.14 * d)
                    kit.box(trim, wx - 0.06 * w, wy - 0.06 * w, wh * 0.55, wx + 0.06 * w, wy + 0.06 * w, wh + 0.01)
                    kit.cyl("rubber", wx - 0.035 * w, wy, wh * 0.42, wh * 0.42, 0.07 * w, segs=12, axis="X")


def lying_case(kit, mat, cx, cy, z, w, length, t, rot=0.0):
    """Suitcase lying on its back (for stacks). Short side toward −y."""
    with kit.at(cx, cy, rot, z=z):
        r = 0.18 * w
        kit.extrude_polygon(mat, rrect(w, length, r, 2), 0, t)
        e = 0.012
        kit.extrude_polygon("rubber", rrect(w + 2 * e, length + 2 * e, r + e, 2), t * 0.47, t * 0.53)
        for f in (0.3, 0.7):
            kit.extrude_polygon(mat, rrect(w + 2 * e, length + 2 * e, r + e, 2), t * f - 0.012, t * f + 0.012)
        kit.box("rubber", -0.14 * w, -length / 2 - 0.035, t * 0.4, 0.14 * w, -length / 2 - e, t * 0.6)


def astronaut(kit, x, y, z, rot=0.0):
    """Seated astronaut; (x, y, z) = centre of the seat under the hips, facing −y."""
    suit, grey = "mokobara_suit", "mokobara_suit_grey"
    with kit.at(x, y, rot, z=z):
        hip = 0.12
        # torso + backpack
        kit.sphere(suit, 0, 0.02, 0.4, 0.24, segs=14, rings=9, scale=(1.05, 0.85, 1.3))
        kit.box(suit, -0.22, 0.17, 0.2, 0.22, 0.42, 0.78)
        kit.box(grey, -0.16, 0.42, 0.3, 0.16, 0.45, 0.62)
        kit.box(grey, -0.11, -0.22, 0.36, 0.11, -0.16, 0.5)  # chest control box
        kit.box("mokobara_flag_red", 0.235, -0.07, 0.6, 0.25, 0.04, 0.67)
        # helmet with dark gold visor
        kit.cyl(grey, 0, 0.02, 0.68, 0.14, 0.06, segs=16)
        kit.sphere(suit, 0, 0.02, 0.92, 0.2, segs=16, rings=10)
        kit.sphere("mokobara_visor", 0, -0.035, 0.92, 0.165, segs=16, rings=10, scale=(1.0, 0.9, 0.85))
        # legs: thighs forward along the seat, shins hanging down
        for sx in (-1, 1):
            hx = sx * hip
            knee = (sx * 0.14, -0.5, 0.1)
            ankle = (sx * 0.15, -0.56, -0.4)
            kit.sphere(suit, hx, -0.05, 0.1, 0.13, segs=10, rings=6)
            limb(kit, suit, (hx, -0.05, 0.1), knee, 0.12, 0.1)
            kit.sphere(suit, *knee, 0.1, segs=10, rings=6)
            limb(kit, suit, knee, ankle, 0.095, 0.085)
            kit.box(grey, sx * 0.15 - 0.075, -0.72, -0.53, sx * 0.15 + 0.075, -0.46, -0.4)  # boots
            # arms: shoulder -> elbow -> glove resting on the knee
            sh = (sx * 0.27, 0.0, 0.6)
            el = (sx * 0.32, -0.16, 0.32)
            hand = (sx * 0.2, -0.42, 0.2)
            kit.sphere(suit, *sh, 0.1, segs=10, rings=6)
            limb(kit, suit, sh, el, 0.085, 0.075)
            kit.sphere(suit, *el, 0.075, segs=10, rings=6)
            limb(kit, suit, el, hand, 0.072, 0.065)
            kit.sphere(grey, *hand, 0.07, segs=10, rings=6)


def logo(kit, x, y, z, height):
    """Official Mokobara wordmark as extruded letters; (x, y, z) = bottom-left of the ink, front face."""
    data = json.loads(kit.sign("logo_mesh.json", "mokobara").read_text())
    verts = [(x + vx * height, y + vy * height, z + vz * height) for vx, vy, vz in data["verts"]]
    kit.mesh_object("mokobara_logo", verts, data["faces"], kit.MATS["mokobara_logo_white"])
    return data["width"] * height


def cladding_joints(kit, a, b, z0, z1, pitch_h=1.5, pitch_v=1.2, out=0.004):
    """Panel joint grid on an upright face from local a to b (normal = (b − a) × z)."""
    a, b = Vector(a), Vector(b)
    along = b - a
    n = along.cross(Vector((0, 0, 1))).normalized()
    length = along.length
    k = 1
    while k * pitch_h < length - 0.3:
        p = a + along.normalized() * (k * pitch_h) + n * out
        kit.segment("mokobara_joint", (p.x, p.y, z0), (p.x, p.y, z1), 0.02, 0.02)
        k += 1
    z = z0 + pitch_v
    while z < z1 - 0.3:
        pa, pb = a + n * out, b + n * out
        kit.segment("mokobara_joint", (pa.x, pa.y, z), (pb.x, pb.y, z), 0.02, 0.02)
        z += pitch_v


def window(kit, x, y0, y1, z0, z1, mullions=2):
    """Framed window on the −x face at x (runs y0 → y1)."""
    fx = x - 0.05
    kit.box("window_glass", fx - 0.01, y0, z0, x, y1, z1)
    t = 0.07
    kit.box("mokobara_frame", fx - 0.04, y0 - t, z0 - t, fx, y1 + t, z0)
    kit.box("mokobara_frame", fx - 0.04, y0 - t, z1, fx, y1 + t, z1 + t)
    kit.box("mokobara_frame", fx - 0.04, y0 - t, z0, fx, y0, z1)
    kit.box("mokobara_frame", fx - 0.04, y1, z0, fx, y1 + t, z1)
    for i in range(1, mullions + 1):
        yy = y0 + (y1 - y0) * i / (mullions + 1)
        kit.box("mokobara_frame", fx - 0.04, yy - 0.03, z0, fx, yy + 0.03, z1)
    kit.box("mokobara_frame", fx - 0.04, y0, z0 + (z1 - z0) * 0.62, fx, y1, z0 + (z1 - z0) * 0.62 + 0.05)
    kit.box("mokobara_clad", x - 0.2, y0 - 0.1, z0 - 0.12, x, y1 + 0.1, z0 - t)  # sill


def display_cube(kit, cx, cy, base_h, size, case_mat, balls, rng):
    """Glass display cube on a white base with a cabin case, optionally on a bed of yellow balls."""
    w, d, h = size
    z0 = FLOOR
    kit.box("mokobara_plinth_white", cx - w / 2, cy - d / 2, z0, cx + w / 2, cy + d / 2, z0 + base_h)
    zb = z0 + base_h
    kit.box("mokobara_glass", cx - w / 2, cy - d / 2, zb, cx + w / 2, cy + d / 2, zb + h)
    e = 0.012
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = cx + sx * w / 2, cy + sy * d / 2
            kit.box("mokobara_cube_edge", px - e, py - e, zb, px + e, py + e, zb + h)
    for zz in (zb, zb + h):
        for sy in (-1, 1):
            kit.box("mokobara_cube_edge", cx - w / 2, cy + sy * d / 2 - e, zz - e, cx + w / 2, cy + sy * d / 2 + e, zz + e)
        for sx in (-1, 1):
            kit.box("mokobara_cube_edge", cx + sx * w / 2 - e, cy - d / 2, zz - e, cx + sx * w / 2 + e, cy + d / 2, zz + e)
    case_z = zb
    if balls:
        r = 0.085
        nx, ny = int(w / (2 * r)), int(d / (2 * r))
        for layer in range(2):
            for i in range(nx - layer):
                for j in range(ny - layer):
                    if layer and rng.random() < 0.35:
                        continue
                    bx = cx - w / 2 + r + 0.01 + (i + 0.5 * layer) * (w - 2 * r - 0.02) / max(nx - 1, 1)
                    by = cy - d / 2 + r + 0.01 + (j + 0.5 * layer) * (d - 2 * r - 0.02) / max(ny - 1, 1)
                    bz = zb + r + layer * r * 1.35
                    kit.sphere("mokobara_ball", bx + rng.uniform(-0.01, 0.01), by + rng.uniform(-0.01, 0.01), bz, r,
                               segs=10, rings=6)
        case_z = zb + r * 1.9
    else:
        kit.box("mokobara_plinth_white", cx - w * 0.3, cy - d * 0.3, zb, cx + w * 0.3, cy + d * 0.3, zb + 0.25)
        case_z = zb + 0.25
    suitcase(kit, case_mat, cx, cy + 0.05, case_z, 0.46, 0.27, 0.6, rot=rng.uniform(-12, 12), ribs=4)


def crown(kit):
    """Big black sign band standing on the grey volume's -x roof edge with the official white wordmark."""
    y0, y1 = Y0 - 0.25 - 0.06, Y1 + 0.04
    z0, z1 = GTOP - 0.12, GTOP + 3.2
    xo = X0 - 0.12
    kit.box("hero_paint_black", xo, y0, z0, X0 + 0.45, y1, z1)
    kit.box("hero_coping", xo - 0.04, y0 - 0.04, z1, X0 + 0.49, y1 + 0.04, z1 + 0.08)
    kit.box("hero_coping", xo - 0.04, y0 - 0.04, z0 + 0.35, xo, y1 + 0.04, z0 + 0.43)
    # mullion-like uprights on the band
    for yy in (y0 + 0.3, y1 - 0.3):
        kit.box("hero_mullion_dark", xo - 0.05, yy - 0.08, z0 + 0.43, xo, yy + 0.08, z1)
    kit.box("mokobara_yellow", xo - 0.06, y0, z0 + 0.8, xo, y1, z0 + 1.15)
    kit.box("mokobara_yellow", xo - 0.06, y0, z1 - 0.7, xo, y1, z1 - 0.4)
    kit.box("hero_paint_white", xo - 0.06, y0, z0 + 1.45, xo, y1, z0 + 2.15)
    # brand bands + piers on the grey camera face
    kit.box("hero_paint_black", X0 - 0.1, y0, 3.62, X0, y1, 4.25)
    kit.box("hero_paint_white", X0 - 0.12, y0, 3.55, X0, y1, 3.62)
    for yy in (y0, Y0 + 3.95, y1):
        kit.box("hero_paint_black", X0 - 0.1, yy - 0.2, FLOOR, X0, yy + 0.2, 3.62)


def roof_branding(kit):
    """Dark wordmark on a white painted panel on the near half of the louvre roof."""
    kit.box("hero_paint_white", -2.85, -3.9, ROOF, 1.05, 4.55, ROOF + 0.08)
    _hero.roof_logo(kit, kit.sign("hero_logo_white.png", "mokobara"), -0.9, 0.325, 3.3, 7.7, ROOF + 0.08,
                    panel="hero_paint_black", pad=0.45, panel_h=0.06)


# -------------------------------------------------------------- build ---
def build(kit):
    _materials(kit)
    _hero.materials(kit)
    rng = random.Random(1126)
    box = kit.box

    # ground: stone slab, raised plinth, steps
    box("mokobara_stone", -5.9, -5.25, 0.0, 5.9, 5.0, BASE)
    box("mokobara_stone", X0 - 0.05, Y0 - 0.4, BASE, X1 + 0.05, Y1, FLOOR)
    for z in (0.37, 0.56):
        box("mokobara_joint", 0.25, Y0 - 0.405, z - 0.008, X1 + 0.05, Y0 - 0.4, z + 0.008)
    for x in (1.6, 3.2, 4.6):
        box("mokobara_joint", x - 0.008, Y0 - 0.405, BASE, x + 0.008, Y0 - 0.4, FLOOR)
    steps, tread = 3, 0.36
    rise = (FLOOR - BASE) / steps
    for i in range(steps):
        y = Y0 - 0.4 - (steps - i) * tread
        box("mokobara_stone", X0 - 0.05, y, BASE, 0.25, Y0 - 0.4, BASE + rise * (i + 1))

    # grey clad side volume with windows on its −x face
    box("mokobara_clad", X0, Y0 - 0.25, FLOOR, GX1, Y1, GTOP)
    box("mokobara_clad", X0 - 0.06, Y0 - 0.31, GTOP - 0.12, GX1 + 0.06, Y1 + 0.04, GTOP + 0.06)  # coping
    box("mokobara_clad", X0 - 0.05, Y0 - 0.3, FLOOR, GX1 + 0.05, Y1 + 0.03, FLOOR + 0.3)  # base course
    cladding_joints(kit, (X0, Y1, 0), (X0, Y0 - 0.25, 0), FLOOR + 0.3, GTOP - 0.12, pitch_h=1.6, pitch_v=1.45)
    cladding_joints(kit, (X0, Y0 - 0.25, 0), (GX1, Y0 - 0.25, 0), FLOOR + 0.3, GTOP - 0.12, pitch_h=1.15,
                    pitch_v=1.45)
    window(kit, X0, Y0 + 0.55, Y0 + 3.6, 1.55, 3.55, mullions=2)
    window(kit, X0, Y0 + 0.55, Y0 + 3.6, 4.35, 5.9, mullions=2)
    window(kit, X0, Y0 + 4.6, Y0 + 6.9, 4.35, 5.9, mullions=1)

    # interior shell
    box("mokobara_floor", GX1, Y0, FLOOR, X1, Y1, FLOOR + 0.01)
    box("mokobara_wall", GX1, Y1 - 0.12, FLOOR, X1 - 0.2, Y1 - 0.1, SH)
    box("mokobara_wall", GX1, Y0, FLOOR, GX1 + 0.02, Y1, SH)
    box("mokobara_wall", X1 - 0.22, Y0 + 2.7, FLOOR, X1 - 0.2, Y1, SH)
    box("mokobara_ceiling", GX1, Y0, SH - 0.02, X1, Y1, SH)
    for yy in (Y0 + 2.2, Y0 + 4.8):
        box("mokobara_strip", GX1 + 0.4, yy - 0.04, SH - 0.04, X1 - 0.6, yy + 0.04, SH - 0.02)
    for yy in (Y0 + 0.45, Y0 + 3.4):
        for i in range(8):
            sx = GX1 + 0.5 + i * (X1 - GX1 - 1.0) / 7
            kit.cyl("mokobara_spot", sx, yy, SH - 0.16, 0.07, 0.14, segs=12)
            kit.cyl("mokobara_spot_glow", sx, yy, SH - 0.165, 0.05, 0.01, segs=12)

    # right side: corner glazing then clad wall
    box("mokobara_clad", X1 - 0.2, Y0 - 0.1, FLOOR, X1 + 0.05, Y0 + 0.3, SH)  # corner pier
    box("mokobara_clad", X1 - 0.2, Y0 + 2.7, FLOOR, X1, Y1, SH)
    box("mokobara_glass", X1 - 0.12, Y0 + 0.3, FLOOR, X1 - 0.1, Y0 + 2.7, SH)
    box("mokobara_frame", X1 - 0.14, Y0 + 0.3, FLOOR, X1 - 0.08, Y0 + 2.7, FLOOR + 0.06)
    box("mokobara_frame", X1 - 0.14, Y0 + 1.5 - 0.03, FLOOR, X1 - 0.08, Y0 + 1.5 + 0.03, SH)
    cladding_joints(kit, (X1, Y0 + 2.7, 0), (X1, Y1, 0), FLOOR, SH, pitch_h=1.3, pitch_v=1.05)

    # storefront glazing
    box("mokobara_glass", GX1, Y0 - 0.01, FLOOR, X1 - 0.2, Y0 + 0.01, SH)
    box("mokobara_frame", GX1, Y0 - 0.03, FLOOR, X1 - 0.2, Y0 + 0.03, FLOOR + 0.06)
    box("mokobara_frame", GX1, Y0 - 0.03, SH - 0.08, X1 - 0.2, Y0 + 0.03, SH)
    for mx in (-1.45, 0.05, 0.62, 2.07, 3.47):
        box("mokobara_frame", mx - 0.025, Y0 - 0.03, FLOOR, mx + 0.025, Y0 + 0.03, SH)
    box("steel", -0.25, Y0 - 0.09, 1.4, -0.21, Y0 - 0.05, 2.6)  # door pull
    box("steel", -0.25, Y0 - 0.06, 1.45, -0.21, Y0 - 0.03, 1.5)
    box("steel", -0.25, Y0 - 0.06, 2.5, -0.21, Y0 - 0.03, 2.55)

    # LED light band + louvred fascia, wrapping the +x corner
    box("mokobara_louvre", GX1, Y0 - OVER, SH - 0.08, X1 + OVER, Y1, SH)  # soffit trim
    box("mokobara_led", GX1, Y0 - OVER, SH, X1 + OVER, Y1, FZ0)
    box("mokobara_louvre", GX1, Y0 - OVER + 0.02, FZ0, X1 + OVER - 0.02, Y0 - OVER + 0.3, FZ1)
    box("mokobara_louvre", X1 + OVER - 0.3, Y0 - OVER + 0.02, FZ0, X1 + OVER - 0.02, Y1, FZ1)
    box("mokobara_louvre", GX1, Y0 - OVER - SLAT - 0.02, FZ0 - 0.04, X1 + OVER + SLAT + 0.02, Y1, FZ0)
    pitch, slat_h = 0.105, 0.07
    n = int((FZ1 - FZ0 - 0.02) / pitch)
    for i in range(n):
        z = FZ0 + 0.02 + i * pitch
        box("mokobara_louvre", GX1, FRONT, z, SIDE, Y0 - OVER + 0.02, z + slat_h)
        box("mokobara_louvre", X1 + OVER - 0.02, Y0 - OVER, z, SIDE, Y1, z + slat_h)
    for sx in (-1.0, 0.6, 2.3, 3.9):  # exterior soffit spots
        kit.cyl("mokobara_spot", sx, Y0 - 0.28, SH - 0.22, 0.06, 0.14, segs=12)
        kit.cyl("mokobara_spot_glow", sx, Y0 - 0.28, SH - 0.225, 0.045, 0.01, segs=12)

    # signage: extruded wordmark + Kannada line (front and side faces)
    logo_h = 0.62
    width = 6.832 * logo_h
    right = X1 - 0.35
    logo(kit, right - width, FRONT - 0.01 - 0.08 * logo_h, 5.42, logo_h)
    kan_h = 0.3
    kan_w = kan_h * 1165 / 206
    kit.decal(kit.sign("tex_kannada.png", "mokobara"), (right - kan_w, FRONT - 0.012, 4.9), (right, FRONT - 0.012, 4.9),
              kan_h, emission=0.8)
    with kit.at(SIDE + 0.01 + 0.08 * logo_h, 0.0, 90):
        # local −y now faces +x; letters read along +y
        side_x0 = Y0 - OVER + 0.4
        logo(kit, side_x0 + 0.2, 0.0, 5.42, logo_h)
        kit.decal(kit.sign("tex_kannada.png", "mokobara"), (side_x0 + 0.2 + width - kan_w, 0.08 * logo_h - 0.002, 4.9),
                  (side_x0 + 0.2 + width, 0.08 * logo_h - 0.002, 4.9), kan_h, emission=0.8)

    # roof: deck, parapets, AC units on the grey block, grey tank, giant cabin case
    box("mokobara_roof", GX1, Y0 - OVER, ROOF - 0.3, X1 + OVER, Y1, ROOF)
    box("mokobara_clad", GX1, Y1 - 0.2, ROOF, X1 + OVER, Y1, ROOF + 0.3)
    for i, (ax, ay) in enumerate(((X0 + 0.3, Y1 - 1.3), (X0 + 1.3, Y1 - 1.3), (X0 + 0.3, Y1 - 2.4))):
        parts.ac_unit(ax, ay, GTOP + 0.06, size=0.82, seed=i)
    parts.grey_tank(5.0, 4.0, ROOF, r=0.55, h=1.1)
    # plinth + giant cabin case, broad face turned to the Map camera side (-x)
    box("mokobara_louvre", 2.4, -3.8, ROOF, 5.7, 4.0, ROOF + 0.45)
    cx, cy, cw, cd, ch = 4.1, 0.1, 6.0, 2.8, 6.8
    zb = ROOF + 0.45 + 0.75
    suitcase(kit, "mokobara_yellow", cx, cy, zb, cw, cd, ch, rot=-90, ribs=0, handle=2.4, segs=4, wheels=False,
             trim="paint_black")
    fx = cx - cd / 2
    for k in (-2.6, -1.75, -0.9, 0.9, 1.75, 2.6):  # raised vertical shell ribs
        box("mokobara_yellow", fx - 0.16, cy + k - 0.17, zb + 0.35, fx, cy + k + 0.17, zb + ch - 0.35)
        box("paint_black", fx - 0.17, cy + k - 0.03, zb + 0.35, fx - 0.15, cy + k + 0.03, zb + ch - 0.35)
    for zz in (zb + 0.25, zb + ch - 0.45):  # top / bottom bands
        box("paint_black", fx - 0.18, cy - cw / 2 + 0.2, zz, fx, cy + cw / 2 - 0.2, zz + 0.2)
    for sy in (-1, 1):  # chunky spinner wheels
        for sx in (-1, 1):
            wx, wy = cx + sx * (cd / 2 - 0.5), cy + sy * (cw / 2 - 0.55)
            box("paint_black", wx - 0.4, wy - 0.4, zb - 0.3, wx + 0.4, wy + 0.4, zb + 0.05)
            kit.cyl("rubber", wx, wy - 0.3, zb - 0.55, 0.42, 0.6, segs=14, axis="Y")
    _hero.facade_logo(kit, kit.sign("hero_logo_dark.png", "mokobara"), (fx - 0.2, cy + 2.4), (fx - 0.2, cy - 2.4),
                      (-1, 0, 0), zb + ch * 0.55, 4.8, 1.2, offset=0.0, emission=0.0)
    box("paint_black", cx - 0.6, cy - cw / 2 - 0.3, zb + ch * 0.42, cx + 0.6, cy - cw / 2, zb + ch * 0.46)
    box("paint_black", cx - 0.6, cy - cw / 2 - 0.3, zb + ch * 0.62, cx + 0.6, cy - cw / 2, zb + ch * 0.66)
    box("paint_black", cx - 0.6, cy - cw / 2 - 0.3, zb + ch * 0.42, cx - 0.5, cy - cw / 2, zb + ch * 0.66)
    crown(kit)
    roof_branding(kit)

    # window display: astronaut on a stack of cases, three glass cubes
    stack_x, stack_y = -1.7, Y0 + 0.85
    z = FLOOR
    for mat, t, spin in (("mokobara_slate", 0.3, 4), ("mokobara_forest", 0.27, -3), ("mokobara_orange", 0.27, 7)):
        lying_case(kit, mat, stack_x, stack_y, z, 0.55, 0.85, t, rot=90 + spin)
        z += t
    suitcase(kit, "mokobara_slate", -0.95, Y0 + 0.7, FLOOR, 0.44, 0.27, 0.62, rot=-8, ribs=4, handle=0.45)
    astronaut(kit, stack_x, stack_y + 0.05, z, rot=-12)

    display_cube(kit, 1.35, Y0 + 0.8, 0.12, (1.1, 0.95, 1.25), "mokobara_orange", True, rng)
    display_cube(kit, 2.78, Y0 + 1.35, 0.4, (1.05, 0.95, 1.25), "mokobara_forest", False, rng)
    display_cube(kit, 4.15, Y0 + 1.05, 0.25, (1.05, 0.95, 1.25), "mokobara_green", True, rng)

    # back-wall shelving with cases, neon on the right
    sx0, sx1 = GX1 + 0.3, 1.2
    yb = Y1 - 0.12
    for zs in (FLOOR + 0.1, FLOOR + 1.05, FLOOR + 2.0):
        box("mokobara_plinth_white", sx0, yb - 0.5, zs - 0.05, sx1, yb, zs)
    for sx in (sx0, (sx0 + sx1) / 2, sx1):
        box("mokobara_plinth_white", sx - 0.03, yb - 0.5, FLOOR, sx + 0.03, yb, FLOOR + 2.9)
    palette = ["mokobara_orange", "mokobara_green", "mokobara_brown", "mokobara_forest", "mokobara_case_yellow",
               "mokobara_slate"]
    for zs in (FLOOR + 0.1, FLOOR + 1.05, FLOOR + 2.0):
        x = sx0 + 0.35
        while x < sx1 - 0.3:
            suitcase(kit, rng.choice(palette), x, yb - 0.25, zs, 0.44, 0.26, 0.62, rot=rng.uniform(-6, 6), ribs=3,
                     wheels=False)
            x += 0.58
    # side shelf of cases along the grey-block wall
    box("mokobara_plinth_white", GX1 + 0.02, Y0 + 2.3, FLOOR, GX1 + 0.55, Y1 - 0.6, FLOOR + 0.35)
    y = Y0 + 2.7
    while y < Y1 - 0.9:
        suitcase(kit, rng.choice(palette), GX1 + 0.29, y, FLOOR + 0.35, 0.44, 0.26, 0.62, rot=90, ribs=3)
        y += 0.6
    # centre table
    box("mokobara_plinth_white", 1.6, Y0 + 3.2, FLOOR, 3.6, Y0 + 4.4, FLOOR + 0.75)
    for i, mat in enumerate(("mokobara_case_yellow", "mokobara_orange", "mokobara_green")):
        suitcase(kit, mat, 1.95 + i * 0.65, Y0 + 3.8, FLOOR + 0.75, 0.42, 0.25, 0.58, rot=rng.uniform(-15, 15), ribs=3)
    neon_h = 1.0
    neon_w = neon_h * 1130 / 348
    kit.decal(kit.sign("tex_neon.png", "mokobara"), (4.6 - neon_w, Y1 - 0.13, 2.45), (4.6, Y1 - 0.13, 2.45), neon_h,
              emission=4.0)
