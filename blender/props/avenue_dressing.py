"""100 Feet Road dressing: rain-tree canopy, street furniture, parked and moving life.

Every builder works at the local origin with ground at z = 0 and its front toward −y:

    rain_tree(kit, height=16, spread=18, seed=0)   Samanea saman (8 habits, RAIN_VARIANTS); crown leans toward −y
    tall_tree(kit, height=17, seed=0)              tall thin mahogany / honge type, sparse high crown
    palm(kit, seed=0)                              seed % 3: royal palm, areca (supari) palm, coconut
    gulmohar(kit, height=11, spread=14, seed=0)    flame tree, scarlet clumps over feathery green
    tabebuia_pink(kit, height=9, seed=0)           pink trumpet tree
    plant_trees(kit, avenue_info, road, fz, kerb)  mixed, irregular planting of the tree pits
    street_light(kit, double=False, height=10)     galvanised pole, curved arm(s) + flat LED head over −y
    cable_pole(kit, span_to=None, transformer=False, seed=0)
                                                   PSC pole, crossarm, junction boxes, cable coils;
                                                   span_to=(x, y) strings wires to a pole standing there
    cable_span(kit, a, b, sag=0.8, n=6, seed=0)    sagging cable bundle between two local 3D points
    bus_shelter(kit)                               BBMP blue shelter, ad lightbox, route panel, twin bins
    direction_sign(kit, lines=(...), span=10.5)    BDA gantry; posts at x = 0 and x = span, face −y
    traffic_signal(kit, arm=4.5)                   striped pole, arm along +x, heads face −y
    bollards(kit, n=6), tree_guard(kit), bbmp_bin(kit)
    scooter_row(kit, n=8, seed=0)                  parked scooters/motorcycles along x, noses toward −y
    pedestrian(kit, seed=0, pose=None)             Bengaluru pedestrian (props/people_vehicles.py, ≤ 1.2k tris)
    talking_pair(kit, seed=0)                      two people chatting, facing each other across x

    dress_avenue(kit, avenue_info, seed=0)         scatter all of the above along a road
    build(kit, variant="showcase" | "lineup" | "trees")

`avenue_info` (from the road module; all coordinates in the current kit frame):
    polyline        [(x, y), ...] road centreline
    widths          {"carriageway": kerb-to-kerb minus median (m), "median": m, "footpath": m}
    tree_pits       [(x, y) | {"pos": (x, y)}]   trees; orientation comes from the polyline
    pole_spots      [(x, y) | {...}]             alternately street lights and cable poles
    parking_slots   [(x, y) | {...}]             scooter rows or parked cars/autos
    bus_stop_spots  [(x, y) | {...}]             shelter centre on the footpath
    junctions       optional [(x, y)]            signals (default: both ends of the polyline)
    footpath_z, road_z  optional surface heights (defaults 0.15 and 0.0)
Objects are oriented from the nearest polyline segment: fronts face the centreline, traffic
keeps left. Repeated assets are baked once into hidden source objects and placed as linked
duplicates (shared mesh data), so the glTF export stays light.

Textures (HTML → headless Chrome, Kannada shaped by Noto Sans Kannada) live in
blender/signs/avenue_dressing/ (sources in src/: dressing.html + dressing.mjs). The ads,
the bus-route table and the fly posters are fictional.
"""

import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector, noise

from props import ghibli
from props import people_vehicles as pv
from props import street_life as sl
from props import trees as tr

SIGNS = "avenue_dressing"
FOOTPRINT = (44.0, 160.0)
WORK = Path.home() / "indiranagar" / "work" / "ghibli_tex"
COL = tr.COLOR_ATTR
PEOPLE = "dr_people"
LEAF = tr.LEAF_MAT

# canopy tone sets (light top, mid body, cool shadow underside), sRGB
tr.TONES.setdefault("dr_rain", ("#A9CB5C", "#5E9443", "#244A3E"))
tr.TONES.setdefault("dr_rain2", ("#BACF66", "#71994A", "#2D5042"))
tr.TONES.setdefault("dr_rain3", ("#98C257", "#4F8A45", "#1F4640"))
tr.TONES.setdefault("dr_flame", ("#FF9160", "#E4492D", "#A13131"))
tr.TONES.setdefault("dr_feather", ("#B5D56E", "#6FA24C", "#2E5A43"))
tr.TONES.setdefault("dr_pink", ("#FFD9E8", "#F29BC3", "#B26A9E"))
tr.TONES.setdefault("dr_sapling", ("#B9DA70", "#6FA64B", "#335F40"))
RAIN_TONES = ("dr_rain", "dr_rain2", "dr_rain3")

GANTRY_TEX = {
    ("whitefield", "mgroad", "koramangala"): "gantry_a.png",
    ("domlur", "oldairportroad", "indiranagar"): "gantry_b.png",
}
POSTERS = ("poster_pg.png", "poster_tuition.png", "poster_tolet.png")
SKIN = ("#8A5638", "#6B4229", "#A06A45", "#7A4B30", "#B07A52", "#5E3A24")
HAIR = ("#15110E", "#1E1712", "#2A1D15")
SAREE = ("#C2185B", "#E65100", "#6A1B9A", "#00897B", "#F9A825", "#1565C0", "#2E7D32", "#AD1457")
BRIGHT = ("#F2F2EE", "#3E6FB0", "#C9483B", "#6A8F3A", "#E0B040", "#2F3A56", "#E27D9E", "#7FB7D8", "#F08A3C")
TWO_WHEELER = ("#1B1D20", "#E9E9E6", "#A51D1D", "#6F7479", "#1F3F7A", "#2E6B3A", "#C9C9C4", "#8A1E3A")


# ================================================================ materials ===
def _vc_material(kit, name, rough=0.8):
    """Principled material whose base colour is the per-vertex COLOR_0 ("Col")."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = COL
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


def _lace_image():
    """Feathery foliage lace: soft leaf clumps with ragged, frond-like edges and sky holes (tileable)."""
    name = "dr_leaf_lace"
    if name in bpy.data.images:
        return bpy.data.images[name]
    import numpy as np  # noqa: PLC0415 - Blender ships numpy; keep the module import light

    size = 512
    vn = ghibli.value_noise
    field = 0.55 * vn(size, 96, 71) + 0.3 * vn(size, 40, 72) + 0.15 * vn(size, 16, 73)
    edge = vn(size, 5, 74) - 0.5
    alpha = (field + 0.16 * edge > 0.5).astype(np.float32)
    # small leaflet-sized holes inside the clumps so light still flickers through
    alpha *= (vn(size, 7, 75) > 0.22).astype(np.float32)
    shade = np.clip(0.72 + 0.9 * (field - 0.5) + 0.08 * (vn(size, 12, 76) - 0.5), 0.55, 1.0)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = shade
    rgba[..., 3] = alpha
    image = bpy.data.images.new(name, size, size, alpha=True)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(WORK / f"{name}.png")
    image.file_format = "PNG"
    image.save()
    return image


def _lace_material(kit, name="dr_lace"):
    """Alpha-clipped leaf lace x COLOR_0: lets dappled sun through the crown (glTF alphaMode MASK)."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _lace_image()
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = COL
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(vcol.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    clip = nt.nodes.new("ShaderNodeMath")
    clip.operation = "ROUND"  # the glTF exporter reads Round as alpha clip 0.5
    nt.links.new(tex.outputs["Alpha"], clip.inputs[0])
    nt.links.new(clip.outputs["Value"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Specular IOR Level"].default_value = 0.2
    mat.use_backface_culling = False
    kit.MATS[name] = mat
    kit.TILE[name] = 3.2
    return mat


def _materials(kit):
    if "dr_bark" in kit.MATS:
        return
    WORK.mkdir(parents=True, exist_ok=True)
    if "paint" not in ghibli.TEXTURES:
        ghibli.TEXTURES.update(paint=ghibli.paint_grain(WORK), ground=ghibli.ground_grain(WORK),
                               slab=ghibli.slab_grain(WORK), grass=ghibli.grass_texture(WORK),
                               tiles=ghibli.tile_texture(WORK))
    tex = ghibli.TEXTURES
    tr.materials(kit, WORK)
    p = ghibli.paint
    p(kit, "dr_bark", "#6E5A4A", tex["paint"], tile=1.2)
    p(kit, "dr_whitewash", "#F1EDE4", tex["paint"], tile=1.0)
    p(kit, "dr_redband", "#B8412F", tex["paint"], tile=1.0)
    p(kit, "dr_road", "#BDB8AE", tex["ground"], tile=6.0)
    p(kit, "dr_road_dark", "#A8A399", tex["ground"], tile=6.0)
    p(kit, "dr_pavers_grey", "#9C9892", tex["slab"], tile=1.6)
    p(kit, "dr_pavers_red", "#B06A58", tex["slab"], tile=1.2)
    p(kit, "dr_earth", "#A77553", tex["ground"], tile=3.0)
    p(kit, "dr_litter", "#B98F58", tex["ground"], tile=2.0)
    p(kit, "dr_katte", "#CFC6B6", tex["paint"], tile=1.5)
    p(kit, "dr_kerb", "#C9C3B6", tex["paint"], tile=2.0, bevel=True)
    p(kit, "dr_forecourt", "#D8D0C2", tex["slab"], tile=3.0)
    p(kit, "dr_concrete_pole", "#BDB9AF", tex["paint"], tile=2.0)
    for name, col in (("dr_bldg_cream", "#F1E6CF"), ("dr_bldg_white", "#F4F0E8"), ("dr_bldg_pink", "#EBC5BE"),
                      ("dr_bldg_ochre", "#E5BF76"), ("dr_bldg_grey", "#C9CCCB"), ("dr_bldg_mint", "#C7DCCB")):
        p(kit, name, col, tex["paint"], tile=3.0)
    f = kit.flat
    f("dr_galv", "#A9B0B3", rough=0.45, metal=0.5)
    f("dr_galv_dark", "#6E7478", rough=0.5, metal=0.4)
    f("dr_cable", "#1A1B1D", rough=0.6)
    f("dr_blue", "#1F5AA6", rough=0.45)
    f("dr_blue_dark", "#17457F", rough=0.5)
    f("dr_black", "#1E1E1E", rough=0.55)
    f("dr_white", "#EDEDE8", rough=0.5)
    f("dr_yellow", "#F2C200", rough=0.5)
    f("dr_steel", "#C3C8CB", rough=0.3, metal=0.9)
    f("dr_insulator", "#EDEBE5", rough=0.25, coat=0.4)
    f("dr_box_grey", "#8F9892", rough=0.6)
    f("dr_box_green", "#5E7D63", rough=0.6)
    f("dr_led", "#F4F8FF", rough=0.3, emission=("#E8F0FF", 3.0))
    f("dr_sig_red", "#FF2A1A", rough=0.3, emission=("#FF2A1A", 6.0))
    f("dr_sig_off", "#2A2A26", rough=0.3)
    f("dr_sig_amber", "#5A3E10", rough=0.3)
    f("dr_sig_green", "#12402A", rough=0.3)
    f("dr_timer", "#FF3B20", rough=0.3, emission=("#FF3B20", 3.0))
    f("dr_reflector", "#FFB21A", rough=0.3, emission=("#FFB21A", 0.6))
    f("dr_bin_blue", "#2366B8", rough=0.5)
    f("dr_glass", "#6F8FA3", rough=0.15, metal=0.2, coat=0.6)
    f("dr_marking", "#F3F0E6", rough=0.7)
    f("dr_lightbox_back", "#2B2D30", rough=0.5)
    _vc_material(kit, PEOPLE)
    _lace_material(kit)
    _bark_material(kit)


# ================================================================ geometry ===
def _frames(pts):
    """Parallel-transport frames (tangent, normal, binormal) along a polyline."""
    out, prev = [], None
    for i in range(len(pts)):
        t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        t = t.normalized() if t.length > 1e-9 else Vector((0, 0, 1))
        if prev is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = t.cross(ref).normalized()
        else:
            n = prev - t * prev.dot(t)
            n = n.normalized() if n.length > 1e-6 else t.orthogonal().normalized()
        out.append((t, n, t.cross(n)))
        prev = n
    return out


def tube_geom(pts, radii, sides=6, closed=False, lobe=None, cap=False):
    """Tapered tube through `pts` (outward winding). lobe(i, angle) scales ring radii."""
    pts = [Vector(p) for p in pts]
    verts, faces = [], []
    for i, (p, r, (_, n, b)) in enumerate(zip(pts, radii, _frames(pts))):
        for k in range(sides):
            a = k / sides * math.tau
            rr = r * (lobe(i, a) if lobe else 1.0)
            verts.append(tuple(p + (n * math.cos(a) + b * math.sin(a)) * rr))
    rings = len(pts)
    for i in range(rings if closed else rings - 1):
        j = (i + 1) % rings
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, j * sides + k2, j * sides + k))
    if cap:
        faces.append(tuple(range((rings - 1) * sides, rings * sides)))
    return verts, faces


def ellipsoid_geom(c, r, segs=8, rings=6):
    cx, cy, cz = c
    rx, ry, rz = r
    verts = [(cx, cy, cz - rz)]
    for i in range(1, rings):
        th = -math.pi / 2 + math.pi * i / rings
        for k in range(segs):
            a = k / segs * math.tau
            verts.append((cx + rx * math.cos(th) * math.cos(a), cy + ry * math.cos(th) * math.sin(a), cz + rz * math.sin(th)))
    verts.append((cx, cy, cz + rz))
    top = len(verts) - 1
    ring = lambda i, k: 1 + (i - 1) * segs + k % segs  # noqa: E731
    faces = [(0, ring(1, k + 1), ring(1, k)) for k in range(segs)]
    for i in range(1, rings - 1):
        faces += [(ring(i, k), ring(i, k + 1), ring(i + 1, k + 1), ring(i + 1, k)) for k in range(segs)]
    faces += [(ring(rings - 1, k), ring(rings - 1, k + 1), top) for k in range(segs)]
    return verts, faces


def loft_geom(rings, sides=8, caps=True):
    """Stack of horizontal ellipses [(cx, cy, z, rx, ry)], bottom to top."""
    verts, faces = [], []
    for cx, cy, z, rx, ry in rings:
        for k in range(sides):
            a = k / sides * math.tau
            verts.append((cx + rx * math.cos(a), cy + ry * math.sin(a), z))
    for i in range(len(rings) - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k))
    if caps:
        faces.append(tuple(reversed(range(sides))))
        n = len(rings) - 1
        faces.append(tuple(range(n * sides, (n + 1) * sides)))
    return verts, faces


BOX_FACES = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def obox_geom(matrix, sx, sy, sz):
    verts = []
    for z in (-0.5, 0.5):
        for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            verts.append(tuple(matrix @ Vector((x * sx, y * sy, z * sz))))
    return verts, list(BOX_FACES)


def bar_geom(a, b, w, h):
    """Box from a to b (width w, height h), like kit.segment."""
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = d.to_track_quat("X", "Z").to_matrix().to_4x4()
    return obox_geom(Matrix.Translation((a + b) / 2) @ rot, d.length, w, h)


def emit(kit, mat, geom, col=None):
    """Write (verts, faces) in the current kit frame; `col` (hex) fills COLOR_0."""
    verts, faces = geom
    bm = kit.bm_for(mat)
    m = kit.xf()
    # add the colour layer before creating verts: a new layer invalidates BMVert references
    layer = None
    if col is not None:
        layer = bm.verts.layers.float_color.get(COL) or bm.verts.layers.float_color.new(COL)
    vs = [bm.verts.new(m @ Vector(v)) for v in verts]
    if layer is not None:
        c = tr.lin(col)
        for v in vs:
            v[layer] = (c.x, c.y, c.z, 1.0)
    for f in faces:
        bm.faces.new([vs[i] for i in f])


def tube(kit, mat, pts, radii, sides=6, **kw):
    emit(kit, mat, tube_geom(pts, radii, sides, **kw))


def bezier(p0, p1, p2, p3, n):
    p0, p1, p2, p3 = (Vector(p) for p in (p0, p1, p2, p3))
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(p0 * u ** 3 + p1 * 3 * u * u * t + p2 * 3 * u * t * t + p3 * t ** 3)
    return out


# ================================================================ instancing ===
SRC = {}


def _alive(parts):
    try:
        return all(p.name for p in parts)
    except ReferenceError:
        return False


def _src_collection():
    coll = bpy.data.collections.get("dressing_sources")
    if coll is None:
        coll = bpy.data.collections.new("dressing_sources")
        bpy.context.scene.collection.children.link(coll)
    lc = bpy.context.view_layer.layer_collection.children.get(coll.name)
    if lc:
        lc.exclude = True
    return coll


def source(kit, key, builder):
    """Bake builder() (at an identity frame) once into hidden per-material source objects."""
    if key in SRC and _alive(SRC[key]):
        return SRC[key]
    layer = f"_dr_src_{key}"
    before = set(bpy.data.objects)
    kit._XF.append(Matrix.Identity(4))
    try:
        with kit.layer(layer):
            builder()
    finally:
        kit._XF.pop()
    parts = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]  # decals
    for bm_key in [k for k in kit.BMS if k[0] == layer]:
        bm = kit.BMS.pop(bm_key)
        mat_name = bm_key[1]
        if not bm.faces:
            bm.free()
            continue
        kit.box_uv(bm, kit.TILE.get(mat_name, 1.0))
        mesh = bpy.data.meshes.new(f"dr_{key}__{mat_name}")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(kit.MATS[mat_name])
        parts.append(bpy.data.objects.new(mesh.name, mesh))
    coll = _src_collection()
    for o in parts:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        o["layer"] = layer
        o.data.shade_smooth()
        try:
            o.data.set_sharp_from_angle(angle=math.radians(70))  # smooth low-poly tubes, keep box corners
        except (AttributeError, TypeError):
            pass
    SRC[key] = parts
    return parts


# ---- critic-camera stand-off: parked / moving vehicles and loose street clutter never spawn in the first few
# metres of a pinned critic view (district.CRITIC_PINS, read from the calling script's globals). People and
# two-wheelers may come as close as CAM_NEAR_SMALL (ref_26 has a passer-by right at the lens, ref_02 riders
# ~8 m out), but off the middle of the frame: the central CAM_CENTRE of the view stays clear out to CAM_NEAR.
CAM_NEAR = 9.0  # metres in front of a pinned eye kept free of vehicles and clutter
CAM_NEAR_SMALL = 3.8  # ... of people and two-wheelers
CAM_CENTRE = 0.3  # fraction of the half-width kept clear of small things between CAM_NEAR_SMALL and CAM_NEAR
CAM_NEAR_TALL = 35.0  # ... and of buses
CLUTTER_R = (("bus", 6.5), ("car_", 2.6), ("auto", 1.8), ("scooter_r", 1.1), ("bike_r", 1.2), ("pk2w_", 1.1),
             ("helmet_", 1.1), ("ped_mark", 0.0), ("ped", 0.5), ("pstand_", 0.5), ("pair_", 1.0), ("psit_", 0.5),
             ("guard_stand", 0.7), ("guard_sit", 0.7), ("signpost_", 0.5))
SMALL_KEYS = ("scooter_r", "bike_r", "pk2w_", "helmet_", "ped_", "pstand_", "pair_", "psit_", "guard_stand")
_PINS = None
_PIN_NAMES = {}


def critic_pins():
    """[(eye x, eye y, dir x, dir y, tan half-fov)] of the calling district's CRITIC_PINS, [] elsewhere."""
    global _PINS
    if _PINS is None:
        _PINS = []
        f = sys._getframe(1)
        while f is not None:
            pins = f.f_globals.get("CRITIC_PINS")
            if isinstance(pins, dict):
                for name, pin in pins.items():
                    (ex, ey, _), (lx, ly, _) = pin["eye"], pin["look"]
                    n = math.hypot(lx - ex, ly - ey) or 1.0
                    _PINS.append((ex, ey, (lx - ex) / n, (ly - ey) / n, 18.0 / pin["lens"]))
                    _PIN_NAMES[name] = _PINS[-1]
                break
            f = f.f_back
    return _PINS


def critic_pin(name):
    """(eye x, eye y, dir x, dir y, tan half-fov) of one named critic pin, or None."""
    critic_pins()
    return _PIN_NAMES.get(name)


def camera_blocked(x, y, r=0.6, near=CAM_NEAR, small=False):
    """True if a thing of radius r at world (x, y) would stand in the first `near` m of a critic view.

    small (people, two-wheelers): only the first CAM_NEAR_SMALL m are kept clear across the whole frame; out to
    `near` just the middle CAM_CENTRE of it (no figure or bike planted dead centre in front of the lens)."""
    for ex, ey, dx, dy, half in critic_pins():
        vx, vy = x - ex, y - ey
        a = vx * dx + vy * dy
        lat = abs(-vx * dy + vy * dx)
        if math.hypot(vx, vy) < r + 1.0:
            return True
        reach = min(near, CAM_NEAR_SMALL) if small else near
        if -r < a < reach + r and lat < max(a, 0.0) * half + r + 0.4:
            return True
        if small and -r < a < near + r and lat < max(a, 0.0) * half * CAM_CENTRE + r:
            return True
    return False


def in_frame_centre(x, y, frac=0.3, far=45.0):
    """True if world (x, y) sits in the middle `frac` of any critic view within `far` m (hero-prop test)."""
    for ex, ey, dx, dy, half in critic_pins():
        vx, vy = x - ex, y - ey
        a = vx * dx + vy * dy
        if 0 < a < far and abs(-vx * dy + vy * dx) < a * half * frac:
            return True
    return False


PERSON_SCALE_KEYS = ("ped_dlv_", "pstand_", "pair_", "psit_")


def put(kit, key, x, y, rot_deg=0.0, z=0.0, scale=1.0, force=False):
    """Linked duplicates of a baked source at local (x, y, z); scale may be (sx, sy, sz).

    force skips the critic-camera stand-off (hand-staged reference props such as ref_26's parked hatchbacks)."""
    if scale == 1.0 and (key.startswith(PERSON_SCALE_KEYS) or (key.startswith("ped_") and key != "ped_mark")):
        # no two figures the same height: deterministic 0.94-1.09 by position, and far figures read child-sized
        # next to the cars, so the whole crowd runs slightly large
        hh = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
        scale = 1.0 + 0.03 + 0.12 * (hh - math.floor(hh)) - 0.06
    s = scale if isinstance(scale, (tuple, list)) else (scale, scale, scale)
    m = (kit.xf() @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(rot_deg), 4, "Z")
         @ Matrix.Diagonal((*s, 1.0)))
    r = next((rad for pre, rad in CLUTTER_R if key.startswith(pre)), None)
    near = CAM_NEAR_TALL if key.startswith("bus") else CAM_NEAR  # a bus 20 m out still walls off the view
    if not force and r is not None and camera_blocked(m.translation.x, m.translation.y, r, near,
                                                      small=key.startswith(SMALL_KEYS)):
        return []
    out = []
    for part in SRC[key]:
        inst = bpy.data.objects.new(part.name + ".i", part.data)
        kit.link(inst)
        inst.matrix_basis = m @ part.matrix_basis
        out.append(inst)
    return out


# ================================================================ trees ===
class Crown(tr.Canopy):
    """trees.Canopy with a per-puff subdivision level (big clumps smooth, fringe puffs light)."""

    def __init__(self, kit, seed):
        super().__init__(kit, seed)
        self.subs = []

    def puff(self, tones, c, r, squash=0.5, shade=0, sub=2):
        self.blob(tones, c, r, squash, shade)
        self.subs.append(sub)

    def emit_mixed(self, amp=0.08, freq=0.5):
        # Blender 5 icospheres count from the bare icosahedron: sub 1 → 80 faces, sub 2 → 320
        parts = [self._puff(i, self.subs[i] + 1, amp, freq) for i in range(len(self.blobs))]
        m = self.kit.xf()
        target = self.kit.bm_for(LEAF)
        layer = target.verts.layers.float_color.get(COL) or target.verts.layers.float_color.new(COL)
        tris = 0
        for tmp, verts, faces in parts:
            vmap = {}
            for f in faces:
                for v in f:
                    if v not in vmap:
                        p, col = verts[v]
                        nv = target.verts.new(m @ p)
                        nv[layer] = (col.x, col.y, col.z, 1.0)
                        vmap[v] = nv
                target.faces.new([vmap[v] for v in f])
                tris += len(f) - 2
            tmp.free()
        return tris


# ---- bark: fissured grey texture x per-vertex colour on cylindrical UVs ----
BARK_MAT = "dr_bark_vc"
BARK_TILE = 1.2  # metres per bark texture repeat, around and along a limb
PALM_RING_TILE = 2.2  # metres of palm stem per ring-texture repeat
PALM_MAT = "avenue_palm_leaf"
PALM_BARK = "dr_palm_bark"
# bark tones (sRGB): rain trees dark grey-brown, gulmohar smoother grey-brown, tabebuia and mahogany grey
RAIN_BARK = ("#7A6D60", "#6E6257", "#85776A", "#736659", "#7D7064", "#665B51")
GUL_BARK = ("#8A867E", "#7F7B73", "#918C82")  # smooth pale grey
GREY_BARK = ("#8C867D", "#7F7970", "#948D82")
LICHEN = "#A2A48E"
WHITEWASH = "#EEEAE0"
RED_BAND = "#B23E2E"


def _sock(node, ident):
    return next(s for s in node.inputs if s.identifier == ident)


def _aniso_noise(size, gx, gy, seed):
    """Tileable value noise with gx cells across and gy cells up (features stretched along v)."""
    import numpy as np  # noqa: PLC0415

    g = np.random.default_rng(seed).random((gy, gx))
    g = np.pad(g, ((0, 1), (0, 1)), mode="wrap")

    def axis(n):
        t = np.linspace(0, n, size, endpoint=False)
        i = t.astype(int)
        f = t - i
        return i, f * f * (3 - 2 * f)

    ix, fx = axis(gx)
    iy, fy = axis(gy)
    a = g[iy][:, ix] * (1 - fx[None, :]) + g[iy][:, ix + 1] * fx[None, :]
    b = g[iy + 1][:, ix] * (1 - fx[None, :]) + g[iy + 1][:, ix + 1] * fx[None, :]
    return a * (1 - fy[:, None]) + b * fy[:, None]


def _bark_image():
    """Grey bark: long vertical fissures between corky plates, fine grain, pale lichen blotches (tileable)."""
    name = "dr_bark_fissure"
    if name in bpy.data.images:
        return bpy.data.images[name]
    import numpy as np  # noqa: PLC0415

    n = 512
    vn = ghibli.value_noise
    # fissures meander and break off: the stretched fields are domain-warped sideways per row
    warp = ((_aniso_noise(n, 4, 7, 80) - 0.5) * n * 0.07 + (_aniso_noise(n, 9, 23, 81) - 0.5) * n * 0.025).astype(int)
    cols = (np.arange(n)[None, :] + warp) % n

    def warped(a):
        return np.take_along_axis(a, cols, axis=1)

    f1 = warped(_aniso_noise(n, 14, 4, 82))
    f2 = warped(_aniso_noise(n, 36, 9, 83))
    f = 0.65 * f1 + 0.35 * f2
    # deep, wide furrows where the stretched field crosses its mid level, softened edges
    fiss = np.exp(-(((f - 0.5) / 0.075) ** 2))
    fiss2 = 0.45 * np.exp(-(((f2 - 0.5) / 0.06) ** 2))
    plates = _aniso_noise(n, 24, 10, 84)  # corky ridges, each a little lighter or darker
    grain = _aniso_noise(n, 160, 40, 85)
    # cross-cracks break the ridges into short corky blocks (rain-tree / gulmohar bark is blocky,
    # not a field of vertical stripes); only across the ridges, fading out into the furrows
    cross = _aniso_noise(n, 5, 22, 88) + 0.35 * (_aniso_noise(n, 12, 40, 89) - 0.5)
    hc = np.exp(-(((cross - 0.5) / 0.045) ** 2)) * np.clip((_aniso_noise(n, 20, 14, 90) - 0.3) * 3.0, 0, 1)
    blocks = _aniso_noise(n, 30, 26, 91)  # each block its own value: flaked-off patches read lighter
    img = (0.8 + 0.16 * (plates - 0.5) + 0.16 * (blocks - 0.5) + 0.12 * (grain - 0.5) - 0.34 * fiss - 0.12 * fiss2
           - 0.3 * hc * (1 - fiss))
    lichen = np.clip((0.7 * vn(n, 64, 86) + 0.3 * vn(n, 16, 87) - 0.62) * 6.0, 0, 1)
    img = np.clip(img + 0.12 * lichen * (1 - fiss), 0.14, 1.0).astype(np.float32)
    rgba = np.ones((n, n, 4), np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = img
    image = bpy.data.images.new(name, n, n, alpha=False)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(WORK / f"{name}.png")
    image.file_format = "PNG"
    image.save()
    return image


def _palm_ring_image():
    """Palm stem: pale, smooth, with wavy horizontal leaf-scar rings every ~10 cm (tileable)."""
    name = "dr_palm_rings"
    if name in bpy.data.images:
        return bpy.data.images[name]
    import numpy as np  # noqa: PLC0415

    n = 512
    rng = np.random.default_rng(91)
    vn = ghibli.value_noise
    img = 0.88 + 0.06 * (vn(n, 32, 92) - 0.5) + 0.05 * (_aniso_noise(n, 96, 8, 93) - 0.5)
    rows = np.arange(n)[:, None].astype(np.float32)
    wave = 6.0 * (_aniso_noise(n, 6, 1, 94) - 0.5)
    v = 0.0
    while v < n:
        width = rng.uniform(1.0, 2.2)
        depth = rng.uniform(0.06, 0.2)
        d = np.abs(((rows - v - wave + n / 2) % n) - n / 2)
        img -= depth * np.exp(-((d / width) ** 2))
        v += rng.uniform(12, 30)
    img = np.clip(img, 0.3, 1.0).astype(np.float32)
    rgba = np.ones((n, n, 4), np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = img
    image = bpy.data.images.new(name, n, n, alpha=False)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(WORK / f"{name}.png")
    image.file_format = "PNG"
    image.save()
    return image


def _bark_material(kit, name=BARK_MAT):
    """Bark texture x COLOR_0 (tone, lichen and grime live in the vertex colour). No bump node: the glTF
    exporter would ship the bark image as a normal map.

    `name` BARK_MAT uses the fissured bark, PALM_BARK the ringed palm stem.
    """
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _palm_ring_image() if name == PALM_BARK else _bark_image()
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = COL
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], _sock(mix, "A_Color"))
    nt.links.new(vcol.outputs["Color"], _sock(mix, "B_Color"))
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.93
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


def _backlit(nt, bsdf, base_socket, alpha_socket=None, amount=0.5):
    """Cycles thin-leaf translucency: sunlit leaves glow yellow-green seen from below.

    The Principled BSDF still reaches the output through the mixes, so the glTF exporter
    finds it (base colour, alpha clip) and just ignores the translucent lobe.
    """
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = 1.0
    nt.links.new(base_socket, _sock(tint, "A_Color"))
    _sock(tint, "B_Color").default_value = (1.45, 1.35, 0.5, 1.0)
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(tint.outputs["Result"], trans.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = amount
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[2])
    shader = mix.outputs["Shader"]
    if alpha_socket is not None:
        cut = nt.nodes.new("ShaderNodeMixShader")
        clear = nt.nodes.new("ShaderNodeBsdfTransparent")
        nt.links.new(alpha_socket, cut.inputs["Fac"])
        nt.links.new(clear.outputs["BSDF"], cut.inputs[1])
        nt.links.new(shader, cut.inputs[2])
        shader = cut.outputs["Shader"]
    nt.links.new(shader, out.inputs["Surface"])


def _palm_material(kit):
    """Vertex-coloured, double-sided, translucent palm leaflets (name contains 'leaf' for the web)."""
    if PALM_MAT in kit.MATS:
        return kit.MATS[PALM_MAT]
    mat = _vc_material(kit, PALM_MAT, rough=0.55)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = next(n for n in nt.nodes if n.type == "VERTEX_COLOR")
    _backlit(nt, bsdf, vcol.outputs["Color"], amount=0.35)
    mat.use_backface_culling = False
    return mat


class _Wood:
    """Bark tubes with cylindrical UVs and per-vertex colour (tone, lichen, grime, paint bands).

    Emits one object per tree (material dr_bark_vc), so its UVs survive the source bake.
    """

    PAINT_MATS = {WHITEWASH: "dr_whitewash", RED_BAND: "dr_redband"}

    def __init__(self, tone, seed=0, lichen=LICHEN, lichen_amt=0.55, mat=BARK_MAT):
        self.mat = mat
        self.subs = {}  # paint material -> _Wood (whitewash and red band are their own clean materials)
        self.seed = seed
        self.verts, self.faces, self.uvs, self.cols = [], [], [], []
        self.tone = tr.lin(tone)
        self.lichen = tr.lin(lichen)
        self.lichen_amt = lichen_amt
        self.off = Vector((seed * 1.7 + 0.3, seed * 2.9 + 0.1, seed * 0.7))
        # BBMP lime wash + red band painted into COLOR_0 over the bark texture (set by _trunk):
        # (whitewash top z, red band top z, fade 0-1, chip threshold, has red band)
        self.band = None

    def _paint_band(self, p, c):
        """Weathered lime wash / red band: ragged tilted top edge, thin on the ridges, flaked off in places."""
        wt, rt, fade, chip, red = self.band
        wob = 0.08 * noise.noise(Vector((p.x * 2.2, p.y * 2.2, 0.0)) + self.off) + 0.03 * noise.noise(p * 7.0 + self.off)
        z = p.z - wob
        paint = WHITEWASH if z < wt else RED_BAND if red and z < rt else None
        if paint is None:
            return c
        keep = 1.0 - fade * (0.55 + 0.45 * noise.noise(p * 1.6 + self.off * 0.5))
        if noise.noise(p * 5.3 + self.off * 0.7) > chip:
            keep *= 0.2  # a flake of wash gone, bark showing through
        pc = tr.lin(paint) * (0.7 + 0.3 * min(1.0, max(0.0, p.z) / 0.45))  # soil splash at the foot
        return c.lerp(pc, max(0.0, min(1.0, keep)))

    def colour(self, p, paint=None, shade=1.0):
        if self.mat in self.PAINT_MATS.values():  # the paint material has its own colour: COLOR_0 is only grime
            g = (0.9 + 0.1 * noise.noise(p * 2.3 + self.off)) * (0.78 + 0.22 * min(1.0, max(0.0, p.z) / 0.5))
            return Vector((g, g, g))
        if paint is not None:
            c = tr.lin(paint) * (0.86 + 0.12 * noise.noise(p * 2.3 + self.off))
            return c * (0.8 + 0.2 * min(1.0, max(0.0, p.z) / 0.5))  # splashed with soil at the foot
        lich = max(0.0, min(1.0, (noise.noise(p * 0.8 + self.off) - 0.05) * 2.4)) * self.lichen_amt
        c = self.tone.lerp(self.lichen, lich)
        v = 0.88 + 0.24 * noise.noise(p * 2.7 + self.off * 1.3)
        if p.z < 0.7:
            v *= 0.7 + 0.3 * max(0.0, p.z) / 0.7  # damp, darker foot
        c = c * v * shade
        if self.band is not None and p.z < self.band[1] + 0.2:
            c = self._paint_band(p, c)
        return c

    def tube(self, pts, radii, sides, lobe=None, paint=None, shade=1.0, rings=False):
        """Tapered tube; lobe(i, angle) scales ring radii. rings=True uses the palm ring tile."""
        if paint in self.PAINT_MATS and self.mat != self.PAINT_MATS[paint]:
            sub = self.subs.setdefault(paint, _Wood(paint, self.seed, mat=self.PAINT_MATS[paint]))
            return sub.tube(pts, radii, sides, lobe=lobe, paint=paint, shade=shade, rings=rings)
        pts = [Vector(p) for p in pts]
        s = [0.0]
        for a, b in zip(pts, pts[1:]):
            s.append(s[-1] + (b - a).length)
        r_mean = sum(radii) / len(radii)
        wraps = max(1, round(math.tau * r_mean / BARK_TILE))
        base = len(self.verts)
        for i, (p, r, (_, n, b)) in enumerate(zip(pts, radii, _frames(pts))):
            for k in range(sides):
                a = k / sides * math.tau
                rr = r * (lobe(i, a) if lobe else 1.0)
                v = p + (n * math.cos(a) + b * math.sin(a)) * rr
                self.verts.append(v)
                self.cols.append(self.colour(v, paint, shade))
        for i in range(len(pts) - 1):
            for k in range(sides):
                k2 = k + 1
                idx = (base + i * sides + k, base + i * sides + k2 % sides,
                       base + (i + 1) * sides + k2 % sides, base + (i + 1) * sides + k)
                self.faces.append(idx)
                for ring, kk in ((i, k), (i, k2), (i + 1, k2), (i + 1, k)):
                    around = kk / sides * wraps
                    self.uvs.append((around, s[ring] / (PALM_RING_TILE if rings else BARK_TILE)))
        return 2 * sides * (len(pts) - 1)

    def tris(self):
        return 2 * len(self.faces) + sum(w.tris() for w in self.subs.values())

    def emit(self, kit, name):
        for paint, sub in self.subs.items():
            sub.emit(kit, f"{name}_{self.PAINT_MATS[paint]}")
        if not self.faces:
            return None
        m = kit.xf()
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(m @ v) for v in self.verts], [], self.faces)
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", [x for p in self.uvs for x in p])
        attr = mesh.color_attributes.new(COL, "FLOAT_COLOR", "POINT")
        attr.data.foreach_set("color", [x for c in self.cols for x in (c.x, c.y, c.z, 1.0)])
        mesh.color_attributes.active_color = attr
        mesh.color_attributes.render_color_index = 0
        mesh.materials.append(_bark_material(kit, self.mat))
        mesh.validate()
        obj = bpy.data.objects.new(name, mesh)
        kit.link(obj)
        return obj


class _Leaves:
    """Vertex-coloured leaf geometry (palm leaflets, nuts) emitted as one object."""

    def __init__(self):
        self.verts, self.faces, self.cols = [], [], []

    def add(self, verts, faces, col):
        base = len(self.verts)
        self.verts.extend(Vector(v) for v in verts)
        self.faces.extend(tuple(base + i for i in f) for f in faces)
        cols = col if isinstance(col, list) else [col] * len(verts)
        self.cols.extend(cols)

    def tris(self):
        return sum(len(f) - 2 for f in self.faces)

    def emit(self, kit, name, mat):
        m = kit.xf()
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(m @ v) for v in self.verts], [], self.faces)
        attr = mesh.color_attributes.new(COL, "FLOAT_COLOR", "POINT")
        attr.data.foreach_set("color", [x for c in self.cols for x in (c.x, c.y, c.z, 1.0)])
        mesh.color_attributes.active_color = attr
        mesh.color_attributes.render_color_index = 0
        mesh.materials.append(mat)
        mesh.validate()
        obj = bpy.data.objects.new(name, mesh)
        kit.link(obj)
        return obj


def _trunk(wood, rng, h, r0, lean_deg=0.0, lean_az=-math.pi / 2, flare=0.5, buttress=(3, 5), flute=0.05,
           whitewash=False, sides=12, step=0.9):
    """Leaning, fluted trunk with irregular buttress flares; returns (pos(z), radius(z)).

    girth varies with r0, the lean bends back toward vertical near the top (phototropism),
    and an optional whitewash + red band is painted into the vertex colour.
    """
    lean = math.tan(math.radians(lean_deg))
    d = Vector((math.cos(lean_az), math.sin(lean_az), 0))
    side = Vector((-d.y, d.x, 0))
    wig = rng.uniform(-0.1, 0.1) * h
    ph = [rng.uniform(0, math.tau) for _ in range(3)]
    n_b = rng.randint(*buttress)
    lobes = [(rng.uniform(0, math.tau), rng.uniform(0.45, 1.0), rng.uniform(0.25, 0.45)) for _ in range(n_b)]
    z_b = rng.uniform(0.8, 1.4)  # buttress height

    def pos(z):
        zc = min(max(z, 0.0), h)
        return d * lean * (zc - 0.3 * zc * zc / h) + side * wig * math.sin(math.pi * zc / h) * 0.3 + Vector((0, 0, z))

    def radius(z):
        base = r0 * (1.0 - 0.2 * min(1.0, max(z, 0.0) / h))
        return base * (1.0 + flare * max(0.0, 1 - max(z, 0.0) / z_b) ** 2)

    def lobe_at(z):
        amt_b = max(0.0, 1 - max(z, 0.0) / z_b) ** 1.5
        fl = flute * (0.4 + 0.6 * max(0.0, 1 - z / h))

        def f(_i, a):
            b = sum(amp * math.exp(-(((a - az + math.pi) % math.tau - math.pi) / w) ** 2) for az, amp, w in lobes)
            return (1.0 + amt_b * (0.55 * b - 0.18) + fl * (0.6 * math.cos(7 * a + ph[0]) + 0.4 * math.cos(11 * a + ph[1]))
                    + 0.04 * math.cos(3 * a + ph[2]))
        return f

    zs = [-0.15, 0.0, 0.18, 0.4, 0.7, 1.05]
    z = 1.05
    while z + step < h:
        z += step
        zs.append(z)
    if h - zs[-1] > 0.05:
        zs.append(h)
    if whitewash:
        # every tree painted on a different day: band height 0.8-1.5 m, red band or not, fresh to flaking
        brng = random.Random(wood.seed * 7919 + 3)
        wt = brng.uniform(0.8, 1.5)
        rt = wt + brng.uniform(0.1, 0.2)
        wood.band = (wt, rt, brng.uniform(0.0, 0.4), brng.uniform(0.38, 0.6), brng.random() < 0.7)
        extra = [wt - 0.14, wt - 0.05, wt + 0.05, rt - 0.04, rt + 0.06, rt + 0.16]
        zs = sorted(set(zs + [zz for zz in extra if 0.05 < zz < h - 0.1]))
        zs = [zz for i, zz in enumerate(zs) if i == 0 or zz - zs[i - 1] > 0.03]
    fs = [lobe_at(zz) for zz in zs]
    wood.tube([pos(zz) for zz in zs], [radius(zz) for zz in zs], sides, lobe=lambda i, a: fs[i](i, a))
    cap = [pos(h), pos(h) + (pos(h) - pos(h - 0.3)).normalized() * radius(h) * 0.7]
    wood.tube(cap, [radius(h), radius(h) * 0.45], sides)
    return pos, radius


def _posters(kit, rng, radius, pos, n=1):
    for k in range(n):
        a = rng.uniform(-0.5, 0.5) + (math.pi / 2 if k == 0 else -0.2)  # footpath side (+y), then road side
        z = rng.uniform(1.5, 1.9)
        base = pos(z + 0.21)
        c = Vector((math.cos(a), math.sin(a), 0)) * (radius(z + 0.21) + 0.02) + Vector((base.x, base.y, 0))
        tang = Vector((-math.sin(a), math.cos(a), 0))
        w = 0.3
        # decal normal = across × z; pass b→a so it faces outward
        pa = c + tang * (w / 2) + Vector((0, 0, z))
        pb = c - tang * (w / 2) + Vector((0, 0, z))
        kit.decal(kit.sign(rng.choice(POSTERS), SIGNS), tuple(pb), tuple(pa), 0.42, rough=0.8)


# ---- leaf cards: a procedurally painted atlas of alpha-cut sprays (bipinnate leaves, flowers) ----
CARD_ATLAS = "tree_cards.png"  # blender/signs/avenue_dressing/, painted by _paint_card_atlas() when missing
CARD_GRID = (4, 2)  # columns, rows; row 0 is the bottom of the image (v = 0)
CARD_CELLS = ("rain_a", "rain_b", "rain_c", "rain_d", "gul_leaf", "gul_flower", "tab_flower", "tab_leaf")
CARD_PX = 512  # cell size in the saved atlas
# near-white tints, so COLOR_0 still carries the painted light: sunny yellow-green, mid, cool blue-green
CARD_TINTS = ((1.0, 1.0, 0.8), (0.9, 0.95, 0.86), (0.78, 0.87, 0.88))
# canopy tones (sunlit top, mid body, underside), sRGB: light, low-saturation olive to yellow-green,
# and an underside kept well off black (it is multiplied by the painted atlas as well)
# (ref_03: sunlit rain-tree leaves read a warm yellow-green ~#9DB04A, the crown's shade side ~#2F4A1E)
RAIN_CARD_TONES = (("#BCC65E", "#7F9A48", "#41603A"), ("#B2C056", "#779443", "#3C5A36"),
                   ("#C4CB66", "#88A04C", "#46653C"))
# tall street trees (mahogany / honge / silver oak): a duller green-grey (ref_09 ~#6F8150)
TALL_TONES = (("#A7B26E", "#76875A", "#4C5C42"), ("#B0B878", "#7E8E60", "#526246"),
              ("#9EAA66", "#6F8150", "#48583E"))
# gulmohar foliage is a dusty olive, darker than the rain trees, with a cool dark underside
GUL_LEAF_TONES = ("#B4C274", "#7F9756", "#5A6E4B")
GUL_FLOWER_TONES = ("#EE6A36", "#D0502A", "#9E3A26")  # flame accents ~#E0562A
TAB_FLOWER_TONES = ("#FFC4DE", "#EE8DBC", "#BC6AA2")
TAB_LEAF_TONES = ("#BAD278", "#80A45B", "#557C52")


class _Canvas:
    """Float RGBA canvas (row 0 = bottom) with painter's-algorithm ellipses."""

    def __init__(self, n):
        import numpy as np  # noqa: PLC0415 - Blender ships numpy

        self.np = np
        self.n = n
        self.rgb = np.zeros((n, n, 3), np.float32)
        self.a = np.zeros((n, n), np.float32)

    def ellipse(self, cx, cy, a, b, ang, col, rim=0.8, grad=0.12):
        np = self.np
        rr = max(a, b) + 1.0
        x0, x1 = int(max(0, cx - rr)), int(min(self.n, cx + rr + 1))
        y0, y1 = int(max(0, cy - rr)), int(min(self.n, cy + rr + 1))
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        dx, dy = xx - cx, yy - cy
        c, s = math.cos(ang), math.sin(ang)
        u = (dx * c + dy * s) / a
        v = (-dx * s + dy * c) / b
        d = u * u + v * v
        m = d < 1.0
        if not m.any():
            return
        shade = np.where(d > 0.66, rim, 1.0) * (1.0 - grad * 0.5 + grad * 0.5 * (u + 1.0) * 0.5)
        region = self.rgb[y0:y1, x0:x1]
        for k in range(3):
            ch = region[..., k]
            ch[m] = (col[k] * shade)[m]
        self.a[y0:y1, x0:x1][m] = 1.0

    def line(self, p0, p1, w, col):
        n = int(math.dist(p0, p1) / max(w * 0.8, 0.6)) + 1
        for i in range(n + 1):
            t = i / n
            self.ellipse(p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, w, w, 0.0, col, rim=1.0, grad=0)


def _jit(col, rng, amt=0.05):
    j = rng.uniform(-amt, amt)
    return tuple(max(0.0, min(1.0, c + j)) for c in col)


def _bipinnate(cv, rng, o, ang, length, pinnae, leaflets, lsize, tint, curve=0.25, dark=1.0):
    """Samanea-style bipinnate leaf: petiole, `pinnae` pairs of pinnae, `leaflets` pairs of leaflets each."""
    stem = tuple(c * 0.55 * dark for c in tint)
    steps = 8
    pts, angs = [o], [ang]
    for i in range(steps):
        a = ang + curve * (i + 1) / steps
        p = pts[-1]
        pts.append((p[0] + math.cos(a) * length / steps, p[1] + math.sin(a) * length / steps))
        angs.append(a)
    w = max(1.2, lsize * 0.1)
    for p, q in zip(pts, pts[1:]):
        cv.line(p, q, w, stem)
    for j in range(pinnae):
        t = 0.28 + 0.72 * (j / max(1, pinnae - 1))
        i = min(steps, round(t * steps))
        base, ra = pts[i], angs[i]
        plen = length * (0.36 + 0.22 * t)
        for side in (-1, 1):
            pa = ra + side * rng.uniform(0.7, 1.05)
            tip = (base[0] + math.cos(pa) * plen, base[1] + math.sin(pa) * plen)
            cv.line(base, tip, w * 0.7, stem)
            for q in range(leaflets):
                s = (q + 0.8) / leaflets
                lp = (base[0] + (tip[0] - base[0]) * s, base[1] + (tip[1] - base[1]) * s)
                size = lsize * (0.62 + 0.5 * s) * rng.uniform(0.9, 1.1)
                for side2 in (-1, 1):
                    la = pa + side2 * rng.uniform(1.0, 1.3)
                    c = (lp[0] + math.cos(la) * size * 0.92, lp[1] + math.sin(la) * size * 0.92)
                    col = tuple(k * dark for k in _jit(tint, rng))
                    cv.ellipse(c[0], c[1], size, size * 0.5, la, col)
            # terminal leaflet pair, largest
            size = lsize * 1.15
            for side2 in (-1, 1):
                la = pa + side2 * 0.45
                c = (tip[0] + math.cos(la) * size * 0.9, tip[1] + math.sin(la) * size * 0.9)
                cv.ellipse(c[0], c[1], size, size * 0.5, la, tuple(k * dark for k in _jit(tint, rng)))


def _paint_spray(cv, rng, kind):
    n = cv.n
    c = (n * 0.5, n * 0.5)
    tints = CARD_TINTS
    if kind in ("rain_a", "rain_c", "rain_d"):
        count = {"rain_a": 10, "rain_c": 6, "rain_d": 15}[kind]
        lsize = n * (0.022 if kind != "rain_c" else 0.02)
        for i in range(count):
            a = i / count * math.tau + rng.uniform(-0.3, 0.3)
            inner = kind == "rain_d" and i >= 9
            length = n * (rng.uniform(0.2, 0.26) if inner else rng.uniform(0.3, 0.37))
            o = (c[0] + math.cos(a) * n * 0.04, c[1] + math.sin(a) * n * 0.04)
            dark = 0.8 + 0.2 * i / count  # leaves painted later sit on top and read lighter
            _bipinnate(cv, rng, o, a, length, rng.choice((3, 4, 4)), rng.choice((4, 5)), lsize,
                       rng.choice(tints), curve=rng.uniform(-0.35, 0.35), dark=dark)
    elif kind == "rain_b":
        # branchlet for drooping cards: attached at the bottom edge, leaves fanning upward
        twig = [(n * 0.5, n * 0.03)]
        for i in range(6):
            p = twig[-1]
            twig.append((p[0] + rng.uniform(-0.03, 0.03) * n, p[1] + n * 0.13))
        for p, q in zip(twig, twig[1:]):
            cv.line(p, q, n * 0.006, (0.4, 0.36, 0.3))
        for i, p in enumerate(twig[1:]):
            for side in (-1, 1):
                a = math.pi / 2 + side * rng.uniform(0.5, 1.1)
                _bipinnate(cv, rng, p, a, n * rng.uniform(0.2, 0.26), 3, 4, n * 0.02, rng.choice(tints),
                           curve=-side * 0.3, dark=0.8 + 0.03 * i)
        _bipinnate(cv, rng, twig[-1], math.pi / 2, n * 0.1, 2, 4, n * 0.02, tints[0])
    elif kind == "gul_leaf":
        for i in range(8):
            a = i / 8 * math.tau + rng.uniform(-0.25, 0.25)
            _bipinnate(cv, rng, c, a, n * rng.uniform(0.34, 0.42), 9, 11, n * 0.0085, rng.choice(tints),
                       curve=rng.uniform(-0.3, 0.3), dark=0.82 + 0.02 * i)
    elif kind == "gul_flower":
        for i in range(4):  # a few fronds peeking out under the blossom
            a = i / 4 * math.tau + rng.uniform(-0.4, 0.4)
            _bipinnate(cv, rng, c, a, n * 0.4, 7, 9, n * 0.008, (0.62, 0.66, 0.6), dark=0.9)
        for _ in range(36):
            r = n * 0.34 * math.sqrt(rng.random())
            a = rng.uniform(0, math.tau)
            fc = (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r)
            fr = n * rng.uniform(0.05, 0.064)
            rot = rng.uniform(0, math.tau)
            for k in range(5):
                pa = rot + k / 5 * math.tau
                col = (1.0, 0.97, 0.72) if k == 0 else _jit((0.97, 0.93, 0.9), rng, 0.06)
                cv.ellipse(fc[0] + math.cos(pa) * fr * 0.55, fc[1] + math.sin(pa) * fr * 0.55, fr * 0.6, fr * 0.46,
                           pa, col, rim=0.82)
            cv.ellipse(fc[0], fc[1], fr * 0.2, fr * 0.2, 0, (0.8, 0.62, 0.5), rim=1.0, grad=0)
    elif kind == "tab_flower":
        for _ in range(7):
            r = n * 0.24 * math.sqrt(rng.random())
            a = rng.uniform(0, math.tau)
            cc = (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r)
            m = rng.randint(6, 9)
            for k in range(m):
                ta = k / m * math.tau + rng.uniform(-0.2, 0.2)
                ln = n * rng.uniform(0.07, 0.1)
                mid = (cc[0] + math.cos(ta) * ln * 0.5, cc[1] + math.sin(ta) * ln * 0.5)
                cv.ellipse(mid[0], mid[1], ln * 0.5, ln * 0.2, ta, _jit((0.9, 0.86, 0.9), rng), rim=0.85)
                mo = (cc[0] + math.cos(ta) * ln, cc[1] + math.sin(ta) * ln)
                cv.ellipse(mo[0], mo[1], ln * 0.34, ln * 0.3, ta, _jit((1.0, 0.97, 0.98), rng, 0.03), rim=0.88)
                cv.ellipse(mo[0], mo[1], ln * 0.1, ln * 0.1, 0, (1.0, 0.95, 0.62), rim=1.0, grad=0)
    elif kind == "tab_leaf":
        for i in range(7):
            a = i / 7 * math.tau + rng.uniform(-0.3, 0.3)
            ln = n * rng.uniform(0.14, 0.18)
            o = (c[0] + math.cos(a) * ln, c[1] + math.sin(a) * ln)
            cv.line(c, o, n * 0.004, (0.5, 0.5, 0.4))
            tint = rng.choice(CARD_TINTS)
            for k in range(5):
                la = a + (k - 2) * 0.5
                sz = n * 0.1 * (1.0 - 0.18 * abs(k - 2))
                cv.ellipse(o[0] + math.cos(la) * sz, o[1] + math.sin(la) * sz, sz, sz * 0.38, la, _jit(tint, rng))


def _paint_card_atlas(path, ss=2):
    import numpy as np  # noqa: PLC0415

    cols, rows = CARD_GRID
    n = CARD_PX
    atlas = np.zeros((rows * n, cols * n, 4), np.float32)
    for idx, kind in enumerate(CARD_CELLS):
        cv = _Canvas(n * ss)
        _paint_spray(cv, random.Random(1301 + idx), kind)
        a = cv.a.reshape(n, ss, n, ss).mean(axis=(1, 3))
        rgb = (cv.rgb * cv.a[..., None]).reshape(n, ss, n, ss, 3).sum(axis=(1, 3)) / ss / ss
        rgb = rgb / np.maximum(a[..., None], 1e-4)
        mean = rgb[a > 0.5].mean(axis=0) if (a > 0.5).any() else np.ones(3)
        rgb[a < 0.02] = mean  # bleed the average colour under the cut-out so mips stay green
        r, c = divmod(idx, cols)
        atlas[r * n:(r + 1) * n, c * n:(c + 1) * n, :3] = rgb
        atlas[r * n:(r + 1) * n, c * n:(c + 1) * n, 3] = a
    image = bpy.data.images.new("avenue_tree_cards", cols * n, rows * n, alpha=True)
    image.pixels.foreach_set(atlas.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    return image


def _card_atlas(kit):
    path = kit.sign(CARD_ATLAS, SIGNS)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _paint_card_atlas(path)
    return bpy.data.images.load(str(path), check_existing=True)


def _card_material(kit, name):
    """Alpha-cut card atlas x COLOR_0 (glTF alphaMode MASK, double sided). `name` contains 'leaf'."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _card_atlas(kit)
    tex.extension = "CLIP"
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = COL
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(vcol.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    clip = nt.nodes.new("ShaderNodeMath")
    clip.operation = "ROUND"  # the glTF exporter reads Round as alpha clip 0.5
    nt.links.new(tex.outputs["Alpha"], clip.inputs[0])
    nt.links.new(clip.outputs["Value"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.75
    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    _backlit(nt, bsdf, mix.outputs["Result"], clip.outputs["Value"], amount=0.65)
    mat.use_backface_culling = False
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


def _cell_uv(kind):
    cols, rows = CARD_GRID
    r, c = divmod(CARD_CELLS.index(kind), cols)
    e = 0.004
    return (c + e) / cols, (r + e) / rows, (c + 1 - e) / cols, (r + 1 - e) / rows


class _Cards:
    """Accumulates alpha cards (flat or bent) with per-card tone; emits one UV'd, vertex-coloured object."""

    def __init__(self):
        self.cards = []  # (priority, verts, faces, uvs, colour)

    def flat(self, c, normal, spin, size, kind, col, prio=1.0, aspect=1.0):
        n = Vector(normal).normalized()
        t = n.orthogonal().normalized()
        t = Matrix.Rotation(spin, 3, n) @ t
        b = n.cross(t)
        hx, hy = size / 2, size * aspect / 2
        c = Vector(c)
        verts = [c - t * hx - b * hy, c + t * hx - b * hy, c + t * hx + b * hy, c - t * hx + b * hy]
        u0, v0, u1, v1 = _cell_uv(kind)
        uvs = [[(u0, v0), (u1, v0), (u1, v1), (u0, v1)]]
        self.cards.append((prio, verts, [(0, 1, 2, 3)], uvs, col))

    def bent(self, root, out, size, drop, kind, col, prio=1.0):
        """Card attached at `root`, running along `out` (horizontal) and bending down by `drop` rad."""
        out = Vector((out.x, out.y, 0)).normalized()
        side = Vector((-out.y, out.x, 0))
        root = Vector(root)
        half = size * 0.5
        up0 = 0.25  # the inner half rises a little before it droops
        d1 = (out * math.cos(up0) + Vector((0, 0, math.sin(up0)))) * half * 0.9
        mid = root + d1
        d2 = (out * math.cos(drop) - Vector((0, 0, math.sin(drop)))) * half * 1.1
        tip = mid + d2
        w = size * 0.5
        verts = [root - side * w * 0.8, root + side * w * 0.8, mid + side * w, mid - side * w,
                 tip + side * w, tip - side * w]
        u0, v0, u1, v1 = _cell_uv(kind)
        vm = (v0 + v1) / 2
        faces = [(0, 1, 2, 3), (3, 2, 4, 5)]
        uvs = [[(u0, v0), (u1, v0), (u1, vm), (u0, vm)], [(u0, vm), (u1, vm), (u1, v1), (u0, v1)]]
        self.cards.append((prio, verts, faces, uvs, col))

    def clear_below(self, z):
        self.cards = [cd for cd in self.cards if min(v.z for v in cd[1]) > z]

    def tris(self):
        return sum(2 * len(f) for _, _, f, _, _ in self.cards)

    def emit(self, kit, name, mat, budget):
        cards = sorted(self.cards, key=lambda cd: -cd[0])
        keep, tris = [], 0
        for cd in cards:
            t = 2 * len(cd[2])
            if tris + t > budget:
                continue
            keep.append(cd)
            tris += t
        m = kit.xf()
        verts, faces, uvs, cols = [], [], [], []
        for _, vs, fs, us, col in keep:
            base = len(verts)
            verts.extend(tuple(m @ v) for v in vs)
            faces.extend(tuple(base + i for i in f) for f in fs)
            for f_uv in us:
                uvs.extend(f_uv)
            cols.extend([col] * len(vs))
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", [x for p in uvs for x in p])
        attr = mesh.color_attributes.new(COL, "FLOAT_COLOR", "POINT")
        attr.data.foreach_set("color", [x for c in cols for x in (c.x, c.y, c.z, 1.0)])
        mesh.color_attributes.active_color = attr
        mesh.color_attributes.render_color_index = 0
        mesh.materials.append(mat)
        mesh.validate()
        obj = bpy.data.objects.new(name, mesh)
        kit.link(obj)
        return obj, tris


def _crooked(a, b, n, rng, wobble=0.09, arch=0.0, lead=None):
    """Polyline a→b with n segments, a sinuous sway and an optional upward arch (elbow).

    `lead` (unit vector) makes the branch leave `a` along its parent's direction before turning.
    """
    a, b = Vector(a), Vector(b)
    d = b - a
    ctrl = a + d * 0.5 if lead is None else a + (Vector(lead) * d.length * 0.4 + d * 0.5) * 0.5 * 1.2
    side = d.cross(Vector((0, 0, 1)))
    side = side.normalized() if side.length > 1e-6 else Vector((1, 0, 0))
    pts = [a]
    s1, s2 = rng.uniform(-1, 1), rng.uniform(-1, 1)
    for i in range(1, n):
        t = i / n
        # smooth sinuous sway (one bow + one S-bend) rather than a zig-zag
        off = side * (wobble * d.length * (s1 * math.sin(t * math.pi) + 0.6 * s2 * math.sin(t * math.tau)))
        off.z += arch * math.sin(t * math.pi) * d.length + rng.uniform(-0.02, 0.02) * d.length
        base = a * (1 - t) ** 2 + ctrl * 2 * t * (1 - t) + b * t * t
        pts.append(base + off)
    pts.append(b)
    return pts


class _Shell:
    """Crown envelope: ragged rim radius per azimuth and a domed top profile around centre `cc`."""

    def __init__(self, rng, cc, R, top, drop, power=2.0, rim_droop=0.0, rag=0.12):
        self.cc, self.R, self.top, self.drop, self.power, self.rim_droop = Vector(cc), R, top, drop, power, rim_droop
        self.harm = [(k, rng.uniform(0, math.tau), rag * rng.uniform(0.5, 1.0) / k ** 0.6) for k in (2, 3, 5, 7)]

    def rim(self, a):
        return self.R * (1.0 + sum(amp * math.sin(k * a + ph) for k, ph, amp in self.harm))

    def z(self, u):
        return self.top - self.drop * u ** self.power - self.rim_droop * max(0.0, (u - 0.75) / 0.25) ** 2

    def normal(self, a, u):
        du = 0.02
        dz = (self.z(min(1.2, u + du)) - self.z(max(0.0, u - du))) / (2 * du * self.rim(a))
        return Vector((-dz * math.cos(a), -dz * math.sin(a), 1.0)).normalized()

    def point(self, a, u, depth=0.0):
        r = u * self.rim(a)
        return Vector((self.cc.x + math.cos(a) * r, self.cc.y + math.sin(a) * r, self.z(u) - depth))

    def locate(self, p):
        d = Vector((p.x - self.cc.x, p.y - self.cc.y))
        a = math.atan2(d.y, d.x)
        return a, d.length / self.rim(a)


def _sample_clusters(rng, shell, n, seed, holes=0.3, hole_freq=0.2, low_tier=0.2, depth=(0.2, 1.3),
                     low=(1.8, 3.0), u_min=0.0):
    """Poisson-ish cluster centres in the crown shell, with noise-driven sky holes."""
    area = math.pi * shell.R ** 2 * 1.25
    dmin = math.sqrt(area / n) * 0.72
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    out = []
    tries = 0
    while len(out) < n and tries < n * 60:
        tries += 1
        a = rng.uniform(0, math.tau)
        u = math.sqrt(rng.uniform(u_min * u_min, 1.0))
        is_low = rng.random() < low_tier
        dz = rng.uniform(*(low if is_low else depth))
        p = shell.point(a, u, dz)
        if noise.noise(Vector((p.x, p.y, p.z * 0.6)) * hole_freq + off) < -holes:
            continue  # a sky hole
        if any((p - q).length < dmin * (0.8 if is_low else 1.0) for q, *_ in out):
            continue
        out.append((p, a, u, is_low))
    return out


def _ellipsoid_clusters(rng, centre, rx, rz, n, spacing, seed, holes=0.0, hole_freq=0.3, lower=-0.55):
    """Cluster centres in the outer layer of an upright ellipsoid crown, with noise sky holes."""
    cx, cy, cz = centre
    off = Vector((seed * 2.3, seed * 1.1, seed * 3.7))
    out, tries = [], 0
    while len(out) < n and tries < n * 80:
        tries += 1
        a = rng.uniform(0, math.tau)
        el = math.asin(rng.uniform(lower, 1.0))
        dep = rng.uniform(0.1, 0.35) * rx
        p = Vector((cx + math.cos(a) * math.cos(el) * (rx - dep), cy + math.sin(a) * math.cos(el) * (rx - dep),
                    cz + math.sin(el) * (rz - dep)))
        if noise.noise(p * hole_freq + off) < -holes:
            continue
        if all((p - q[0]).length > spacing for q in out):
            out.append((p, a, math.cos(el), el < -0.2))
    return out


def _sectors(rng, pts, centre, weights):
    """Split cluster indices into contiguous azimuth sectors with shares roughly ∝ weights."""
    total = len(pts)
    ang = sorted(range(total), key=lambda i: math.atan2(pts[i].y - centre.y, pts[i].x - centre.x))
    shift = rng.randrange(total)
    ang = ang[shift:] + ang[:shift]
    groups, start, cum, w_sum = [], 0, 0.0, sum(weights)
    for j, w in enumerate(weights):
        cum += w
        end = total if j == len(weights) - 1 else round(total * cum / w_sum)
        groups.append(ang[start:end])
        start = end
    return groups


def _grow_skeleton(wood, rng, clusters, shell, limbs, twig_r=0.035, elev=(0.52, 0.85), reach=(0.5, 0.65),
                   wobble=0.1, three_way=0.35):
    """Group cluster centres into limbs and recursive forks (a bottom-up space-colonisation stand-in).

    `limbs` = [(start point, start radius, [cluster indices])]; each limb is its own pipe-model
    subtree, so limb count, heights and angles come from the caller and vary per seed.
    Returns (wood triangles, [(tip, parent point, cluster index)] for every twig end).
    """
    pts = [c[0] for c in clusters]
    ends = []
    tris = 0

    def sides(r):
        return 9 if r > 0.25 else 6 if r > 0.14 else 5 if r > 0.07 else 4 if r > 0.04 else 3

    def branch(a, b, r0, r1, arch=0.0, lead=None):
        n = 1 if r0 < 0.09 else 2 if r0 < 0.16 else 4  # big limbs get enough rings to curve smoothly
        n = max(1, min(n, int((b - a).length / 1.1) + 1))
        poly = _crooked(a, b, n, rng, wobble=wobble if r0 > 0.1 else wobble * 0.6, arch=arch, lead=lead)
        radii = [r0 + (r1 - r0) * i / n for i in range(n + 1)]
        if r1 > 0.05:  # round the end off inside the fork instead of leaving an open tube
            poly.append(poly[-1] + (poly[-1] - poly[-2]).normalized() * r1 * 0.7)
            radii.append(r1 * 0.45)
        ph = rng.uniform(0, math.tau)
        knob = 0.07 if r0 > 0.1 else 0.0
        return wood.tube(poly, radii, sides(r0), lobe=(lambda _i, ang: 1 + knob * math.cos(3 * ang + ph)) if knob else None,
                         shade=1.08 if r0 < 0.06 else 1.0)

    def split(idx, origin):
        c = sum((pts[i] for i in idx), Vector()) / len(idx)
        d = (c - origin).to_2d()
        d = d.normalized() if d.length > 1e-6 else Vector((1, 0))
        lat = Vector((-d.y, d.x))
        proj_lat = [pts[i].to_2d().dot(lat) for i in idx]
        proj_rad = [pts[i].to_2d().dot(d) for i in idx]

        def var(v):
            m = sum(v) / len(v)
            return sum((x - m) ** 2 for x in v)

        key = proj_lat if var(proj_lat) * 1.4 >= var(proj_rad) else proj_rad
        order = [i for _, i in sorted(zip(key, idx))]
        k = 3 if len(idx) >= 9 and rng.random() < three_way else 2
        cuts = sorted({max(1, min(len(order) - 1, round(len(order) * (j + rng.uniform(-0.3, 0.3)) / k)))
                       for j in range(1, k)})
        groups, prev = [], 0
        for cut in cuts + [len(order)]:
            if cut > prev:
                groups.append(order[prev:cut])
            prev = cut
        return groups

    def cap_slope(origin, b):
        """Outer branches run near level (<= 35 deg); only the crown centre may climb steeply."""
        _, u = shell.locate(b)
        steep = math.radians(72 - 40 * min(1.0, max(0.0, (u - 0.2) / 0.5)))
        horiz = (b - origin).to_2d().length
        b.z = min(b.z, origin.z + horiz * math.tan(steep))
        return b

    def grow(origin, r_in, r_ref, n_ref, idx, level, lead=None):
        nonlocal tris

        def rad(count):
            return max(twig_r, r_ref * (count / n_ref) ** 0.55)

        if len(idx) == 1:
            p = pts[idx[0]]
            tip = cap_slope(origin, p - Vector((0, 0, 0.5)))
            tip.z = min(tip.z, origin.z + max(1.3, 0.7 * (tip - origin).to_2d().length))  # no leaf pads on stilts
            tris += branch(origin, tip, r_in, twig_r * 0.8, lead=lead)
            ends.append((tip, origin, idx[0]))
            return
        c = sum((pts[i] for i in idx), Vector()) / len(idx)
        if level == 1:
            d = (c - origin).to_2d()
            hd = min(d.length * rng.uniform(*reach), shell.R * 0.6)
            d = d.normalized() if d.length > 1e-6 else Vector((1, 0))
            b = origin + Vector((d.x, d.y, 0)) * hd
            b.z = origin.z + hd * math.tan(rng.uniform(*elev))
        else:
            f = rng.uniform(0.4, 0.66)
            b = origin.lerp(c, f)
            b.z = origin.z + (c.z - origin.z) * f * rng.uniform(0.6, 0.85)
            b = cap_slope(origin, b)
        _, u_b = shell.locate(b)
        b.z = min(b.z, shell.z(min(u_b, 1.0)) - (1.6 if level > 1 else 2.6))
        b.z = max(b.z, origin.z + 0.12 * (b - origin).to_2d().length)
        r_here = rad(len(idx))
        tris += branch(origin, b, r_in, r_here * 0.92, arch=rng.uniform(0.0, 0.1) if level == 1 else 0.03, lead=lead)
        heading = (b - origin).normalized()
        for g in split(idx, origin):
            grow(b, rad(len(g)), r_ref, n_ref, g, level + 1, lead=heading)

    for start, r0, idx in limbs:
        if idx:
            grow(Vector(start), r0, r0, len(idx), idx, 1)
    return tris, ends


def _limbs_on_trunk(rng, pts, pos, radius, zs, weights, r_trunk, centre):
    """Main limbs leaving the trunk at the heights `zs`, each feeding an azimuth sector of clusters."""
    groups = _sectors(rng, pts, centre, weights)
    order = list(range(len(zs)))
    rng.shuffle(order)
    total = len(pts)
    limbs = []
    for j, idx in enumerate(groups):
        if not idx:
            continue
        z = zs[order[j]]
        p = pos(z)
        c = sum((pts[i] for i in idx), Vector()) / len(idx)
        dh = (c - p).to_2d()
        dh = dh.normalized() if dh.length > 1e-6 else Vector((1, 0))
        r_l = min(radius(z) * 0.92, max(0.07, r_trunk * 1.1 * (len(idx) / total) ** 0.5))
        start = p + Vector((dh.x, dh.y, 0)) * radius(z) * 0.35 - Vector((0, 0, 0.15))
        limbs.append((start, r_l, idx))
    return limbs


def _seat_clusters(clusters, ends, lift=0.55):
    """Drop every cluster onto its twig end: leaves ride on the branches, the rim drapes lower."""
    for tip, _, i in ends:
        p, a, u, low = clusters[i]
        clusters[i] = (Vector((p.x, p.y, min(p.z, tip.z + lift))), a, u, low)


def _dress_clusters(cards, rng, shell, clusters, ends, spec):
    """Leaf cards around every cluster centre: flat tiers, rim droopers and a few along the twigs."""
    tones = spec["tones"]
    for ci, (p, a, u, is_low) in enumerate(clusters):
        tone = tones[ci % len(tones)] if len(tones) > 1 and rng.random() < 0.4 else tones[0]
        cols = [tr.lin(h) for h in tone]
        n_env = shell.normal(a, min(u, 1.0))
        n_cards = max(3, spec["per_cluster"] + rng.randint(-3, 2))
        cr = spec["cluster_r"]
        out_dir = Vector((math.cos(a), math.sin(a), 0))
        for j in range(n_cards):
            r = cr * math.sqrt(rng.random())
            th = rng.uniform(0, math.tau)
            h = rng.uniform(-0.55, 0.35) * spec["cluster_h"]
            c = p + Vector((math.cos(th) * r, math.sin(th) * r, h))
            nrm = (n_env * 1.0 + Vector((0, 0, 0.4)) + Vector((rng.gauss(0, 0.65), rng.gauss(0, 0.65), 0))).normalized()
            kind = spec["pick"](rng, u, is_low, h)
            if is_low:
                step = 2 if rng.random() < 0.35 else 1
            elif h > 0.0 and nrm.z > 0.6:
                step = 0 if rng.random() < 0.85 else 1
            elif h < -0.3 * spec["cluster_h"]:
                step = 2 if rng.random() < 0.35 else 1
            else:
                step = 1 if rng.random() < 0.7 else 0
            col = spec["colour"](kind, step, cols)
            prio = 2.0 - j / n_cards + (0.0 if is_low else 0.4) + rng.random() * 0.2
            cards.flat(c, nrm, rng.uniform(0, math.tau), spec["card"] * rng.uniform(0.75, 1.2), kind, col, prio)
        # drooping sprays over the rim: the tips of a rain tree hang down
        if u > 0.62 and not is_low:
            for _ in range(spec["droop"] + (u > 0.85)):
                sa = a + rng.uniform(-0.5, 0.5)
                od = Vector((math.cos(sa), math.sin(sa), 0))
                root = p + out_dir * cr * rng.uniform(0.2, 0.6) + Vector((0, 0, rng.uniform(-0.3, 0.2)))
                col = cols[1] if rng.random() < 0.6 else cols[2]
                cards.bent(root, od, spec["card"] * rng.uniform(1.0, 1.3), rng.uniform(0.7, 1.2),
                           spec["droop_kind"], col, prio=1.9)
    # sprays hung along the twigs inside the crown: the underside reads leafy, not hollow
    for tip, origin, _ci in ends:
        if rng.random() > spec["twig_leaves"]:
            continue
        tone = tones[0]
        q = origin.lerp(tip, rng.uniform(0.7, 1.0)) + Vector((0, 0, 0.1))
        nrm = Vector((rng.gauss(0, 0.3), rng.gauss(0, 0.3), 1.0))
        cards.flat(q, nrm, rng.uniform(0, math.tau), spec["card"] * rng.uniform(0.7, 1.0),
                   spec["pick"](rng, 0.5, True, -1.0), tr.lin(tone[2 if rng.random() < 0.3 else 1]), prio=1.0)


def _fringe(cards, rng, clusters, centre, spec, z_min, per=3, kind=None):
    """Fine feathery fringe against the sky: small sprays at the crown rim and top, pointing outward.

    Rim clusters get short cards jutting out past the silhouette (level to slightly rising, some
    standing on edge to the outside); top clusters get small up-and-out tilted sprays riding above
    the crown. High priority, so the budget trims interior cards before these.
    """
    kind = kind or spec["droop_kind"]
    tones = spec["tones"]
    cr, card = spec["cluster_r"], spec["card"]
    for ci, (p, _a, u, is_low) in enumerate(clusters):
        if is_low or p.z < z_min:
            continue
        cols = [tr.lin(hx) for hx in tones[ci % len(tones)]]
        out = Vector((p.x - centre.x, p.y - centre.y, 0))
        out = out.normalized() if out.length > 1e-3 else Vector((1, 0, 0))
        rim = u > 0.55
        for _ in range(per + (1 if u > 0.85 else 0)):
            sa = math.atan2(out.y, out.x) + rng.uniform(-0.7, 0.7)
            od = Vector((math.cos(sa), math.sin(sa), 0))
            col = cols[0] if rng.random() < 0.6 else cols[1]
            if rim and rng.random() < 0.6:
                root = p + od * cr * rng.uniform(0.5, 1.0) + Vector((0, 0, rng.uniform(-0.1, 0.5)))
                cards.bent(root, od, card * rng.uniform(0.55, 0.8), rng.uniform(-0.3, 0.35), kind, col, prio=2.6)
            elif rim:
                c = p + od * cr * rng.uniform(0.8, 1.3) + Vector((0, 0, rng.uniform(0.0, 0.6)))
                nrm = (od + Vector((rng.gauss(0, 0.3), rng.gauss(0, 0.3), rng.uniform(0.1, 0.6)))).normalized()
                cards.flat(c, nrm, rng.uniform(0, math.tau), card * rng.uniform(0.45, 0.65), kind, col, prio=2.6)
            else:
                c = p + Vector((rng.gauss(0, 0.5) * cr, rng.gauss(0, 0.5) * cr, rng.uniform(0.35, 0.8)))
                nrm = (od * rng.uniform(0.4, 1.0) + Vector((0, 0, 1.0))).normalized()
                cards.flat(c, nrm, rng.uniform(0, math.tau), card * rng.uniform(0.45, 0.65), kind, cols[0], prio=2.6)


def _rain_pick(rng, u, is_low, h):
    r = rng.random()
    if is_low:
        return "rain_c" if r < 0.6 else "rain_a"
    if u > 0.8:
        return "rain_c" if r < 0.45 else "rain_a"
    return "rain_d" if r < 0.15 else "rain_a" if r < 0.7 else "rain_c"


def _green(_kind, step, cols):
    return cols[step]


RAIN_VARIANTS = 8
# crown density: tight leaf clumps with open gaps between them, so 40-60 % of the footpath under a
# canopy is broken light (sun flecks) rather than one solid shadow
# (round 4: the crowns were patchy with big sky gaps; the ref_03 tunnel is a closed mass with small, many
# holes, so more clusters, a lower hole threshold and a finer hole noise: small sharp sun flecks, not blobs)
RAIN_CROWN = {"clusters": (48, 58), "holes": 0.30, "hole_scale": 3.2, "per_cluster": 8, "cluster_r": 1.0,
              "twig_leaves": 0.35, "droop": 1, "fringe": 3, "budget": 8000}
RAIN_SPREAD = (0.9, 1.05, 1.15, 0.95, 1.2, 0.84, 1.1, 0.92)  # per-variant crown width factor


def rain_tree(kit, height=16.0, spread=18.0, seed=0, whitewash=None, posters=None):
    """Samanea saman: short buttressed trunk, crooked limbs fanning into a vast lacy umbrella.

    Every seed changes the habit: trunk girth 0.6-1.5 m and a 0-12 deg lean, 2-5 main limbs
    leaving the trunk at staggered heights (the highest continues the leader), limb angles and
    reach, and the crown's width, flatness and sky holes. The crown is ~45-60 clusters of
    alpha-cut bipinnate sprays (material avenue_rain_leaf) with drooping tips; it leans toward
    −y (the road). ≤ 6k triangles.
    """
    rng = random.Random(9173 * seed + 41)
    k = height / 16.0
    height *= rng.uniform(0.85, 1.15)
    R = spread / 2
    girth = rng.uniform(0.6, 1.5) * (0.85 + 0.15 * k)
    r0 = girth / 2
    whitewash = rng.random() < 0.55 if whitewash is None else whitewash
    wood = _Wood(rng.choice(RAIN_BARK), seed=seed, lichen_amt=rng.uniform(0.3, 0.7))
    n_limbs = rng.choice((2, 3, 3, 4, 4, 5))
    h1 = rng.uniform(1.8, 3.3) * k
    h_top = h1 + rng.uniform(0.3, 2.8) * k
    lean_az = -math.pi / 2 + rng.uniform(-1.2, 1.2)  # mostly toward the road
    pos, radius = _trunk(wood, rng, h_top, r0 * 0.9, rng.uniform(0.0, 12.0), lean_az, flare=rng.uniform(0.35, 0.7),
                         flute=rng.uniform(0.03, 0.08), whitewash=whitewash)
    if posters or (posters is None and seed % 2 == 0):
        _posters(kit, rng, radius, pos, n=1 + (seed % 3 == 0))
    top = pos(h_top)
    # the crown reaches out over the carriageway (-y) so opposite rows close over the centreline
    cc = Vector((top.x * 0.7 + rng.uniform(-0.8, 0.8), top.y * 0.7 - R * rng.uniform(0.2, 0.36), 0))
    shell = _Shell(rng, cc, R * 1.02, height * rng.uniform(0.93, 1.0), height * rng.uniform(0.34, 0.46),
                   power=rng.uniform(2.3, 3.2), rim_droop=1.5 * k * rng.uniform(0.5, 1.2), rag=rng.uniform(0.12, 0.2))
    clusters = _sample_clusters(rng, shell, rng.randint(*RAIN_CROWN["clusters"]), seed, holes=RAIN_CROWN["holes"],
                                hole_freq=RAIN_CROWN["hole_scale"] / R,
                                low_tier=0.2, depth=(0.2, 1.8 * k), low=(2.0 * k, 3.6 * k))
    clusters = [c for c in clusters if c[0].z > height * 0.34 + 1.2]  # no bare twigs under the clear zone
    pts = [c[0] for c in clusters]
    zs = sorted(rng.uniform(h1, h_top) for _ in range(n_limbs - 1)) + [h_top]
    weights = [rng.uniform(0.45, 1.6) for _ in range(n_limbs)]
    limbs = _limbs_on_trunk(rng, pts, pos, radius, zs, weights, r0, top)
    lo = rng.uniform(0.3, 0.6)
    tris, ends = _grow_skeleton(wood, rng, clusters, shell, limbs, elev=(lo, lo + 0.3),
                                reach=(rng.uniform(0.4, 0.55), rng.uniform(0.6, 0.75)),
                                wobble=rng.uniform(0.07, 0.14), three_way=rng.uniform(0.15, 0.5))
    _seat_clusters(clusters, ends)
    s = R / 9.0
    spec = {
        "tones": RAIN_CARD_TONES[seed % 3:] + RAIN_CARD_TONES[:seed % 3],
        "per_cluster": RAIN_CROWN["per_cluster"], "cluster_r": RAIN_CROWN["cluster_r"] * s, "cluster_h": 1.5 * k, "card": 2.0 * s,
        "droop": RAIN_CROWN["droop"], "droop_kind": "rain_b", "twig_leaves": RAIN_CROWN["twig_leaves"], "pick": _rain_pick, "colour": _green,
    }
    cards = _Cards()
    _dress_clusters(cards, rng, shell, clusters, ends, spec)
    _fringe(cards, rng, clusters, shell.cc, spec, z_min=height * 0.5, per=RAIN_CROWN["fringe"], kind="rain_c")  # lace against the sky
    cards.clear_below(height * 0.34)  # keep the crown over buses and the footpath clear
    wood.emit(kit, f"avenue_rain_bark_{seed}")
    cards.emit(kit, f"avenue_rain_leaf_{seed}", _card_material(kit, "avenue_rain_leaf"),
               RAIN_CROWN["budget"] - wood.tris())


def _gul_pick(rng, u, is_low, h):
    if is_low:
        return "gul_leaf"
    # flowers come in scattered clumps on the crown top, not a uniform orange coat: `u` is constant per
    # cluster, so it keys a per-cluster bloom roll (~1 cluster in 3 in flower)
    if random.Random(round(u * 1e5)).random() > 0.24:
        return "gul_flower" if rng.random() < 0.03 else "gul_leaf"
    return "gul_flower" if h > -0.2 and rng.random() < 0.7 else "gul_leaf"


def _gul_colour(kind, step, cols):
    if kind == "gul_flower":
        return tr.lin(GUL_FLOWER_TONES[step])
    return cols[step]


def gulmohar(kit, height=11.0, spread=14.0, seed=0):
    """Gulmohar in bloom: low-forking smooth grey trunk, flat wide umbrella of feathery fronds,
    flame-orange clusters on top (≤ 4k tris)."""
    rng = random.Random(5519 * seed + 7)
    R = spread / 2 * rng.uniform(0.85, 1.1)
    k = height / 11.0
    wood = _Wood(rng.choice(GUL_BARK), seed=seed + 40, lichen_amt=0.3)
    h_top = rng.uniform(1.8, 2.8) * k
    r0 = rng.uniform(0.26, 0.4) * k
    pos, radius = _trunk(wood, rng, h_top, r0, rng.uniform(0, 9), -math.pi / 2 + rng.uniform(-1, 1), flare=0.45,
                         buttress=(2, 4), flute=0.04, whitewash=rng.random() < 0.4, sides=10)
    top = pos(h_top)
    cc = Vector((top.x, top.y - R * 0.2, 0))
    shell = _Shell(rng, cc, R, height * 0.98, height * rng.uniform(0.2, 0.3), power=2.2, rim_droop=0.8 * k, rag=0.12)
    clusters = _sample_clusters(rng, shell, 44, seed + 50, holes=0.26, hole_freq=2.6 / R, low_tier=0.12,
                                depth=(0.1, 0.9 * k), low=(1.3 * k, 2.2 * k))
    pts = [c[0] for c in clusters]
    n_limbs = rng.choice((3, 4, 5))
    zs = sorted(rng.uniform(h_top * 0.75, h_top) for _ in range(n_limbs - 1)) + [h_top]
    limbs = _limbs_on_trunk(rng, pts, pos, radius, zs, [rng.uniform(0.6, 1.4) for _ in range(n_limbs)], r0, top)
    _, ends = _grow_skeleton(wood, rng, clusters, shell, limbs, twig_r=0.03, elev=(0.4, 0.75), wobble=0.15,
                             reach=(0.55, 0.75))
    _seat_clusters(clusters, ends, lift=0.4)
    s = R / 7.0
    spec = {
        "tones": (GUL_LEAF_TONES,), "per_cluster": 14, "cluster_r": 1.3 * s, "cluster_h": 0.8 * k,
        "card": 1.9 * s, "droop": 1, "droop_kind": "gul_leaf", "twig_leaves": 0.4, "pick": _gul_pick,
        "colour": _gul_colour,
    }
    cards = _Cards()
    _dress_clusters(cards, rng, shell, clusters, ends, spec)
    _fringe(cards, rng, clusters, shell.cc, spec, z_min=height * 0.6, per=2, kind="gul_leaf")
    cards.clear_below(height * 0.36)
    wood.emit(kit, f"avenue_gulmohar_bark_{seed}")
    cards.emit(kit, f"avenue_gulmohar_leaf_{seed}", _card_material(kit, "avenue_gulmohar_leaf"), 4000 - wood.tris())


def tabebuia_pink(kit, height=9.0, seed=0):
    """Pink trumpet tree (Tabebuia rosea): grey trunk, ascending limbs, an irregular upright crown of
    pink trumpet clusters over sparse leaves (≈ 2.5k tris)."""
    rng = random.Random(3301 * seed + 5)
    height *= rng.uniform(0.9, 1.1)
    k = height / 9.0
    wood = _Wood(rng.choice(GREY_BARK), seed=seed + 70, lichen_amt=0.4)
    h_top = rng.uniform(2.6, 3.6) * k
    r0 = rng.uniform(0.16, 0.26) * k
    pos, radius = _trunk(wood, rng, h_top, r0, rng.uniform(0, 7), rng.uniform(0, math.tau), flare=0.3,
                         buttress=(2, 3), flute=0.03, sides=8, step=1.1)
    top = pos(h_top)
    rx = rng.uniform(2.4, 3.3) * k
    cz = height * 0.68
    rz = height - cz
    clusters = _ellipsoid_clusters(rng, (top.x, top.y - 0.2, cz), rx, rz, 34, 0.95 * k, seed, holes=0.25,
                                   hole_freq=0.45)
    shell = _Shell(rng, (top.x, top.y - 0.2, 0), rx, height, rz, power=2.0)
    n_limbs = rng.choice((2, 3, 4))
    zs = sorted(rng.uniform(h_top * 0.7, h_top) for _ in range(n_limbs - 1)) + [h_top]
    limbs = _limbs_on_trunk(rng, [c[0] for c in clusters], pos, radius, zs, [rng.uniform(0.6, 1.4) for _ in range(n_limbs)],
                            r0, top)
    _, _ends = _grow_skeleton(wood, rng, clusters, shell, limbs, twig_r=0.025, elev=(0.8, 1.15), reach=(0.35, 0.5))
    cards = _Cards()
    pink = [tr.lin(h) for h in TAB_FLOWER_TONES]
    green = [tr.lin(h) for h in TAB_LEAF_TONES]
    for p, _a, _u, low in clusters:
        out = Vector((p.x - top.x, p.y - top.y + 0.2, (p.z - cz) * rx / rz)).normalized()
        for j in range(8):
            c = p + Vector((rng.gauss(0, 0.45), rng.gauss(0, 0.45), rng.gauss(0, 0.35))) * k
            nrm = (out + Vector((0, 0, 0.6)) + Vector((rng.gauss(0, 0.4), rng.gauss(0, 0.4), 0))).normalized()
            leaf = (low and rng.random() < 0.6) or rng.random() < 0.15
            step = 0 if out.z > 0.35 else (1 if out.z > -0.3 else 2)
            step = min(2, step + (rng.random() < 0.3))
            col = green[min(2, step + 1)] if leaf else pink[step]
            cards.flat(c, nrm, rng.uniform(0, math.tau), 1.5 * k * rng.uniform(0.85, 1.15),
                       "tab_leaf" if leaf else "tab_flower", col, prio=2.0 - j / 8)
    wood.emit(kit, f"avenue_tabebuia_bark_{seed}")
    cards.emit(kit, f"avenue_tabebuia_leaf_{seed}", _card_material(kit, "avenue_tabebuia_leaf"), 2800 - wood.tris())


TALL_VARIANTS = 3


def _tall_pick(rng, _u, _is_low, _h):
    return "rain_c" if rng.random() < 0.55 else "tab_leaf"


def tall_tree(kit, height=17.0, seed=0):
    """Tall, thin avenue tree (mahogany / honge / silver oak habit): a straight clear bole to 8-11 m,
    a few steep limbs and a sparse, high, see-through crown (≤ 4k tris)."""
    rng = random.Random(7717 * seed + 13)
    height *= rng.uniform(0.85, 1.12)
    k = height / 17.0
    wood = _Wood(rng.choice(GREY_BARK + RAIN_BARK[:2]), seed=seed + 120, lichen_amt=rng.uniform(0.3, 0.6))
    r0 = rng.uniform(0.22, 0.38)
    h_top = height * rng.uniform(0.42, 0.54)  # ref_09: the crown starts over the shop signs, ~2 storeys up
    pos, radius = _trunk(wood, rng, h_top, r0, rng.uniform(0, 6), rng.uniform(0, math.tau), flare=0.45,
                         buttress=(3, 4), flute=0.05, whitewash=rng.random() < 0.3, sides=10, step=1.3)
    top = pos(h_top)
    rx = rng.uniform(2.6, 3.8) * k  # narrow, upright
    rz = (height - h_top) * 0.58
    cz = height - rz
    clusters = _ellipsoid_clusters(rng, (top.x, top.y, cz), rx, rz, rng.randint(30, 38), 1.15 * k, seed + 9,
                                   holes=0.12, hole_freq=0.6, lower=-0.6)  # sparse, sky showing through
    shell = _Shell(rng, (top.x, top.y, 0), rx, height, rz * 1.5, power=2.0)
    n_limbs = rng.choice((3, 4, 5))
    zs = sorted(rng.uniform(h_top * 0.8, h_top) for _ in range(n_limbs - 1)) + [h_top]
    limbs = _limbs_on_trunk(rng, [c[0] for c in clusters], pos, radius, zs,
                            [rng.uniform(0.6, 1.4) for _ in range(n_limbs)], r0, top)
    _, ends = _grow_skeleton(wood, rng, clusters, shell, limbs, twig_r=0.03, elev=(0.95, 1.25), reach=(0.3, 0.45))
    s = rx / 3.6
    spec = {
        "tones": TALL_TONES[seed % len(TALL_TONES):] + TALL_TONES[:seed % len(TALL_TONES)], "per_cluster": 15,
        "cluster_r": 1.1 * s, "cluster_h": 1.2 * k, "card": 1.6 * s, "droop": 1, "droop_kind": "rain_b",
        "twig_leaves": 0.5, "pick": _tall_pick, "colour": _green,
    }
    cards = _Cards()
    _dress_clusters(cards, rng, shell, clusters, ends, spec)
    cards.clear_below(h_top * 0.85)
    wood.emit(kit, f"avenue_tall_bark_{seed}")
    cards.emit(kit, f"avenue_tall_leaf_{seed}", _card_material(kit, "avenue_tall_leaf"), 4000 - wood.tris())


# ---- palms: geometry leaflets (folded diamonds), vertex-coloured, translucent in Cycles ----
PALM_VARIANTS = 3  # 0 royal palm, 1 areca (supari) palm, 2 coconut
PALM_KINDS = ("royal", "areca", "coconut")


def _frond(leaves, rng, base, az, elev, length, pairs, leaflet, cols, droop=0.45, planes=0.0, fold=-0.25,
           rachis_col="#8C8F55", width=0.075):
    """Pinnate frond: a curving rachis with folded-diamond leaflets (2 tris each), short at both ends."""
    d = Vector((math.cos(az), math.sin(az), 0))
    side = Vector((-d.y, d.x, 0))
    n = 6

    def at(t):
        return base + d * (length * t * math.cos(elev)) + Vector((0, 0, length * t * math.sin(elev) - droop * length * t * t))

    rp = [at(i / n) for i in range(n + 1)]
    geom = tube_geom(rp, [0.035 * length / 3.5 * (1 - 0.8 * i / n) + 0.006 for i in range(n + 1)], sides=3)
    leaves.add(*geom, tr.lin(rachis_col))
    c0, c1 = tr.lin(cols[0]), tr.lin(cols[1])
    for j in range(pairs):
        t = 0.1 + 0.9 * (j + 0.5) / pairs
        p = at(t)
        tan = (at(min(1.0, t + 0.02)) - at(max(0.0, t - 0.02))).normalized()
        ll = leaflet * max(0.25, math.sin(math.pi * min(1.0, 0.12 + t * 0.95)) ** 0.7) * rng.uniform(0.9, 1.1)
        up = tan.cross(side).normalized()
        if up.z < 0:
            up = -up
        for sgn in (-1, 1):
            tilt = planes * (1 if (j + (sgn > 0)) % 2 else -1) + fold
            ldir = (side * sgn * math.cos(0.45) + tan * math.sin(0.45))
            ldir = (ldir + up * math.tan(tilt)).normalized()
            tip = p + ldir * ll + Vector((0, 0, -0.35 * ll * (0.5 + t)))
            mid = p.lerp(tip, 0.4)
            wv = ldir.cross(up).normalized() * ll * width
            crease = up * ll * 0.03
            col = c0.lerp(c1, t) * rng.uniform(0.88, 1.1)
            leaves.add([p, mid + wv - crease, tip, mid - wv - crease], [(0, 1, 2), (0, 2, 3)], col)


def palm(kit, seed=0, height=None):
    """Avenue palm (≤ 3k tris): seed % 3 → 0 royal palm (grey swollen column, green crownshaft,
    plumose fronds), 1 areca / supari palm (slender ringed stem, small crown), 2 coconut
    (curving trunk, drooping crown, nuts)."""
    kind = PALM_KINDS[seed % 3]
    rng = random.Random(4421 * seed + 3)
    leaves = _Leaves()
    if kind == "royal":
        h = height or rng.uniform(12.0, 16.0)
        wood = _Wood("#BDB8AC", seed=seed + 300, lichen="#9C9A8A", lichen_amt=0.35, mat=PALM_BARK)
        zs = [-0.1, 0.0, 0.25] + [h * t for t in (0.08, 0.2, 0.32, 0.44, 0.56, 0.68, 0.8)]
        lean = Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 0))

        def rad(z):
            u = max(0.0, z) / h
            return 0.26 + 0.09 * math.exp(-(((u - 0.45) / 0.2) ** 2)) - 0.05 * u + 0.18 * max(0.0, 1 - z / 0.5) ** 2

        pts = [Vector((0, 0, z)) + lean * (max(z, 0) / h) ** 2 for z in zs]
        wood.tube(pts, [rad(z) for z in zs], 10, rings=True)
        z0 = h * 0.8
        top = pts[-1]
        shaft = [top, top + Vector((0, 0, 1.2)), top + Vector((0, 0, 2.2))]
        wood.tube(shaft, [rad(z0) * 1.02, 0.22, 0.14], 10, paint="#6E8C3C")
        crown = shaft[-1] - Vector((0, 0, 0.1))
        n_f, pairs, length, leaflet = 15, 30, rng.uniform(3.8, 4.5), 1.0
        cols = ("#6A8A38", "#8FA64A")
        planes, fold, droop = 0.55, 0.0, 0.55
    elif kind == "areca":
        h = height or rng.uniform(9.0, 13.0)
        wood = _Wood("#9EA08C", seed=seed + 300, lichen="#C9C8B8", lichen_amt=0.5, mat=PALM_BARK)
        bend = Vector((rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), 0))
        zs = [-0.1, 0.0] + [h * t for t in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85)]
        pts = [Vector((0, 0, z)) + bend * math.sin(math.pi * max(z, 0) / h) for z in zs]
        wood.tube(pts, [0.16 if z <= 0.0 else 0.13 - 0.03 * z / h for z in zs], 8, rings=True)
        top = pts[-1]
        shaft = [top, top + Vector((0, 0, 1.3))]
        wood.tube(shaft, [0.12, 0.1], 8, paint="#7FA048")
        crown = shaft[-1]
        n_f, pairs, length, leaflet = 9, 24, rng.uniform(2.2, 2.8), 0.7
        cols = ("#6E9040", "#9AAE52")
        planes, fold, droop = 0.1, -0.2, 0.4
    else:
        h = height or rng.uniform(10.0, 15.0)
        wood = _Wood("#857A6C", seed=seed + 300, lichen="#A09A88", lichen_amt=0.4, mat=PALM_BARK)
        az = rng.uniform(0, math.tau)
        d = Vector((math.cos(az), math.sin(az), 0))
        curve = rng.uniform(1.0, 2.6)
        zs = [-0.1, 0.0, 0.35] + [h * t for t in (0.12, 0.25, 0.38, 0.5, 0.62, 0.75, 0.88, 1.0)]
        pts = [Vector((0, 0, z)) + d * curve * (max(z, 0) / h) ** 1.6 for z in zs]
        wood.tube(pts, [0.2 + 0.14 * max(0.0, 1 - z / 0.6) ** 2 - 0.05 * max(z, 0) / h for z in zs], 8, rings=True)
        crown = pts[-1]
        for _ in range(rng.randint(5, 9)):  # nut bunch under the crown
            a = rng.uniform(0, math.tau)
            c = crown + Vector((math.cos(a) * 0.3, math.sin(a) * 0.3, rng.uniform(-0.6, -0.2)))
            leaves.add(*ellipsoid_geom(tuple(c), (0.13, 0.13, 0.16), segs=5, rings=4),
                       tr.lin(rng.choice(("#6F7F2A", "#8A8A30", "#7A6A2A"))))
        n_f, pairs, length, leaflet = 18, 26, rng.uniform(4.0, 5.0), 1.0
        cols = ("#7F9440", "#A9AE5A")
        planes, fold, droop = 0.0, -0.35, 0.75
    golden = 2.39996
    a0 = rng.uniform(0, math.tau)
    for i in range(n_f):
        u = i / max(1, n_f - 1)  # 0 = youngest (upright), 1 = oldest (hanging)
        el = math.radians(65 - 115 * u + rng.uniform(-8, 8))
        az = a0 + i * golden + rng.uniform(-0.15, 0.15)
        old = u > 0.85 and kind == "coconut" and rng.random() < 0.6
        fc = ("#9C8A45", "#B39A58") if old else cols
        _frond(leaves, rng, crown + Vector((0, 0, -0.15 * u)), az, el, length * (0.75 + 0.3 * (1 - abs(u - 0.4))),
               pairs, leaflet, fc, droop=droop * (0.6 + 0.8 * u), planes=planes, fold=fold,
               width=0.06 if kind == "coconut" else 0.09)
    wood.emit(kit, f"avenue_palm_bark_{seed}")
    leaves.emit(kit, f"avenue_palm_leaf_{seed}", _palm_material(kit))


def sapling(kit, height=3.2, seed=0):
    """Young avenue tree: a whippy leaning stem forking into a few crooked twigs, and a small, open,
    see-through crown of leaf sprays (honge / rain-tree whip), <= 700 tris."""
    rng = random.Random(seed + 700)
    wood = _Wood(rng.choice(("#857868", "#8C8276", "#7A6F62")), seed=seed + 700, lichen_amt=0.25)
    lean = Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), 0))
    fork = height * rng.uniform(0.5, 0.62)
    stem = [Vector((0, 0, -0.1)), Vector((0, 0, height * 0.25)) + lean * 0.3, Vector((0, 0, fork)) + lean]
    wood.tube(stem, [0.06, 0.05, 0.035], 5)
    cards = _Cards()
    tone = RAIN_CARD_TONES[seed % 3]
    cols = [tr.lin(h) for h in tone]
    crown_r = rng.uniform(0.75, 1.05) * height / 3.6
    n_tw = rng.randint(4, 6)
    a0 = rng.uniform(0, math.tau)
    for i in range(n_tw):
        a = a0 + i / n_tw * math.tau + rng.uniform(-0.35, 0.35)
        base = stem[-1] + Vector((0, 0, rng.uniform(-0.25, 0.1)))
        reach = crown_r * rng.uniform(0.6, 1.0)
        tip = base + Vector((math.cos(a) * reach, math.sin(a) * reach, (height - fork) * rng.uniform(0.35, 0.8)))
        mid = base.lerp(tip, 0.5) + Vector((rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), 0.1))
        wood.tube([base, mid, tip], [0.025, 0.016, 0.007], 3)
        for j in range(rng.randint(5, 8)):  # sprays along the outer half of each twig, tips drooping
            t = rng.uniform(0.45, 1.05)
            c = base.lerp(tip, t) + Vector((rng.gauss(0, 0.18), rng.gauss(0, 0.18), rng.gauss(0, 0.12)))
            up = c.z > height * 0.86
            if t > 0.85 and rng.random() < 0.5:
                cards.bent(c, Vector((math.cos(a), math.sin(a), 0)), 0.6 * rng.uniform(0.8, 1.2), rng.uniform(0.6, 1.1),
                           "rain_b", cols[1], prio=1.5)
                continue
            nrm = Vector((rng.gauss(0, 0.55), rng.gauss(0, 0.55), 1.0))
            cards.flat(c, nrm, rng.uniform(0, math.tau), 0.62 * rng.uniform(0.75, 1.2),
                       rng.choice(("rain_c", "rain_a", "tab_leaf")), cols[0 if up else 1 + (rng.random() < 0.3)],
                       prio=2 - j / 8)
    wood.emit(kit, f"avenue_sapling_bark_{seed}")
    cards.emit(kit, f"avenue_sapling_leaf_{seed}", _card_material(kit, "avenue_rain_leaf"), 700 - wood.tris())


def tree_guard(kit, sapling_tree=True, seed=0):
    """Black MS steel cage around a young avenue sapling."""
    h, r, n = 1.8, 0.33, 10
    for i in range(n):
        a = i / n * math.tau
        kit.cyl("dr_black", math.cos(a) * r, math.sin(a) * r, 0, 0.012, h, segs=4)
    for z in (0.15, 0.9, h - 0.03):
        emit(kit, "dr_black", tube_geom([(math.cos(a / 12 * math.tau) * r, math.sin(a / 12 * math.tau) * r, z)
                                         for a in range(12)], [0.018] * 12, sides=4, closed=True))
    if sapling_tree:
        sapling(kit, seed=seed)


# ---- planting along the avenue ----
# share of tree pits per outcome; the rest are rain trees. Gaps let open sky over the carriageway.
# (round 4: 100 Feet Road is a rain-tree avenue; gulmohar and palms are occasional accents, not every
# third pit, and a bare pit breaks the tunnel)
PIT_MIX = (("empty", 0.04), ("sapling", 0.05), ("tall", 0.17), ("palm", 0.05), ("gulmohar", 0.07),
           ("tabebuia", 0.025))
# surveyed pits: (x, y, radius m, kind) where the reference photos show what stands there (district world
# coordinates; plant_trees is called with the avenue's local frame, so these are matched in world space)
SURVEYED = (
    (-6.9, 42.7, 9.0, "tall"),  # ref_09: tall, thin-trunked upright street tree in front of the G+3 showroom
)


def _tree_sources(kit, kerb):
    """Bake every tree variant once; returns {species: [source keys]}."""
    # mature Samanea on 100 Feet Road span 24-30 m: wide enough (with the lean over the road) that the two
    # footpath rows meet over the median, as in the ref_03 tree tunnel
    spread = max(20.0, min(30.0, (kerb + 0.6) * 2.0))
    keys = {"rain": [], "tall": [], "palm": [], "gulmohar": [], "tabebuia": [], "sapling": ["guard", "guard_1"]}
    for v in range(RAIN_VARIANTS):
        key = f"rain_{v}_{int(spread)}"
        source(kit, key, lambda v=v: rain_tree(kit, 16.0, spread * RAIN_SPREAD[v], seed=v))
        keys["rain"].append(key)
    for v in range(TALL_VARIANTS):
        source(kit, f"tall_{v}", lambda v=v: tall_tree(kit, seed=v))
        keys["tall"].append(f"tall_{v}")
    for v in range(PALM_VARIANTS):
        source(kit, f"palm_{v}", lambda v=v: palm(kit, seed=v))
        keys["palm"].append(f"palm_{v}")
    for v in range(2):
        source(kit, f"gulmohar_{v}", lambda v=v: gulmohar(kit, seed=v))
        source(kit, f"tabebuia_{v}", lambda v=v: tabebuia_pink(kit, seed=v))
        keys["gulmohar"].append(f"gulmohar_{v}")
        keys["tabebuia"].append(f"tabebuia_{v}")
    source(kit, "guard", lambda: tree_guard(kit))
    source(kit, "guard_1", lambda: tree_guard(kit, seed=1))
    return keys


def plant_trees(kit, avenue_info, road, fz, kerb, seed=0, clear=None, tall_only=()):
    """Plant a mixed, irregular row in every tree pit; returns counts.

    Mostly rain trees (8 variants, never the same one twice running on a side), with tall thin
    trees, palms, gulmohar and tabebuia accents, caged saplings and empty pits. `clear(x, y)`
    may slide a pit (e.g. past bus shelters); pits within 12 m of an arc length in `tall_only`
    always get a high rain-tree crown (gantry boards).
    """
    rng = random.Random(seed * 131 + 17)
    keys = _tree_sources(kit, kerb)
    counts = {}
    last = {1: None, -1: None}
    for e in avenue_info.get("tree_pits", []):
        x, y = _xy(e)
        if clear is not None:
            x, y = clear(x, y)
        s, lat, tan = road.locate(x, y)
        side = 1 if lat >= 0 else -1
        rot = face_centre_deg(tan, side) + rng.uniform(-25, 25)
        roll, acc, kind = rng.random(), 0.0, "rain"
        for name, share in PIT_MIX:
            acc += share
            if roll < acc:
                kind = name
                break
        if any(abs(s - ts) < 12 for ts in tall_only):
            kind = "rain"
        wx, wy = _world_xy(kit, x, y)
        for sx_, sy_, sr_, skind in SURVEYED:
            if math.hypot(wx - sx_, wy - sy_) < sr_:
                kind = skind
        if kind == "empty":
            counts["empty_pit"] = counts.get("empty_pit", 0) + 1
            continue
        choices = [k for k in keys[kind] if k != last[side]] or keys[kind]
        key = rng.choice(choices)
        last[side] = key
        sc = rng.uniform(0.88, 1.12) if kind != "sapling" else 1.0
        put(kit, key, x, y, rot, z=fz - 0.03, scale=(sc * rng.uniform(0.94, 1.06), sc, sc))
        counts[kind if kind != "rain" else "rain_tree"] = counts.get(kind if kind != "rain" else "rain_tree", 0) + 1
    counts.update(_median_planting(kit, road, seed))
    return counts


def _world_xy(kit, x, y):
    w = kit.xf() @ Vector((x, y, 0.0))
    return w.x, w.y


# ---- median planting: props/avenue.py lays low-poly ball shrubs and lollipop trees on the median;
# they are swapped here for the same leaf-card plants as the rest of the avenue ----
MEDIAN_BALLS = ("avenue_leaf_a", "avenue_leaf_b", "avenue_leaf_c", "avenue_bloom_mag", "avenue_bloom_red",
                "avenue_trunk")


def _islands(obj):
    """World-space (centre, lo corner, hi corner) of every connected piece of a mesh object."""
    me, mw = obj.data, obj.matrix_world
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for poly in me.polygons:
        r0 = find(poly.vertices[0])
        for v in poly.vertices[1:]:
            r = find(v)
            if r != r0:
                parent[r] = r0
    groups = {}
    for v in me.vertices:
        groups.setdefault(find(v.index), []).append(mw @ v.co)
    out = []
    for pts in groups.values():
        lo = Vector((min(q.x for q in pts), min(q.y for q in pts), min(q.z for q in pts)))
        hi = Vector((max(q.x for q in pts), max(q.y for q in pts), max(q.z for q in pts)))
        out.append(((lo + hi) / 2, lo, hi))
    return out


def _median_sources(kit):
    for v in range(3):
        source(kit, f"median_shrub_{v}", lambda v=v: tr.build(kit, "shrub", v % 2 + 2 * (v // 2)))
        source(kit, f"median_sapling_{v}", lambda v=v: sapling(kit, height=4.0, seed=10 + v))
    for v in range(2):
        source(kit, f"median_bougain_{v}", lambda v=v: tr.build(kit, "bougain", v))
    source(kit, "median_guard", lambda: tree_guard(kit, sapling_tree=False))


def _median_planting(kit, road, seed=0):
    """Replace props/avenue.py's median ball shrubs and lollipop trees with scraggly leaf-card hedge
    clumps (stretched along the road, gaps of bare earth between), magenta bougainvillea where the old
    planting flowered, and young leaning saplings (some in a black MS guard) where it had a tree."""
    olds = [o for o in bpy.data.objects if o.type == "MESH" and o.data and len(o.data.materials)
            and o.data.materials[0] is not None and o.data.materials[0].name.split(".")[0] in MEDIAN_BALLS
            and o.get("layer") in ("district", "avenue")]
    if not olds:
        return {}
    trunks, mounds, blooms = [], [], []
    for o in olds:
        name = o.data.materials[0].name.split(".")[0]
        isl = _islands(o)
        if name == "avenue_trunk":
            trunks.extend(i for i in isl if i[2].z - i[1].z > 1.5)
        else:
            (blooms if "bloom" in name else mounds).extend(isl)
    # only the old ball planting (each mound a closed low-poly ellipsoid 0.3-2 m across) is swapped; a
    # median already dressed with loose leaf sprays (thousands of tiny pieces) is left alone
    balls = [i for i in mounds + blooms if (i[2] - i[1]).length > 0.25]
    if len(balls) < 0.6 * max(1, len(mounds + blooms)) or len(mounds + blooms) > 4000:
        return {}
    for o in olds:
        bpy.data.objects.remove(o, do_unlink=True)
    # the old trees' canopy balls ride on their trunks
    mounds = [m for m in mounds if not any((m[0].to_2d() - t[0].to_2d()).length < 1.8 and m[1].z > t[1].z + 0.8
                                           for t in trunks)]
    rng = random.Random(seed * 577 + 91)
    _median_sources(kit)
    inv = kit.xf().inverted()
    counts = {"median_shrub": 0, "median_bougain": 0, "median_sapling": 0}
    # single-link clumps of mounds (0.9 m), each becomes one straggly hedge plant
    pts = [(m[0], m[1].z, "bloom" if i >= len(mounds) else "leaf") for i, m in enumerate(mounds + blooms)]
    pts.sort(key=lambda q: (q[0].x, q[0].y))
    clumps, used = [], [False] * len(pts)
    for i in range(len(pts)):
        if used[i]:
            continue
        used[i] = True
        group, stack = [pts[i]], [i]
        while stack:
            k = stack.pop()
            for j in range(len(pts)):
                if not used[j] and (pts[j][0].to_2d() - pts[k][0].to_2d()).length < 0.9:
                    used[j] = True
                    group.append(pts[j])
                    stack.append(j)
        clumps.append(group)
    for group in clumps:
        c = sum((q[0] for q in group), Vector()) / len(group)
        z = min(q[1] for q in group) + 0.02
        loc = inv @ Vector((c.x, c.y, z))
        _, _, tan = road.locate(loc.x, loc.y)
        rot = math.degrees(math.atan2(tan.y, tan.x)) + rng.uniform(-12, 12)
        flower = any(q[2] == "bloom" for q in group) or rng.random() < 0.12
        if flower:
            h = rng.uniform(0.9, 1.5)
            key = f"median_bougain_{rng.randrange(2)}"
            sx, sy = h / tr.REF_H * rng.uniform(1.3, 1.9), h / tr.REF_H * rng.uniform(0.7, 0.9)
            counts["median_bougain"] += 1
        else:
            h = rng.uniform(0.55, 1.05)
            key = f"median_shrub_{rng.randrange(3)}"
            sx, sy = h / tr.REF_H * rng.uniform(1.4, 2.4), h / tr.REF_H * rng.uniform(0.75, 1.0)
            counts["median_shrub"] += 1
        put(kit, key, loc.x, loc.y, rot, z=loc.z, scale=(sx, sy, h / tr.REF_H))
    for t in trunks:
        loc = inv @ Vector((t[0].x, t[0].y, t[1].z + 0.05))
        sc = rng.uniform(0.85, 1.15)
        put(kit, f"median_sapling_{rng.randrange(3)}", loc.x, loc.y, rng.uniform(0, 360), z=loc.z, scale=sc)
        if rng.random() < 0.3:
            put(kit, "median_guard", loc.x, loc.y, rng.uniform(0, 360), z=loc.z)
        counts["median_sapling"] += 1
    return counts


# ================================================================ furniture ===
def street_light(kit, double=False, height=10.0):
    """Galvanised tapered octagonal pole, curved arm(s) and flat LED head(s) over −y."""
    kit.box("dr_concrete_pole", -0.3, -0.3, 0, 0.3, 0.3, 0.35)
    kit.cyl("dr_galv", 0, 0, 0.35, 0.16, 0.25, segs=8, r_top=0.14)
    kit.cyl("dr_galv", 0, 0, 0.6, 0.13, height - 0.6, segs=8, r_top=0.065)
    kit.box("dr_galv_dark", -0.08, -0.15, 1.0, 0.08, -0.12, 1.45)  # service door
    for sgn in ((-1, 1) if double else (-1,)):
        pts = bezier((0, 0, height - 0.9), (0, 0.0, height + 0.2), (0, sgn * 0.9, height + 0.45),
                     (0, sgn * 2.1, height + 0.35), 5)
        tube(kit, "dr_galv", pts, [0.06, 0.055, 0.05, 0.045, 0.04, 0.04], sides=6)
        head = Matrix.Translation((0, sgn * 2.45, height + 0.3)) @ Matrix.Rotation(math.radians(-6 * sgn), 4, "X")
        kit.obox("dr_galv_dark", head, 0.32, 0.8, 0.1)
        kit.obox("dr_led", head @ Matrix.Translation((0, 0.02 * sgn, -0.055)), 0.26, 0.6, 0.02)


POWER_Z, CABLE_Z = 8.35, 6.4


def pole_attach(kind="cable"):
    """Local attachment points on cable_pole: 'power' (4 LT wires on the crossarm) or 'cable' (TV/fibre bundle)."""
    if kind == "power":
        return [(0, y, POWER_Z + 0.12) for y in (-0.7, -0.24, 0.24, 0.7)]
    return [(0, -0.14, CABLE_Z)]


def cable_pole(kit, span_to=None, transformer=False, seed=0):
    """Grey PSC electric pole with crossarm, insulators, junction boxes and coiled cable clutter.

    span_to=(x, y): string LT wires and a sagging cable bundle to another cable_pole standing
    there (same orientation).
    """
    rng = random.Random(seed + 313)
    h = 9.0
    # tapered rectangular PSC pole
    emit(kit, "dr_concrete_pole", loft_geom([(0, 0, 0, 0.14, 0.1), (0, 0, h, 0.075, 0.06)], sides=4))
    kit.box("dr_galv_dark", -0.06, -0.85, POWER_Z, 0.06, 0.85, POWER_Z + 0.08)  # crossarm across the road
    kit.segment("dr_galv_dark", (0, -0.6, POWER_Z), (0, 0, POWER_Z - 0.6), 0.03, 0.03)
    kit.segment("dr_galv_dark", (0, 0.6, POWER_Z), (0, 0, POWER_Z - 0.6), 0.03, 0.03)
    for _, y, z in pole_attach("power"):
        kit.cyl("dr_insulator", 0, y, POWER_Z + 0.08, 0.05, 0.14, segs=6, r_top=0.035)
    # cable-TV / fibre clutter: clamps, splice boxes, coils
    kit.box("dr_black", -0.12, -0.2, CABLE_Z - 0.08, 0.12, -0.08, CABLE_Z + 0.08)
    for i in range(rng.randint(2, 3)):
        z = rng.uniform(4.4, 6.0)
        y = -0.16 if i % 2 == 0 else 0.13
        sz = rng.uniform(0.18, 0.3)
        kit.box(rng.choice(("dr_black", "dr_box_grey", "dr_white")), -sz / 2, y - 0.08, z, sz / 2, y + 0.08, z + sz * 1.3)
    for i in range(rng.randint(1, 3)):  # coils of spare cable
        z = rng.uniform(4.2, 5.8)
        cr = rng.uniform(0.22, 0.34)
        ox = rng.uniform(-0.08, 0.08)
        pts = [(ox + math.sin(t / 10 * math.tau) * cr * 0.55, -0.24 - 0.03 * math.cos(t / 10 * math.tau),
                z - cr + math.cos(t / 10 * math.tau) * cr) for t in range(10)]
        tube(kit, "dr_cable", pts, [0.03] * 10, sides=4, closed=True)
    # drop wires down the pole and a fuse / meter box
    tube(kit, "dr_cable", [(0.09, -0.12, CABLE_Z), (0.1, -0.13, 4.0), (0.09, -0.12, 2.6)], [0.015] * 3, sides=4)
    kit.box("dr_box_grey", -0.2, -0.26, 2.2, 0.2, -0.1, 2.75)
    kit.box("dr_redband", -0.12, -0.265, 2.55, 0.12, -0.255, 2.7)  # danger plate
    if rng.random() < 0.5:
        kit.decal(kit.sign(rng.choice(POSTERS), SIGNS), (-0.15, -0.105, 1.5), (0.15, -0.105, 1.5), 0.42, rough=0.8)
    if transformer:  # BESCOM kiosk on a plinth beside the pole
        kit.box("dr_katte", 0.45, -0.55, 0, 1.75, 0.55, 0.35)
        kit.box("dr_box_green", 0.55, -0.45, 0.35, 1.65, 0.45, 1.75)
        kit.box("dr_box_green", 0.5, -0.5, 1.75, 1.7, 0.5, 1.82)
        kit.box("dr_galv_dark", 0.8, -0.46, 0.6, 1.4, -0.45, 1.5)
        kit.box("dr_redband", 0.95, -0.465, 1.3, 1.25, -0.455, 1.45)
    if span_to is not None:
        tx, ty = span_to
        for (_, y, z) in pole_attach("power"):
            cable_span(kit, (0, y, z), (tx, ty + y, z), sag=0.35, n=1, seed=seed, radius=0.009)
        cable_span(kit, pole_attach()[0], (tx, ty - 0.14, CABLE_Z), sag=0.8, n=6, seed=seed)


def cable_span(kit, a, b, sag=0.8, n=6, seed=0, radius=0.02, spread=0.12):
    """Sagging bundle of n cables between local 3D points a and b (parabolic catenary, 4-sided tubes).

    `spread` (m) splays the strands sideways; big bundles (10-20 wires) hang as a loose chaotic web
    with a few strays drooping well below the rest."""
    rng = random.Random(seed * 31 + 7)
    a, b = Vector(a), Vector(b)
    d = b - a
    length = d.length
    if length < 0.5:
        return
    side = Vector((-d.y, d.x, 0)).normalized() if abs(d.x) + abs(d.y) > 1e-6 else Vector((1, 0, 0))
    segs = max(6, min(14, int(length / 2.5)))
    for i in range(n):
        oa = side * rng.uniform(-spread, spread) + Vector((0, 0, rng.uniform(-0.25 - spread, 0.1)))
        ob = side * rng.uniform(-spread, spread) + Vector((0, 0, rng.uniform(-0.25 - spread, 0.1)))
        stray = 1 + (0.5 if i == n - 1 and n > 3 else 0) + (rng.uniform(0.4, 1.2) if n > 8 and rng.random() < 0.15 else 0)
        s = sag * (rng.uniform(0.75, 1.4) if n > 1 else 1.0) * stray
        pts = []
        for j in range(segs + 1):
            t = j / segs
            p = a + oa + (b + ob - a - oa) * t
            p.z -= 4 * s * t * (1 - t)
            pts.append(p)
        r = radius * (1.8 if i == 0 and n > 2 else rng.uniform(0.9, 1.3))
        tube(kit, "dr_cable", pts, [r] * len(pts), sides=4)


def _span_clutter(kit, a, b, rng):
    """Splice / junction boxes and a coil hung on a big cable bundle (world points a, b of the span)."""
    a, b = Vector(a), Vector(b)
    for _ in range(rng.randint(0, 2)):
        t = rng.uniform(0.15, 0.85)
        p = a.lerp(b, t)
        p.z -= 0.8 * 4 * t * (1 - t) + 0.1
        d = (b - a).normalized()
        m = Matrix.Translation(p) @ d.to_track_quat("X", "Z").to_matrix().to_4x4()
        kit.obox(rng.choice(("dr_black", "dr_box_grey", "dr_white")), m, rng.uniform(0.25, 0.45), 0.14, 0.22)
    if rng.random() < 0.35:  # a loop of spare fibre drooping off the bundle
        t = rng.uniform(0.2, 0.8)
        c = a.lerp(b, t)
        c.z -= 0.8 * 4 * t * (1 - t) + 0.35
        pts = [(c.x + 0.3 * math.sin(k / 10 * math.tau), c.y, c.z + 0.3 * math.cos(k / 10 * math.tau)) for k in range(10)]
        tube(kit, "dr_cable", pts, [0.025] * 10, sides=4, closed=True)


def bbmp_bin(kit):
    """Twin blue BBMP waste bins hung on a steel stand."""
    for x in (-0.45, 0.45):
        kit.cyl("dr_steel", x * 1.9, 0, 0, 0.025, 1.0, segs=6)
    kit.segment("dr_steel", (-0.86, 0, 0.95), (0.86, 0, 0.95), 0.04, 0.04)
    for x in (-0.36, 0.36):
        # tapered open bin (outer shell + dark inner lip)
        emit(kit, "dr_bin_blue", loft_geom([(x, 0, 0.35, 0.2, 0.15), (x, 0, 0.93, 0.26, 0.19)], sides=4))
        kit.box("dr_blue_dark", x - 0.24, -0.17, 0.93, x + 0.24, 0.17, 0.95)
        kit.box("dr_steel", x - 0.03, -0.2, 0.7, x + 0.03, -0.18, 0.95)


def bus_shelter(kit):
    """BBMP/BMTC blue shelter: roof, name band, ad lightbox on top, rear ad + route panel, bench, twin bins."""
    L, y0, y1 = 7.4, -0.95, 0.9
    kit.box("dr_kerb", -L / 2 - 0.2, y0 - 0.1, 0, L / 2 + 0.2, y1 + 0.1, 0.12)  # plinth
    for x in (-L / 2 + 0.15, -0.9, L / 2 - 0.15):
        kit.box("dr_blue", x - 0.06, 0.62, 0.12, x + 0.06, 0.74, 2.6)
        kit.box("dr_blue", x - 0.05, -0.62, 0.12, x + 0.05, -0.52, 2.6)
    kit.box("dr_blue", -L / 2, y0, 2.6, L / 2, y1, 2.7)  # roof
    kit.box("dr_galv", -L / 2 + 0.05, y0 + 0.05, 2.7, L / 2 - 0.05, y1 - 0.05, 2.74)
    # name band (front fascia) + ad lightbox above it
    kit.box("dr_blue_dark", -L / 2, y0 - 0.02, 2.2, L / 2, y0 + 0.12, 2.6)
    kit.decal(kit.sign("shelter_band.png", SIGNS), (-L / 2, y0 - 0.03, 2.2), (L / 2, y0 - 0.03, 2.2), 0.4, emission=0.15)
    kit.box("dr_lightbox_back", -L / 2 + 0.1, -0.35, 2.74, L / 2 - 0.1, -0.05, 4.95)
    kit.box("dr_blue", -L / 2 + 0.05, -0.37, 2.72, L / 2 - 0.05, -0.03, 2.8)
    kit.box("dr_blue", -L / 2 + 0.05, -0.37, 4.9, L / 2 - 0.05, -0.03, 5.0)
    kit.decal(kit.sign("ad_kaapi.png", SIGNS), (-L / 2 + 0.15, -0.36, 2.82), (L / 2 - 0.15, -0.36, 2.82), 2.08, emission=0.5)
    kit.decal(kit.sign("ad_silks.png", SIGNS), (L / 2 - 0.15, -0.04, 2.82), (-L / 2 + 0.15, -0.04, 2.82), 2.08, emission=0.5)
    # rear panels: ad lightbox (right) and route table (left)
    kit.box("dr_lightbox_back", -0.8, 0.68, 0.5, 3.4, 0.8, 2.1)
    kit.decal(kit.sign("ad_silks.png", SIGNS), (-0.7, 0.66, 0.6), (3.3, 0.66, 0.6), 1.4, emission=0.4)
    kit.box("dr_white", -3.4, 0.7, 0.8, -1.9, 0.78, 2.2)
    kit.decal(kit.sign("route_panel.png", SIGNS), (-3.15, 0.69, 0.8), (-2.15, 0.69, 0.8), 1.4, emission=0.05)
    # steel bench
    kit.box("dr_blue", -3.2, 0.1, 0.45, 3.2, 0.55, 0.5)
    for x in (-3.0, 0.0, 3.0):
        kit.box("dr_steel", x - 0.03, 0.2, 0.12, x + 0.03, 0.26, 0.45)
    kit.segment("dr_blue", (-3.2, 0.6, 0.62), (3.2, 0.6, 0.62), 0.04, 0.04)
    with kit.at(L / 2 + 1.1, 0.2, 0):
        bbmp_bin(kit)


def _gantry_texture(lines):
    key = tuple("".join(ch for ch in s.lower() if ch.isalnum()) for s in lines)
    return GANTRY_TEX.get(key, "gantry_a.png")


def direction_sign(kit, lines=("Whitefield", "M G Road", "Koramangala"), span=10.5, clearance=5.6):
    """Blue BDA overhead direction gantry spanning half the road (x = 0 → span), sign facing −y.

    Kannada + English faces pre-rendered in Chrome (see GANTRY_TEX); unknown `lines` fall back
    to Whitefield / M G Road / Koramangala.
    """
    board_w = min(span - 1.0, 9.0)
    board_h = board_w / 5.0
    x0 = (span - board_w) / 2
    top = clearance + board_h
    for x in (0.0, span):
        kit.box("dr_concrete_pole", x - 0.35, -0.35, 0, x + 0.35, 0.35, 0.4)
        kit.cyl("dr_galv", x, 0.35, 0.4, 0.16, top + 0.2, segs=10, r_top=0.13)
    # two-chord truss with lacing
    for z in (clearance + board_h * 0.2, top - 0.05):
        kit.cyl("dr_galv", 0, 0.35, z, 0.07, span, segs=6, axis="X")
    n = 12
    for i in range(n):
        xa = span * i / n
        xb = span * (i + 1) / n
        za, zb = (clearance + board_h * 0.2, top - 0.05) if i % 2 == 0 else (top - 0.05, clearance + board_h * 0.2)
        kit.segment("dr_galv", (xa, 0.35, za), (xb, 0.35, zb), 0.04, 0.04)
    for x in (x0 + 0.4, x0 + board_w - 0.4):
        kit.segment("dr_galv_dark", (x, 0.05, top), (x, 0.35, top), 0.05, 0.05)
        kit.segment("dr_galv_dark", (x, 0.05, clearance + 0.1), (x, 0.35, clearance + 0.2), 0.05, 0.05)
    kit.box("dr_galv_dark", x0, -0.02, clearance, x0 + board_w, 0.05, top)
    kit.decal(kit.sign(_gantry_texture(lines), SIGNS), (x0, -0.03, clearance), (x0 + board_w, -0.03, clearance), board_h,
              emission=0.12, rough=0.5)
    hw, hh = 1.6, 0.4
    kit.box("dr_galv_dark", span / 2 - hw / 2, -0.02, top + 0.05, span / 2 + hw / 2, 0.05, top + 0.05 + hh)
    kit.decal(kit.sign("gantry_head.png", SIGNS), (span / 2 - hw / 2, -0.03, top + 0.05), (span / 2 + hw / 2, -0.03, top + 0.05),
              hh, emission=0.12, rough=0.5)


SIG_SCALE = 0.72  # 200 mm three-aspect heads: ~0.25 x 0.72 m housing on a 0.43 x 0.8 m backboard


def _signal_head(kit, x, y, z, active="red", k=SIG_SCALE):
    kit.box("dr_black", x - 0.17 * k, y - 0.12 * k, z - 0.5 * k, x + 0.17 * k, y + 0.12 * k, z + 0.5 * k)
    kit.box("dr_black", x - 0.3 * k, y - 0.1 * k, z - 0.55 * k, x + 0.3 * k, y - 0.08 * k, z + 0.55 * k)  # back plate
    for i, (col, name) in enumerate((("dr_sig_red", "red"), ("dr_sig_amber", "amber"), ("dr_sig_green", "green"))):
        zc = z + (0.32 - i * 0.32) * k
        mat = col if name == active else "dr_sig_off"
        m = Matrix.Translation((x, y - 0.13 * k, zc)) @ Matrix.Rotation(math.pi / 2, 4, "X")
        kit.cone(mat, m, 0.11 * k, 0.11 * k, 0.02, segs=10)
        kit.box("dr_black", x - 0.13 * k, y - 0.3 * k, zc + 0.1 * k, x + 0.13 * k, y - 0.12 * k, zc + 0.13 * k)  # visor


def traffic_signal(kit, arm=4.5):
    """Signal pole with a yellow/black striped base, an arm along +x, heads + countdown facing −y."""
    h = 5.6
    kit.box("dr_concrete_pole", -0.3, -0.3, 0, 0.3, 0.3, 0.3)
    stripes = 8
    for i in range(stripes):
        kit.cyl("dr_yellow" if i % 2 == 0 else "dr_black", 0, 0, 0.3 + i * 0.26, 0.11, 0.26, segs=10)
    kit.cyl("dr_galv_dark", 0, 0, 0.3 + stripes * 0.26, 0.1, h - 0.3 - stripes * 0.26, segs=10, r_top=0.085)
    tube(kit, "dr_galv_dark", [(0, 0, h - 0.4), (0.8, 0, h - 0.05), (arm, 0, h + 0.15)], [0.08, 0.07, 0.05], sides=6)
    for x in (arm * 0.62, arm - 0.1):
        kit.segment("dr_galv_dark", (x, 0, h + 0.1), (x, 0, h - 0.3), 0.04, 0.04)
        _signal_head(kit, x, 0, h - 0.3 - 0.4 * SIG_SCALE)
    _signal_head(kit, 0, -0.18, 3.2)
    kit.box("dr_black", -0.21, -0.36, 2.5, 0.21, -0.26, 2.78)  # countdown timer
    kit.box("dr_timer", -0.15, -0.37, 2.55, 0.15, -0.36, 2.73)


def sign_post(kit, variant=0):
    """Traffic-police sign on a galvanised post at the kerb edge: a 0.6 m no-stopping disc facing −y;
    variant 1 is a leaning, taller post with a blank tow-away plate under the disc and a poster on the pipe."""
    lean = 0.035 if variant else 0.0
    h = 2.55 if variant == 0 else 2.85
    top = (lean * h, 0.0, h)
    kit.segment("dr_galv", (0, 0, 0), top, 0.06, 0.06)
    kit.box("dr_concrete_pole", -0.12, -0.12, -0.02, 0.12, 0.12, 0.06)
    r = 0.3
    cx = top[0]
    kit.cyl("dr_galv_dark", cx, 0.02, h - 2 * r - 0.05, 0.012, 2 * r, segs=4)  # back clamp strip
    kit.decal(kit.sign("no_parking.png", SIGNS), (cx - r, -0.035, h - 2 * r), (cx + r, -0.035, h - 2 * r), 2 * r, rough=0.6)
    kit.cyl("dr_galv_dark", cx, 0.0, h - r, r * 0.98, 0.02, segs=16, axis="Y")  # disc back, behind the face
    if variant:
        kit.box("dr_white", cx - 0.25, -0.05, h - 2 * r - 0.42, cx + 0.25, -0.03, h - 2 * r - 0.08)
        kit.box("dr_redband", cx - 0.25, -0.052, h - 2 * r - 0.14, cx + 0.25, -0.05, h - 2 * r - 0.1)
        kit.decal(kit.sign(POSTERS[2], SIGNS), (-0.14, -0.04, 1.2), (0.14, -0.04, 1.2), 0.4, rough=0.8)


def bollards(kit, n=6, spacing=1.3):
    """Row of short black steel bollards along x, centred on the origin."""
    for i in range(n):
        x = (i - (n - 1) / 2) * spacing
        kit.cyl("dr_black", x, 0, 0, 0.08, 0.85, segs=8)
        kit.cyl("dr_black", x, 0, 0.85, 0.09, 0.05, segs=8, r_top=0.05)
        kit.cyl("dr_yellow", x, 0, 0.62, 0.083, 0.08, segs=8)


# ================================================================ two-wheelers ===
def scooter_row(kit, n=8, seed=0, spacing=1.08, angle=32.0):
    """Row of parked scooters and motorcycles along x at an angle, noses toward −y (people_vehicles, ≈ 2.2k tris each)."""
    rng = random.Random(seed + 2024)
    x = -(n - 1) * spacing / 2
    for i in range(n):
        if rng.random() < 0.08:  # a gap in the row
            x += spacing
            continue
        a = angle + rng.uniform(-4, 4)
        with kit.at(x + rng.uniform(-0.05, 0.05), rng.uniform(-0.15, 0.15), a):
            if rng.random() < 0.65:
                pv.scooter(kit, seed * 31 + i, rider=False)
            else:
                pv.motorcycle(kit, seed * 31 + i, rider=False)
            if rng.random() < 0.3:  # helmet left on the seat
                emit(kit, PEOPLE, ellipsoid_geom((0, 0.32, 0.86), (0.13, 0.15, 0.11), 8, 5),
                     col=rng.choice(("#1D1D1D", "#B3261E", "#E9E9E6", "#2F5DA8")))
        x += spacing


# ================================================================ people ===
N_PEDS, N_STAND, N_PAIRS = 28, 10, 5


def pedestrian(kit, seed=0, walking=None, pose=None):
    """Bengaluru pedestrian at the origin facing −y (props/people_vehicles.py character system, ≤ 1.2k tris).

    Outfits by seed: saree with pallu, salwar kameez with dupatta, kurta, jeans + tee/shirt, office wear, school
    uniforms, delivery-rider jacket. pose: walk | stand | talk | phone | phone_walk | sit; by default about 70 %
    walk (some on the phone), the rest stand or look at a phone.
    """
    if pose is None:
        rng = random.Random(seed * 101 + 3)
        walking = rng.random() < 0.7 if walking is None else walking
        r = rng.random()
        if walking:
            pose = "phone_walk" if r < 0.15 else "walk"
        else:
            pose = "phone" if r < 0.4 else "stand"
    return pv.person(kit, seed, pose=pose)


def talking_pair(kit, seed=0):
    """Two people chatting ~0.9 m apart across x, facing each other (one sometimes glancing at a phone)."""
    with kit.at(-0.45, 0.0, 90.0):
        pv.person(kit, seed, pose="talk")
    with kit.at(0.45, 0.0, -90.0):
        pv.person(kit, seed + 1, pose="phone" if seed % 3 == 0 else "talk")


# ================================================================ road frame ===
class RoadFrame:
    """Nearest-segment lookup on the centreline polyline: arc length, lateral offset, tangent."""

    def __init__(self, polyline):
        self.pts = [Vector((p[0], p[1])) for p in polyline]
        self.cum = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.cum.append(self.cum[-1] + (b - a).length)
        self.length = self.cum[-1]

    def locate(self, x, y):
        p = Vector((x, y))
        best = None
        for i, (a, b) in enumerate(zip(self.pts, self.pts[1:])):
            d = b - a
            L2 = max(d.length_squared, 1e-9)
            t = max(0.0, min(1.0, (p - a).dot(d) / L2))
            q = a + d * t
            dist = (p - q).length
            if best is None or dist < best[0]:
                tan = d.normalized()
                n = Vector((-tan.y, tan.x))
                best = (dist, self.cum[i] + t * d.length, (p - q).dot(n), tan)
        _, s, lat, tan = best
        return s, lat, tan

    def point(self, s, lat=0.0):
        s = max(0.0, min(self.length, s))
        for i in range(len(self.pts) - 1):
            if self.cum[i + 1] >= s or i == len(self.pts) - 2:
                a, b = self.pts[i], self.pts[i + 1]
                seg = max(self.cum[i + 1] - self.cum[i], 1e-9)
                tan = (b - a).normalized()
                q = a + (b - a) * ((s - self.cum[i]) / seg)
                n = Vector((-tan.y, tan.x))
                return q + n * lat, tan
        return self.pts[0], Vector((1, 0))


def face_centre_deg(tan, side):
    """Rotation (deg) turning local −y toward the centreline for an object on `side` (+1 left, −1 right)."""
    return math.degrees(math.atan2(side * tan.y, side * tan.x))


def heading_deg(dx, dy):
    """Rotation (deg) turning local −y (vehicle nose / walking direction) toward (dx, dy)."""
    return math.degrees(math.atan2(dx, -dy))


def _xy(entry):
    if isinstance(entry, dict):
        if "pos" in entry:
            return float(entry["pos"][0]), float(entry["pos"][1])
        return float(entry["x"]), float(entry["y"])
    return float(entry[0]), float(entry[1])


def _widths(info):
    w = info.get("widths", {}) or {}
    if isinstance(w, (int, float)):
        w = {"carriageway": float(w)}
    if isinstance(w, (list, tuple)):
        w = dict(zip(("carriageway", "median", "footpath"), w))
    cw = float(w.get("carriageway", w.get("road", 21.0)))
    med = float(w.get("median", 1.0))
    fp = float(w.get("footpath", 3.0))
    return cw, med, fp


# ================================================================ scatter ===
def _sources(kit, kerb):
    """Bake all repeated assets once; returns the key lists used by the scatter."""
    rain = _tree_sources(kit, kerb)  # {species: keys}; planted by plant_trees()
    source(kit, "light", lambda: street_light(kit))
    source(kit, "light2", lambda: street_light(kit, double=True))
    for v in range(3):
        source(kit, f"cpole_{v}", lambda v=v: cable_pole(kit, transformer=(v == 2), seed=v))
    source(kit, "shelter", lambda: bus_shelter(kit))
    source(kit, "bins", lambda: bbmp_bin(kit))
    source(kit, "bollards", lambda: bollards(kit, 5))
    # parked rows are instanced per vehicle below (N_PARKED / put_scooter_row)
    for v in range(N_PEDS):
        source(kit, f"ped_{v}", lambda v=v: pedestrian(kit, seed=v, walking=True))
    for v in range(N_STAND):
        source(kit, f"pstand_{v}", lambda v=v: pedestrian(kit, seed=40 + v, walking=False))
    for v in range(N_PAIRS):
        source(kit, f"pair_{v}", lambda v=v: talking_pair(kit, seed=60 + 2 * v))
    for v in range(3):  # seated on the bus-shelter bench (bench top 0.38 m above the plinth)
        source(kit, f"psit_{v}", lambda v=v: pv.person(kit, 80 + v, pose="sit", seat=0.38))
    for key, fn in _vehicle_builders(kit).items():
        source(kit, key, fn)
    source(kit, "signal", lambda: traffic_signal(kit))
    for v in range(2):
        source(kit, f"signpost_{v}", lambda v=v: sign_post(kit, v))
    # density pass: delivery riders waiting at the kerb, pedestrians stepping through traffic, and a
    # buried marker that registers pavement-parked vehicles as camera obstacles (district counts "dr_ped_*")
    for v in range(N_DELIVERY):
        source(kit, f"ped_dlv_{v}", lambda v=v: pv.person(kit, 700 + v, pose="phone" if v % 2 else "stand", outfit="delivery"))
    for v in range(N_PARKED):  # single parked two-wheelers, instanced into rows (a baked row costs ~160 KB)
        source(kit, f"pk2w_{v}", lambda v=v: (pv.scooter if v < 5 else pv.motorcycle)(kit, 800 + v, rider=False))
    for v, col in enumerate(("#1D1D1D", "#B3261E", "#E9E9E6")):
        source(kit, f"helmet_{v}", lambda col=col: emit(kit, PEOPLE, ellipsoid_geom((0, 0.32, 0.86), (0.13, 0.15, 0.11), 8, 5),
                                                         col=col))
    source(kit, "ped_mark", lambda: emit(kit, PEOPLE, ([(0, 0, -0.4), (0.01, 0, -0.4), (0, 0.01, -0.4)], [(0, 1, 2)]),
                                             col="#000000"))
    return rain


N_DELIVERY = 3
N_PARKED = 8


def put_scooter_row(kit, rng, x, y, rot, z, n, spacing=1.08, angle=32.0):
    """Row of parked two-wheelers like scooter_row(), but as linked duplicates of single-vehicle sources."""
    with kit.at(x, y, rot):
        px = -(n - 1) * spacing / 2
        for _ in range(n):
            if rng.random() > 0.08:
                a = angle + rng.uniform(-4, 4)
                qx, qy = px + rng.uniform(-0.05, 0.05), rng.uniform(-0.15, 0.15)
                put(kit, f"pk2w_{rng.randrange(N_PARKED)}", qx, qy, a, z=z)
                if rng.random() < 0.3:
                    put(kit, f"helmet_{rng.randrange(3)}", qx, qy, a, z=z)
            px += spacing


CAR_KEYS = tuple(f"car_{i}" for i in range(10))
# Rider seeds are hand-picked from people_vehicles._rider_spec so the traffic reads as a city mix, not a
# delivery fleet: 1 of 13 riders in a delivery jacket + box (was 4 of 13), the rest office wear, jeans,
# salwar / kurta, shirts; ~1 in 3 carries a pillion (two side-saddle). Same variant count as before (web budget).
# Round 4: +2 pillion variants (ref_02: most bikes carry two) -> ~45 % of two-wheelers carry a pillion.
SCOOTER_RIDERS = ((502, False), (505, False), (507, "side"), (512, True), (521, False), (523, "side"), (531, False),
                  (533, False), (550, "side"))
BIKE_RIDERS = ((516, True), (529, False), (537, False), (540, False), (555, True), (547, True))
TWO_WHEEL_KEYS = tuple(f"scooter_r{i}" for i in range(len(SCOOTER_RIDERS))) + tuple(
    f"bike_r{i}" for i in range(len(BIKE_RIDERS)))
AUTO_KEYS = ("auto_0", "auto_1", "auto_2", "auto_3", "auto_4")  # five liveries / hood wear, never a cloned file
AUTO_SEEDS = (400, 403, 406, 402, 401)  # green+yellow, black+yellow, green+yellow, black+yellow, green+black
AUTO_PARKED_KEYS = ("auto_parked", "auto_parked_1")


def _vehicle_builders(kit):
    """Traffic and parked vehicles from props/people_vehicles.py (generic, unbadged), keyed for source()."""
    out = {}
    cars = (("hatch", "#E9E9E4"), ("sedan", "#A7ABAE"), ("hatch", "#A31E23"), ("suv", "#E9E9E4"), ("sedan", "#6B6F73"),
            ("hatch", "#23407A"), ("suv", "#17181A"), ("hatch", "#A7ABAE"), ("hatch", "#D8A21E"), ("hatch", "#6D1A22"))
    # car_8 is the yellow hatch of ref_03 (was a second white sedan)
    for i, (body, paint) in enumerate(cars):
        out[f"car_{i}"] = lambda i=i, body=body, paint=paint: pv.car(kit, 300 + i, body, paint)
    for i, s in enumerate(AUTO_SEEDS):
        out[f"auto_{i}"] = lambda s=s: pv.auto_rickshaw(kit, s)
    for key, s in zip(AUTO_PARKED_KEYS, (410, 405)):  # parked: green, black (seeds -> livery)
        out[key] = lambda s=s: pv.auto_rickshaw(kit, s, driver=False)
    for i, (s, pil) in enumerate(SCOOTER_RIDERS):
        out[f"scooter_r{i}"] = lambda s=s, pil=pil: pv.scooter(kit, s, rider=True, pillion=pil)
    for i, (s, pil) in enumerate(BIKE_RIDERS):
        out[f"bike_r{i}"] = lambda s=s, pil=pil: pv.motorcycle(kit, s, rider=True, pillion=pil)
    out["bus"] = lambda: pv.bus(kit, 0)
    out["bus_1"] = lambda: pv.bus(kit, 2)
    return out


def dress_avenue(kit, avenue_info, seed=0):
    """Scatter trees, lights, cable poles + spans, bus stops, gantries, signals, parking and traffic.

    Returns a dict of counts. See the module docstring for the `avenue_info` contract.
    """
    _materials(kit)
    rng = random.Random(seed * 7 + 1)
    road = RoadFrame(avenue_info["polyline"])
    cw, med, fp = _widths(avenue_info)
    kerb = med / 2 + cw / 2  # centreline → kerb
    fz = float(avenue_info.get("footpath_z", 0.15))
    rz = float(avenue_info.get("road_z", 0.0))
    rain = _sources(kit, kerb)
    counts = {}

    def bump(k):
        counts[k] = counts.get(k, 0) + 1

    def side_of(x, y):
        s, lat, tan = road.locate(x, y)
        return s, lat, tan, (1 if lat >= 0 else -1)

    stops = [(*_xy(e),) for e in avenue_info.get("bus_stop_spots", [])]
    stop_s = []
    # ---- bus stops: shelter + bins + waiting people; one bus pulled in ----
    for i, (x, y) in enumerate(stops):
        s, lat, tan, side = side_of(x, y)
        rot = face_centre_deg(tan, side)
        put(kit, "shelter", x, y, rot, z=fz)
        stop_s.append((s, side))
        bump("bus_shelter")
        with kit.at(x, y, rot):
            for bx in rng.sample((-2.4, -1.5, 0.6, 1.5, 2.4), rng.randint(1, 2)):
                put(kit, f"psit_{rng.randrange(3)}", bx, 0.3, rng.uniform(-8, 8), z=fz + 0.12)
                bump("pedestrian")
            for k in range(rng.randint(3, 5)):
                px, py = rng.uniform(-3.2, 3.2), rng.uniform(-1.4, 0.2)
                put(kit, f"pstand_{rng.randrange(N_STAND)}", px, py, rng.uniform(-40, 40) + rng.choice((0, 0, 90, -90)), z=fz + 0.12)
                bump("pedestrian")
        if i == 0:
            p, t = road.point(s - 2.0, side * (kerb - 1.6))
            d = t * side
            put(kit, "bus", p.x, p.y, heading_deg(d.x, d.y), z=rz)
            bump("bus")

    def near_stop(s, side, r):
        return any(abs(s - ss) < r and side == sd for ss, sd in stop_s)

    def clear_of_stops(x, y, half=4.5):
        """Slide a footpath object along the kerb until it is past the end of any shelter."""
        s, lat, _, side = side_of(x, y)
        for ss, sd in stop_s:
            if sd == side and abs(s - ss) < half:
                s = ss + math.copysign(half + 0.3, s - ss)
                p, _ = road.point(s, lat)
                return p.x, p.y
        return x, y

    gantry_at = [(road.length * frac, side) for frac, side in ((0.62, 1), (0.28, -1))[: 1 + (road.length > 120)]]
    # ---- trees: mixed species, irregular gaps (see plant_trees) ----
    del rain
    for k, n in plant_trees(kit, avenue_info, road, fz, kerb, seed=seed, clear=clear_of_stops,
                            tall_only=[gs for gs, _ in gantry_at]).items():
        counts[k] = counts.get(k, 0) + n
    # ---- poles: lights and cable poles alternate; spans between consecutive cable poles ----
    cable_by_side = {1: [], -1: []}
    for i, e in enumerate(avenue_info.get("pole_spots", [])):
        x, y = clear_of_stops(*_xy(e))
        s, lat, tan, side = side_of(x, y)
        rot = face_centre_deg(tan, side)
        if i % 2 == 0:
            put(kit, "light", x, y, rot, z=fz)
            bump("street_light")
        else:
            v = rng.choice((0, 0, 1, 1, 2))
            put(kit, f"cpole_{v}", x, y, rot, z=fz)
            cable_by_side[side].append((s, x, y, rot))
            bump("cable_pole")

    def attach(x, y, rot, kind):
        m = Matrix.Translation((x, y, fz)) @ Matrix.Rotation(math.radians(rot), 4, "Z")
        return [tuple(m @ Vector(p)) for p in pole_attach(kind)]

    n_span = 0
    for side, poles in cable_by_side.items():
        poles.sort()
        for (s0, x0, y0, r0), (s1, x1, y1, r1) in zip(poles, poles[1:]):
            if s1 - s0 > 60:
                continue
            for pa, pb in zip(attach(x0, y0, r0, "power"), attach(x1, y1, r1, "power")):
                cable_span(kit, pa, pb, sag=0.3, n=1, seed=n_span, radius=0.009)
            ca, cb = attach(x0, y0, r0, "cable")[0], attach(x1, y1, r1, "cable")[0]
            cable_span(kit, ca, cb, sag=rng.uniform(1.0, 1.9), n=rng.randint(10, 18), seed=n_span, spread=0.34)
            _span_clutter(kit, ca, cb, rng)
            n_span += 1
    # a few bundles cross the road between facing poles
    left, right = cable_by_side[1], cable_by_side[-1]
    for k, (s0, x0, y0, r0) in enumerate(left):
        if not right:
            continue
        s1, x1, y1, r1 = min(right, key=lambda q: abs(q[0] - s0))
        if abs(s1 - s0) < 30:
            cable_span(kit, attach(x0, y0, r0, "cable")[0], attach(x1, y1, r1, "cable")[0],
                       sag=rng.uniform(1.0, 1.6), n=rng.randint(6, 12), seed=100 + k, spread=0.3)
            n_span += 1
    counts["cable_spans"] = n_span
    # ---- median lights ----
    if med >= 0.8:
        s = rng.uniform(8, 20)
        while s < road.length - 5:
            p, t = road.point(s)
            put(kit, "light2", p.x, p.y, face_centre_deg(t, 1), z=rz + 0.28)
            bump("median_light")
            s += 34.0
    # ---- parking: diagonal scooter rows, parallel car rows along the kerb, the odd auto ----
    taken = {1: [], -1: []}
    staged = _pin_life(kit, road, kerb, med, fp, fz, rz, taken, bump)  # what each reference photo shows there

    def free(s_, side_, half):
        return not near_stop(s_, side_, 9) and not any(a - half < s_ < b + half for a, b in taken[side_])

    for e in avenue_info.get("parking_slots", []):
        x, y = _xy(e)
        s, lat, tan, side = side_of(x, y)
        if not free(s, side, 0.0):
            continue
        rot = face_centre_deg(tan, side)
        along = rot + (90 if side > 0 else -90)  # parked facing the direction of traffic on this side
        roll = rng.random()
        if roll < 0.48:
            put_scooter_row(kit, rng, x, y, rot + rng.uniform(-5, 5), rz, 6 + rng.randrange(3))
            taken[side].append((s - 4.9, s + 4.9))  # rows are up to 8 × 1.08 m long
            bump("scooter_row")
        elif roll < 0.9:  # a row of 2–4 cars nose to tail against the kerb
            s_k, placed = s, 0
            for key in rng.sample(CAR_KEYS, rng.randint(2, 4)):  # never two identical cars nose to tail
                if s_k > road.length - 3 or not free(s_k, side, 2.4):
                    break
                p, t = road.point(s_k, side * (kerb - 1.05 - rng.uniform(0.0, 0.15)))
                put(kit, key, p.x, p.y, along + rng.uniform(-3, 3), z=rz)
                bump("parked_car")
                placed += 1
                s_k += rng.uniform(4.7, 5.4)
            if placed:
                taken[side].append((s - 2.4, s_k - 2.4))
        else:
            # an auto stand: one to three waiting, mixed liveries, parked nose-out at odd angles, not in a file
            n_auto = rng.randint(1, 3)
            for k in range(n_auto):
                p, t = road.point(s + k * rng.uniform(1.9, 3.2), side * (kerb - rng.uniform(0.75, 1.3)))
                skew = rng.choice((0.0, 0.0, 1.0)) * side * rng.uniform(18, 38)
                put(kit, rng.choice(AUTO_PARKED_KEYS), p.x, p.y, along + skew + rng.uniform(-6, 6), z=rz)
                bump("parked_auto")
            taken[side].append((s - 1.5, s + 3.2 * n_auto + 1.5))
    # ---- pedestrians on the footpaths: walkers, chatting pairs, people on their phones ----
    for side in (1, -1):
        s = rng.uniform(2, 5)
        while s < road.length - 2:
            lat0 = side * (kerb + rng.uniform(0.9, fp - 0.5))
            r = rng.random()
            if r < 0.14:
                p, t = road.point(s, lat0)
                put(kit, f"pair_{rng.randrange(N_PAIRS)}", p.x, p.y, math.degrees(math.atan2(t.y, t.x)) + rng.uniform(-30, 30),
                    z=fz)
                put(kit, "ped_mark", p.x, p.y, 0.0, z=fz)  # camera-obstacle marker (district collects dr_ped_*)
                counts["pedestrian"] = counts.get("pedestrian", 0) + 2
            elif r < 0.26:
                p, t = road.point(s, lat0)
                put(kit, f"pstand_{rng.randrange(N_STAND)}", p.x, p.y, rng.uniform(0, 360), z=fz)
                put(kit, "ped_mark", p.x, p.y, 0.0, z=fz)
                bump("pedestrian")
            else:
                group = rng.choice((1, 1, 2, 2, 3, 3, 4))
                direction = rng.choice((1, -1))
                for g in range(group):
                    p, t = road.point(s + g * rng.uniform(-0.3, 0.3), lat0 + side * g * 0.55)
                    d = t * direction
                    put(kit, f"ped_{rng.randrange(N_PEDS)}", p.x, p.y, heading_deg(d.x, d.y) + rng.uniform(-10, 10), z=fz)
                    bump("pedestrian")
            s += rng.uniform(2.5, 6.5)  # round 4: ~2x the walkers (ref_02 / ref_14 footpaths are busy)
        # people spilling onto the road edge where parking and clutter block the path
        for _ in range(int(road.length / 22)):
            p, t = road.point(rng.uniform(10, road.length - 10), side * (kerb - rng.uniform(0.3, 1.9)))
            d = t * rng.choice((1, -1))
            put(kit, f"ped_{rng.randrange(N_PEDS)}", p.x, p.y, heading_deg(d.x, d.y) + rng.uniform(-15, 15), z=rz)
            bump("pedestrian")
    _pavement_life(kit, road, avenue_info, rng, kerb, fp, fz, rz, near_stop, taken, bump)
    # ---- moving traffic (keep left: side +1 moves along +tangent) ----
    # ref_02 / ref_26 mix at mid-day: two-wheelers ~40 %, cars ~33 %, autos ~20 %, buses ~7 %, spaced with
    # real gaps and the odd empty stretch; small 2-3 bike clusters (not 4-6 bike clone platoons), queues
    # tighten only on the approach to a signal.
    junction_s = [road.locate(*_xy(j))[0] for j in (avenue_info.get("junctions") or [])]
    lanes = [(1, med / 2 + 1.8), (1, med / 2 + 5.3), (-1, med / 2 + 1.8), (-1, med / 2 + 5.3)]
    big = list(staged)  # (side, s, lateral, half length, half width) of every moving vehicle: weaving bikes never clip

    def overlaps(side_, s_, lat_, hl=1.0, hw=0.45):
        return any(sd == side_ and abs(s_ - bs) < bl + hl and abs(lat_ - bt) < bw + hw for sd, bs, bt, bl, bw in big)

    def extent(key):
        if key.startswith("bus"):
            return 6.1, 1.35
        if key in CAR_KEYS:
            return 2.3, 0.95
        if key in AUTO_KEYS:
            return 1.45, 0.7
        return 1.0, 0.45

    for side, off in lanes:
        s = rng.uniform(2, 12)
        outer = off > med / 2 + 3  # the kerb-side lane: two-wheelers and autos weave here, cars keep inside
        while s < road.length - 6:
            # within 35 m before a stop line (traffic on `side` moves along side * tangent) the queue packs up
            queue = any(0 < side * (js - s) < 35 for js in junction_s)
            tight = 0.55 if queue else 1.0
            if not queue and rng.random() < 0.07:  # an open stretch of empty lane
                s += rng.uniform(10, 26)
                continue
            r = rng.random()
            if r < 0.2:  # a swarm of two to five bikes riding abreast / staggered (two-wheelers ~60 % of traffic)
                d = road.point(s, 0.0)[1] * side
                depth = rng.uniform(2.0, 6.0)
                for _ in range(rng.randint(2, 5)):
                    sq, lq = s + rng.uniform(0, depth), off + rng.uniform(-1.3, 1.3)
                    if overlaps(side, sq, lq):
                        continue
                    big.append((side, sq, lq, 1.0, 0.45))
                    q, _ = road.point(sq, side * lq)
                    put(kit, rng.choice(TWO_WHEEL_KEYS), q.x, q.y, heading_deg(d.x, d.y) + rng.uniform(-6, 6), z=rz)
                    bump("vehicle")
                s += (depth + rng.uniform(3.0, 7.0)) * tight
                continue
            if r < 0.5 or (outer and r < 0.62):
                key, gap = rng.choice(TWO_WHEEL_KEYS), rng.uniform(2.2, 5.5)
                jitter = rng.uniform(-1.3, 1.3)
            elif r < 0.76:
                key, gap, jitter = rng.choice(CAR_KEYS), rng.uniform(6.5, 12.0), rng.uniform(-0.4, 0.4)
            elif r < 0.93 or not outer:
                key, gap, jitter = rng.choice(AUTO_KEYS), rng.uniform(5.0, 10.0), rng.uniform(-0.7, 0.7)
            else:
                key, gap, jitter = rng.choice(("bus", "bus_1")), rng.uniform(16.0, 22.0), 0.0
            hl, hw = extent(key)
            if overlaps(side, s, off + jitter, hl, hw):
                s += 2.0
                continue
            big.append((side, s, off + jitter, hl, hw))
            p, t = road.point(s, side * (off + jitter))
            d = t * side
            yaw = rng.uniform(-3, 3) if key not in TWO_WHEEL_KEYS else rng.uniform(-6, 6)
            put(kit, key, p.x, p.y, heading_deg(d.x, d.y) + yaw, z=rz)
            bump("vehicle")
            sq, lq = s + rng.uniform(-1.5, 1.5), off + jitter + rng.choice((-1.1, 1.1))
            if key in TWO_WHEEL_KEYS and rng.random() < 0.35 and not overlaps(side, sq, lq):  # a second bike alongside
                big.append((side, sq, lq, 1.0, 0.45))
                q, _ = road.point(sq, side * lq)
                put(kit, rng.choice(TWO_WHEEL_KEYS), q.x, q.y, heading_deg(d.x, d.y) + rng.uniform(-5, 5), z=rz)
                bump("vehicle")
            s += gap * tight
    # ---- direction gantries over each carriageway ----
    span = kerb - med / 2
    gantry_sets = (("Whitefield", "M G Road", "Koramangala"), ("Domlur", "Old Airport Road", "Indiranagar"))
    for gi, (gs, side) in enumerate(gantry_at):
        key = f"gantry_{gi}_{span:.1f}"
        source(kit, key, lambda gi=gi: direction_sign(kit, gantry_sets[gi], span=span))
        p, t = road.point(gs, side * kerb)
        tt = t * side
        put(kit, key, p.x, p.y, math.degrees(math.atan2(-tt.x, tt.y)), z=fz)
        bump("gantry")
    # ---- signals at junctions (default: both ends) ----
    junctions = avenue_info.get("junctions") or [tuple(road.pts[0]), tuple(road.pts[-1])]
    for jx, jy in junctions:
        js, _, _ = road.locate(jx, jy)
        for side in (1, -1):
            s_sig = js - side * 10.0  # before the stop line for traffic on this side (moving side·tangent)
            if not 0.0 <= s_sig <= road.length:
                continue
            p, t = road.point(s_sig, side * (kerb + 0.5))
            tt = t * side
            put(kit, "signal", p.x, p.y, math.degrees(math.atan2(-tt.x, tt.y)), z=fz)
            bump("signal")
    # ---- bollards outside a couple of forecourts ----
    for _ in range(max(1, int(road.length / 80))):
        side = rng.choice((1, -1))
        p, t = road.point(rng.uniform(15, road.length - 15), side * (kerb + fp - 0.25))
        put(kit, "bollards", p.x, p.y, face_centre_deg(t, side), z=fz)
        bump("bollards")
    return counts


def _pin_life(kit, road, kerb, med, fp, fz, rz, taken, bump):
    """Round 4: stage what each reference photo shows at its critic pin (district.CRITIC_PINS), in the street's own
    terms, so the spot reads like the real one from any camera: the ref_02 two-wheeler swarm (pillions, two riders
    coming the wrong way up the kerb lane), the ref_26 hatchbacks parked on the shoulder with a passer-by at the
    lens, the ref_14 cars nosed onto the pavement, bike row and crowd outside the lit shops, the ref_09 scooter
    passing a group at the shopfront. Own RNG so the rest of the scatter is unchanged. Returns moving-vehicle
    extents [(side, s, lateral, half length, half width)] for the lane scatter to avoid."""
    rng = random.Random(4242)
    moving = []
    lane_in, lane_out = med / 2 + 1.8, med / 2 + 5.3

    def pin(name):
        p = critic_pin(name)
        if p is None:
            return None
        ex, ey, dx, dy, _ = p
        s0, lat0, tan = road.locate(ex, ey)
        if abs(lat0) > kerb + fp + 8 or not 5 < s0 < road.length - 5:
            return None  # the pin is not on this stretch (crop / test avenue)
        g = 1 if dx * tan.x + dy * tan.y >= 0 else -1
        return s0, lat0, g, (1 if lat0 >= 0 else -1), (dx, dy)

    def place(key, s_, lat_, heading, z, yaw=0.0, force=False):
        """heading +1 / -1: along / against +tangent; a (dx, dy) tuple: that world direction."""
        q, t = road.point(s_, lat_)
        d = t * heading if isinstance(heading, (int, float)) else Vector(heading)
        return put(kit, key, q.x, q.y, heading_deg(d.x, d.y) + yaw, z=z, force=force)

    def rider(s_, side_, lat_abs, heading, key=None):
        k = key or rng.choice(TWO_WHEEL_KEYS)
        if place(k, s_, side_ * lat_abs, heading, rz, rng.uniform(-7, 7)):
            moving.append((side_, s_, lat_abs, 1.0, 0.45))
            bump("vehicle")

    def walker(s_, lat_, heading, key=None):
        if place(key or f"ped_{rng.randrange(N_PEDS)}", s_, lat_, heading, fz, rng.uniform(-12, 12)):
            bump("pedestrian")

    def group(s_, lat_, n):
        cx, _ = road.point(s_, lat_)
        r = 0.45 + 0.08 * n
        a0 = rng.uniform(0, math.tau)
        for i in range(n):
            a = a0 + i * math.tau / n + rng.uniform(-0.3, 0.3)
            px, py = cx.x + r * math.cos(a), cx.y + r * math.sin(a)
            key = f"pstand_{rng.randrange(N_STAND)}" if rng.random() < 0.75 else f"ped_{rng.randrange(N_PEDS)}"
            if put(kit, key, px, py, heading_deg(cx.x - px, cx.y - py) + rng.uniform(-25, 25), z=fz):
                bump("pedestrian")

    # ---- ref_02: east footpath at midday; the kerb lane full of bikes, most with a pillion ----
    p = pin("crit_02")
    if p:
        s0, lat0, g, cs, _ = p
        legal = cs  # traffic on side cs moves along cs * tangent
        for a, lat_abs in ((10.5, lane_out + 1.2), (13.0, lane_out - 0.6), (15.5, lane_out + 0.4), (19.0, lane_in + 0.8),
                           (23.0, lane_out - 1.0), (27.0, lane_out + 1.4)):
            rider(s0 + g * a, cs, lat_abs, legal, rng.choice(TWO_WHEEL_KEYS[:4] + TWO_WHEEL_KEYS[-3:]))
        for a in (12.0, 17.5):  # two coming the wrong way up the kerb lane, as they do
            rider(s0 + g * a, cs, kerb - 2.4 + rng.uniform(-0.3, 0.3), -legal)
        for a, key in ((31.0, "car_0"), (37.0, "auto_1")):  # the white hatch and an auto behind the bikes
            if place(key, s0 + g * a, cs * (lane_in + 0.3), legal, rz, rng.uniform(-2, 2)):
                moving.append((cs, s0 + g * a, lane_in + 0.3, 2.3, 0.95))
                bump("vehicle")
        for a in (7.0, 10.0, 15.0, 21.0):  # walkers on the footpath ahead, both ways
            walker(s0 + g * a, cs * (kerb + rng.uniform(1.2, fp - 0.6)), rng.choice((g, -g)))
    # ---- ref_26: east parking shoulder; hatchbacks along the kerb, a passer-by right at the lens ----
    p = pin("crit_26")
    if p:
        s0, lat0, g, cs, _ = p
        along = cs  # parked facing the traffic on their side
        for a, key in ((8.5, "car_2"), (14.2, "car_6"), (19.8, "car_9")):
            s_ = s0 + g * a
            if place(key, s_, cs * (kerb - 1.05), along, rz, rng.uniform(-2, 2), force=True):
                bump("parked_car")
        taken[cs].append((min(s0 + g * 6, s0 + g * 23), max(s0 + g * 6, s0 + g * 23)))
        walker(s0 + g * 5.0, cs * (kerb - 0.1), g, "ped_3")  # cut by the left edge of the frame, as in the ref
        walker(s0 + g * 11.0, cs * (kerb + 1.6), -g)
        rider(s0 + g * 24.0, cs, lane_out - 0.4, cs)
    # ---- ref_14: west footpath at night; cars nosed onto the pavement, a bike row, a crowd at the shops ----
    p = pin("crit_14")
    if p:
        s0, lat0, g, cs, _ = p
        for a, key, ang in ((13.0, "car_1", 62.0), (18.5, "car_7", 70.0)):
            s_ = s0 + g * a
            q, t = road.point(s_, cs * (kerb + 0.7))
            nrm = Vector((-t.y, t.x)) * cs  # towards the buildings
            d = nrm * math.cos(math.radians(90 - ang)) + t * g * math.sin(math.radians(90 - ang))
            if put(kit, key, q.x, q.y, heading_deg(d.x, d.y), z=fz - 0.06):
                for ds in (-1.2, 0.0, 1.2):
                    q2, _ = road.point(s_ + ds, cs * (kerb + 0.7))
                    put(kit, "ped_mark", q2.x, q2.y, 0.0, z=fz)
                bump("pavement_car")
        q, t = road.point(s0 + g * 8.5, cs * (kerb + 0.95))
        put_scooter_row(kit, rng, q.x, q.y, face_centre_deg(t, cs) + rng.uniform(-6, 6), fz, 5, spacing=0.85, angle=62.0)
        put(kit, "ped_mark", q.x, q.y, 0.0, z=fz)
        group(s0 + g * 16.0, cs * (kerb + fp - 1.1), 4)
        group(s0 + g * 24.0, cs * (kerb + fp - 0.9), 3)
        for a in (6.5, 9.5, 20.0, 27.0):
            walker(s0 + g * a, cs * (kerb + rng.uniform(1.6, fp - 1.2)), rng.choice((g, -g, -g)))
    # ---- ref_09: across the road to the shopfront; a scooter passing a group outside the shop ----
    p = pin("crit_09")
    if p:
        s0, lat0, g, cs, (dx, dy) = p
        look = Vector((road.point(s0, lat0)[0].x + dx * 30, road.point(s0, lat0)[0].y + dy * 30))
        st, _, _ = road.locate(look.x, look.y)
        fs = -cs  # the far side
        rider(st + 4.8, fs, lane_out + 1.0, fs, "scooter_r3")
        group(st - 1.8, fs * (kerb + fp * 0.55), 5)
        q, t = road.point(st + 2.6, fs * (kerb + 0.9))
        put_scooter_row(kit, rng, q.x, q.y, face_centre_deg(t, fs), fz, 3, spacing=0.9, angle=65.0)
        walker(st - 6.0, fs * (kerb + 1.5), 1)
        walker(st + 7.5, fs * (kerb + 2.2), -1)
    return moving


def _pavement_life(kit, road, info, rng, kerb, fp, fz, rz, near_stop, taken, bump):
    """Density pass on the footpaths and the road edge (Bengaluru, ~x3 the tidy default):

    - scooter rows and the odd car parked right up ON the pavement
    - delivery riders waiting at the kerb beside their scooters
    - pedestrians stepping through the traffic between the parked cars and the median
    Everything here is a linked duplicate of a baked source; a buried "ped_mark" under each parked vehicle
    registers it with district.py's camera-obstacle pass (it collects "dr_ped_*" placements).
    """
    blockers = [_xy(e) for e in info.get("tree_pits", [])] + [_xy(e) for e in info.get("pole_spots", [])]
    blockers += [_xy(e) for e in info.get("bus_stop_spots", [])]

    def clear(x, y, r):
        return all(math.hypot(x - bx, y - by) > r for bx, by in blockers)

    L = road.length
    for side in (1, -1):
        # pavement parking: every 8-24 m a ragged scooter cluster on the verge / path, or a car mounted on
        # the kerb (ref_02, ref_14: two-wheelers are parked on almost every stretch of footpath)
        s = rng.uniform(6, 20)
        while s < L - 10:
            if near_stop(s, side, 12):
                s += 10
                continue
            p, t = road.point(s, side * (kerb + rng.uniform(0.9, 1.4)))
            rot = face_centre_deg(t, side)
            if rng.random() < 0.82:
                n2w = rng.choice((1, 2, 2, 3, 3, 4, 5, 6))
                if clear(p.x, p.y, 1.2 + 0.4 * n2w):
                    put_scooter_row(kit, rng, p.x, p.y, rot + rng.uniform(-10, 10), fz, n2w, spacing=rng.uniform(0.8, 1.05),
                                    angle=rng.uniform(50.0, 80.0))
                    put(kit, "ped_mark", p.x, p.y, 0.0, z=fz)
                    bump("pavement_scooters")
            else:
                p, t = road.point(s, side * (kerb + 0.75))
                if clear(p.x, p.y, 3.4) and not any(a - 3 < s < b + 3 for a, b in taken[side]):
                    along = rot + (90 if side > 0 else -90)
                    put(kit, rng.choice(CAR_KEYS), p.x, p.y, along + rng.uniform(-6, 6), z=fz - 0.06)
                    for ds in (-1.8, 0.0, 1.8):  # markers along the whole body, not just its centre
                        q, _ = road.point(s + ds, side * (kerb + 0.75))
                        put(kit, "ped_mark", q.x, q.y, 0.0, z=fz)
                    bump("pavement_car")
            s += rng.uniform(8, 24)
        # no-parking / no-stopping signs on posts at the kerb edge every 40-80 m
        s = rng.uniform(10, 40)
        while s < L - 10:
            p, t = road.point(s, side * (kerb + 0.35))
            if clear(p.x, p.y, 1.2) and not near_stop(s, side, 6):
                put(kit, f"signpost_{rng.randrange(2)}", p.x, p.y, face_centre_deg(t, side) + side * 90 + rng.uniform(-12, 12),
                    z=fz)
                bump("sign_post")
            s += rng.uniform(40, 80)
        # the odd delivery rider waiting by the kerb (outside the cafés); sparse, so they don't read as a fleet
        s = rng.uniform(30, 90)
        while s < L - 10:
            if not near_stop(s, side, 10):
                p, t = road.point(s, side * (kerb + 0.55))
                if clear(p.x, p.y, 1.6):
                    rot = face_centre_deg(t, side)
                    with kit.at(p.x, p.y, rot):
                        for k in range(rng.choice((1, 1, 2))):
                            put(kit, f"ped_dlv_{rng.randrange(N_DELIVERY)}", k * 0.8 - 0.4, rng.uniform(-0.2, 0.4),
                                rng.uniform(0, 360), z=fz)
                            bump("delivery_rider")
            s += rng.uniform(110, 200)
    # pedestrians crossing mid-block: stepping out between parked cars, waiting at the lane line, on the median
    s = rng.uniform(10, 30)
    while s < L - 10:
        side = rng.choice((1, -1))
        n = rng.randint(1, 3)
        lat = side * rng.uniform(1.0, kerb - 0.8)
        for k in range(n):
            p, t = road.point(s + k * rng.uniform(0.5, 0.9), lat + k * rng.uniform(-0.4, 0.4))
            nx, ny = -t.y * side, t.x * side  # towards the far side
            put(kit, f"ped_{rng.randrange(N_PEDS)}", p.x, p.y, heading_deg(nx, ny) + rng.uniform(-20, 20),
                z=rz + (0.28 if abs(lat) < 1.0 else 0.0))
            bump("pedestrian")
        s += rng.uniform(18, 40)


# ================================================================ preview ===
def _test_avenue(kit, length=160.0, cw=21.0, med=1.8, fp=4.0, seed=3):
    """Flat straight avenue along y (−length/2 … +length/2); returns avenue_info."""
    rng = random.Random(seed)
    L = length / 2
    hm = med / 2
    kerb = hm + cw / 2
    lane_edge = hm + 7.0
    for sx in (-1, 1):
        a, b = sorted((sx * hm, sx * kerb))
        kit.box("dr_road", a, -L, -0.05, b, L, 0.0)
        for off in (hm + 1.75, hm + 5.25):  # tyre-darkened wheel paths
            for w in (-0.9, 0.9):
                x = sx * (off + w)
                kit.box("dr_road_dark", x - 0.35, -L, 0.0, x + 0.35, L, 0.002)
        y = -L
        while y < L:  # transverse joints of the white-topped slab
            kit.box("dr_road_dark", a, y, 0.0, b, y + 0.04, 0.003)
            y += 4.5
        x = sx * (hm + 3.5)
        y = -L
        while y < L - 3:
            kit.box("dr_marking", x - 0.07, y, 0.0, x + 0.07, y + 3.0, 0.004)
            y += 7.5
        for xe in (sx * (hm + 0.2), sx * lane_edge):
            kit.box("dr_marking", xe - 0.07, -L, 0.0, xe + 0.07, L, 0.004)
        # kerb, red earth verge, footpath pavers, forecourt
        k0, k1 = sorted((sx * kerb, sx * (kerb + 0.2)))
        kit.box("dr_kerb", k0, -L, 0.0, k1, L, 0.18)
        v0, v1 = sorted((sx * (kerb + 0.2), sx * (kerb + 1.2)))
        kit.box("dr_earth", v0, -L, 0.0, v1, L, 0.12)
        f0, f1 = sorted((sx * (kerb + 1.2), sx * (kerb + fp)))
        kit.box("dr_pavers_grey", f0, -L, 0.0, f1, 0.0, 0.15)
        kit.box("dr_pavers_red", f0, 0.0, 0.0, f1, L, 0.15)
        s0, s1 = sorted((sx * (kerb + fp), sx * (kerb + fp + 7)))
        kit.box("dr_forecourt", s0, -L, 0.0, s1, L, 0.2)
    # median: black/white painted kerb faces with amber studs
    kit.box("dr_kerb", -hm + 0.03, -L, 0.0, hm - 0.03, L, 0.28)
    kit.box("dr_earth", -hm + 0.15, -L, 0.0, hm - 0.15, L, 0.3)
    y, k = -L, 0
    while y < L:
        for sx in (-1, 1):
            x = sx * hm
            kit.box("dr_black" if k % 2 else "dr_white", x - 0.04, y, 0.0, x + 0.04, y + 0.9, 0.28)
            if k % 4 == 0:
                kit.box("dr_reflector", x - sx * 0.12 - 0.04, y + 0.4, 0.28, x - sx * 0.12 + 0.04, y + 0.5, 0.32)
        y += 0.9
        k += 1
    # zebra at the north junction
    for i in range(int(2 * kerb / 1.0)):
        x = -kerb + 0.5 + i * 1.0
        if abs(x) > hm:
            kit.box("dr_marking", x - 0.25, L - 9, 0.0, x + 0.25, L - 5, 0.005)
    # backdrop massing: low G+2..G+4 plots with setbacks
    pal = ("dr_bldg_cream", "dr_bldg_white", "dr_bldg_pink", "dr_bldg_ochre", "dr_bldg_grey", "dr_bldg_mint")
    for sx in (-1, 1):
        y = -L
        while y < L:
            w = rng.uniform(12, 22)
            h = rng.choice((9.5, 12.5, 12.5, 15.5, 18.0))
            x0 = sx * (kerb + fp + rng.uniform(4.0, 7.0))
            a, b = sorted((x0, x0 + sx * 14))
            kit.box(rng.choice(pal), a, y + 0.6, 0.0, b, y + w - 0.6, h)
            face = a if sx > 0 else b
            for fz in range(1, int(h // 3.1)):  # window bands on the road face
                z = fz * 3.1 + 0.9
                kit.box("dr_glass", face - 0.05, y + 1.4, z, face + 0.05, y + w - 1.4, z + 1.4)
            kit.box("dr_glass", face - 0.06, y + 1.2, 0.3, face + 0.06, y + w - 1.2, 2.9)  # shopfront
            kit.box("dr_lightbox_back", face - 0.1, y + 1.0, 3.0, face + 0.1, y + w - 1.0, 3.8)
            y += w
    # avenue_info as the road module would return it
    info = {"polyline": [(0.0, -L), (0.0, L)], "widths": {"carriageway": cw, "median": med, "footpath": fp},
            "tree_pits": [], "pole_spots": [], "parking_slots": [], "bus_stop_spots": [(-(kerb + 2.35), 22.0),
                                                                                        (kerb + 2.35, -38.0)],
            "junctions": [(0.0, L)]}
    for sx in (-1, 1):
        y = -L + rng.uniform(3, 8)
        while y < L - 6:
            info["tree_pits"].append((sx * (kerb + 0.7 + rng.uniform(-0.1, 0.2)), y))
            info["pole_spots"].append((sx * (kerb + 0.45), y + rng.uniform(6.5, 8.5)))
            y += rng.uniform(13, 18)
        y = -L + rng.uniform(2, 6)
        while y < L - 10:
            if not (sx > 0 and -72 < y < -58):  # keep the look-dev shoulder camera clear
                info["parking_slots"].append((sx * (kerb - 1.5), y))
            y += rng.uniform(6.5, 11)
    return info


def _lineup(kit):
    """Every asset in a row along x for close-up review (layers named after assets for stats)."""
    items = [
        ("rain_tree", lambda: rain_tree(kit, seed=0), 22),
        ("rain_tree_1", lambda: rain_tree(kit, seed=1), 22),
        ("gulmohar", lambda: gulmohar(kit), 16),
        ("tabebuia_pink", lambda: tabebuia_pink(kit), 10),
        ("tree_guard", lambda: tree_guard(kit), 3),
        ("street_light", lambda: street_light(kit), 3),
        ("street_light_double", lambda: street_light(kit, double=True), 5),
        ("cable_pole", lambda: cable_pole(kit, transformer=True), 4),
        ("bus_shelter", lambda: bus_shelter(kit), 11),
        ("traffic_signal", lambda: traffic_signal(kit), 6),
        ("bollards", lambda: bollards(kit, 5), 7),
        ("bbmp_bin", lambda: bbmp_bin(kit), 3),
        ("scooter_row", lambda: scooter_row(kit, 8, seed=1), 9),
        ("direction_sign", lambda: direction_sign(kit), 12),
        ("scooter_rider", lambda: pv.scooter(kit, 502, rider=True, pillion="side"), 2),
        ("motorcycle_rider", lambda: pv.motorcycle(kit, 601, rider=True, pillion=True), 2),
        ("auto_rickshaw", lambda: pv.auto_rickshaw(kit, 400), 2),
        ("car_hatch", lambda: pv.car(kit, 300, "hatch"), 2.5),
        ("car_sedan", lambda: pv.car(kit, 301, "sedan"), 2.5),
        ("car_suv", lambda: pv.car(kit, 303, "suv"), 2.5),
        ("bmtc_bus", lambda: pv.bus(kit, 0), 3.5),
        ("talking_pair", lambda: talking_pair(kit, 60), 2),
    ]
    x = 0.0
    for name, fn, w in items:
        source(kit, f"lu_{name}", fn)
        with kit.layer(f"asset_{name}"):
            put(kit, f"lu_{name}", x + w / 2, 0)
        x += w + 2
    for i in range(10):
        source(kit, f"lu_ped_{i}", lambda i=i: pedestrian(kit, seed=i))
        with kit.layer(f"asset_pedestrian_{i}"):
            put(kit, f"lu_ped_{i}", i * 0.9, -6.0)


def build(kit, variant="showcase"):
    """showcase: 160 m straight test avenue, fully dressed; lineup: every asset in a row; trees."""
    variant = variant or "showcase"
    _materials(kit)
    if variant == "lineup":
        _lineup(kit)
        return None
    if variant == "trees":
        for i in range(4):
            with kit.at(i * 22 - 33, 0):
                rain_tree(kit, seed=i)
        with kit.at(-20, 22):
            gulmohar(kit)
        with kit.at(5, 22):
            tabebuia_pink(kit)
        return None
    info = _test_avenue(kit)
    return dress_avenue(kit, info, seed=3)
