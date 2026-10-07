"""Extrude the traced official Chumbak logo into 3D letters (run on m071 in Blender).

    ~/opt/blender -b -P make_logo3d.py

Writes logo3d.json ({"mark": {verts, faces}, "word": {...}}; 1 unit = logo width,
x right, z up, front face at y = -DEPTH, back at y = 0) and logo3d.glb for reference.
"""

import json
from pathlib import Path

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
DEPTH = 0.012  # of logo width
SPLIT_PX = 760  # svg x separating the owl mark from the wordmark

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_curve.svg(filepath=str(HERE / "logo_traced.svg"))
curves = [o for o in bpy.data.objects if o.type == "CURVE"]
xs = []
for o in curves:
    o.data.dimensions = "2D"
    o.data.fill_mode = "BOTH"
    o.data.resolution_u = 4
    o.data.extrude = 0.0
for o in curves:
    for s in o.data.splines:
        xs += [p.co.x * o.scale.x + o.location.x for p in s.bezier_points]
x0, x1 = min(xs), max(xs)
width = x1 - x0
split = x0 + width * SPLIT_PX / 3128
parts = {"mark": bmesh.new(), "word": bmesh.new()}
dg = bpy.context.evaluated_depsgraph_get()
for o in curves:
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    tmp = bmesh.new()
    tmp.from_mesh(me)
    tmp.transform(o.matrix_world)
    ev.to_mesh_clear()
    cx = sum(v.co.x for v in tmp.verts) / max(len(tmp.verts), 1)
    target = parts["mark" if cx < split else "word"]
    m = bpy.data.meshes.new("t")
    tmp.to_mesh(m)
    target.from_mesh(m)
    tmp.free()

zs = []
for bm in parts.values():
    zs += [v.co.y for v in bm.verts]
ylo, yhi = min(zs), max(zs)
out = {"aspect": width / (yhi - ylo)}
for key, bm in parts.items():
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=width * 1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=0.02, verts=bm.verts, edges=bm.edges)
    # svg plane (x, y) -> logo (x right, z up), normalised by width, front at y = -DEPTH
    for v in bm.verts:
        v.co = ((v.co.x - x0) / width, 0.0, (v.co.y - ylo) / width)
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    verts = [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]
    for v in verts:
        v.co.y = -DEPTH
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.index_update()
    out[key] = {
        "verts": [[round(c, 5) for c in v.co] for v in bm.verts],
        "faces": [[v.index for v in f.verts] for f in bm.faces],
    }
    mesh = bpy.data.meshes.new(f"chumbak_logo_{key}")
    bm.to_mesh(mesh)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(mesh.name, mesh))
    print(key, len(out[key]["verts"]), "verts", len(out[key]["faces"]), "tris")
for o in curves:
    bpy.data.objects.remove(o)
(HERE / "logo3d.json").write_text(json.dumps(out, separators=(",", ":")))
bpy.ops.export_scene.gltf(filepath=str(HERE / "logo3d.glb"), export_format="GLB")
print("aspect", out["aspect"])
