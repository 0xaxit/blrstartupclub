"""Prep step (run in Blender): official Rameshwaram Cafe SVGs -> extruded sign letters.

    $BLENDER_BIN -b -P blender/signs/rameshwaram/build_sign.py

Sources (src/):
  Footer-logo.svg    official stacked lockup (kolam mark over THE / RAMESHWARAM / CAFE), #A35429,
                     https://therameshwaramcafe.org/wp-content/uploads/2025/10/Footer-logo.svg
  kannada_wordmark.svg  "ದಿ ರಾಮೇಶ್ವರಂ ಕೆಫೆ" shaped by make_kannada.py (Noto Serif Kannada Bold stand-in)

Writes rameshwaram_sign.blend (+ .glb for inspection) holding meshes
  rameshwaram_sign_mark     the kolam mark      } both in the lockup frame: lockup width 1,
  rameshwaram_sign_word     the three text lines } x centred, bottom z = 0
  rameshwaram_sign_the / _ram / _cafe  the lockup's three words, each in its own frame (width 1, x centred,
                            bottom z = 0), for the forecourt wall's plate-and-fascia layout
  rameshwaram_sign_kannada  the stacked, centred Kannada face, own frame: width 1, x centred, bottom z = 0
  rameshwaram_sign_kn_line  Kannada on one line, own frame: width 1, x centred, bottom z = 0
  rameshwaram_sign_en_line  "THE RAMESHWARAM CAFE" on one line, rebuilt from the official lockup's
                            letter paths (THE and CAFE scaled to the RAMESHWARAM cap height), own
                            frame: width 1, x centred, bottom z = 0
Frame: x right, z up, front faces -y, back face at y = 0, front face at y = -1 (depth unit;
the landmark scales y to the letter depth). rameshwaram_sign.json records each mesh's bbox. halo_src.json holds each mesh's front-face
triangles in (x, z) for make_textures.py, which rasterises the halo glows and the logo decal.
Outlines are filled with the nonzero rule (shapely) and triangulated with shapely's constrained
Delaunay (holes respected); the kolam mark is
thickened by MARK_OFFSET (a buffer, as a fraction of its width) so its strokes read at
the chunky weight of the real brass mark.
"""

import json
import re
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import blr_paths  # noqa: E402

sys.path.insert(0, str(blr_paths.PYLIB))  # shapely (see blender/README.md)
from shapely.geometry import LineString  # noqa: E402
from shapely import constrained_delaunay_triangles  # noqa: E402
from shapely.ops import polygonize, unary_union  # noqa: E402

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
TMP = Path("/tmp/rameshwaram_sign_parts")
PATH_RE = re.compile(r"<path\b[^>]*>")
D_RE = re.compile(r'\sd="([^"]+)"')
FILL_RE = re.compile(r'\sfill="([^"]+)"')
SAMPLES = 5  # points per bezier segment
SIMPLIFY = 0.0006  # outline simplification tolerance, fraction of width
MARK_OFFSET = 0.0015  # fraction of the mark's width


def paths_of(svg):
    out = []
    for tag in PATH_RE.findall(svg.read_text()):
        fill = FILL_RE.search(tag)
        if fill and fill.group(1).lower() in ("white", "#fff", "#ffffff", "none"):
            continue  # the mask rectangle
        out.append(D_RE.search(tag).group(1))
    return out


def write_svg(name, view_box, ds):
    TMP.mkdir(exist_ok=True)
    path = TMP / name
    body = "".join(f'<path d="{d}" fill="#000"/>' for d in ds)
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">{body}</svg>')
    return path


def _winding(pt, ring):
    """Winding number of closed polyline `ring` around pt (nonzero fill rule)."""
    x, y = pt
    w = 0
    n = len(ring)
    for i in range(n):
        (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]
        cross = (x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)
        if y0 <= y < y1 and cross > 0:
            w += 1
        elif y1 <= y < y0 and cross < 0:
            w -= 1
    return w


def _rings(curves):
    """Flatten imported SVG curve splines into closed (x, y) rings in world space."""
    rings = []
    for obj in curves:
        mw = obj.matrix_world
        for sp in obj.data.splines:
            if sp.type == "BEZIER":
                bp = sp.bezier_points
                pts = []
                for i in range(len(bp)):
                    a, b = bp[i], bp[(i + 1) % len(bp)]
                    seg = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, SAMPLES + 1)
                    pts.extend(seg[:-1])
            else:
                pts = [p.co.xyz for p in sp.points]
            ring = [((mw @ p).x, (mw @ p).y) for p in pts]
            if len(ring) >= 3:
                rings.append(ring)
    return rings


def _nonzero_fill(rings):
    """Exact nonzero fill of possibly self-overlapping outline rings (the official SVGs are stroke
    outlines that cross themselves; Blender's curve fill turns those into holes and slivers)."""
    lines = [LineString(r + [r[0]]) for r in rings]
    faces = polygonize(unary_union(lines))
    keep = []
    for face in faces:
        pt = face.representative_point().coords[0]
        if sum(_winding(pt, r) for r in rings):
            keep.append(face)
    return unary_union(keep)


def import_group(svg_path, offset=0.0):
    """Import an SVG, fill it with the nonzero rule, optionally thicken it by `offset` (fraction of its
    width), triangulate and extrude (depth 1 in curve units). Returns one bmesh."""
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=str(svg_path))
    curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    bpy.context.view_layer.update()
    rings = _rings(curves)
    for obj in curves:
        bpy.data.objects.remove(obj)
    shape = _nonzero_fill(rings)
    minx, _miny, maxx, _maxy = shape.bounds
    width = maxx - minx
    if offset:
        shape = shape.buffer(offset * width, quad_segs=2, join_style="mitre", mitre_limit=2.0)
    shape = shape.simplify(SIMPLIFY * width, preserve_topology=True)
    polys = list(shape.geoms) if hasattr(shape, "geoms") else [shape]
    bm = bmesh.new()
    for poly in polys:
        if poly.is_empty:
            continue
        loops = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
        index = {}
        front, back = [], []
        for loop in loops:
            fr, bk = [], []
            for x, y in loop:
                f, b = bm.verts.new((x, y, 1.0)), bm.verts.new((x, y, 0.0))
                index[(round(x, 9), round(y, 9))] = (f, b)
                fr.append(f)
                bk.append(b)
            front.append(fr)
            back.append(bk)
        # constrained Delaunay respects the holes (mathutils.tessellate_polygon filled the kolam's
        # many interior fields and cut slivers into its petals)
        for tri in constrained_delaunay_triangles(poly).geoms:
            pts = list(tri.exterior.coords)[:3]
            try:
                vs = [index[(round(x, 9), round(y, 9))] for x, y in pts]
            except KeyError:
                continue
            for verts in ((vs[0][0], vs[1][0], vs[2][0]), (vs[2][1], vs[1][1], vs[0][1])):
                try:
                    bm.faces.new(verts)
                except ValueError:
                    pass
        for rf, rb in zip(front, back):
            n = len(rf)
            for i in range(n):
                j = (i + 1) % n
                try:
                    bm.faces.new((rb[i], rb[j], rf[j], rf[i]))
                except ValueError:
                    pass
    return bm


def bbox(bms):
    vs = [v.co for bm in bms for v in bm.verts]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    return lo, hi


def normalise(bms, centre_x=True):
    """Map svg-import coords (x, y up, z extrude) to (x, -depth, y): width 1, bottom 0."""
    lo, hi = bbox(bms)
    s = 1.0 / (hi.x - lo.x)
    for bm in bms:
        for v in bm.verts:
            x, y, z = v.co
            nx = (x - ((lo.x + hi.x) / 2 if centre_x else lo.x)) * s
            v.co = Vector((nx, -(z - lo.z) / max(hi.z - lo.z, 1e-9), (y - lo.y) * s))


def save(name, bm, meta):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    lo, hi = bbox([bm])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    meta[name] = {"min": list(lo), "max": list(hi), "tris": tris}
    print(name, "tris", tris, "bbox", tuple(round(c, 3) for c in lo), tuple(round(c, 3) for c in hi))


def line_from_groups(groups, gap=0.35):
    """Lay imported letter groups (bmeshes, svg-import coords) side by side on one baseline,
    each scaled to the cap height of the tallest; gap is in cap heights."""
    boxes = [bbox([bm]) for bm in groups]
    cap = max(hi.y - lo.y for lo, hi in boxes)
    x = 0.0
    for bm, (lo, hi) in zip(groups, boxes):
        k = cap / (hi.y - lo.y)
        for v in bm.verts:
            v.co = Vector((x + (v.co.x - lo.x) * k, (v.co.y - lo.y) * k, v.co.z))
        x += (hi.x - lo.x) * k + gap * cap
    out = groups[0]
    for bm in groups[1:]:
        me = bpy.data.meshes.new("tmp")
        bm.to_mesh(me)
        out.from_mesh(me)
        bpy.data.meshes.remove(me)
        bm.free()
    return out


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lockup = paths_of(SRC / "Footer-logo.svg")
    # the mark is the one long path; the letters are the rest
    mark_d = max(lockup, key=len)
    word_ds = [d for d in lockup if d is not mark_d]
    mark = import_group(write_svg("mark.svg", "0 0 320 246", [mark_d]), offset=MARK_OFFSET)
    word = import_group(write_svg("word.svg", "0 0 320 246", word_ds))
    normalise([mark, word])
    # official letter groups by document order: THE (3 paths), RAMESHWARAM (11), CAFE (4)
    the = import_group(write_svg("the.svg", "0 0 320 246", word_ds[0:3]))
    ram = import_group(write_svg("ram.svg", "0 0 320 246", word_ds[3:14]))
    cafe = import_group(write_svg("cafe.svg", "0 0 320 246", word_ds[14:18]))
    en_line = line_from_groups([the, ram, cafe])
    normalise([en_line])
    kn_line = import_group(SRC / "kannada_line.svg")
    normalise([kn_line])
    kannada = import_group(SRC / "kannada_wordmark.svg")
    normalise([kannada])
    words = {}
    for key, ds in (("the", word_ds[0:3]), ("ram", word_ds[3:14]), ("cafe", word_ds[14:18])):
        words[key] = import_group(write_svg(f"{key}_own.svg", "0 0 320 246", ds))
        normalise([words[key]])
    meta = {}
    save("rameshwaram_sign_mark", mark, meta)
    save("rameshwaram_sign_word", word, meta)
    save("rameshwaram_sign_kannada", kannada, meta)
    save("rameshwaram_sign_en_line", en_line, meta)
    save("rameshwaram_sign_kn_line", kn_line, meta)
    for key, bm in words.items():
        save(f"rameshwaram_sign_{key}", bm, meta)
    halo = {}
    for ob in bpy.context.scene.collection.objects:
        me = ob.data
        tris = []
        for poly in me.polygons:
            if poly.normal.y < -0.5:  # front faces only
                pts = [me.vertices[i].co for i in poly.vertices]
                tris.append([[round(p.x, 5), round(p.z, 5)] for p in pts])
        halo[ob.name.replace("rameshwaram_sign_", "")] = tris
    (HERE / "halo_src.json").write_text(json.dumps(halo))
    (HERE / "rameshwaram_sign.json").write_text(json.dumps(meta, indent=1))
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "rameshwaram_sign.blend"))
    bpy.ops.export_scene.gltf(filepath=str(HERE / "rameshwaram_sign.glb"), export_format="GLB")
    print("DONE sign")


main()
