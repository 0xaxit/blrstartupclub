"""Build the Postman rooftop sign from the official SVGs (run on m071 in Blender).

    ~/opt/blender -b -P blender/signs/postman/prep_sign.py

Sources (downloaded from voyager.postman.com into src/):
  postman-logo-icon-orange.svg  orange circle + white astronaut/rocket mark (viewBox 32x32)
  postman-logo-orange.svg       horizontal lockup, the seven wordmark letter paths (#FF6C37)

Writes postman_sign.blend (+ postman_sign.glb for inspection) holding meshes
  postman_sign_disc     orange disc, diameter 1, thickness DISC_T (y in ±DISC_T/2)
  postman_sign_mark     white mark raised on both faces (back copy mirrored so it reads right)
  postman_sign_detail   the small orange visor stroke on top of the white mark
  postman_sign_letter_N wordmark letters, cap height 1, stroke depth LETTER_T (y in [-LETTER_T, 0])
Frame: x right, z up, front faces −y; icon centred on the origin; letters start at x = 0, z = 0.
"""

import re
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
TMP = Path("/tmp/postman_sign_parts")
DISC_T = 0.12  # of diameter
MARK_T = 0.018
DETAIL_T = 0.026
LETTER_T = 0.16  # of cap height
PATH_RE = re.compile(r"<path[^>]*?/>")
D_RE = re.compile(r'\sd="([^"]+)"')


def svg_file(name, view_box, paths):
    TMP.mkdir(exist_ok=True)
    path = TMP / name
    body = "".join(f'<path d="{d}" fill="#000"/>' for d in paths)
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">{body}</svg>')
    return path


def import_flat(path):
    """Import an SVG and return one bmesh of filled, flat faces (in Blender's XY plane)."""
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=str(path))
    curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    bm = bmesh.new()
    dg = bpy.context.evaluated_depsgraph_get()
    for o in curves:
        o.data.dimensions = "2D"
        o.data.fill_mode = "BOTH"
        o.data.resolution_u = 5
        o.data.extrude = 0.0
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for o in curves:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        tmp = bmesh.new()
        tmp.from_mesh(me)
        tmp.transform(o.matrix_world)
        ev.to_mesh_clear()
        m = bpy.data.meshes.new("t")
        tmp.to_mesh(m)
        tmp.free()
        bm.from_mesh(m)
        bpy.data.meshes.remove(m)
        bpy.data.objects.remove(o)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return bm


def bounds(bm):
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    return min(xs), min(ys), max(xs), max(ys)


def slab(bm, place, y_front, y_back):
    """Map flat svg-plane verts via place(x, y) -> (x, z) and extrude between y_front and y_back."""
    for v in bm.verts:
        x, z = place(v.co.x, v.co.y)
        v.co = Vector((x, y_front, z))
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for e in ext["geom"]:
        if isinstance(e, bmesh.types.BMVert):
            e.co.y = y_back
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return bm


def mirrored_back(bm):
    """Copy of a front-face relief mirrored to the back face (x → −x, y → −y)."""
    back = bm.copy()
    for v in back.verts:
        v.co = Vector((-v.co.x, -v.co.y, v.co.z))
    bmesh.ops.reverse_faces(back, faces=back.faces[:])
    bmesh.ops.recalc_face_normals(back, faces=back.faces[:])
    return back


def save_mesh(name, bms, mat):
    mesh = bpy.data.meshes.new(name)
    merged = bmesh.new()
    for b in bms:
        m = bpy.data.meshes.new("t")
        b.to_mesh(m)
        merged.from_mesh(m)
        bpy.data.meshes.remove(m)
    merged.to_mesh(mesh)
    merged.free()
    if mat is not None:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.use_fake_user = True
    mesh.use_fake_user = True
    print(name, len(mesh.polygons), "tris")
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # no materials here: landmarks/postman.py assigns postman_orange / postman_white by mesh name
    orange = white = None

    # ---- icon: official 32x32 orange circle + white mark paths
    icon = (SRC / "postman-logo-icon-orange.svg").read_text()
    paths = PATH_RE.findall(icon)
    circle = [D_RE.search(p).group(1) for p in paths if "#ff6c37" in p.lower()]
    whites = [D_RE.search(p).group(1) for p in paths if "fill" not in p.lower()]
    disc_d, detail_d = circle[0], circle[1:]
    disc = import_flat(svg_file("disc.svg", "0 0 32 32", [disc_d]))
    x0, y0, x1, y1 = bounds(disc)
    cx, cy, dia = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0)

    def icon_place(x, y):
        return (x - cx) / dia, (y - cy) / dia

    h = DISC_T / 2
    slab(disc, icon_place, -h, h)
    mark = slab(import_flat(svg_file("mark.svg", "0 0 32 32", whites)), icon_place, -h - MARK_T, -h + 0.002)
    detail = slab(import_flat(svg_file("detail.svg", "0 0 32 32", detail_d)), icon_place,
                  -h - DETAIL_T, -h - MARK_T + 0.002)
    save_mesh("postman_sign_disc", [disc], orange)
    save_mesh("postman_sign_mark", [mark, mirrored_back(mark)], white)
    save_mesh("postman_sign_detail", [detail, mirrored_back(detail)], orange)

    # ---- wordmark: the seven letter paths of the official horizontal lockup
    lockup = (SRC / "postman-logo-orange.svg").read_text()
    letters = []
    for p in PATH_RE.findall(lockup):
        d = D_RE.search(p).group(1)
        first_x = float(re.match(r"M([\d.]+)", d).group(1))
        if first_x > 130:  # left of 130 is the circle mark
            letters.append((first_x, d))
    letters.sort()
    flats = [import_flat(svg_file(f"letter_{i}.svg", "0 0 381.5 115", [d])) for i, (_, d) in enumerate(letters)]
    all_b = [bounds(b) for b in flats]
    lx0 = min(b[0] for b in all_b)
    ly0 = min(b[1] for b in all_b)
    cap = max(b[3] for b in all_b) - ly0

    def word_place(x, y):
        return (x - lx0) / cap, (y - ly0) / cap

    for i, b in enumerate(flats):
        slab(b, word_place, -LETTER_T, 0.0)
        save_mesh(f"postman_sign_letter_{i}", [b], orange)
    out = HERE / "postman_sign.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
    bpy.ops.export_scene.gltf(filepath=str(HERE / "postman_sign.glb"), export_format="GLB")
    print("DONE", out, "letters", len(letters), "cap_svg", cap)


main()
