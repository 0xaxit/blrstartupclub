"""PAPER & PIE cafe, 842/A 100 Feet Road (by metro pillar 55), HAL 1st Stage, Indiranagar.

A crisp white three-storey block (IndianStory, 2022) fronting 100 Feet Road, modelled from the
architects' dusk elevation and street photos:
- ground floor pulled back under a deep white first-floor slab; the slab's 1.45 m front band carries
  the halo-lit "PAPER & PIE" channel letters, "ಪೇಪರ್ ಅಂಡ್ ಪೈ" at the left and "— CAFE —" at the right;
- four broad charcoal granite slab steps (door-bay wide) up to a black-framed four-panel glass entrance, bounded
  on the left by a low white parapet, with a stepped cluster of round-bellied satin-glazed brown pots (silver
  dusty-miller / lavender-grey shrubs, trailing ferns, one dark ti plant) against it, a money tree (pachira) under the
  halo-lit knot-in-a-diamond emblem, a crimson caladium and silver alocasia mass right of the door;
- right of the door an open-fronted seating room behind a white terrace parapet with a thin black
  rail, and a long low white planter at the kerb, overflowing with heliconia, calathea and ferns;
- left an open carport under the slab: one square white column at the front-left corner, a white
  coffered (waffle) false ceiling, open to the neighbouring plot, a steel stool on the driveway;
- first floor: three black-framed sliding windows behind a full-width black balcony rail, a lit
  interior (downlights, plants); second floor set back behind a glass balustrade (visible in ext_34right
  and ext_front_wide).
- signs: dark bronze stand-off letters and emblem with a warm amber LED halo on the wall behind.

Plants: CC0 Poly Haven models (pachira, calathea, anthurium, fern, shrub, terracotta pots) prepared by
signs/paperandpie/prep_plants.py into plants.blend, plus procedural heliconia / cordyline / areca.
Signs: official logo traced and extruded (logo3d.json); Kannada and CAFE lettering in stand-in fonts.

Local frame: plot centre at origin, street front toward -y (100 Feet Road), x right. Ground z = 0 at
the footpath; the cafe floor sits 0.8 m up (four 200 mm risers).

LIGHTS collects the fitting positions (world metres) for Cycles renders (signs/paperandpie/
render_views.py turns them into lamps); the district build ignores it.
"""

import json
import math
import random

import bpy
from mathutils import Vector

from pathlib import Path

from kit import parts
from landmarks import _hero
from props import people_vehicles as pv

FOOTPRINT = (22.0, 22.0)
HERO_SIGNS = Path(__file__).resolve().parent.parent / "signs" / "paperandpie"

# ------------------------------------------------------------ layout ---
PLOT_FRONT = -FOOTPRINT[1] / 2
XL, XR = -8.2, 8.6  # building side walls
YB = 10.2  # back wall
RISERS = 4
RISE = 0.2
FFL = RISERS * RISE  # cafe floor
TREAD = 0.55  # broad, shallow slabs (the photos read ~1:3 rise to run)
Y_STEP0 = -10.9  # front of the bottom step (and of the kerbside planter)
Y_LANDING = Y_STEP0 + RISERS * TREAD  # front edge of the landing
YW = -6.3  # ground-floor facade wall
YS = -8.6  # front face of the first-floor slab / sign band
X_BAY = -4.15  # right edge of the carport = left end of the steps
STAIR_X0 = -4.6  # left end of the bottom step (the flight narrows to X_BAY at the facade)
PARA_T = 0.25  # thickness of the diagonal parapet between carport and steps
PARA_TOP = FFL + 0.85
X_CHEEK = 1.45  # right end of the steps / left face of the planter cheek
X_COL = XL + 0.35  # the single round column at the carport's front-left corner
DOOR_X = (-1.3, 1.3)  # glazed entrance: sidelight + double door + sidelight
DOOR_TOP = FFL + 2.75
SOFFIT = FFL + 3.25  # underside of the first-floor slab
F1 = SOFFIT + 0.35  # first-floor level
BAND_TOP = SOFFIT + 1.2  # top of the balcony parapet / sign band
Y1 = -7.3  # first-floor glass line
F1_HEAD = BAND_TOP + 1.6  # head of the first-floor windows
F2_SOFFIT = F1_HEAD + 0.3  # underside of the second-floor slab (the fascia above the windows)
F2 = F2_SOFFIT + 0.35
Y2 = -6.0  # second-floor wall (set back behind a glass balustrade)
ROOF = F2 + 2.9
ROOF_TOP = ROOF + 0.35
PARAPET_TOP = ROOF_TOP + 0.35
CARPORT_BACK = 5.0
X_ROOM = (2.35, 5.9)  # open-fronted seating room (its right pier sits behind the side gate)
X_TERRACE = 5.4  # right end of the planter / terrace; the louvred side gate follows, under the fascia's right end (w_2, ext_front_day)
PLANTER_TOP = 0.6
PLANTER_BACK = Y_STEP0 + 1.6
TERRACE_TOP = FFL + 0.95
GATE_Y = Y_STEP0 + 0.35
GATE_TOP = 2.6

# halo textures are the letter masks grown by a pad (prep_logo.py): texture size / letter size
HALO_WORD = (2688 / 2574, 490 / 377)
HALO_EMBLEM = (892 / 786, 892 / 786)

PALETTE = {
    "granite_edge": ("#2B2C2E", 0.82),  # matte, flush with the treads: no bright nosing line
    "frame": ("#1C1D1F", 0.4),
    "floor": ("#D9C7A8", 0.35),
    "wood": ("#B7825A", 0.6),
    "cushion": ("#E8DCC8", 0.85),
    "pouf": ("#CDB8A4", 0.9),
    "table_top": ("#F1EEE8", 0.35),
    "logo": ("#0D0C0B", 0.5),
    "interior_wall": ("#E8E3DA", 0.85),
    "interior_warm": ("#94663F", 0.6),
    "interior_dark": ("#5A4636", 0.7),
    "back_door": ("#3B342E", 0.55),
    "pastry": ("#C98B4E", 0.7),
    "cctv": ("#E9E9E6", 0.4),
    "rail": ("#161719", 0.45),
    "menu": ("#26282A", 0.6),
    "shelf": ("#D8C3A0", 0.6),
    "stem": ("#4E5A2E", 0.7),
    "cane": ("#6B5A45", 0.8),
    "coffer": ("#D6D3CD", 0.85),  # the white waffle ribs of the carport's false ceiling (ext_34left)
    "pendant": ("#2A2622", 0.5),
}
LEAF_COLOURS = {
    "leaf_mid": "#3E6A2E",
    "leaf_dark": "#2A4C24",
    "leaf_light": "#5E8D38",
    "leaf_young": "#79A24A",
    "cord_dark": "#4A1428",
    "cord_red": "#6F1E3C",
    "cord_pink": "#9C3656",
    "palm": "#4F7F34",
    "palm_light": "#6B9A40",
    "caladium": "#8E1F35",
    "caladium_vein": "#C2485E",
    "silver_leaf": "#8A9690",
    "croton_gold": "#B79A34",
    "croton_rust": "#A5512A",
    "trail": "#557F36",
    "leaf_lime": "#8DB84A",
    "dusty_miller": "#A7ADA6",
}
POT_COLOURS = {  # matte, weathered terracotta with lime bloom and moss (ext_34right, ext_34left)
    "pot_aged": ("#6E4C3C", 0.82),
    "pot_mossy": ("#5F4739", 0.88),
    "pot_weathered": ("#7D5442", 0.8),
    "pot_pale": ("#8C6450", 0.86),
}

LIGHTS = []  # (kind, (x, y, z) world, power W, size m) for Cycles renders; see the module docstring
PLANT_LIB = "plants.blend"


def build(kit, variant=None):
    LIGHTS.clear()
    _materials(kit)
    _plant_library(kit)
    rng = random.Random(842)
    _ground(kit)
    _steps(kit)
    _carport(kit)
    _ground_floor(kit, rng)
    _right_room(kit, rng)
    _terrace(kit, rng)
    _slab_and_signs(kit)
    _first_floor(kit, rng)
    _second_floor(kit, rng)
    _roof(kit)
    _landing_plants(kit, rng)
    _people(kit)


# ------------------------------------------------------------ materials ---
def _materials(kit):
    pv.materials(kit)
    white = kit.flat("paperandpie_white", "#F2F0EB", rough=0.78, bevel=True)
    kit.textured("paperandpie_granite", "granite_tile_02", 1.4, tint="#38393C", normal_strength=0.3)
    if not getattr(kit, "WEB", False):
        _plaster(white)
        _sheen_granite(kit.MATS["paperandpie_granite"])
    for name, (hex_col, rough) in PALETTE.items():
        kit.flat(f"paperandpie_{name}", hex_col, rough=rough, bevel=name == "table_top")
    for name, hex_col in LEAF_COLOURS.items():
        mat = kit.flat(f"paperandpie_{name}", hex_col, rough=0.42)
        _sheen(mat)
    logo = kit.MATS["paperandpie_logo"].node_tree.nodes["Principled BSDF"]
    logo.inputs["Specular IOR Level"].default_value = 0.15  # satin powder-coat, no sky glare
    for name, (hex_col, rough) in POT_COLOURS.items():
        mat = kit.flat(f"paperandpie_{name}", hex_col, rough=rough)
        if not getattr(kit, "WEB", False):
            _patina(mat, moss=name in {"pot_mossy", "pot_aged"})
    glass = kit.flat("paperandpie_glass", "#C4D2D4", rough=0.02, coat=0.6, alpha=0.22)
    kit.flat("paperandpie_glass_rail", "#D5E2E4", rough=0.03, coat=0.6, alpha=0.12)
    if not getattr(kit, "WEB", False):
        _clear_glass(glass)
    kit.flat("paperandpie_downlight", "#FFFFFF", rough=0.3, emission=("#FFE6C4", 40.0))
    kit.flat("paperandpie_cove", "#FFF4E2", rough=0.3, emission=("#FFD08A", 4.0))


def _plaster(mat):
    """Clean lime plaster: a whisper of roughness variation and bump (Cycles only; the web keeps
    the flat warm white)."""
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 8.0
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 0.68
    ramp.inputs["To Max"].default_value = 0.88
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs["Result"], bsdf.inputs["Roughness"])
    fine = nt.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 180.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    nt.links.new(fine.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def _sheen_granite(mat):
    """Charcoal flamed granite: matte (roughness ~0.6) with a fine pale speckle (Cycles only)."""
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    for link in list(bsdf.inputs["Roughness"].links):
        nt.links.remove(link)
    bsdf.inputs["Roughness"].default_value = 0.72
    src = bsdf.inputs["Base Color"].links[0].from_socket if bsdf.inputs["Base Color"].links else None
    if src is None:
        return
    speck = nt.nodes.new("ShaderNodeTexNoise")
    speck.inputs["Scale"].default_value = 420.0
    speck.inputs["Detail"].default_value = 2.0
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.7
    ramp.inputs["From Max"].default_value = 0.74
    ramp.inputs["To Max"].default_value = 0.35
    nt.links.new(speck.outputs["Fac"], ramp.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["B"].default_value = (0.09, 0.09, 0.095, 1.0)
    nt.links.new(ramp.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(src, mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])


def _patina(mat, moss=False):
    """Glaze wear: faint blotchy lime bloom and, on some pots, green moss (Cycles only)."""
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base = tuple(bsdf.inputs["Base Color"].default_value)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.45
    ramp.inputs["From Max"].default_value = 0.75
    ramp.inputs["To Max"].default_value = 0.6
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = base
    mix.inputs["B"].default_value = (0.19, 0.2, 0.08, 1.0) if moss else (0.52, 0.47, 0.4, 1.0)
    nt.links.new(ramp.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])


def _sheen(mat):
    """Leaves: a little translucency so backlit blades glow (Cycles only; glTF ignores it)."""
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = 0.4


def _clear_glass(mat):
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Alpha"].default_value = 1.0
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = 1.9  # stronger street / canopy reflections (ext_34right door)
    bsdf.inputs["Roughness"].default_value = 0.0


def _plant_library(kit):
    """Append the prepared Poly Haven plants (pp_*) once and register them for kit.place()."""
    if "pp_pachira_tall" in kit.VARIANTS:
        return
    path = kit.sign(PLANT_LIB, "paperandpie")
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith("pp_")]
    for obj in dst.objects:
        kit.register_variant(obj.name, obj)
    layer_coll = bpy.context.view_layer.layer_collection.children.get("assets")
    if layer_coll:
        layer_coll.exclude = True


def _ph(kit, name, x, y, z, height=None, rot=0.0, scale=1.0):
    kit.place(f"pp_{name}", x, y, z, height=height, scale=scale, rot=math.radians(rot), tilt=0.0, variant=0)


def _light(kit, kind, x, y, z, power, size=0.1):
    p = kit.to_world((x, y, z))
    LIGHTS.append((kind, (p.x, p.y, p.z), power, size))


# --------------------------------------------------------------- ground ---
def _ground(kit):
    box = kit.box
    box("pavers", -FOOTPRINT[0] / 2, PLOT_FRONT, 0.0, FOOTPRINT[0] / 2, Y_STEP0, 0.02)
    # the carport and the driveway strip in front of it are at street level
    box("concrete", XL, Y_STEP0, 0.0, X_BAY, CARPORT_BACK, 0.03)
    box("paperandpie_white", X_BAY, Y_LANDING, 0.0, X_TERRACE, YW, FFL)  # plinth under landing / terrace
    box("paperandpie_white", X_BAY, YW, 0.0, XR, YB, FFL)  # and under the cafe


def _stair_left(y):
    """x of the stair's left edge at depth y: the flight splays wider toward the street, bounded by
    the diagonal white parapet (as in the elevation photo)."""
    t = (y - Y_STEP0) / (YW - Y_STEP0)
    return STAIR_X0 + (X_BAY - STAIR_X0) * t


def _steps(kit):
    for k in range(RISERS):
        y0 = Y_STEP0 + k * TREAD
        z1 = (k + 1) * RISE
        x0 = _stair_left(y0)
        kit.box("paperandpie_granite", x0, y0, 0.0, X_CHEEK, Y_LANDING + 0.02, z1)
        kit.box("paperandpie_granite_edge", x0, y0 - 0.012, z1 - 0.018, X_CHEEK, y0 + 0.02, z1 + 0.002)  # nosing
    kit.polygon("paperandpie_granite", [(_stair_left(Y_LANDING), Y_LANDING), (X_CHEEK, Y_LANDING), (X_CHEEK, YW),
                                         (X_BAY, YW)], z=FFL + 0.004)
    kit.box("paperandpie_menu", -0.9, YW - 1.0, FFL + 0.005, 0.7, YW - 0.35, FFL + 0.018)  # coir mat
    # the low white parapet between the carport and the steps (pots lean against it)
    a0, a1 = _stair_left(Y_STEP0), X_BAY
    t = PARA_T
    kit.extrude_polygon("paperandpie_white", [(a0 - t, Y_STEP0), (a0, Y_STEP0), (a1, YW), (a1 - t, YW)], 0.0, PARA_TOP)


# --------------------------------------------------------------- carport ---
def _downlights(kit, xs, ys, z, power=18.0, r=0.028):
    """Small recessed pin downlights (a dark trim ring round a bright lens)."""
    for x in xs:
        for y in ys:
            kit.cyl("paperandpie_frame", x, y, z - 0.006, r + 0.012, 0.006, segs=10)
            kit.cyl("paperandpie_downlight", x, y, z - 0.01, r, 0.006, segs=10)
            _light(kit, "spot", x, y, z - 0.03, power)


def _carport(kit):
    """Open carport under the slab: one square column at the front-left corner, a white waffle false
    ceiling behind the facade lintel, bare plaster walls, open on the left to the neighbouring plot."""
    box = kit.box
    box("paperandpie_white", X_COL - 0.24, YS + 0.16, 0.0, X_COL + 0.24, YS + 0.64, SOFFIT)
    # the facade wall's lintel over the carport opening (same plane as the emblem wall)
    box("paperandpie_white", X_COL + 0.3, YW, DOOR_TOP, X_BAY, YW + 0.3, SOFFIT)
    # plain soffit behind it, with faint false-ceiling panel joints
    box("paperandpie_white", XL, YW + 0.3, SOFFIT, X_BAY, CARPORT_BACK, F1)
    ceil = SOFFIT - 0.3
    box("paperandpie_white", XL + 0.3, YW + 0.3, ceil, X_BAY - PARA_T, CARPORT_BACK, SOFFIT)
    # a coffered grid false ceiling (ext_34left: a dark grid reads under the slab)
    cx0, cx1 = XL + 0.3, X_BAY - PARA_T
    y = YW + 0.9
    while y < CARPORT_BACK - 0.2:
        box("paperandpie_coffer", cx0, y - 0.04, ceil - 0.12, cx1, y + 0.04, ceil)
        y += 0.9
    x = cx0 + 0.45
    while x < cx1 - 0.1:
        box("paperandpie_coffer", x - 0.04, YW + 0.3, ceil - 0.12, x + 0.04, CARPORT_BACK, ceil)
        x += 0.9
    _downlights(kit, (-6.0,), (-3.2, 1.2), ceil, power=6.0)
    _light(kit, "area_neutral", -6.0, -1.0, ceil - 0.1, 30.0, 2.0)  # cool-white tube light, not the warm cafe
    # back wall and the cafe's side wall along the carport; the left side stays open
    box("paperandpie_white", XL, CARPORT_BACK, 0.0, X_BAY, CARPORT_BACK + 0.25, SOFFIT)
    box("paperandpie_white", X_BAY - PARA_T, YW, 0.0, X_BAY, CARPORT_BACK, SOFFIT)
    box("paperandpie_white", XL, YW, SOFFIT - 0.45, XL + 0.3, CARPORT_BACK, SOFFIT)  # edge beam
    box("paperandpie_white", XL, CARPORT_BACK - 3.0, 0.0, XL + 0.3, CARPORT_BACK, SOFFIT)  # back pier
    # the low white boundary wall running left from the column along the footpath
    box("paperandpie_white", -FOOTPRINT[0] / 2 + 0.2, YS - 0.1, 0.0, X_COL - 0.1, YS + 0.12, 1.05)
    _stool(kit, X_COL + 1.2, Y_STEP0 + 0.7)
    # CCTV cameras: under the slab by the column, and at the top right corner of the fascia
    _cctv(kit, X_COL + 0.45, YS + 0.5, SOFFIT, 30)
    _cctv(kit, XR - 0.35, YS + 0.4, F2_SOFFIT, -30)


def _stool(kit, x, y):
    """The steel stool / side table standing on the driveway edge (street photos)."""
    kit.cyl("steel", x, y, 0.6, 0.2, 0.025, segs=18)
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        kit.segment("steel", (x + math.cos(a) * 0.2, y + math.sin(a) * 0.2, 0.0),
                    (x + math.cos(a) * 0.15, y + math.sin(a) * 0.15, 0.6), 0.018, 0.018)
    kit.cyl("steel", x, y, 0.25, 0.17, 0.012, segs=14)


def _cctv(kit, x, y, z, rot):
    with kit.at(x, y, rot, z=z):
        kit.box("paperandpie_cctv", -0.03, -0.03, -0.12, 0.03, 0.03, 0.0)
        kit.box("paperandpie_cctv", -0.06, -0.2, -0.2, 0.06, 0.06, -0.1)
        kit.box("paperandpie_frame", -0.04, -0.21, -0.18, 0.04, -0.2, -0.12)


# --------------------------------------------------------- ground floor ---
def _ground_floor(kit, rng):
    box = kit.box
    # the white wall with the emblem, the door, and the short wall to the open room
    box("paperandpie_white", X_BAY, YW, FFL, DOOR_X[0], YW + 0.3, SOFFIT)
    box("paperandpie_white", DOOR_X[1], YW, FFL, X_ROOM[0], YW + 0.3, SOFFIT)
    box("paperandpie_white", DOOR_X[0], YW, DOOR_TOP, DOOR_X[1], YW + 0.3, SOFFIT)
    box("paperandpie_granite", X_BAY, YW - 0.02, FFL, DOOR_X[0], YW, FFL + 0.1)  # dark skirting
    _entrance(kit)
    _interior(kit, rng)
    # the slab over landing / terrace with a row of warm downlights in its soffit
    box("paperandpie_white", XL, YS + 0.3, SOFFIT, XR, YW + 0.3, F1)
    _downlights(kit, (-6.6, -3.4, 0.0, 3.4, 6.6), (YS + 0.75,), SOFFIT, power=26.0)  # a sparse row (ext_34right)


def _entrance(kit):
    x0, x1 = DOOR_X
    y = YW + 0.12
    side = 0.42
    kit.box("paperandpie_glass", x0, y - 0.01, FFL, x1, y + 0.01, DOOR_TOP)
    for x in (x0, x0 + side, (x0 + x1) / 2, x1 - side, x1):
        kit.box("paperandpie_frame", x - 0.03, y - 0.05, FFL, x + 0.03, y + 0.05, DOOR_TOP)
    for z in (FFL, DOOR_TOP - 0.06):
        kit.box("paperandpie_frame", x0, y - 0.05, z, x1, y + 0.05, z + 0.06)
    for x in ((x0 + x1) / 2 - 0.1, (x0 + x1) / 2 + 0.1):  # long bar pulls
        kit.box("paperandpie_frame", x - 0.013, y - 0.11, FFL + 0.8, x + 0.013, y - 0.08, FFL + 2.0)


def _chair(kit, x, y, z, rot):
    """Low teak lounge chair with a cream seat pad (the IndianStory furniture)."""
    with kit.at(x, y, rot, z=z):
        for dx, dy in ((-0.27, -0.25), (0.27, -0.25), (-0.27, 0.25), (0.27, 0.25)):
            kit.segment("paperandpie_wood", (dx, dy, 0.0), (dx, dy, 0.42), 0.035, 0.035)
        kit.box("paperandpie_cushion", -0.28, -0.28, 0.4, 0.28, 0.26, 0.48)
        kit.box("paperandpie_cushion", -0.26, 0.2, 0.48, 0.26, 0.28, 0.82)
        for dx in (-0.3, 0.3):
            kit.box("paperandpie_wood", dx - 0.025, -0.25, 0.6, dx + 0.025, 0.28, 0.64)


def _table(kit, x, y, z, r=0.42):
    kit.cyl("paperandpie_table_top", x, y, z + 0.72, r, 0.035, segs=18)
    kit.cyl("paperandpie_frame", x, y, z, 0.03, 0.72, segs=6)
    for a in (0.0, 2.1, 4.2):
        kit.segment("paperandpie_frame", (x, y, z + 0.02), (x + math.cos(a) * 0.3, y + math.sin(a) * 0.3, z), 0.025,
                    0.025)


def _pendant(kit, x, y, ceiling, drop=0.9):
    """A recessed downlight where a pendant would hang (the photos show downlights, no globes)."""
    del drop
    _downlights(kit, (x,), (y,), ceiling, power=8.0)


def _cone_pendant(kit, x, y, ceiling, drop):
    """Small dark metal cone pendant on a thin cord, warm bulb glowing under the rim."""
    z = ceiling - drop
    kit.segment("paperandpie_frame", (x, y, ceiling), (x, y, z + 0.2), 0.004, 0.004)
    kit.cyl("paperandpie_pendant", x, y, z, 0.16, 0.2, segs=14, r_top=0.03)
    kit.cyl("paperandpie_cove", x, y, z + 0.01, 0.12, 0.01, segs=12)
    _light(kit, "point", x, y, z - 0.03, 10.0, 0.04)


def _interior(kit, rng):
    """What shows through the door (IndianStory photo): a white stair climbing away on the left,
    a dark service door and menu boards on the back wall, the pastry counter on the right, teak
    tables and recessed downlights in between."""
    box = kit.box
    back = YW + 6.0
    box("paperandpie_floor", X_BAY, YW + 0.3, FFL, XR - 0.3, YB - 0.2, FFL + 0.02)
    ceil = SOFFIT - 0.25
    box("paperandpie_white", X_BAY, YW + 0.3, ceil, X_ROOM[0], YB - 0.2, SOFFIT)
    _downlights(kit, (-3.0, -1.2, 0.6), (YW + 1.4, YW + 3.4, YW + 5.2), ceil, power=9.0)
    _light(kit, "area", -0.6, YW + 3.0, ceil - 0.05, 45.0, 2.5)
    box("paperandpie_interior_wall", X_BAY, back, FFL, X_ROOM[0], back + 0.2, ceil)
    box("paperandpie_interior_wall", X_BAY, YW + 0.3, FFL, X_BAY + 0.2, back, ceil)
    box("paperandpie_interior_wall", X_ROOM[0] - 0.2, YW + 2.4, FFL, X_ROOM[0], back, ceil)
    # the white stair climbing away from the door on the left, black flat-bar handrail
    n = 15
    x0, x1 = -1.6, -0.55
    for k in range(n):
        y = YW + 1.3 + k * 0.28
        box("paperandpie_white", x0, y, FFL, x1, y + 0.3, FFL + (k + 1) * (F1 - FFL) / n)
    top = (x1, YW + 1.3 + n * 0.28, F1 + 0.9)
    kit.segment("paperandpie_frame", (x1, YW + 1.3, FFL + 0.95), top, 0.012, 0.04)
    for k in range(0, n, 3):
        y = YW + 1.4 + k * 0.28
        z = FFL + (k + 1) * (F1 - FFL) / n
        kit.segment("paperandpie_frame", (x1, y, z), (x1, y, z + 0.95), 0.012, 0.012)
    # dark service door and two menu boards on the back wall
    box("paperandpie_back_door", -0.35, back - 0.03, FFL, 0.55, back, FFL + 2.3)
    for bx in (-2.5, 0.8):
        box("paperandpie_menu", bx, back - 0.03, FFL + 1.5, bx + 0.9, back, FFL + 2.4)
        box("paperandpie_table_top", bx + 0.08, back - 0.035, FFL + 1.6, bx + 0.82, back - 0.03, FFL + 2.3)
    # pastry counter on the right: wood base, lit glass display case with pastries
    cx0, cx1, cy = 0.5, 2.1, YW + 4.1
    box("paperandpie_interior_warm", cx0, cy, FFL, cx1, cy + 0.7, FFL + 0.95)
    box("paperandpie_table_top", cx0 - 0.02, cy - 0.02, FFL + 0.95, cx1 + 0.02, cy + 0.72, FFL + 0.99)
    box("paperandpie_glass", cx0 + 0.05, cy + 0.05, FFL + 0.99, cx1 - 0.05, cy + 0.07, FFL + 1.35)
    box("paperandpie_cove", cx0 + 0.05, cy + 0.1, FFL + 1.34, cx1 - 0.05, cy + 0.6, FFL + 1.35)
    for i in range(7):
        px = cx0 + 0.18 + i * 0.21
        kit.cyl("paperandpie_pastry", px, cy + 0.3, FFL + 0.99, 0.07, 0.05, segs=10)
    for i in range(3):  # lit back shelving behind the counter
        z = FFL + 1.3 + i * 0.42
        box("paperandpie_shelf", cx0, back - 0.3, z, cx1 + 0.1, back, z + 0.035)
        box("paperandpie_cove", cx0, back - 0.3, z - 0.01, cx1 + 0.1, back, z)
    # teak tables and lounge chairs behind the glass
    for x, y in ((-0.3, YW + 1.4), (1.0, YW + 2.6), (-2.6, YW + 2.2)):
        _table(kit, x, y, FFL)
        _chair(kit, x - 0.72, y + 0.1, FFL, 250 + rng.uniform(-15, 15))
        _chair(kit, x + 0.72, y - 0.1, FFL, 70 + rng.uniform(-15, 15))
    for x, y in ((-0.3, YW + 1.4), (0.3, YW + 2.8), (1.3, YW + 4.0)):
        _pendant(kit, x, y, ceil, drop=0.75)
    _ph(kit, "pot_tall", 1.0, YW + 0.7, FFL, height=0.5)
    _ph(kit, "pachira_small", 1.0, YW + 0.7, FFL + 0.42, height=0.9, rot=40)
    _pot(kit, -3.4, back - 0.5, FFL, 0.22, 0.4, "pot_aged")
    _ph(kit, "pachira_small", -3.4, back - 0.5, FFL + 0.38, height=1.3, rot=120)


def _right_room(kit, rng):
    """The open-fronted seating room to the right of the door (behind the terrace parapet)."""
    x0, x1 = X_ROOM
    box = kit.box
    box("paperandpie_white", x1, YW, FFL, XR, YW + 0.3, SOFFIT)  # right pier
    box("paperandpie_white", x0, YW, DOOR_TOP, x1, YW + 0.3, SOFFIT)  # head over the opening
    ceil = SOFFIT - 0.25
    box("paperandpie_white", x0, YW + 0.3, ceil, XR - 0.3, YB - 0.2, SOFFIT)
    _downlights(kit, (3.4, 5.2, 7.0), (YW + 1.2, YW + 3.2), ceil, power=12.0)
    _light(kit, "area", (x0 + x1) / 2, YW + 3.0, ceil - 0.05, 80.0, 3.0)
    box("paperandpie_interior_wall", x0, YW + 6.0, FFL, XR - 0.3, YW + 6.2, ceil)
    box("paperandpie_interior_wall", XR - 0.5, YW + 0.3, FFL, XR - 0.3, YW + 6.0, ceil)
    # the black-framed glass box at the back (the podcast room), with lit shelves beyond
    gx0, gx1, gy = x0 + 1.2, x0 + 3.4, YW + 3.6
    box("paperandpie_glass", gx0, gy, FFL, gx1, gy + 0.02, FFL + 2.5)
    for x in (gx0, (gx0 + gx1) / 2, gx1):
        box("paperandpie_frame", x - 0.03, gy - 0.03, FFL, x + 0.03, gy + 0.05, FFL + 2.5)
    for z in (FFL + 1.1, FFL + 2.47):
        box("paperandpie_frame", gx0, gy - 0.03, z, gx1, gy + 0.05, z + 0.05)
    for i in range(3):  # lit shelving on the back wall beyond the glass box
        z = FFL + 1.0 + i * 0.5
        box("paperandpie_shelf", gx1 + 0.5, YW + 5.7, z, XR - 0.6, YW + 6.0, z + 0.04)
        box("paperandpie_cove", gx1 + 0.5, YW + 5.7, z - 0.012, XR - 0.6, YW + 6.0, z)
    for x, y in ((x0 + 0.9, YW + 1.3), (x0 + 2.6, YW + 2.1)):
        _table(kit, x, y, FFL, r=0.38)
        _chair(kit, x - 0.7, y, FFL, 270)
        _chair(kit, x + 0.7, y, FFL, 90)
    _pendant(kit, x0 + 2.2, YW + 1.7, ceil, drop=0.8)
    _ph(kit, "pot_tall", x1 - 0.4, YW + 1.0, FFL, height=0.5)
    _ph(kit, "pachira_mid", x1 - 0.4, YW + 1.0, FFL + 0.42, height=1.6, rot=200)
    _ph(kit, "pot_bowl", x0 + 0.5, YW + 3.0, FFL, height=0.4)
    _ph(kit, "anthurium_a", x0 + 0.5, YW + 3.0, FFL + 0.34, height=0.7, rot=30)


def _terrace(kit, rng):
    """Right cheek wall, the low kerbside planter, the terrace parapet with its rail, the side gate."""
    box = kit.box
    xc, xt = X_CHEEK, X_TERRACE
    # right cheek of the stair: a thick white wall, as high as the terrace parapet
    box("paperandpie_white", xc, Y_STEP0, 0.0, xc + 0.55, YW, TERRACE_TOP)
    # the low planter box along the footpath
    py0, py1 = Y_STEP0, PLANTER_BACK
    t = 0.15
    box("paperandpie_white", xc + 0.55, py0, 0.0, xt, py0 + t, PLANTER_TOP)
    box("paperandpie_white", xt - t, py0, 0.0, xt, py1, PLANTER_TOP)
    box("soil", xc + 0.55, py0 + t, 0.0, xt - t, py1, PLANTER_TOP - 0.1)
    box("paperandpie_granite", xc, py0 - 0.01, 0.0, xt, py0, 0.08)  # dark plinth line
    # terrace parapet behind the planter, a thin black rail on short posts along its top
    xs = xt - 1.6  # left end of the taller white screen at the right of the terrace (~1.6 m wide)
    box("paperandpie_white", xc + 0.55, py1, 0.0, xs, py1 + 0.2, TERRACE_TOP)
    rail_z = TERRACE_TOP + 0.16
    ry = py1 + 0.1
    kit.segment("paperandpie_rail", (2.3, ry, rail_z), (xs - 0.1, ry, rail_z), 0.03, 0.03)
    for x in (2.3, xs - 0.1):
        kit.segment("paperandpie_rail", (x, ry, TERRACE_TOP), (x, ry, rail_z), 0.022, 0.022)
    # the taller white screen at the right end of the terrace, returning back to the facade
    screen_top = FFL + 1.65
    box("paperandpie_white", xs, py1, 0.0, xt, py1 + 0.2, screen_top)
    box("paperandpie_white", xt - 0.2, py1, 0.0, xt, YW, screen_top)
    box("paperandpie_floor", xc + 0.55, py1 + 0.2, FFL, xt - 0.2, YW, FFL + 0.015)
    # the black louvred side gate right of the planter (to the side passage), on a white pier
    gx0, gx1 = xt + 0.15, XR + 0.4  # the gate spans the whole side passage (~3.4 m)
    box("paperandpie_rail", xt, GATE_Y - 0.05, 0.0, gx0, GATE_Y + 0.1, GATE_TOP)  # hinge post, no white pier
    for k in range(20):
        z = 0.12 + k * 0.122
        box("paperandpie_rail", gx0, GATE_Y, z, gx1, GATE_Y + 0.05, z + 0.06)
    for x in (gx0, (gx0 + gx1) / 2 - 0.03, gx1 - 0.07):  # stiles
        box("paperandpie_rail", x, GATE_Y - 0.02, 0.0, x + 0.07, GATE_Y + 0.08, GATE_TOP)
    box("paperandpie_rail", gx0, GATE_Y - 0.02, GATE_TOP - 0.06, gx1, GATE_Y + 0.08, GATE_TOP)
    box("paperandpie_white", gx1, Y_STEP0, 0.0, gx1 + 0.3, YW, GATE_TOP + 0.1)  # plot boundary wall
    box("pavers", xt, GATE_Y + 0.05, 0.0, gx1, YW, 0.03)  # side passage
    _planter_plants(kit, rng, xc + 0.55, xt - t, py0 + t, py1, PLANTER_TOP - 0.1)
    # silver-green shrubs in a trough behind the terrace parapet, their tops showing above it
    x = xc + 0.75
    while x < xs - 0.1:
        _ph(kit, "shrub_silver" if int(x * 10) % 2 else "shrub_silver_b", x, py1 + 0.45, FFL + 0.55,
            height=rng.uniform(1.45, 1.75), rot=rng.uniform(0, 360))
        if int(x * 10) % 2:  # a fuller silver-green mass so the hedge reads above the parapet
            _broadleaf(kit, rng, x, py1 + 0.5, FFL + 0.6, 1.3, ("paperandpie_silver_leaf", "paperandpie_dusty_miller",
                                                                 "paperandpie_leaf_mid"), n=9, width=0.45, spread=0.5)
        x += rng.uniform(0.3, 0.38)


def _planter_plants(kit, rng, x0, x1, y0, y1, z):
    """Tall arching heliconia / canna along the back spilling forward over the wall, a lower row of
    calathea, fern and trailing stems hanging over the front edge."""
    x = x0 + 0.3
    while x < x1 - 0.25:
        _paddle_plant(kit, rng, x, y1 - 0.4 + rng.uniform(-0.15, 0.15), z, rng.uniform(1.2, 1.8),
                      n=rng.randint(7, 10), kind="heliconia", front=True)
        x += rng.uniform(0.3, 0.42)
    # a pink-purple ti clump at the door end of the planter (w_2)
    _cordyline(kit, rng, x0 + 0.35, y1 - 0.55, z, 1.3, pink=True)
    x = x0 + 0.4
    front = ("calathea_a", "fern_b", "calathea_b", "fern_c", "shrub_green", "fern_b", "calathea_a", "fern_c",
             "calathea_b", "shrub_green")
    k = 0
    while x < x1 - 0.3:
        name = front[k % len(front)]
        h = rng.uniform(0.55, 0.8) if name.startswith("calathea") else rng.uniform(0.45, 0.65)
        _ph(kit, name, x, y0 + 0.45 + rng.uniform(-0.1, 0.1), z, height=h, rot=rng.uniform(0, 360))
        if k % 2 == 0:
            _trailing(kit, rng, x + 0.2, y0 + 0.12, z + 0.05, 0.55)
        x += rng.uniform(0.4, 0.6)
        k += 1
    _ph(kit, "anthurium_dark", x1 - 0.6, y1 - 0.5, z, height=0.95, rot=210)


# ---------------------------------------------------------- slab + signs ---
def _slab_and_signs(kit):
    box = kit.box
    box("paperandpie_white", XL, YS, SOFFIT, XR, YS + 0.3, BAND_TOP)  # the sign band / parapet
    box("paperandpie_white", XL - 0.02, YS - 0.02, BAND_TOP - 0.05, XR + 0.02, YS + 0.3, BAND_TOP)  # coping
    data = json.loads(kit.sign("logo3d.json", "paperandpie").read_text())
    band_mid = (SOFFIT + BAND_TOP) / 2 + 0.02
    # PAPER & PIE: stand-off dark bronze reverse-channel letters with a tight warm-white (~3000 K) LED halo on the band
    width = 2.9
    height = width / data["word"]["aspect"]
    wx = -1.1 - width / 2
    wz = band_mid - height / 2
    _halo(kit, "tex_word_halo.png", wx, wz, width, height, HALO_WORD, YS, strength=2.0)
    with kit.at(wx, YS - 0.04, z=wz, scale=width):
        kit.mesh_object("paperandpie_logo_word", data["word"]["verts"], data["word"]["faces"],
                        "paperandpie_logo")
    # the Kannada name at the left end and "— CAFE —" at the right end, flat dark lettering
    kw = 2.1
    kh = kw * 323 / 1735
    kit.decal(kit.sign("tex_kannada.png", "paperandpie"), (-7.2, YS - 0.012, band_mid - kh / 2),
              (-7.2 + kw, YS - 0.012, band_mid - kh / 2), kh, rough=0.6)
    cw = 1.55
    ch = cw * 212 / 1179
    kit.decal(kit.sign("tex_cafe.png", "paperandpie"), (6.95 - cw, YS - 0.012, band_mid - ch / 2),
              (6.95, YS - 0.012, band_mid - ch / 2), ch, rough=0.6)
    # the emblem on the wall left of the door
    size = 0.78  # the diamond reads about a third of the door width (w_2)
    ex, ez = -2.75 - size / 2, FFL + 1.75 - size / 2
    _halo(kit, "tex_emblem_halo.png", ex, ez, size, size / data["emblem"]["aspect"], HALO_EMBLEM, YW,
          strength=1.9)
    with kit.at(ex, YW - 0.04, z=ez, scale=size):
        kit.mesh_object("paperandpie_logo_emblem", data["emblem"]["verts"], data["emblem"]["faces"],
                        "paperandpie_logo")


def _halo(kit, tex, x, z, w, h, grow, wall_y, strength):
    hw, hh = w * grow[0], h * grow[1]
    hx, hz = x - (hw - w) / 2, z - (hh - h) / 2
    kit.decal(kit.sign(tex, "paperandpie"), (hx, wall_y - 0.006, hz), (hx + hw, wall_y - 0.006, hz), hh,
              emission=strength, rough=0.9)


# ----------------------------------------------------------- upper floors ---
def _window(kit, x0, x1, y, z0, z1, mullions):
    """Black-framed sliding window: glass, outer frame, sliding mullions (doubled rails)."""
    kit.box("paperandpie_glass", x0, y - 0.01, z0, x1, y + 0.01, z1)
    fw = 0.05
    for x in (x0, x1):
        kit.box("paperandpie_frame", x - fw, y - 0.05, z0, x + fw, y + 0.05, z1)
    for z in (z0, z1 - 0.08):
        kit.box("paperandpie_frame", x0, y - 0.05, z, x1, y + 0.05, z + 0.08)
    for x in mullions:
        kit.box("paperandpie_frame", x - 0.035, y - 0.06, z0, x + 0.035, y - 0.01, z1)
        kit.box("paperandpie_frame", x - 0.035, y + 0.01, z0, x + 0.035, y + 0.06, z1)


FIRST_WINDOWS = ((-7.2, -4.0, (-4.9,)), (-3.6, 1.3, (0.5,)), (2.3, 5.3, (3.3,)))


def _first_floor(kit, rng):
    box = kit.box
    head = F1_HEAD
    box("paperandpie_white", XL, YS + 0.3, F1 - 0.05, XR, Y1, F1)  # balcony floor
    edges = [XL]
    for x0, x1, mull in FIRST_WINDOWS:
        _window(kit, x0, x1, Y1, F1, head, mull)
        edges += [x0, x1]
    edges.append(XR)
    for a, b in zip(edges[::2], edges[1::2]):
        box("paperandpie_white", a, Y1, F1, b, Y1 + 0.3, F2_SOFFIT)
    for x0, x1, _ in FIRST_WINDOWS:
        box("paperandpie_white", x0, Y1, head, x1, Y1 + 0.3, F2_SOFFIT)
    # the lit interior: floor, a higher ceiling with downlights and pendants, warm back wall
    ceil = head + 0.45
    box("paperandpie_floor", XL + 0.3, Y1 + 0.3, F1, XR - 0.3, YB - 0.3, F1 + 0.02)
    box("paperandpie_white", XL + 0.3, Y1 + 0.6, ceil, XR - 0.3, YB - 0.3, ceil + 0.1)
    _downlights(kit, (-6.0, -3.8, -1.6, 0.6, 2.8, 5.0), (Y1 + 1.0, Y1 + 3.3), ceil, power=6.0)
    _light(kit, "area", -3.0, Y1 + 3.0, ceil - 0.05, 14.0, 4.0)
    _light(kit, "area", 3.0, Y1 + 3.0, ceil - 0.05, 9.0, 3.0)
    box("paperandpie_interior_warm", XL + 0.3, Y1 + 5.2, F1, XR - 0.3, Y1 + 5.4, ceil)  # warm timber back wall
    for x0 in (-7.0, -1.5):  # lit open shelving on the back wall
        for i in range(3):
            z = F1 + 1.0 + i * 0.45
            box("paperandpie_shelf", x0, Y1 + 4.95, z, x0 + 2.4, Y1 + 5.2, z + 0.035)
            box("paperandpie_cove", x0, Y1 + 4.95, z - 0.01, x0 + 2.4, Y1 + 5.2, z)
    for x, y in ((-6.2, Y1 + 2.0), (-2.4, Y1 + 2.5), (0.6, Y1 + 1.8), (3.9, Y1 + 2.2)):
        _table(kit, x, y, F1, r=0.4)
        _chair(kit, x - 0.7, y, F1, 270)
        _chair(kit, x + 0.7, y, F1, 90)
    for x, y in ((-6.2, Y1 + 2.0), (-2.4, Y1 + 2.5), (0.6, Y1 + 1.8), (3.9, Y1 + 2.2)):
        _cone_pendant(kit, x, y, ceil, 1.05)
    _ph(kit, "pot_tall", -3.9, Y1 + 1.0, F1, height=0.5)
    _ph(kit, "pachira_small", -3.9, Y1 + 1.0, F1 + 0.42, height=1.4, rot=60)
    _ph(kit, "pot_bowl", 5.0, Y1 + 1.0, F1, height=0.4)
    _ph(kit, "calathea_a", 5.0, Y1 + 1.0, F1 + 0.33, height=0.55, rot=10)
    # the full-width black handrail on the band's coping, on slim posts
    rail_z = BAND_TOP + 0.25
    ry = YS + 0.18
    kit.segment("paperandpie_rail", (XL + 0.05, ry, rail_z), (XR - 0.05, ry, rail_z), 0.035, 0.03)
    x = XL + 0.1
    while x <= XR:
        kit.segment("paperandpie_rail", (x, ry, BAND_TOP), (x, ry, rail_z), 0.022, 0.022)
        x += 1.7
    _balcony_plants(kit, rng)
    # the slab edge over the balcony (the white fascia above the windows) with downlights
    box("paperandpie_white", XL, YS, F2_SOFFIT, XR, Y1, F2)
    _downlights(kit, (-7.6, -5.6, -3.4, -1.2, 1.0, 3.2, 5.4, 7.6), (YS + 0.45,), F2_SOFFIT, power=14.0)
    # small black surface spot cans on the top fascia, aimed down the upper glazing (w_2 top edge)
    for x in (-6.6, -4.5, -2.3, -0.1, 2.1, 4.3, 6.5):
        kit.cyl("paperandpie_frame", x, Y1 - 0.35, F2_SOFFIT - 0.03, 0.012, 0.03, segs=6)
        kit.cyl("paperandpie_frame", x, Y1 - 0.35, F2_SOFFIT - 0.16, 0.045, 0.13, segs=10)


def _balcony_plants(kit, rng):
    """Potted plants along the balcony behind the band; their pots sit hidden behind the parapet
    and the crowns rise above the rail, spaced unevenly as in the photos."""
    y = YS + 0.8
    z = F1
    pots = (
        (-7.7, "cordyline", 1.0), (-5.6, "palm", 1.3), (-3.1, "shrub_green", 1.0), (-1.2, "pachira_small", 1.25),
        (0.9, "calathea_a", 0.8), (1.7, "pachira_mid", 1.6), (4.4, "anthurium_a", 0.8), (6.9, "pachira_small", 1.2),
    )
    for x, kind, h in pots:
        top = _pot(kit, x, y, z, 0.26, 0.45, rng.choice(("pot_pale", "pot_weathered", "pot_aged")))
        if kind == "cordyline":
            _cordyline(kit, rng, x, y, top, h)
        elif kind == "palm":
            _palm(kit, rng, x, y, top, h)
        else:
            _ph(kit, kind, x, y, top, height=h, rot=rng.uniform(0, 360))


def _second_floor(kit, rng):
    """Set-back top floor: white wall with three windows, behind a glass balustrade."""
    box = kit.box
    box("paperandpie_white", XL, YS, F2 - 0.02, XR, Y2, F2)  # terrace floor over the slab
    win_lo, win_hi = F2 + 0.9, ROOF - 0.4
    windows = ((-6.8, -3.4), (-1.9, 2.1), (3.4, 6.8))
    for x0, x1 in windows:
        _window(kit, x0, x1, Y2, win_lo, win_hi, ((x0 + x1) / 2,))
    edges = [XL] + [x for pair in windows for x in pair] + [XR]
    for a, b in zip(edges[::2], edges[1::2]):
        box("paperandpie_white", a, Y2, F2, b, Y2 + 0.3, ROOF)
    for x0, x1 in windows:
        box("paperandpie_white", x0, Y2, F2, x1, Y2 + 0.3, win_lo)
        box("paperandpie_white", x0, Y2, win_hi, x1, Y2 + 0.3, ROOF)
    box("paperandpie_white", XL + 0.3, Y2 + 0.3, ROOF - 0.3, XR - 0.3, YB - 0.3, ROOF - 0.2)
    _downlights(kit, (-5.6, 0.1, 5.3), (Y2 + 1.2,), ROOF - 0.3, power=10.0)
    box("paperandpie_interior_warm", XL + 0.3, Y2 + 3.5, F2, XR - 0.3, Y2 + 3.7, ROOF - 0.3)
    # frameless structural-glass balustrade in a dark base channel (no posts, no cap: ext_34right top left)
    box("paperandpie_glass_rail", XL + 0.1, YS + 0.08, F2, XR - 0.1, YS + 0.1, F2 + 1.1)
    box("paperandpie_rail", XL + 0.1, YS + 0.04, F2, XR - 0.1, YS + 0.14, F2 + 0.07)
    box("paperandpie_white", XL, Y2 - 0.6, ROOF, XR, YB, ROOF_TOP)  # roof slab, a short eave
    box("paperandpie_white", XL, Y2 - 0.6, ROOF_TOP, XR, Y2 - 0.4, PARAPET_TOP)
    box("paperandpie_white", XL, YB - 0.2, ROOF_TOP, XR, YB, PARAPET_TOP)
    box("paperandpie_white", XL, Y2 - 0.6, ROOF_TOP, XL + 0.2, YB, PARAPET_TOP)
    box("paperandpie_white", XR - 0.2, Y2 - 0.6, ROOF_TOP, XR, YB, PARAPET_TOP)
    # plain white side and back walls
    for x0, x1 in ((XL, XL + 0.3), (XR - 0.3, XR)):
        box("white_plaster", x0, YW + 0.3, FFL, x1, YB, F1)
        box("white_plaster", x0, Y1, F1, x1, YB, F2)
        box("white_plaster", x0, Y2, F2, x1, YB, ROOF)
    box("white_plaster", XL, YB - 0.3, 0.0, XR, YB, F2)


def _roof(kit):
    _hero.materials(kit)
    z = ROOF_TOP
    olive = _hero.paint(kit, "pp_olive", "#5B6B2E")
    cream = _hero.paint(kit, "pp_cream", "#F2E9D2")
    deep = _hero.paint(kit, "pp_deep", "#46531F")
    _hero.wrap_band(kit, XL, Y2 - 0.6, XR, YB, ROOF_TOP, PARAPET_TOP, olive, proud=0.1)  # olive crown
    # utilities on the narrow strip between the pavilion and the roof panel
    for i, y in enumerate((-5.4, -4.3, -3.2)):
        parts.ac_unit(-2.9, y, z, size=0.9, seed=i)
    parts.sintex(-3.0, 8.4, z)
    kit.box("hero_brick", -7.6, 6.3, z, -4.9, 9.6, z + 2.4)  # stair headroom in brick
    kit.box(cream, -7.7, 6.2, z + 2.4, -4.8, 9.7, z + 2.55)

    # glass orangery pavilion on the far half: brick plinth, olive frame, scalloped cream cornice
    ax0, ax1, ay0, ay1 = -7.4, -3.7, -5.2, 5.0
    kit.box("hero_brick", ax0, ay0, z, ax1, ay1, z + 0.9)
    kit.box("hero_glass_dark", ax0 + 0.05, ay0 + 0.05, z + 0.9, ax1 - 0.05, ay1 - 0.05, z + 3.6)
    n = 6
    for k in range(n + 1):
        y = ay0 + (ay1 - ay0) * k / n
        kit.box(olive, ax0 - 0.08, y - 0.1, z + 0.9, ax1 + 0.08, y + 0.1, z + 3.6)
    for x in (ax0, (ax0 + ax1) / 2, ax1):
        kit.box(olive, x - 0.1, ay0 - 0.05, z + 0.9, x + 0.1, ay1 + 0.05, z + 3.6)
    kit.box(olive, ax0 - 0.3, ay0 - 0.3, z + 3.6, ax1 + 0.3, ay1 + 0.3, z + 3.95)
    ns = 12
    for k in range(ns):
        y = ay0 - 0.3 + (ay1 - ay0 + 0.6) * (k + 0.5) / ns
        kit.cyl(cream if k % 2 else olive, ax1 + 0.3, y, z + 3.5, 0.42, 0.45, segs=10, axis="X")
    kit.box(deep, ax0 - 0.1, ay0, z + 3.95, ax1 + 0.1, ay1, z + 4.3)
    kit.box(cream, ax0 + 0.6, ay0 + 0.6, z + 4.3, ax1 - 0.6, ay1 - 0.6, z + 4.4)
    _hero.planter_box(kit, ax1 + 0.1, ay0, ax1 + 0.9, ay1, z, h=0.5, mat=olive, seed=3)

    # striped cafe awning over the camera-side (+x) crown face, with a brick band below it
    kit.box("hero_brick", XR, Y2 - 0.6, F2, XR + 0.08, YB, ROOF - 1.4)
    ny = 16
    for k in range(ny):
        y = Y2 - 0.6 + (YB - Y2 + 0.6) * (k + 0.5) / ny
        w = (YB - Y2 + 0.6) / ny - 0.02
        kit.segment(cream if k % 2 else olive, (XR, y, ROOF - 0.3), (XR + 1.7, y, ROOF - 1.35), w, 0.07)
    kit.box(cream, XR + 1.62, Y2 - 0.6, ROOF - 1.45, XR + 1.74, YB, ROOF - 1.15)

    # roof: the full lockup ONCE, white on olive inside a thick cream border
    kit.box(cream, -2.0, -6.2, z + 0.02, 7.9, 9.8, z + 0.08)
    kit.box(olive, -1.1, -5.3, z + 0.08, 7.0, 8.9, z + 0.12)
    _hero.roof_logo(kit, HERO_SIGNS / "hero_logo_white.png", 2.95, 1.8, 7.0, 13.6, z + 0.12)
    # far-edge board: the emblem alone, big, standing above the pavilion
    _hero.roof_sign(kit, HERO_SIGNS / "hero_emblem_white.png", -7.9, 0.0, z, 6.4, legs=4.2,
                    panel=olive, frame=deep, pad=0.5, tilt_deg=20.0)


# ------------------------------------------------------------- planting ---
def _blade(kit, mat, base, d, length, width, droop, shape="paddle", segs=5, fold=0.2):
    """One smooth leaf blade: a curved spine, an elliptic / lanceolate outline and a folded midrib.
    (segs * 4 - 2 triangles, smooth shaded)."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    d = d.normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    up = side.cross(d).normalized()
    if up.z < 0:
        up = -up
    rows = []
    for i in range(segs + 1):
        t = i / segs
        p = base + d * (length * t) + Vector((0, 0, -droop * t * t))
        if shape == "strap":
            w = math.sin(math.pi * min(1.0, t ** 0.7)) ** 0.7
        elif shape == "leaflet":
            w = math.sin(math.pi * t) ** 0.8
        else:
            w = math.sin(math.pi * t) ** 0.55
        w = max(w, 0.08) * width
        rows.append((p - side * w, p + up * (w * fold), p + side * w))
    tip = bm.verts.new(m @ (base + d * length + Vector((0, 0, -droop))))
    verts = [[bm.verts.new(m @ q) for q in row] for row in rows[:-1]]
    for i in range(len(verts) - 1):
        a, b = verts[i], verts[i + 1]
        for j in range(2):
            bm.faces.new((a[j], a[j + 1], b[j + 1], b[j])).smooth = True
    last = verts[-1]
    bm.faces.new((last[0], last[1], tip)).smooth = True
    bm.faces.new((last[1], last[2], tip)).smooth = True


def _paddle_plant(kit, rng, x, y, z, height, n=6, kind="heliconia", front=False):
    """Heliconia / canna (upright paddles on short sheaths) or strelitzia (paddles on long stalks).
    front=True arches most blades toward the street (-y) so they spill over a planter wall."""
    mats = ("paperandpie_leaf_mid", "paperandpie_leaf_light", "paperandpie_leaf_dark", "paperandpie_leaf_young")
    if front:  # the kerb planter: arching lanceolate blades, a mixed mid / dark / lime green (w_2, ext_front_day)
        mats = ("paperandpie_leaf_mid", "paperandpie_leaf_light", "paperandpie_leaf_dark", "paperandpie_leaf_lime",
                "paperandpie_leaf_young")
    for i in range(n):
        if front and i % 3:
            a = -math.pi / 2 + rng.uniform(-1.1, 1.1)
            lean = rng.uniform(0.45, 0.9)
        else:
            a = i / n * math.tau + rng.uniform(-0.5, 0.5)
            lean = rng.uniform(0.15, 0.5)
        stalk = height * (rng.uniform(0.45, 0.65) if kind == "strelitzia" else rng.uniform(0.2, 0.4))
        top = Vector((x + math.cos(a) * lean * stalk * 0.6, y + math.sin(a) * lean * stalk * 0.6, z + stalk))
        kit.segment("paperandpie_stem", (x, y, z), tuple(top), 0.016, 0.016)
        d = Vector((math.cos(a) * (lean + 0.1), math.sin(a) * (lean + 0.1), 1.0))
        length = height - stalk + rng.uniform(-0.1, 0.1) * height
        width = length * (0.2 if kind == "strelitzia" else (0.1 if front else 0.14))
        droop = length * (rng.uniform(0.3, 0.6) if front else rng.uniform(0.15, 0.4))
        _blade(kit, rng.choice(mats), top, d, length, width, droop, segs=6, fold=0.18)


def _broadleaf(kit, rng, x, y, z, height, mats, n=12, width=0.5, spread=0.45):
    """Caladium / alocasia / croton clump: broad ovate blades on arching petioles."""
    for i in range(n):
        a = i / n * math.tau + rng.uniform(-0.4, 0.4)
        stalk = height * rng.uniform(0.35, 0.6)
        out = spread * rng.uniform(0.3, 1.0)
        top = Vector((x + math.cos(a) * out * stalk, y + math.sin(a) * out * stalk, z + stalk))
        kit.segment("paperandpie_stem", (x, y, z), tuple(top), 0.012, 0.012)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(0.2, 0.9)))
        length = height * rng.uniform(0.35, 0.5)
        _blade(kit, rng.choice(mats), top, d, length, length * width, length * rng.uniform(0.2, 0.45), segs=4,
               fold=0.12)


def _caladium(kit, rng, x, y, z, height):
    _broadleaf(kit, rng, x, y, z, height, ("paperandpie_caladium", "paperandpie_caladium",
                                           "paperandpie_caladium_vein", "paperandpie_leaf_dark"), n=14)


def _alocasia(kit, rng, x, y, z, height):
    _broadleaf(kit, rng, x, y, z, height, ("paperandpie_silver_leaf", "paperandpie_silver_leaf",
                                           "paperandpie_leaf_dark"), n=8, width=0.55, spread=0.6)


def _croton(kit, rng, x, y, z, height):
    _broadleaf(kit, rng, x, y, z, height, ("paperandpie_croton_gold", "paperandpie_croton_rust",
                                           "paperandpie_leaf_dark", "paperandpie_croton_gold"), n=16, width=0.32,
               spread=0.35)


def _trailing(kit, rng, x, y, z, length):
    """Trailing stems (pothos / wandering jew) hanging over a pot or planter lip toward -y."""
    for _ in range(3):
        dx = rng.uniform(-0.2, 0.2)
        pts = [Vector((x + dx, y, z))]
        for i in range(1, 5):
            t = i / 4
            pts.append(Vector((x + dx + rng.uniform(-0.05, 0.05), y - 0.12 * t, z - length * t * t)))
        for p, q in zip(pts, pts[1:]):
            kit.segment("paperandpie_stem", tuple(p), tuple(q), 0.008, 0.008)
            d = Vector((rng.uniform(-1, 1), -0.6, rng.uniform(-0.3, 0.3)))
            _blade(kit, "paperandpie_trail", q, d, 0.09, 0.04, 0.02, segs=2, fold=0.0)


def _pot(kit, x, y, z, r, h, kind="pot_weathered"):
    """Procedural round-bellied glazed pot: narrow foot swelling to a belly, tucked shoulder, rolled
    rim, soil."""
    mat = f"paperandpie_{kind}"
    kit.cyl(mat, x, y, z, r * 0.62, h * 0.5, segs=16, r_top=r * 1.05)
    kit.cyl(mat, x, y, z + h * 0.5, r * 1.05, h * 0.38, segs=16, r_top=r * 0.84)
    kit.cyl(mat, x, y, z + h * 0.86, r * 0.9, h * 0.1, segs=16)
    kit.cyl("soil", x, y, z + h * 0.9, r * 0.82, h * 0.05, segs=12)
    return z + h * 0.95


def _cordyline(kit, rng, x, y, z, height, pink=False):
    """Red ti plant: one to three canes, each topped by a rosette of arching burgundy straps."""
    mats = ("paperandpie_cord_dark", "paperandpie_cord_red", "paperandpie_cord_red")
    if pink:
        mats = ("paperandpie_cord_red", "paperandpie_cord_pink", "paperandpie_cord_pink", "paperandpie_leaf_dark")
    for _ in range(rng.randint(2, 3)):
        cx, cy = x + rng.uniform(-0.12, 0.12), y + rng.uniform(-0.12, 0.12)
        ch = height * rng.uniform(0.3, 0.55)
        kit.segment("paperandpie_cane", (x, y, z), (cx, cy, z + ch), 0.02, 0.02)
        for i in range(11):
            a = i / 11 * math.tau + rng.uniform(-0.3, 0.3)
            d = Vector((math.cos(a), math.sin(a), rng.uniform(0.5, 2.2)))
            length = height * rng.uniform(0.38, 0.55)
            _blade(kit, rng.choice(mats), Vector((cx, cy, z + ch)), d, length, length * 0.12,
                   length * rng.uniform(0.1, 0.35), shape="strap", segs=5, fold=0.25)


def _palm(kit, rng, x, y, z, height):
    """Areca / rhapis palm: arching fronds of narrow leaflets on thin rachises."""
    mats = ("paperandpie_palm", "paperandpie_palm_light", "paperandpie_leaf_mid")
    for f in range(7):
        a = f / 7 * math.tau + rng.uniform(-0.3, 0.3)
        out = Vector((math.cos(a), math.sin(a), 0.0))
        rise = height * rng.uniform(0.7, 1.0)
        reach = height * rng.uniform(0.35, 0.55)
        pts = []
        for i in range(7):
            t = i / 6
            pts.append(Vector((x, y, z)) + out * (reach * t) + Vector((0, 0, rise * math.sin(t * math.pi * 0.62))))
        for p, q in zip(pts, pts[1:]):
            kit.segment("paperandpie_stem", tuple(p), tuple(q), 0.012, 0.012)
        for i in range(2, 6):
            p, q = pts[i], pts[i + 1]
            for k in range(3):
                c = p + (q - p) * (k / 3)
                along = (q - p).normalized()
                side = along.cross(Vector((0, 0, 1))).normalized()
                for s in (-1, 1):
                    d = side * s + along * 0.6 + Vector((0, 0, -0.25))
                    length = height * 0.22 * (1.1 - 0.12 * (i - 2))
                    _blade(kit, rng.choice(mats), c, d, length, 0.018, length * 0.3, shape="leaflet", segs=2,
                           fold=0.0)


def _landing_plants(kit, rng):
    """A stepped cluster of weathered terracotta pots against the left parapet (ext_34right, w_2):
    silver dusty-miller and lavender-grey shrubs, a tall umbrella tree under the emblem, trailing
    ferns, one dark ti plant; pots climb down the two upper treads and a big one sits on the footpath.
    The burgundy caladium / cordyline spills over the right terrace corner by the door."""
    _ph(kit, "pot_tall", -3.45, YW - 0.5, FFL, height=0.55, rot=15)
    _ph(kit, "pachira_tall", -3.45, YW - 0.5, FFL + 0.47, height=2.4, rot=200)
    # the landing cluster, tight against the parapet (x -4.1 .. -2.4)
    cluster = ((-3.95, Y_LANDING + 1.25, 0.24, 0.42, "pot_mossy", "silver", 0.8),
               (-3.3, Y_LANDING + 1.1, 0.26, 0.46, "pot_aged", "silver_b", 0.85),
               (-2.65, Y_LANDING + 1.3, 0.22, 0.4, "pot_weathered", "silver", 0.75),
               (-3.85, Y_LANDING + 0.55, 0.2, 0.36, "pot_pale", "cordyline", 0.9),
               (-3.15, Y_LANDING + 0.4, 0.21, 0.36, "pot_weathered", "silver_b", 0.65),
               (-2.55, Y_LANDING + 0.55, 0.18, 0.32, "pot_mossy", "fern_b", 0.5))
    for x, y, r, h, pot, plant, ph in cluster:
        top = _pot(kit, x, y, FFL, r, h, pot)
        if plant == "cordyline":
            _cordyline(kit, rng, x, y, top, ph)
        elif plant.startswith("silver"):
            _dusty_shrub(kit, rng, x, y, top, ph, "shrub_silver" if plant == "silver" else "shrub_silver_b")
        else:
            _ph(kit, plant, x, y, top, height=ph, rot=rng.uniform(0, 360))
        if pot == "pot_mossy":
            _trailing(kit, rng, x, y - r, top, 0.3)
    # pots stepping down the two upper treads beside the parapet, and a big one on the footpath
    for k, pot, r, h, plant, ph in ((3, "pot_aged", 0.2, 0.36, "silver", 0.6), (2, "pot_weathered", 0.19, 0.34,
                                                                                  "fern_c", 0.5)):
        y = Y_STEP0 + k * TREAD + TREAD / 2
        x = _stair_left(y) + 0.28
        top = _pot(kit, x, y, (k + 1) * RISE, r, h, pot)
        if plant == "silver":
            _dusty_shrub(kit, rng, x, y, top, ph, "shrub_silver")
        else:
            _ph(kit, plant, x, y, top, height=ph, rot=rng.uniform(0, 360))
        _trailing(kit, rng, x, y - r, top, 0.3)
    x, y = _stair_left(Y_STEP0) - 0.55, Y_STEP0 + 0.4
    top = _pot(kit, x, y, 0.0, 0.3, 0.55, "pot_mossy")
    _ph(kit, "shrub_green", x, y, top, height=0.9, rot=40)
    _trailing(kit, rng, x, y - 0.3, top, 0.4)
    # the burgundy caladium + cordyline and silver alocasia on the terrace corner right of the door
    top = _pot(kit, X_CHEEK + 0.85, Y_LANDING + 0.9, FFL, 0.32, 0.5, "pot_pale")
    _caladium(kit, rng, X_CHEEK + 0.85, Y_LANDING + 0.9, top, 1.2)
    _cordyline(kit, rng, X_CHEEK + 1.1, Y_LANDING + 1.3, top, 1.1)
    top = _pot(kit, X_CHEEK + 1.6, Y_LANDING + 0.7, FFL, 0.3, 0.5, "pot_aged")
    _alocasia(kit, rng, X_CHEEK + 1.6, Y_LANDING + 0.7, top, 1.0)
    _ph(kit, "pot_bowl", 1.05, YW - 0.45, FFL, height=0.36)
    _ph(kit, "fern_c", 1.05, YW - 0.45, FFL + 0.3, height=0.45, rot=80)


def _dusty_shrub(kit, rng, x, y, z, height, name):
    """Silver dusty-miller / lavender-grey mound: a Poly Haven silver shrub plus a few felted
    grey blades so it reads grey-white, not green."""
    _ph(kit, name, x, y, z, height=height, rot=rng.uniform(0, 360))
    for i in range(7):
        a = i / 7 * math.tau + rng.uniform(-0.3, 0.3)
        d = Vector((math.cos(a), math.sin(a), rng.uniform(0.6, 1.4)))
        length = height * rng.uniform(0.35, 0.5)
        _blade(kit, "paperandpie_dusty_miller", Vector((x, y, z + 0.03)), d, length, length * 0.22,
               length * 0.25, shape="leaflet", segs=3, fold=0.1)


# ------------------------------------------------------------- people ---
def _people(kit):
    """Two guests inside the open seating room (the street photos show people there)."""
    for x, y, rot, seed, pose in ((X_ROOM[0] + 2.6 - 0.7, YW + 2.1, 270, 21, "sit"),
                                  (X_ROOM[0] + 0.9 + 0.7, YW + 1.3, 90, 12, "sit")):
        with kit.at(x, y, rot, z=FFL):
            pv.person(kit, seed, pose=pose)
    pv.bake(kit, layers=[kit.current_layer()])
