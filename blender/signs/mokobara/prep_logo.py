"""Prep step (run once on m071): official Mokobara SVG wordmark -> extruded letter mesh JSON.

    ~/opt/blender -b -P blender/signs/mokobara/prep_logo.py

Writes logo_mesh.json next to this file: verts in units where the glyph cap
box is 1.0 tall (x right, y depth 0..DEPTH toward +y, z up; bottom-left of the
ink bbox at the origin) and faces as vertex-index lists.
"""

import json
from pathlib import Path

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
DEPTH = 0.08  # extrusion, in units of the letter height

bpy.ops.wm.read_factory_settings(use_empty=True)
try:
    bpy.ops.preferences.addon_enable(module="io_curve_svg")
except Exception:  # noqa: BLE001 - core in some builds
    pass
bpy.ops.import_curve.svg(filepath=str(HERE / "mokobara_white.svg"))
curves = [o for o in bpy.data.objects if o.type == "CURVE"]
bm = bmesh.new()
depsgraph = bpy.context.evaluated_depsgraph_get()
for obj in curves:
    obj.data.dimensions = "2D"
    obj.data.fill_mode = "BOTH"
    obj.data.resolution_u = 6
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.transform(obj.matrix_world)
    bm.from_mesh(me)
    ev.to_mesh_clear()
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
xs = [v.co.x for v in bm.verts]
ys = [v.co.y for v in bm.verts]
x0, y0, h = min(xs), min(ys), max(ys) - min(ys)
for v in bm.verts:
    v.co = ((v.co.x - x0) / h, 0.0, (v.co.y - y0) / h)
# extrude the flat letters into solid slabs (front face at y=0, back at y=DEPTH)
faces = list(bm.faces)
res = bmesh.ops.extrude_face_region(bm, geom=faces, use_keep_orig=True)
for v in [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]:
    v.co.y = DEPTH
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.verts.index_update()
data = {
    "width": (max(xs) - x0) / h,
    "depth": DEPTH,
    "verts": [[round(c, 5) for c in v.co] for v in bm.verts],
    "faces": [[v.index for v in f.verts] for f in bm.faces],
}
(HERE / "logo_mesh.json").write_text(json.dumps(data, separators=(",", ":")))
print(f"LOGO verts={len(bm.verts)} faces={len(bm.faces)} width={data['width']:.3f}")
