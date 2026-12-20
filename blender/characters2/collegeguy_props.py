"""collegeguy props: a two-strap backpack and a green Kingfisher bottle in the
right hand. Loaded by collegeguy_build.py, which registers these functions on
the shared `props` module so build2.py can call them by name from chars.py.

backpack: rounded pack on the upper back (rigid on spine_02/03) whose two
straps start inside its top edge, run over each shoulder, down the chest,
under the armpit and back into its bottom corners: one connected piece per
side so nothing floats (techie r1 critic).

kf_bottle: 330 ml long-neck green bottle held by the neck in the right fist
(rigid on hand_r). The right hand is curled further into a grip first. Labels
use the official Kingfisher bird + banner (see collegeguy_labels.py).
"""

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

import blr_paths
import common
import props
from props import _box, _smooth, _strip, body_bvh, body_kd, bone_head, mat, mesh_obj, rigid, skin_like_body

LABELS = str(blr_paths.CHARS2_DIR / "collegeguy" / "labels")


def _cast(bvh, origin, direction, dist=1.5):
    loc, nrm, _i, _d = bvh.ray_cast(Vector(origin), Vector(direction).normalized(), dist)
    return loc, nrm


def _outward(nrm, p, centre):
    away = p - centre
    away.z = 0
    return nrm if nrm.dot(away) >= 0 else -nrm


# --------------------------------------------------------------------------- backpack

def backpack(ctx):
    arm, body = ctx["arm"], ctx["body"]
    spec = ctx["spec"]
    bvh = body_bvh(body)
    s = ctx["height"] / 1.75
    neck = bone_head(arm, "neck_01")
    up_l = bone_head(arm, "upperarm_l")
    bw, bh, bd = spec.get("pack_w", 0.34) * s, 0.43 * s, 0.16 * s
    ztop = neck.z - spec.get("pack_drop", 0.05) * s
    zbot = ztop - bh
    zc = (ztop + zbot) / 2
    # the pack's front face sits on the most protruding point of the back
    yback = -1.0
    for x in (-0.1, -0.05, 0.0, 0.05, 0.1):
        for k in range(9):
            z = zbot + 0.03 + (bh - 0.06) * k / 8
            h, _n = _cast(bvh, (x * s, 0.6, z), (0, -1, 0))
            if h is not None:
                yback = max(yback, h.y)
    yf = yback + 0.006
    ctr = Vector((0, yf + bd / 2, zc))
    place = Matrix.Translation(ctr)
    # main body: rounded box, rear face bulged, a little narrower at the top
    bm = _box(bw, bd, bh, 0.045 * s, 4, pillow=0.0, cuts=4)
    for v in bm.verts:
        x, y, z = v.co.x / (bw / 2), v.co.y / (bd / 2), v.co.z / (bh / 2)
        if y > 0:
            v.co.y += 0.035 * s * max(0.0, 1 - x * x) * max(0.0, 1 - z * z) * min(1.0, y)
        v.co.x *= 1.0 - 0.1 * max(0.0, z)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    body_col = spec.get("pack_color", "#24262b")
    pack = mesh_obj(bm, "pack_body", mat("pack_body", body_col, rough=0.8), sharp_deg=70)
    parts = [pack]
    # front (outer) pocket
    pw, ph, pd = bw * 0.72, bh * 0.44, 0.045 * s
    bm = _box(pw, pd, ph, 0.02 * s, 3, pillow=0.008, cuts=3)
    ypk = bd / 2 + 0.035 * s * 0.55 + pd / 2 - 0.012
    bmesh.ops.transform(bm, matrix=place @ Matrix.Translation((0, ypk, -bh * 0.2)), verts=bm.verts)
    parts.append(mesh_obj(bm, "pack_pocket", mat("pack_pocket", spec.get("pack_pocket", "#2d3036"), rough=0.78),
                          sharp_deg=70))
    # zips: pocket top and the main compartment arc
    zip_m = mat("pack_zip", "#111214", rough=0.5)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=place @ Matrix.Translation((0, ypk + pd / 2 + 0.001, -bh * 0.2 + ph / 2 - 0.02))
                          @ Matrix.Diagonal((pw * 0.86, 0.006, 0.008, 1)))
    parts.append(mesh_obj(bm, "pack_zip_pocket", zip_m))
    arc = []
    for k in range(13):
        a = math.pi * k / 12
        arc.append(Vector((math.cos(a) * bw * 0.46, bd / 2 + 0.03 * s, bh * 0.08 + math.sin(a) * bh * 0.36)))
    arc = [place @ p for p in arc]
    parts.append(_strip(arc, [Vector((0, 1, 0))] * len(arc), 0.008, 0.006, "pack_zip_main", zip_m, closed=False))
    # zip pullers
    pull_m = mat("pack_pull", "#8f9298", rough=0.35, metal=0.8)
    for px in (-0.35, 0.35):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=place @ Matrix.Translation(
            (px * pw, ypk + pd / 2 + 0.006, -bh * 0.2 + ph / 2 - 0.035)) @ Matrix.Diagonal((0.008, 0.004, 0.026, 1)))
        parts.append(mesh_obj(bm, f"pack_pull_{'l' if px > 0 else 'r'}", pull_m))
    # bottom panel, side bottle pockets and a binding round the top (b1: plain toy shell)
    dark = mat("pack_base", spec.get("pack_base", "#141518"), rough=0.75)
    bm = _box(bw * 1.015, bd * 1.03, 0.06 * s, 0.02 * s, 3, cuts=2)
    bmesh.ops.transform(bm, matrix=place @ Matrix.Translation((0, 0.004, -bh / 2 + 0.026 * s)), verts=bm.verts)
    parts.append(mesh_obj(bm, "pack_base", dark, sharp_deg=70))
    for sx in (1, -1):
        bm = _box(0.03 * s, bd * 0.72, bh * 0.3, 0.012 * s, 2, pillow=0.006, cuts=2)
        bmesh.ops.transform(bm, matrix=place @ Matrix.Translation((sx * (bw / 2 - 0.004), 0.01, -bh * 0.27)),
                            verts=bm.verts)
        parts.append(mesh_obj(bm, f"pack_side_{'l' if sx > 0 else 'r'}", mat(f"pack_side_{sx}", "#1b1d22", rough=0.85),
                              sharp_deg=70))
    rim, rim_n = [], []
    for k in range(17):
        a = math.pi * k / 16
        rim.append(place @ Vector((math.cos(a) * bw * 0.5, 0.0, bh * 0.14 + math.sin(a) * bh * 0.37)))
        rim_n.append(Vector((math.cos(a), 0.0, math.sin(a))))
    parts.append(_strip(rim, rim_n, bd * 1.02, 0.012, "pack_binding", dark, closed=False))
    # haul loop on top
    loop = []
    for k in range(9):
        a = math.pi * k / 8
        loop.append(place @ Vector((math.cos(a) * 0.045 * s, 0.0, bh / 2 - 0.004 + math.sin(a) * 0.035 * s)))
    strap_m = mat("pack_strap", spec.get("strap_color", "#17181b"), rough=0.7)
    parts.append(_strip(loop, [Vector((0, 1, 0))] * len(loop), 0.022, 0.006, "pack_loop", strap_m, closed=False))
    for o in parts:
        rigid(o, arm, {"spine_03": 0.65, "spine_02": 0.35})
    # --- straps
    kd = body_kd(body, props.TORSO)
    xs = up_l.x * spec.get("strap_x", 0.66)
    zc_arm = up_l.z - spec.get("strap_end", 0.11) * s  # r4: padded strap ends at the ribcage
    off = 0.009 + 0.5 * (spec.get("strap_thick", 0.017) - 0.017)
    web_m = mat("pack_web", "#101113", rough=0.6)
    buckle_m = mat("pack_buckle", "#0c0c0d", rough=0.4)
    fronts = {}
    for sx, side in ((1, "l"), (-1, "r")):
        pts = []
        a = Vector((sx * 0.075 * s, yf + 0.02, ztop - 0.04))
        pts.append((a, Vector((0, -1, 0))))
        # start just above the shoulder line: from higher up the ray hit the jaw/ear (b1)
        top, top_n = _cast(bvh, (sx * xs, neck.y, neck.z + 0.06 * s), (0, 0, -1), 0.5)
        for u in (0.35, 0.7):
            x = sx * (0.075 * s + (xs - 0.075 * s) * u)
            z = ztop - 0.02 + (top.z - 0.03 - ztop + 0.02) * u
            h, n = _cast(bvh, (x, 0.6, z), (0, -1, 0))
            if h is not None and h.y < yf + 0.03:
                pts.append((h + n * off, n))
        pts.append((top + top_n * off, top_n))
        nf = 5
        for i in range(1, nf + 1):
            u = i / nf
            x = sx * (xs + 0.025 * s * u)
            z = top.z - 0.03 + (zc_arm - top.z + 0.03) * u
            h, n = _cast(bvh, (x, -0.6, z), (0, 1, 0))
            if h is not None:
                pts.append((h + n * off, n))
        n_pad = len(pts) - 1
        ns = 5
        for i in range(1, ns + 1):
            u = i / ns
            phi = math.radians(150 - 105 * u)
            z = zc_arm - 0.02 + (zbot + 0.09 - zc_arm + 0.02) * u
            f, _ = _cast(bvh, (0, -0.6, z), (0, 1, 0))
            b, _ = _cast(bvh, (0, 0.6, z), (0, -1, 0))
            cy = (f.y + b.y) / 2 if f is not None and b is not None else 0.0
            centre = Vector((0, cy, z))
            h, n = _cast(bvh, centre, (sx * math.sin(phi), math.cos(phi), 0), 0.5)
            if h is not None:
                n = _outward(n, h, centre)
                pts.append((h + n * (off + 0.004), n))
        b_anchor = Vector((sx * (bw / 2 - 0.035), yf + 0.015, zbot + 0.06))
        pts.append((b_anchor, Vector((sx * 0.7, -0.7, 0)).normalized()))
        p = _smooth([q[0] for q in pts], 2)
        # smoothing is cyclic in props._smooth: pin the ends back on the pack
        p[0], p[-1] = pts[0][0], pts[-1][0]
        nn = [q[1] for q in pts]
        # padded shoulder strap down to the last chest point, thin webbing from there
        # round the ribs into the pack's bottom corner (r1: "flat ribbons, no adjusters")
        k = n_pad
        pad = _strip(p[:k + 1], nn[:k + 1], 0.062 * s, spec.get("strap_thick", 0.017) * s, f"pack_strap_{side}", strap_m, closed=False)
        web = _strip(p[k:], nn[k:], 0.03 * s, 0.009 * s, f"pack_web_{side}", web_m, closed=False)
        t = (p[k + 1] - p[k - 1]).normalized()
        nb = nn[k].normalized()
        bb = bmesh.new()
        bmesh.ops.create_cube(bb, size=1.0, matrix=Matrix.Translation(p[k] + nb * 0.01)
                              @ Matrix((t.cross(nb).normalized(), nb, t)).transposed().to_4x4()
                              @ Matrix.Diagonal((0.04 * s, 0.009, 0.022, 1)))
        buckle = mesh_obj(bb, f"pack_adjuster_{side}", buckle_m)
        for o in (pad, web, buckle):
            skin_like_body(o, arm, kd)
        fronts[side] = [(q, n) for q, n in zip(p[1:k + 1], nn[1:k + 1])]
        print("PROP pack strap", side, "points", len(pts), "top", tuple(round(c, 3) for c in top))
    # sternum strap across the chest between the two padded straps
    zs = up_l.z - 0.13 * s
    ends = []
    for side in ("l", "r"):
        q, n = min(fronts[side], key=lambda e: abs(e[0].z - zs))
        ends.append((q, n))
    (ql, nl), (qr, nr) = ends
    chest = []
    for i in range(9):
        u = i / 8
        x = ql.x + (qr.x - ql.x) * u
        z = ql.z + (qr.z - ql.z) * u
        h, n = _cast(bvh, (x, -0.6, z), (0, 1, 0))
        if h is None:
            continue
        lift = 0.018 if 0 < i < 8 else 0.02
        chest.append((h + n * lift, n))
    if len(chest) >= 3 and spec.get("sternum", False):  # r2: read as a floating rod
        cp = _smooth([c[0] for c in chest], 1)
        cp[0], cp[-1] = chest[0][0], chest[-1][0]
        st = _strip(cp, [c[1] for c in chest], 0.02 * s, 0.004, "pack_sternum", web_m, closed=False)
        mid = cp[len(cp) // 2]
        bb = bmesh.new()
        bmesh.ops.create_cube(bb, size=1.0, matrix=Matrix.Translation(mid + Vector((0, -0.004, 0)))
                              @ Matrix.Diagonal((0.034 * s, 0.008, 0.024, 1)))
        sb = mesh_obj(bb, "pack_sternum_buckle", buckle_m)
        for o in (st, sb):
            skin_like_body(o, arm, kd)
    print("PROP backpack ctr", tuple(round(c, 3) for c in ctr), "yback", round(yback, 3))


# --------------------------------------------------------------------------- bottle

# 330 ml Kingfisher long-neck (z m, radius m), base to lip
PROFILE_KF = [(0.0, 0.0), (0.0, 0.026), (0.004, 0.0295), (0.012, 0.031), (0.118, 0.031), (0.132, 0.0285),
              (0.146, 0.022), (0.158, 0.0165), (0.168, 0.0142), (0.2, 0.0135), (0.205, 0.0138), (0.207, 0.0158),
              (0.214, 0.0158), (0.216, 0.0135), (0.216, 0.0105), (0.21, 0.0105)]
SEG = 20
# 650 ml: taller and fatter body, neck almost unchanged (r1: the 330 ml read as a teal blob in-game)
BOTTLE_650 = dict(sz=1.0, sr=1.0, sn=1.0)  # r3 critic: 650 ml read 1.5x too big; back to 330 ml


def _scaled(profile, k):
    return [(z * k["sz"], r * (k["sr"] if r > 0.02 else k["sn"])) for z, r in profile]


def _lathe(profile, seg):
    bm = bmesh.new()
    rings = []
    for z, r in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z))])
            continue
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z))
                      for k in range(seg)])
    for r0, r1 in zip(rings, rings[1:]):
        if len(r0) == 1:
            for k in range(seg):
                bm.faces.new((r0[0], r1[(k + 1) % seg], r1[k]))
        elif len(r1) == 1:
            for k in range(seg):
                bm.faces.new((r0[k], r0[(k + 1) % seg], r1[0]))
        else:
            for k in range(seg):
                bm.faces.new((r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def _band(r, z0, z1, t0, t1, nu, nv):
    """Cylindrical label patch, UV 0..1 over the patch; the centre faces -Y."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    grid = []
    ij = {}
    for j in range(nv + 1):
        row = []
        for i in range(nu + 1):
            t = t0 + (t1 - t0) * i / nu
            v = bm.verts.new((r * math.sin(t), -r * math.cos(t), z0 + (z1 - z0) * j / nv))
            ij[v] = (i / nu, j / nv)
            row.append(v)
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for loop in f.loops:
                loop[uv].uv = ij[loop.vert]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        c = f.calc_center_median()
        if f.normal.dot(Vector((c.x, c.y, 0))) < 0:
            f.normal_flip()
    return bm


def _tex_mat(name, path, rough=0.45):
    img = bpy.data.images.load(path)
    img.name = os.path.basename(path)
    m = common.plain_material(name, image=img, rough=rough, alpha="tex")
    if hasattr(m, "blend_method"):
        m.blend_method = "CLIP"
    return m


def grip_curl(ctx, side, deg):
    """Extra finger curl on one hand past meshfix.curl_hands (a fist round the bottle neck)."""
    from meshfix import FINGER, KNUCKLE
    arm, body = ctx["arm"], ctx["body"]
    s = ctx["height"] / 1.75
    mw = arm.matrix_world
    hand = arm.data.bones[f"hand_{side}"]
    wrist = mw @ hand.head_local
    d = (wrist - mw @ arm.data.bones[f"lowerarm_{side}"].head_local).normalized()
    thigh = mw @ arm.data.bones[f"thigh_{side}"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    palm = (toward - d * toward.dot(d)).normalized()
    axis = d.cross(palm).normalized()
    g = body.vertex_groups.get(f"hand_{side}")
    k0, fl = KNUCKLE * s, FINGER * s
    pivot = wrist + d * k0
    moved = 0
    for v in body.data.vertices:
        w = next((e.weight for e in v.groups if e.group == g.index), 0.0)
        if w < 0.3:
            continue
        along = (v.co - wrist).dot(d)
        if along <= k0:
            continue
        t = min(1.0, (along - k0) / fl)
        ang = math.radians(deg) * (0.3 + 0.7 * t) * min(1.0, w / 0.7)
        v.co = pivot + Matrix.Rotation(ang, 3, axis) @ (v.co - pivot)
        moved += 1
    body.data.update()
    print("PROP grip curl", side, deg, "verts", moved)
    return wrist, d, palm, axis


def kf_bottle(ctx):
    arm = ctx["arm"]
    spec = ctx["spec"]
    s = ctx["height"] / 1.75
    wrist, d, palm, axis = grip_curl(ctx, "r", spec.get("grip_curl", 40))
    # the bottle hangs from the fist: mostly along the hand, tipped forward
    fwd = Vector((0, -1, 0))
    tip = math.radians(spec.get("bottle_tip_deg", 4))
    down = (d * math.cos(tip) + fwd * math.sin(tip)).normalized()
    up = -down
    grip = wrist + d * spec.get("grip_along", 0.085) * s + palm * spec.get("grip_palm", 0.022) * s
    k = BOTTLE_650
    grip_z = 0.186 * k["sz"]  # bottle height held in the fist (mid neck)
    base = grip - up * grip_z
    # label faces out of the right side, toward the front
    out = Vector((-0.55, -0.85, 0))
    out = (out - up * out.dot(up)).normalized()
    xax = (-out).cross(up).normalized()  # local X (right-handed: X x Y = Z, else the label mirrors)
    basis = Matrix((xax, -out, up)).transposed().to_4x4()  # local -Y -> out
    place = Matrix.Translation(base) @ basis
    glass = mat("kf_bottle_green", spec.get("glass_color", "#1a6420"), rough=0.2)
    bm = _lathe(_scaled(PROFILE_KF, k), SEG)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    bottle = mesh_obj(bm, "kf_bottle", glass, sharp_deg=60)
    parts = [bottle]
    r_lab = 0.031 * k["sr"] + 0.0008
    span = 0.064 * k["sr"] / r_lab
    bm = _band(r_lab, 0.034 * k["sz"], 0.105 * k["sz"], -span / 2, span / 2, 14, 8)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    parts.append(mesh_obj(bm, "kf_label", _tex_mat("kf_label", os.path.join(LABELS, "kf_body_label.png")),
                          sharp_deg=80))
    bm = _band(0.0135 * k["sn"] + 0.0006, 0.17 * k["sz"], 0.197 * k["sz"], -math.pi, math.pi, 20, 2)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    parts.append(mesh_obj(bm, "kf_neck_label", _tex_mat("kf_neck", os.path.join(LABELS, "kf_neck_label.png")),
                          sharp_deg=80))
    for o in parts:
        rigid(o, arm, {"hand_r": 1.0})
    arm["grip"] = list(grip)
    arm["bottle_up"] = list(up)
    print("PROP kf bottle base", tuple(round(c, 3) for c in base), "up", tuple(round(c, 2) for c in up))


def albedo_fix(ctx):
    """collegeguy-only albedo pass after texture.process: deep-brown irises (r1: pale,
    glassy grey-green eyes under daylight) and a less saturated plaid red (r1: 'too
    saturated, tiled')."""
    import numpy as np
    from PIL import Image

    arm, body = ctx["arm"], ctx["body"]
    path = os.path.join(ctx["work"], f"albedo_{ctx['id']}.png")
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255
    size = im.shape[0]
    pos, nrm, face = common.raster(body, size)
    valid = face >= 0
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    mx, mn = im.max(-1), im.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    lum = im.mean(-1)
    front = valid & (nrm[..., 1] < -0.3) & (y < head.y - 0.03) & (np.abs(x) < 0.065) & (z > head.z) & (z < head.z + 0.16)
    sclera = front & (lum > 0.6) & (sat < 0.22)
    n_iris = 0
    eye_region = np.zeros(face.shape, bool)
    for sx in (1, -1):
        sc = sclera & (x * sx > 0.012)
        if sc.sum() < 20:
            print("PROP albedo no sclera", sx, int(sc.sum()))
            continue
        c = pos[sc].mean(0)
        d = np.hypot(x - c[0], z - c[2])
        iris = front & (d < ctx["spec"].get("iris_r", 0.0074)) & ~(sclera & (d > 0.004)) & (np.abs(y - c[1]) < 0.02)
        target = np.array([0.12, 0.072, 0.045], np.float32)  # near-black brown (r2: still read grey-blue)
        l_ir = lum[iris]
        shade = np.clip(l_ir / max(float(l_ir.mean()), 1e-3), 0.3, 1.4)[:, None]
        im[iris] = np.clip(target[None, :] * shade, 0, 1)
        n_iris += int(iris.sum())
        eye_region |= front & (d < 0.016) & (np.abs(y - c[1]) < 0.02)
        # sclera a touch warmer/darker so it does not glow
        scl = sclera & (d < 0.016)
        im[scl] = np.clip(im[scl] * np.array([0.9, 0.86, 0.82], np.float32), 0, 1)
        print("PROP albedo eye", sx, "centre", tuple(round(float(v), 3) for v in c), "sclera", int(sc.sum()),
              "iris", int(iris.sum()))
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    red = valid & (z < head.z - 0.05) & (z > 0.8) & (r > 0.3) & (g < 0.45 * r) & (b < 0.55 * r)
    k = ctx["spec"].get("plaid_desat", 0.38)
    grey = lum[red][:, None]
    im[red] = np.clip((im[red] * (1 - k) + grey * k) * 0.93, 0, 1)
    Image.fromarray((im * 255 + 0.5).astype(np.uint8)).save(path)
    img = next(i for i in bpy.data.images if i.filepath and os.path.basename(bpy.path.abspath(i.filepath)) == os.path.basename(path))
    img.reload()
    # a broad sky reflection over the low-roughness eye turned the irises grey (r2): matte them
    rp = os.path.join(ctx["work"], f"rough_{ctx['id']}.png")
    if os.path.exists(rp) and eye_region.any():
        ro = np.asarray(Image.open(rp).convert("L")).astype(np.float32) / 255
        if ro.shape != eye_region.shape:
            er = np.asarray(Image.fromarray(eye_region.astype(np.uint8) * 255).resize(ro.shape[::-1])) > 127
        else:
            er = eye_region
        ro[er] = np.maximum(ro[er], 0.62)
        g8 = (ro * 255).astype(np.uint8)
        Image.fromarray(np.stack([g8, g8, g8], -1)).save(rp)
        for i in bpy.data.images:
            if i.filepath and os.path.basename(bpy.path.abspath(i.filepath)) == os.path.basename(rp):
                i.reload()
    print("PROP albedo iris texels", n_iris, "plaid red texels", int(red.sum()))


def aim_bottle(arm, frame=30, tilt_deg=6.0):
    """Rotate the rigid bottle parts in rest space so that in the idle clip they
    hang almost straight down from the fist: v' = P^-1 R P v, P the hand_r skin
    matrix at `frame`, R the rotation about the grip taking the posed bottle axis
    to world down tipped `tilt_deg` forward."""
    parts = [o for o in arm.children if o.name.startswith("kf_")]
    if not parts or "grip" not in arm:
        return
    sc = bpy.context.scene
    arm.animation_data.action = bpy.data.actions["idle"]
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    pb = arm.pose.bones["hand_r"]
    mw = arm.matrix_world
    P = mw @ pb.matrix @ pb.bone.matrix_local.inverted() @ mw.inverted()
    grip = Vector(arm["grip"])
    up = Vector(arm["bottle_up"])
    g_p = P @ grip
    up_p = (P.to_3x3() @ up).normalized()
    t = math.radians(tilt_deg)
    want = Vector((0, -math.sin(t), math.cos(t)))  # bottle top up, base a touch forward
    rot = up_p.rotation_difference(want).to_matrix().to_4x4()
    R = Matrix.Translation(g_p) @ rot @ Matrix.Translation(-g_p)
    M = P.inverted() @ R @ P
    for o in parts:
        o.data.transform(o.matrix_world.inverted() @ M @ o.matrix_world)
        o.data.update()
    sc.frame_set(1)
    del arm["grip"], arm["bottle_up"]
    print("PROP bottle aimed: idle axis", tuple(round(c, 2) for c in up_p), "->", tuple(round(c, 2) for c in want))


def register():
    props.albedo_fix = albedo_fix
    props.backpack = backpack
    props.kf_bottle = kf_bottle
