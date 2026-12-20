"""Build the Paper & Pie plant library from CC0 Poly Haven models (run in Blender).

    $BLENDER_BIN -b -P blender/signs/paperandpie/prep_plants.py

Reads $POLYHAVEN_DIR/models/<asset>/<asset>.gltf (Poly Haven, CC0) and writes
plants.blend next to this file: one mesh object per plant, named pp_<id>, origin at the bottom
centre, custom property "size" = (x, y, z) extent in metres. Leaves are decimated to a web budget,
and every material is replaced by a lean "paperandpie_ph_*" material (512 px diffuse packed into the
.blend, constant roughness, no normal map) so the landmark GLB stays small. landmarks/paperandpie.py
appends these objects and places them as linked duplicates with kit.place().
"""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import blr_paths  # noqa: E402

HERE = Path(__file__).resolve().parent
MODELS = blr_paths.POLYHAVEN_DIR / "models"
TEX_PX = 512

# id: (asset, [source object names], decimate ratio, tint or None, roughness)
PLANTS = {
    "pachira_tall": ("pachira_aquatica_01", ["pachira_aquatica_01_bark_d", "pachira_aquatica_01_leaves_d"], 0.28,
                     None, 0.55),
    "pachira_mid": ("pachira_aquatica_01", ["pachira_aquatica_01_bark_c", "pachira_aquatica_01_leaves_c"], 0.26,
                    None, 0.55),
    "pachira_small": ("pachira_aquatica_01", ["pachira_aquatica_01_bark_b", "pachira_aquatica_01_leaves_b"], 0.35,
                      None, 0.55),
    "calathea_a": ("calathea_orbifolia_01", ["calathea_orbifolia_01_a"], 0.35, None, 0.45),
    "calathea_b": ("calathea_orbifolia_01", ["calathea_orbifolia_01_b"], 0.4, None, 0.45),
    "anthurium_a": ("anthurium_botany_01", ["anthurium_botany_01_a"], 0.22, None, 0.4),
    "anthurium_c": ("anthurium_botany_01", ["anthurium_botany_01_c"], 0.28, None, 0.4),
    "anthurium_dark": ("anthurium_botany_01", ["anthurium_botany_01_b"], 0.22, "#6B5A66", 0.4),
    "fern_b": ("fern_02", ["fern_02_b"], 0.5, None, 0.6),
    "fern_c": ("fern_02", ["fern_02_c"], 0.5, None, 0.6),
    "shrub_green": ("shrub_02", ["shrub_02_d"], 0.35, "#E4F0D8", 0.6),
    "shrub_silver": ("shrub_02", ["shrub_02_b"], 0.35, "#C9D2C6", 0.7),
    "shrub_silver_b": ("shrub_02", ["shrub_02_d"], 0.35, "#BFC9BD", 0.7),
    "pot_bowl": ("potted_plant_02", ["potted_plant_02_pot"], 0.1, None, 0.85),
    "pot_tall": ("potted_plant_01", ["potted_plant_01_pot"], 0.1, None, 0.85),
}

_imported = {}
_lean = {}


def _import(asset):
    if asset in _imported:
        return _imported[asset]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(MODELS / asset / f"{asset}.gltf"))
    new = {o.name: o for o in bpy.data.objects if o not in before}
    for o in new.values():
        o.hide_render = True
        o.hide_set(True)
    _imported[asset] = new
    return new


def _base_image(mat):
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image and "diff" in node.image.name.lower():
            return node.image
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image:
            return node.image
    return None


def _srgb(hex_str):
    hex_str = hex_str.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(hex_str[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def _lean_material(src, tint, rough):
    key = (src.name, tint)
    if key in _lean:
        return _lean[key]
    img = _base_image(src)
    small = img.copy()
    small.name = f"paperandpie_ph_{src.name}_{TEX_PX}"
    small.scale(TEX_PX, TEX_PX)
    small.pack()
    suffix = f"_{tint.lstrip('#').lower()}" if tint else ""
    mat = bpy.data.materials.new(f"paperandpie_ph_{src.name}{suffix}")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = small
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = _srgb(tint)
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    _lean[key] = mat
    return mat


def _build(pid, asset, names, ratio, tint, rough):
    objs = _import(asset)
    bm = bmesh.new()
    mats = []
    for name in names:
        src = objs[name]
        me = src.data
        tmp = bmesh.new()
        tmp.from_mesh(me)
        tmp.transform(src.matrix_world)
        # remap material indices into the combined list
        remap = {}
        for i, m in enumerate(me.materials):
            lean = _lean_material(m, tint, rough)
            if lean not in mats:
                mats.append(lean)
            remap[i] = mats.index(lean)
        for f in tmp.faces:
            f.material_index = remap.get(f.material_index, 0)
        m2 = bpy.data.meshes.new("tmp")
        tmp.to_mesh(m2)
        tmp.free()
        bm.from_mesh(m2)
        bpy.data.meshes.remove(m2)
    mesh = bpy.data.meshes.new(f"pp_{pid}")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    obj = bpy.data.objects.new(f"pp_{pid}", mesh)
    bpy.context.scene.collection.objects.link(obj)
    if ratio < 1.0:
        mod = obj.modifiers.new("decimate", "DECIMATE")
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.context.view_layer.update()
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        new = bpy.data.meshes.new_from_object(ev)
        old = obj.data
        obj.modifiers.clear()
        obj.data = new
        bpy.data.meshes.remove(old)
        obj.data.name = f"pp_{pid}"
    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    zs = [v.co.z for v in obj.data.vertices]
    centre = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    obj.data.transform(Matrix.Translation(-centre))
    obj["size"] = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    for p in obj.data.polygons:
        p.use_smooth = True
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    print(f"PLANT pp_{pid} tris={tris} size={[round(s, 2) for s in obj['size']]}")
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    keep = [_build(pid, *spec) for pid, spec in PLANTS.items()]
    for objs in _imported.values():
        for o in objs.values():
            bpy.data.objects.remove(o)
    for coll in list(bpy.data.collections):
        if not coll.objects:
            bpy.data.collections.remove(coll)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    out = HERE / "plants.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
    print("SAVED", out, len(keep), "plants", round(out.stat().st_size / 1e6, 2), "MB")


main()
