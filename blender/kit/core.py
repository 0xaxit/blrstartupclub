"""Shared Blender kit for the Indiranagar map.

Every geometry helper honours a transform stack and a layer stack:

    from kit import core as kit
    with kit.layer("landmark-chumbak"), kit.at(x, y, rot_deg):
        chumbak.build(kit)

Modules author in local metres (x → right, y → back/north, z up; front faces −y)
and never touch bpy selection/state directly unless unavoidable. Geometry is
accumulated per (layer, material) into bmeshes and turned into objects by
`finalize()`; `export_glb()` exports chosen layers.
"""

import math
import random
from contextlib import contextmanager
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

import blr_paths

BLENDER_DIR = Path(__file__).resolve().parents[1]
ASSETS = blr_paths.POLYHAVEN_DIR
HDRI = "kloofendal_48d_partly_cloudy_puresky_2k.hdr"

# Set True before building for the web pass (jacaranda LOD etc.).
WEB = False

rng = random.Random(2586)

_XF = [Matrix.Identity(4)]
_LAYER = ["main"]

MATS = {}
TILE = {}  # material name -> texture tile size in metres (box UVs)
BEVEL = set()
BMS = {}  # (layer, material) -> bmesh
SIGN_MATS = {}
ASSET_COLL = None
VARIANTS = {}  # asset id -> [mesh objects], origin at bottom centre


# ------------------------------------------------------------ state ---
def reset(seed=2586):
    """Empty scene and clear all registries."""
    global ASSET_COLL
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for registry in (MATS, TILE, BMS, SIGN_MATS, VARIANTS):
        registry.clear()
    BEVEL.clear()
    ASSET_COLL = None
    rng.seed(seed)
    del _XF[1:]
    del _LAYER[1:]


@contextmanager
def at(x=0.0, y=0.0, rot_deg=0.0, z=0.0, scale=1.0):
    """Push a local frame: translate, then rotate about z (degrees), then scale."""
    m = (
        _XF[-1]
        @ Matrix.Translation((x, y, z))
        @ Matrix.Rotation(math.radians(rot_deg), 4, "Z")
        @ Matrix.Diagonal((scale, scale, scale, 1.0))
    )
    _XF.append(m)
    try:
        yield m
    finally:
        _XF.pop()


@contextmanager
def layer(name):
    """Route geometry into a named export layer (e.g. 'district', 'landmark-kinara')."""
    _LAYER.append(name)
    try:
        yield name
    finally:
        _LAYER.pop()


def xf():
    return _XF[-1]


def current_layer():
    return _LAYER[-1]


def to_world(p):
    return xf() @ Vector(p)


def srgb(hex_str):
    hex_str = hex_str.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(hex_str[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj["layer"] = current_layer()
    return obj


def sign(name, brand=None):
    """Path of a sign texture under blender/signs[/brand]/."""
    base = BLENDER_DIR / "signs"
    return base / brand / name if brand else base / name


# -------------------------------------------------------- materials ---
def _image(path, non_color):
    image = bpy.data.images.load(str(path), check_existing=True)
    if non_color:
        image.colorspace_settings.name = "Non-Color"
    return image


def textured(name, tex_id, tile, tint=None, normal_strength=1.0, bevel=True):
    """PBR material from a Poly Haven texture set in ASSETS/textures/<tex_id>.

    Idempotent: returns the existing material if `name` was already made.
    `tint` multiplies the albedo (exported to glTF as baseColorFactor).
    """
    if name in MATS:
        return MATS[name]
    folder = ASSETS / "textures" / tex_id
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    diff = nt.nodes.new("ShaderNodeTexImage")
    diff.image = _image(folder / "diffuse.jpg", non_color=False)
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(diff.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = srgb(tint)
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(diff.outputs["Color"], bsdf.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeTexImage")
    rough.image = _image(folder / "rough.jpg", non_color=True)
    nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    nor = nt.nodes.new("ShaderNodeTexImage")
    nor.image = _image(folder / "nor_gl.jpg", non_color=True)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(nor.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    MATS[name] = mat
    TILE[name] = tile
    if bevel:
        BEVEL.add(name)
    return mat


def flat(name, color, rough=0.5, metal=0.0, emission=None, coat=0.0, bevel=False, alpha=1.0):
    """Plain PBR colour material. Idempotent by name. emission=(hex, strength)."""
    if name in MATS:
        return MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb(color)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Coat Weight"].default_value = coat
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value = srgb(emission[0])
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    MATS[name] = mat
    TILE[name] = 1.0
    if bevel:
        BEVEL.add(name)
    return mat


def image_material(path, rough=0.38, coat=0.3, emission=0.0, name=None):
    """Material from a PNG (alpha respected). Used for signs, murals, printed panels."""
    key = (str(path), emission)
    if key in SIGN_MATS:
        return SIGN_MATS[key]
    mat = bpy.data.materials.new(name or f"img_{Path(path).stem}")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _image(path, non_color=False)
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = coat
    if emission:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    SIGN_MATS[key] = mat
    return mat


def build_base_materials():
    """Shared palette used across the map. Modules add their own prefixed materials."""
    textured("ochre_plaster", "painted_plaster_wall", 2.5, tint="#D6AE52", normal_strength=0.6)
    textured("white_plaster", "plastered_wall_02", 3.0, tint="#F2EEE6", normal_strength=0.5)
    textured("cream_plaster", "plastered_wall_02", 3.0, tint="#EAD9B5", normal_strength=0.5)
    textured("pink_plaster", "plastered_wall_02", 3.0, tint="#E9BFC4", normal_strength=0.5)
    textured("concrete", "brushed_concrete", 3.0, tint="#D8D6D0", normal_strength=0.6)
    textured("viaduct", "brushed_concrete", 4.0, tint="#D9DEE2", normal_strength=0.8)
    textured("asphalt", "asphalt_02", 5.0, normal_strength=0.8, bevel=False)
    textured("pavers", "concrete_pavers", 2.0, tint="#C9CACB", normal_strength=0.8, bevel=False)
    textured("deck", "brown_planks_05", 2.5, tint="#E0B48A", normal_strength=0.7, bevel=False)
    textured("roof_tiles", "clay_roof_tiles", 2.5, normal_strength=1.0, bevel=False)
    textured("grass", "leafy_grass", 3.0, tint="#8FC060", normal_strength=0.8, bevel=False)
    flat("soil", "#3B2A1E", rough=0.95)
    flat("earth", "#5A4230", rough=0.95)
    flat("glass", "#1D2A33", rough=0.06, metal=0.2, coat=0.6)
    flat("window_glass", "#52697A", rough=0.08, metal=0.1, coat=0.5)
    flat("black_metal", "#141618", rough=0.45, metal=0.9)
    flat("steel", "#C9CDD0", rough=0.3, metal=1.0)
    flat("aluminium", "#A9AEB2", rough=0.35, metal=1.0)
    flat("frame_white", "#F4F4F2", rough=0.4, bevel=True)
    flat("paint_black", "#101112", rough=0.35)
    flat("paint_white", "#F5F5F2", rough=0.35)
    flat("purple", "#6E2C8A", rough=0.35, coat=0.4)
    flat("ac_grey", "#D9DADB", rough=0.45, bevel=True)
    flat("tank_grey", "#8F9396", rough=0.55, bevel=True)
    flat("sintex_yellow", "#E8B51C", rough=0.5, bevel=True)
    flat("solar", "#15213A", rough=0.12, metal=0.3, coat=0.8)
    flat("marking", "#EDEDE8", rough=0.6)
    flat("kerb", "#9A9994", rough=0.7, bevel=True)
    flat("rubber", "#171717", rough=0.85)
    flat("led", "#FFFFFF", rough=0.3, emission=("#FFF5E6", 8.0))
    flat("bark", "#4B3A2C", rough=0.9)


# --------------------------------------------------------- geometry ---
def bm_for(mat):
    key = (current_layer(), mat)
    if key not in BMS:
        BMS[key] = bmesh.new()
    return BMS[key]


def obox(mat, matrix, sx, sy, sz):
    """Oriented box: `matrix` (local frame) positions its centre; sizes along local axes."""
    bmesh.ops.create_cube(
        bm_for(mat), size=1.0, matrix=xf() @ matrix @ Matrix.Diagonal((sx, sy, sz, 1.0))
    )


def box(mat, x0, y0, z0, x1, y1, z1):
    """Axis-aligned (in the local frame) box between two corners."""
    obox(
        mat,
        Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)),
        abs(x1 - x0),
        abs(y1 - y0),
        abs(z1 - z0),
    )


def cone(mat, matrix, r1, r2, depth, segs=16, caps=True):
    """Cone/cylinder centred at `matrix` origin, axis along local z."""
    bmesh.ops.create_cone(
        bm_for(mat), cap_ends=caps, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=depth, matrix=xf() @ matrix,
    )


def cyl(mat, cx, cy, z0, r, h, segs=24, r_top=None, axis="Z"):
    """Cylinder standing on (cx, cy, z0), or lying along X/Y with axis='X'|'Y'."""
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.pi / 2, 4, "X")
    offset = Vector((0, 0, h / 2))
    matrix = Matrix.Translation(Vector((cx, cy, z0)) + rot.to_3x3() @ offset) @ rot
    cone(mat, matrix, r, r if r_top is None else r_top, h, segs=segs)


def sphere(mat, cx, cy, cz, r, segs=16, rings=8, scale=(1, 1, 1)):
    matrix = xf() @ Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((*scale, 1.0))
    bmesh.ops.create_uvsphere(bm_for(mat), u_segments=segs, v_segments=rings, radius=r, matrix=matrix)


def segment(mat, a, b, width, height):
    """Rectangular bar from local point a to b, centred on the line."""
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("X", "Z").to_matrix().to_4x4()
    obox(mat, Matrix.Translation((a + b) / 2) @ rot, d.length, width, height)


def extrude_polygon(mat, pts, z0, z1):
    """Prism from a CCW 2D polygon (local coords)."""
    bm = bm_for(mat)
    m = xf()
    bottom = [bm.verts.new(m @ Vector((x, y, z0))) for x, y in pts]
    top = [bm.verts.new(m @ Vector((x, y, z1))) for x, y in pts]
    bm.faces.new(list(reversed(bottom)))
    bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bottom[i], bottom[j], top[j], top[i]))


def polygon(mat, pts, z=0.0):
    """Flat CCW polygon face at height z (ground patches, water, lawns)."""
    bm = bm_for(mat)
    m = xf()
    bm.faces.new([bm.verts.new(m @ Vector((x, y, z))) for x, y in pts])


def band(mat, curve, thickness, z0, z1):
    """Wall of given thickness following a polyline (offset to the left of travel)."""
    for a, b in zip(curve, curve[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 1e-6:
            continue
        nx, ny = -dy / length * thickness, dx / length * thickness
        extrude_polygon(mat, [a, b, (b[0] + nx, b[1] + ny), (a[0] + nx, a[1] + ny)], z0, z1)


def mesh_object(name, verts, faces, mat, uvs=None):
    """Standalone object from local verts/faces (for custom UV'd meshes). Returns the object."""
    m = xf()
    bm = bmesh.new()
    bverts = [bm.verts.new(m @ Vector(v)) for v in verts]
    bfaces = [bm.faces.new([bverts[i] for i in f]) for f in faces]
    if uvs:
        layer_uv = bm.loops.layers.uv.new("UVMap")
        for face, face_uvs in zip(bfaces, uvs):
            for loop, coord in zip(face.loops, face_uvs):
                loop[layer_uv].uv = coord
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat if isinstance(mat, bpy.types.Material) else MATS[mat])
    return link(bpy.data.objects.new(name, mesh))


def decal(image, a, b, height, offset=0.0, backing=False, rotate_uv=False, emission=0.0,
          rough=0.38, backing_mat="paint_black"):
    """Upright textured panel from local bottom-left `a` to bottom-right `b` (seen from the front).

    `image` is a path (see sign()). Its normal points to the viewer's side
    ((b − a) × z). `rotate_uv` runs the image's horizontal axis up the panel.
    """
    a, b = Vector(a), Vector(b)
    across = b - a
    normal = across.cross(Vector((0, 0, 1))).normalized()
    up = Vector((0, 0, height))
    shift = normal * offset
    corners = [a + shift, b + shift, b + up + shift, a + up + shift]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    if rotate_uv:
        uvs = [(0, 1), (0, 0), (1, 0), (1, 1)]
    mat = image_material(image, rough=rough, emission=emission)
    obj = mesh_object(f"decal_{Path(image).stem}", corners, [(0, 1, 2, 3)], mat, uvs=[uvs])
    if backing:
        inset = 0.035
        back = -normal * 0.025 + shift
        pa = a + across.normalized() * inset + back + Vector((0, 0, inset))
        pb = b - across.normalized() * inset + back + Vector((0, 0, inset))
        mid = (pa + pb) / 2 + Vector((0, 0, (height - 2 * inset) / 2))
        rot = across.to_track_quat("X", "Z").to_matrix().to_4x4()
        obox(backing_mat, Matrix.Translation(mid) @ rot, across.length - 2 * inset, 0.04, height - 2 * inset)
    return obj


def flat_decal(image, cx, cy, w, d, z=0.01, rot_deg=0.0, rough=0.6):
    """Horizontal textured quad (rangoli, road paint, puddles, pothole patches)."""
    with at(cx, cy, rot_deg, z=z):
        verts = [(-w / 2, -d / 2, 0), (w / 2, -d / 2, 0), (w / 2, d / 2, 0), (-w / 2, d / 2, 0)]
        return mesh_object(f"flat_{Path(image).stem}", verts, [(0, 1, 2, 3)],
                           image_material(image, rough=rough, coat=0.0),
                           uvs=[[(0, 0), (1, 0), (1, 1), (0, 1)]])


# ------------------------------------------------------------- assets ---
def _ensure_asset_coll():
    global ASSET_COLL
    if ASSET_COLL is None:
        ASSET_COLL = bpy.data.collections.new("assets")
        bpy.context.scene.collection.children.link(ASSET_COLL)
    return ASSET_COLL


def load_asset(asset):
    """Import a Poly Haven model once (ASSETS/models/<asset>/<asset>.gltf); returns variants."""
    if asset in VARIANTS:
        return VARIANTS[asset]
    coll = _ensure_asset_coll()
    path = ASSETS / "models" / asset / f"{asset}.gltf"
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    variants = []
    for obj in new:
        for c in obj.users_collection:
            c.objects.unlink(obj)
        coll.objects.link(obj)
        if obj.type != "MESH":
            continue
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.data.transform(world)
        obj.matrix_world = Matrix.Identity(4)
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        zs = [v.co.z for v in obj.data.vertices]
        centre = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
        obj.data.transform(Matrix.Translation(-centre))
        obj["size"] = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        variants.append(obj)
    if WEB and asset == "jacaranda_tree":
        variants = [web_tree(v) for v in variants]
    VARIANTS[asset] = variants
    layer_coll = bpy.context.view_layer.layer_collection.children.get("assets")
    if layer_coll:
        layer_coll.exclude = True
    return variants


def register_variant(asset, obj):
    """Register a custom source object (e.g. a pink-tinted tree) for place()."""
    coll = _ensure_asset_coll()
    for c in obj.users_collection:
        c.objects.unlink(obj)
    coll.objects.link(obj)
    VARIANTS.setdefault(asset, []).append(obj)


WEB_LEAF_KEEP = 0.03
WEB_LEAF_SCALE = 2.1
WEB_WOOD_RATIO = 0.04


def web_tree(source):
    """Browser LOD of the 3.9M-triangle jacaranda (~130k faces).

    Keeps a random few percent of leaf sprig islands (scaled up about their own
    centre to keep the silhouette) and decimates the wood separately.
    """
    local_rng = random.Random(7)
    leaf_index = next(i for i, m in enumerate(source.data.materials) if "leaves" in m.name)
    bm = bmesh.new()
    bm.from_mesh(source.data)
    bm.faces.ensure_lookup_table()
    seen = set()
    drop = []
    for face in bm.faces:
        if face.material_index != leaf_index or face.index in seen:
            continue
        island, stack = [], [face]
        while stack:
            f = stack.pop()
            if f.index in seen:
                continue
            seen.add(f.index)
            island.append(f)
            for edge in f.edges:
                stack.extend(g for g in edge.link_faces if g.index not in seen)
        if local_rng.random() < WEB_LEAF_KEEP:
            verts = {v for f in island for v in f.verts}
            c = sum((v.co for v in verts), Vector()) / len(verts)
            for v in verts:
                v.co = c + (v.co - c) * WEB_LEAF_SCALE
        else:
            drop.extend(island)
    bmesh.ops.delete(bm, geom=drop, context="FACES_ONLY")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    wood = bm.copy()
    bmesh.ops.delete(wood, geom=[f for f in wood.faces if f.material_index == leaf_index], context="FACES")
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != leaf_index], context="FACES")
    parts = []
    for label, part in (("leaves", bm), ("wood", wood)):
        mesh = bpy.data.meshes.new(f"{source.name}_web_{label}")
        part.to_mesh(mesh)
        part.free()
        for mat in source.data.materials:
            mesh.materials.append(mat)
        obj = bpy.data.objects.new(mesh.name, mesh)
        ASSET_COLL.objects.link(obj)
        parts.append(obj)
    leaves, wood_obj = parts
    # modifier evaluation and join need the objects in the view layer; the assets
    # collection may already be excluded by an earlier load_asset()
    layer_coll = bpy.context.view_layer.layer_collection.children.get("assets")
    was_excluded = bool(layer_coll and layer_coll.exclude)
    if was_excluded:
        layer_coll.exclude = False
    mod = wood_obj.modifiers.new("decimate", "DECIMATE")
    mod.ratio = WEB_WOOD_RATIO
    bpy.context.view_layer.update()
    evaluated = wood_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    wood_obj.data = bpy.data.meshes.new_from_object(evaluated)
    wood_obj.modifiers.clear()
    bpy.ops.object.select_all(action="DESELECT")
    wood_obj.select_set(True)
    leaves.select_set(True)
    bpy.context.view_layer.objects.active = leaves
    bpy.ops.object.join()
    if was_excluded:
        layer_coll.exclude = True
    # the leaf material multiplies texture alpha by the *render* colour attribute;
    # the join can change which layer that is, turning every leaf transparent
    src_colors = source.data.color_attributes
    dst_colors = leaves.data.color_attributes
    if src_colors.active_color_name and src_colors.active_color_name in dst_colors:
        dst_colors.active_color = dst_colors[src_colors.active_color_name]
    render_index = src_colors.render_color_index
    if 0 <= render_index < len(src_colors) and src_colors[render_index].name in dst_colors:
        names = [c.name for c in dst_colors]
        dst_colors.render_color_index = names.index(src_colors[render_index].name)
    leaves["size"] = source["size"]
    return leaves


def place(asset, x, y, z=0.0, height=None, scale=1.0, rot=None, tilt=0.0, variant=None):
    """Linked-duplicate instance of a loaded asset at local (x, y, z). rot in radians."""
    sources = load_asset(asset) if asset not in VARIANTS else VARIANTS[asset]
    source = sources[variant % len(sources)] if variant is not None else rng.choice(sources)
    inst = source.copy()
    link(inst)
    s = scale
    if height:
        s = height / max(source["size"][2], 1e-3)
    rz = rot if rot is not None else rng.uniform(0, math.tau)
    local = (
        Matrix.Translation((x, y, z))
        @ (Matrix.Rotation(tilt * rng.uniform(-1, 1), 4, "X") @ Matrix.Rotation(tilt * rng.uniform(-1, 1), 4, "Y"))
        @ Matrix.Rotation(rz, 4, "Z")
        @ Matrix.Diagonal((s, s, s, 1.0))
    )
    inst.matrix_basis = xf() @ local
    return inst


# ----------------------------------------------------------- finalize ---
def box_uv(bm, tile):
    uv = bm.loops.layers.uv.verify()
    bm.normal_update()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv].uv = (u / tile, v / tile)


def finalize(bevel_width=0.015):
    """Turn accumulated bmeshes into objects (one per layer+material). Returns them."""
    made = []
    for (layer_name, mat_name), bm in BMS.items():
        if not bm.faces:
            bm.free()
            continue
        box_uv(bm, TILE.get(mat_name, 1.0))
        mesh = bpy.data.meshes.new(f"{layer_name}__{mat_name}")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj["layer"] = layer_name
        mesh.materials.append(MATS[mat_name])
        if mat_name in BEVEL and bevel_width:
            mod = obj.modifiers.new("bevel", "BEVEL")
            mod.width = bevel_width
            mod.segments = 1
            mod.limit_method = "ANGLE"
            mod.angle_limit = math.radians(40)
            mod.harden_normals = True
        made.append(obj)
    BMS.clear()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in made:
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
    if made:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    bpy.context.view_layer.update()
    return made


def layer_objects(layers):
    wanted = set(layers)
    return [
        o for o in bpy.context.scene.objects
        if o.get("layer") in wanted and o.type == "MESH" and ASSET_COLL not in o.users_collection
    ]


def bounds(objs):
    """World-space AABB (min, max) of objects' bounding boxes."""
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    if not pts:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def export_glb(path, layers=None):
    """Export given layers (default: all non-asset meshes) as Draco + WebP GLB."""
    bpy.context.view_layer.update()
    objs = layer_objects(layers) if layers else [
        o for o in bpy.context.scene.objects if o.type == "MESH" and ASSET_COLL not in o.users_collection
    ]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_image_format="WEBP",
        export_image_quality=80,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_gpu_instances=True,
    )
    return objs


def stats(objs):
    """(object count, evaluated triangle count) — instances counted per instance."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    tris = 0
    for o in objs:
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        tris += sum(len(p.vertices) - 2 for p in me.polygons)
        ev.to_mesh_clear()
    return len(objs), tris


# ------------------------------------------------------------- render ---
def setup_world(strength=1.0, rotation_deg=140):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(ASSETS / "hdri" / HDRI), check_existing=True)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0, 0, math.radians(rotation_deg))
    coords = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = strength
    sun_data = bpy.data.lights.new("sun", "SUN")
    sun_data.energy = 4.5
    sun_data.angle = math.radians(1.5)
    sun_data.color = (1.0, 0.97, 0.93)
    sun = bpy.data.objects.new("sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(42), 0, math.radians(-40))


def camera(target, direction, distance, lens=50, ortho_scale=None):
    """Place the scene camera looking at `target` from `direction` (world)."""
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = lens
    cam_data.clip_end = 20000
    if ortho_scale:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    target = Vector(target)
    cam.location = target + Vector(direction).normalized() * distance
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    return cam


def render(path, size=1200, samples=256, transparent=True, width=None, height=None):
    scene = bpy.context.scene
    scene.render.resolution_x = width or size
    scene.render.resolution_y = height or size
    scene.render.film_transparent = transparent
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 64  # stacked alpha leaf cards: at 8 a crown's core renders black
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    scene.cycles.device = "GPU"
    scene.render.filepath = str(path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)
