"""Procedural hair cards grown over the MakeHuman hair shell.

The CC0 MakeHuman hair meshes read as a solid helmet up close. This module keeps
the shell as a dark under-layer (shrunk a few millimetres toward the scalp) and
grows alpha-textured strand cards over it: each card starts at a random point on
the shell, follows a comb field (away from a whorl or a parting, with gravity)
while staying on the shell surface, lies flat along the surface like a real hair
card, and tapers to a wispy tip. A few cards lift off at the tip as flyaways.

The cards carry a generated strand atlas (thin tapered strands with per-strand
colour variation) with alpha, so the silhouette breaks up into strands both in
Cycles and in the web GLB (alpha-tested there).

Used from specs.py: hair_cards(B, ctx, style) with a style dict (see STYLES).
"""

import math
import os
import random

import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

# comb fields: whorl in shell-bbox fractions (x: -1..1 left/right, y: -1 front..1 back, z: 0 bottom..1 top)
STYLES = {
    # short textured crop, slight side sweep to the character's right on top
    "crop": dict(field="whorl", whorl=(0.1, 0.45, 0.95), sweep=(-0.35, -0.25, 0.0), gravity=0.35,
                 cards=520, length=(0.035, 0.075), width=(0.014, 0.022), segs=5, lift=(0.0025, 0.0065),
                 flyaway=0.06, wave=0.25),
    # thicker, longer on top, swept to one side (college guy)
    "sweep": dict(field="whorl", whorl=(0.25, 0.4, 0.95), sweep=(-0.6, -0.1, 0.1), gravity=0.3,
                  cards=540, length=(0.045, 0.095), width=(0.016, 0.026), segs=5, lift=(0.003, 0.009),
                  flyaway=0.08, wave=0.35),
    # older man: combed back and to the side, a little messy
    "combed": dict(field="whorl", whorl=(0.35, -0.6, 0.9), sweep=(-0.2, 0.5, 0.0), gravity=0.4,
                   cards=480, length=(0.04, 0.08), width=(0.014, 0.022), segs=5, lift=(0.002, 0.006),
                   flyaway=0.12, wave=0.45),
    # long hair pulled back from a centre parting into a bun / braid at the nape
    "pulled_back": dict(field="parting", gravity=0.55, cards=560, length=(0.07, 0.15), width=(0.016, 0.026),
                        segs=7, lift=(0.0015, 0.005), flyaway=0.05, wave=0.2, zmin=0.03),
}


def _shell_world(o):
    me = o.data
    verts = [o.matrix_world @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    return verts, polys


def strand_atlas(path, base_hex, cols=4, size=512, seed=5, grey=False):
    """RGBA atlas: `cols` card variants side by side, v = 0 at the root (top row)."""
    rng = np.random.default_rng(seed)
    img = np.zeros((size, size, 4), np.float32)
    base = np.array([int(base_hex[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
    cw = size // cols
    ys = np.arange(size, dtype=np.float32) / (size - 1)
    for c in range(cols):
        n = 34 + c * 6
        for _ in range(n):
            x0 = c * cw + rng.uniform(0.06, 0.94) * cw
            end = rng.uniform(0.62, 1.0)
            amp = rng.uniform(0.3, 2.2)
            ph = rng.uniform(0, 6.28)
            freq = rng.uniform(4, 11)
            wpx = rng.uniform(0.7, 1.6)
            shade = rng.uniform(0.7, 1.35)
            if grey:
                shade = rng.choice([rng.uniform(0.35, 0.6), rng.uniform(0.9, 1.3)])
            for yi, v in enumerate(ys):
                if v > end:
                    break
                x = x0 + amp * math.sin(ph + v * freq) + (v ** 2) * rng.normal(0, 0.15)
                xi = int(x)
                t = v / end
                a = 0.95 * (1.0 - t ** 3) * min(1.0, v / 0.03 + 0.4)
                col = base * shade * (0.7 + 0.3 * t)
                for dx in range(-1, 3):
                    xx = xi + dx
                    if xx < c * cw or xx >= (c + 1) * cw:
                        continue
                    cov = max(0.0, 1.0 - abs(xx + 0.5 - x) / wpx)
                    if cov <= 0:
                        continue
                    aa = a * cov
                    prev = img[yi, xx, 3]
                    img[yi, xx, :3] = img[yi, xx, :3] * (1 - aa) + col * aa if prev > 0 else col
                    img[yi, xx, 3] = min(1.0, prev + aa)
    # dilate colour under zero alpha so mip/filtering does not bleed black
    rgb = img[..., :3].copy()
    mask = img[..., 3] > 0.02
    for _ in range(6):
        pil = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
        grown = np.asarray(pil).astype(np.float32) / 255
        rgb[~mask] = grown[~mask]
        mask = mask | (grown.sum(-1) > 0)
    img[..., :3] = rgb
    out = (np.clip(img, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(path)
    return path


def _field(style, p, bb):
    (x0, y0, z0), (x1, y1, z1) = bb
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
    if style["field"] == "parting":
        # away from a centre parting on the front-top, then back toward the nape
        top_front = Vector((cx, y0 + 0.15 * (y1 - y0), z1))
        side = 1.0 if p.x >= cx else -1.0
        d = Vector((side * 0.8 * max(0.0, 1 - abs(p.x - cx) / (0.6 * hx)), 1.0, -0.5))
        d += (p - top_front).normalized() * 0.4
        return d
    wx, wy, wz = style["whorl"]
    w = Vector((cx + wx * hx, cy + wy * hy, z0 + wz * (z1 - z0)))
    d = (p - w)
    d.z *= 0.6
    d = d.normalized() + Vector(style.get("sweep", (0, 0, 0))) * max(0.0, (p.z - (z0 + 0.6 * (z1 - z0))) / (0.4 * (z1 - z0)))
    return d


def hair_cards(B, ctx, shell_key, style, hex_color, seed=11, grey=False, name="hair_cards"):
    """Grow cards over ctx['parts'][shell_key]; returns the card object (rigid on the head bone)."""
    st = dict(STYLES[style]) if isinstance(style, str) else dict(style)
    shell = ctx["parts"][shell_key]
    arm = ctx["arm"]
    verts, polys = _shell_world(shell)
    bvh = BVHTree.FromPolygons(verts, polys)
    xs = [v.x for v in verts]
    ys = [v.y for v in verts]
    zs = [v.z for v in verts]
    head = B.bone_head(arm, "head")
    bb = ((min(xs), min(ys), max(head.z, min(zs))), (max(xs), max(ys), max(zs)))
    zmin = head.z + st.get("zmin", 0.02)
    # area-weighted root sampling over shell faces above zmin (skip hanging ponytails / braids)
    tris = []
    for p in polys:
        for k in range(1, len(p) - 1):
            a, b, c = verts[p[0]], verts[p[k]], verts[p[k + 1]]
            cen = (a + b + c) / 3
            if cen.z < zmin:
                continue
            area = (b - a).cross(c - a).length / 2
            if area > 0:
                tris.append((a, b, c, area))
    if not tris:
        return None
    acc = np.cumsum([t[3] for t in tris])
    rng = random.Random(seed)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    cols = 4
    n_ok = 0
    for _k in range(st["cards"] * 3):
        if n_ok >= st["cards"]:
            break
        r = rng.random() * acc[-1]
        i = int(np.searchsorted(acc, r))
        a, b, c, _ar = tris[min(i, len(tris) - 1)]
        u, v = rng.random(), rng.random()
        if u + v > 1:
            u, v = 1 - u, 1 - v
        p = a + (b - a) * u + (c - a) * v
        length = rng.uniform(*st["length"])
        segs = st["segs"]
        step = length / segs
        rot = rng.uniform(-0.3, 0.3)
        pts, nrms = [], []
        loc, nrm, _i, _d = bvh.find_nearest(p)
        if loc is None:
            continue
        p = loc
        wave_ph = rng.uniform(0, 6.28)
        for s in range(segs + 1):
            loc, nrm, _i, _d = bvh.find_nearest(p)
            if loc is None:
                break
            pts.append(loc)
            nrms.append(nrm)
            d = _field(st, loc, bb) + Vector((0, 0, -st["gravity"]))
            d = d - nrm * d.dot(nrm)
            if d.length < 1e-5:
                break
            d.normalize()
            side = nrm.cross(d)
            ang = rot + st["wave"] * math.sin(wave_ph + s * 1.3)
            d = (d * math.cos(ang) + side * math.sin(ang)).normalized()
            nxt = loc + d * step
            loc2, _n2, _i2, _d2 = bvh.find_nearest(nxt)
            if loc2 is None or (loc2 - nxt).length > step * 0.7:
                break
            p = loc2
        if len(pts) < 3:
            continue
        n_ok += 1
        lift0 = rng.uniform(*st["lift"])
        fly = rng.random() < st["flyaway"]
        w0 = rng.uniform(*st["width"])
        col = rng.randrange(cols)
        m = len(pts)
        rows = []
        for j, (q, nm) in enumerate(zip(pts, nrms)):
            t = j / (m - 1)
            tan = (pts[min(j + 1, m - 1)] - pts[max(j - 1, 0)]).normalized()
            side = tan.cross(nm).normalized()
            lift = lift0 + (0.012 * t ** 2 if fly else 0.0025 * t)
            w = w0 * (1.0 - 0.55 * t)
            cq = q + nm * lift
            # slight cupping: edges sit a little lower than the spine of the card
            rows.append([bm.verts.new(cq - side * w / 2 - nm * 0.0012), bm.verts.new(cq + side * w / 2 - nm * 0.0012)])
        u0, u1 = col / cols + 0.004, (col + 1) / cols - 0.004
        for j in range(m - 1):
            f = bm.faces.new((rows[j][0], rows[j][1], rows[j + 1][1], rows[j + 1][0]))
            v0, v1 = 1 - j / (m - 1), 1 - (j + 1) / (m - 1)
            for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uvl].uv = uv
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = B.mesh_from_bm(bm, name)
    # outward-facing normals (cards are single sided in glTF unless doubleSided; material is double sided)
    for poly in obj.data.polygons:
        c = poly.center
        loc, nrm, _i, _d = bvh.find_nearest(c)
        if loc is not None and poly.normal.dot(nrm) < 0:
            poly.flip()
    path = os.path.join(ctx["work"], f"{name}_atlas.png")
    strand_atlas(path, hex_color, cols=cols, seed=seed, grey=grey)
    img = B.load_image(path, f"{name}_atlas_a")
    m = B.mat_principled(f"hair_cards_{ctx['spec']['id']}", image=img, rough=0.5, alpha="tex")
    m.use_backface_culling = False
    B.set_single_material(obj, m)
    B.rigid(obj, arm, "head")
    obj["keep_res"] = True
    print("HAIR cards", n_ok, "tris", B.tri_count(obj))
    # the shell becomes a darker under-layer, shrunk toward the scalp so cards sit proud of it
    for vtx in shell.data.vertices:
        vtx.co -= vtx.normal * 0.0015
    shell["dec_bias"] = 0.6
    return obj


def darken_shell(B, ctx, shell_key, hex_color):
    """Shell texture -> near-solid dark hair colour (alpha kept) so gaps between cards read as depth."""
    shell = ctx["parts"][shell_key]
    src = B.material_image_path(shell)
    if not src:
        return
    out = os.path.join(ctx["work"], f"{shell_key}_under.png")
    im = Image.open(src).convert("RGBA")
    a = np.asarray(im).astype(np.float32) / 255
    base = np.array([int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
    lum = a[..., :3].mean(-1, keepdims=True)
    a[..., :3] = base * (0.45 + 0.35 * lum / max(float(lum.mean()), 1e-3) * 0.5)
    # r7: fill the parting / thin areas of the shell alpha so the scalp skin never shows through as a
    # bright patch on the crown (critic r2); the hairline edge stays soft through the blur
    alpha = Image.fromarray((a[..., 3] * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(15))
    alpha = alpha.filter(ImageFilter.GaussianBlur(3))
    a[..., 3] = np.clip(np.maximum(a[..., 3] * 2.0, np.asarray(alpha).astype(np.float32) / 255 * 3.0), 0, 1)
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGBA").save(out)
    B.set_image(shell, out, f"{shell_key}_under_{ctx['spec']['id']}")
