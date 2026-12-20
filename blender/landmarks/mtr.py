"""MTR 1924 (Mavalli Tiffin Rooms), 100 Feet Road, Indiranagar: hotspot landmark.

Real outlet: #305, 100 Feet Road, HAL 1st Stage / Binnamangala, Indiranagar (by Namma Metro
pillar 62), lat 12.98048, lon 77.64051 (Zomato / district.in listing). Modelled from street
photos of that outlet (refs in the session scratchpad, game/refs/mtr/sources.txt):

- a single-storey chalky cream gatehouse wall on the street: a grey plaster corner pier with a
  mushroom globe lamp on its cap, a CCTV camera, a 2.4 m doorway in a cream-painted steel frame
  under a heavy protruding plaster lintel hood and a plain tube light, a chipped granite step,
  the "before entering" and timings notices on the pier; the doorway opens onto a 12 m corridor
  (cream pillars, blush walls, steel trusses with a glass roof, caged lanterns, a fan, dense
  broad-leaf rubber plant / croton / dracaena pots, two diners on a bench, a lit staircase and a
  red wall at the far end); a faded orange-brown picket gate to the parking; open bay
- an old trapezoidal roofing-sheet sunshade (dented, rusty drip edge) under a 12 m fascia box:
  black end panel with the official MTR monogram (muted red, sliced by dark reflections), flat
  crimson field, the traced "MTR" logotype (condensed, crisp, glossy black faces printed with a
  real Himalayan snow-range photo in their lower half, white acrylic returns that light up at
  night), deep orange outlined channel numerals "1924" with a recessed red face and dark inline,
  GSTIN and the Kannada name ಎಂಟಿಆರ್
- behind it, over the parking, the G+2 block clad in pale grey brick-pattern tile with white
  bands, a dark ribbon window, a small navy MTR monogram, a lit blade sign above the fascia and a
  faded red rooftop board; the coconut palm growing through the dining hall and areca palms rise
  on the left
- street front: 0.6 m concrete footpath slabs with sparse studs, a dirt / rubble / litter strip
  along the building line, and parked grey / black / silver scooters and a motorbike

Local frame (module contract): plot centre at origin, street front toward -y, ground z = 0.
Materials are prefixed `mtr_`; sign faces carry `sign`/`logo` in the name (flat shading in the
viewer), foliage carries `leaf`. Sign geometry: signs/mtr/build_sign.py -> mtr_sign.blend
(official monogram from mtr_logo.svg; logotype and numerals from letters.json, made by
make_letters.py). Surface textures: signs/mtr/make_textures.py.
"""

import json
import math
import random
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from landmarks import _hero
from props import avenue_dressing as ad
from props import people_vehicles as pv

FOOTPRINT = (14.0, 24.0)

PLOT_FRONT = -FOOTPRINT[1] / 2
XL, XR = -6.2, 6.2  # street frontage
FY = -10.4  # face of the gatehouse wall
WALL_T = 0.3
BEAM_Z = (2.75, 3.3)  # fascia beam over the openings
PILLAR_X = (XL, XL + 0.55)  # stone-clad corner pillar
DOOR_X = (-4.7, -1.65)  # public corridor doorway; keep it visually distinct from the parking gate
DOOR_TOP = 2.35
PIER_X = (-1.65, -0.5)
GATE_X = (-0.4, 3.9)
BAY_X = (3.9, 5.6)  # open bay (parking) right of the gate
BOARD_Z = (3.42, 4.98)
BOARD_Y = (FY - 0.2, FY + 0.12)  # front, back
BLACK_W = 1.7  # black monogram panel at the left end of the board

CORRIDOR_END = 1.6  # the corridor opens into the dining hall here

# G+2 block over the parking (right part of the plot)
MX = (-1.6, 5.9)
MY = (FY + 1.8, 9.0)
FLOOR1 = 3.3
BAND2 = (6.35, 6.95)  # white band at the second floor
ROOF_Z = 10.2
PARAPET_Z = 10.9

HALL = (XL, CORRIDOR_END, MX[0], 11.0)  # single-storey dining hall (x0, y0, x1, y1)
HALL_Z = 4.3
PALM_AT = (-3.9, 5.0)  # the coconut palm in the dining hall

SIGN_BLEND = "mtr_sign.blend"
SIGNS_DIR = Path(__file__).resolve().parents[1] / "signs" / "mtr"
_CACHE = {}


def _aspect(key):
    """Width / height of a sign glyph set (signs/mtr/mtr_sign.json, written by build_sign.py)."""
    if "json" not in _CACHE:
        _CACHE["json"] = json.loads((SIGNS_DIR / "mtr_sign.json").read_text())
    return _CACHE["json"][key]["aspect"]


def _sign(name):
    """Path of an MTR sign texture (blender/signs/mtr/)."""
    return SIGNS_DIR / name


def _tex(kit, name, png, tile, rough=0.9, emission=0.0):
    """Tiled image material (box-projected by kit.finalize, `tile` metres per repeat); `emission`
    self-lights it with its own colour."""
    if name in kit.MATS:
        return
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(_sign(png)), check_existing=True)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    if emission:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    kit.MATS[name] = mat
    kit.TILE[name] = tile


def _materials(kit):
    kit.flat("mtr_red_rim", "#B90A27", rough=0.6)
    _tex(kit, "mtr_plaster", "tex_plaster.png", 3.0)
    _tex(kit, "mtr_brick", "tex_brick.png", 1.2, rough=0.85)
    _tex(kit, "mtr_pavers", "tex_pavers.png", 1.2)
    _tex(kit, "mtr_gate_wood", "tex_wood.png", 2.5)
    # fascia monogram face: muted red acrylic sliced by dark reflection bands (tiled once over it)
    _tex(kit, "mtr_logo_slice", "tex_logo_slice.png", 1.25, rough=0.12, emission=0.08)
    kit.flat("mtr_pier_grey", "#A4A49E", rough=0.95, bevel=True)
    kit.flat("mtr_granite", "#77767A", rough=0.6, bevel=True)
    kit.flat("mtr_jamb", "#E4D6B4", rough=0.6, metal=0.2)  # cream-painted steel frame
    kit.flat("mtr_shutter", "#D9CBA8", rough=0.6, metal=0.3)
    kit.flat("mtr_corr_wall", "#E7CBC2", rough=0.9)
    kit.flat("mtr_glass_roof", "#C9D6D4", rough=0.2, emission=("#EEF4F2", 0.35))
    kit.flat("mtr_pot_terracotta", "#6E4238", rough=0.97, bevel=True)  # dusty
    kit.flat("mtr_pot_terracotta2", "#74463A", rough=0.97, bevel=True)
    kit.flat("mtr_leaf_drac", "#4E7E2E", rough=0.7)
    kit.flat("mtr_leaf_drac_y", "#8FA33A", rough=0.7)
    kit.flat("mtr_band", "#F4F2EC", rough=0.85, bevel=True)
    kit.flat("mtr_soffit", "#E9E1CB", rough=0.9)
    kit.flat("mtr_header", "#E0CBB8", rough=0.92, bevel=True)  # pinkish cream
    kit.flat("mtr_apron", "#A9A69E", rough=0.95)
    kit.flat("mtr_sign_red", "#D70E1E", rough=0.55, emission=("#E0101E", 0.06))
    kit.flat("mtr_sign_black", "#060606", rough=0.35, coat=0.3)
    kit.flat("mtr_sign_frame", "#1C1C1E", rough=0.6)
    kit.flat("mtr_logo_red", "#D0102E", rough=0.35, emission=("#FF1A2E", 0.6))
    kit.flat("mtr_logo_side", "#6E0A16", rough=0.5, emission=("#FF2A3A", 0.1))
    kit.flat("mtr_logo_navy", "#1C2350", rough=0.35, coat=0.3)
    kit.flat("mtr_logo_navy_side", "#0F1330", rough=0.5)
    # white acrylic returns: pale by day, they light up white at night (the halo read of the letters)
    kit.flat("mtr_sign_word_side", "#A9ACB2", rough=0.28, metal=0.6, emission=("#FFFFFF", 0.0))  # silver return
    kit.flat("mtr_sign_word_face", "#F3F0E8", rough=0.28, metal=0.2, emission=("#FFF9E9", 0.25))
    # outlined channel numerals: bright orange tube rim, darker returns, a dark inline, orange face
    kit.flat("mtr_sign_1924", "#F2641A", rough=0.35, emission=("#FF6A13", 0.45))
    kit.flat("mtr_sign_1924_side", "#C4470C", rough=0.45, emission=("#FF4A08", 0.15))
    kit.flat("mtr_sign_1924_line", "#A01A10", rough=0.5)  # the darker inline groove
    kit.flat("mtr_sign_1924_in", "#C8101C", rough=0.4, emission=("#FF3A18", 0.04))  # recessed red face
    kit.flat("mtr_sign_blade", "#EDEAE4", rough=0.4, emission=("#FFF6EA", 0.15))
    kit.flat("mtr_sheet0", "#9A9E9C", rough=0.7, metal=0.35)  # galvanised
    kit.flat("mtr_sheet1", "#94978F", rough=0.6, metal=0.4)
    kit.flat("mtr_rust", "#5C544C", rough=0.9)  # dirty grey drip edge
    kit.flat("mtr_steel_dark", "#232426", rough=0.6)
    kit.flat("mtr_door_frame", "#2B2521", rough=0.6)
    kit.flat("mtr_pot_red", "#7E2E26", rough=0.95, bevel=True)
    kit.flat("mtr_leaf", "#3E7A33", rough=0.7)
    kit.flat("mtr_leaf_dark", "#2A5527", rough=0.7)
    kit.flat("mtr_leaf_areca", "#5C8C35", rough=0.7)
    kit.flat("mtr_leaf_croton", "#7C8A2A", rough=0.6)
    kit.flat("mtr_leaf_croton_red", "#9A4A22", rough=0.6)
    kit.flat("mtr_mat", "#B3141E", rough=0.95)
    kit.flat("mtr_red_wall", "#A51F24", rough=0.85)
    kit.flat("mtr_dark", "#211E1B", rough=0.9)
    kit.flat("mtr_corridor_floor", "#8E8A84", rough=0.18, coat=0.4)  # polished kota / terrazzo
    kit.flat("mtr_fan", "#6B5A48", rough=0.6)
    kit.flat("mtr_tubelight", "#FFFFFF", rough=0.3, emission=("#F4F8FF", 4.0))
    kit.flat("mtr_lamp_warm", "#FFE7B8", rough=0.3, emission=("#FFD890", 0.6))
    kit.flat("mtr_globe", "#F1EEE6", rough=0.3, emission=("#FFF1D8", 0.2))
    kit.flat("mtr_bulb", "#F2E6C8", rough=0.3, emission=("#FFC060", 0.05))
    kit.flat("mtr_pillar", "#E9D9C9", rough=0.9, bevel=True)
    kit.flat("mtr_table", "#6B4A30", rough=0.6)
    kit.flat("mtr_leaf_rubber", "#2F5A26", rough=0.45)
    kit.flat("mtr_window_lit", "#2C3836", rough=0.06, coat=0.8, emission=("#FFD99A", 0.02))  # tinted; lit at night
    kit.flat("mtr_window_dark", "#3A4744", rough=0.08, coat=0.8)
    kit.flat("mtr_rubble", "#5E5244", rough=0.95)
    kit.flat("mtr_pipe_blue", "#2A5FA8", rough=0.5)
    kit.flat("mtr_litter", "#D8D4C8", rough=0.8)


# ------------------------------------------------------------ helpers ---
def _face(bm, verts):
    try:
        return bm.faces.new(verts)
    except ValueError:
        return None


def _prism_y(kit, mat, pts_xz, y0, y1):
    """Prism from a CCW (x, z) profile, extruded along local y from y0 (front) to y1 (back)."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    front = [bm.verts.new(m @ Vector((x, y0, z))) for x, z in pts_xz]
    back = [bm.verts.new(m @ Vector((x, y1, z))) for x, z in pts_xz]
    _face(bm, front)
    _face(bm, list(reversed(back)))
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        _face(bm, (front[j], front[i], back[i], back[j]))


def _leaf(bm, m, base, direction, length, width, droop):
    """One folded, arching blade leaf (4 tris)."""
    d = direction.normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    mid = base + d * (length * 0.5) + Vector((0, 0, -droop * 0.3))
    tip = base + d * length + Vector((0, 0, -droop))
    verts = [bm.verts.new(m @ p) for p in (base, mid - side * width / 2, mid + Vector((0, 0, width * 0.15)),
                                         mid + side * width / 2, tip)]
    _face(bm, (verts[0], verts[1], verts[2]))
    _face(bm, (verts[0], verts[2], verts[3]))
    _face(bm, (verts[1], verts[4], verts[2]))
    _face(bm, (verts[2], verts[4], verts[3]))


def _areca(kit, x, y, z, height, rng):
    """Potted areca palm: a few thin canes, each with an arching frond of narrow leaflets."""
    m = kit.xf()
    for _ in range(rng.randint(5, 6)):
        a = rng.uniform(0, math.tau)
        lean = Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(0.08, 0.22)
        top = Vector((x, y, z + height * rng.uniform(0.5, 0.9))) + lean
        spine = Vector((math.cos(a), math.sin(a), 0.9))
        for k in range(8):
            t = k / 7
            base = top + spine * (height * 0.35 * t) + Vector((0, 0, -height * 0.25 * t * t))
            for sgn in (-1, 1):
                perp = Vector((-math.sin(a), math.cos(a), 0)) * sgn
                d = perp * 0.9 + Vector((0, 0, -0.35)) + spine * 0.3
                mat = "mtr_leaf_areca" if rng.random() < 0.6 else "mtr_leaf"
                _leaf(kit.bm_for(mat), m, base, d, height * rng.uniform(0.24, 0.34), 0.05, 0.06)
        # cane
        _leaf(kit.bm_for("mtr_leaf_dark"), m, Vector((x, y, z)), top - Vector((x, y, z)),
              (top - Vector((x, y, z))).length, 0.03, 0.0)


def _croton(kit, x, y, z, height, rng):
    """Potted croton: a dome of broad, blotched leaves."""
    m = kit.xf()
    n = rng.randint(22, 28)
    for i in range(n):
        mat = ("mtr_leaf_croton", "mtr_leaf_croton_red", "mtr_leaf_dark")[rng.randrange(3)]
        a = i / n * math.tau * 2.3 + rng.uniform(-0.3, 0.3)
        up = rng.uniform(0.2, 1.6)
        base = Vector((x, y, z + rng.uniform(0.05, height * 0.6)))
        length = height * rng.uniform(0.35, 0.5)
        _leaf(kit.bm_for(mat), m, base, Vector((math.cos(a), math.sin(a), up)), length, length * 0.45,
              length * 0.2)


def _dracaena(kit, x, y, z, height, rng):
    """Potted dracaena: two or three canes topped with rosettes of long arching strap leaves."""
    m = kit.xf()
    for _ in range(rng.randint(2, 3)):
        top = Vector((x + rng.uniform(-0.08, 0.08), y + rng.uniform(-0.08, 0.08), z + height * rng.uniform(0.45, 0.8)))
        _leaf(kit.bm_for("mtr_leaf_dark"), m, Vector((x, y, z)), top - Vector((x, y, z)),
              (top - Vector((x, y, z))).length, 0.035, 0.0)
        for k in range(15):
            a = k / 15 * math.tau + rng.uniform(-0.3, 0.3)
            up = rng.uniform(-0.1, 1.2)
            mat = "mtr_leaf_drac_y" if rng.random() < 0.35 else "mtr_leaf_drac"
            ln = height * rng.uniform(0.3, 0.45)
            _leaf(kit.bm_for(mat), m, top, Vector((math.cos(a), math.sin(a), up)), ln, 0.11, ln * 0.3)


def _rubber(kit, x, y, z, height, rng):
    """Potted broad-leaf plant (rubber plant / aglaonema): a clump of wide glossy oval leaves."""
    m = kit.xf()
    for _ in range(rng.randint(2, 3)):
        top = Vector((x + rng.uniform(-0.1, 0.1), y + rng.uniform(-0.1, 0.1), z + height * rng.uniform(0.55, 0.95)))
        _leaf(kit.bm_for("mtr_leaf_dark"), m, Vector((x, y, z)), top - Vector((x, y, z)),
              (top - Vector((x, y, z))).length, 0.03, 0.0)
        for k in range(12):
            t = k / 11
            base = Vector((x, y, z)).lerp(top, 0.3 + 0.7 * t)
            a = k * 2.4 + rng.uniform(-0.4, 0.4)
            ln = height * rng.uniform(0.22, 0.3)
            mat = "mtr_leaf_rubber" if rng.random() < 0.6 else "mtr_leaf"
            _leaf(kit.bm_for(mat), m, base, Vector((math.cos(a), math.sin(a), rng.uniform(0.1, 0.7))), ln, ln * 0.55,
                  ln * 0.15)


def _pot(kit, x, y, rng, kind, height, z0=0.1):
    """Tapered pot (mostly dull terracotta, a few old red ones, mixed sizes) with a plant."""
    r = rng.uniform(0.14, 0.24)
    h = r * rng.uniform(1.4, 2.2)
    mat = rng.choice(("mtr_pot_terracotta", "mtr_pot_terracotta2", "mtr_pot_red", "mtr_pot_red"))
    kit.cyl(mat, x, y, z0, r * 0.72, h, segs=12, r_top=r)
    kit.cyl(mat, x, y, z0 + h - 0.03, r * 1.06, 0.05, segs=12)
    kit.cyl("soil", x, y, z0 + h - 0.04, r * 0.92, 0.03, segs=12)
    if kind == "areca":
        _areca(kit, x, y, z0 + h, height, rng)
    elif kind == "dracaena":
        _dracaena(kit, x, y, z0 + h, height, rng)
    elif kind == "rubber":
        _rubber(kit, x, y, z0 + h, height * 0.8, rng)
    else:
        _croton(kit, x, y, z0 + h, height * 0.6, rng)


def _glyphs(kit):
    if "meshes" in _CACHE and all(m.name in bpy.data.meshes for m in _CACHE["meshes"].values()):
        return _CACHE["meshes"]
    path = kit.sign(SIGN_BLEND, "mtr")
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.meshes = [n for n in src.meshes if n.startswith("mtr_")]
    _CACHE["meshes"] = {m.name.split(".")[0]: m for m in dst.meshes}
    return _CACHE["meshes"]


def _glyph_matrix(cx, back_y, z0, height, depth, rot=None, stretch=1.0):
    local = Matrix.Translation((cx, back_y, z0))
    if rot is not None:
        local = local @ rot
    return local @ Matrix.Diagonal((height * stretch, depth, height, 1.0))


def _glyph(kit, key, face_mat, side_mat, cx, back_y, z0, height, depth, rot=None, stretch=1.0):
    """Place an extruded glyph set (front toward -y) centred on cx, bottom z0, back at back_y.
    `stretch` widens it (the fascia's monogram is fabricated ~12 % wider than the web logo)."""
    meshes = _glyphs(kit)
    m = kit.xf() @ _glyph_matrix(cx, back_y, z0, height, depth, rot, stretch)
    for suffix, mat in (("face", face_mat), ("side", side_mat)):
        mesh = meshes.get(f"{key}_{suffix}")
        if mesh is None or mat is None:
            continue
        bm = kit.bm_for(mat)
        verts = [bm.verts.new(m @ v.co) for v in mesh.vertices]
        for poly in mesh.polygons:
            _face(bm, [verts[i] for i in poly.vertices])


def _glyph_textured(kit, key, material, cx, back_y, z0, height, depth):
    """Glyph front caps as their own UV-mapped object (texture spans the whole word)."""
    mesh = _glyphs(kit)[f"{key}_face"]
    local = _glyph_matrix(cx, back_y, z0, height, depth)
    uvl = mesh.uv_layers[0].data
    verts = [tuple(local @ v.co) for v in mesh.vertices]
    faces = [tuple(p.vertices) for p in mesh.polygons]
    uvs = [[tuple(uvl[i].uv) for i in p.loop_indices] for p in mesh.polygons]
    kit.mesh_object(f"mtr_sign_{key}", verts, faces, material, uvs=uvs)


# ------------------------------------------------------------- build ---
def build(kit, variant=None):
    _materials(kit)
    rng = random.Random(1924)
    _ground(kit, rng)
    _gatehouse(kit)
    _gate(kit, rng)
    _corridor(kit, rng)
    _hall(kit)
    _fascia_sign(kit, rng)
    _block(kit)
    _roof(kit)
    _hero_roof(kit)
    _tile_roof(kit)
    _street_life(kit)
    _trees(kit)
    pv.bake(kit, layers=[kit.current_layer()])


def _ground(kit, rng):
    # grey stud-dot footpath tiles over the forecourt
    kit.box("mtr_pavers", -FOOTPRINT[0] / 2, PLOT_FRONT, 0.0, FOOTPRINT[0] / 2, FY - 0.75, 0.06)
    # a strip of dirt, rubble and litter between the building line and the footpath slabs
    kit.box("mtr_apron", PILLAR_X[1], FY - 0.42, 0.0, PIER_X[1], FY, 0.08)
    kit.box("earth", PILLAR_X[0], FY - 0.75, 0.0, XR, FY - 0.42, 0.065)
    kit.box("earth", GATE_X[0] - 0.1, FY - 0.45, 0.0, XR, FY, 0.07)
    for _ in range(40):
        x = rng.uniform(PILLAR_X[1], BAY_X[1])
        y = rng.uniform(FY - 0.72, FY - 0.45) if x < GATE_X[0] else rng.uniform(FY - 0.72, FY - 0.05)
        s = rng.uniform(0.02, 0.06)
        kit.box("mtr_rubble", x - s, y - s * 0.7, 0.06, x + s, y + s * 0.7, 0.07 + s * 0.5)
    for _ in range(10):  # paper cups and wrappers
        x = rng.uniform(PILLAR_X[1], BAY_X[1])
        y = rng.uniform(FY - 0.74, FY - 0.46)
        kit.box("mtr_litter", x - 0.05, y - 0.03, 0.06, x + 0.05, y + 0.03, 0.075)
    # yard / parking slab behind the gate, corridor floor
    kit.box("concrete", PIER_X[0], FY, 0.0, XR, MY[0] + 6.0, 0.08)
    kit.box("mtr_corridor_floor", DOOR_X[0], FY, 0.0, DOOR_X[1], CORRIDOR_END, 0.1)


def _gatehouse(kit):
    box = kit.box
    y0, y1 = FY, FY + WALL_T
    # grey painted plaster corner pier, the globe lamp standing on its cap
    box("mtr_pier_grey", PILLAR_X[0], y0 - 0.12, 0.0, PILLAR_X[1], y1, BEAM_Z[0] - 0.2)
    box("mtr_pier_grey", PILLAR_X[0] - 0.04, y0 - 0.16, BEAM_Z[0] - 0.2, PILLAR_X[1] + 0.04, y1 + 0.04,
        BEAM_Z[0] - 0.1)
    kit.decal(_sign("tex_grime.png"), (PILLAR_X[0], y0 - 0.125, 0.0), (PILLAR_X[1], y0 - 0.125, 0.0), 0.9, rough=0.9)
    px = (PILLAR_X[0] + PILLAR_X[1]) / 2
    kit.cyl("mtr_band", px, y0 + 0.02, BEAM_Z[0] - 0.1, 0.08, 0.08, segs=10)
    kit.cyl("mtr_steel_dark", px, y0 + 0.02, BEAM_Z[0] - 0.02, 0.03, 0.2, segs=8)
    kit.sphere("mtr_globe", px, y0 + 0.02, BEAM_Z[0] + 0.3, 0.16, segs=12, rings=8)
    kit.cyl("mtr_steel_dark", px, y0 + 0.02, BEAM_Z[0] + 0.42, 0.2, 0.05, segs=12, r_top=0.05)  # mushroom cap
    # CCTV camera on the beam, left of the doorway
    kit.box("mtr_band", DOOR_X[0] - 0.55, y0 - 0.14, BEAM_Z[0] - 0.2, DOOR_X[0] - 0.4, y0, BEAM_Z[0] - 0.12)
    kit.cyl("mtr_band", DOOR_X[0] - 0.47, y0 - 0.04, BEAM_Z[0] - 0.26, 0.05, 0.22, segs=8, axis="Y")
    # left store-room wall up to the fascia, and the compound wall down the left side
    box("mtr_plaster", PILLAR_X[1], y0, 0.0, DOOR_X[0], y1 + 1.2, BEAM_Z[0])
    box("mtr_plaster", XL, y1, 0.0, XL + 0.22, CORRIDOR_END, 2.6)
    # doorway pier and the right end pillar
    box("mtr_plaster", PIER_X[0], y0, 0.0, PIER_X[1], y1, BEAM_Z[0])
    box("mtr_plaster", BAY_X[1], y0 - 0.1, 0.0, XR, y1 + 0.1, BEAM_Z[1])
    # fascia beam across the whole frontage
    box("mtr_plaster", PILLAR_X[1], y0 - 0.08, BEAM_Z[0], XR, y1 + 0.3, BEAM_Z[1])
    # the stained salmon-cream header box over the doorway (wider than the opening), a dark
    # rolling-shutter box under it, timber jambs, and the LED tube on the beam above
    # protruding plaster lintel hood (a heavy stained box), a cream shutter box under it
    hx0, hx1 = DOOR_X[0] - 0.3, DOOR_X[1] + 0.12
    hz0, hz1 = DOOR_TOP + 0.1, DOOR_TOP + 0.6
    box("mtr_header", hx0, y0 - 0.2, hz0, hx1, y0 + 0.2, hz1)
    box("mtr_shutter", DOOR_X[0], y0 - 0.1, DOOR_TOP, DOOR_X[1], y0 + 0.2, hz0)
    box("mtr_plaster", DOOR_X[0], y0 + 0.2, DOOR_TOP, DOOR_X[1], y1 + 0.35, BEAM_Z[0])
    for x in DOOR_X:
        box("mtr_jamb", x - 0.07, y0 - 0.04, 0.14, x + 0.07, y0 + 0.14, DOOR_TOP)
        box("mtr_shutter", x - 0.035, y0 - 0.06, 0.14, x + 0.035, y0 - 0.02, DOOR_TOP)  # shutter guide
    # plain tube light on the wall above the hood
    kit.cyl("mtr_tubelight", DOOR_X[0] - 0.1, y0 - 0.05, hz1 + 0.12, 0.018, DOOR_X[1] - DOOR_X[0] - 0.1, segs=6,
            axis="X")
    for x in (DOOR_X[0] - 0.12, DOOR_X[1] - 0.18):
        box("mtr_band", x, y0 - 0.07, hz1 + 0.09, x + 0.06, y0, hz1 + 0.15)
    # grime and rain streaks along the wall feet
    for xa, xb in ((PILLAR_X[1], DOOR_X[0]), PIER_X, (BAY_X[1], XR)):
        kit.decal(_sign("tex_grime.png"), (xa, y0 - 0.011, 0.0), (xb, y0 - 0.011, 0.0), 0.55, rough=0.9)
    # wide granite entrance step with chipped edges, and the small red doormat just inside
    box("mtr_granite", DOOR_X[0] - 0.1, y0 - 0.42, 0.0, DOOR_X[1] + 0.1, y0 + 0.3, 0.14)
    box("mtr_mat", DOOR_X[0] + 0.45, y0 + 0.35, 0.1, DOOR_X[1] - 0.45, y0 + 0.95, 0.115)
    # projecting pilaster at the right edge of the doorway pier
    box("mtr_plaster", PIER_X[1] - 0.32, y0 - 0.14, 0.0, PIER_X[1] - 0.02, y0, BEAM_Z[0])
    # timings notice on the pier
    ppx = (PIER_X[0] + PIER_X[1]) / 2
    # the "before entering" icon notice, and the separate timings sheet below it
    kit.decal(_sign("tex_before.png"), (ppx - 0.13, y0 - 0.012, 1.72), (ppx + 0.13, y0 - 0.012, 1.72), 0.26)
    kit.decal(_sign("tex_timings.png"), (ppx - 0.15, y0 - 0.012, 1.2), (ppx + 0.15, y0 - 0.012, 1.2), 0.45)
    # underside of the fascia over the openings
    box("mtr_soffit", PIER_X[0], y0 + 0.02, BEAM_Z[0] - 0.02, BAY_X[1], y1 + 0.28, BEAM_Z[0])


def _gate(kit, rng):
    """Painted orange-brown picket sliding gate (sharp tips, wire ties), open parking bay beside it."""
    x0, x1 = GATE_X
    y = FY + 0.12
    plank, gap = 0.125, 0.018
    n = int((x1 - x0) / (plank + gap))
    step = (x1 - x0) / n
    for i in range(n):
        xa = x0 + i * step + gap / 2
        xb = xa + step - gap
        top = 2.3 + rng.uniform(-0.05, 0.05)
        tip = rng.uniform(0.09, 0.14) if rng.random() > 0.1 else rng.uniform(0.03, 0.06)
        mid = (xa + xb) / 2 + rng.uniform(-0.02, 0.02)
        _prism_y(kit, "mtr_gate_wood", [(xa, 0.08), (xb, 0.08), (xb, top), (mid, top + tip), (xa, top)],
                 y, y + 0.035)
    # rails behind, wire ties on the front
    for z in (0.4, 1.3, 2.15):
        kit.box("mtr_steel_dark", x0, y + 0.035, z, x1, y + 0.09, z + 0.07)
        for _ in range(3):
            x = rng.uniform(x0 + 0.2, x1 - 0.2)
            kit.box("mtr_steel_dark", x - 0.01, y - 0.012, z + 0.01, x + 0.01, y, z + 0.06)
    kit.box("mtr_steel_dark", x0 - 0.05, y - 0.02, 0.0, x1 + 0.05, y + 0.12, 0.08)
    kit.box("mtr_dark", x0, y + 0.3, 2.3, x1, y + 0.34, BEAM_Z[0])
    kit.decal(_sign("tex_park.png"), (x1 - 1.4, y - 0.012, 1.85), (x1 - 0.25, y - 0.012, 1.85), 0.22)
    # parking behind: slab roof, back wall, tube light
    kit.box("concrete", PIER_X[1], FY + 0.3, BEAM_Z[1] - 0.2, XR, MY[0], BEAM_Z[1])
    kit.box("mtr_soffit", PIER_X[1], FY + 0.3, BEAM_Z[1] - 0.22, XR, MY[0], BEAM_Z[1] - 0.2)
    kit.box("mtr_plaster", XR - 0.25, FY + 0.3, 0.0, XR, MY[1], BEAM_Z[1] - 0.2)
    kit.box("mtr_tubelight", 4.6, FY + 1.2, BEAM_Z[1] - 0.26, 4.7, FY + 2.4, BEAM_Z[1] - 0.22)


def _corridor(kit, rng):
    """12 m corridor to the dining hall: a black-column colonnade on the left, blush walls, steel
    trusses carrying a glass roof, lanterns and a fan, dense mixed potted plants, and a lit
    staircase with a red wall at the far end."""
    xa, xb = DOOR_X
    ya, yb = FY + WALL_T, CORRIDOR_END
    # side walls: left compound side (behind the colonnade), right partition to the parking
    kit.box("mtr_corr_wall", xa - 0.9, ya + 1.2, 0.0, xa - 0.7, yb, 2.9)
    kit.box("mtr_corr_wall", xb, ya, 0.0, xb + 0.2, yb, 2.9)
    kit.box("mtr_corridor_floor", xa - 0.7, ya, 0.0, xa, yb, 0.1)
    kit.box("mtr_pot_red", xb - 0.01, ya, 0.1, xb, yb, 0.3)  # red skirting
    # left colonnade: slim black columns under a beam
    y = ya + 0.9
    while y < yb - 0.5:
        kit.box("mtr_pillar", xa - 0.12, y - 0.12, 0.1, xa + 0.12, y + 0.12, 2.75)
        y += 1.8
    kit.box("mtr_pillar", xa - 0.14, ya + 0.3, 2.75, xa + 0.14, yb, 2.95)
    # steel trusses (sloped top chords, bottom tie, king post) carrying the glass roof
    z = 2.95
    cx = (xa + xb) / 2
    span0, span1 = xa - 0.9, xb + 0.2
    rise = 0.55
    y = ya + 0.6
    while y < yb:
        kit.segment("mtr_steel_dark", (span0, y, z), (span1, y, z), 0.05, 0.07)
        kit.segment("mtr_steel_dark", (span0, y, z), ((span0 + span1) / 2, y, z + rise), 0.05, 0.07)
        kit.segment("mtr_steel_dark", ((span0 + span1) / 2, y, z + rise), (span1, y, z), 0.05, 0.07)
        kit.segment("mtr_steel_dark", ((span0 + span1) / 2, y, z), ((span0 + span1) / 2, y, z + rise), 0.04, 0.04)
        y += 1.2
    mid = (span0 + span1) / 2
    for x_lo, x_hi in ((span0, mid), (mid, span1)):
        z_lo, z_hi = (z, z + rise) if x_lo == span0 else (z + rise, z)
        _prism_y(kit, "mtr_glass_roof", [(x_lo, z_lo + 0.04), (x_hi, z_hi + 0.04), (x_hi, z_hi + 0.06),
                                          (x_lo, z_lo + 0.06)], ya + 0.3, yb)
    # lantern pendants and a ceiling fan down the middle
    for y in (ya + 1.8, ya + 4.4, ya + 7.0, ya + 9.6):
        kit.cyl("mtr_steel_dark", cx, y, z - 0.5, 0.008, 0.5, segs=4)
        kit.box("mtr_steel_dark", cx - 0.12, y - 0.12, z - 0.9, cx + 0.12, y + 0.12, z - 0.87)
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):  # cage posts
            kit.box("mtr_steel_dark", cx + dx * 0.1 - 0.012, y + dy * 0.1 - 0.012, z - 0.87,
                    cx + dx * 0.1 + 0.012, y + dy * 0.1 + 0.012, z - 0.6)
        kit.sphere("mtr_bulb", cx, y, z - 0.74, 0.06, segs=8, rings=5)
        kit.cone("mtr_steel_dark", Matrix.Translation((cx, y, z - 0.54)), 0.17, 0.02, 0.12, segs=4)
    fy_ = ya + 5.7
    kit.cyl("mtr_steel_dark", cx, fy_, z - 0.4, 0.015, 0.4, segs=6)
    kit.cyl("mtr_fan", cx, fy_, z - 0.5, 0.09, 0.1, segs=10)
    for k in range(3):
        a = k / 3 * math.tau + 0.4
        kit.segment("mtr_fan", (cx, fy_, z - 0.46), (cx + 0.6 * math.cos(a), fy_ + 0.6 * math.sin(a), z - 0.48),
                    0.1, 0.012)
    # Keep the first few metres clear so the public passage reads as an open entrance.
    kinds = ("dracaena", "croton", "rubber", "dracaena", "rubber", "areca")
    for side_x in (xa + 0.28, xb - 0.24):
        y = ya + 2.0
        while y < yb - 2.8:
            _pot(kit, side_x + rng.uniform(-0.05, 0.05), y, rng, rng.choice(kinds), rng.uniform(1.0, 1.7))
            y += rng.uniform(0.55, 1.2)  # sparse, irregular
    # far end: red wall with a lit menu board, and the lit staircase to the first-floor dining
    kit.box("mtr_red_wall", xa - 0.9, yb, 0.0, xb + 0.2, yb + 0.2, 3.0)
    kit.decal(_sign("tex_menu.png"), (xb - 0.75, yb - 0.012, 1.0), (xb - 0.2, yb - 0.012, 1.0), 0.74,
              emission=0.6)
    sx0, sx1 = xa - 0.65, cx - 0.15
    for k in range(9):
        y0 = yb - 2.4 + k * 0.27
        kit.box("concrete", sx0, y0, 0.0, sx1, yb, 0.1 + (k + 1) * 0.17)
    kit.box("mtr_steel_dark", sx1, yb - 2.4, 0.9, sx1 + 0.03, yb, 1.0 + 1.5)
    kit.box("mtr_tubelight", sx0 + 0.1, yb - 0.25, 2.6, sx1 - 0.1, yb - 0.15, 2.64)
    pv.materials(kit)
    # a waiting bench and two diners on the right, by the far end
    tx, ty = xb - 0.45, yb - 3.3
    kit.box("mtr_table", tx - 0.3, ty - 0.6, 0.42, tx + 0.25, ty + 0.6, 0.47)
    for dy in (-0.5, 0.5):
        for dx in (-0.25, 0.2):
            kit.box("mtr_table", tx + dx - 0.02, ty + dy - 0.02, 0.1, tx + dx + 0.02, ty + dy + 0.02, 0.42)
    for dy, seed in ((-0.3, 41), (0.35, 58)):
        with kit.at(tx + 0.12, ty + dy, -90):  # facing across the corridor
            pv.person(kit, seed, pose="sit", seat=0.47)


def _hall(kit):
    """Single-storey dining hall at the end of the corridor (the palm grows through its roof)."""
    x0, y0, x1, y1 = HALL
    kit.box("mtr_plaster", x0, y0, 0.0, x1, y1, HALL_Z)
    kit.box("mtr_band", x0 - 0.05, y0 - 0.05, HALL_Z, x1 + 0.05, y1 + 0.05, HALL_Z + 0.25)
    kit.box("mtr_band", PALM_AT[0] - 0.7, PALM_AT[1] - 0.7, HALL_Z, PALM_AT[0] + 0.7, PALM_AT[1] + 0.7, HALL_Z + 0.5)


def _fascia_sign(kit, rng):
    """12 m fascia box: black monogram panel + red field, chrome logotype, outlined 1924."""
    box = kit.box
    fy, by = BOARD_Y
    z0, z1 = BOARD_Z
    for x in (XL + 0.4, -2.0, 1.8, XR - 0.4):
        box("mtr_steel_dark", x - 0.04, by, BEAM_Z[1] - 0.02, x + 0.04, by + 0.35, z1 - 0.1)
    box("mtr_sign_frame", XL, fy + 0.02, z0, XR, by, z1)
    split = XL + BLACK_W
    box("mtr_sign_black", XL - 0.01, fy, z0, split, fy + 0.03, z1)
    box("mtr_sign_red", split, fy, z0, XR + 0.01, fy + 0.03, z1)
    box("mtr_sign_black", XL - 0.02, fy - 0.02, z1 - 0.05, XR + 0.02, by, z1 + 0.02)
    # official monogram on the black panel
    # it sits well inside the panel (~78 % of its height), a muted red sliced by dark reflections
    h_logo = (z1 - z0) * 0.78
    _glyph(kit, "mtr_logo", "mtr_logo_red", "mtr_logo_side", XL + BLACK_W / 2, fy, z0 + (z1 - z0 - h_logo) / 2,
           h_logo, 0.08, stretch=1.06)
    # mirror-chrome "MTR" logotype (traced from the fascia)
    aspect_word, aspect_num = _aspect("mtr_word"), _aspect("mtr_1924")
    h_word = 1.12  # large enough to read from the opposite side of 100 Feet Road
    cx_word = split + 0.25 + h_word * aspect_word / 2
    _glyph(kit, "mtr_word", "mtr_sign_word_face", "mtr_sign_word_side", cx_word, fy,
           z0 + 0.22, h_word, 0.1)
    # outlined channel numerals: bright rim, darker returns, dark inline, orange face; they sit a
    # touch lower than the logotype
    h_num = 0.96
    cx_num = cx_word + h_word * aspect_word / 2 + 0.28 + h_num * aspect_num / 2
    _glyph(kit, "mtr_1924", "mtr_sign_1924", "mtr_sign_1924_side", cx_num, fy, z0 + 0.22, h_num, 0.07)
    _glyph(kit, "mtr_1924_in", "mtr_sign_1924_in", None, cx_num, fy, z0 + 0.22, h_num, 0.07)
    _glyph(kit, "mtr_1924_line", "mtr_sign_1924_line", None, cx_num, fy, z0 + 0.22, h_num, 0.07)
    # GSTIN and the Kannada name at the right end
    right = cx_num + h_num * aspect_num / 2
    kit.decal(_sign("tex_gstin.png"), (right + 0.35, fy - 0.006, z1 - 0.5), (right + 1.55, fy - 0.006, z1 - 0.5),
              0.3)
    kx, kh = right + 1.75, 0.74  # tex_kannada.png is 1024 x 300
    kit.decal(_sign("tex_kannada.png"), (kx, fy - 0.006, z0 + 0.22), (min(XR - 0.1, kx + kh * 3.41), fy - 0.006, z0 + 0.22),
              kh)
    _canopy(kit, rng)


def _canopy(kit, rng):
    """Old trapezoidal roofing sheets sloping out under the board: deep square ribs whose teeth
    show along the front edge, sagging and dented, with rusty drip edges and bent sheet ends."""
    pitch, amp = 0.19, 0.035
    back_y, back_z = FY + 0.05, BOARD_Z[0] + 0.03
    x = XL - 0.1
    sheet = 0
    while x < XR + 0.05:
        width = max(0.3, min(0.86, XR + 0.1 - x))
        sag = rng.uniform(0.0, 0.06)
        droop = rng.uniform(0.0, 0.05)  # one bent corner per sheet
        mat = f"mtr_sheet{sheet % 2}"
        bm = kit.bm_for(mat)
        m = kit.xf()
        n = max(4, int(width / (pitch / 8)))
        dents = [(rng.uniform(x, x + width), rng.uniform(0.04, 0.09)) for _ in range(rng.randint(0, 2))]
        rows = []
        for i in range(n + 1):
            u = i / n
            xx = x + width * u
            dz = amp * max(-1.0, min(1.0, 1.7 * math.cos((xx - XL) / pitch * math.tau)))  # square ribs
            edge_sag = sag * math.sin(math.pi * u) + droop * u * u
            edge_sag += sum(d * math.exp(-(((xx - dx) / 0.12) ** 2)) for dx, d in dents)
            fy = FY - 0.7
            fz = BEAM_Z[1] - 0.04 - edge_sag
            rows.append((bm.verts.new(m @ Vector((xx, back_y, back_z + dz))),
                         bm.verts.new(m @ Vector((xx, fy, fz + dz)))))
        for (a0, a1), (b0, b1) in zip(rows, rows[1:]):
            _face(bm, (a0, b0, b1, a1))
        # rusty drip edge
        kit.segment("mtr_rust", (x, FY - 0.71, BEAM_Z[1] - 0.05 - sag * 0.5), (x + width, FY - 0.71,
                    BEAM_Z[1] - 0.05 - sag * 0.5 - droop), 0.012, 0.03)
        x += width - 0.04
        sheet += 1
    kit.box("mtr_steel_dark", XL - 0.1, FY - 0.35, BEAM_Z[1] + 0.05, XR + 0.1, FY - 0.31, BEAM_Z[1] + 0.1)


def _block(kit):
    """G+2 block over the parking: pale brick-pattern tile, white bands, ribbon windows."""
    box = kit.box
    x0, x1 = MX
    y0, y1 = MY
    box("mtr_brick", x0, y0, FLOOR1, x1, y1, ROOF_Z)
    for xa, xb in ((x0, x0 + 0.3), (x1 - 0.3, x1)):  # ground-floor columns under the block
        box("mtr_plaster", xa, y0, 0.0, xb, y0 + 0.3, FLOOR1)
    box("mtr_band", x0 - 0.06, y0 - 0.12, FLOOR1 - 0.1, x1 + 0.06, y1 + 0.06, FLOOR1 + 0.3)
    box("mtr_band", x0 - 0.04, y0 - 0.08, BAND2[0], x1 + 0.04, y1 + 0.04, BAND2[1])
    box("mtr_band", x0 - 0.08, y0 - 0.1, ROOF_Z - 0.25, x1 + 0.08, y1 + 0.08, ROOF_Z)
    # parapet
    box("mtr_brick", x0, y0, ROOF_Z, x1, y0 + 0.2, PARAPET_Z)
    box("mtr_brick", x0, y1 - 0.2, ROOF_Z, x1, y1, PARAPET_Z)
    box("mtr_brick", x0, y0, ROOF_Z, x0 + 0.2, y1, PARAPET_Z)
    box("mtr_brick", x1 - 0.2, y0, ROOF_Z, x1, y1, PARAPET_Z)
    for ca, cb in (((x0 - 0.04, y0 - 0.04), (x1 + 0.04, y0 + 0.24)), ((x0 - 0.04, y1 - 0.24), (x1 + 0.04, y1 + 0.04)),
                   ((x0 - 0.04, y0 - 0.04), (x0 + 0.24, y1 + 0.04)), ((x1 - 0.24, y0 - 0.04), (x1 + 0.04, y1 + 0.04))):
        box("mtr_red_rim", ca[0], ca[1], PARAPET_Z, cb[0], cb[1], PARAPET_Z + 0.2)  # coping ring (roof stays open)
    # first floor: lit dining window on the right; second floor: dark recessed ribbon window
    for (xa, xb, za, zb), mat in (((2.6, x1 - 0.35, 4.0, 5.9), "mtr_window_lit"),
                                  ((3.0, x1 - 0.35, 7.4, 9.5), "mtr_window_dark")):
        box(mat, xa, y0 - 0.03, za, xb, y0 - 0.005, zb)
        k = 2
        for i in range(k + 1):
            x = xa + (xb - xa) * i / k
            box("mtr_door_frame", x - 0.03, y0 - 0.06, za, x + 0.03, y0 - 0.03, zb)
        box("mtr_door_frame", xa, y0 - 0.06, zb - 0.04, xb, y0 - 0.03, zb)
    # navy 3D monogram, high on the top-floor brick, left of the ribbon window
    _glyph(kit, "mtr_logo", "mtr_logo_navy", "mtr_logo_navy_side", 0.8, y0, 7.35, 1.6, 0.16)  # chunky
    # downpipe, conduit
    kit.cyl("mtr_band", x1 - 0.12, y0 - 0.08, 0.0, 0.05, ROOF_Z, segs=8)
    # the blue conduit pipe down the front, left of the windows
    kit.cyl("mtr_pipe_blue", 2.25, y0 - 0.05, FLOOR1 + 0.3, 0.03, ROOF_Z - FLOOR1 - 0.3, segs=8)
    box("mtr_steel_dark", 1.3, y0 - 0.03, 3.6, 1.33, y0, ROOF_Z - 0.3)
    # side (-x) facade windows above the hall roof
    for yc in (-5.0, -1.0, 3.0, 7.0):
        for za, zb in ((5.0, 6.1), (7.5, 9.2)):
            box("mtr_window_dark", x0 - 0.02, yc - 0.6, za, x0 + 0.02, yc + 0.6, zb)
            box("mtr_band", x0 - 0.1, yc - 0.7, zb, x0, yc + 0.7, zb + 0.07)
    # lit blade sign above the fascia at the block's front-left corner
    bx0, bx1 = x0 + 0.2, x0 + 0.56
    by0, by1 = FY + 0.05, y0 - 0.05
    bz0, bz1 = 5.25, 7.6
    box("mtr_sign_frame", bx0 + 0.03, by0 - 0.04, bz0 - 0.04, bx1 - 0.03, by1, bz1 + 0.04)
    box("mtr_sign_blade", bx0, by0, bz0, bx1, by1, bz1)
    for z in (bz0 + 0.3, bz1 - 0.3):
        box("mtr_steel_dark", bx0 + 0.1, by1, z - 0.04, bx1 - 0.1, y0, z + 0.04)
    cy = (by0 + by1) / 2
    h = 1.35
    zc = (bz0 + bz1) / 2 - h / 2
    rz = Matrix.Rotation(math.radians(90), 4, "Z")
    for xface, rot in ((bx1, rz), (bx0, Matrix.Rotation(math.radians(-90), 4, "Z"))):
        _glyph_at(kit, Matrix.Translation((xface, cy, zc)) @ rot, h, 0.03)


def _glyph_at(kit, frame, height, depth):
    """Monogram placed by an arbitrary local frame (used for the blade sign faces)."""
    meshes = _glyphs(kit)
    m = kit.xf() @ frame @ Matrix.Diagonal((height, depth, height, 1.0))
    for suffix, mat in (("face", "mtr_logo_red"), ("side", "mtr_logo_side")):
        mesh = meshes[f"mtr_logo_{suffix}"]
        bm = kit.bm_for(mat)
        verts = [bm.verts.new(m @ v.co) for v in mesh.vertices]
        for poly in mesh.polygons:
            _face(bm, [verts[i] for i in poly.vertices])


def _roof(kit):
    from kit import parts  # noqa: PLC0415

    x0, x1 = MX
    y0, y1 = MY
    kit.flat("mtr_roof", "#A8302A", rough=0.9)  # heritage red roof
    kit.box("mtr_roof", x0 + 0.2, y0 + 0.2, ROOF_Z - 0.02, x1 - 0.2, y1 - 0.2, ROOF_Z + 0.04)
    # faded red rooftop board behind the front parapet
    bx0, bx1 = 0.2, 4.9
    for x in (bx0 + 0.3, (bx0 + bx1) / 2, bx1 - 0.3):
        kit.box("mtr_steel_dark", x - 0.04, y0 + 0.35, ROOF_Z, x + 0.04, y0 + 0.43, PARAPET_Z + 1.2)
    kit.box("mtr_sign_frame", bx0, y0 + 0.43, PARAPET_Z + 0.2, bx1, y0 + 0.5, PARAPET_Z + 1.2)
    kit.decal(_sign("tex_roofboard.png"), (bx0, y0 + 0.425, PARAPET_Z + 0.2), (bx1, y0 + 0.425, PARAPET_Z + 0.2),
              1.0, rough=0.9)
    for off in (0.415, 0.405, 0.395):  # faded, sooty and weather-stained
        kit.decal(_sign("tex_grime.png"), (bx0, y0 + off, PARAPET_Z + 0.2), (bx1, y0 + off, PARAPET_Z + 0.2), 1.0,
                  rough=0.9)


def _street_life(kit):
    """Parked scooters and motorbikes along the gate and in the bay; potted plants inside the door."""
    pv.materials(kit)
    rng = random.Random(305)
    # the day photos show no planters on the footpath (at night two are set out by the door):
    # dense leafy pots stand just inside the doorway instead
    for x in (DOOR_X[0] + 0.15, DOOR_X[1] - 0.15):
        _pot(kit, x, FY + 2.4, rng, "rubber", 1.35)
        _pot(kit, x, FY + 3.2, rng, "dracaena", 1.2)
    parked = (
        (2.9, FY - 1.1, 164, 20, pv.scooter),  # seeds pick grey / black / silver paint
        (4.4, FY - 1.05, 212, 8, pv.scooter),  # angled in front of the gate
        (4.35, FY + 1.0, 178, 2, pv.scooter),
        (5.1, FY + 1.2, 184, 30, pv.motorcycle),
        (5.35, FY - 1.2, 172, 22, pv.scooter),
    )
    for x, y, rot, seed, fn in parked:
        with kit.at(x, y, rot):
            fn(kit, seed, rider=False)


def _trees(kit):
    # the coconut palm that grows up through the dining hall
    with kit.at(-5.8, 10.5, 30):
        ad.palm(kit, seed=2, height=9.5)
    # areca palms on the left, rising behind the black end of the fascia
    for x, y, seed, height in ((-2.6, 9.8, 10, 9.0),):
        with kit.at(x, y, seed * 40):
            ad.palm(kit, seed=seed, height=height)


def _tile_roof(kit):
    """Mangalore-tile pitched roof over the dining hall (heritage silhouette from the air)."""
    kit.flat("mtr_tile", "#B4492A", rough=0.8)
    kit.flat("mtr_tile_dark", "#8A3320", rough=0.85)
    x0, y0, x1, y1 = HALL
    z0 = HALL_Z + 0.25
    xe0, xe1 = x0 - 0.35, x1 + 0.1
    xr = (xe0 + xe1) / 2
    zr = z0 + 1.75
    ya, yb = y0 - 0.2, y1 + 0.2
    _prism_y(kit, "mtr_tile", [(xe0, z0), (xe1, z0), (xr, zr)], ya, yb)
    rib = 0.07
    n = 9
    for i in range(n):
        t = (i + 0.5) / n
        for xa, xb in ((xe0, xr), (xe1, xr)):
            px, pz = xa + (xb - xa) * t, z0 + (zr - z0) * t
            sgn = 1 if xb > xa else -1
            _prism_y(kit, "mtr_tile_dark",
                     [(px, pz + rib), (px + sgn * 0.12, pz + rib + 0.1 * (zr - z0) / abs(xb - xa)),
                      (px + sgn * 0.12, pz - 0.02), (px, pz - 0.02)] if sgn > 0 else
                     [(px, pz + rib), (px, pz - 0.02), (px + sgn * 0.12, pz - 0.02),
                      (px + sgn * 0.12, pz + rib + 0.1 * (zr - z0) / abs(xb - xa))], ya + 0.05, yb - 0.05)
    kit.box("mtr_tile_dark", xr - 0.15, ya, zr - 0.05, xr + 0.15, yb, zr + 0.14)  # ridge cap


def _hero_roof(kit):
    """Map-view branding: tall leaning cream board with the monogram, tiled pavilion, red/cream roof."""
    _hero.materials(kit)
    kit.flat("mtr_cream_panel", "#F6EEDC", rough=0.7)
    x0, x1 = MX
    y0, y1 = MY
    zr = ROOF_Z + 0.04
    # cream stripe borders on the red roof
    kit.box("mtr_cream_panel", x0 + 0.2, y0 + 0.2, zr, x1 - 0.2, y0 + 0.7, zr + 0.03)
    kit.box("mtr_cream_panel", x0 + 0.2, y0 + 0.2, zr, x0 + 0.7, y1 - 0.2, zr + 0.03)
    # tiled pavilion on the far-left (screen) end of the roof
    kit.box("mtr_cream_panel", 0.4, 3.2, zr, 4.8, 8.4, zr + 2.4)
    for yy in (3.2, 8.4 - 0.25):
        kit.box("mtr_red_rim", 0.4, yy, zr + 2.0, 4.8, yy + 0.25, zr + 2.4)
    z0 = zr + 2.4
    _prism_y(kit, "mtr_tile", [(0.0, z0), (5.2, z0), (2.6, z0 + 2.2)], 2.9, 8.7)
    kit.box("mtr_tile_dark", 2.45, 2.9, z0 + 2.15, 2.75, 8.7, z0 + 2.35)
    # tall leaning board with the official monogram, thick red border
    _hero.roof_sign(kit, SIGNS_DIR / "hero_board.png", 1.6, -2.6, zr, 6.4, 7.1,
                    facing=Vector((-1, 0, 0)), panel="mtr_red_rim", legs=0.8, tilt_deg=28.0, pad=0.2)
