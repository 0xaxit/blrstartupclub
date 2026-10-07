"""Prep step (run on m071): official Kinara Capital SVG -> extruded stand-off letters.

    ~/opt/blender -b -P blender/signs/kinara/build_sign.py

Source: https://kinaracapital.com/wp-content/uploads/2024/12/kinara-logo-color.svg
(117x44, viewBox added). Imports the SVG as curves, extrudes them, converts to
mesh and merges by fill colour into two meshes, `kinara_logo_red` (#CA202F) and
`kinara_logo_grey` (#676868).

Output frame (metres): logo reads along +x, up is +z, faces -y. Horizontal
centre at x = 0, bottom at z = 0, back face at y = 0, front face at y = -DEPTH.
Width is WIDTH. Saved as kinara_logo.blend (loaded by landmarks/kinara.py) and
kinara_logo.glb (for inspection).
"""

from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
SVG = HERE / "kinara-logo-color.svg"
WIDTH = 1.0  # unit width; the landmark scales x/z to the fascia and sets depth
DEPTH = 1.0  # unit depth; scaled separately in build()
RESOLUTION = 6
RED = (0xCA, 0x20, 0x2F)


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def is_red(obj):
    mat = obj.active_material
    if mat is None:
        return True
    col = mat.diffuse_color
    target = [srgb_to_linear(v / 255) for v in RED]
    return sum(abs(a - b) for a, b in zip(col[:3], target)) < 0.15


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_curve.svg(filepath=str(SVG))
curves = [o for o in bpy.data.objects if o.type == "CURVE"]
print("imported", len(curves), [(o.name, o.active_material.name if o.active_material else None,
                                  tuple(round(c, 3) for c in o.active_material.diffuse_color) if o.active_material else None)
                                 for o in curves])

groups = {"red": bmesh.new(), "grey": bmesh.new()}
depsgraph = bpy.context.evaluated_depsgraph_get()
for obj in curves:
    obj.data.resolution_u = RESOLUTION
    obj.data.dimensions = "2D"
    obj.data.fill_mode = "BOTH"
    obj.data.extrude = 0.5  # symmetric, total 1.0 in curve units; rescaled below
    obj.data.offset = 0.0
depsgraph.update()
bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
for obj in curves:
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    tmp = bmesh.new()
    tmp.from_mesh(me)
    tmp.transform(obj.matrix_world)
    key = "red" if is_red(obj) else "grey"
    me2 = bpy.data.meshes.new("tmp")
    tmp.to_mesh(me2)
    tmp.free()
    groups[key].from_mesh(me2)
    ev.to_mesh_clear()

# common bbox in xy for normalisation
xs, ys = [], []
for bm in groups.values():
    for v in bm.verts:
        xs.append(v.co.x)
        ys.append(v.co.y)
zs = [v.co.z for bm in groups.values() for v in bm.verts]
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
z0, z1 = min(zs), max(zs)
s = WIDTH / (x1 - x0)
print("bbox", x0, x1, y0, y1, z0, z1, "aspect", (x1 - x0) / (y1 - y0))

# svg (x, y, z_extrude) -> out (x, -z, y): svg y up becomes z up, extrusion along -y
for name, bm in groups.items():
    for v in bm.verts:
        x, y, z = v.co
        nx = (x - (x0 + x1) / 2) * s
        nz = (y - y0) * s
        ny = -(z - z0) / (z1 - z0) * DEPTH
        v.co = Vector((nx, ny, nz))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"kinara_logo_{name}")
    bm.to_mesh(me)
    bm.free()
    mat = bpy.data.materials.new(f"kinara_logo_{name}")
    mat.diffuse_color = (*[srgb_to_linear(c / 255) for c in (RED if name == "red" else (0x67, 0x68, 0x68))], 1.0)
    me.materials.append(mat)
    ob = bpy.data.objects.new(f"kinara_logo_{name}", me)
    bpy.context.scene.collection.objects.link(ob)
    print(name, "verts", len(me.vertices), "tris", sum(len(p.vertices) - 2 for p in me.polygons))

for o in curves:
    bpy.data.objects.remove(o)
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "kinara_logo.blend"))
bpy.ops.export_scene.gltf(filepath=str(HERE / "kinara_logo.glb"), export_format="GLB", export_yup=True)
print("DONE sign")
