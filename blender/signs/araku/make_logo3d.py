"""Extrude the official ARAKU Coffee logo into 3D channel letters (run on m071 in Blender).

    ~/opt/blender -b -P make_logo3d.py

"araku" comes straight from the official header SVG (logo_wordmark_official.svg, exact vector);
"COFFEE" from the vtracer trace of the official black logo PNG (logo_traced.svg), since the SVG carries
the wordmark only. The SVG word is fitted onto the traced word's bounding box, so the two lines keep the
official lockup spacing. "tm" is a small superscript TM set in Blender's bundled sans (a stand-in: the
storefront shows a TM, the official files an (R)).

Writes logo3d.json ({"aspect", "word", "coffee", "tm": {verts, faces}}; 1 unit = logo width, x right,
z up, front face at y = -DEPTH, back at y = 0) and logo3d.glb.
"""

import json
import re
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
DEPTH = 0.015  # of logo width: ~3 cm deep letters on the 2 m sign
SPLIT = 0.30  # traced glyphs whose centre sits below this fraction of the height are COFFEE
TM_HEIGHT = 0.12  # TM cap height as a fraction of the word height
TM_GAP = 0.003  # of logo width, right of the "u"


def curve_pieces(svg, res=4):
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=str(svg))
    curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    dg = bpy.context.evaluated_depsgraph_get()
    pieces = []
    for o in curves:
        o.data.dimensions = "2D"
        o.data.fill_mode = "BOTH"
        o.data.resolution_u = res
    dg.update()
    for o in curves:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        tmp = bmesh.new()
        tmp.from_mesh(me)
        tmp.transform(o.matrix_world)
        ev.to_mesh_clear()
        if tmp.verts:
            pieces.append(tmp)
    for o in curves:
        bpy.data.objects.remove(o)
    return pieces


TOKEN = re.compile(r"[MLHVCZmlhvcz]|-?\d*\.?\d+(?:e-?\d+)?")
BEZIER_STEPS = 12


def svg_subpaths(d):
    """Flatten one SVG path (absolute M L H V C Z, as in the official file) into closed polylines."""
    toks = TOKEN.findall(d)
    i, cmd, cur, start, out, poly = 0, None, (0.0, 0.0), (0.0, 0.0), [], []

    def num():
        nonlocal i
        i += 1
        return float(toks[i - 1])

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
        if cmd in "Zz":
            if len(poly) > 2:
                out.append(poly)
            poly, cur = [], start
            continue
        if cmd not in "MLHVC":
            raise ValueError(f"unsupported SVG command {cmd}")
        if cmd == "M":
            if len(poly) > 2:
                out.append(poly)
            cur = start = (num(), num())
            poly = [cur]
            cmd = "L"
            continue
        if cmd == "L":
            cur = (num(), num())
        elif cmd == "H":
            cur = (num(), cur[1])
        elif cmd == "V":
            cur = (cur[0], num())
        else:
            p0, p1, p2, p3 = cur, (num(), num()), (num(), num()), (num(), num())
            for k in range(1, BEZIER_STEPS + 1):
                t = k / BEZIER_STEPS
                a, b, c, e = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3
                poly.append((a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1]))
            cur = p3
            continue
        poly.append(cur)
    if len(poly) > 2:
        out.append(poly)
    return out


def svg_pieces(svg):
    """One bmesh per <path>, filled with holes (scanfill), y flipped to point up, exact to the vector."""
    pieces = []
    for d in re.findall(r' d="([^"]+)"', Path(svg).read_text()):
        polys = []
        for poly in svg_subpaths(d):
            pts = [Vector((x, -y, 0.0)) for x, y in poly]
            dedup = [p for j, p in enumerate(pts) if (p - pts[j - 1]).length > 1e-6]
            polys.append(dedup)
        bm = bmesh.new()
        flat = [p for poly in polys for p in poly]
        verts = [bm.verts.new(p) for p in flat]
        for tri in tessellate_polygon(polys):
            try:
                bm.faces.new([verts[j] for j in tri])
            except ValueError:
                pass
        for f in bm.faces:
            if f.normal.z < 0:
                f.normal_flip()
        pieces.append(bm)
    return pieces


def bbox(bms):
    xs = [v.co.x for bm in bms for v in bm.verts]
    ys = [v.co.y for bm in bms for v in bm.verts]
    return min(xs), min(ys), max(xs), max(ys)


def merge(bms):
    out = bmesh.new()
    for tmp in bms:
        m = bpy.data.meshes.new("t")
        tmp.to_mesh(m)
        out.from_mesh(m)
        bpy.data.meshes.remove(m)
    return out


bpy.ops.wm.read_factory_settings(use_empty=True)
traced = curve_pieces(HERE / "logo_traced.svg")
x0, ylo, x1, yhi = bbox(traced)
word_t, coffee_t = [], []
for tmp in traced:
    cy = sum(v.co.y for v in tmp.verts) / len(tmp.verts)
    (coffee_t if (cy - ylo) / (yhi - ylo) < SPLIT else word_t).append(tmp)
tx0, ty0, tx1, ty1 = bbox(word_t)
official = svg_pieces(HERE / "logo_wordmark_official.svg")
sx0, sy0, sx1, sy1 = bbox(official)
for bm in official:  # fit the exact vector onto the traced word's box (same lockup, sharper letters)
    for v in bm.verts:
        v.co.x = tx0 + (v.co.x - sx0) / (sx1 - sx0) * (tx1 - tx0)
        v.co.y = ty0 + (v.co.y - sy0) / (sy1 - sy0) * (ty1 - ty0)
parts = {"word": merge(official), "coffee": merge(coffee_t)}

# superscript TM in Blender's bundled font, top-right of the "u"
txt = bpy.data.curves.new("tm", "FONT")
txt.body = "TM"
txt.size = 1.0
tob = bpy.data.objects.new("tm", txt)
bpy.context.scene.collection.objects.link(tob)
bpy.context.view_layer.update()
me = tob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
tm = bmesh.new()
tm.from_mesh(me)
tob.to_mesh_clear()
mx0, my0, mx1, my1 = bbox([tm])
scale = TM_HEIGHT * (ty1 - ty0) / (my1 - my0)
width = x1 - x0
for v in tm.verts:
    v.co.x = tx1 + TM_GAP * width + (v.co.x - mx0) * scale
    v.co.y = ty1 - (my1 - my0) * scale + (v.co.y - my0) * scale
    v.co.z = 0.0
parts["tm"] = tm

allx0, ally0, allx1, ally1 = bbox(list(parts.values()))
width = allx1 - allx0
out = {"aspect": width / (ally1 - ally0)}
for key, bm in parts.items():
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=width * 1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=0.02, verts=bm.verts, edges=bm.edges)
    for v in bm.verts:
        v.co = ((v.co.x - allx0) / width, 0.0, (v.co.y - ally0) / width)
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    for v in (e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)):
        v.co.y = -DEPTH
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.index_update()
    out[key] = {
        "verts": [[round(c, 5) for c in v.co] for v in bm.verts],
        "faces": [[v.index for v in f.verts] for f in bm.faces],
    }
    mesh = bpy.data.meshes.new(f"araku_logo_{key}")
    bm.to_mesh(mesh)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(mesh.name, mesh))
    print(key, len(out[key]["verts"]), "verts", len(out[key]["faces"]), "tris")
bpy.data.objects.remove(tob)
(HERE / "logo3d.json").write_text(json.dumps(out, separators=(",", ":")))
bpy.ops.export_scene.gltf(filepath=str(HERE / "logo3d.glb"), export_format="GLB")
print("aspect", out["aspect"])
