"""Clean a raw image->3D GLB into a light, upright, metre-scaled mesh for rigging.

    ~/opt/blender -b --python prep.py -- --glb raw/tripo.glb --out raw/prep.glb \
        [--height 1.74] [--tris 60000] [--tex 2048]

Steps: import -> orient (arm span on X, facing -Y) -> join meshes -> scale to
--height with feet at z=0 and centred on x/y -> merge doubles -> decimate to
--tris -> keep only the base-colour texture (resized to --tex) -> export plain
GLB (no Draco, so Meshy's rigger can read it).
"""

import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def main():
    a = common.args({"glb": "", "out": "prep.glb", "height": "1.74", "tris": "60000", "tex": "2048"})
    common.clear_scene()
    objs = common.import_glb(a["glb"])
    for o in [o for o in objs if o.type == "ARMATURE"]:
        bpy.data.objects.remove(o, do_unlink=True)
    objs = [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]
    common.orient_upright(objs)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    # bake world transforms into the meshes and drop the empties
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    for o in [o for o in bpy.data.objects if o.type == "EMPTY"]:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = "Body"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = common.bounds([body])
    s = float(a["height"]) / (hi.z - lo.z)
    c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    body.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation(-c))
    body.data.update()
    # merge doubles, drop loose bits
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0004)
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")
    tris = common.tri_count(body)
    target = int(a["tris"])
    print("PREP tris in", tris)
    if tris > target:
        mod = body.modifiers.new("Dec", "DECIMATE")
        mod.ratio = target / tris
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="Dec")
    print("PREP tris out", common.tri_count(body))
    outdir = os.path.dirname(os.path.abspath(a["out"]))
    # keep the generator's ORM (occlusion/roughness/metal) for build2's roughness map;
    # the rigger only returns base colour but keeps the same UV layout
    for img in bpy.data.images:
        if "orm" in img.name.lower():
            img.filepath_raw = os.path.join(outdir, "orm_src.png")
            img.file_format = "PNG"
            img.save()
            from PIL import Image
            Image.open(img.filepath_raw).convert("RGB").resize((1024, 1024), Image.LANCZOS).save(
                os.path.join(outdir, "orm.png"))
            os.remove(img.filepath_raw)
            print("PREP saved orm.png")
            break
    common.base_color_only(body, int(a["tex"]), outdir)
    body.data.shade_smooth()
    bpy.ops.export_scene.gltf(filepath=a["out"], export_format="GLB", use_selection=False,
                              export_image_format="JPEG", export_image_quality=92, export_yup=True)
    lo, hi = common.bounds([body])
    print("PREP bounds", tuple(round(x, 3) for x in lo), tuple(round(x, 3) for x in hi), "->", a["out"])


if __name__ == "__main__":
    main()
