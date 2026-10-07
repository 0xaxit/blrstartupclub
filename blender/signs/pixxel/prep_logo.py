"""Prep step for the Pixxel stand-off letters (run once on m071).

1. Vectorise the official wordmark (https://media-kit.pixxel.space/logo.png,
   white on transparent, 2471x940, no tagline) with vtracer:

       P=~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13
       PYTHONPATH=~/indiranagar/work/pylibs $P blender/signs/pixxel/prep_logo.py trace logo.png

   writes signs/pixxel/pixxel_logo.svg (+ pixxel_logo_mask.png and the navy
   decal fallback pixxel_logo_navy.png).

2. Import the SVG as curves in Blender, extrude, convert to a mesh and save:

       ~/opt/blender -b -P blender/signs/pixxel/prep_logo.py -- extrude

   writes signs/pixxel/pixxel_logo.blend holding one mesh "pixxel_logo":
   x in [0, 1] (wordmark width), y in [0, aspect] (up), z in [0, 1] (depth,
   letters' face at z = 1). build() scales each axis independently.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAVY = (0x1F, 0x24, 0x47)


def trace(src):
    import vtracer
    from PIL import Image

    im = Image.open(src).convert("RGBA")
    alpha = im.getchannel("A")
    mask = Image.new("L", im.size, 255)
    mask.paste(0, mask=alpha)
    pad = 20
    padded = Image.new("L", (im.width + 2 * pad, im.height + 2 * pad), 255)
    padded.paste(mask, (pad, pad))
    padded.convert("RGB").save(HERE / "pixxel_logo_mask.png")
    navy = Image.new("RGBA", im.size, (*NAVY, 0))
    navy.putalpha(alpha)
    navy.save(HERE / "pixxel_logo_navy.png")
    vtracer.convert_image_to_svg_py(
        str(HERE / "pixxel_logo_mask.png"), str(HERE / "pixxel_logo.svg"),
        colormode="binary", mode="spline", filter_speckle=8, corner_threshold=60,
        length_threshold=4.0, splice_threshold=45, path_precision=3,
    )


def extrude():
    import bmesh
    import bpy
    from mathutils import Matrix

    bpy.ops.wm.read_factory_settings(use_empty=True)
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=str(HERE / "pixxel_logo.svg"))
    curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    bm = bmesh.new()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in curves:
        obj.data.dimensions = "2D"
        obj.data.fill_mode = "BOTH"
        obj.data.resolution_u = 4
        obj.data.extrude = 0.0005
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        me.transform(obj.matrix_world)
        bm.from_mesh(me)
        ev.to_mesh_clear()
    # drop the white background region if vtracer emitted it (largest bbox spanning the image)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    x0, x1, y0, y1, z0, z1 = min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
    w = x1 - x0
    bmesh.ops.transform(bm, verts=bm.verts, matrix=Matrix.Diagonal((1 / w, 1 / w, 1 / (z1 - z0), 1))
                        @ Matrix.Translation((-x0, -y0, -z0)))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("pixxel_logo")
    bm.to_mesh(mesh)
    bm.free()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    obj = bpy.data.objects.new("pixxel_logo", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.use_fake_user = True
    print(f"LOGO verts={len(mesh.vertices)} tris={len(mesh.polygons)} aspect={(y1 - y0) / w:.4f}")
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "pixxel_logo.blend"), compress=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if args[0] == "trace":
        trace(args[1])
    else:
        extrude()
