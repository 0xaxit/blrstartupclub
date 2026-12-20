"""The Rameshwaram Cafe, Indiranagar: 100 Feet Road flagship (opened November 2024).

Real site: 847/1 (old 847/A), Binnamangala 1st Stage, 100 Feet Road, Indiranagar, Bengaluru 560038,
about lat 12.98168, lon 77.64092, on the east side of 100 Feet Road just south of 2nd Main
(Google Maps place "The Rameshwaram Cafe @ Indiranagar"). The plot fronts 100 Feet Road; the
module's street front (-y) faces the avenue, i.e. due west in the real world.

Built from the launch-day photos and video frames:
  - rear tower: windowless slate-grey cladding in large slabs of mixed size and tone with lighter
    grout, a sparse scatter of short warm LED slots in the upper joints, a heavy stepped two-tier
    cornice and a distinct, shorter, set-back right wing; the backlit kolam high on the street face
    and, clear above the canopy ridge, a honed dark stone name band with a fine bronze border, a
    carved grey-stone relief panel at its right end and soft matte-gold lettering
    "ದಿ ರಾಮೇಶ್ವರಂ ಕೆಫೆ" over "THE RAMESHWARAM CAFE";
  - pavilion: an open-sided flat-roofed darshini hall on black columns under a glazed steel lantern
    roof: an asymmetric hip whose long, shallow front slope rises from a deep black eave beam to a
    ridge just under the name band (black rafters, grey glass louvres with open dark gaps laid along
    the eaves, so it reads as a dark band with pale lines; a white beam below); under the fascia a
    dense pleated pale-yellow / jasmine valance over V-banded strands, nested swags, long vertical marigold cascades at each bay centre, brass bells on long
    chains, lanterns, coconut ornaments and diyas; columns wrapped in
    yellow / white flower ropes; inside, a warm-lit open kitchen with steel counters and vessels,
    menu screens, a small glowing kolam lantern and black granite standing tables;
  - right: a satin black block carrying the official lit lockup (kolam, then THE / RAMESHWARAM / CAFE
    on slim black boxes with thin light edges; channel letters with gold faces and glowing returns),
    a gilded lattice gate between garland posts;
  - forecourt: a garlanded cast-iron balustrade on the plinth with a Nandi by the open steps, a wide
    freestanding deep-navy slab with the kolam over "ರಾಮೇಶ್ವರಂ / ಕೆಫೆ", a red-carpeted dais at the left
    kerb, tall slender orange bamboo ladder frames with low toran panels, dark granite standees with
    the etched lockup, white chairs, footwear piles, a sapling in an iron tree guard, potted trees,
    garlanded trees, an areca palm and a marigold-petal rangoli; the street edge is left open;
  - a dense, uneven queue and crowd in mixed everyday and festive clothes unless variant == "empty".
Signs: official lockup and kolam from therameshwaramcafe.org (Footer-logo.svg), filled with the
nonzero rule, triangulated (constrained Delaunay) and extruded in signs/rameshwaram/build_sign.py; the
Kannada lettering is a Noto Serif Kannada Bold stand-in (the brand does not publish its Kannada
wordmark as a vector). All sign faces are emissive warm gold; the halo comes from bloom (viewer
post-processing / compositor glare in render_refs.py), not from decals.

Local frame: plot centre at origin, ground z = 0, street front toward -y, x right. FOOTPRINT is
the plot including the forecourt. Variants: None (default: with people), "empty" (no people).
Budget: <= 150k triangles, <= 3 MB GLB.
"""

import json
import math
import random
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from kit import parts
from landmarks import _hero

FOOTPRINT = (24.0, 27.0)
HX, HY = FOOTPRINT[0] / 2, FOOTPRINT[1] / 2

# rear tower (main face x -6..6 so its edges fall on the cladding texture's joints)
TX0, TX1, TY0, TY1 = -6.0, 6.0, 1.0, 12.5
T_TOP = 20.0  # the tower rises well clear of the avenue trees
BAY = (6.0, 10.4, 2.9, 12.5, 16.4)  # a distinct, shorter, set-back right wing  # stepped right side bay: x0, x1, y0, y1, top
STONE_TILE = 6.0  # tex_stone.png: a 6 m square tile of five 1.2 m courses
ROW_H = 1.2
# vertical joints (x mod 6 m) of each course, bottom up; the same table as make_textures.ROW_JOINTS
ROW_JOINTS = (
    (0.4, 1.7, 2.9, 4.3, 5.3),
    (0.0, 1.1, 2.3, 3.5, 4.8),
    (0.6, 1.6, 3.0, 4.1, 5.4),
    (0.2, 1.3, 2.4, 3.7, 4.7),
    (0.8, 2.0, 3.1, 4.4, 5.6),
)

# pavilion (flat roof) and the gabled canopy above it
PX0, PX1, PY0, PY1 = -10.8, 6.3, -8.0, 1.0
PLINTH = 0.45
FASCIA_Z0, ROOF_Z = 3.95, 4.5
FASCIA_OUT = 0.35
FRONT_COLS = (-10.6, -7.2, -3.6, 0.0, 3.4, 6.1)
COL_W = 0.22
CXL, CXR = -7.0, 6.35  # canopy eave x extents: about the tower's width (right eave stops at the lockup block)
CY0, CY1 = -9.1, TY0  # projects well forward of the hall's fascia (PY0 - FASCIA_OUT = -8.35)
C_EAVE, C_RIDGE = 4.95, 7.6  # the ridge sits just under the name band, as in the photos
HIP_RUN = 4.6  # horizontal run of the end slopes; the ridge runs parallel to the street
FRONT_RUN = 8.0  # long shallow front slope: the ridge sits close to the tower, so from across the road
# the pale glazed front slope rises right up to the band without hiding it

# name band on the tower, sitting just above the canopy ridge
BAND = (-5.3, 5.3, 7.95, 10.25)

# right sign block and gate
RB = (6.4, 10.6, -8.9, 1.0, 5.2)  # x0, x1, y0, y1, top
GATE_X = (10.75, 11.85)

SIGN_BLEND = "rameshwaram_sign.blend"
_SIGN_CACHE = {}
GOLD = "rameshwaram_sign_gold"
CREAM = "rameshwaram_sign_cream"
RIM = "rameshwaram_sign_rim"  # letter returns: bright warm-white, so each letter reads edge-lit
BAND_GOLD = "rameshwaram_sign_band_gold"  # the tower band's softer letters
BAND_RIM = "rameshwaram_sign_band_rim"
STRAND = "rameshwaram_strand"  # banded yellow / white marigold strands (tex_strand)


def _tiled(kit, name, png, tile, rough=0.8, coat=0.0, emission=0.0):
    if name in kit.MATS:
        return kit.MATS[name]
    mat = kit.image_material(kit.sign(png, "rameshwaram"), rough=rough, coat=coat, emission=emission, name=name)
    mat.node_tree.nodes["Image Texture"].extension = "REPEAT"
    kit.MATS[name] = mat
    kit.TILE[name] = tile
    return mat


def _materials(kit):
    _tiled(kit, "rameshwaram_stone", "tex_stone.png", STONE_TILE, rough=0.72, coat=0.04)
    _tiled(kit, "rameshwaram_wall", "tex_wall.png", 4.8, rough=0.62, coat=0.0)  # satin black panels
    _tiled(kit, "rameshwaram_band", "tex_band.png", 2.0, rough=0.5, coat=0.1)
    # a little self-light stands in for the flowers' translucency so garlands stay bright in shade
    _tiled(kit, "rameshwaram_marigold_yellow", "tex_marigold_y.png", 0.25, emission=0.15)
    _tiled(kit, "rameshwaram_marigold_orange", "tex_marigold_o.png", 0.25, emission=0.08)
    _tiled(kit, "rameshwaram_jasmine", "tex_marigold_w.png", 0.2, emission=0.15)
    _tiled(kit, STRAND, "tex_strand.png", 0.66, emission=0.15)
    # crisp brushed gold / brass letters with only a faint self-glow (no halo decals: a glow smeared
    # the lettering in round 2); the tower kolam is the pale cream-gold halo-lit plate
    # every sign is lit: warm-gold LED channel letters (face-lit, with the web viewer's bloom as the
    # halo) and a warm-white backlit kolam on the tower
    # channel letters: a deeper gold face, glowing warm-white returns (the real letters read as
    # gold faces with bright edges) and bloom for the halo
    kit.flat(GOLD, "#B8822A", rough=0.3, metal=0.5, emission=("#F0A838", 1.1))
    kit.flat(RIM, "#FFE6B0", rough=0.4, emission=("#FFD890", 4.5))
    # the tower name band reads as softer matte gold lettering on honed stone (lit, but not blazing)
    kit.flat(BAND_GOLD, "#C09550", rough=0.55, metal=0.3, emission=("#E8A848", 0.45))
    kit.flat(BAND_RIM, "#E8C890", rough=0.5, emission=("#FFD08A", 1.2))
    kit.flat(CREAM, "#E6BC62", rough=0.35, metal=0.3, emission=("#F5BE48", 1.6))
    kit.flat("rameshwaram_frame", "#5E4C36", rough=0.45, metal=0.5, bevel=True)  # subdued fine bronze border
    kit.flat("rameshwaram_plate_edge", "#6E5A40", rough=0.35, metal=0.7)
    kit.flat("rameshwaram_navy", "#1C2E5C", rough=0.5, coat=0.12, bevel=True)  # deep matte navy
    kit.flat("rameshwaram_bamboo", "#E4703A", rough=0.65, bevel=True)
    kit.flat("rameshwaram_plinth_granite", "#4A3E37", rough=0.3, coat=0.5, bevel=True)  # brown kerb standees
    kit.flat("rameshwaram_white_plastic", "#EDEDEA", rough=0.45)
    kit.flat("rameshwaram_coconut", "#6A4A2A", rough=0.8)
    kit.flat("rameshwaram_kitchen", "#B88E55", rough=0.5, emission=("#FFB866", 1.2))
    # glass louvres between the canopy's black rafters: grey tinted glass catching the sky
    # pale translucent glazing between the black rafters: lit by the sky it reads near white from the
    # street, as in the photos
    # louvred glass between the black rafters: grey glass catching the overcast sky, with the black
    # underlay reading through the gaps, so the canopy stays a dark band with pale lines (not white)
    kit.flat("rameshwaram_poly", "#E4CB93", rough=0.35, metal=0.2, coat=0.3)
    kit.flat("rameshwaram_white_beam", "#E6E9EA", rough=0.3, metal=0.3, bevel=True)
    kit.flat("rameshwaram_gold_dim", "#B58029", rough=0.3, metal=0.8, emission=("#FF9E30", 0.9))
    kit.flat("rameshwaram_black_stone", "#16161A", rough=0.25, coat=0.4, bevel=True)
    kit.flat("rameshwaram_plate", "#101012", rough=0.3, coat=0.5, bevel=True)
    kit.flat("rameshwaram_steel_black", "#1C1D20", rough=0.45, metal=0.6, bevel=True)
    kit.flat("rameshwaram_roof", "#7A1F24", rough=0.5, metal=0.1)
    kit.flat("rameshwaram_louvre", "#7E878E", rough=0.12, metal=0.4, coat=0.5)
    kit.flat("rameshwaram_trim", "#CDD1D4", rough=0.25, metal=0.9)
    kit.flat("rameshwaram_brass", "#B8862C", rough=0.3, metal=1.0)
    kit.flat("rameshwaram_bronze", "#2E2620", rough=0.35, metal=0.7, bevel=True)
    kit.flat("rameshwaram_granite", "#141414", rough=0.22, coat=0.5, bevel=True)
    kit.flat("rameshwaram_grey_granite", "#8E8B83", rough=0.45, bevel=True)
    kit.flat("rameshwaram_ss", "#C3C7CA", rough=0.28, metal=1.0, bevel=True)
    kit.flat("rameshwaram_lamp", "#FFE3A8", rough=0.4, emission=("#FFD48A", 9.0))
    kit.flat("rameshwaram_slot", "#E8B878", rough=0.4, emission=("#FFB45E", 1.3))  # short dim warm slits
    kit.flat("rameshwaram_exit", "#1FA35A", rough=0.4, emission=("#2BD46F", 3.0))
    kit.flat("rameshwaram_leaf", "#3E7A2A", rough=0.8)
    kit.flat("rameshwaram_ceiling", "#1E1F21", rough=0.7)
    kit.flat("rameshwaram_iron", "#141416", rough=0.5, metal=0.5)
    kit.flat("rameshwaram_pot", "#8E8A82", rough=0.9, bevel=True)
    kit.flat("rameshwaram_maroon", "#7A1F24", rough=0.55, bevel=True)
    kit.flat("rameshwaram_cream_stone", "#EBD9AE", rough=0.6, bevel=True)
    kit.flat("rameshwaram_red_carpet", "#B3202A", rough=0.95)


def build(kit, variant=None):
    rng = random.Random(8471)
    _materials(kit)
    _ground(kit)
    _tower(kit)
    _pavilion(kit)
    _canopy(kit)
    _street_sign(kit)
    _interior(kit)
    _torans(kit, rng)
    _right_block(kit)
    _forecourt(kit, rng)
    _roof_top(kit)
    _trees(kit)
    if variant != "empty":
        _people(kit, rng)


# ------------------------------------------------------------ helpers ---
def _quad(kit, mat, pts):
    bm = kit.bm_for(mat)
    m = kit.xf()
    bm.faces.new([bm.verts.new(m @ Vector(p)) for p in pts])


def _tube(kit, mat, a, b, r, segs=6, r_b=None):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r if r_b is None else r_b, d.length, segs=segs,
             caps=False)


def _swag(kit, mat, a, b, sag, r, n=10, segs=6):
    """Catenary-ish garland from a to b sagging `sag` metres at the middle."""
    a, b = Vector(a), Vector(b)
    pts = []
    for i in range(n + 1):
        t = i / n
        p = a.lerp(b, t)
        p.z -= sag * 4 * t * (1 - t)
        pts.append(p)
    for p, q in zip(pts, pts[1:]):
        _tube(kit, mat, p - (q - p) * 0.08, q + (q - p) * 0.08, r, segs=segs)


def _strand(kit, x, y, z_top, length, r=0.05, mat=STRAND, segs=5, tip=None):
    kit.cyl(mat, x, y, z_top - length, r, length, segs=segs)
    if tip == "bell":
        kit.cone("rameshwaram_brass", Matrix.Translation((x, y, z_top - length - 0.07)), 0.075, 0.025, 0.14, segs=8)
    elif tip == "ball":
        kit.sphere("rameshwaram_marigold_orange", x, y, z_top - length - 0.06, 0.08, segs=6, rings=4)


def _sign_meshes(kit):
    if "meshes" in _SIGN_CACHE and all(m.name in bpy.data.meshes for m in _SIGN_CACHE["meshes"].values()):
        return _SIGN_CACHE["meshes"]
    path = kit.sign(SIGN_BLEND, "rameshwaram")
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.meshes = [n for n in src.meshes if n.startswith("rameshwaram_sign_")]
    meshes = {m.name.replace("rameshwaram_sign_", "").split(".")[0]: m for m in dst.meshes}
    _SIGN_CACHE["meshes"] = meshes
    here = Path(str(path)).parent
    _SIGN_CACHE["meta"] = json.loads((here / "rameshwaram_sign.json").read_text())
    _SIGN_CACHE["halo"] = json.loads((here / "halo_frames.json").read_text())
    return meshes


def _sign(kit, key, cx, y, z0, width, depth=0.06, mat=GOLD, halo=0.0, halo_y=None):
    """Place sign mesh `key` so its letters span `width` metres centred on cx, bottom at z0, front
    toward -y with its back face at y. `halo` > 0 adds the amber halo glow decal (emission
    strength) at halo_y (default: just in front of the back plane, i.e. on the mounting face)."""
    mesh = _sign_meshes(kit)[key]
    meta = _SIGN_CACHE["meta"][f"rameshwaram_sign_{key}"]
    lo, hi = meta["min"], meta["max"]
    s = width / (hi[0] - lo[0])
    ox = cx - (lo[0] + hi[0]) / 2 * s
    oz = z0 - lo[2] * s
    m = kit.xf() @ Matrix.Translation((ox, y, oz)) @ Matrix.Diagonal((s, depth, s, 1.0))
    rim_mat = RIM if mat in (GOLD, CREAM) else (BAND_RIM if mat == BAND_GOLD else mat)
    per_mat = {}  # material -> (bmesh, {source vertex index: new vertex})
    for poly in mesh.polygons:
        # front and back faces keep the face material; the returns (sides) glow
        pm = mat if abs(poly.normal.y) > 0.5 else rim_mat
        if pm not in per_mat:
            per_mat[pm] = (kit.bm_for(pm), {})
        bm, vmap = per_mat[pm]
        vs = []
        for i in poly.vertices:
            if i not in vmap:
                vmap[i] = bm.verts.new(m @ mesh.vertices[i].co)
            vs.append(vmap[i])
        try:
            bm.faces.new(vs)
        except ValueError:
            pass
    if halo:
        fx0, fx1, fz0, fz1 = _SIGN_CACHE["halo"][key]
        hy = y - 0.003 if halo_y is None else halo_y
        kit.decal(kit.sign(f"halo_{key}.png", "rameshwaram"), (ox + fx0 * s, hy, oz + fz0 * s),
                  (ox + fx1 * s, hy, oz + fz0 * s), (fz1 - fz0) * s, emission=halo)
    return (hi[2] - lo[2]) * s


def _mark(kit, cx, y, cz, width, depth=0.08, halo=0.0, halo_y=None, mat=GOLD):
    """The kolam mark, `width` metres wide, centred on (cx, cz)."""
    _sign_meshes(kit)
    meta = _SIGN_CACHE["meta"]["rameshwaram_sign_mark"]
    h = (meta["max"][2] - meta["min"][2]) / (meta["max"][0] - meta["min"][0]) * width
    _sign(kit, "mark", cx, y, cz - h / 2, width, depth=depth, halo=halo, halo_y=halo_y, mat=mat)
    return h


# ------------------------------------------------------------- ground ---
def _ground(kit):
    kit.box("pavers", -HX, -HY, 0.0, HX, HY, 0.05)
    # side compound walls (neighbours)
    for x0, x1 in ((-HX, -HX + 0.25), (HX - 0.25, HX)):
        kit.box("rameshwaram_stone", x0, -HY + 1.0, 0.05, x1, TY1, 2.4)


# -------------------------------------------------------------- tower ---
def _parapet(kit, x0, x1, y0, y1, top):
    """Stepped two-tier cap in warm maroon / gold / cream (so the crown reads against the pale city)."""
    box = kit.box
    box("rameshwaram_maroon", x0 - 0.15, y0 - 0.15, top - 1.55, x1 + 0.15, y1 + 0.15, top - 1.3)
    box("rameshwaram_maroon", x0 - 0.6, y0 - 0.6, top - 0.95, x1 + 0.6, y1 + 0.6, top - 0.1)
    box("rameshwaram_gold_dim", x0 - 0.62, y0 - 0.62, top - 0.1, x1 + 0.62, y1 + 0.62, top + 0.05)
    box("rameshwaram_cream_stone", x0 - 0.15, y0 - 0.15, top + 0.05, x1 + 0.15, y1 + 0.15, top + 0.5)
    box("rameshwaram_cream_stone", x0 - 0.38, y0 - 0.38, top + 0.5, x1 + 0.38, y1 + 0.38, top + 0.95)


def _led_slots(kit, x0, x1, y_face, rows, skip, length=0.45):
    """Many short, dim warm uplight slits set into the cladding's vertical joints, each just under the
    course's top joint (the course's own staggered joints, ROW_JOINTS)."""
    for r in rows:
        joints = ROW_JOINTS[r % len(ROW_JOINTS)]
        z_top = (r + 1) * ROW_H
        base = math.floor(x0 / STONE_TILE) * STONE_TILE
        xs = sorted({round(base + t * STONE_TILE + j, 3) for t in range(0, 4) for j in joints})
        for x in xs:
            if not (x0 + 0.3 < x < x1 - 0.3) or skip(x, z_top):
                continue
            kit.box("rameshwaram_slot", x - 0.02, y_face - 0.012, z_top - 0.06 - length, x + 0.02, y_face + 0.01,
                    z_top - 0.06)


def _tower(kit):
    box = kit.box
    box("rameshwaram_stone", TX0, TY0, 0.0, TX1, TY1, T_TOP)
    _parapet(kit, TX0, TX1, TY0, TY1, T_TOP)
    bx0, bx1, by0, by1, btop = BAY
    box("rameshwaram_stone", bx0, by0, 0.0, bx1, by1, btop)
    _parapet(kit, bx0 + 0.3, bx1, by0, by1, btop)
    # service wing on the left, behind the pavilion
    box("rameshwaram_stone", -HX + 0.25, TY0, 0.0, TX0, TY1, 5.2)
    box("rameshwaram_steel_black", -HX + 0.25, TY0 - 0.12, 5.2, TX0, TY1, 5.4)

    kolam_z, kolam_w = 12.2, 2.3

    def skip(x, z):
        return abs(x) < kolam_w / 2 + 0.3 and kolam_z - 1.4 < z < kolam_z + 1.6

    # only a sparse scatter of short slots in the upper courses (most joints stay dark)
    _led_slots(kit, TX0, TX1, TY0, (13, 15), lambda x, z: skip(x, z) or (round(x * 10) + round(z * 10)) % 3 != 0)
    _led_slots(kit, bx0 + 0.3, bx1, by0, (12,), lambda x, z: round(x * 10) % 2 == 0)
    # kolam: a thin flat cut-out plate on stand-off pins, pale cream-gold
    _mark(kit, 0.0, TY0 - 0.1, kolam_z, kolam_w, depth=0.025, mat=CREAM)
    for bx in (-0.5, 0.5):
        for bz in (-0.5, 0.5):
            kit.cyl("rameshwaram_steel_black", bx, TY0 - 0.1, kolam_z + bz, 0.015, 0.1, segs=5, axis="Y")
    box("rameshwaram_exit", 4.6, TY0 - 0.05, 10.6, 4.95, TY0, 10.9)  # green fire exit sign
    _name_band(kit)


def _name_band(kit):
    """Black granite band with a thin bevelled bronze frame, carved relief blocks at the ends and
    large brass serif lettering (Kannada over English)."""
    x0, x1, z0, z1 = BAND
    yf = TY0 - 0.1
    kit.box("rameshwaram_band", x0, yf, z0, x1, TY0, z1)
    fw = 0.035  # fine subdued bronze trim
    for a, b in (((x0 - fw, z1), (x1 + fw, z1 + fw)), ((x0 - fw, z0 - fw), (x1 + fw, z0)),
                 ((x0 - fw, z0), (x0, z1)), ((x1, z0), (x1 + fw, z1))):
        kit.box("rameshwaram_frame", a[0], yf - 0.02, a[1], b[0], TY0, b[1])
    # the carved grey-stone relief panel at the band's right end, a little proud of the band
    ew = 1.0
    ex0 = x1 - ew
    kit.box("rameshwaram_grey_granite", ex0, yf - 0.08, z0, x1, yf, z1)
    kit.decal(kit.sign("tex_relief.png", "rameshwaram"), (ex0 + 0.04, yf - 0.081, z0 + 0.04),
              (x1 - 0.04, yf - 0.081, z0 + 0.04), z1 - z0 - 0.08, rough=0.6)
    _sign(kit, "kn_line", -0.45, yf, z0 + 0.86, 7.2, depth=0.05, mat=BAND_GOLD)
    _sign(kit, "en_line", -0.45, yf, z0 + 0.28, 7.6, depth=0.05, mat=BAND_GOLD)


# ----------------------------------------------------------- pavilion ---
def _pavilion(kit):
    box = kit.box
    box("rameshwaram_granite", PX0, PY0, 0.0, PX1, PY1, PLINTH)
    # entrance steps
    for i, (dy, z) in enumerate(((0.9, PLINTH / 3), (0.6, 2 * PLINTH / 3), (0.3, PLINTH))):
        box("rameshwaram_grey_granite", -3.2, PY0 - dy, 0.0, 3.0, PY0 - dy + 0.3 + i * 0.0, z)
    w = COL_W / 2
    cols = [(x, PY0 + 0.25) for x in FRONT_COLS] + [(PX0 + 0.2, y) for y in (-4.5, -1.0)]
    for x, y in cols:
        box("rameshwaram_steel_black", x - w, y - w, PLINTH, x + w, y + w, FASCIA_Z0)
    # flat roof slab and the black fascia ring with its two silver edge strips
    f = FASCIA_OUT
    box("rameshwaram_ceiling", PX0, PY0, FASCIA_Z0 + 0.2, PX1, PY1, ROOF_Z - 0.05)
    box("rameshwaram_roof", PX0 - f, PY0 - f, ROOF_Z - 0.08, PX1, PY1, ROOF_Z)
    for a, b in (((PX0 - f, PY0 - f), (PX1, PY0 - f + 0.25)), ((PX0 - f, PY0 - f), (PX0 - f + 0.25, PY1))):
        box("rameshwaram_steel_black", a[0], a[1], FASCIA_Z0, b[0], b[1], ROOF_Z)
    box("rameshwaram_trim", PX0 - f - 0.02, PY0 - f - 0.02, FASCIA_Z0, PX1, PY0 - f + 0.02, FASCIA_Z0 + 0.05)
    box("rameshwaram_trim", PX0 - f - 0.02, PY0 - f - 0.02, FASCIA_Z0, PX0 - f + 0.02, PY1, FASCIA_Z0 + 0.05)
    # the white beam along the fascia top (runs the whole frontage, under the canopy eave)
    box("rameshwaram_white_beam", PX0 - f - 0.06, PY0 - f - 0.06, ROOF_Z - 0.04, PX1, PY0 - f + 0.1, ROOF_Z + 0.12)
    box("rameshwaram_white_beam", PX0 - f - 0.06, PY0 - f - 0.06, ROOF_Z - 0.04, PX0 - f + 0.1, PY1, ROOF_Z + 0.12)
    # warm light strips across the hall ceiling (the lit interior seen from the street)
    for y in (PY0 + 1.5, PY0 + 4.0, PY0 + 6.5):
        box("rameshwaram_lamp", PX0 + 0.8, y - 0.06, FASCIA_Z0 + 0.14, PX1 - 0.4, y + 0.06, FASCIA_Z0 + 0.2)
    # downlights in the soffit
    for x in [PX0 + 0.9 + i * 1.6 for i in range(11)]:
        for y in (PY0 + 0.7, PY0 + 4.0):
            kit.cyl("rameshwaram_lamp", x, y, FASCIA_Z0 + 0.14, 0.07, 0.03, segs=8)


def _canopy(kit):
    """Shallow dark-steel hip roof projecting well forward of the hall, its ridge parallel to the
    street: a deep black eave beam, black hips and ridge, parallel rafters straight up each slope and
    grey glass-louvre slats laid parallel to the eaves (so from the street the front slope reads as
    horizontal pale louvres between vertical black rafters, as in the photos); black posts from the
    hall roof and a separate white beam under the eave. The name band sits clear above the ridge."""
    seg = kit.segment
    steel = "rameshwaram_maroon"
    e, r, run = C_EAVE, C_RIDGE, HIP_RUN
    rise = r - e
    yr = CY0 + FRONT_RUN
    fl, fr = Vector((CXL, CY0, e)), Vector((CXR, CY0, e))
    bl, br = Vector((CXL, CY1, e)), Vector((CXR, CY1, e))
    rl, rr = Vector((CXL + run, yr, r)), Vector((CXR - run, yr, r))
    lift = Vector((0, 0, 0.05))
    # (eave edge, ridge edge) per slope: front, right end, back, left end
    slopes = (((fl, fr), (rl, rr)), ((fr, br), (rr, rr)), ((br, bl), (rr, rl)), ((bl, fl), (rl, rl)))
    n = 9
    for (a0, a1), (c0, c1) in slopes:
        for i in range(n):
            t0, t1 = i / n + 0.02, (i + 1) / n - 0.045  # louvres with open dark gaps between
            _quad(kit, "rameshwaram_poly", (a0.lerp(c0, t0), a1.lerp(c1, t0), a1.lerp(c1, t1), a0.lerp(c0, t1)))
        # a dark underlay just below the slats, so the gaps read black and the roof is dark from above
        drop = Vector((0, 0, -0.12))
        if c0 == c1:
            _quad(kit, "rameshwaram_roof", (a0 + drop, a1 + drop, c0 + drop))
        else:
            _quad(kit, "rameshwaram_roof", (a0 + drop, a1 + drop, c1 + drop, c0 + drop))
    # deep black eave beam round the front and ends; hips and ridge
    for a, b in ((fl, fr), (fl, bl), (fr, br)):
        seg(steel, a + Vector((0, 0, -0.1)), b + Vector((0, 0, -0.1)), 0.24, 0.42)
    for a, c in ((fl, rl), (fr, rr), (bl, rl), (br, rr)):
        seg(steel, a + lift, c + lift, 0.18, 0.2)
    seg(steel, rl + lift, rr + lift, 0.24, 0.24)
    # parallel rafters straight up the front slope (x fixed), each ending on the ridge or a hip
    step = 1.35
    x = CXL + step
    while x < CXR - 0.3:
        u = min(1.0, (x - CXL) / run, (CXR - x) / run)
        seg(steel, Vector((x, CY0, e)) + lift, Vector((x, CY0 + u * FRONT_RUN, e + u * rise)) + lift, 0.12, 0.16)
        x += step
    # and up the end slopes (y fixed)
    y = CY0 + step
    while y < CY1 - 0.3:
        u = min(1.0, (y - CY0) / FRONT_RUN, (CY1 - y) / (CY1 - yr))
        seg(steel, Vector((CXL, y, e)) + lift, Vector((CXL + u * run, y, e + u * rise)) + lift, 0.12, 0.16)
        seg(steel, Vector((CXR, y, e)) + lift, Vector((CXR - u * run, y, e + u * rise)) + lift, 0.12, 0.16)
        y += step
    # posts from the hall roof up to the eave beam, and a thin white beam under the eave
    for x in (CXL + 0.3, CXL / 2, 0.0, CXR / 2, CXR - 0.3):
        yp = PY0 - FASCIA_OUT + 0.1  # on the hall's fascia; the eave beam cantilevers beyond
        kit.box(steel, x - 0.08, yp, ROOF_Z, x + 0.08, yp + 0.16, e - 0.1)
        seg(steel, Vector((x, yp, e - 0.2)), Vector((x, CY0, e - 0.2)), 0.12, 0.14)
    for y in (-4.0, -1.0):
        for sx in (-1, 1):
            xp = CXL + 0.3 if sx < 0 else CXR - 0.3
            kit.box(steel, xp - 0.07, y - 0.07, ROOF_Z, xp + 0.07, y + 0.07, e - 0.3)
    kit.box("rameshwaram_white_beam", CXL, CY0 - 0.14, e - 0.36, CXR, CY0 + 0.1, e - 0.3)


def _street_sign(kit):
    """The low black corner fascia and official channel letters seen from 100 Feet Road."""
    front_y = CY0 - 0.36
    bottom, top = C_EAVE - 0.12, 8.35
    left, right = PX0 - FASCIA_OUT, RB[1] + 0.1
    kit.box("rameshwaram_plate", left, front_y, bottom, right, front_y + 0.24, top)
    kit.box("rameshwaram_steel_black", left, front_y - 0.04, bottom - 0.1,
            right, front_y + 0.32, bottom)
    kit.box("rameshwaram_trim", left, front_y - 0.07, bottom - 0.15,
            right, front_y + 0.3, bottom - 0.11)
    # The published SVG supplies these exact letter outlines and kolam; its words are
    # arranged here to match the horizontal real-world fascia.
    _mark(kit, -9.2, front_y - 0.06, 6.55, 1.9, depth=0.035, mat=CREAM)
    _sign(kit, "the", -5.85, front_y - 0.06, 7.43, 1.1, depth=0.06, mat=CREAM)
    _sign(kit, "ram", -0.75, front_y - 0.06, 6.03, 10.7, depth=0.06, mat=CREAM)
    _sign(kit, "cafe", -5.7, front_y - 0.06, 5.28, 1.35, depth=0.06, mat=CREAM)
    # A second dark plane wraps the corner. The existing right-hand official lockup
    # remains visible below it from the front and side.
    kit.box("rameshwaram_plate", right - 0.28, front_y + 0.24, bottom,
            right, RB[3], top)
    for x in (left + 0.28, 6.65, right - 0.18):
        for offset in (-0.11, 0.11):
            _strand(kit, x + offset, front_y - 0.1, top + 0.02, 2.8,
                    r=0.055, mat="rameshwaram_marigold_orange", segs=6)


# ----------------------------------------------------------- interior ---
def _interior(kit):
    box = kit.box
    y0, y1 = PY1 - 1.3, PY1 - 0.35
    # stainless serving counter with black granite top
    box("rameshwaram_ss", PX0 + 1.2, y0, PLINTH, PX1 - 0.6, y1, PLINTH + 1.0)
    box("rameshwaram_granite", PX0 + 1.1, y0 - 0.12, PLINTH + 1.0, PX1 - 0.5, y1, PLINTH + 1.06)
    # the open kitchen behind the counter: warm-lit back wall, steel hood run, shelves and vessels
    box("rameshwaram_steel_black", PX0 + 0.3, TY0 - 0.05, PLINTH, PX1, TY0, FASCIA_Z0 + 0.2)
    box("rameshwaram_kitchen", PX0 + 0.6, TY0 - 0.07, PLINTH + 1.1, PX1 - 0.3, TY0 - 0.05, 2.15)
    box("rameshwaram_ss", PX0 + 1.0, TY0 - 0.6, 2.2, PX1 - 0.5, TY0 - 0.05, 2.45)
    box("rameshwaram_ss", PX0 + 0.8, TY0 - 0.45, PLINTH + 0.95, PX1 - 0.4, TY0 - 0.08, PLINTH + 1.0)
    for i, x in enumerate((-9.2, -8.3, -6.6, -5.9, -1.5, -0.6, 0.7, 3.9, 4.7)):
        rv = 0.22 + 0.08 * (i % 3)
        kit.cyl("rameshwaram_ss", x, TY0 - 0.35, PLINTH + 1.0, rv, 0.3 + 0.12 * (i % 2), segs=10)
    for x0 in (-9.6, 2.2):
        box("rameshwaram_plate", x0 - 0.05, TY0 - 0.12, 2.7, x0 + 3.85, TY0 - 0.05, 3.62)
        kit.decal(kit.sign("tex_menu.png", "rameshwaram"), (x0, TY0 - 0.13, 2.75), (x0 + 3.8, TY0 - 0.13, 2.75), 0.85,
                  emission=0.8)
    # a small glowing kolam lantern at the back, centre (not a big disc)
    kit.cyl("rameshwaram_brass", -3.0, TY0 - 0.08, 2.9, 0.34, 0.05, segs=16, axis="Y")
    _mark(kit, -3.0, TY0 - 0.12, 2.9, 0.5, depth=0.02, mat="rameshwaram_gold_dim")
    # pendant lamps over the counter
    for x in (-8.5, -5.5, -0.5, 2.5, 5.0):
        _tube(kit, "paint_black", (x, y0 + 0.2, FASCIA_Z0 + 0.2), (x, y0 + 0.2, 3.1), 0.008, segs=4)
        kit.cone("rameshwaram_brass", Matrix.Translation((x, y0 + 0.2, 2.98)), 0.28, 0.06, 0.24, segs=12)
        kit.sphere("rameshwaram_lamp", x, y0 + 0.2, 2.86, 0.08, segs=8, rings=4)
    # black granite standing tables (the darshini's stand-and-eat counters)
    for x in (-8.4, -5.2, -2.0, 1.2, 4.4):
        for y in (-5.2, -2.6):
            kit.cyl("rameshwaram_granite", x, y, PLINTH + 1.02, 0.46, 0.06, segs=16)
            kit.cyl("rameshwaram_steel_black", x, y, PLINTH, 0.06, 1.02, segs=6)
            kit.cyl("rameshwaram_steel_black", x, y, PLINTH, 0.28, 0.04, segs=10)


# ------------------------------------------------------------- torans ---
def _torans(kit, rng):
    """Spaced marigold loops beneath the canopy, with a little uneven hand-work."""
    front_y = PY0 - FASCIA_OUT - 0.18
    top = FASCIA_Z0 - 0.02
    anchors = [PX0 - FASCIA_OUT + 0.2]
    anchors.extend(PX0 - FASCIA_OUT + 0.2 + i * 1.35 for i in range(1, 13))
    anchors.append(PX1 - 0.1)
    anchors = [x for x in anchors if x <= PX1 - 0.1]
    for i, (xa, xb) in enumerate(zip(anchors, anchors[1:])):
        if xb - xa < 0.4:
            continue
        flower = "rameshwaram_marigold_orange" if i % 3 == 0 else "rameshwaram_marigold_yellow"
        _swag(kit, flower, (xa, front_y, top), (xb, front_y, top),
              0.68 + 0.16 * (i % 3), 0.07, n=12, segs=6)
        _strand(kit, xa, front_y, top + 0.02, 0.54 + 0.2 * (i % 4),
                r=0.055, mat=flower, segs=6)
        kit.sphere(flower, xa, front_y, top - 0.04, 0.11, segs=8, rings=5)
    # Thin green leaf bunches mark the tie points, as in the launch photograph.
    for i, x in enumerate(anchors[1:-1:2]):
        _tube(kit, "rameshwaram_leaf", (x - 0.17, front_y - 0.01, top + 0.06),
              (x, front_y - 0.1, top - 0.3 - 0.05 * (i % 2)), 0.025, segs=5)
        _tube(kit, "rameshwaram_leaf", (x + 0.17, front_y - 0.01, top + 0.06),
              (x, front_y - 0.1, top - 0.3 - 0.05 * (i % 2)), 0.025, segs=5)
    # Keep the side elevation dressed as the shop turns the corner.
    side_y = [PY0 - FASCIA_OUT + i * 1.4 for i in range(7)]
    for i, (ya, yb) in enumerate(zip(side_y, side_y[1:])):
        if yb >= PY1:
            break
        _swag(kit, "rameshwaram_marigold_orange" if i % 2 else
              "rameshwaram_marigold_yellow",
              (PX0 - FASCIA_OUT - 0.1, ya, top),
              (PX0 - FASCIA_OUT - 0.1, yb, top), 0.65, 0.055, n=10, segs=5)
    for xc in FRONT_COLS:
        _garland_pillar(kit, xc, PY0 + 0.25, PLINTH, FASCIA_Z0, r=0.065)


def _garland_pillar(kit, x, y, z0, z1, r=0.085, band=0.17):
    """A column sleeved in flower ropes: a banded yellow / jasmine core (tex_strand) with loose strands
    hanging round it at slightly different radii and phases, so the silhouette is soft and bulbous,
    under an orange marigold collar at the top."""
    h = z1 - z0
    kit.cyl(STRAND, x, y, z0, r, h, segs=8)
    for k in range(6):
        a = k / 6 * math.tau + 0.3
        rr = r * (0.85 + 0.12 * (k % 3))
        top = z1 - 0.05 - 0.04 * (k % 2)
        _strand(kit, x + math.cos(a) * rr, y + math.sin(a) * rr, top, h - 0.1 - 0.07 * (k % 3), r=r * 0.55,
                segs=5)
    kit.cyl("rameshwaram_marigold_orange", x, y, z1 - 0.28, r * 1.75, 0.22, segs=10)
    kit.cyl("rameshwaram_marigold_orange", x, y, z0, r * 1.5, 0.12, segs=10)


# --------------------------------------------------------- right block ---
def _plate(kit, x0, x1, z0, z1, yf, depth):
    """Slim black box standing `depth` off the wall at yf, with a thin light edge line."""
    kit.box("rameshwaram_plate", x0, yf - depth, z0, x1, yf, z1)
    e, y = 0.012, yf - depth - 0.003
    for a, b in (((x0, z1 - e), (x1, z1)), ((x0, z0), (x1, z0 + e)), ((x0, z0), (x0 + e, z1)), ((x1 - e, z0), (x1, z1))):
        kit.box("rameshwaram_plate_edge", a[0], y, a[1], b[0], yf - depth, b[1])


def _right_block(kit):
    box = kit.box
    x0, x1, y0, y1, top = RB
    box("rameshwaram_wall", x0, y0, 0.0, x1, y1, top)
    box("rameshwaram_maroon", x0 - 0.05, y0 - 0.05, top, x1 + 0.05, y1, top + 0.12)
    box("rameshwaram_cream_stone", x0 + 0.3, y0 + 0.3, top + 0.12, x1 - 0.3, y1 - 0.3, top + 0.2)
    box("rameshwaram_gold_dim", x0 - 0.05, y0 - 0.05, top + 0.12, x1 + 0.05, y0 + 0.3, top + 0.4)
    cx = (x0 + x1) / 2
    yf = y0
    # the kolam: a flat cut-out gold plate on four stand-off pins
    _mark(kit, cx, yf - 0.12, 3.8, 1.35, depth=0.03)
    for bx in (-0.3, 0.3):
        for bz in (3.35, 4.15):
            kit.cyl("rameshwaram_steel_black", cx + bx, yf - 0.12, bz, 0.015, 0.12, segs=5, axis="Y")
    # THE on its own small black plate, RAMESHWARAM on a long projecting black plate, CAFE below
    # (a T: the small THE box sits right on top of the long RAMESHWARAM box, CAFE box under it)
    _plate(kit, cx - 1.98, cx + 1.98, 2.06, 2.6, yf, 0.1)
    _sign(kit, "ram", cx, yf - 0.1, 2.16, 3.6, depth=0.06)
    _plate(kit, cx - 0.42, cx + 0.42, 2.6, 2.98, yf, 0.1)
    _sign(kit, "the", cx, yf - 0.1, 2.68, 0.6, depth=0.06)
    _plate(kit, cx - 0.5, cx + 0.5, 1.68, 2.06, yf, 0.1)
    _sign(kit, "cafe", cx, yf - 0.1, 1.76, 0.66, depth=0.06)
    # gilded lattice gate right of the block, between two garland-wrapped posts
    g0, g1 = GATE_X
    gy = y0 + 0.3
    for gx in (g0, g1):
        box("rameshwaram_black_stone", gx - 0.1, gy - 0.1, 0.05, gx + 0.1, gy + 0.1, 3.0)
        _garland_pillar(kit, gx, gy - 0.12, 0.05, 3.0, r=0.1)
    box("rameshwaram_black_stone", g0 - 0.12, gy - 0.12, 3.0, g1 + 0.12, gy + 0.12, 3.3)
    for k in range(7):
        bx = g0 + 0.15 + k * (g1 - g0 - 0.3) / 6
        box("rameshwaram_brass", bx - 0.02, gy - 0.02, 0.1, bx + 0.02, gy + 0.02, 2.5)
    for z in (0.12, 0.9, 1.7, 2.45):
        box("rameshwaram_brass", g0 + 0.12, gy - 0.025, z, g1 - 0.12, gy + 0.025, z + 0.06)
    for zc in (0.5, 1.3, 2.1):
        kit.cyl("rameshwaram_brass", (g0 + g1) / 2, gy, zc, 0.22, 0.05, segs=10, axis="Y")
    x = g0
    while x <= g1 + 1e-6:  # a short marigold fringe under the lintel
        _strand(kit, x, gy - 0.16, 3.0, 0.35 + 0.1 * math.sin(x * 9), r=0.035, segs=5)
        x += 0.1


# ---------------------------------------------------------- forecourt ---
def _railing(kit, x0, x1, y, z0, h=0.9, drape=True):
    """Black cast-iron balustrade: rails, balusters with finials; a garland drape on top."""
    box = kit.box
    box("rameshwaram_iron", x0, y - 0.03, z0 + 0.08, x1, y + 0.03, z0 + 0.14)
    box("rameshwaram_iron", x0, y - 0.04, z0 + h - 0.06, x1, y + 0.04, z0 + h)
    n = max(2, int((x1 - x0) / 0.14))
    for k in range(n + 1):
        x = x0 + k * (x1 - x0) / n
        box("rameshwaram_iron", x - 0.012, y - 0.012, z0 + 0.08, x + 0.012, y + 0.012, z0 + h)
    if drape:
        kit.decal(kit.sign("tex_toran.png", "rameshwaram"), (x0, y - 0.07, z0 + 0.05), (x1, y - 0.07, z0 + 0.05),
                  h + 0.05, rough=0.85)
        _tube(kit, "rameshwaram_marigold_orange", (x0, y - 0.07, z0 + h + 0.03), (x1, y - 0.07, z0 + h + 0.03), 0.07)


def _bamboo_arches(kit):
    """Tall, slender orange ladder frames (paired bamboo poles with rungs, as on launch day) along the
    left forecourt, with low yellow / jasmine toran panels and swags strung between them."""
    val = kit.sign("tex_valance.png", "rameshwaram")
    y = -10.1
    posts = (-9.2, -7.6, -6.0, -4.5)
    for i, x in enumerate(posts):
        h = 4.4 - 0.25 * (i % 2)
        for dx in (-0.16, 0.16):
            kit.cyl("rameshwaram_bamboo", x + dx, y, 0.05, 0.045, h, segs=6)
        z = 0.5
        while z < h - 0.1:
            kit.segment("rameshwaram_bamboo", (x - 0.16, y, z), (x + 0.16, y, z), 0.025, 0.025)
            z += 0.45
        # a marigold rope wound up one pole, a tuft at the top
        _strand(kit, x - 0.2, y - 0.05, h - 0.1, h - 0.6, r=0.04, mat="rameshwaram_marigold_orange", segs=5)
        kit.sphere("rameshwaram_marigold_yellow", x, y, h + 0.05, 0.12, segs=6, rings=4)
    for xa, xb in zip(posts, posts[1:]):
        a, b = xa + 0.2, xb - 0.2
        kit.decal(val, (a, y - 0.06, 1.35), (b, y - 0.06, 1.35), 0.5, rough=0.85, emission=0.15)
        _tube(kit, "rameshwaram_marigold_yellow", (a, y - 0.07, 1.85), (b, y - 0.07, 1.85), 0.05, segs=5)
        _swag(kit, "rameshwaram_jasmine", (a, y - 0.1, 1.8), (b, y - 0.1, 1.8), 0.45, 0.035, n=8, segs=5)
        _swag(kit, "rameshwaram_marigold_yellow", (a, y - 0.12, 3.3), (b, y - 0.12, 3.3), 0.6, 0.04, n=8, segs=5)
        for k in range(6):
            xs = a + (k + 0.5) * (b - a) / 6
            _strand(kit, xs, y - 0.1, 1.35, 0.45 + 0.2 * (k % 2), r=0.03, segs=4)


def _nandi(kit, x, y, z, yaw):
    """Recumbent Nandi on a granite pedestal, dark bronze, with a marigold garland."""
    kit.box("rameshwaram_grey_granite", x - 0.55, y - 0.35, z, x + 0.55, y + 0.35, z + 0.55)
    with kit.at(x, y, yaw, z=z + 0.55):
        s = kit.sphere
        s("rameshwaram_bronze", 0.05, 0, 0.3, 0.3, segs=10, rings=6, scale=(1.55, 1.0, 0.95))  # body
        s("rameshwaram_bronze", -0.22, 0, 0.55, 0.16, segs=8, rings=5, scale=(1.0, 1.1, 0.8))  # hump
        s("rameshwaram_bronze", -0.48, 0, 0.62, 0.13, segs=8, rings=5, scale=(1.4, 0.95, 1.0))  # head
        s("rameshwaram_bronze", -0.36, 0, 0.45, 0.14, segs=8, rings=4, scale=(1.0, 1.1, 1.2))  # neck/dewlap
        for side in (-1, 1):
            kit.cone("rameshwaram_bronze", Matrix.Translation((-0.45, side * 0.1, 0.8)), 0.035, 0.01, 0.16, segs=5)
            s("rameshwaram_bronze", -0.4, side * 0.15, 0.68, 0.05, segs=6, rings=3, scale=(0.6, 1.5, 0.6))
            s("rameshwaram_bronze", 0.3, side * 0.22, 0.12, 0.12, segs=6, rings=4, scale=(1.6, 0.8, 0.8))
            s("rameshwaram_bronze", -0.25, side * 0.2, 0.1, 0.1, segs=6, rings=4, scale=(1.6, 0.8, 0.8))
        kit.cyl("rameshwaram_marigold_orange", -0.38, 0, 0.45, 0.19, 0.08, segs=10)


def _forecourt(kit, rng):
    box = kit.box
    # left: a freestanding deep-navy monolith (taller than wide) with the lit gold kolam over two
    # lines of Kannada, "ರಾಮೇಶ್ವರಂ / ಕೆಫೆ", on a low granite step
    lx0, lx1, ly = -11.75, -8.95, -11.45  # a wide freestanding slab, about 2.8 m x 3.4 m
    box("rameshwaram_grey_granite", lx0 - 0.12, ly - 0.12, 0.05, lx1 + 0.12, ly + 0.52, 0.3)
    box("rameshwaram_navy", lx0, ly, 0.3, lx1, ly + 0.4, 3.75)
    box("rameshwaram_steel_black", lx0 - 0.03, ly - 0.03, 3.75, lx1 + 0.03, ly + 0.43, 3.82)
    lc = (lx0 + lx1) / 2
    _mark(kit, lc, ly - 0.03, 2.9, 0.95, depth=0.03)
    _sign(kit, "kannada", lc, ly - 0.03, 0.85, 1.9, depth=0.03)
    _bamboo_arches(kit)
    # the red-carpeted dais at the left kerb (launch-day stage)
    box("rameshwaram_grey_granite", -11.95, -13.35, 0.05, -9.2, -11.75, 0.3)
    box("rameshwaram_red_carpet", -11.9, -13.3, 0.3, -9.25, -11.8, 0.33)
    # the black balustrade with garland drapes along the plinth edge, and the Nandi by the steps
    _railing(kit, PX0 + 0.3, -3.3, PY0 - 0.1, PLINTH)
    _railing(kit, 3.1, 6.2, PY0 - 0.1, PLINTH)
    _nandi(kit, 4.0, PY0 - 0.9, 0.05, 90.0)
    # a garlanded pillar at the block's corner
    _garland_pillar(kit, 6.25, RB[2] - 0.3, 0.05, 3.6, r=0.1)
    # dark granite standees at the kerb, each with the official lockup etched in gold
    for sx in (2.6, -8.2):
        box("rameshwaram_grey_granite", sx - 0.7, -12.75, 0.05, sx + 0.7, -12.15, 0.22)
        box("rameshwaram_plinth_granite", sx - 0.6, -12.62, 0.22, sx + 0.6, -12.3, 1.95)
        kit.decal(kit.sign("tex_logo.png", "rameshwaram"), (sx - 0.45, -12.625, 0.75), (sx + 0.45, -12.625, 0.75),
                  0.9 * 1.09, emission=0.35, rough=0.35)
    # the street edge is open (no railing): a few tall marigold poles at irregular heights
    ey = -HY + 0.25
    for x, h in ((-11.4, 2.3), (-3.55, 2.0), (1.15, 2.2), (11.4, 1.8)):
        kit.cyl("rameshwaram_marigold_orange", x, ey - 0.02, 0.05, 0.06, h + 0.45, segs=8)
        kit.sphere("rameshwaram_marigold_yellow", x, ey - 0.02, 0.5 + h + 0.04, 0.09, segs=6, rings=4)
    # footwear left at the steps (the darshini's shrine corner)
    for k in range(30):
        pile = k // 15
        sx = (-3.25 if pile == 0 else 3.3) + (k % 5) * 0.22 + rng.uniform(-0.06, 0.06)
        sy = PY0 - 1.2 - ((k % 15) // 5) * 0.28 + rng.uniform(-0.06, 0.06)
        with kit.at(sx, sy, rng.uniform(-40, 40), z=0.05):
            for dx in (-0.06, 0.06):
                kit.box(rng.choice(("paint_black", "rameshwaram_bronze", "rameshwaram_pot")), dx - 0.045, -0.13, 0.0,
                        dx + 0.045, 0.13, 0.05)
    # rangoli of marigold petals at the entrance, a lawn bed with a clipped hedge edge on the right
    kit.flat_decal(kit.sign("tex_rangoli.png", "rameshwaram"), -1.1, -11.0, 2.6, 2.6, z=0.055)
    box("grass", 6.6, -12.8, 0.05, 11.6, -10.3, 0.14)
    for a, b in (((6.5, -12.9), (11.7, -12.75)), ((6.5, -10.45), (11.7, -10.3)), ((6.5, -12.9), (6.65, -10.3))):
        box("rameshwaram_leaf", a[0], a[1], 0.05, b[0], b[1], 0.3)
    # white plastic chairs for the elderly waiting in the forecourt
    for i, (x, y, yaw) in enumerate(((-6.4, -12.3, 10), (-5.8, -12.4, -8), (-5.2, -12.2, 25), (-4.6, -12.4, 0))):
        with kit.at(x, y, yaw, z=0.05):
            kit.box("rameshwaram_white_plastic", -0.23, -0.22, 0.42, 0.23, 0.22, 0.46)
            kit.box("rameshwaram_white_plastic", -0.23, 0.18, 0.46, 0.23, 0.22, 0.88)
            for lx in (-0.2, 0.2):
                for ly in (-0.19, 0.19):
                    kit.box("rameshwaram_white_plastic", lx - 0.02, ly - 0.02, 0.0, lx + 0.02, ly + 0.02, 0.42)
    # young saplings in round iron tree guards on the lawn
    for i, (x, y) in enumerate(((11.5, -10.9),)):
        kit.cyl("bark", x, y, 0.12, 0.035, 1.5, segs=5)
        _shrub(kit, x, y, 1.25, 1.3, i + 1)
        for k in range(8):
            a = k / 8 * math.tau
            gx, gy = x + math.cos(a) * 0.32, y + math.sin(a) * 0.32
            kit.box("rameshwaram_iron", gx - 0.012, gy - 0.012, 0.12, gx + 0.012, gy + 0.012, 1.3)
        for gz in (0.5, 1.25):
            kit.cyl("rameshwaram_iron", x, y, gz, 0.33, 0.03, segs=10)
    # planters with small trees
    for i, (x, y) in enumerate(((-8.2, -8.95), (-4.4, -8.95), (5.5, -10.0))):
        kit.cyl("rameshwaram_pot", x, y, 0.05, 0.4, 0.55, segs=12, r_top=0.46)
        kit.cyl("soil", x, y, 0.5, 0.42, 0.06, segs=12)
        _shrub(kit, x, y, 0.55, rng.uniform(1.2, 1.6), i)


def _shrub(kit, x, y, z, h, v):
    from props import trees

    _tree_materials(kit)
    with kit.at(x, y, 70.0 * v, z=z, scale=h / trees.REF_H):
        trees.build(kit, "shrub", variant=v % 3)


def _tree_materials(kit):
    from props import trees

    work = Path(tempfile.gettempdir()) / "rameshwaram_trees"
    work.mkdir(exist_ok=True)
    trees.materials(kit, work)


ROOF_Z0 = T_TOP + 0.95  # top of the tower's black coping: the walkable roof
MAROON = "hero_paint_maroon"
CREAM_PAINT = "hero_paint_cream"


def _crown(kit, cx, cy, z):
    """Tall gopuram: nine tapering tiers (orange / cream / gold / maroon bays with pilasters and a little
    barrel roof on each), a vaulted shikhara and three brass kalashas. Faces +x, on the far roof edge."""
    mats = ("rameshwaram_marigold_orange_flat", "hero_paint_cream", "rameshwaram_gold_bright")
    n_t = 9
    for i in range(n_t):
        w = 11.4 - i * 1.0
        d = 1.9 - i * 0.12
        h = 1.2
        kit.box(mats[i % 3], cx - d / 2, cy - w / 2, z, cx + d / 2, cy + w / 2, z + h)
        n = max(3, int(w / 1.0))
        for k in range(n):  # recessed maroon bays with cream pilasters between
            ny = cy - w / 2 + 0.5 + k * (w - 1.0) / (n - 1)
            kit.box("rameshwaram_maroon", cx + d / 2, ny - 0.22, z + 0.2, cx + d / 2 + 0.06, ny + 0.22, z + h - 0.2)
            kit.box("hero_paint_cream", cx + d / 2, ny + 0.3, z + 0.1, cx + d / 2 + 0.1, ny + 0.4, z + h - 0.1)
        z += h
        kit.box("rameshwaram_gold_bright", cx - d / 2 - 0.12, cy - w / 2 - 0.12, z, cx + d / 2 + 0.12,
                cy + w / 2 + 0.12, z + 0.18)
        # a small barrel-vault on top of the tier ledge
        kit.cyl("rameshwaram_maroon", cx, cy + (w - 0.8) / 2, z + 0.18, 0.28, w - 0.8, segs=8, axis="Y")
        z += 0.18
    kit.box("rameshwaram_maroon", cx - 0.5, cy - 1.8, z, cx + 0.5, cy + 1.8, z + 0.5)
    kit.cyl("rameshwaram_gold_bright", cx, cy + 1.8, z + 0.5, 0.55, 3.6, segs=10, axis="Y")
    z += 1.05
    for dy in (-1.5, 0.0, 1.5):  # big brass kalashas
        kit.cyl("rameshwaram_gold_bright", cx, cy + dy, z, 0.32, 0.5, segs=8, r_top=0.2)
        kit.cyl("rameshwaram_gold_bright", cx, cy + dy, z + 0.5, 0.1, 0.4, segs=6)
        kit.cyl("rameshwaram_gold_bright", cx, cy + dy, z + 0.9, 0.2, 0.35, segs=8, r_top=0.0)


def _roof_top(kit):
    z = ROOF_Z0
    _hero.materials(kit)
    _hero.paint(kit, "maroon", "#7A1F24")
    _hero.paint(kit, "cream", "#F1E3C2")
    kit.flat("rameshwaram_marigold_orange_flat", "#E8791E", rough=0.6)
    kit.flat("rameshwaram_gold_bright", "#E8B03A", rough=0.35, metal=0.5, emission=("#F0A838", 0.5))
    sign_dir = Path(__file__).resolve().parent.parent / "signs" / "rameshwaram"
    # billboard: the wordmark ONLY (official name block), cream on maroon, leaning back to the camera
    _hero.roof_sign(kit, sign_dir / "hero_wordmark_cream.png", 5.7, 6.75, z, 11.8, facing=Vector((1, 0, 0)),
                    panel=MAROON, frame="rameshwaram_maroon", legs=0.3, tilt_deg=12.0, pad=0.45, emission=0.35)
    # the official gold lotus-knot mark, HUGE, once, on a bordered maroon roof panel
    sx0, sx1, sy0, sy1 = -4.5, 1.7, 0.8, 12.7
    kit.box(MAROON, sx0, sy0, z, sx1, sy1, z + 0.05)
    kit.box("hero_paint_cream", sx0 + 0.15, sy0 + 0.15, z + 0.05, sx1 - 0.15, sy1 - 0.15, z + 0.08)
    kit.box("rameshwaram_gold_bright", sx0 + 0.5, sy0 + 0.5, z + 0.08, sx1 - 0.5, sy1 - 0.5, z + 0.11)
    kit.box(MAROON, sx0 + 0.65, sy0 + 0.65, z + 0.11, sx1 - 0.65, sy1 - 0.65, z + 0.14)
    _hero.roof_logo(kit, sign_dir / "hero_mark_gold.png", (sx0 + sx1) / 2, (sy0 + sy1) / 2, sx1 - sx0 - 1.5,
                    sy1 - sy0 - 1.5, z + 0.14)
    _crown(kit, -5.6, 6.75, z)
    # the lower bay roof in front of the tower: marigold-orange pots
    bz = BAY[4] + 0.95
    for i, y in enumerate((4.0, 5.2, 6.4)):
        parts.ac_unit(9.6, y, bz, size=0.9, seed=i + 7)
    for k, y in enumerate((3.4, 5.0, 6.6, 8.2, 9.8, 11.4)):
        kit.cyl("rameshwaram_brass", 7.2, y, bz, 0.28, 0.4, segs=8, r_top=0.2)
        kit.sphere("rameshwaram_marigold_orange", 7.2, y, bz + 0.62, 0.32, segs=8, rings=5)


def _trees(kit):
    from props import trees

    _tree_materials(kit)
    # Keep the storefront's official wordmark clear from the road. The taller
    # avenue trees still frame the block outside this plot.
    for x, y, h, sp, v in ((-11.4, -12.6, 6.2, "neem", 1), (11.6, -12.6, 5.5, "honge", 0)):
        with kit.at(x, y, 35.0 * v, scale=h / trees.REF_H):
            trees.build(kit, sp, variant=v)
        # marigold strands tied round the trunk and hanging down it
        for k in range(8):
            a = k / 8 * math.tau
            _strand(kit, x + math.cos(a) * 0.2, y + math.sin(a) * 0.2, 2.7, 2.3 + 0.2 * (k % 2), r=0.05,
                    mat="rameshwaram_marigold_orange", segs=5)
        kit.cyl("rameshwaram_marigold_yellow", x, y, 2.6, 0.26, 0.14, segs=10)
    # a slender areca palm by the entrance
    with kit.at(-4.3, -11.1, 20.0, scale=6.5 / trees.REF_H):
        trees.build(kit, "areca", variant=1)


# -------------------------------------------------------------- people ---
# weighted toward everyday shirts, jeans and kurtas (the real queue is mostly muted office / casual wear)
WARDROBE = ("shirt_m", "jeans_m", "salwar", "kurta_m", "shirt_m", "office_m", "jeans_w", "office_m", "kurta_w",
            "saree", "shirt_m", "jeans_m", "office_w", "jeans_m", "kurta_m", "shirt_m")


def _people(kit, rng):
    from props import people_vehicles as pv

    pv.materials(kit)
    seed = 1200

    order = list(range(len(WARDROBE)))
    rng.shuffle(order)

    def put(x, y, yaw, pose, z=0.05):
        nonlocal seed
        with kit.at(x, y, yaw, z=z):
            pv.person(kit, seed, pose=pose, outfit=WARDROBE[order[(seed // 7) % len(order)]])
        seed += 7

    # the queue: a loose, uneven column from the street gap to the steps (families bunch up, some
    # turn to talk, a few stand out of line on their phones)
    y = -13.0
    while y < -8.7:
        n = rng.choice((1, 2, 2, 3))  # families and friends bunch up, 1-3 abreast
        for k in range(n):
            dx = (k - (n - 1) / 2) * 0.55 + rng.uniform(-0.2, 0.2)
            pose = rng.choice(("stand", "stand", "phone", "talk"))
            yaw = 180 + rng.uniform(-35, 35) if pose != "talk" else rng.choice((90, 270)) + rng.uniform(-30, 30)
            put(-1.2 + dx, y + rng.uniform(-0.12, 0.12), yaw, pose)
        y += rng.uniform(0.5, 0.75)
    # a knot of people on the steps and at the counter mouth
    for x, y in ((-2.4, PY0 - 0.2), (1.6, PY0 - 0.3), (0.6, PY0 + 0.6), (-0.8, PY0 + 1.0), (2.4, PY0 + 0.8)):
        put(x, y, 180 + rng.uniform(-40, 40), "stand", z=PLINTH if y > PY0 else 0.3)
    # standing diners at the granite tables
    for x in (-8.4, -5.2, -2.0, 1.2, 4.4):
        for y in (-5.2, -2.6):
            if rng.random() < 0.75:  # web budget: the hall's diners are mostly hidden by the torans
                continue
            for ang in rng.sample((0, 120, 240), 2):
                dx, dy = math.sin(math.radians(ang)) * 0.75, -math.cos(math.radians(ang)) * 0.75
                put(x + dx, y + dy, ang + 180, ("stand", "talk", "phone")[seed % 3], z=PLINTH)
    # at the counter
    for x in (-4.0, 0.5):
        put(x, PY1 - 1.9, 180, "stand", z=PLINTH)
    # waiting in the forecourt
    for x, y, yaw in ((-6.5, -11.7, 20), (-5.8, -11.9, 200), (4.6, -12.6, 150), (0.4, -10.0, 200),
                      (-2.4, -12.2, 210), (2.1, -9.3, 180), (-4.0, -10.4, 160), (-3.6, -9.6, 230),
                      (1.4, -11.4, 140), (3.9, -11.2, 190),
                      (-2.9, -11.3, 180)):
        put(x, y, yaw, ("talk", "phone")[seed % 2])
    pv.bake(kit)
