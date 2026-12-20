"""ARAKU Coffee flagship cafe, 968 12th Main, HAL 2nd Stage, Indiranagar.

A minimal, all-white two-storey cafe (Labwerk / JAZ Architect, 2022) on a raised granite podium: a wide
flight of warm-grey flamed granite steps up to a recessed white-framed double glass door set between two
large-radius curved glass drums under a white soffit, a full-height ground-floor glass front with warm-lit
brass-rod shelving of white ARAKU boxes and brew gear behind it, a deep cool-white fascia carrying the
near-black navy "araku / COFFEE" stand-off channel letters, a planted upper floor behind a mullioned glass
grid, and a right bay of glass with a pale grey spandrel, rattan pendants and a white exterior stair on grey
steel stringers. Round-bellied white planters of coffee plants, a tiered lace-like Terminalia, a pygmy date
palm, a strelitzia, an alocasia, a monstera, a bird's-nest fern, a snake plant in a dark stone bowl,
philodendrons, a calathea and fountain grass crowd the stepped granite cheeks. Through the doors: an aisle of
brass-and-glass shelving, a fluted display counter, a side stair with a glass balustrade and a green EXIT sign.

Sign: blender/signs/araku/logo3d.json ("araku" from the official SVG, "COFFEE" from a trace of the
official PNG). Shelf stock: signs/araku/tins_atlas.jpg (official product shots).
References: JAZ Architect / Design Pataki / Zomato photos.

Local frame: plot centre at origin, street front toward -y (12th Main), x right.
Ground z = 0 at the footpath edge; the cafe floor sits 1.2 m up on the podium.
"""

import json
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector

from kit import parts
from landmarks import _hero
from props import avenue_dressing as ad
from props import people_vehicles as pv

FOOTPRINT = (16.0, 22.0)

# ------------------------------------------------------------ layout ---
PLOT_FRONT = -FOOTPRINT[1] / 2
XL, XR = -7.4, 7.4  # building side walls
X_BAY = 3.2  # left edge of the right glass bay
YG = -5.0  # ground-floor glass line
YF = -5.28  # fascia / roof-band front face
YB = 10.4  # back wall
FFL = 1.2  # cafe floor (podium top)
GF_TOP = 4.0  # head of the ground-floor glass
FASCIA_TOP = 5.75  # fascia top = upper-floor sill (fascia : glass = 0.63, as in the photos)
FF1 = 5.1  # upper floor level
SPANDREL_TOP = 5.15  # right bay: pale grey spandrel band over the ground-floor glass
ROOF = 8.6  # roof slab underside
ROOF_TOP = 9.0
BAND_TOP = 9.5  # white roof band / parapet
X_DOOR = 0.9  # entrance centre
DOOR_HALF = 0.92  # half the double-door width (the leaves nearly fill the curved bays' mouth)
RECESS = 1.4  # radius of the curved glass drums = door set-back from the glass line
DOOR_HEAD = GF_TOP - 0.1  # a slim white head: the doors run nearly the full glazing height
RISERS = 7
RISE = FFL / RISERS
TREAD = 0.36
STAIR_X = (-1.2, 2.8)
LANDING = 1.0  # flat granite between the top step and the glass
Y_STAIR_TOP = YG - LANDING
Y_STAIR_BOTTOM = Y_STAIR_TOP - RISERS * TREAD
Y_DOOR = YG + RECESS
LEFT_JAMB, RIGHT_JAMB = X_DOOR - DOOR_HALF, X_DOOR + DOOR_HALF
TIER_Y = (Y_STAIR_TOP - 1.0, Y_STAIR_TOP - 2.0)  # front edges of the upper / lower cheek tiers
TIER_Z = (0.8, 0.4)
LEFT_BED_Y, LEFT_BED_Z = Y_STAIR_TOP - 1.55, 0.72  # front edge / top of the single left planter bed

SIGN_DIR = Path(__file__).resolve().parents[1] / "signs" / "araku"

PALETTE = {
    "white": ("#F5F6F6", 0.85),
    "frame": ("#F8F9F9", 0.4),
    "floor": ("#EDEAE4", 0.3),
    "counter": ("#F6F5F1", 0.5),
    "pot": ("#F0F0EE", 0.7),
    "brass": ("#B09560", 0.38),  # slim satin brass rods, not saturated gold
    "cushion": ("#F1ECE4", 0.8),
    "stripe": ("#D9474F", 0.7),
    "rattan": ("#B8904F", 0.85),
    "rail": ("#F6F6F4", 0.35),
    "cork": ("#B88A5A", 0.8),
    "spandrel": ("#A9B2B6", 0.18),  # blue-grey back-painted glass band
    "display_back": ("#D7C4A5", 0.82),  # warm timber tone behind the retail shelves
    "stringer": ("#8E9396", 0.45),
}


def build(kit, variant=None):
    _materials(kit)
    rng = random.Random(968)
    stock = _Stock()
    _podium(kit)
    _steps(kit)
    _handrail(kit)
    _ground_floor(kit)
    _interior(kit, rng, stock)
    _fascia(kit)
    _upper_floor(kit, rng)
    _right_bay(kit, rng, stock)
    _outside_stair(kit)
    _shell(kit)
    _roof(kit)
    _planting(kit, rng)
    stock.emit(kit)
    _street_life(kit)


# ------------------------------------------------------------ materials ---
def _materials(kit):
    ad._materials(kit)  # noqa: SLF001  (bark / leaf-card materials for the palm)
    pv.materials(kit)
    for name, (hex_col, rough) in PALETTE.items():
        kit.flat(f"araku_{name}", hex_col, rough=rough, metal=0.9 if name == "brass" else 0.0,
                 bevel=name in {"white", "counter"})
    _granite(kit, "araku_granite", "#F1F2F3")  # flamed pale blue-grey granite, speckle kept visible
    _granite(kit, "araku_granite_b", "#E4E7EA")  # per-slab tonal variation (quarry batches)
    _granite(kit, "araku_granite_c", "#F0EEEA")
    _granite(kit, "araku_granite_riser", "#C9CBCD")
    _granite(kit, "araku_granite_wall", "#B5B8BA")
    kit.flat("araku_glass", "#BFD0CE", rough=0.03, coat=0.6, alpha=0.2)  # faint green-grey float glass
    kit.flat("araku_door_glass", "#C8D6D4", rough=0.03, coat=0.6, alpha=0.16)
    kit.flat("araku_logo", "#181C26", rough=0.5)  # near-black navy (JAZ / Design Pataki photos)
    kit.flat("araku_soffit", PALETTE["white"][0], rough=0.85)
    kit.flat("araku_wall_in", "#EFE6D6", rough=0.8)  # warm white interior plaster (reads golden under 2700 K lamps)
    kit.flat("araku_marble", "#E6DCCB", rough=0.12, coat=0.3)  # polished white floor
    kit.flat("araku_ceiling_up", "#C4BFB6", rough=0.9)  # upper floor: pale exposed-concrete soffit
    kit.flat("araku_light", "#FFFFFF", rough=0.3, emission=("#FFC77E", 7.0))
    kit.flat("araku_wash", "#FFF3DE", rough=0.5, emission=("#FFC98A", 1.5))  # soft wall-wash cove
    kit.flat("araku_shelf_light", "#FFF3DE", rough=0.3, emission=("#FFC98A", 5.0))
    kit.flat("araku_pendant_glow", "#FFF6E8", rough=0.3, emission=("#FFCF8E", 9.0))
    kit.flat("araku_brass_warm", "#C8962E", rough=0.25, metal=1.0)  # saturated polished brass
    kit.flat("araku_rattan_glow", "#C99A55", rough=0.85, emission=("#FFB45E", 1.6))  # lamp light through weave
    kit.flat("araku_leaf", "#2F6530", rough=0.45, coat=0.2)
    kit.flat("araku_leaf_dark", "#1B4322", rough=0.3, coat=0.5)  # glossy coffee / ficus leaves
    kit.flat("araku_leaf_light", "#7FA255", rough=0.6)
    kit.flat("araku_leaf_fine", "#7C9C68", rough=0.6)  # grey-green, airy
    kit.flat("araku_grass_plume", "#D9D0B0", rough=0.8)
    kit.flat("araku_bamboo", "#A7A477", rough=0.55)
    kit.flat("araku_stem", "#6E6250", rough=0.8)
    kit.flat("araku_black", "#1E1E1E", rough=0.4)
    kit.flat("araku_mug", "#FAFAF7", rough=0.25, coat=0.4)
    kit.flat("araku_cctv", "#EDEDED", rough=0.3)
    kit.flat("araku_door_frame", "#E9EBEB", rough=0.35)  # slim powder-coated door frames, a shade off the glass
    kit.flat("araku_cctv_lens", "#15171A", rough=0.1, coat=0.8)
    kit.flat("araku_seam", "#D6D9DA", rough=0.9)  # hairline joints in the fascia render
    kit.flat("araku_exit", "#1FA45A", rough=0.4, emission=("#2BDB77", 3.0))
    kit.flat("araku_stone_dark", "#55575A", rough=0.7)  # dark cast-stone bowl
    kit.flat("araku_leaf_snake", "#2D4A2C", rough=0.5, coat=0.2)
    kit.flat("araku_leaf_alocasia", "#244F2B", rough=0.25, coat=0.6)
    kit.flat("araku_leaf_fern", "#5C9A3A", rough=0.4, coat=0.3)
    kit.flat("araku_bronze", "#5A4630", rough=0.35, metal=0.9)  # dark bronze pendant shades
    kit.flat("araku_rattan_gold", "#B8893F", rough=0.85, emission=("#FFAA50", 0.9))  # upstairs cane, lit through
    kit.flat("araku_rattan_dark", "#8A6530", rough=0.9, emission=("#FF9A3C", 0.3))  # cane lit from inside


def _granite(kit, name, tint):
    """Speckled blue-grey granite (signs/araku/tex, seamless 1.2 m tile), tinted per use."""
    if name in kit.MATS:
        return
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    diff = nt.nodes.new("ShaderNodeTexImage")
    diff.image = bpy.data.images.load(str(SIGN_DIR / "tex" / "granite_diffuse.jpg"), check_existing=True)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    contrast = nt.nodes.new("ShaderNodeBrightContrast")  # lift the speckle
    contrast.inputs["Contrast"].default_value = 0.35
    nt.links.new(diff.outputs["Color"], contrast.inputs["Color"])
    nt.links.new(contrast.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = kit.srgb(tint)
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeTexImage")
    rough.image = bpy.data.images.load(str(SIGN_DIR / "tex" / "granite_rough.jpg"), check_existing=True)
    rough.image.colorspace_settings.name = "Non-Color"
    nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    kit.MATS[name] = mat
    kit.TILE[name] = 1.2  # no bevel: the real slabs have sharp arrises


# ------------------------------------------------------------ geometry helpers ---
def _revolve(kit, mat, x, y, z, profile, segs=16, cap=True):
    """Lathe a (radius, height) profile around a vertical axis at local (x, y, z)."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    rings = []
    for r, h in profile:
        rings.append([bm.verts.new(m @ Vector((x + r * math.cos(k / segs * math.tau),
                                                 y + r * math.sin(k / segs * math.tau), z + h)))
                      for k in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            k2 = (k + 1) % segs
            bm.faces.new((a[k], a[k2], b[k2], b[k]))
    if cap:
        bm.faces.new(list(reversed(rings[0])))


def _bowl(kit, x, y, z, r, h, mat="araku_pot"):
    """White rounded bowl / bell planter with a rolled lip and soil."""
    prof = [(0.52 * r, 0), (0.7 * r, 0.06 * h), (0.9 * r, 0.3 * h), (1.0 * r, 0.62 * h), (0.99 * r, 0.9 * h),
            (0.96 * r, h), (0.9 * r, h), (0.88 * r, 0.93 * h)]
    _revolve(kit, mat, x, y, z, prof, segs=20)
    kit.cyl("soil", x, y, z + 0.9 * h, 0.885 * r, 0.02, segs=12)
    return z + 0.92 * h


def _dome(kit, mat, x, y, z_top, r, h, glow=True):
    """Pendant dome shade hanging with its crown at z_top; glowing diffuser underneath."""
    prof = [(r, -h), (0.97 * r, -0.8 * h), (0.85 * r, -0.45 * h), (0.6 * r, -0.15 * h), (0.25 * r, 0.0), (0.0, 0.02)]
    _revolve(kit, mat, x, y, z_top, prof, segs=16, cap=False)
    if glow:
        kit.cyl("araku_pendant_glow", x, y, z_top - h * 0.9, r * 0.8, 0.01, segs=14)


def _arc(cx, cy, r, a0, a1, n=12):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def _recess_curves(n=28):
    """Plan of the entrance: left quarter-round from the glass line to the left jamb, right one back out."""
    left = _arc(LEFT_JAMB - RECESS, Y_DOOR, RECESS, -math.pi / 2, 0.0, n)
    right = _arc(RIGHT_JAMB + RECESS, Y_DOOR, RECESS, math.pi, 3 * math.pi / 2, n)
    return left, right


def _sheet(kit, mat, curve, z0, z1):
    """One continuous open sheet following a plan polyline (curved glass: no internal caps, smooth shaded)."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    lo = [bm.verts.new(m @ Vector((x, y, z0))) for x, y in curve]
    hi = [bm.verts.new(m @ Vector((x, y, z1))) for x, y in curve]
    for i in range(len(curve) - 1):
        bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))


def _quad(kit, mat, a, b, c, d):
    bm = kit.bm_for(mat)
    m = kit.xf()
    bm.faces.new([bm.verts.new(m @ Vector(p)) for p in (a, b, c, d)])


# --------------------------------------------------------------- podium ---
def _podium(kit):
    box = kit.box
    box("pavers", -FOOTPRINT[0] / 2, PLOT_FRONT, 0.0, FOOTPRINT[0] / 2, Y_STAIR_BOTTOM, 0.04)
    box("araku_granite_wall", XL, Y_STAIR_TOP, 0.0, XR, YB, FFL - 0.04)
    for x0, x1 in ((XL, STAIR_X[0]), (STAIR_X[0], STAIR_X[1]), (STAIR_X[1], XR)):  # landing slabs
        box("araku_granite", x0 + 0.003, Y_STAIR_TOP - 0.02, FFL - 0.04, x1 - 0.003, YG + 0.05, FFL)
    # right cheek: chunky stepped granite tiers (flamed caps proud of darker faces) for the pot cluster
    x0, x1 = STAIR_X[1], XR
    for (y_front, z_top), y_back in zip(zip(TIER_Y, TIER_Z), (Y_STAIR_TOP, TIER_Y[0])):
        box("araku_granite_riser", x0, y_front, 0.0, x1, y_back, z_top - 0.06)
        box("araku_granite", x0, y_front - 0.03, z_top - 0.06, x1, y_back, z_top)
    # left (JAZ photo): not a mirror of the right. A sloping granite cheek wall runs up beside the flight
    # under the rail, and behind it one raised granite planter bed carries the pots; the fountain-grass
    # bowl stands on the pavement at its foot
    xl0, xl1 = STAIR_X[0] - 0.32, STAIR_X[0]
    prof = [(Y_STAIR_BOTTOM - 0.05, 0.0), (Y_STAIR_TOP, 0.0), (Y_STAIR_TOP, FFL + 0.12),
            (Y_STAIR_BOTTOM - 0.05, RISE + 0.12)]
    _cheek(kit, xl0, xl1, prof)
    box("araku_granite_wall", XL, LEFT_BED_Y, 0.0, xl0, Y_STAIR_TOP, LEFT_BED_Z - 0.06)
    box("araku_granite", XL, LEFT_BED_Y - 0.03, LEFT_BED_Z - 0.06, xl0, Y_STAIR_TOP, LEFT_BED_Z)


def _cheek(kit, x0, x1, prof):
    """Granite wall with a sloped top: a (y, z) side profile extruded across x0..x1, capped in flamed stone."""
    bm = kit.bm_for("araku_granite_wall")
    m = kit.xf()
    a = [bm.verts.new(m @ Vector((x0, y, z))) for y, z in prof]
    b = [bm.verts.new(m @ Vector((x1, y, z))) for y, z in prof]
    bm.faces.new(list(reversed(a)))
    bm.faces.new(b)
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    (y0, z0), (y1, z1) = prof[3], prof[2]
    t = 0.035
    _quad(kit, "araku_granite", (x0 - 0.01, y0 - 0.02, z0 + t), (x1 + 0.01, y0 - 0.02, z0 + t),
          (x1 + 0.01, y1, z1 + t), (x0 - 0.01, y1, z1 + t))


SLAB_MATS = ("araku_granite", "araku_granite_b", "araku_granite", "araku_granite_c", "araku_granite_b")


def _steps(kit):
    """Seven deep flamed-granite treads: each one long monolithic slab (no mid-joints), darker risers set
    back a finger's width, a small chamfer on the nosing. The bottom one runs on in front of the right-hand
    tiers, as in the photo."""
    x0, x1 = STAIR_X
    for k in range(RISERS):
        y0 = Y_STAIR_BOTTOM + k * TREAD
        z1 = (k + 1) * RISE
        kx1 = x1 + (1.2 if k == 0 else 0.0)
        kit.box("araku_granite_riser", x0, y0 + 0.012, 0.0, kx1, Y_STAIR_TOP, z1 - 0.03)  # riser, set back
        mat = SLAB_MATS[k % len(SLAB_MATS)]
        kit.box(mat, x0 + 0.0015, y0 + 0.004, z1 - 0.03, kx1 - 0.0015, y0 + TREAD - 0.001, z1)
        # worn chamfered nosing: a 45-degree strip along the front arris
        _quad(kit, mat, (x0 + 0.0015, y0 - 0.006, z1 - 0.03), (kx1 - 0.0015, y0 - 0.006, z1 - 0.03),
              (kx1 - 0.0015, y0 + 0.004, z1), (x0 + 0.0015, y0 + 0.004, z1))


def _handrail(kit):
    """Slender white tube rail down the left of the flight: sparse balusters, a newel at the top that
    returns along the landing, and a drop to the ground at the foot."""
    x = STAIR_X[0] + 0.12
    h = 0.95
    y_top, y_bot = Y_STAIR_TOP + 0.55, Y_STAIR_BOTTOM + 0.2

    def floor_z(y):
        if y >= Y_STAIR_TOP:
            return FFL
        k = int((y - Y_STAIR_BOTTOM) / TREAD)
        return min(RISERS, k + 1) * RISE

    def rail_z(y):
        if y >= Y_STAIR_TOP:
            return FFL + h
        return RISE + h + (FFL - RISE) * (y - y_bot) / (Y_STAIR_TOP - y_bot)

    top = [(x, y_top, FFL + h), (x, Y_STAIR_TOP, FFL + h), (x, y_bot, RISE + h), (x, y_bot - 0.3, RISE + h - 0.04),
           (x, y_bot - 0.3, 0.04)]
    ad.tube(kit, "araku_rail", top, [0.016] * len(top), sides=8)
    n = 9  # a few widely spaced slim uprights (about 0.37 m apart), each on a small base plate
    for i in range(n + 1):
        y = y_top - (y_top - y_bot) * i / n
        kit.segment("araku_rail", (x, y, floor_z(y)), (x, y, rail_z(y)), 0.011, 0.011)
        kit.box("araku_rail", x - 0.045, y - 0.045, floor_z(y), x + 0.045, y + 0.045, floor_z(y) + 0.008)


# --------------------------------------------------------- ground floor ---
def _glass_run(kit, x0, x1, y, z0, z1, pitch=1.55, mat="araku_glass", post=0.035):
    """Straight glass front with slim white mullions, sill and head."""
    kit.box(mat, x0, y - 0.01, z0, x1, y + 0.01, z1)
    n = max(1, round((x1 - x0) / pitch))
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        kit.box("araku_frame", x - post, y - 0.05, z0, x + post, y + 0.05, z1)
    kit.box("araku_frame", x0, y - 0.05, z0, x1, y + 0.05, z0 + 0.05)
    kit.box("araku_frame", x0, y - 0.05, z1 - 0.06, x1, y + 0.05, z1)


def _ground_floor(kit):
    z0, z1 = FFL, GF_TOP
    left, right = _recess_curves()
    _glass_run(kit, XL + 0.1, left[0][0], YG, z0, z1, pitch=1.6)
    _glass_run(kit, right[-1][0], X_BAY, YG, z0, z1, pitch=2.0)
    # two large-radius curved glass drums turning in to the recessed doors: one bent pane each, white
    # posts at the joints, a curved white sill and head
    for curve in (left, right):
        _sheet(kit, "araku_glass", curve, z0 + 0.05, z1 - 0.08)
        kit.band("araku_frame", curve, 0.07, z0, z0 + 0.05)
        kit.band("araku_frame", curve, 0.07, z1 - 0.1, z1)
        for px, py in (curve[0], curve[len(curve) // 2], curve[-1]):
            kit.cyl("araku_frame", px, py, z0, 0.04 if (px, py) != curve[len(curve) // 2] else 0.018, z1 - z0,
                    segs=10)
    # the soffit follows the curves: its plan is the fascia front minus the recess (CCW)
    plan = [(left[0][0] - 0.05, YF), (right[-1][0] + 0.05, YF), *reversed(right), *reversed(left)]
    kit.extrude_polygon("araku_soffit", plan, z1, z1 + 0.3)
    for x in (X_DOOR - 0.5, X_DOOR + 0.5):  # soffit downlights
        kit.cyl("araku_light", x, Y_DOOR - 0.6, z1 - 0.01, 0.05, 0.012, segs=10)
    # a white dome CCTV camera on a square base, under the soffit at the middle of the right drum
    cx, cy = right[len(right) // 2]
    cx, cy = cx + 0.2, cy - 0.25
    kit.box("araku_cctv", cx - 0.08, cy - 0.08, z1 - 0.03, cx + 0.08, cy + 0.08, z1 + 0.001)
    kit.sphere("araku_cctv", cx, cy, z1 - 0.03, 0.065, segs=12, rings=6, scale=(1, 1, 0.8))
    kit.sphere("araku_cctv_lens", cx, cy - 0.02, z1 - 0.07, 0.03, segs=8, rings=4)
    # doors: two full-height glass leaves in slim white frames, long vertical brass pulls; white header
    kit.box("araku_white", LEFT_JAMB, Y_DOOR - 0.06, DOOR_HEAD, RIGHT_JAMB, Y_DOOR + 0.1, z1 + 0.05)
    kit.box("araku_door_glass", LEFT_JAMB, Y_DOOR - 0.01, FFL, RIGHT_JAMB, Y_DOOR + 0.01, DOOR_HEAD)
    for x, w in ((LEFT_JAMB + 0.05, 0.05), (X_DOOR - 0.04, 0.035), (X_DOOR + 0.04, 0.035), (RIGHT_JAMB - 0.05, 0.05)):
        kit.box("araku_door_frame", x - w, Y_DOOR - 0.05, FFL, x + w, Y_DOOR + 0.05, DOOR_HEAD)  # slim stiles
    for z, t in ((FFL, 0.1), (DOOR_HEAD - 0.09, 0.09)):
        kit.box("araku_door_frame", LEFT_JAMB, Y_DOOR - 0.05, z, RIGHT_JAMB, Y_DOOR + 0.05, z + t)
    for x in (X_DOOR - 0.14, X_DOOR + 0.14):  # long vertical round brass bar pulls, 1.7 m
        kit.cyl("araku_brass_warm", x, Y_DOOR - 0.12, FFL + 0.4, 0.019, 1.7, segs=10)
        for zz in (FFL + 0.5, FFL + 1.98):
            kit.segment("araku_brass_warm", (x, Y_DOOR - 0.12, zz), (x, Y_DOOR - 0.03, zz), 0.016, 0.016)
    kit.box("araku_stringer", LEFT_JAMB + 0.15, Y_DOOR - 1.1, FFL, RIGHT_JAMB - 0.15, Y_DOOR - 0.35, FFL + 0.012)  # mat
    # a stainless bollard post just outside the left drum
    kit.cyl("steel", LEFT_JAMB - 0.55, YG - 0.3, FFL, 0.04, 0.78, segs=14)
    kit.sphere("steel", LEFT_JAMB - 0.55, YG - 0.3, FFL + 0.78, 0.04, segs=12, rings=6)


# ------------------------------------------------------------- stock ---
class _Stock:
    """White ARAKU gift boxes textured from the official product atlas, as one UV'd mesh."""

    def __init__(self):
        self.verts, self.faces, self.uvs = [], [], []
        self.uv = json.loads((SIGN_DIR / "tins_atlas.json").read_text())
        self.rng = random.Random(12)

    def _quad(self, a, b, c, d, uv):
        u0, v0, u1, v1 = uv
        i = len(self.verts)
        self.verts += [a, b, c, d]
        self.faces.append((i, i + 1, i + 2, i + 3))
        self.uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def box(self, x, y, z, w, d, h):
        # crops of the white gift box face (atlas px / 1440 x 720): mostly the quiet wordmark corner, now and
        # then the leaf motif; the pink studio backdrop at the box's edges is never sampled
        if self.rng.random() < 0.7:
            dx = self.rng.uniform(-0.01, 0.01)
            uv = (0.699 + dx, 0.563, 0.836 + dx, 0.703)
        else:
            dx = self.rng.uniform(0.0, 0.03)
            uv = (0.708 + dx, 0.569, 0.838 + dx, 0.84)
        white = (0.694, 0.886, 0.697, 0.889)  # a plain white patch of the box face
        x0, x1, y0, y1 = x - w / 2, x + w / 2, y - d / 2, y + d / 2
        self._quad((x0, y0, z), (x1, y0, z), (x1, y0, z + h), (x0, y0, z + h), uv)  # front (-y)
        self._quad((x1, y1, z), (x0, y1, z), (x0, y1, z + h), (x1, y1, z + h), white)
        self._quad((x1, y0, z), (x1, y1, z), (x1, y1, z + h), (x1, y0, z + h), white)
        self._quad((x0, y1, z), (x0, y0, z), (x0, y0, z + h), (x0, y1, z + h), white)
        self._quad((x0, y0, z + h), (x1, y0, z + h), (x1, y1, z + h), (x0, y1, z + h), white)

    def emit(self, kit):
        if not self.faces:
            return
        mat = kit.image_material(SIGN_DIR / "tins_atlas.jpg", rough=0.45, coat=0.1, name="araku_tins")
        kit.mesh_object("araku_stock", self.verts, self.faces, mat, uvs=self.uvs)


def _shelf_stock(kit, rng, stock, x0, x1, y, z):
    """One shelf's worth: white ARAKU boxes, white tins, glass carafes and pour-overs, black kettles, mugs."""
    x = x0 + 0.05
    while x < x1 - 0.14:
        pick = rng.random()
        if pick < 0.4:
            size = rng.uniform(0.16, 0.22)
            stock.box(x + size / 2, y, z, size, size * 0.9, size * rng.uniform(0.8, 1.0))
            x += size
        elif pick < 0.52:
            for _ in range(2):
                kit.cyl("araku_mug", x + 0.05, y, z, 0.048, 0.13, segs=12)  # white tin with a cork lid
                kit.cyl("araku_cork", x + 0.05, y, z + 0.13, 0.05, 0.02, segs=12)
                x += 0.11
        elif pick < 0.7:
            kit.cyl("araku_glass", x + 0.07, y, z, 0.07, 0.16, segs=12, r_top=0.04)  # glass server / carafe
            kit.cyl("araku_glass", x + 0.07, y, z + 0.16, 0.06, 0.07, segs=12, r_top=0.03)  # dripper
            x += 0.16
        elif pick < 0.82:
            kit.cyl("araku_black", x + 0.07, y, z, 0.07, 0.13, segs=12, r_top=0.05)  # gooseneck kettle
            kit.segment("araku_black", (x + 0.12, y, z + 0.04), (x + 0.22, y, z + 0.17), 0.012, 0.012)
            x += 0.22
        else:
            for _ in range(2):
                kit.cyl("araku_mug", x + 0.04, y, z, 0.04, 0.09, segs=10)
                x += 0.1
        x += rng.uniform(0.04, 0.1)


def _shelving(kit, rng, stock, x0, x1, y, z, levels=5, depth=0.36, top=None, lamp=None):
    """Thin brass rod frame with glass shelves lit from the front rail, stocked with ARAKU boxes and brew gear;
    `lamp` = x of an upright carrying a brass wall-arm lamp."""
    top = top or GF_TOP - 0.1
    bays = max(1, round((x1 - x0) / 0.9))
    for i in range(bays + 1):
        x = x0 + (x1 - x0) * i / bays
        for dy in (-depth / 2, depth / 2):
            kit.cyl("araku_brass", x, y + dy, z, 0.011, top - z, segs=6)
    for i in range(levels):
        zs = z + 0.45 + i * (top - z - 0.6) / max(1, levels - 1)
        kit.box("araku_glass", x0, y - depth / 2, zs - 0.012, x1, y + depth / 2, zs)  # glass shelf
        for yy in (y - depth / 2, y + depth / 2):  # thin brass edge rails
            kit.box("araku_brass", x0, yy - 0.008, zs - 0.03, x1, yy + 0.008, zs - 0.012)
        kit.box("araku_shelf_light", x0 + 0.02, y - depth / 2 + 0.01, zs - 0.035, x1 - 0.02, y - depth / 2 + 0.03,
                zs - 0.028)  # LED strip under the front rail
        _shelf_stock(kit, rng, stock, x0, x1, y - 0.03, zs)
    if lamp:  # a brass gooseneck wall-arm lamp off the end upright, over the second shelf from the top
        zl = top - 0.55
        p0 = (lamp, y - depth / 2, zl)
        p1 = (lamp + (0.28 if lamp < x1 else -0.28), y - depth / 2 - 0.25, zl + 0.2)
        kit.segment("araku_brass_warm", p0, p1, 0.014, 0.014)
        _dome(kit, "araku_brass_warm", p1[0], p1[1], p1[2], 0.08, 0.12)


# ------------------------------------------------------------- interior ---
def _interior(kit, rng, stock):
    box = kit.box
    fx0, fx1 = XL + 0.25, XR - 0.25
    box("araku_marble", fx0, YG + 0.05, FFL, fx1, YB - 0.25, FFL + 0.02)
    ceil = GF_TOP - 0.1
    box("araku_wall_in", fx0, YG + 0.05, ceil, fx1, YB - 0.25, FF1)
    # a regular grid of small warm downlights across the whole ceiling (as in the photos)
    for i in range(12):
        for j in range(6):
            x, y = -6.55 + i * 1.19, YG + 0.9 + j * 1.25
            kit.cyl("araku_light", x, y, ceil - 0.012, 0.055, 0.012, segs=8)
    # the curved, fluted white Modbar counter (stadium plan) on a grey terrazzo inlay
    cx0, cx1, cy, cr = -4.7, -1.8, -0.5, 0.55
    plan = _arc(cx1, cy, cr, -math.pi / 2, math.pi / 2, 8) + _arc(cx0, cy, cr, math.pi / 2, 3 * math.pi / 2, 8)
    kit.extrude_polygon("araku_counter", plan, FFL, FFL + 1.02)
    kit.extrude_polygon("araku_white", plan, FFL + 1.02, FFL + 1.06)
    big = _arc(cx1, cy, cr + 0.9, -math.pi / 2, math.pi / 2, 8) + _arc(cx0, cy, cr + 0.9, math.pi / 2, 3 * math.pi / 2, 8)
    kit.extrude_polygon("araku_granite_riser", big, FFL + 0.02, FFL + 0.025)
    for x in (-4.2, -3.5, -2.8):  # Modbar taps
        kit.cyl("steel", x, cy + 0.2, FFL + 1.06, 0.045, 0.35, segs=8)
        kit.segment("steel", (x, cy + 0.2, FFL + 1.4), (x, cy - 0.05, FFL + 1.4), 0.03, 0.03)
    kit.box("araku_black", -2.2, cy + 0.05, FFL + 1.06, -1.9, cy + 0.35, FFL + 1.5)  # grinder
    kit.box("steel", -4.6, cy + 0.2, FFL + 1.06, -4.1, cy + 0.5, FFL + 1.45)  # espresso machine body
    # small ribbed metal domes on long black drops over the counter
    for x in (-4.4, -3.4, -2.4):
        _ribbed_dome(kit, x, cy, FFL + 2.15, 0.15, 0.13, cord=ceil - FFL - 2.15)
    # along the glass: small white enamel saucer shades on long black cords, a bare bright bulb under each
    for x in (-6.4, -4.8, -3.2, -1.9):
        kit.segment("araku_black", (x, YG + 1.0, ceil), (x, YG + 1.0, FFL + 2.2), 0.006, 0.006)
        _revolve(kit, "araku_mug", x, YG + 1.0, FFL + 2.2, [(0.2, -0.05), (0.17, -0.035), (0.06, 0.0), (0.0, 0.01)],
                 segs=16, cap=False)
        kit.sphere("araku_pendant_glow", x, YG + 1.0, FFL + 2.13, 0.045, segs=10, rings=5)
    # deeper in: woven bamboo drum lamps over the tables
    for x, y in ((-5.6, 1.6), (-3.9, 2.2)):
        kit.segment("araku_black", (x, y, ceil), (x, y, FFL + 2.35), 0.006, 0.006)
        kit.cyl("araku_rattan_glow", x, y, FFL + 2.0, 0.2, 0.35, segs=14, r_top=0.16)
        kit.cyl("araku_pendant_glow", x, y, FFL + 2.0, 0.15, 0.01, segs=12)
    for x, y in ((-6.3, -3.9), (-6.3, -2.3), (-4.9, -3.9), (-2.3, -3.8)):
        _table(kit, rng, x, y, FFL)
    # the aisle seen through the doors (JAZ photo): the white stair with a glass balustrade climbing to the
    # left behind the bar, a long fluted white display counter down the left of the aisle, bay after bay of
    # stocked brass-and-glass shelving with wall-arm lamps down the right, a green EXIT sign on the back wall
    _side_stair(kit, 0.35, -3.3, 0.95, 1.95, FFL, ceil)
    _fluted_counter(kit, rng, stock, -0.55, 0.25, 2.4, 5.6, FFL)
    for k, y in enumerate((Y_DOOR + 0.5, Y_DOOR + 2.1, Y_DOOR + 3.7, Y_DOOR + 5.3, Y_DOOR + 6.9)):
        _shelving(kit, rng, stock, 1.95, 3.1, y, FFL, levels=5 if k < 2 else 4, lamp=1.95 if k % 2 == 0 else None)
    kit.box("araku_light", 1.05, Y_DOOR + 0.3, ceil - 0.02, 1.2, 7.3, ceil)  # linear slot light down the aisle
    for y in (Y_DOOR + 1.6, 1.4, 4.4):  # opal globe pendants down the aisle
        kit.segment("araku_black", (1.1, y, ceil), (1.1, y, FFL + 2.35), 0.006, 0.006)
        kit.sphere("araku_pendant_glow", 1.1, y, FFL + 2.2, 0.15, segs=12, rings=7)
    _ribbed_dome(kit, 1.1, -0.1, FFL + 2.3, 0.14, 0.12, cord=ceil - FFL - 2.3)
    for x, y in ((0.5, 2.0), (1.7, 3.4), (0.4, 5.0), (1.75, 6.2)):  # trailing pothos from the ceiling
        _trailing(kit, rng, x, y, ceil, rng.uniform(0.9, 1.5))
    kit.box("araku_exit", 0.7, 7.44, 3.25, 1.2, 7.5, 3.42)  # EXIT sign over the back door
    kit.box("araku_frame", 0.35, 7.46, FFL, 1.55, 7.5, FFL + 2.2)  # back door
    box("araku_wall_in", fx0, 7.5, FFL, fx1, 7.7, ceil)
    box("araku_wash", fx0 + 0.2, 7.4, ceil - 0.08, fx1 - 0.2, 7.5, ceil - 0.02)
    box("araku_wall_in", fx0, YG + 0.05, FFL, fx0 + 0.02, 7.5, ceil)  # side walls (warm, not void white)
    box("araku_wall_in", fx1 - 0.02, YG + 0.05, FFL, fx1, 7.5, ceil)
    # a round fluted white retail counter by the right drum
    _revolve(kit, "araku_counter", 3.9, -2.6, FFL, [(0.55, 0.0), (0.55, 1.0), (0.58, 1.0), (0.58, 1.05), (0.0, 1.05)],
             segs=20)


def _table(kit, rng, x, y, z):
    kit.cyl("araku_counter", x, y, z + 0.72, 0.38, 0.04, segs=16)
    kit.cyl("araku_brass", x, y, z, 0.03, 0.72, segs=6)
    for a in (0.3, 0.3 + math.pi):
        cx, cy = x + math.cos(a) * 0.55, y + math.sin(a) * 0.55
        kit.box("araku_cushion", cx - 0.2, cy - 0.2, z + 0.43, cx + 0.2, cy + 0.2, z + 0.48)
        kit.box("araku_cushion", cx - 0.2, cy + 0.14, z + 0.48, cx + 0.2, cy + 0.2, z + 0.85)
        for dx, dy in ((-0.16, -0.16), (0.16, -0.16), (-0.16, 0.16), (0.16, 0.16)):
            kit.segment("araku_brass", (cx + dx, cy + dy, z), (cx + dx, cy + dy, z + 0.43), 0.02, 0.02)
    if rng.random() < 0.7:
        kit.cyl("araku_mug", x + 0.1, y, z + 0.76, 0.045, 0.08, segs=8)


def _side_stair(kit, x_foot, x_head, y0, y1, z0, z1):
    """White stair climbing sideways (from x_foot toward x_head) between y0 (front) and y1: white treads,
    a folded white saw-tooth stringer on the front face, a frameless glass balustrade on it capped by a slim
    brass handrail (seen through the left curved glass above the bar)."""
    n = max(4, round((z1 - z0) / 0.18))
    rise = (z1 - z0) / n
    run = (x_foot - x_head) / n
    sgn = -1 if run > 0 else 1
    run = abs(run)
    for i in range(n):
        xa = x_foot + sgn * i * run
        xb = xa + sgn * (run + 0.02)
        zt = z0 + (i + 1) * rise
        kit.box("araku_white", min(xa, xb), y0, zt - 0.05, max(xa, xb), y1, zt)
        kit.box("araku_white", min(xa, xa + sgn * 0.03), y0 + 0.02, zt - rise, max(xa, xa + sgn * 0.03), y1,
                zt - 0.05)
    # saw-tooth stringer: one polygon in the front plane
    bm = kit.bm_for("araku_white")
    m = kit.xf()
    pts = [(x_foot, z0)]
    for i in range(n):
        xa = x_foot + sgn * i * run
        pts += [(xa, z0 + (i + 1) * rise), (xa + sgn * run, z0 + (i + 1) * rise)]
    pts += [(x_head, z1 - 0.35), (x_foot + sgn * 0.35, z0)]
    if sgn > 0:
        pts.reverse()
    bm.faces.new([bm.verts.new(m @ Vector((x, y0 - 0.02, z))) for x, z in pts])
    # frameless glass balustrade and brass cap rail following the pitch
    h = 0.95
    _quad(kit, "araku_glass", (x_foot, y0 - 0.04, z0 + rise), (x_head, y0 - 0.04, z1),
          (x_head, y0 - 0.04, z1 + h), (x_foot, y0 - 0.04, z0 + rise + h))
    kit.segment("araku_brass_warm", (x_foot, y0 - 0.04, z0 + rise + h), (x_head, y0 - 0.04, z1 + h), 0.03, 0.03)


def _fluted_counter(kit, rng, stock, x0, x1, y0, y1, z):
    """Long white display counter with a vertically fluted face toward the aisle (+x) and the door (-y),
    a thin brass kick, and a few boxes, carafes and a kettle on top."""
    h = 0.95
    kit.box("araku_counter", x0, y0, z + 0.06, x1 - 0.03, y1, z + h)
    kit.box("araku_white", x0 - 0.02, y0 - 0.02, z + h, x1 + 0.02, y1 + 0.02, z + h + 0.04)
    kit.box("araku_brass", x0, y0 + 0.02, z, x1 - 0.05, y1 - 0.02, z + 0.06)
    y = y0 + 0.03
    while y < y1 - 0.03:  # half-round flutes on the aisle face
        kit.cyl("araku_counter", x1 - 0.03, y, z + 0.06, 0.022, h - 0.06, segs=6)
        y += 0.055
    x = x0 + 0.05
    while x < x1 - 0.03:
        kit.cyl("araku_counter", x, y0 + 0.02, z + 0.06, 0.022, h - 0.06, segs=6)
        x += 0.055
    yy = y0 + 0.3
    while yy < y1 - 0.3:
        stock.box((x0 + x1) / 2, yy, z + h + 0.04, 0.2, 0.2, 0.2 * rng.uniform(0.7, 1.0))
        yy += rng.uniform(0.35, 0.6)
    kit.cyl("araku_glass", (x0 + x1) / 2, y1 - 0.25, z + h + 0.04, 0.08, 0.2, segs=12, r_top=0.045)
    kit.cyl("araku_black", (x0 + x1) / 2, y0 + 0.15, z + h + 0.04, 0.07, 0.13, segs=12, r_top=0.05)


def _trailing(kit, rng, x, y, z_top, length):
    """Trailing pothos hanging from a ceiling hook: a small white pot and a few leafy vines."""
    m = kit.xf()
    kit.segment("araku_black", (x, y, z_top), (x, y, z_top - 0.3), 0.005, 0.005)
    kit.cyl("araku_pot", x, y, z_top - 0.48, 0.1, 0.18, segs=10, r_top=0.12)
    for v in range(4):
        a = v / 4 * math.tau + rng.uniform(-0.4, 0.4)
        base = Vector((x + 0.09 * math.cos(a), y + 0.09 * math.sin(a), z_top - 0.3))
        ln = length * rng.uniform(0.6, 1.0)
        for k in range(9):
            p = base + Vector((0.04 * math.cos(a + k), 0.04 * math.sin(a + k), -ln * k / 9))
            d = Vector((math.cos(a + k * 1.7), math.sin(a + k * 1.7), -0.4))
            _leaf(kit.bm_for("araku_leaf_fern" if k % 3 else "araku_leaf"), m, p, d, 0.09, 0.06, 0.02)


def _ribbed_dome(kit, x, y, z_top, r, h, cord):
    """Small ribbed metal dome pendant (dark bronze, 24 shallow vertical flutes) on a long black cord, a warm
    bulb just visible under the rim."""
    bm = kit.bm_for("araku_bronze")
    m = kit.xf()
    segs, prof = 24, [(0.18, 0.02), (0.35, 0.0), (0.62, -0.25), (0.86, -0.6), (0.98, -0.9), (1.0, -1.0)]
    rings = []
    for rr, hh in prof:
        ring = []
        for k in range(segs):
            a = k / segs * math.tau
            rk = r * rr * (1.0 if k % 2 else 0.94)  # alternating flutes
            ring.append(bm.verts.new(m @ Vector((x + rk * math.cos(a), y + rk * math.sin(a), z_top + hh * h))))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            k2 = (k + 1) % segs
            bm.faces.new((a[k], a[k2], b[k2], b[k]))
    kit.segment("araku_black", (x, y, z_top + cord), (x, y, z_top), 0.005, 0.005)
    kit.sphere("araku_pendant_glow", x, y, z_top - h * 0.8, 0.05, segs=8, rings=4)


def _woven_bell(kit, x, y, z_top, r, h, cord=0.9, mat="araku_rattan_glow"):
    """Woven cane / rattan bell pendant hanging with its crown at z_top: a ribbed lathe (bands of weave
    alternately proud and sunk, lit through) with a bright lamp inside."""
    prof = [(0.12 * r, 0.0)]
    rings = 9
    for k in range(1, rings + 1):
        t = k / rings
        rr = r * (0.25 + 0.75 * math.sin(t * math.pi / 2) ** 0.8) * (1.0 if k % 2 else 0.93)
        prof.append((rr, -h * t))
    _revolve(kit, mat, x, y, z_top, [(a, b) for a, b in prof], segs=18, cap=False)
    kit.segment("araku_black", (x, y, z_top + cord), (x, y, z_top), 0.006, 0.006)
    kit.sphere("araku_pendant_glow", x, y, z_top - h * 0.65, 0.07, segs=8, rings=4)


# ---------------------------------------------------------------- fascia ---
def _fascia(kit):
    kit.box("araku_soffit", XL, YF, GF_TOP + 0.3, X_BAY, YG + 0.4, FASCIA_TOP - 0.04)
    # a crisp, slightly proud white coping at the top of the fascia
    kit.box("araku_white", XL, YF - 0.03, FASCIA_TOP - 0.06, X_BAY, YG + 0.45, FASCIA_TOP)
    for x in (XL + 2.4, XL + 4.8, X_DOOR + 1.75):  # faint vertical joints between the render panels
        kit.box("araku_seam", x - 0.004, YF - 0.002, GF_TOP + 0.3, x + 0.004, YF + 0.01, FASCIA_TOP - 0.06)
    # the band under the fascia and the soffit are one flush white (no bevel), so no seam shows
    kit.box("araku_soffit", XL, YF, GF_TOP, left_edge(), YG + 0.1, GF_TOP + 0.3)
    kit.box("araku_soffit", right_edge(), YF, GF_TOP, X_BAY, YG + 0.1, GF_TOP + 0.3)
    data = json.loads(kit.sign("logo3d.json", "araku").read_text())
    width = 2.7
    lx = X_DOOR - width / 2
    lz = GF_TOP + 0.52  # COFFEE sits above the soffit; the wordmark remains inside the fascia
    with kit.at(lx, YF - 0.014, z=lz, scale=width):  # letters stood ~1.4 cm off the fascia on hidden pins
        for key in ("word", "coffee", "tm"):
            if key in data:
                part = data[key]
                kit.mesh_object(f"araku_logo_{key}", _thin_letters(part["verts"], key), part["faces"], "araku_logo")


LETTER_DEPTH = 0.8  # of the 3 cm the logo mesh is extruded: ~2.4 cm fabricated letters
TM_SCALE = 0.75  # the storefront TM is a small but crisp superscript


def _thin_letters(verts, key):
    """Flatten the extrusion to thin stand-off letters, and shrink the TM about its top-left corner."""
    out = []
    tm_x = min(v[0] for v in verts)
    tm_z = max(v[2] for v in verts)
    for x, y, z in verts:
        if key == "tm":
            x, z = tm_x + (x - tm_x) * TM_SCALE, tm_z + (z - tm_z) * TM_SCALE
        out.append((x, y * LETTER_DEPTH, z))
    return out


def left_edge():
    return _recess_curves()[0][0][0] - 0.05


def right_edge():
    return _recess_curves()[1][-1][0] + 0.05


# ----------------------------------------------------------- upper floor ---
def _upper_floor(kit, rng):
    """Glazed upper floor above the fascia: a mullioned glass grid, a sill planter of bamboo stakes and leggy
    plants behind it, a red-and-white striped parasol, rattan pendants."""
    y = YG + 0.25
    _glass_run(kit, XL + 0.1, X_BAY, y, FASCIA_TOP, ROOF, pitch=2.1, post=0.03)
    kit.box("araku_frame", XL + 0.1, y - 0.05, FASCIA_TOP + 2.0, X_BAY, y + 0.05, FASCIA_TOP + 2.05)  # transom
    kit.box("araku_pot", XL + 0.3, y + 0.1, FF1, X_BAY - 0.2, y + 0.75, FASCIA_TOP + 0.2)
    kit.box("soil", XL + 0.35, y + 0.15, FASCIA_TOP + 0.17, X_BAY - 0.25, y + 0.7, FASCIA_TOP + 0.21)
    x = XL + 0.6
    while x < X_BAY - 0.4:
        _bamboo(kit, rng, x, y + 0.42, FASCIA_TOP + 0.2, rng.uniform(1.1, 1.9))
        x += rng.uniform(0.35, 0.7)
    for x in (XL + 1.4, -2.9, 2.2):
        _paddle_plant(kit, rng, x, y + 0.45, FASCIA_TOP + 0.2, rng.uniform(0.9, 1.2), n=7)
    # striped parasol just behind the sill (seen over the planter in the Design Pataki photo)
    px, py, pz, pr = -0.9, y + 1.9, FASCIA_TOP + 1.55, 1.2
    m = kit.xf()
    for i in range(16):
        a0, a1 = i / 16 * math.tau, (i + 1) / 16 * math.tau
        bm = kit.bm_for("araku_stripe" if i % 2 == 0 else "araku_cushion")
        pts = [(px, py, pz + 0.3), (px + pr * math.cos(a0), py + pr * math.sin(a0), pz),
               (px + pr * math.cos(a1), py + pr * math.sin(a1), pz)]
        bm.faces.new([bm.verts.new(m @ Vector(p)) for p in pts])
    kit.cyl("araku_frame", px, py, FF1, 0.025, pz + 0.3 - FF1, segs=6)
    kit.box("araku_cushion", -6.6, y + 1.3, FF1, -2.8, y + 1.9, FF1 + 0.45)
    for x in (-5.6, -3.2, 1.4):
        _woven_bell(kit, x, y + 2.4, ROOF - 0.7, 0.3, 0.38, cord=0.65, mat="araku_rattan_gold")
    kit.box("araku_floor", XL + 0.2, y + 0.05, FF1 - 0.02, X_BAY, YB - 0.25, FF1)
    kit.box("araku_ceiling_up", XL + 0.2, y, ROOF - 0.05, X_BAY, YB - 0.25, ROOF)
    kit.box("araku_ceiling_up", XL + 0.3, 6.0, FF1, X_BAY, 6.2, ROOF - 0.05)


def _bamboo(kit, rng, x, y, z, h):
    top = Vector((x + rng.uniform(-0.1, 0.1), y + rng.uniform(-0.08, 0.08), z + h))
    kit.segment("araku_bamboo", (x, y, z), tuple(top), 0.02, 0.02)
    m = kit.xf()
    for _ in range(rng.randint(20, 28)):  # leafy side shoots all the way up (lush, not bare stakes)
        base = Vector((x, y, z)).lerp(top, rng.uniform(0.2, 1.0))
        a = rng.uniform(0, math.tau)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.3, 0.4)))
        size = rng.uniform(0.16, 0.28)
        _leaf(kit.bm_for(rng.choice(("araku_leaf_light", "araku_leaf", "araku_leaf"))), m, base, d, size,
              size * 0.32, size * 0.25, roll=rng.uniform(-0.8, 0.8))


# ------------------------------------------------------------- right bay ---
def _right_bay(kit, rng, stock):
    y = YG - 0.05
    x0, x1 = X_BAY, XR
    _glass_run(kit, x0, x1, y, FFL, GF_TOP, pitch=2.1)
    # pale grey spandrel band, then the upper glass with rattan pendants behind
    kit.box("araku_spandrel", x0, y - 0.02, GF_TOP, x1, y + 0.1, SPANDREL_TOP)
    _glass_run(kit, x0, x1, y, SPANDREL_TOP, ROOF, pitch=2.1)
    for x in (x0, (x0 + x1) / 2, x1):
        kit.box("araku_frame", x - 0.04, y - 0.07, GF_TOP, x + 0.04, y + 0.05, ROOF)
    kit.box("araku_frame", x0, y - 0.07, GF_TOP, x1, y + 0.05, GF_TOP + 0.06)
    kit.box("araku_frame", x0, y - 0.07, SPANDREL_TOP - 0.04, x1, y + 0.05, SPANDREL_TOP + 0.04)
    # woven cane bell pendants in two depths (the JAZ photo's top right)
    # (hung low on long cords, so they sit just above the spandrel, as in the photo)
    for x, dy, zt in ((x0 + 0.8, 1.0, SPANDREL_TOP + 0.8), (x0 + 2.2, 1.0, SPANDREL_TOP + 0.85),
                      (x1 - 0.9, 1.1, SPANDREL_TOP + 0.8), (x0 + 1.5, 2.6, SPANDREL_TOP + 1.1),
                      (x1 - 1.6, 2.8, SPANDREL_TOP + 1.1)):
        _woven_bell(kit, x, y + dy, zt, 0.24, 0.3, cord=ROOF - zt, mat="araku_rattan_gold")  # golden woven cane
    kit.box("araku_floor", x0, y + 0.1, FF1 - 0.02, x1 - 0.25, YB - 0.25, FF1)
    kit.box("araku_ceiling_up", x0, y + 0.1, ROOF - 0.05, x1 - 0.25, YB - 0.25, ROOF)
    kit.box("araku_ceiling_up", x0 + 0.3, y + 3.2, FF1, x1 - 0.5, y + 3.35, ROOF - 0.05)
    for x in (x0 + 1.2, x1 - 1.4):  # a pair of warm floor lamps up there
        kit.cyl("araku_brass", x, y + 2.0, FF1, 0.012, 1.5, segs=6)
        _dome(kit, "araku_brass", x, y + 2.0, FF1 + 1.6, 0.16, 0.14)
    # Lit merchandise wall: a warm backing gives the products contrast at street distance.
    kit.box("araku_display_back", x0 + 0.16, y + 1.04, FFL + 0.12, XR - 0.34, y + 1.08, GF_TOP - 0.12)
    _shelving(kit, rng, stock, x0 + 0.2, XR - 0.4, y + 0.55, FFL, levels=5)


def _outside_stair(kit):
    """Slim white steel exterior stair on the right, in front of the bay glass: thin white plate treads on
    white flat-bar stringers, a balustrade of white horizontal slats following the pitch, climbing to the
    right past the building corner (mostly screened by the planting in front)."""
    y0, y1 = YG - 1.0, YG - 0.12
    x_start, n, run, rise = 3.95, 12, 0.29, 0.2
    for i in range(n):
        x = x_start + i * run
        zt = FFL + (i + 1) * rise
        kit.box("araku_white", x, y0, zt - 0.025, x + run + 0.03, y1, zt)
    x_end = x_start + n * run
    z_end = FFL + n * rise
    kit.box("araku_white", x_end, y0, z_end - 0.06, x_end + 0.5, y1 + 0.3, z_end)  # landing at the corner
    for yy in (y0 + 0.01, y1 - 0.01):
        _quad(kit, "araku_rail", (x_start, yy, FFL), (x_end, yy, z_end - 0.2), (x_end, yy, z_end - 0.02),
              (x_start, yy, FFL + 0.18))
    for k in range(5):  # horizontal white slats, 0.18 m apart, 0.08 m deep
        dz = 0.2 + k * 0.18
        _quad(kit, "araku_rail", (x_start + 0.05, y0 - 0.03, FFL + rise + dz), (x_end + 0.45, y0 - 0.03, z_end + dz),
              (x_end + 0.45, y0 - 0.03, z_end + dz + 0.08), (x_start + 0.05, y0 - 0.03, FFL + rise + dz + 0.08))
    for i in (0, n // 2, n):
        x = x_start + 0.05 + i * run
        kit.box("araku_rail", x - 0.02, y0 - 0.05, FFL + i * rise, x + 0.02, y0 - 0.01, FFL + i * rise + 1.2)


# ---------------------------------------------------------------- shell ---
def _shell(kit):
    box = kit.box
    for x0, x1 in ((XL, XL + 0.25), (XR - 0.25, XR)):
        box("white_plaster", x0, YF, FFL, x1, YB, BAND_TOP)
    box("white_plaster", XL, YB - 0.25, FFL, XR, YB, BAND_TOP)
    box("araku_white", XL, YF, ROOF, XR, YF + 0.5, BAND_TOP)
    box("araku_white", X_BAY - 0.08, YF, GF_TOP, X_BAY + 0.02, YF + 0.35, BAND_TOP)
    box("concrete", XL + 0.25, YF + 0.5, ROOF, XR - 0.25, YB - 0.25, ROOF_TOP)
    box("araku_white", XL, YF, ROOF_TOP, XL + 0.2, YB, BAND_TOP)
    box("araku_white", XR - 0.2, YF, ROOF_TOP, XR, YB, BAND_TOP)
    box("araku_white", XL, YB - 0.2, ROOF_TOP, XR, YB, BAND_TOP)


def _roof(kit):
    """Roof: one huge wordmark panel, a timber-and-glass pavilion for height, one planted strip, warm mass."""
    _hero.materials(kit)
    z = ROOF_TOP
    logo_white = SIGN_DIR / "hero_logo_white.png"
    cx = (YF + YB) / 2
    brown = _hero.paint(kit, "coffee", "#5B3A26")
    terra = _hero.paint(kit, "terracotta", "#B65A3A")
    cream = _hero.paint(kit, "cream", "#F1E6D0")
    # thick cream border, then the black panel with the white official wordmark (nothing overlaps it)
    px = -0.8
    w, h = _hero.fit(logo_white, 13.0 - 1.1, 5.0)
    kit.box(cream, px - (h + 1.1) / 2 - 0.65, cx - (w + 1.1) / 2 - 0.65, z, px + (h + 1.1) / 2 + 0.65,
            cx + (w + 1.1) / 2 + 0.65, z + 0.1)
    _hero.roof_logo(kit, logo_white, px, cx, h + 1.1, w + 1.1, z + 0.08, panel="hero_paint_black", pad=0.55)
    # coffee-brown crown wrapping the roof
    _hero.wrap_band(kit, XL, YF, XR, YB, ROOF_TOP, BAND_TOP + 0.12, brown, proud=0.05)
    # warm camera-side wall: terracotta cladding with a glazed upper band
    side = _hero.camera_side(kit)
    if side in {"-x", "+x"}:
        sgn = -1.0 if side == "-x" else 1.0
        xw = XL if side == "-x" else XR
        x0, x1 = sorted((xw, xw + sgn * 0.14))
        kit.box(terra, x0, YF, FFL + 3.2, x1, YB, ROOF_TOP)
        kit.box(cream, x0 - (0.04 if sgn < 0 else 0), YF, FFL + 3.2, x1 + (0.04 if sgn > 0 else 0), YB, FFL + 3.4)
        gx0, gx1 = sorted((xw + sgn * 0.14, xw + sgn * 0.2))
        n_bay = 5
        span = (YB - YF - 1.0) / n_bay
        for i in range(n_bay):
            y0 = YF + 0.5 + i * span + 0.15
            kit.box("hero_glass_dark", gx0, y0, 5.1, gx1, y0 + span - 0.3, 8.2)
            kit.box("hero_mullion_dark", gx0, y0 - 0.06, 5.1, gx1 + sgn * 0.03, y0 + 0.06, 8.2)
        kit.box("hero_mullion_dark", gx0, YB - 0.65, 5.1, gx1 + sgn * 0.03, YB - 0.53, 8.2)
    # pavilion on the far half: timber and glass upper storey, terracotta roof with cream fascia
    pz0, pz1 = z, z + 3.3
    qx0, qx1 = 3.4, 6.9
    qy0, qy1 = YF + 0.6, YB - 0.6
    kit.box(brown, qx0, qy0, pz0, qx1, qy1, pz0 + 0.8)
    kit.box("hero_glass", qx0 + 0.05, qy0 + 0.3, pz0 + 0.8, qx1 - 0.3, qy1 - 0.3, pz1 - 0.2)
    kit.box(brown, qx1 - 0.3, qy0, pz0 + 0.8, qx1, qy1, pz1 - 0.2)
    n_pier = 7
    for i in range(n_pier + 1):
        y = qy0 + 0.15 + (qy1 - qy0 - 0.3) * i / n_pier
        kit.box(brown, qx0 - 0.05, y - 0.12, pz0 + 0.8, qx0 + 0.15, y + 0.12, pz1)
    kit.box(brown, qx0 - 0.1, qy0, pz1 - 0.2, qx1 + 0.1, qy1, pz1)
    kit.box(terra, qx0 - 0.5, qy0 - 0.4, pz1, qx1 + 0.2, qy1 + 0.4, pz1 + 0.18)
    kit.box(cream, qx0 - 0.55, qy0 - 0.45, pz1 - 0.12, qx0 - 0.45, qy1 + 0.45, pz1 + 0.18)  # cream front fascia
    # one tidy planted strip along the camera edge, in front of the logo
    kit.box(brown, -6.8, qy0, z, -5.6, qy1, z + 0.55)
    _hero.planter_box(kit, -6.8, qy0, -5.6, qy1, z, h=0.55, mat=brown, seed=3, density=1.0)


# ------------------------------------------------------------- planting ---
def _leaf(bm, m, base, direction, length, width, droop, roll=0.0):
    """Ovate leaf with a folded midrib (6 tris): petiole end, widest at 40 %, pointed tip. `roll` twists the
    blade about its midrib (radians), so drooping broad leaves show their faces rather than their edges."""
    d = direction.normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    up = side.cross(d).normalized()
    if roll:
        side, up = (side * math.cos(roll) + up * math.sin(roll)).normalized(), (up * math.cos(roll) - side * math.sin(roll)).normalized()
    pts = [base,
           base + d * length * 0.4 + side * width / 2 + Vector((0, 0, -droop * 0.3)),
           base + d * length * 0.45 + up * width * 0.12 + Vector((0, 0, -droop * 0.3)),
           base + d * length * 0.4 - side * width / 2 + Vector((0, 0, -droop * 0.3)),
           base + d * length * 0.75 + side * width * 0.3 + Vector((0, 0, -droop * 0.7)),
           base + d * length * 0.75 - side * width * 0.3 + Vector((0, 0, -droop * 0.7)),
           base + d * length + Vector((0, 0, -droop))]
    v = [bm.verts.new(m @ p) for p in pts]
    for tri in ((0, 1, 2), (0, 2, 3), (1, 4, 2), (2, 5, 3), (2, 4, 6), (2, 6, 5)):
        bm.faces.new([v[i] for i in tri])


def _leaflet(bm, m, base, d, length, width):
    """Tiny flat diamond leaflet (2 tris), for the feathery tree."""
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side = side.normalized() * width / 2
    pts = (base, base + d * length * 0.45 + side, base + d * length, base + d * length * 0.45 - side)
    v = [bm.verts.new(m @ p) for p in pts]
    bm.faces.new((v[0], v[1], v[2]))
    bm.faces.new((v[0], v[2], v[3]))


def _rot_z(v, a):
    c, s = math.cos(a), math.sin(a)
    return Vector((v.x * c - v.y * s, v.x * s + v.y * c, v.z))


def _feather_tree(kit, rng, x, y, z, h):
    """Sparse, twiggy, see-through tree (the young Terminalia in the JAZ photo): a thin, slightly kinked grey
    trunk; irregular ascending branches from about a third of the way up, each forking into fine twigs; small
    tufts of tiny grey-green leaflets only near the twig tips, so the crown is an open, airy haze with sky and
    fascia showing through, not a layered cone."""
    m = kit.xf()
    base = Vector((x, y, z))
    mid = base + Vector((rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06), h * 0.5))
    top = mid + Vector((rng.uniform(-0.1, 0.1), rng.uniform(-0.06, 0.06), h * 0.5))
    ad.tube(kit, "araku_stem", [tuple(base), tuple(mid), tuple(top)], [0.035, 0.022, 0.006], sides=6)

    def trunk_at(t):
        return base.lerp(mid, t * 2) if t < 0.5 else mid.lerp(top, (t - 0.5) * 2)

    def twig(p, d, length, depth):
        tip = p + d * length
        kit.segment("araku_stem", tuple(p), tuple(tip), 0.009 if depth == 0 else 0.005, 0.004)
        if depth < 2:
            for _ in range(rng.randint(2, 3)):
                f = rng.uniform(0.45, 0.95)
                az = rng.uniform(-0.9, 0.9)
                nd = _rot_z(d, az)
                nd.z = d.z + rng.uniform(-0.15, 0.35)
                twig(p.lerp(tip, f), nd.normalized(), length * rng.uniform(0.4, 0.6), depth + 1)
        if depth >= 1:  # leaf tufts along the outer half of the twigs, thickest at the tips
            for f in (0.3, 0.5, 0.65, 0.8, 0.92, 1.0) if depth == 2 else (0.5, 0.75, 1.0):
                c = p.lerp(tip, f) + Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), 0.0))
                _rosette(kit, rng, m, c, rng.randint(6, 8), rng.uniform(0.038, 0.05))

    t = 0.3
    while t < 0.93:
        az = rng.uniform(0, math.tau)
        # ascending (35-60 degrees), longest at mid-crown: a loose vase / umbrella, not a cone
        d = Vector((math.cos(az), math.sin(az) * 0.7, rng.uniform(0.45, 1.0))).normalized()
        reach = h * (0.1 + 0.13 * math.sin(math.pi * min(1.0, (t - 0.15) / 0.85))) * rng.uniform(0.75, 1.15)
        twig(trunk_at(t), d, reach, 0)
        t += rng.uniform(0.035, 0.055)
    twig(top, Vector((0.1, 0.0, 1.0)).normalized(), h * 0.08, 1)


def _rosette(kit, rng, m, c, n, size):
    """A flat whorl of n small obovate leaflets radiating from a twig tip (2 tris each)."""
    bm = kit.bm_for(rng.choice(("araku_leaf_fine", "araku_leaf_fine", "araku_leaf_light")))
    a0 = rng.uniform(0, math.tau)
    for i in range(n):
        a = a0 + i / n * math.tau
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.35, 0.1))).normalized()
        _leaflet(bm, m, c, d, size * rng.uniform(0.8, 1.2), size * 0.45)


def _standard(kit, rng, x, y, z, h, head_r, n=90):
    """Lollipop-trained coffee standard: a bare trunk to about 55 % of the height, then a dense round head
    of glossy wavy leaves (the left-hand pot in the JAZ photo)."""
    m = kit.xf()
    top = Vector((x + rng.uniform(-0.05, 0.05), y + rng.uniform(-0.05, 0.05), z + h - head_r))
    ad.tube(kit, "araku_stem", [(x, y, z), tuple(top)], [0.03, 0.02], sides=6)
    for k in range(5):  # a few scaffold branches inside the head
        az = k / 5 * math.tau + rng.uniform(-0.3, 0.3)
        tip = top + Vector((math.cos(az) * head_r * 0.7, math.sin(az) * head_r * 0.7, rng.uniform(-0.1, 0.3)))
        kit.segment("araku_stem", tuple(top), tuple(tip), 0.012, 0.012)
    for i in range(n):
        # golden-spiral points on a slightly squashed sphere, leaves pointing outward and drooping
        zf = 1 - 2 * (i + 0.5) / n
        rr = math.sqrt(max(0.0, 1 - zf * zf))
        az = i * 2.39996 + rng.uniform(-0.2, 0.2)
        out = Vector((rr * math.cos(az), rr * math.sin(az), zf * 0.8))
        p = top + out * head_r * rng.uniform(0.55, 0.85)
        d = out + Vector((0, 0, -0.25))
        size = rng.uniform(0.17, 0.24)
        mat = "araku_leaf_dark" if rng.random() < 0.7 else "araku_leaf"
        _leaf(kit.bm_for(mat), m, p, d, size, size * 0.46, size * 0.22, roll=rng.uniform(-1.0, 1.0))


def _date_palm(kit, rng, x, y, z, h, n=26):
    """Pygmy date palm: a short shaggy trunk and a fountain of arching feather fronds with stiff narrow
    leaflets (the bushy palm behind the handrail)."""
    m = kit.xf()
    crown = Vector((x, y, z + h * 0.3))
    ad.tube(kit, "araku_stem", [(x, y, z), tuple(crown)], [0.07, 0.06], sides=7)
    for i in range(n):
        az = i * 2.39996 + rng.uniform(-0.2, 0.2)
        rise = rng.uniform(0.7, 2.2)  # fronds arch up out of the crown, then over
        length = h * rng.uniform(0.55, 0.75)
        d0 = Vector((math.cos(az), math.sin(az), rise)).normalized()
        pts = [crown]
        for s in range(1, 5):  # the rachis bends over under its own weight
            f = s / 4
            pts.append(crown + d0 * length * f + Vector((0, 0, -0.45 * length * f * f)))
        for a, b in zip(pts, pts[1:]):
            kit.segment("araku_leaf", tuple(a), tuple(b), 0.012, 0.012)
        bm = kit.bm_for(rng.choice(("araku_leaf", "araku_leaf", "araku_leaf_light")))
        for s in range(3, 26):
            f = s / 26
            seg = min(3, int(f * 4))
            p = pts[seg].lerp(pts[seg + 1], f * 4 - seg)
            tangent = (pts[seg + 1] - pts[seg]).normalized()
            for sgn in (-1, 1):
                ld = _rot_z(tangent, sgn * 0.9)
                ld.z += 0.25
                _leaflet(bm, m, p, ld.normalized(), length * 0.24 * (1.1 - 0.5 * f), 0.028)


def _broadleaf(kit, rng, x, y, z, h, kind="coffee"):
    """Glossy broadleaf shrub. 'coffee': upright stems with tight tiers of opposite branches carrying pairs
    of wavy ovate leaves (dense, as the potted coffee in the photos). 'ficus': a rubber plant, upright stems
    clothed almost to the soil in big leathery leaves spiralled up the stem."""
    m = kit.xf()
    stems = 4 if kind == "coffee" else rng.randint(3, 4)
    for s in range(stems):
        a = s / stems * math.tau + rng.uniform(-0.5, 0.5)
        lean = rng.uniform(0.06, 0.2)
        top = Vector((x + math.cos(a) * lean * h, y + math.sin(a) * lean * h, z + h * rng.uniform(0.75, 1.0)))
        kit.segment("araku_stem", (x, y, z), tuple(top), 0.02, 0.02)
        if kind == "coffee":
            t = 0.2
            while t < 0.97:
                p = Vector((x, y, z)).lerp(top, t)
                az = rng.uniform(0, math.pi)
                for sgn in (1, -1):
                    d = Vector((math.cos(az) * sgn, math.sin(az) * sgn, -0.05))
                    # a loose rounded bush, widest at mid height, not a cone
                    reach = (0.45 + 0.55 * math.sin(math.pi * min(t, 0.92))) * h * 0.3 * rng.uniform(0.5, 1.25)
                    tip = p + d * reach + Vector((0, 0, rng.uniform(-0.15, 0.08)))
                    kit.segment("araku_stem", tuple(p), tuple(tip), 0.008, 0.008)
                    for k in range(4):
                        lb = p.lerp(tip, 0.2 + 0.25 * k)
                        for side in (-1, 1):
                            ld = _rot_z(d, side * rng.uniform(0.9, 1.4))
                            ld.z = rng.uniform(-0.55, 0.1)  # long wavy leaves hanging off the branches
                            size = rng.uniform(0.15, 0.26) * (h / 1.8) ** 0.3
                            mat = rng.choice(("araku_leaf_dark", "araku_leaf", "araku_leaf", "araku_leaf_light"))
                            _leaf(kit.bm_for(mat), m, lb, ld, size, size * 0.42, size * rng.uniform(0.2, 0.5),
                                  roll=rng.uniform(0.3, 1.3) * rng.choice((-1, 1)))
                t += rng.uniform(0.09, 0.13)
        else:
            count = 30
            for k in range(count):
                t = 0.12 + 0.88 * k / count
                p = Vector((x, y, z)).lerp(top, t)
                az = k * 2.4 + rng.uniform(-0.3, 0.3)
                d = Vector((math.cos(az), math.sin(az), rng.uniform(0.1, 0.7)))
                size = rng.uniform(0.24, 0.32) * (1.0 - 0.3 * t)
                mat = "araku_leaf_dark" if rng.random() < 0.75 else "araku_leaf"
                _leaf(kit.bm_for(mat), m, p, d, size, size * 0.5, size * 0.3, roll=rng.uniform(-1.0, 1.0))


def _paddle_plant(kit, rng, x, y, z, height, n=9, spread=1.0):
    """Strelitzia / banana-leaf clump: long upright petioles carrying big oblong paddle leaves. `spread`
    > 1 lays the petioles out wider and lower (a split-leaf philodendron habit)."""
    m = kit.xf()
    for i in range(n):
        a = i / n * math.tau + rng.uniform(-0.35, 0.35)
        lean = rng.uniform(0.12, 0.4) * spread
        h = height * rng.uniform(0.45, 0.7) / spread ** 0.5
        top = Vector((x + math.cos(a) * lean * h * 0.5, y + math.sin(a) * lean * h * 0.5, z + h))
        kit.segment("araku_leaf", (x, y, z), tuple(top), 0.022, 0.022)
        d = Vector((math.cos(a) * lean * 1.5, math.sin(a) * lean * 1.5, 1.0 / spread))
        ll = height * rng.uniform(0.32, 0.45)
        mat = rng.choice(("araku_leaf", "araku_leaf_dark"))
        _blade(kit.bm_for(mat), m, top, d, PADDLE_OUTLINE, ll, ll * (0.36 + 0.16 * (spread - 1)),
               ll * 0.3 * spread, fold=0.12, roll=rng.uniform(-0.6, 0.6))


ALOCASIA_OUTLINE = ((1.0, 0.0), (0.8, 0.26), (0.5, 0.44), (0.2, 0.5), (-0.1, 0.42), (-0.32, 0.26), (-0.06, 0.05),
                    (-0.06, -0.05), (-0.32, -0.26), (-0.1, -0.42), (0.2, -0.5), (0.5, -0.44), (0.8, -0.26))
PADDLE_OUTLINE = ((0.0, 0.0), (0.12, 0.3), (0.35, 0.5), (0.6, 0.48), (0.82, 0.32), (1.0, 0.0), (0.82, -0.3),
                  (0.6, -0.46), (0.35, -0.5), (0.12, -0.3))
FERN_OUTLINE = ((0.0, 0.0), (0.2, 0.4), (0.55, 0.5), (0.85, 0.3), (1.0, 0.0), (0.85, -0.3), (0.55, -0.5), (0.2, -0.4))


def _blade(bm, m, base, d, outline, length, width, droop, fold=0.08, roll=0.0):
    """Flat leaf blade from a (u along the midrib, w across) outline, fanned from a folded midrib point, the
    tip drooping by `droop` (quadratically). Used for alocasia arrows and fern straps."""
    d = d.normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    up = side.cross(d).normalized()
    if roll:
        side, up = (side * math.cos(roll) + up * math.sin(roll)).normalized(), (up * math.cos(roll) - side * math.sin(roll)).normalized()

    def at(u, w, lift=0.0):
        return base + d * (u * length) + side * (w * width) + up * lift + Vector((0, 0, -droop * max(u, 0.0) ** 2))

    centre = bm.verts.new(m @ at(0.35, 0.0, fold * width))
    ring = [bm.verts.new(m @ at(u, w)) for u, w in outline]
    for i in range(len(ring)):
        bm.faces.new((centre, ring[i], ring[(i + 1) % len(ring)]))


def _alocasia(kit, rng, x, y, z, h, n=6):
    """Alocasia / elephant ear: long upright petioles, big glossy arrow-shaped blades held out and tipped down."""
    m = kit.xf()
    for i in range(n):
        a = i / n * math.tau + rng.uniform(-0.3, 0.3)
        lean = rng.uniform(0.15, 0.35)
        ph = h * rng.uniform(0.5, 0.75)
        top = Vector((x + math.cos(a) * lean * ph, y + math.sin(a) * lean * ph, z + ph))
        kit.segment("araku_leaf", (x, y, z), tuple(top), 0.018, 0.018)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.6, -0.1)))
        ln = h * rng.uniform(0.38, 0.5)
        _blade(kit.bm_for("araku_leaf_alocasia"), m, top, d, ALOCASIA_OUTLINE, ln, ln * 0.8, ln * 0.15,
               roll=rng.uniform(-0.4, 0.4))


def _monstera(kit, rng, x, y, z, h, n=9):
    """Monstera deliciosa: arching petioles, big heart-shaped leaves cut into lobes by deep slits."""
    m = kit.xf()
    for i in range(n):
        a = i / n * math.tau + rng.uniform(-0.3, 0.3)
        ph = h * rng.uniform(0.45, 0.8)
        lean = rng.uniform(0.2, 0.5)
        top = Vector((x + math.cos(a) * lean * ph, y + math.sin(a) * lean * ph, z + ph))
        kit.segment("araku_leaf", (x, y, z), tuple(top), 0.016, 0.016)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.5, 0.0))).normalized()
        side = d.cross(Vector((0, 0, 1))).normalized()
        ln = h * rng.uniform(0.35, 0.45)
        bm = kit.bm_for(rng.choice(("araku_leaf_dark", "araku_leaf_alocasia")))
        rib = [top + d * ln * t + Vector((0, 0, -0.25 * ln * t * t)) for t in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
        for sgn in (-1, 1):  # four lobes each side, separated by slits reaching toward the midrib
            for k in range(4):
                t0, t1 = k * 0.24 + 0.02, k * 0.24 + 0.2
                width = ln * 0.48 * math.sin(math.pi * (0.15 + 0.8 * (t0 + t1) / 2)) ** 0.6
                def rp(t):
                    j = min(4, int(t * 5))
                    return rib[j].lerp(rib[j + 1], t * 5 - j)
                a0, a1 = rp(t0), rp(t1)
                o0 = a0 + side * sgn * width * 0.95 + d * ln * 0.05 + Vector((0, 0, -0.06 * ln))
                o1 = a1 + side * sgn * width + d * ln * 0.1 + Vector((0, 0, -0.08 * ln))
                v = [bm.verts.new(m @ p) for p in (a0, a1, o1, o0)]
                bm.faces.new(v)
        v = [bm.verts.new(m @ p) for p in (rib[4], rib[5] + d * ln * 0.08 + Vector((0, 0, -0.05 * ln)),
                                            rib[4] + side * ln * 0.12, rib[4] - side * ln * 0.12)]
        bm.faces.new((v[0], v[2], v[1]))
        bm.faces.new((v[0], v[1], v[3]))


def _birdnest(kit, rng, x, y, z, h, n=16):
    """Bird's-nest fern: a vase-shaped rosette of broad, glossy, wavy strap fronds."""
    m = kit.xf()
    for i in range(n):
        a = i * 2.39996 + rng.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(1.0, 2.6)))
        ln = h * rng.uniform(0.8, 1.1)
        _blade(kit.bm_for("araku_leaf_fern"), m, Vector((x, y, z)), d, FERN_OUTLINE, ln, ln * 0.22,
               ln * rng.uniform(0.2, 0.45), roll=rng.uniform(-0.3, 0.3))


def _snake(kit, rng, x, y, z, h, n=11):
    """Snake plant: stiff upright sword leaves, dark banded green."""
    m = kit.xf()
    for _ in range(n):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(0.0, 0.1)
        base = Vector((x + r * math.cos(a), y + r * math.sin(a), z))
        d = Vector((math.cos(a) * 0.15, math.sin(a) * 0.15, 1.0))
        ln = h * rng.uniform(0.6, 1.0)
        _blade(kit.bm_for(rng.choice(("araku_leaf_snake", "araku_leaf_snake", "araku_leaf_light"))), m, base, d,
               FERN_OUTLINE, ln, 0.07, 0.0, roll=rng.uniform(0, math.pi))


def _stone_bowl(kit, x, y, z, r, h):
    """Low dark cast-stone bowl (the dark planter on the right tiers)."""
    prof = [(0.55 * r, 0.0), (0.8 * r, 0.1 * h), (0.97 * r, 0.55 * h), (1.0 * r, h), (0.9 * r, h), (0.88 * r, 0.9 * h)]
    _revolve(kit, "araku_stone_dark", x, y, z, prof, segs=18)
    kit.cyl("soil", x, y, z + 0.85 * h, 0.885 * r, 0.02, segs=12)
    return z + 0.87 * h


def _grass(kit, rng, x, y, z, height, n=90, plumes=9):
    """Fountain grass: fine arching blades and a few buff plumes."""
    m = kit.xf()
    for _ in range(n):
        a = rng.uniform(0, math.tau)
        up = rng.uniform(1.6, 4.5)
        d = Vector((math.cos(a), math.sin(a), up))
        length = height * rng.uniform(0.6, 1.0)
        mat = rng.choice(("araku_leaf_light", "araku_leaf_light", "araku_bamboo"))
        _leaf(kit.bm_for(mat), m, Vector((x, y, z)), d, length, 0.024, length * rng.uniform(0.15, 0.45))
    for _ in range(plumes):
        a = rng.uniform(0, math.tau)
        d = Vector((math.cos(a) * 0.4, math.sin(a) * 0.4, 1.0))
        _leaf(kit.bm_for("araku_grass_plume"), m, Vector((x, y, z)) + d * height * 0.55, d, height * 0.45, 0.04,
              height * 0.15)


def _planter(kit, x, y, z, r, h, mat="araku_pot"):
    """Round-bellied white fibre-cement planter (the egg / bell pots in the photos): a small foot, a full
    rounded body widest near the top and a slim rolled lip, with soil (r = rim radius)."""
    prof = [(0.42 * r, 0.0), (0.6 * r, 0.035 * h), (0.78 * r, 0.16 * h), (0.91 * r, 0.38 * h), (0.99 * r, 0.66 * h),
            (1.02 * r, 0.88 * h), (1.0 * r, h), (0.94 * r, h), (0.93 * r, 0.96 * h)]
    _revolve(kit, mat, x, y, z, prof, segs=22)
    kit.cyl("soil", x, y, z + 0.94 * h, 0.925 * r, 0.02, segs=12)
    return z + 0.95 * h


def _pot(kit, rng, x, y, z, r, h, plant, plant_h, shape="tall"):
    if shape == "stone":
        top = _stone_bowl(kit, x, y, z, r, h)
    elif shape == "tall":
        top = _planter(kit, x, y, z, r, h)
    else:
        top = _bowl(kit, x, y, z, r, h)
    if plant in ("coffee", "ficus"):
        _broadleaf(kit, rng, x, y, top - 0.02, plant_h, plant)
    elif plant == "standard":
        _standard(kit, rng, x, y, top - 0.02, plant_h, plant_h * 0.3)
    elif plant == "paddle":
        _paddle_plant(kit, rng, x, y, top, plant_h, n=12)
    elif plant == "philo":
        _paddle_plant(kit, rng, x, y, top, plant_h, n=24, spread=1.8)
    elif plant == "grass":
        _grass(kit, rng, x, y, top, plant_h)
    elif plant == "palm":
        _date_palm(kit, rng, x, y, top, plant_h)
    elif plant == "tree":
        _feather_tree(kit, rng, x, y, top, plant_h)
    elif plant == "alocasia":
        _alocasia(kit, rng, x, y, top, plant_h)
    elif plant == "monstera":
        _monstera(kit, rng, x, y, top, plant_h)
    elif plant == "birdnest":
        _birdnest(kit, rng, x, y, top, plant_h)
    elif plant == "snake":
        _snake(kit, rng, x, y, top, plant_h)
    else:  # a Poly Haven plant: calathea
        kit.place(plant, x, y, top - 0.03, height=plant_h, variant=rng.randrange(3), tilt=0.1)


def _planting(kit, rng):
    lx = STAIR_X[0] - 0.32  # inner edge of the left planter bed
    rx = STAIR_X[1] + 0.1
    # left (JAZ photo): the airy tree in a tall white pot on the landing just left of the rail, a date palm
    # and a big loose coffee plant along the top of the granite bed, fountain grass with plumes in a white egg
    # bowl on the pavement at the foot of the cheek wall
    _pot(kit, rng, -1.95, YG - 0.5, FFL, 0.34, 0.62, "tree", 3.4)
    _pot(kit, rng, lx - 0.5, LEFT_BED_Y + 0.75, LEFT_BED_Z, 0.3, 0.6, "palm", 1.7)
    _pot(kit, rng, lx - 1.45, LEFT_BED_Y + 0.55, LEFT_BED_Z, 0.38, 0.62, "coffee", 1.6)
    _pot(kit, rng, lx - 0.75, LEFT_BED_Y - 0.55, 0.04, 0.42, 0.5, "grass", 1.35, shape="bowl")
    _pot(kit, rng, -4.9, YG - 0.45, FFL, 0.36, 0.7, "ficus", 2.0)
    _pot(kit, rng, -6.4, YG - 0.45, FFL, 0.38, 0.6, "paddle", 2.2)
    _pot(kit, rng, -5.8, LEFT_BED_Y + 0.5, LEFT_BED_Z, 0.3, 0.5, "calathea_orbifolia_01", 0.8)
    # right: tall tapered planters stepping down the tiers, a dense coffee plant, strelitzia and a rubber
    # plant at the back, split-leaf philodendrons and a calathea in small pots on the lower tier
    cluster = (
        (rx + 0.5, TIER_Y[0] + 0.5, TIER_Z[0], 0.36, 0.5, "coffee", 1.6, "tall"),
        (rx + 1.55, TIER_Y[0] + 0.4, TIER_Z[0], 0.4, 0.6, "alocasia", 1.7, "tall"),
        (rx + 2.75, TIER_Y[0] + 0.55, TIER_Z[0], 0.4, 0.66, "paddle", 2.1, "tall"),
        (rx + 3.95, TIER_Y[0] + 0.5, TIER_Z[0], 0.42, 0.54, "paddle", 1.7, "tall"),  # strelitzia
        (rx + 0.35, TIER_Y[1] + 0.45, TIER_Z[1], 0.2, 0.3, "philo", 0.65, "tall"),
        (rx + 1.0, TIER_Y[1] + 0.55, TIER_Z[1], 0.24, 0.3, "birdnest", 0.55, "bowl"),
        (rx + 1.8, TIER_Y[1] + 0.4, TIER_Z[1], 0.36, 0.26, "snake", 0.75, "stone"),
        (rx + 2.7, TIER_Y[1] + 0.5, TIER_Z[1], 0.28, 0.4, "calathea_orbifolia_01", 0.8, "tall"),
        (rx + 3.6, TIER_Y[1] - 0.45, 0.04, 0.4, 0.5, "monstera", 1.5, "bowl"),
        (RIGHT_JAMB + 0.8, YG - 0.35, FFL, 0.24, 0.42, "grass", 1.1, "tall"),
        (rx + 2.2, TIER_Y[0] + 0.85, TIER_Z[0], 0.34, 0.6, "ficus", 2.3, "tall"),  # rubber plant at the back
        (rx + 4.4, TIER_Y[0] + 0.9, TIER_Z[0], 0.34, 0.6, "ficus", 2.6, "tall"),
        (rx + 1.4, TIER_Y[1] + 0.3, TIER_Z[1], 0.2, 0.26, "philo", 0.7, "tall"),
        (rx + 3.15, TIER_Y[1] + 0.35, TIER_Z[1], 0.22, 0.3, "philo", 0.7, "tall"),
    )
    for x, y, z, r, h, plant, ph, shape in cluster:
        _pot(kit, rng, x, y, z, r, h, plant, ph, shape=shape)
    # a pair of low grey stone bowls beside the door, planted with stiff strappy grasses
    for x in (RIGHT_JAMB + 1.35, RIGHT_JAMB + 1.9):
        kit.cyl("araku_granite_riser", x, YG - 0.4, FFL, 0.24, 0.16, segs=16, r_top=0.32)
        _grass(kit, rng, x, YG - 0.4, FFL + 0.14, 0.55 if x < 3.4 else 0.8, n=40, plumes=0)


# ----------------------------------------------------------- street life ---
def _street_life(kit):
    people = (
        (-2.4, 0.6, FFL, 200, 5, "phone"),  # a customer inside at the counter
        (-3.5, 0.35, FFL, 175, 11, "stand"),  # barista behind the Modbar counter
        (4.9, -3.75, FFL, 250, 17, "stand"),  # browsing the retail shelves
        (-7.2, PLOT_FRONT + 1.9, 0.04, -60, 29, "talk"),
        (-6.7, PLOT_FRONT + 1.6, 0.04, 120, 36, "talk"),
    )
    for x, y, z, rot, seed, pose in people:
        with kit.at(x, y, rot, z=z):
            pv.person(kit, seed, pose=pose)
    for x, seed in ((-5.4, 4), (-4.5, 9), (6.4, 14)):
        with kit.at(x, PLOT_FRONT + 1.2, 90 + (seed % 3) * 8, z=0.04):
            pv.scooter(kit, seed, rider=False)
    pv.bake(kit, layers=[kit.current_layer()])
