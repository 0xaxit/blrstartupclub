"""Extrude the traced official Paper & Pie marks into stand-off 3D letters (run on m071 in Blender).

    ~/opt/blender -b -P make_logo3d.py

Reads word_traced.svg and emblem_traced.svg (from prep_logo.py). Writes logo3d.json:
{"word": {"aspect", "verts", "faces"}, "emblem": {...}}; per part 1 unit = its own width,
x right, z up, front face at y = -DEPTH, back at y = 0.
"""

import json
from pathlib import Path

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
DEPTH = {"word": 0.008, "emblem": 0.04}  # of part width: shallow ~2.5 cm letters on a 2.9 m sign, 2.5 cm on a 0.6 m mark


def _part(stem):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_curve.svg(filepath=str(HERE / f"{stem}_traced.svg"))
    curves = [o for o in bpy.data.objects if o.type == "CURVE"]
    for o in curves:
        o.data.dimensions = "2D"
        o.data.fill_mode = "BOTH"
        o.data.resolution_u = 4 if stem == "word" else 2
        o.data.extrude = 0.0
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in curves:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        tmp = bmesh.new()
        tmp.from_mesh(me)
        tmp.transform(o.matrix_world)
        ev.to_mesh_clear()
        m = bpy.data.meshes.new("t")
        tmp.to_mesh(m)
        bm.from_mesh(m)
        tmp.free()
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    x0, x1, ylo, yhi = min(xs), max(xs), min(ys), max(ys)
    width = x1 - x0
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=width * 1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=0.03, verts=bm.verts, edges=bm.edges)
    for v in bm.verts:
        v.co = ((v.co.x - x0) / width, 0.0, (v.co.y - ylo) / width)
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in (e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)):
        v.co.y = -DEPTH[stem]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.index_update()
    out = {
        "aspect": width / (yhi - ylo),
        "verts": [[round(c, 5) for c in v.co] for v in bm.verts],
        "faces": [[v.index for v in f.verts] for f in bm.faces],
    }
    print(stem, len(out["verts"]), "verts", len(out["faces"]), "tris", "aspect", round(out["aspect"], 3))
    bm.free()
    return out


data = {stem: _part(stem) for stem in ("word", "emblem")}
(HERE / "logo3d.json").write_text(json.dumps(data, separators=(",", ":")))
