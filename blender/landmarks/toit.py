"""Toit Brewpub: 298, 100 Feet Road, Indiranagar 2nd Stage (lat 12.97935, lon 77.64058).

Local frame: plot centre at origin, street front toward -y, metres at true scale.

Built from photos of the street front. Two nested gables sit behind
a planted forecourt. Both roofs are a pergola of thin, close timber rafters and cross slats under
translucent white roof sheets (bright by day, glowing from inside at night), edged with
slim red-brown bargeboards:

- Rear gable (G2): wide, ~50 deg pitch, a glazed gable end on a sparse black steel frame, with a
  plain timber lattice in the apex.
- Front gable (G1): smaller and lower, cantilevered past a dark charcoal-green glass wall with a
  cream trim and one steel tie beam. The Toit badge hangs on two thin rods from the trellis: a
  stepped relief cut from the official art (plate, cream ribbon, TOIT capitals with cream sides,
  the skunk on top), over a dark oxblood Kannada fascia board ("ಟಾಯಟ್ ಬ್ರೂಪಬ್", as spelled on
  the real board) with CCTV cameras, and a glazed shopfront in slim black frames with the back
  bar, bottles and copper brew kettles behind.
- Wings: a brick left wing with a tiled rooftop terrace draped in creepers and bougainvillea,
  and a three-storey black steel block on the right whose middle floor is an open-air bar deck.
  Two tall coconut palms rise from the rear yard.

The forecourt carries the real planting (forking, leaning dracaena / yucca trees with silvery
heads in front of the badge, fan palms on the right, a leafy tree on the left, terracotta pots on
a low brick planter wall, a timber planter box at the door), a brick planter wall with pots on
the street edge left of the gate and a low pale split-bamboo screen with small lamps elsewhere, and the evening crowd (some in red RCB jerseys). Foliage is
built from cheap leaf triangles (no shared shrub assets) to stay inside the web budget.
Materials are prefixed `toit_`; sign faces come from blender/signs/toit/ (make_badge_relief.py for
the badge, signs.html + signs.mjs for the fascia and chalk boards).

variant: None / "crowd" (default, the evening crowd) | "quiet" (two staff at the door, daytime)
| "empty" (no people, for LANDMARK_SCALE builds where 3x people would read as giants).
"""

import json
import math
import random

from mathutils import Matrix, Vector

from pathlib import Path

from kit import parts
from landmarks import _hero
from props import ghibli
from props import people_vehicles as pv

FOOTPRINT = (24.0, 22.0)

HX, HY = FOOTPRINT[0] / 2, FOOTPRINT[1] / 2
SLAB = 0.12  # plot slab / forecourt level

# G1: front gable (lower, wider)
G1_X = 4.5  # half width of the walls
G1_Y0, G1_Y1 = -5.0, -0.8  # facade line, back (tucks under G2)
G1_EAVE_X, G1_EAVE_Z = 5.4, 4.7
G1_RIDGE_Z = 9.9
G1_OVERHANG = 1.5  # lattice cantilever past the gable face
SHOP_TOP = 3.35
BOARD_Z = (3.45, 4.5)

# G2: rear gable (tall, wide)
G2_Y0, G2_Y1 = -2.4, 10.6
G2_EAVE_X, G2_EAVE_Z = 7.0, 4.6
G2_RIDGE_Z = 13.4  # lower, gentler pitch than a chalet: ~50 deg like the photos
G2_OVERHANG = 1.2

# wings
LW = (-HX, -7.05, -4.6, 8.2)  # x0, x1, y_front, y_back
RW = (7.05, HX, -3.6, 8.2)
LW_DECK = 4.0
RW_FLOORS = (SLAB, 4.0, 7.6, 11.2)

FENCE_Y = -HY + 0.35
FENCE_H = 1.85  # split-bamboo screen along the street (head height in the night photo)
GATE_X = 3.0
PLANTER_X = -7.8  # brick planter wall on the street edge from here to the gate

RAFTER_STEP = 0.46  # trellis: rafters down the slope (photos: open square cells)
SLAT_STEP = 0.36

# the layered badge
OVAL_H = 2.15  # oval height (m); the skunk rises above it (round 3: smaller against the gable)
OVAL_SX = 0.84  # the street badge is a taller, narrower oval than the web art
OVAL_RZ = OVAL_H / 2
OVAL_RX = OVAL_RZ * 0.8
SIGN_ZC = BOARD_Z[1] + 0.45 + OVAL_RZ  # oval centre height
SIGN_Y = G1_Y0 - 0.95  # back face of the badge


def _materials(kit):
    # painted-brick look (ghibli convention: base colour only, no normal / roughness maps)
    if "toit_brick" not in kit.MATS:
        import bpy

        img = bpy.data.images.load(str(kit.ASSETS / "textures" / "red_bricks_04" / "diffuse.jpg"), check_existing=True)
        ghibli.paint(kit, "toit_brick", "#F2B08A", image=img, tile=2.4, rough=0.92)
    kit.flat("toit_concrete", "#B5AFA4", rough=0.9)
    kit.flat("toit_timber", "#44281B", rough=0.82)  # weathered dark chocolate-brown
    kit.flat("toit_barge", "#3A2117", rough=0.88)  # slim dark timber edge trim
    # translucent white roof sheets over the lattice: bright by day, lit from inside at night
    kit.flat("toit_roof_panel", "#F4EFE4", rough=0.6, emission=("#FFE9C4", 0.55))
    kit.flat("toit_glass_slate", "#56635D", rough=0.12, metal=0.2, coat=0.8)  # smoked grey-green
    kit.flat("toit_timber_dark", "#33190F", rough=0.85)
    kit.flat("toit_roof_dark", "#2A2624", rough=0.9)
    kit.flat("toit_glass", "#1B2326", rough=0.04, metal=0.35, coat=1.0, alpha=0.55)
    kit.flat("toit_glass_dark", "#20292C", rough=0.05, metal=0.45, coat=1.0)
    kit.flat("toit_frame", "#161718", rough=0.5)
    kit.flat("toit_steel", "#2B2D2F", rough=0.45, metal=0.55)
    kit.flat("toit_interior", "#6E4A30", rough=0.9, emission=("#FFB866", 0.45))
    kit.flat("toit_interior_dim", "#4A3526", rough=0.9, emission=("#FFA650", 0.18))
    kit.flat("toit_bar_back", "#2E2019", rough=0.85, emission=("#FF9F50", 0.08))
    kit.flat("toit_bottle", "#6B4A1E", rough=0.2, coat=0.5, emission=("#FFB060", 0.25))
    kit.flat("toit_soffit_glow", "#C99463", rough=0.8, emission=("#FFB45E", 0.8))
    kit.flat("toit_copper", "#B8723C", rough=0.35, metal=0.6, coat=0.3)
    kit.flat("toit_cream", "#E4D8BE", rough=0.85)
    kit.flat("toit_bamboo", "#CDB98E", rough=0.85)  # pale cream split bamboo
    kit.flat("toit_bamboo_dark", "#A89168", rough=0.88)
    kit.flat("toit_terracotta", "#B35A2E", rough=0.9)
    kit.flat("toit_bulb", "#FFE7B0", rough=0.3, emission=("#FFD58C", 10.0))
    kit.flat("toit_leaf", "#93AE7E", rough=0.7)  # dracaena / yucca: silvery mid green
    kit.flat("toit_leaf_dark", "#6F8F5A", rough=0.75)
    kit.flat("toit_leaf_bush", "#4C7A36", rough=0.75)
    kit.flat("toit_leaf_bush_light", "#7FA34E", rough=0.7)  # sunlit young leaves
    kit.flat("toit_leaf_bush_dark", "#2C5222", rough=0.8)
    kit.flat("toit_leaf_fan", "#4F7E55", rough=0.7)
    kit.flat("toit_leaf_bougain", "#C42A72", rough=0.7)
    kit.flat("toit_stem", "#6E5E4A", rough=0.9)
    kit.flat("toit_stem_fibre", "#6F6252", rough=0.95)  # dracaena: pale fibrous trunk
    kit.flat("toit_tent", "#ECEAE4", rough=0.85)
    kit.flat("toit_bin", "#D9651E", rough=0.7)
    kit.flat("toit_poster", "#E9DCC0", rough=0.6)
    kit.flat("toit_poster_b", "#5A3A26", rough=0.6)  # framed timber menu panels (no loud colours)
    kit.flat("toit_deck", "#6E4128", rough=0.8)
    kit.flat("toit_notice", "#F2C81E", rough=0.6)
    kit.flat("toit_cctv", "#E9E9E6", rough=0.4)
    # the 3D badge (names carry "sign" so the web toon shader keeps their colour)
    kit.flat("toit_sign_rim", "#3A2216", rough=0.45, coat=0.4)
    kit.flat("toit_sign_bevel", "#E6D9BC", rough=0.4, coat=0.5)
    kit.flat("toit_sign_ribbon", "#EEE5CE", rough=0.45, coat=0.4)
    kit.flat("toit_sign_ribbon_back", "#B8A47C", rough=0.6)
    kit.flat("toit_sign_letter", "#33241D", rough=0.5, coat=0.35)
    kit.flat("toit_sign_letter_side", "#D8C7A2", rough=0.45, coat=0.3)  # cream bevels
    kit.flat("toit_sign_skunk_side", "#1C1714", rough=0.5)
    kit.flat("toit_sign_lamp", "#FFE2B0", rough=0.3, emission=("#FFC680", 14.0))


def build(kit, variant=None):
    crowd = variant != "empty"
    _materials(kit)
    pv.materials(kit)
    _hero.materials(kit)  # the rooftop umbrellas use hero_steel; idempotent, so standalone previews work
    rng = random.Random(298)
    _ground(kit)
    _front_gable(kit)
    _rear_gable(kit)
    _left_wing(kit, rng)
    _right_wing(kit)
    _interior(kit)
    _badge(kit)
    _board(kit)
    _hero_roof_badge(kit)
    _hero_tanks(kit)
    _forecourt(kit, rng)
    if variant == "quiet":  # daytime: two staff at the door only
        for i, (x, y, rot, pose) in enumerate(((1.6, -5.9, 160, "stand"), (2.2, -6.2, 200, "phone"))):
            with kit.at(x, y, rot, z=SLAB):
                _person(kit, 300 + i * 11, pose, False)
    elif crowd:
        _crowd(kit, rng)
    pv.bake(kit)


# ------------------------------------------------------------ helpers ---
def _basis(u, v, n, origin):
    m = Matrix((u, v, n)).transposed().to_4x4()
    m.translation = origin
    return m


def _plane_frame(eave, ridge):
    """Unit axes of a roof slope from an eave point to a ridge point (both at the same y)."""
    u = Vector((0.0, 1.0, 0.0))
    v = (ridge - eave).normalized()
    n = u.cross(v)
    if n.z < 0:
        n = -n
    return u, v, n


def _slab(kit, mat, origin, u, v, n, lu, lv, t):
    c = origin + u * (lu / 2) + v * (lv / 2) - n * (t / 2)
    kit.obox(mat, _basis(u, v, n, c), lu, lv, t)


def _prism_y(kit, mat, pts_xz, y0, y1):
    """Prism from an (x, z) polygon extruded along local y from y0 to y1."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    front = [bm.verts.new(m @ Vector((x, y0, z))) for x, z in pts_xz]
    back = [bm.verts.new(m @ Vector((x, y1, z))) for x, z in pts_xz]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    k = len(pts_xz)
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new((front[j], front[i], back[i], back[j]))


def _tube(kit, mat, a, b, r, segs=6):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r, d.length, segs=segs)


def _tri(kit, mat, a, b, c):
    bm = kit.bm_for(mat)
    m = kit.xf()
    bm.faces.new([bm.verts.new(m @ Vector(p)) for p in (a, b, c)])


def _quad(kit, mat, pts):
    bm = kit.bm_for(mat)
    m = kit.xf()
    bm.faces.new([bm.verts.new(m @ Vector(p)) for p in pts])


def _gable_roof(kit, x_eave, z_eave, z_ridge, y0, y1, overhang, glow=False):
    """Open slatted timber roof: deep rafters down the slope, purlin slats along it, glazing on a
    black steel frame above (sky shows between the slats). The lattice runs `overhang` past y0."""
    ridge = Vector((0.0, 0.0, z_ridge))
    for side in (-1, 1):
        eave = Vector((side * x_eave, 0.0, z_eave))
        u, v, n = _plane_frame(eave, ridge)
        lv = (ridge - eave).length
        lat0 = eave + Vector((0, y0 - overhang, 0))
        span = y1 - y0 + overhang
        # translucent white roof sheets on top: they read as bright panels between the timbers
        c = lat0 + u * (span / 2) + v * (lv / 2) + n * 0.34
        kit.obox("toit_roof_panel", _basis(u, v, n, c), span, lv, 0.03)
        # thin, close rafters
        count = max(1, round(span / RAFTER_STEP))
        for i in range(count + 1):
            c = lat0 + u * (span * i / count) + v * (lv / 2) + n * 0.12
            kit.obox("toit_timber", _basis(u, v, n, c), 0.07, lv, 0.24)
        # cross slats between rafters and sheets, so the soffit reads as a grid of white panes
        count = max(1, round(lv / SLAT_STEP))
        for j in range(1, count):
            c = lat0 + v * (lv * j / count) + u * (span / 2) + n * 0.27
            kit.obox("toit_timber", _basis(u, v, n, c), span, 0.08, 0.08)
        if glow:  # warm uplight strip along the soffit of the overhang
            c = lat0 + u * (overhang / 2) + v * (lv * 0.35) - n * 0.08
            kit.obox("toit_soffit_glow", _basis(u, v, n, c), 0.035, lv * 0.5, 0.03)
    # ridge beam
    kit.segment("toit_timber_dark", (0, y0 - overhang, z_ridge + 0.1), (0, y1, z_ridge + 0.1), 0.26, 0.34)


def _mullion_grid(kit, pts_xz, y, xs, zs, mat="toit_timber_dark", w=0.12, d=0.14):
    """Mullions and transoms clipped to a convex (x, z) polygon (a gable triangle)."""

    def span(c, axis):
        lo, hi = 1e9, -1e9
        k = len(pts_xz)
        for i in range(k):
            p0, p1 = pts_xz[i], pts_xz[(i + 1) % k]
            a0, a1 = p0[axis], p1[axis]
            if (a0 - c) * (a1 - c) <= 0 and a0 != a1:
                o = p0[1 - axis] + (c - a0) * (p1[1 - axis] - p0[1 - axis]) / (a1 - a0)
                lo, hi = min(lo, o), max(hi, o)
        return lo, hi

    for x in xs:
        z0, z1 = span(x, 0)
        if z1 - z0 > 0.2:
            kit.box(mat, x - w / 2, y - d, z0, x + w / 2, y, z1)
    for z in zs:
        x0, x1 = span(z, 1)
        if x1 - x0 > 0.2:
            kit.box(mat, x0, y - d, z - w / 2, x1, y, z + w / 2)


def _rake_x(z, x_eave, z_eave, z_ridge):
    return max(0.0, x_eave * (z_ridge - z) / (z_ridge - z_eave))


# ------------------------------------------------------------- ground ---
def _ground(kit):
    kit.box("pavers", -HX, -HY, 0.0, HX, HY, SLAB)
    kit.box("toit_brick", -HX, -HY, SLAB, HX, -HY + 0.2, SLAB + 0.15)
    # entrance step
    kit.box("toit_concrete", -2.2, G1_Y0 - 0.9, SLAB, 2.2, G1_Y0 + 0.02, SLAB + 0.15)


# ----------------------------------------------------------------- G1 ---
def _front_gable(kit):
    box = kit.box
    y = G1_Y0
    for s in (-1, 1):
        box("toit_brick", s * G1_X - 0.15, y, SLAB, s * G1_X + 0.15, G1_Y1, G1_EAVE_Z + 0.3)
    # full-height folding glass shopfront: black frames, reflective glass
    box("toit_glass", -G1_X, y - 0.03, SLAB + 0.15, G1_X, y + 0.03, SHOP_TOP)
    for x in (-G1_X, -3.0, -1.5, -0.02, 0.02, 1.5, 3.0, G1_X):  # big glazed panels, slim frames
        box("toit_frame", x - 0.03, y - 0.07, SLAB, x + 0.03, y + 0.05, SHOP_TOP)
    for z in (SLAB + 0.1, 2.7, SHOP_TOP - 0.04):
        box("toit_frame", -G1_X, y - 0.07, z - 0.03, G1_X, y + 0.05, z + 0.03)
    for x in (-0.15, 0.15):  # door pulls
        kit.cyl("steel", x, y - 0.14, 0.95, 0.02, 0.9, segs=6)
    box("toit_notice", 0.45, y - 0.05, 1.45, 0.75, y - 0.04, 1.85)  # yellow notice on the door
    box("toit_cream", 0.95, y - 0.05, 1.3, 1.2, y - 0.04, 1.62)
    for px, pz, pw, ph, mat in ((-1.3, 1.2, 0.5, 0.7, "toit_poster"), (-2.1, 1.35, 0.42, 0.6, "toit_poster_b"),
                                (1.9, 1.25, 0.48, 0.66, "toit_poster_b"), (3.4, 1.4, 0.4, 0.55, "toit_poster")):
        box(mat, px - pw / 2, y - 0.05, pz, px + pw / 2, y - 0.04, pz + ph)
    # cream soffit under the board
    box("toit_cream", -G1_X - 0.1, y - 0.5, SHOP_TOP, G1_X + 0.1, y + 0.02, BOARD_Z[0])
    for x in (-2.8, -0.9, 0.9, 2.8):
        kit.cyl("toit_bulb", x, y - 0.28, SHOP_TOP - 0.02, 0.06, 0.03, segs=8)
    # gable face: one flat dark slate-grey glass wall (a few faint joints only)
    zr = G1_RIDGE_Z - 0.35
    xb = _rake_x(BOARD_Z[1], G1_EAVE_X, G1_EAVE_Z, G1_RIDGE_Z) - 0.25
    tri = [(-xb, BOARD_Z[1]), (xb, BOARD_Z[1]), (0.0, zr)]
    _prism_y(kit, "toit_glass_slate", [(-G1_X - 0.1, BOARD_Z[0]), (G1_X + 0.1, BOARD_Z[0])] + [tri[1], tri[2], tri[0]],
             y + 0.02, y + 0.2)
    _mullion_grid(kit, tri, y + 0.02, [-2.9, 2.9], [7.6], mat="toit_frame", w=0.04, d=0.03)
    _gable_roof(kit, G1_EAVE_X, G1_EAVE_Z, G1_RIDGE_Z, G1_Y0, G1_Y1, G1_OVERHANG, glow=True)
    # slim red-brown bargeboard on the front rake; a cream trim where the glass meets the roof
    for side in (-1, 1):
        a = Vector((side * (G1_EAVE_X + 0.25), G1_Y0 - G1_OVERHANG - 0.05, G1_EAVE_Z - 0.15))
        b = Vector((0.0, G1_Y0 - G1_OVERHANG - 0.05, G1_RIDGE_Z + 0.35))
        kit.segment("toit_barge", a, b, 0.07, 0.12)
        a = Vector((side * (xb + 0.12), y - 0.02, BOARD_Z[1]))
        kit.segment("toit_cream", a, (0.0, y - 0.02, zr + 0.1), 0.1, 0.08)
    # a steel tie beam across the glass under the trellis (photo), the badge rods pass it
    kit.box("toit_steel", -xb + 0.4, y - 0.12, 7.35, xb - 0.4, y - 0.02, 7.5)


def _roof_z(x, y_face=G1_Y0):
    """Underside of the front gable's trellis over the badge (for hangers)."""
    return G1_RIDGE_Z - abs(x) * (G1_RIDGE_Z - G1_EAVE_Z) / G1_EAVE_X - 0.05


# ----------------------------------------------------------------- G2 ---
def _rear_gable(kit):
    y0 = G2_Y0
    tri = [(-G2_EAVE_X + 0.2, G2_EAVE_Z + 0.1), (G2_EAVE_X - 0.2, G2_EAVE_Z + 0.1), (0.0, G2_RIDGE_Z - 0.25)]
    _prism_y(kit, "toit_glass", tri, y0 - 0.02, y0 + 0.02)
    xs = [i * 1.45 for i in range(-4, 5)]
    zs = [G2_EAVE_Z + 1.25 * k for k in range(1, 7)]
    _mullion_grid(kit, tri, y0 - 0.02, xs, zs, mat="toit_frame", w=0.05, d=0.06)
    _mullion_grid(kit, tri, y0 - 0.2, [-3.3, 3.3], [7.8], mat="toit_timber_dark", w=0.16, d=0.18)
    # apex: plain timber lattice over the glass (the photos show no coloured glass there)
    apex = G2_RIDGE_Z - 0.4
    slope = (G2_RIDGE_Z - G2_EAVE_Z) / G2_EAVE_X
    for k in range(1, 5):
        zk = apex - k * 0.55
        wk = (apex - zk) / slope
        kit.box("toit_timber_dark", -wk, y0 - 0.12, zk - 0.03, wk, y0 - 0.06, zk + 0.03)
    for x in (-1.1, -0.55, 0.0, 0.55, 1.1):
        kit.box("toit_timber_dark", x - 0.03, y0 - 0.12, apex - 2.2, x + 0.03, y0 - 0.06, apex - abs(x) * slope)
    # back gable: solid brick
    _prism_y(kit, "toit_brick", [(-G2_EAVE_X, G2_EAVE_Z), (G2_EAVE_X, G2_EAVE_Z), (0.0, G2_RIDGE_Z)], G2_Y1 - 0.3, G2_Y1)
    for s in (-1, 1):
        kit.box("toit_brick", s * G2_EAVE_X - 0.15, y0, SLAB, s * G2_EAVE_X + 0.15, G2_Y1, G2_EAVE_Z + 0.2)
    _gable_roof(kit, G2_EAVE_X + 0.8, G2_EAVE_Z - 0.6, G2_RIDGE_Z + 0.3, y0, G2_Y1, G2_OVERHANG)
    for s in (-1, 1):  # dark bargeboard on the rear gable too
        a = Vector((s * (G2_EAVE_X + 1.0), y0 - G2_OVERHANG - 0.05, G2_EAVE_Z - 0.75))
        kit.segment("toit_barge", a, (0.0, y0 - G2_OVERHANG - 0.05, G2_RIDGE_Z + 0.65), 0.08, 0.14)
    # steel trusses seen through the glass
    for yt in (1.2, 4.2, 7.2):
        for s in (-1, 1):
            kit.segment("toit_steel", (s * (G2_EAVE_X - 0.3), yt, G2_EAVE_Z), (0, yt, G2_RIDGE_Z - 0.5), 0.16, 0.22)
        kit.segment("toit_steel", (-3.6, yt, 9.0), (3.6, yt, 9.0), 0.14, 0.16)
    # mezzanine behind the glass with warm light
    kit.box("toit_deck", -G2_EAVE_X + 1.5, y0 + 0.4, 5.6, G2_EAVE_X - 1.5, G2_Y1 - 0.5, 5.9)
    for x in (-3.0, -1.0, 1.0, 3.0):
        kit.sphere("toit_bulb", x, y0 + 1.2, 8.0, 0.12, segs=8, rings=5)
        _tube(kit, "toit_frame", (x, y0 + 1.2, 8.1), (x, y0 + 1.2, 9.0), 0.008, segs=4)
    _prism_y(kit, "toit_interior_dim", [(-G2_EAVE_X + 0.4, SLAB), (G2_EAVE_X - 0.4, SLAB), (G2_EAVE_X - 0.4, G2_EAVE_Z),
                                        (0.0, G2_RIDGE_Z - 0.6), (-G2_EAVE_X + 0.4, G2_EAVE_Z)], G2_Y1 - 0.45, G2_Y1 - 0.35)


# -------------------------------------------------------------- wings ---
def _blob(kit, mat, c, r, squash=0.7, segs=7):
    kit.sphere(mat, c[0], c[1], c[2], r, segs=segs, rings=max(4, segs // 2), scale=(1.0, 1.0, squash))


def _left_wing(kit, rng):
    x0, x1, yf, yb = LW
    box = kit.box
    box("toit_brick", x0, yf, SLAB, x1, yb, LW_DECK)
    for a, b in ((x0 + 0.6, x0 + 2.4), (x0 + 3.0, x1 - 0.5)):
        box("toit_interior_dim", a, yf - 0.02, 0.6, b, yf + 0.02, 3.1)
        box("toit_glass", a, yf - 0.06, 0.6, b, yf - 0.02, 3.1)
        box("toit_frame", a - 0.08, yf - 0.1, 0.52, b + 0.08, yf, 0.6)
        box("toit_frame", a - 0.08, yf - 0.1, 3.1, b + 0.08, yf, 3.2)
        for x in (a, (a + b) / 2, b):
            box("toit_frame", x - 0.05, yf - 0.1, 0.6, x + 0.05, yf, 3.1)
    box("toit_concrete", x0, yf - 0.6, LW_DECK, x1 + 0.2, yb, LW_DECK + 0.25)
    box("toit_deck", x0, yf - 0.6, LW_DECK + 0.25, x1, yb, LW_DECK + 0.3)
    top = LW_DECK + 0.3
    for x in (x0 + 0.15, (x0 + x1) / 2, x1 - 0.15):
        box("toit_timber_dark", x - 0.1, yf - 0.55, top, x + 0.1, yf - 0.35, top + 3.0)
    for y in (yf + 4.0, yf + 8.0, yb - 0.3):
        box("toit_timber_dark", x0 + 0.05, y - 0.1, top, x0 + 0.25, y + 0.1, top + 3.3)
    box("toit_steel", x0, yf - 0.5, top + 0.95, x1, yf - 0.4, top + 1.0)
    xs = x0 + 0.1
    while xs < x1:
        box("toit_steel", xs - 0.015, yf - 0.47, top, xs + 0.015, yf - 0.43, top + 0.95)
        xs += 0.14
    # open terrace (no roof, so the gable's badge panel stays visible from the Map camera): white parasols
    for ux, uy in ((x0 + 1.5, yf + 1.4), (x0 + 3.6, yf + 3.6), (x0 + 1.8, yf + 5.8)):
        _hero.umbrella(kit, ux, uy, top, r=1.3)
    box("toit_interior", x0 + 0.3, yb - 0.6, top, x1 - 0.3, yb - 0.5, top + 2.6)
    for i in range(3):
        tx, ty = x0 + 1.3 + i * 1.6, yf + 1.2 + rng.uniform(0, 0.8)
        kit.cyl("toit_timber_dark", tx, ty, top, 0.05, 0.72, segs=6)
        kit.box("toit_deck", tx - 0.45, ty - 0.45, top + 0.72, tx + 0.45, ty + 0.45, top + 0.78)
    # festoon string lights sagging along the terrace eave (two runs)
    for zz, yy in ((top + 2.45, yf - 1.15), (top + 1.9, yf - 0.6)):
        x = x0
        while x < x1 + 0.1:
            sag = 0.25 * math.sin(math.pi * ((x - x0) % 2.1) / 2.1)
            kit.sphere("toit_bulb", x, yy, zz - sag, 0.065, segs=6, rings=4)
            x += 0.42
    box("toit_brick", x1 - 0.2, yf, top, x1 + 0.1, yb, top + 1.1)
    # creepers spilling over the terrace rail and down the brick front, bougainvillea at the corner
    _creeper(kit, x0 + 0.2, x1 - 0.2, yf - 0.5, top + 0.95, 2.6, rng)
    _creeper(kit, x0 + 0.1, x0 + 2.6, yf - 0.05, LW_DECK, 3.4, rng)
    for i in range(5):
        x = x0 + 0.5 + i * (x1 - x0) / 5 + rng.uniform(-0.2, 0.2)
        _bush(kit, (x, yf - 0.35, top + 1.0), rng.uniform(0.45, 0.7), rng, n=34)
    for _ in range(16):  # bougainvillea clusters at the corner and along the eave
        x = rng.uniform(x1 - 2.8, x1 + 0.2)
        c = (x, yf - rng.uniform(0.6, 1.3), top + rng.uniform(0.8, 3.0))
        _bush(kit, c, rng.uniform(0.2, 0.34), rng, n=18, leaf=0.12, mats=("toit_leaf_bougain", "toit_leaf_bush"),
              core=False)


def _right_wing(kit):
    x0, x1, yf, yb = RW
    box = kit.box
    f0, f1, f2, f3 = RW_FLOORS
    box("toit_brick", x1 - 0.3, yf, SLAB, x1, yb, f3)
    box("toit_brick", x0, yb - 0.3, SLAB, x1, yb, f3)
    box("toit_brick", x0, yf + 0.5, SLAB, x0 + 0.25, yb, f3)
    # ground and top floors glazed; the middle floor is an open-air bar deck (photos)
    for fa, fb, recess, light, glazed in ((f0, f1, 0.0, "toit_interior_dim", True),
                                          (f1, f2, 1.0, "toit_interior_dim", False),
                                          (f2, f3, 0.3, "toit_interior_dim", True)):
        yg = yf + recess
        box("toit_steel", x0, yf - 0.1, fb - 0.35, x1, yb, fb)
        box(light if glazed else "toit_bar_back", x0 + 0.3, yg + 3.2, fa, x1 - 0.3, yg + 3.3, fb - 0.35)
        if glazed:
            box("toit_glass", x0 + 0.25, yg - 0.03, fa, x1 - 0.3, yg + 0.03, fb - 0.35)
        x = x0 + 0.25
        while x <= x1 - 0.2:
            box("toit_frame", x - 0.05, yg - 0.08, fa, x + 0.05, yg + 0.04, fb - 0.35)
            x += 1.2 if glazed else 2.4
        if not glazed:  # bar tables and stools on the open deck
            for tx in (x0 + 1.1, x0 + 3.2):
                kit.cyl("toit_steel", tx, yg + 1.4, fa, 0.04, 1.0, segs=6)
                kit.cyl("toit_timber", tx, yg + 1.4, fa + 1.0, 0.4, 0.05, segs=10)
        box("toit_deck", x0 + 0.25, yg, fa, x1 - 0.3, yb - 0.3, fa + 0.05)
        for i in range(4):
            px = x0 + 0.9 + i * 1.1
            kit.sphere("toit_bulb", px, yg + 0.7, fb - 0.9, 0.08, segs=6, rings=4)
            _tube(kit, "toit_frame", (px, yg + 0.7, fb - 0.82), (px, yg + 0.7, fb - 0.35), 0.006, segs=4)
    box("toit_steel", x0, yf - 0.05, f1 + 1.0, x1 - 0.3, yf + 0.05, f1 + 1.06)
    x = x0 + 0.1
    while x < x1 - 0.3:
        box("toit_steel", x - 0.015, yf - 0.02, f1, x + 0.015, yf + 0.02, f1 + 1.0)
        x += 0.16
    for i, ax in enumerate((x0 + 0.9, x0 + 2.4)):
        parts.ac_unit(ax, yf + 0.05, f2 + 0.05, size=0.85, seed=i)
    box("toit_steel", x0, yf - 0.1, f3, x1, yb, f3 + 0.9)
    box("toit_timber", x0 - 0.02, yf - 0.12, f3 + 0.3, x1 + 0.02, yf - 0.08, f3 + 0.8)


# ----------------------------------------------------------- interior ---
def _interior(kit):
    """What the shopfront glass shows: warm back wall, bar counter, copper brew kettles."""
    box = kit.box
    yb = G1_Y0 + 3.8
    box("toit_bar_back", -G1_X + 0.2, yb, SLAB, G1_X - 0.2, yb + 0.1, G1_EAVE_Z)
    # back-bar shelving with bottles and a lit strip under each shelf
    for zs in (1.35, 1.85, 2.35):
        box("toit_timber", -3.8, yb - 0.3, zs - 0.04, 1.2, yb, zs)
        box("toit_interior", -3.8, yb - 0.28, zs - 0.07, 1.2, yb - 0.24, zs - 0.04)
        x = -3.7
        while x < 1.1:
            hb = 0.22 + 0.06 * math.sin(x * 7.3)
            box("toit_bottle", x - 0.035, yb - 0.2, zs, x + 0.035, yb - 0.13, zs + hb)
            x += 0.16
    box("toit_deck", -G1_X + 0.2, G1_Y0 + 0.05, SLAB, G1_X - 0.2, yb, SLAB + 0.04)
    box("toit_roof_dark", -G1_X + 0.2, G1_Y0 + 0.05, 3.6, G1_X - 0.2, yb, 3.7)
    box("toit_brick", -3.4, G1_Y0 + 1.2, SLAB, -0.9, G1_Y0 + 1.8, 1.1)
    box("toit_timber", -3.5, G1_Y0 + 1.15, 1.1, -0.8, G1_Y0 + 1.9, 1.16)
    for i in range(5):
        kit.cyl("steel", -3.2 + i * 0.45, G1_Y0 + 1.5, 1.16, 0.03, 0.35, segs=6)
    for cx, r in ((2.1, 0.55), (3.15, 0.45)):
        cy = G1_Y0 + 2.2
        kit.cyl("toit_copper", cx, cy, 0.55, r, 1.3, segs=16)
        kit.sphere("toit_copper", cx, cy, 1.85, r, segs=16, rings=6, scale=(1, 1, 0.55))
        kit.cyl("toit_copper", cx, cy, 2.1, 0.09, 0.9, segs=8)
        _tube(kit, "toit_copper", (cx, cy, 2.95), (cx - 0.7, cy, 3.25), 0.07, segs=8)
        for a in range(3):
            ang = a * math.tau / 3
            kit.cyl("steel", cx + math.cos(ang) * r * 0.8, cy + math.sin(ang) * r * 0.8, SLAB, 0.04, 0.45, segs=6)
    # pendant lamps (one hangs just behind the glass)
    for x, dy in ((-3.0, 1.5), (-2.1, 1.5), (-1.2, 1.5), (-0.4, 0.5)):
        kit.sphere("toit_bulb", x, G1_Y0 + dy, 2.5, 0.11, segs=8, rings=5)
        kit.cone("toit_frame", Matrix.Translation((x, G1_Y0 + dy, 2.66)), 0.2, 0.05, 0.16, segs=10)
        _tube(kit, "toit_frame", (x, G1_Y0 + dy, 2.74), (x, G1_Y0 + dy, 3.6), 0.006, segs=4)


# ---------------------------------------------------------- the badge ---
# The badge is a stepped relief cut from the official artwork (signs/toit/make_badge_relief.py):
# a dark-edged plate in the badge's silhouette, the cream ribbon standing proud of it, the TOIT
# capitals proud of the ribbon (dark faces, cream sides like the carved street sign), and the
# skunk raised on top. Every front face samples the same texture, tex_badge.png.
SRC_W, SRC_H = 134, 174  # official source badge (px)
SRC_OVAL = (66.5, 101.0, 73.0)  # oval centre x, y and vertical radius on the source (px)
BADGE_K = OVAL_H / (2 * SRC_OVAL[2])  # metres per source px
RELIEF = (  # layer: (front offset from the plate front toward the street, side material)
    ("plate", 0.0, "toit_sign_rim"),
    ("ribbon", 0.05, "toit_sign_ribbon_back"),
    ("letters", 0.095, "toit_sign_letter_side"),
    ("skunk", 0.065, "toit_sign_skunk_side"),
)
PLATE_T = 0.08  # plate thickness


def _badge_xz(uv):
    u, v = uv
    return (u * SRC_W - SRC_OVAL[0]) * BADGE_K * OVAL_SX, SIGN_ZC + (SRC_OVAL[1] - (1 - v) * SRC_H) * BADGE_K


def _badge_material(kit):
    import bpy

    mat = kit.image_material(kit.sign("tex_badge.png", "toit"), rough=0.55, coat=0.25, name="toit_sign_badge")
    for link in list(mat.node_tree.links):  # opaque: the relief polygons already cut the silhouette
        if link.to_socket.name == "Alpha":
            mat.node_tree.links.remove(link)
    return bpy.data.materials[mat.name]


def _relief_layer(kit, polys, y_front, y_back, face_mat, side_mat, name, back_face=False):
    for k, p in enumerate(polys):
        xz = [_badge_xz(uv) for uv in p["uv"]]
        verts = [(x, y_front, z) for x, z in xz]
        tris = p["tris"]
        faces, uvs = [], []
        for i in range(0, len(tris), 3):
            a, b, c = tris[i], tris[i + 1], tris[i + 2]
            # counter-clockwise in (x, z) faces the street (-y)
            (xa, za), (xb, zb), (xc, zc) = xz[a], xz[b], xz[c]
            if (xb - xa) * (zc - za) - (xc - xa) * (zb - za) < 0:
                b, c = c, b
            faces.append([a, b, c])
            uvs.append([tuple(p["uv"][i_]) for i_ in (a, b, c)])
        kit.mesh_object(f"toit_badge_{name}_{k}", verts, faces, face_mat, uvs=uvs)
        bm = kit.bm_for(side_mat)
        m = kit.xf()
        for n_loop, loop in enumerate(p["loops"]):
            area = sum(xz[loop[i]][0] * xz[loop[(i + 1) % len(loop)]][1]
                       - xz[loop[(i + 1) % len(loop)]][0] * xz[loop[i]][1] for i in range(len(loop)))
            # walls face away from the solid: outer loops outward, hole loops into the hole
            flip = (area > 0) == (n_loop == 0)
            fr = [bm.verts.new(m @ Vector((xz[i][0], y_front, xz[i][1]))) for i in loop]
            bk = [bm.verts.new(m @ Vector((xz[i][0], y_back, xz[i][1]))) for i in loop]
            for i in range(len(loop)):
                j = (i + 1) % len(loop)
                quad = (fr[i], fr[j], bk[j], bk[i])
                try:
                    bm.faces.new(tuple(reversed(quad)) if flip else quad)
                except ValueError:
                    continue
            if back_face and n_loop == 0:
                try:
                    bm.faces.new(bk if area > 0 else list(reversed(bk)))
                except ValueError:
                    pass


def _badge_top(polys, x):
    """Highest point of the badge silhouette above local x (for the hanging rods)."""
    best = SIGN_ZC
    for p in polys:
        xz = [_badge_xz(uv) for uv in p["uv"]]
        for loop in p["loops"]:
            for i in range(len(loop)):
                (x0, z0), (x1, z1) = xz[loop[i]], xz[loop[(i + 1) % len(loop)]]
                if (x0 - x) * (x1 - x) <= 0 and x0 != x1:
                    best = max(best, z0 + (x - x0) * (z1 - z0) / (x1 - x0))
    return best


def _prism_pts(kit, mat, pts, depth):
    bm = kit.bm_for(mat)
    m = kit.xf()
    front = [bm.verts.new(m @ Vector(p)) for p in pts]
    back = [bm.verts.new(m @ (Vector(p) + depth)) for p in pts]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    k = len(pts)
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new((front[j], front[i], back[i], back[j]))


def _spot_can(kit, x, y, z, glow_down=True):
    """Small dark spot can with a warm lens."""
    kit.cyl("toit_frame", x, y, z, 0.055, 0.16, segs=10)
    lz = z - 0.012 if glow_down else z + 0.16
    kit.cyl("toit_sign_lamp", x, y, lz, 0.042, 0.012, segs=10)


def _badge(kit):
    """The hanging Toit badge: the official art as a stepped relief on two thin rods."""
    relief = json.loads(kit.sign("badge_relief.json", "toit").read_text())["layers"]
    face = _badge_material(kit)
    y_plate = SIGN_Y - PLATE_T
    for name, dy, side in RELIEF:
        y_front = y_plate - dy
        y_back = SIGN_Y if name == "plate" else y_plate + 0.005
        _relief_layer(kit, relief[name], y_front, y_back, face, side, name, back_face=name == "plate")
    # two thin rods straight up into the trellis under the gable apex (no cross-beam)
    for xr in (-0.5, 0.5):
        zt = _badge_top(relief["plate"], xr) - 0.05
        _tube(kit, "toit_steel", (xr, SIGN_Y - 0.04, zt), (xr, SIGN_Y - 0.04, _roof_z(xr)), 0.013, segs=6)
    # small spot cans clipped to the trellis aimed at the badge, one warm uplight on the board
    for xs in (-1.7, 1.7):
        _spot_can(kit, xs, SIGN_Y - 0.5, _roof_z(xs) - 0.2)
    _spot_can(kit, 0.0, SIGN_Y - 0.75, BOARD_Z[1] + 0.03, glow_down=False)
    # two bare pendant bulbs on long cords either side of the badge (photo)
    for xs in (-2.1, 2.1):
        _tube(kit, "toit_frame", (xs, SIGN_Y - 0.2, SIGN_ZC - 0.1), (xs, SIGN_Y - 0.2, _roof_z(xs)), 0.006, segs=4)
        kit.sphere("toit_bulb", xs, SIGN_Y - 0.2, SIGN_ZC - 0.28, 0.07, segs=8, rings=5, scale=(1, 1, 2.2))


def _board(kit):
    """Brick-rust red fascia board with the Kannada name, CCTV cameras on it."""
    y = G1_Y0 - 0.3
    w = 2 * G1_X + 0.2
    h = BOARD_Z[1] - BOARD_Z[0]
    kit.box("toit_timber_dark", -w / 2 - 0.05, y, BOARD_Z[0] - 0.03, w / 2 + 0.05, G1_Y0 + 0.05, BOARD_Z[1] + 0.03)
    kit.decal(kit.sign("tex_board.png", "toit"), (-w / 2, y - 0.01, BOARD_Z[0]), (w / 2, y - 0.01, BOARD_Z[0]), h,
              rough=0.3)
    for cx in (-w / 2 + 0.2, -1.35, w / 2 - 0.2):  # CCTV bullet cameras: both ends and over the door
        kit.box("toit_cctv", cx - 0.05, y - 0.08, BOARD_Z[1] - 0.12, cx + 0.05, y, BOARD_Z[1])
        kit.cyl("toit_cctv", cx, y - 0.08, BOARD_Z[1] - 0.2, 0.05, 0.22, segs=8, axis="Y")
        kit.cyl("toit_frame", cx, y - 0.31, BOARD_Z[1] - 0.2, 0.035, 0.02, segs=8, axis="Y")
    # chalk "on tap" board on an easel beside the door
    ex, ey = -2.3, G1_Y0 - 1.0
    with kit.at(ex, ey, 8.0):
        kit.box("toit_timber_dark", -0.34, -0.05, SLAB, -0.3, 0.05, SLAB + 1.35)
        kit.box("toit_timber_dark", 0.3, -0.05, SLAB, 0.34, 0.05, SLAB + 1.35)
        kit.decal(kit.sign("tex_chalk.png", "toit"), (-0.32, -0.06, SLAB + 0.3), (0.32, -0.06, SLAB + 0.3), 0.96)
        kit.box("toit_timber_dark", -0.32, -0.04, SLAB + 0.3, 0.32, 0.0, SLAB + 1.26)


# ---------------------------------------------------------- planting ---
# Foliage is built from cheap double-sided leaf triangles instead of the shared shrub assets
# (about 2.2k triangles a copy), which keeps the dense real frontage inside the web budget.
def _leaf2(kit, mat, a, b, c):
    _tri(kit, mat, a, b, c)
    _tri(kit, mat, b, a, c)


def _rosette(kit, top, rng, n=44, length=0.95, mat="toit_leaf"):
    """Spiky head of thin strap leaves (dracaena / yucca): upright ones fan out, old ones droop."""
    for _ in range(n):
        az = rng.uniform(0, math.tau)
        el = rng.uniform(-0.9, 1.4)
        d = Vector((math.cos(az), math.sin(az), el)).normalized()
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 1e-3:
            side = Vector((1, 0, 0))
        side = side.normalized() * 0.028
        ln = length * rng.uniform(0.65, 1.1)
        tip = top + d * ln + Vector((0, 0, -0.18 * ln * max(0.0, 0.6 - el)))
        _leaf2(kit, mat, top - side, top + side, tip)


def _curve(kit, mat, pts, r0, r1, segs=6):
    """Tapered tube along a polyline (radius r0 at the start to r1 at the end)."""
    k = len(pts) - 1
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        _tube(kit, mat, a, b, r0 + (r1 - r0) * (i + 0.5) / k, segs=segs)


def _bend(a, b, sag, rng, n=4):
    """Points from a to b bowed sideways by `sag` (curved, slightly wandering trunks)."""
    d = b - a
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-3:
        side = Vector((1, 0, 0))
    side.normalize()
    side = (side + Vector((0, 0, 0.3)) * rng.uniform(-1, 1)).normalized()
    return [a + d * (i / n) + side * sag * math.sin(math.pi * i / n) +
            Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), 0)) * (0 < i < n) for i in range(n + 1)]


def _dracaena(kit, x, y, h, rng, heads=6):
    """Branching dracaena (dragon tree): a curving, pale fibrous trunk that forks into leaning,
    bowed limbs, each ending in a dense ball of thin strap leaves."""
    base = Vector((x, y, SLAB))
    lean = Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.3, 0.1), 1.0)).normalized()
    fork = base + lean * h * rng.uniform(0.28, 0.42)
    _curve(kit, "toit_stem_fibre", _bend(base, fork, rng.uniform(-0.25, 0.25), rng), 0.1, 0.07)
    for k in range(heads):
        az = math.tau * k / heads + rng.uniform(-0.5, 0.5)
        spread = rng.uniform(0.3, 0.85)
        d = Vector((math.cos(az) * spread, math.sin(az) * spread, 1.0)).normalized()
        top = fork + d * (h - fork.z) * rng.uniform(0.55, 1.05)
        limb = _bend(fork, top, rng.uniform(-0.45, 0.45), rng, n=5)
        _curve(kit, "toit_stem_fibre", limb, 0.045, 0.024, segs=5)
        _rosette(kit, top, rng, n=60, length=rng.uniform(0.75, 1.0), mat="toit_leaf" if k % 3 else "toit_leaf_dark")
        if rng.random() < 0.7:  # side shoot with a smaller head part-way up
            mid = limb[2]
            side = mid + Vector((rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9), rng.uniform(0.4, 1.0)))
            _curve(kit, "toit_stem_fibre", _bend(mid, side, 0.15, rng, n=3), 0.035, 0.025, segs=4)
            _rosette(kit, side, rng, n=40, length=0.7, mat="toit_leaf_dark")


def _bush(kit, c, r, rng, n=70, squash=0.75, leaf=0.2, mats=("toit_leaf_bush", "toit_leaf_bush_dark"), core=True):
    """Leafy mass: a small dark core with leaf cards scattered through and over its surface."""
    if core:
        _blob(kit, "toit_leaf_bush_dark", c, r * 0.5, squash=squash, segs=7)
    n = int(n * 1.6)
    leaf *= 0.7
    for _ in range(n):
        az, el = rng.uniform(0, math.tau), rng.uniform(-0.35, 1.0)
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el) * squash))
        p = Vector(c) + d * r * rng.uniform(0.6, 1.08)
        t = d.cross(Vector((0, 0, 1)))
        if t.length < 1e-3:
            t = Vector((1, 0, 0))
        t = t.normalized() * leaf * rng.uniform(0.35, 0.6)
        tip = p + (d * 0.5 + Vector((rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), -0.3))).normalized() * leaf
        roll = rng.random()
        mat = mats[1] if roll < 0.35 else ("toit_leaf_bush_light" if roll > 0.8 and mats[0] == "toit_leaf_bush" else mats[0])
        _leaf2(kit, mat, p - t, p + t, tip)


def _broadleaf(kit, x, y, rng, n=9, size=0.75, mat="toit_leaf_bush"):
    """Large-leaf shrub (philodendron / elephant ear): broad heart-shaped leaves on arching stalks,
    breaking up the strap-leaf dracaena heads with a different leaf scale."""
    base = Vector((x, y, SLAB))
    for k in range(n):
        az = math.tau * k / n + rng.uniform(-0.3, 0.3)
        out = Vector((math.cos(az), math.sin(az), 0.0))
        tip_len = size * rng.uniform(0.7, 1.15)
        stalk = base + out * tip_len * 0.35 + Vector((0, 0, tip_len * rng.uniform(0.7, 1.2)))
        _tube(kit, "toit_stem", base, stalk, 0.012, segs=4)
        d = (out + Vector((0, 0, rng.uniform(-0.5, 0.2)))).normalized()
        side = d.cross(Vector((0, 0, 1))).normalized() * tip_len * 0.36
        mid = stalk + d * tip_len * 0.45 + Vector((0, 0, 0.06))
        tip = stalk + d * tip_len + Vector((0, 0, -0.12 * tip_len))
        leaf = mat if k % 3 else "toit_leaf_bush_dark"
        for a, b, c in ((stalk, mid - side, mid), (stalk, mid, mid + side), (mid - side, tip, mid), (mid, tip, mid + side)):
            _leaf2(kit, leaf, a, b, c)


def _creeper(kit, x0, x1, y, z_top, drop, rng, per_m=26):
    """Creeper curtain hanging down a wall face (small leaves on trailing strands)."""
    x = x0
    while x < x1:
        length = drop * rng.uniform(0.35, 1.0)
        for _ in range(int(per_m * length * 0.4)):
            z = z_top - rng.uniform(0, length)
            p = Vector((x + rng.uniform(-0.2, 0.2), y - rng.uniform(0.02, 0.12), z))
            s = rng.uniform(0.07, 0.13)
            _leaf2(kit, "toit_leaf_bush" if rng.random() < 0.6 else "toit_leaf_bush_dark",
                   p + Vector((-s, 0, 0)), p + Vector((s, 0, 0)), p + Vector((0, -0.03, -s * 1.5)))
        x += rng.uniform(0.18, 0.32)


def _fan_palm(kit, x, y, h, rng, fronds=14):
    """Big fan palm (Livistona habit): short stout trunk, pleated round fans on long petioles."""
    top = Vector((x, y, SLAB + h))
    kit.cyl("toit_stem", x, y, SLAB, 0.22, h, segs=8, r_top=0.18)
    for k in range(fronds):
        az = math.tau * k / fronds * 1.618 + rng.uniform(-0.2, 0.2)
        el = rng.uniform(0.1, 1.8)
        d = Vector((math.cos(az), math.sin(az), el)).normalized()
        ln = rng.uniform(1.4, 2.0)
        c = top + d * ln
        _tube(kit, "toit_stem", top, c, 0.03, segs=4)
        up = Vector((0, 0, 1))
        a1 = d.cross(up)
        if a1.length < 1e-3:
            a1 = Vector((1, 0, 0))
        a1.normalize()
        a2 = a1.cross(d).normalized()
        if a2.z < 0:
            a2 = -a2
        r = rng.uniform(1.0, 1.4)
        a3 = (a2 * 0.75 + d * 0.65).normalized()
        segs = 18
        for i in range(segs):
            t = math.pi * (-0.15 + 1.3 * (i + 0.5) / segs)
            ray = (a1 * math.cos(t) + a3 * math.sin(t)).normalized()
            side = (ray.cross(a3 if abs(ray.dot(a3)) < 0.99 else a1)).normalized() * 0.08
            mid = c + ray * (r * 0.55) + d * (0.05 if i % 2 else -0.05)
            tip = c + ray * r + Vector((0, 0, -0.35 * r * rng.uniform(0.3, 1.0)))
            _leaf2(kit, "toit_leaf_fan", c, mid + side, mid - side)
            _leaf2(kit, "toit_leaf_fan", mid - side, mid + side, tip)


def _coconut(kit, x, y, h, rng, fronds=13):
    """Tall coconut palm behind the building: slim curving trunk, drooping pinnate fronds."""
    lean = Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.05, 0.12), 0.0))
    pts = [Vector((x, y, SLAB)) + lean * h * (t / 6) ** 2 + Vector((0, 0, h * t / 6)) for t in range(7)]
    for a, b in zip(pts, pts[1:]):
        _tube(kit, "toit_stem", a, b, 0.17 - 0.012 * pts.index(a), segs=6)
    top = pts[-1]
    for k in range(fronds):
        az = math.tau * k / fronds + rng.uniform(-0.2, 0.2)
        rise = rng.uniform(-0.1, 0.8)
        ln = rng.uniform(2.9, 3.6)
        out = Vector((math.cos(az), math.sin(az), 0.0))
        steps = 8
        spine = [top + out * ln * (i / steps) + Vector((0, 0, ln * (rise * i / steps - 0.85 * (i / steps) ** 2)))
                 for i in range(steps + 1)]
        side = out.cross(Vector((0, 0, 1))).normalized()
        for i, (a, b) in enumerate(zip(spine, spine[1:])):
            _tri(kit, "toit_stem", a - side * 0.03, a + side * 0.03, b)
            w = 1.05 * (1.0 - 0.75 * i / steps)
            for f in (0.0, 0.5):  # two narrow drooping leaflets per side per spine step
                m = a.lerp(b, f)
                for s in (-1, 1):
                    tip = m + side * s * w + out * 0.25 * w + Vector((0, 0, -0.7 * w))
                    _leaf2(kit, "toit_leaf_bush", m - out * 0.05, m + out * 0.05, tip)


def _pot(kit, x, y, z, r, rng):
    kit.cyl("toit_terracotta", x, y, z, r * 0.75, r * 1.5, segs=10, r_top=r)
    kit.cyl("soil", x, y, z + r * 1.45, r * 0.92, 0.04, segs=10)
    if rng.random() < 0.5:
        _rosette(kit, Vector((x, y, z + r * 1.5)), rng, n=22, length=r * 3.2, mat="toit_leaf_bush")
    else:
        _bush(kit, (x, y, z + r * 2.4), r * 1.5, rng, n=26, leaf=0.14)


def _forecourt(kit, rng):
    # cream split-bamboo screen along the street edge with small lamps (night photo), except left
    # of the gate, where a low brick planter wall with a row of terracotta pots meets the street
    # (day photo), with the orange bin at its end
    y = FENCE_Y
    kit.box("toit_brick", PLANTER_X, y - 0.3, SLAB, -GATE_X - 0.35, y + 0.3, SLAB + 0.72)
    kit.box("toit_concrete", PLANTER_X - 0.03, y - 0.33, SLAB + 0.72, -GATE_X - 0.32, y + 0.33, SLAB + 0.78)
    x = PLANTER_X + 0.45
    while x < -GATE_X - 0.6:
        _pot(kit, x, y, SLAB + 0.78, 0.2, rng)
        x += 0.8
    kit.box("toit_bin", -GATE_X - 0.3, y - 0.25, SLAB, -GATE_X + 0.2, y + 0.25, SLAB + 0.95)
    for xa, xb in ((-HX + 0.2, PLANTER_X - 0.1), (GATE_X, HX - 0.2)):
        x = xa
        i = 0
        while x <= xb:
            hh = FENCE_H + (0.05 if i % 3 == 0 else 0.0) + (0.03 if i % 7 == 0 else 0.0)
            mat = "toit_bamboo" if i % 5 else "toit_bamboo_dark"
            kit.cyl(mat, x, y, SLAB, 0.036, hh, segs=5)
            x += 0.078
            i += 1
        for z in (0.4, FENCE_H - 0.3):
            kit.cyl("toit_bamboo_dark", xa, y - 0.05, SLAB + z, 0.03, xb - xa, segs=5, axis="X")
        x = xa + 1.0
        while x < xb - 0.5:
            kit.box("toit_frame", x - 0.07, y - 0.12, SLAB + FENCE_H - 0.2, x + 0.07, y - 0.04, SLAB + FENCE_H - 0.03)
            kit.box("toit_bulb", x - 0.05, y - 0.13, SLAB + FENCE_H - 0.18, x + 0.05, y - 0.11, SLAB + FENCE_H - 0.05)
            x += 2.6
    for s in (-1, 1):  # slim steel gate posts
        kit.box("toit_steel", s * GATE_X - 0.06, y - 0.06, SLAB, s * GATE_X + 0.06, y + 0.06, 2.0)
    # low brick planter wall with terracotta pots, left of the door
    wx0, wx1, wy = -6.6, -2.7, G1_Y0 - 1.6
    kit.box("toit_brick", wx0, wy - 0.25, SLAB, wx1, wy + 0.25, SLAB + 0.6)
    for i in range(5):
        _pot(kit, wx0 + 0.45 + i * 0.75, wy, SLAB + 0.6, 0.19, rng)
    # timber planter box by the door
    kit.box("toit_timber_dark", 2.7, G1_Y0 - 0.95, SLAB, 3.9, G1_Y0 - 0.3, SLAB + 0.75)
    _bush(kit, (3.3, G1_Y0 - 0.62, SLAB + 1.1), 0.5, rng, n=40, leaf=0.16)
    # forking dracaena / yucca trees: the big one in front of the badge, more along the frontage
    for px, py, hh, heads in ((-2.9, -7.4, 7.8, 10), (-3.6, -9.6, 6.0, 7), (-4.3, -8.3, 6.4, 8), (3.3, -8.2, 5.6, 7),
                              (4.6, -9.3, 4.8, 5), (-9.0, -9.4, 4.6, 6), (9.8, -9.2, 3.8, 4), (-6.6, -10.0, 3.6, 5),
                              (-5.4, -6.4, 5.4, 6), (6.2, -9.8, 4.2, 5)):
        _dracaena(kit, px, py, hh, rng, heads=heads)
    _fan_palm(kit, 5.6, -6.6, 3.4, rng, fronds=26)
    _fan_palm(kit, 4.4, -5.8, 2.2, rng, fronds=16)
    _fan_palm(kit, 7.3, -8.2, 1.7, rng, fronds=16)
    _fan_palm(kit, 10.4, -7.4, 1.6, rng, fronds=14)
    # leafy tree at the left front corner (dense, layered canopy)
    # (the real one is a big, dense mass that climbs two-thirds up the left side of the gable)
    base = Vector((-8.6, -7.0, SLAB))
    fork = base + Vector((0.4, -0.2, 3.0))
    _tube(kit, "bark", base, fork, 0.2, segs=6)
    for k in range(15):
        c = fork + Vector((rng.uniform(-2.4, 3.6), rng.uniform(-1.6, 1.4), rng.uniform(0.2, 5.4)))
        _tube(kit, "bark", fork, fork.lerp(c, 0.8), 0.07, segs=4)
        r = rng.uniform(1.0, 1.45)
        _bush(kit, c, r, rng, n=230, squash=0.72, leaf=0.2, core=False)  # small leaves, no big triangles
    # tall coconut palms rising behind the gables
    _coconut(kit, 9.4, 9.7, 17.5, rng)
    # shrubs inside the fence and at the gable base
    for i in range(16):
        side = -1 if i % 2 == 0 else 1
        px = side * rng.uniform(GATE_X + 0.5, HX - 0.6)
        _bush(kit, (px, FENCE_Y + rng.uniform(0.5, 1.1), SLAB + 0.5), rng.uniform(0.55, 0.85), rng, n=40)
    for px in (-G1_EAVE_X + 0.2, G1_X + 0.5):
        _bush(kit, (px, G1_Y0 - 0.8, SLAB + 0.55), 0.6, rng, n=40)
    for px in (GATE_X + 0.9, GATE_X + 2.0, 8.4):
        _pot(kit, px, FENCE_Y + 0.7, SLAB, 0.26, rng)
    # small shrubs and pots all along the gable base, so no bare facade meets the ground
    for i in range(14):
        px = -G1_X + 0.3 + i * (2 * G1_X - 0.6) / 13
        if abs(px) < 1.5:
            continue
        _bush(kit, (px, G1_Y0 - 0.55 + rng.uniform(-0.2, 0.15), SLAB + 0.45), rng.uniform(0.45, 0.7), rng, n=30)
    for px in (-3.9, -2.6, 2.3, 3.8):  # taller leafy shrubs half-covering the lower glass (photos)
        _broadleaf(kit, px, G1_Y0 - 0.45, rng, n=8, size=1.15)
    for px in (-1.9, 1.9, -8.2, 8.9):
        _pot(kit, px, G1_Y0 - 0.7, SLAB, 0.22, rng)
    # large-leaf shrubs mixed into the planting (a different leaf scale from the dracaenas)
    for px, py, sz in ((-6.9, -7.3, 0.9), (-3.4, -6.1, 0.7), (4.2, -7.1, 0.85), (6.6, -6.9, 0.75),
                       (-10.4, -8.6, 1.0), (1.4, -10.0, 0.6), (-1.6, -10.1, 0.65), (8.9, -9.9, 0.8)):
        _broadleaf(kit, px, py, rng, n=8, size=sz)
    # white canopy tent in the right corner, a wheelie bin and a sandwich-board standee by the gate
    tx, ty = 9.4, -6.2
    for dx, dy in ((-1.3, -1.3), (1.3, -1.3), (-1.3, 1.3), (1.3, 1.3)):
        kit.cyl("toit_steel", tx + dx, ty + dy, SLAB, 0.025, 2.3, segs=5)
    _prism_pts(kit, "toit_tent", [(tx - 1.45, ty - 1.45, SLAB + 2.3), (tx + 1.45, ty - 1.45, SLAB + 2.3),
                                  (tx, ty - 1.45, SLAB + 3.1)], Vector((0, 2.9, 0)))
    kit.box("toit_bin", -2.55, G1_Y0 - 1.95, SLAB, -2.05, G1_Y0 - 1.45, SLAB + 0.95)  # at the planter's end
    kit.box("toit_frame", -GATE_X + 0.3, FENCE_Y + 0.5, SLAB, -GATE_X + 0.9, FENCE_Y + 0.56, SLAB + 1.05)
    kit.box("toit_notice", -GATE_X + 0.34, FENCE_Y + 0.49, SLAB + 0.3, -GATE_X + 0.86, FENCE_Y + 0.5, SLAB + 0.98)
    # high tables for the standing crowd
    for px, py in ((-5.6, -9.3), (6.8, -9.0), (7.9, -5.2)):
        kit.cyl("toit_steel", px, py, SLAB, 0.05, 1.05, segs=6)
        kit.cyl("toit_timber", px, py, SLAB + 1.05, 0.42, 0.05, segs=12)
        kit.cyl("toit_steel", px, py, SLAB, 0.25, 0.03, segs=10)


# -------------------------------------------------------------- crowd ---
RCB_RED = ("#B3121F", "#C8102E", "#A50F1E")
CLUSTERS = (  # forecourt clusters (x, y, people): packed at the door and the gate
    (-1.3, -6.7, 4), (0.9, -7.2, 3), (-0.2, -8.4, 2), (-5.5, -9.2, 3), (6.8, -9.0, 4), (7.8, -5.4, 2),
    (-0.6, -9.9, 3), (2.4, -9.6, 2), (-3.4, -10.2, 1), (2.7, -6.2, 2), (-7.6, -8.2, 2),
)
TERRACE = ((-11.2, -4.3, 180, "talk"), (-10.4, -4.4, 160, "stand"), (-8.4, -4.2, 200, "talk"),
           (-7.8, -3.6, 250, "phone"), (-9.6, -2.6, 140, "talk"))
RWING_DECK = ((8.0, -1.9, 200, "talk"), (8.9, -2.4, 150, "stand"), (10.3, -1.8, 210, "talk"))


def _person(kit, seed, pose, red):
    sp = pv.Spec(seed, "jeans_m" if red else None)
    if red:
        sp.c["top"] = RCB_RED[seed % 3]
        sp.sleeve = "short"
    g, _ = pv.person_geo(sp, pose)
    pv.commit(kit, g, grime=0.25, grime_top=0.25, seed=seed, ramp=0.3, ramp_h=max(sp.h, 1.0), crease=0.16)


def _crowd(kit, rng):
    seed = 40
    for cx, cy, count in CLUSTERS:
        for k in range(count):
            ang = math.tau * k / count + rng.uniform(-0.4, 0.4)
            r = rng.uniform(0.35, 0.75) * (0.2 if count == 1 else 1.0)
            px, py = cx + math.cos(ang) * r, cy + math.sin(ang) * r
            facing = math.degrees(math.atan2(cx - px, -(cy - py))) + rng.uniform(-25, 25)
            pose = rng.choice(("talk", "stand", "phone", "walk", "talk"))
            with kit.at(px, py, facing, z=SLAB):
                _person(kit, seed, pose, rng.random() < 0.22)
            seed += 7
    for i, (x, y, rot, pose) in enumerate(TERRACE):
        with kit.at(x, y, rot, z=LW_DECK + 0.3):
            _person(kit, 200 + i * 5, pose, i % 2 == 0)
    for i, (x, y, rot, pose) in enumerate(RWING_DECK):
        with kit.at(x, y, rot, z=RW_FLOORS[1] + 0.05):
            _person(kit, 260 + i * 7, pose, i == 1)


# ------------------------------------------------- hero (Map camera) ---
SIGNS = Path(__file__).resolve().parent.parent / "signs" / "toit"
SHEET_N = 0.4  # roof sheets stand this far above the slope plane (see _gable_roof)


def _hero_roof_badge(kit):
    """The official Toit badge, as big as the camera-side slope of the rear gable allows, on a dark
    oxblood panel so cream and red read from the air. The slope faces the Map camera almost square."""
    kit.flat("toit_hero_panel", "#F4E7C6", rough=0.7)
    kit.flat("toit_hero_trim", "#3A1A10", rough=0.6)
    sx = -1 if _hero.camera_side(kit) == "-x" else 1
    eave = Vector((sx * (G2_EAVE_X + 0.8), 0.0, G2_EAVE_Z - 0.6))
    ridge = Vector((0.0, 0.0, G2_RIDGE_Z + 0.3))
    v = (ridge - eave).normalized()
    n = Vector((sx * v.z, 0.0, abs(v.x))).normalized()
    r = Vector((0.0, float(sx), 0.0))  # screen right
    length = (ridge - eave).length
    y_mid = 4.9
    s_lo = 0.5  # the left wing's lean-to hides the foot of the slope from the Map camera
    pw, ph = 11.2, length - 0.5 - s_lo
    s_mid = s_lo + ph / 2
    base = eave + v * s_mid + n * (SHEET_N + 0.08)
    # panel and trim in slope space (u = y axis of the plane)
    u = Vector((0.0, 1.0, 0.0))
    c = Vector((base.x, y_mid, base.z))
    kit.obox("toit_hero_panel", _basis(u, v, n, c), pw, ph, 0.12)
    for du, dv, lu, lv in ((0, ph / 2 - 0.3, pw, 0.6), (0, -ph / 2 + 0.3, pw, 0.6), (pw / 2 - 0.3, 0, 0.6, ph), (-pw / 2 + 0.3, 0, 0.6, ph)):
        kit.obox("toit_hero_trim", _basis(u, v, n, c + u * du + v * dv + n * 0.03), lu, lv, 0.14)
    img = SIGNS / "hero_badge.png"
    w, h = _hero.fit(img, pw - 1.7, ph - 1.7)
    f = c + n * 0.08
    hr, hu = r * (w / 2), v * (h / 2)
    _hero._quad(kit, img, [f - hr - hu, f + hr - hu, f + hr + hu, f - hr + hu])


def _hero_tank(kit, x, y, z, r, h):
    """Copper fermenter: splayed legs, conical bottom, shell with steel bands, domed top."""
    for a in range(4):
        ang = math.tau * a / 4 + 0.4
        kit.cyl("toit_steel", x + math.cos(ang) * r * 0.85, y + math.sin(ang) * r * 0.85, z, 0.07, 0.75, segs=5)
    kit.cyl("toit_copper", x, y, z + 0.75, r * 0.15, 1.1, segs=16, r_top=r)
    z0 = z + 1.85
    kit.cyl("toit_copper", x, y, z0, r, h, segs=16)
    for k in (0.12, 0.5, 0.88):
        kit.cyl("toit_steel", x, y, z0 + h * k, r + 0.05, 0.12, segs=16)
    kit.sphere("toit_copper", x, y, z0 + h, r, segs=16, rings=5, scale=(1.0, 1.0, 0.45))
    kit.cyl("toit_steel", x, y, z0 + h + r * 0.45, 0.12, 1.3, segs=6)
    return z0 + h + r * 0.45 + 1.3


def _hero_tanks(kit):
    """Row of brew-house fermenters on the far (screen-up) wing roof: the brewpub silhouette."""
    x0, x1, yf, yb = RW
    # brewhouse crown storey: raises the mass and lifts the tanks into the skyline
    kit.box("toit_brick", x0, yf - 0.1, RW_FLOORS[3] + 0.9, x1, yb, RW_FLOORS[3] + 3.6)
    kit.box("toit_concrete", x0 - 0.1, yf - 0.2, RW_FLOORS[3] + 3.6, x1 + 0.1, yb + 0.1, RW_FLOORS[3] + 3.8)
    for yy in (yf + 1.5, yf + 5.9, yb - 1.5):
        kit.box("toit_glass_dark", x0 - 0.03, yy - 0.9, RW_FLOORS[3] + 1.5, x0 + 0.01, yy + 0.9, RW_FLOORS[3] + 3.1)
    top = RW_FLOORS[3] + 3.8
    kit.box("toit_concrete", x0 + 0.2, yf + 0.2, top, x1 - 0.2, yb - 0.2, top + 0.12)
    cx = (x0 + x1) / 2
    ys = [yf + 1.75 + i * 3.0 for i in range(4)]
    for i, y in enumerate(ys):
        _hero_tank(kit, cx, y, top + 0.12, 1.4, 4.4 if i % 2 == 0 else 5.4)
    # steel manifold pipe and a railing along the camera-side edge
    for y in ys:
        kit.segment("toit_steel", (cx - 1.4, y, top + 0.9), (x0 + 0.5, y, top + 0.9), 0.07, 0.07)
    kit.segment("toit_steel", (x0 + 0.5, ys[0], top + 0.9), (x0 + 0.5, ys[-1], top + 0.9), 0.1, 0.1)
    # festoon lights over the tanks
    for i in range(len(ys) - 1):
        for t in range(1, 6):
            yy = ys[i] + (ys[i + 1] - ys[i]) * t / 6
            kit.sphere("toit_bulb", cx, yy, top + 9.5 - 0.3 * math.sin(math.pi * t / 6), 0.07, segs=5, rings=3)
