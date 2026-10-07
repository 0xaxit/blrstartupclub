"""Prep step (run on m071): official MTR monogram + fascia lettering -> extruded channel letters.

    ~/opt/blender -b -P blender/signs/mtr/build_sign.py

Sources
- mtr_logo.svg: the official MTR monogram (#BD0128), downloaded from
  https://mavallitiffinrooms.com/logo.svg (Mavalli Tiffin Rooms' own website).
- "MTR" fascia logotype and outlined "1924": outlines from letters.json (make_letters.py): the
  logotype is hand-traced from photos of the fascia (MTR publishes no vector of it); the
  numerals use Montserrat ExtraBold (OFL) as a stand-in, with the sign's footed "1".

Output frame (unit): each glyph set reads along +x, up is +z, front faces -y.
Horizontal centre x = 0, bottom z = 0, height 1.0; back face y = 0, front y = -1.0
(the landmark scales x/z by the wanted height and y by the wanted depth).
Every set is split into `<key>_face` (front caps) and `<key>_side` (returns + back),
so the letter faces and returns take different materials. Aspect ratios (w / h) are
written to mtr_sign.json. Saved to mtr_sign.blend (loaded by landmarks/mtr.py).
"""

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
SVG = HERE / "mtr_logo.svg"
LETTERS = HERE / "letters.json"
INLAY_Y = -1.03  # inset numeral face, just proud of the letter front (unit depth)
INLAYS = ("mtr_1924_in", "mtr_1924_line")  # flat caps laid on the numeral fronts
RESOLUTION = 5
TO_FRONT_Y = Matrix.Rotation(math.radians(90), 4, "X")  # curve +z (extrude) -> -y


def mesh_from_curves(objs, extrude):
    """Evaluate filled/extruded curve objects into one bmesh (world space)."""
    for obj in objs:
        data = obj.data
        if hasattr(data, "resolution_u"):
            data.resolution_u = RESOLUTION
        data.dimensions = "2D"
        data.fill_mode = "BOTH"
        data.extrude = extrude
        data.offset = 0.0
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    out = bmesh.new()
    for obj in objs:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        tmp = bmesh.new()
        tmp.from_mesh(me)
        tmp.transform(obj.matrix_world)
        me2 = bpy.data.meshes.new("tmp")
        tmp.to_mesh(me2)
        tmp.free()
        out.from_mesh(me2)
        bpy.data.meshes.remove(me2)
        ev.to_mesh_clear()
    return out


def normalise(bm):
    """Rotate to front -y, centre x, bottom z = 0, height 1, depth 1 (y in [-1, 0])."""
    bm.transform(TO_FRONT_Y)
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    h = max(zs) - min(zs)
    d = max(ys) - min(ys)
    cx = (max(xs) + min(xs)) / 2
    for v in bm.verts:
        v.co.x = (v.co.x - cx) / h
        v.co.z = (v.co.z - min(zs)) / h
        v.co.y = (v.co.y - max(ys)) / d
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    return (max(xs) - min(xs)) / h


def split_save(bm, key):
    """Store front caps (normal ~ -y) and everything else as two meshes."""
    bm.normal_update()
    face = bm.copy()
    side = bm.copy()
    bmesh.ops.delete(face, geom=[f for f in face.faces if f.normal.y > -0.9], context="FACES")
    bmesh.ops.delete(side, geom=[f for f in side.faces if f.normal.y <= -0.9 or f.normal.y > 0.9], context="FACES")
    tris = {}
    for suffix, part in (("face", face), ("side", side)):
        me = bpy.data.meshes.new(f"{key}_{suffix}")
        part.to_mesh(me)
        me.use_fake_user = True
        tris[suffix] = sum(len(p.vertices) - 2 for p in me.polygons)
        part.free()
    return tris


def ring_objects(key, rings):
    """Filled 2D curve (x, z rings -> curve x, y) from letters.json; holes by nesting."""
    cu = bpy.data.curves.new(f"crv_{key}", "CURVE")
    cu.dimensions = "2D"
    for ring in rings:
        sp = cu.splines.new("POLY")
        sp.points.add(len(ring) - 1)
        for p, (x, z) in zip(sp.points, ring):
            p.co = (x, z, 0.0, 1.0)
        sp.use_cyclic_u = True
    obj = bpy.data.objects.new(f"crv_{key}", cu)
    bpy.context.scene.collection.objects.link(obj)
    return [obj]


def to_sign_frame(bm, depth):
    """Unit letters.json frame -> sign frame: front caps at y = -1, back at y = 0."""
    bm.transform(TO_FRONT_Y)
    ys = [v.co.y for v in bm.verts]
    y_max = max(ys)
    for v in bm.verts:
        v.co.y = (v.co.y - y_max) / depth if depth else INLAY_Y
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.triangulate(bm, faces=bm.faces)


def add_uv(me, aspect):
    """Planar UV over the whole set: u across the word, v up (texture spans the letters)."""
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (co.x / aspect + 0.5, co.z)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = {}
    bpy.ops.import_curve.svg(filepath=str(SVG))
    logo = [o for o in bpy.data.objects if o.type == "CURVE"]
    bm = mesh_from_curves(logo, 0.004)
    info["mtr_logo"] = {"aspect": normalise(bm)}
    info["mtr_logo"]["tris"] = split_save(bm, "mtr_logo")
    bm.free()
    letters = json.loads(LETTERS.read_text())
    for key in ("mtr_word", "mtr_1924", "mtr_1924_in", "mtr_1924_line"):
        spec = letters[key]
        objs = ring_objects(key, spec["rings"])
        inlay = key in INLAYS
        bm = mesh_from_curves(objs, 0.0 if inlay else 0.04)
        to_sign_frame(bm, 0.0 if inlay else 0.08)
        info[key] = {"aspect": spec["aspect"]}
        if inlay:
            me = bpy.data.meshes.new(f"{key}_face")
            bm.to_mesh(me)
            me.use_fake_user = True
            add_uv(me, spec["aspect"])
            info[key]["tris"] = {"face": len(me.polygons)}
        else:
            info[key]["tris"] = split_save(bm, key)
            add_uv(bpy.data.meshes[f"{key}_face"], spec["aspect"])
        bm.free()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    (HERE / "mtr_sign.json").write_text(json.dumps(info, indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "mtr_sign.blend"))
    print("MTR_SIGN", json.dumps(info))


main()
