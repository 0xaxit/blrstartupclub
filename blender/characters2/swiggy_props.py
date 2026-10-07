"""Swiggy rider props and prints (character-specific; see chars.py "swiggy").

swiggy_sleeve_logo  official white Swiggy pin stamped on the left short sleeve
                    (projected along the upper arm's outward normal into the albedo)
swiggy_bag          rigid orange cuboid delivery backpack with black piping, the
                    official white Swiggy pin + wordmark painted into its own
                    UV atlas, and two black webbing straps over the shoulders
swiggy_phone        a phone held in the right hand (rigid on hand_r)

Run through swiggy_build.py, which registers these on the shared props module
and then calls build2.main().
"""

import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

import common
import props
import texture

LOGO_DIR = texture.LOGO_DIR
PIN = "swiggy_pin_white.png"
WORDMARK = "swiggy_wordmark_white.png"
# official rounded-square outline + pin, as printed on the real bags (built from the same SVG)
BADGE = "swiggy_badge_white.png"
BAG_ORANGE = (236, 88, 26)


def _logo(name):
    im = Image.open(os.path.join(LOGO_DIR, name)).convert("RGBA")
    return im.crop(im.getbbox())


# --------------------------------------------------------------------------- sleeve print

def swiggy_sleeve_logo(ctx):
    spec = ctx["spec"].get("sleeve_logo")
    if not spec:
        return
    arm, body = ctx["arm"], ctx["body"]
    s = ctx["height"] / 1.75
    side = spec.get("side", "l")
    sx = 1 if side == "l" else -1
    mw = arm.matrix_world
    j = mw @ arm.data.bones[f"upperarm_{side}"].head_local
    e = mw @ arm.data.bones[f"lowerarm_{side}"].head_local
    a = (e - j).normalized()
    o = (Vector((sx, 0, 0)) - a * (a.dot(Vector((sx, 0, 0))))).normalized()
    # viewer looks along -o with the shoulder up (-a): right = (-o) x (-a)
    right = o.cross(a)
    c = j + a * spec.get("down", 0.085) * s
    img = common.base_color_image(body)
    path = bpy.path.abspath(img.filepath_raw or img.filepath)
    im = Image.open(path).convert("RGB")
    size = im.size[0]
    rgb = np.asarray(im).astype(np.float32) / 255
    pos, nrm, face = common.raster(body, size)
    wgt = texture.face_bone_weight(body, {f"upperarm_{side}"})
    valid = face >= 0
    region = np.zeros(face.shape, bool)
    region[valid] = wgt[face[valid]] > 0.45
    lg = _logo(spec.get("file", PIN))
    la = np.asarray(lg).astype(np.float32) / 255
    lh, lw = la.shape[:2]
    w = spec.get("width", 0.05)
    h = w * lh / lw
    d = pos - np.array(c, np.float32)
    ov = np.array(o, np.float32)
    rv = np.array(right, np.float32)
    av = np.array(a, np.float32)
    u = (d @ rv) / w + 0.5
    v = (d @ av) / h + 0.5
    facing = (nrm @ ov) > 0.3
    outer = (d @ ov) > 0
    sel = region & facing & outer & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    if not sel.any():
        print("PROP sleeve logo missed")
        return
    px = np.clip((u[sel] * lw).astype(int), 0, lw - 1)
    py = np.clip((v[sel] * lh).astype(int), 0, lh - 1)
    src = la[py, px]
    base = rgb[sel]
    lum = base.mean(-1, keepdims=True)
    fabric = np.clip((lum / max(float(lum.mean()), 1e-3)) ** 0.5, 0.75, 1.15)
    ink = np.clip(src[:, :3] * fabric * 0.96, 0, 1)
    al = src[:, 3:4] * 0.97
    rgb[sel] = base * (1 - al) + ink * al
    # the generator bled tee orange onto the grey long sleeves (jagged cuffs, r1): repaint strongly
    # saturated orange texels on forearm polygons with the sleeve grey at their own brightness
    fw = texture.face_bone_weight(body, {"lowerarm_l", "lowerarm_r"})
    freg = np.zeros(face.shape, bool)
    freg[valid] = fw[face[valid]] > 0.5
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    orange = freg & (sat > 0.62) & (rgb[..., 0] > rgb[..., 1]) & (rgb[..., 1] >= rgb[..., 2])
    grey = freg & (sat < 0.12)
    if orange.any() and grey.sum() > 100:
        gmean = rgb[grey].mean(0)
        lum = rgb.mean(-1)
        k = np.clip(lum[orange] / max(float(lum[orange].mean()), 1e-3), 0.7, 1.2)[:, None]
        rgb[orange] = np.clip(gmean[None, :] * k, 0, 1)
        print("PROP forearm orange repainted", int(orange.sum()))
    Image.fromarray((rgb * 255 + 0.5).astype(np.uint8)).save(path)
    img.reload()
    print("PROP sleeve logo", side, "texels", int(sel.sum()), "size", round(w, 3), round(h, 3))


# --------------------------------------------------------------------------- bag

def _punchy():
    """AgX alone greys out the Swiggy orange (#FE5005) in Cycles renders; the
    standard AgX Punchy look keeps it close to the photos. Saved in the .blend,
    so shots/pairs renders pick it up (common.studio only sets the transform)."""
    vs = bpy.context.scene.view_settings
    vs.view_transform = "AgX"
    for name in ("AgX - Punchy", "Punchy"):
        try:
            vs.look = name
            print("PROP look", name)
            return
        except TypeError:
            continue


def _atlas(bw, bd, bh, path, margin):
    """Paint a 3x2 atlas: 0 +Y back panel, 1 +X, 2 -X, 3 +Z top, 4 -Y, 5 -Z."""
    cell = 768
    img = np.zeros((cell * 2, cell * 3, 3), np.float32)
    rng = np.random.default_rng(7)
    dims = {0: (bw, bh), 1: (bd, bh), 2: (bd, bh), 3: (bw, bd), 4: (bw, bh), 5: (bw, bd)}
    pin = _logo(BADGE)
    word = _logo(WORDMARK)
    # (logo, width m, centre offset (x, z) m from the face centre)
    prints = {
        0: [(pin, 0.15, (0.0, 0.05)), (word, 0.24, (0.0, -0.12))],
        1: [(pin, 0.11, (0.0, 0.045)), (word, 0.17, (0.0, -0.11))],
        2: [(pin, 0.11, (0.0, 0.045)), (word, 0.17, (0.0, -0.11))],
        3: [(pin, 0.13, (0.0, 0.0))],
    }
    base = np.array(BAG_ORANGE, np.float32) / 255
    inner = cell * (1 - 2 * margin)
    for k, (fw, fh) in dims.items():
        col, row = k % 3, k // 3
        ys, xs = np.mgrid[0:cell, 0:cell].astype(np.float32)
        # physical coordinates of each pixel on the face (m, from the face centre)
        fx = ((xs + 0.5) - cell / 2) / inner * fw
        fz = (cell / 2 - (ys + 0.5)) / inner * fh
        edge = np.minimum(fw / 2 - np.abs(fx), fh / 2 - np.abs(fz))
        shade = 0.84 + 0.16 * np.clip(edge / 0.04, 0, 1)
        grad = 1.0 + 0.05 * (fz / max(fh, 1e-3))  # a little lighter toward the top
        noise = 1.0 + rng.normal(0, 0.018, (cell, cell)).astype(np.float32)
        # soft fabric creases: blurred low-frequency noise, stretched vertically
        lf = Image.fromarray((np.clip(rng.normal(0.5, 0.25, (24, 12)), 0, 1) * 255).astype(np.uint8))
        lf = np.asarray(lf.resize((cell, cell), Image.BICUBIC)).astype(np.float32) / 255
        crease = 1.0 + (lf - 0.5) * 0.12
        # grime toward the bottom edge (rides on a scooter seat)
        grime = 1.0 - 0.16 * np.clip((-fz / (fh / 2) - 0.45) / 0.55, 0, 1)
        # sun-fade toward the top and blotchy dust (r5: 'spotless crate')
        dust = Image.fromarray((np.clip(rng.normal(0.5, 0.3, (40, 40)), 0, 1) * 255).astype(np.uint8))
        dust = np.asarray(dust.resize((cell, cell), Image.BICUBIC)).astype(np.float32) / 255
        grime = grime * (1.0 - 0.07 * np.clip(dust - 0.45, 0, 1) * 2)
        tile = base[None, None, :] * (shade * grad * noise * crease * grime)[..., None]
        fade = np.clip(fz / (fh / 2), 0, 1)[..., None] * 0.06
        tile = tile * (1 - fade) + np.array([0.93, 0.62, 0.45], np.float32)[None, None, :] * fade
        # stitched seam 2.5 cm in from every edge + reflective-tape-free plain panel
        seam = np.abs(edge - 0.025) < 0.0022
        dash = ((xs + ys) // 5) % 2 == 0
        tile[seam & dash] *= 0.55
        if k in (1, 2):
            tile *= 0.92  # side gussets blew out under the in-game key light (r2)
        if k == 4:
            tile *= 0.8  # the body side sits in shadow
        pim = Image.fromarray((np.clip(tile, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        sxp, szp = inner / fw, inner / fh
        for lg, w, (ox, oz) in prints.get(k, []):
            lw, lh = lg.size
            pw = max(1, int(w * sxp))
            ph = max(1, int(w * lh / lw * szp))
            r = lg.resize((pw, ph), Image.LANCZOS)
            arr = np.asarray(r).astype(np.float32)
            arr[..., :3] = arr[..., :3] * 0.95
            r = Image.fromarray(arr.astype(np.uint8))
            cxp = cell / 2 + ox * sxp - pw / 2
            czp = cell / 2 - oz * szp - ph / 2
            pim.alpha_composite(r, (int(cxp), int(czp)))
        img[row * cell:(row + 1) * cell, col * cell:(col + 1) * cell] = np.asarray(pim.convert("RGB")) / 255
    Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(path)
    return path


def _uv_box(bm, bw, bd, bh, margin):
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        pos = n[ax] > 0
        k = {(1, True): 0, (0, True): 1, (0, False): 2, (2, True): 3, (1, False): 4, (2, False): 5}[(ax, pos)]
        col, row_b = k % 3, 1 - k // 3
        for lp in f.loops:
            x, y, z = lp.vert.co
            if k == 0:
                a, b = -x / bw, z / bh
            elif k == 4:
                a, b = x / bw, z / bh
            elif k == 1:
                a, b = y / bd, z / bh
            elif k == 2:
                a, b = -y / bd, z / bh
            elif k == 3:
                a, b = -x / bw, -y / bd
            else:
                a, b = x / bw, y / bd
            a, b = min(max(a + 0.5, 0), 1), min(max(b + 0.5, 0), 1)
            lp[uv].uv = ((col + margin + a * (1 - 2 * margin)) / 3, (row_b + margin + b * (1 - 2 * margin)) / 2)


def _tube(bm, p0, p1, r, segs=8):
    d = p1 - p0
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=segs, radius1=r, radius2=r, depth=d.length,
                          matrix=Matrix.Translation((p0 + p1) / 2) @ rot)


def _smooth_open(pts, iters=2):
    pts = [p.copy() for p in pts]
    for _ in range(iters):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    return pts


def swiggy_bag(ctx):
    arm, body = ctx["arm"], ctx["body"]
    _punchy()
    spec = ctx["spec"].get("bag", {})
    bvh = props.body_bvh(body)
    s = ctx["height"] / 1.75
    neck = props.bone_head(arm, "neck_01")
    chest = props.bone_head(arm, "spine_03")
    bw, bh, bd = spec.get("w", 0.41) * s, spec.get("h", 0.43) * s, spec.get("d", 0.33) * s
    top = neck.z + spec.get("top_above_neck", 0.04) * s
    bot = top - bh
    # the bag's body face rests on the most protruding point of the back
    yb = -1.0
    for x in (-0.12, -0.06, 0.0, 0.06, 0.12):
        for z in np.linspace(max(bot, chest.z - 0.25), min(top, neck.z - 0.04), 6):
            loc, _n = props.hit(bvh, (x * s, 0.8, float(z)), (0, -1, 0), 1.6)
            if loc is not None:
                yb = max(yb, loc.y)
    y_in = yb + spec.get("gap", 0.012)
    ctr = Vector((0.0, y_in + bd / 2, (top + bot) / 2))
    bev = 0.028 * s
    margin = 0.02
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((bw, bd, bh, 1)))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=4, use_grid_fill=True)
    bm.normal_update()
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if props._hard(e)], offset=bev, segments=3, affect="EDGES",
                    clamp_overlap=True, profile=0.5)
    # padded fabric panels bulge a little between the piped edges (a perfect cube read as a toy crate)
    pil = spec.get("pillow", 0.009) * s
    half = (bw / 2, bd / 2, bh / 2)
    for v in bm.verts:
        c = [v.co[i] / half[i] for i in range(3)]
        for ax in range(3):
            if abs(c[ax]) > 0.97:
                o1, o2 = [i for i in range(3) if i != ax]
                b = pil * max(0.0, 1 - c[o1] ** 2) * max(0.0, 1 - c[o2] ** 2)
                v.co[ax] += math.copysign(b, c[ax])
    bm.normal_update()
    _uv_box(bm, bw, bd, bh, margin)
    bmesh.ops.translate(bm, vec=ctr, verts=bm.verts)
    atlas = _atlas(bw, bd, bh, os.path.join(ctx["work"], "swiggy_bag_atlas.png"), margin)
    im = bpy.data.images.load(atlas)
    im.name = "swiggy_bag_atlas"
    bag_mat = common.plain_material("swiggy_bag", image=im, rough=0.62)
    box = props.mesh_obj(bm, "swiggy_bag", bag_mat, sharp_deg=50)
    # black piping on all 12 edges (on the bevel arc) + a zip seam round the lid
    k = bev * 0.29
    hx, hy, hz = bw / 2 - k, bd / 2 - k, bh / 2 - k
    pm = bmesh.new()
    r = 0.004 * s  # thinner piping: thick black edges read as toon outlines (r2)
    for sy in (-1, 1):
        for sz in (-1, 1):
            _tube(pm, ctr + Vector((-hx, sy * hy, sz * hz)), ctr + Vector((hx, sy * hy, sz * hz)), r)
    for sx in (-1, 1):
        for sz in (-1, 1):
            _tube(pm, ctr + Vector((sx * hx, -hy, sz * hz)), ctr + Vector((sx * hx, hy, sz * hz)), r)
    for sx in (-1, 1):
        for sy in (-1, 1):
            _tube(pm, ctr + Vector((sx * hx, sy * hy, -hz)), ctr + Vector((sx * hx, sy * hy, hz)), r)
    # lid: a padded flap that overhangs the box a little, badge on top
    lw, ld, lh = bw + 0.014 * s, bd + 0.014 * s, 0.05 * s
    lz = top + 0.006 * s - lh / 2
    lm = bmesh.new()
    bmesh.ops.create_cube(lm, size=1.0, matrix=Matrix.Diagonal((lw, ld, lh, 1)))
    bmesh.ops.subdivide_edges(lm, edges=list(lm.edges), cuts=3, use_grid_fill=True)
    lm.normal_update()
    bmesh.ops.bevel(lm, geom=[e for e in lm.edges if props._hard(e)], offset=0.016 * s, segments=3, affect="EDGES",
                    clamp_overlap=True, profile=0.5)
    for v in lm.verts:  # soft padded dome on the lid top
        if v.co.z > lh / 2 - 1e-4:
            v.co.z += 0.008 * s * max(0.0, 1 - (2 * v.co.x / lw) ** 2) * max(0.0, 1 - (2 * v.co.y / ld) ** 2)
    lm.normal_update()
    _uv_box(lm, lw, ld, lh, margin)
    uvl = lm.loops.layers.uv.active
    for f in lm.faces:  # only the top shows the print; sides/bottom sample plain fabric
        if f.normal.z < 0.7:
            for lp in f.loops:
                lp[uvl].uv = ((2 + 0.5) / 3, 0.25)
    bmesh.ops.translate(lm, vec=Vector((ctr.x, ctr.y, lz)), verts=lm.verts)
    lid = props.mesh_obj(lm, "swiggy_bag_lid", bag_mat, sharp_deg=50)
    kl = 0.016 * s * 0.29
    for zz in (lz + lh / 2 - kl, lz - lh / 2 + kl):
        hxl, hyl = lw / 2 - kl, ld / 2 - kl
        for sy in (-1, 1):
            _tube(pm, Vector((ctr.x - hxl, ctr.y + sy * hyl, zz)), Vector((ctr.x + hxl, ctr.y + sy * hyl, zz)), r)
        for sx in (-1, 1):
            _tube(pm, Vector((ctr.x + sx * hxl, ctr.y - hyl, zz)), Vector((ctr.x + sx * hxl, ctr.y + hyl, zz)), r)
    # side gusset pleats: two vertical seams per side panel
    for sx in (-1, 1):
        for fy in (-0.4, 0.4):  # clear of the side wordmark (r5: 'Swigy' cut by a seam)
            x = ctr.x + sx * (bw / 2 + 0.004)
            _tube(pm, Vector((x, ctr.y + fy * bd, bot + 0.03 * s)), Vector((x, ctr.y + fy * bd, lz - lh / 2)), 0.004 * s, 6)
    # zip seam just under the lid
    zl = lz - lh / 2 - 0.012 * s - ctr.z
    hx2, hy2 = bw / 2 + 0.003, bd / 2 + 0.003
    corners = [Vector((-hx2 + bev, -hy2, zl)), Vector((hx2 - bev, -hy2, zl)), Vector((hx2, -hy2 + bev, zl)),
               Vector((hx2, hy2 - bev, zl)), Vector((hx2 - bev, hy2, zl)), Vector((-hx2 + bev, hy2, zl)),
               Vector((-hx2, hy2 - bev, zl)), Vector((-hx2, -hy2 + bev, zl))]
    for i in range(len(corners)):
        _tube(pm, ctr + corners[i], ctr + corners[(i + 1) % len(corners)], 0.0035 * s, 6)
    piping = props.mesh_obj(pm, "swiggy_bag_piping", props.mat("swiggy_piping", "#141416", rough=0.55), sharp_deg=80)
    # carry handle: a webbing loop across the lid
    top_z = lz + lh / 2 + 0.008 * s
    hp = [Vector((ctr.x + x * s, ctr.y + 0.02 * s, top_z + 0.004 + 0.03 * s * math.sin(math.pi * (x + 0.07) / 0.14)))
          for x in np.linspace(-0.07, 0.07, 7)]
    handle = props._strip(hp, [Vector((0, 0, 1))] * len(hp), 0.028 * s, 0.006, "swiggy_bag_handle",
                          props.mat("swiggy_web", "#3a3c41", rough=0.8), closed=False)
    for o in (box, lid, piping, handle):
        # upper-back bone only: the spine_02 share let the box tilt off the back mid-stride (r4 in-game)
        props.rigid(o, arm, {"spine_03": 1.0})
    # --- straps: from the bag's top edge over each shoulder, down the chest,
    # under the armpit and back into the bag's lower corner
    off = 0.006
    strap_mat = props.mat("swiggy_web", "#3a3c41", rough=0.8)
    xs_all = {}
    fronts = {}
    for side, sx in (("l", 1), ("r", -1)):
        sh = props.bone_head(arm, f"upperarm_{side}")
        xs = sx * spec.get("strap_x", 0.095) * s
        pts = []
        # back: from the bag top edge up to behind the shoulder
        start = Vector((xs, y_in - 0.003, top - 0.07 * s))
        pts.append((start, Vector((0, -1, 0))))
        # up the upper back: follow the skin so the webbing stays visible above the bag (f0: straps never reached it)
        for zb in np.linspace(start.z + 0.03 * s, neck.z - 0.02, 5):
            loc, nr = props.hit(bvh, (xs, 0.8, float(zb)), (0, -1, 0), 1.6)
            if loc is not None:
                pts.append((loc + nr * (off + 0.002), nr))
        # over the shoulder: rays from above across the shoulder line
        for dy in (0.06, 0.03, 0.0, -0.03, -0.06):
            # start below the jaw so the ray lands on the trapezius, not the head/ears
            loc, nr = props.hit(bvh, (xs, neck.y + dy * s, neck.z + 0.045 * s), (0, 0, -1), 0.4)
            if loc is not None:
                pts.append((loc + nr * off, nr))
        # front: down the chest
        for zf in np.linspace(neck.z - 0.06 * s, chest.z - 0.10 * s, 5):
            xf = xs * (1.0 + 0.05 * (neck.z - zf) / 0.2)
            loc, nr = props.hit(bvh, (xf, -0.8, float(zf)), (0, 1, 0), 1.6)
            if loc is not None:
                pts.append((loc + nr * off, nr))
                fronts.setdefault(side, []).append(loc + nr * off)
        # round the side under the armpit (rays from the side, inside the arm)
        zs0 = chest.z - 0.13 * s
        for i, y in enumerate((-0.07, -0.03, 0.01, 0.05)):
            z = zs0 - 0.02 * i * s
            loc, nr = props.hit(bvh, (sx * 0.26 * s, y * s + chest.y, z), (-sx, 0, 0), 0.4)
            if loc is not None:
                pts.append((loc + nr * off, nr))
        end = Vector((sx * (bw / 2 - 0.08 * s), y_in - 0.003, bot + 0.07 * s))
        pts.append((end, Vector((0, -1, 0))))
        p = _smooth_open([q[0] for q in pts], 2)
        strap = props._strip(p, [q[1] for q in pts], spec.get("strap_w", 0.048) * s, 0.009, f"swiggy_strap_{side}",
                             strap_mat, closed=False)
        props.skin_like_body(strap, arm, props.body_kd(body, props.TORSO))
        print("PROP strap", side, "points", len(pts), "shoulder", tuple(round(c, 3) for c in sh))
    # sternum strap between the two shoulder straps, flat on the chest
    sp, sn = [], []
    if len(fronts.get("l", [])) >= 4 and len(fronts.get("r", [])) >= 4:
        zc = (fronts["l"][1].z + fronts["r"][1].z) / 2 - 0.02 * s
        xl, xr = fronts["l"][1].x, fronts["r"][1].x
        for t in np.linspace(0, 1, 7):
            loc, nr = props.hit(bvh, (xr + (xl - xr) * t, -0.8, zc), (0, 1, 0), 1.6)
            if loc is not None:
                sp.append(loc + nr * 0.011)
                sn.append(nr)
        if len(sp) >= 3:
            st = props._strip(sp, sn, 0.02 * s, 0.005, "swiggy_sternum", strap_mat, closed=False)
            props.skin_like_body(st, arm, props.body_kd(body, props.TORSO))
    # one small side-release buckle sitting ON the sternum strap (finisher f0: two identical floating buckles)
    if len(fronts.get("l", [])) >= 4 and len(fronts.get("r", [])) >= 4 and len(sp) >= 3:
        mid = sp[len(sp) // 2]
        nrm = sn[len(sn) // 2].normalized()
        t = Vector((1, 0, 0))
        t = (t - nrm * t.dot(nrm)).normalized()
        up = nrm.cross(t).normalized()
        bm = bmesh.new()
        m = Matrix((t, up, nrm)).transposed().to_4x4()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(mid + nrm * 0.004 * s) @ m
                              @ Matrix.Diagonal((0.034 * s, 0.022 * s, 0.008 * s, 1)))
        bk = props.mesh_obj(bm, "swiggy_buckle_c", props.mat("swiggy_buckle", "#121315", rough=0.4), sharp_deg=30)
        props.skin_like_body(bk, arm, props.body_kd(body, props.TORSO))
    print("PROP swiggy bag ctr", tuple(round(c, 3) for c in ctr), "size", round(bw, 3), round(bd, 3), round(bh, 3),
          "back y", round(yb, 3))


# --------------------------------------------------------------------------- phone

def swiggy_phone(ctx):
    arm = ctx["arm"]
    spec = ctx["spec"].get("phone", {})
    side = spec.get("side", "r")
    s = ctx["height"] / 1.75
    mw = arm.matrix_world
    hand = arm.data.bones[f"hand_{side}"]
    fore = arm.data.bones[f"lowerarm_{side}"]
    wrist = mw @ hand.head_local
    d = (wrist - mw @ fore.head_local).normalized()
    thigh = mw @ arm.data.bones[f"thigh_{side}"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    palm = (toward - d * toward.dot(d)).normalized()
    across = d.cross(palm).normalized()
    L, W, T = 0.150, 0.072, 0.0085
    c = wrist + d * spec.get("along", 0.085) * s + palm * spec.get("palm", 0.03) * s
    basis = Matrix((across, palm, d)).transposed().to_4x4()
    place = Matrix.Translation(c) @ basis
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((W, T, L, 1)))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.004, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    case = props.mesh_obj(bm, "swiggy_phone", props.mat("swiggy_phone", "#1c1d21", rough=0.45), sharp_deg=60)
    # glass on the palm side, camera bump on the back
    gm = bmesh.new()
    bmesh.ops.create_cube(gm, size=1.0, matrix=place @ Matrix.Translation((0, T / 2 + 0.0004, 0))
                          @ Matrix.Diagonal((W - 0.006, 0.0008, L - 0.008, 1)))
    glass = props.mesh_obj(gm, "swiggy_phone_glass", props.mat("swiggy_glass", "#07090d", rough=0.12), sharp_deg=30)
    cm = bmesh.new()
    bmesh.ops.create_cube(cm, size=1.0, matrix=place @ Matrix.Translation((W * 0.22, -T / 2 - 0.001, L * 0.36))
                          @ Matrix.Diagonal((0.022, 0.002, 0.03, 1)))
    cam = props.mesh_obj(cm, "swiggy_phone_cam", props.mat("swiggy_cam", "#2c2e33", rough=0.3), sharp_deg=30)
    for o in (case, glass, cam):
        props.rigid(o, arm, {f"hand_{side}": 1.0})
    print("PROP phone", side, tuple(round(v, 3) for v in c))


# --------------------------------------------------------------------------- helmet

def swiggy_helmet(ctx):
    """Open-face riding helmet carried by the rim in one hand (r1 critic: every
    real rider has a helmet on or with him). Dome points away from the thigh,
    the opening faces the palm; rigid on the hand."""
    arm = ctx["arm"]
    spec = ctx["spec"].get("helmet", {})
    side = spec.get("side", "l")
    s = ctx["height"] / 1.75
    mw = arm.matrix_world
    wrist = mw @ arm.data.bones[f"hand_{side}"].head_local
    d = (wrist - mw @ arm.data.bones[f"lowerarm_{side}"].head_local).normalized()
    thigh = mw @ arm.data.bones[f"thigh_{side}"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    palm = (toward - d * toward.dot(d)).normalized()
    across = d.cross(palm).normalized()
    R = spec.get("radius", 0.125) * s
    # local frame: z = dome axis (away from the palm), y = along the fingers, x = across
    basis = Matrix((across, d, -palm)).transposed().to_4x4()
    # hangs off the fingertips by its rim: centre past the fingers, pushed outward
    ctr = wrist + d * (spec.get("along", 0.13) * s + 0.55 * R) - palm * spec.get("out", 0.035) * s
    place = Matrix.Translation(ctr) @ basis

    def shell(scale, flip):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
        # open-face cut: remove the lower front where the face goes
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.12 or (v.co.y < -0.35 and v.co.z < 0.3)],
                         context="VERTS")
        for v in bm.verts:
            x, y, z = v.co
            # longer at the back of the head (+y), shorter over the face opening (-y)
            v.co = Vector((x * 0.86 * R * scale, y * 1.12 * R * scale, (z * 0.9 + 0.05 - 0.12 * max(0.0, y) * (1 - z)) * R * scale))
        if flip:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
        return bm

    outer = props.mesh_obj(shell(1.0, False), "swiggy_helmet", props.mat("swiggy_helmet", "#1d1f23", rough=0.35),
                           sharp_deg=80)
    inner = props.mesh_obj(shell(0.9, True), "swiggy_helmet_liner", props.mat("swiggy_liner", "#26272b", rough=0.9),
                           sharp_deg=80)
    # rubber rim joining the two shells
    bm = bmesh.new()
    ring = []
    for i in range(24):
        a = 2 * math.pi * i / 24
        ring.append(Vector((math.cos(a) * 0.9 * R * 0.95, math.sin(a) * 1.08 * R * 0.95, (-0.12 * 0.95 + 0.05) * R)))
    for i in range(24):
        if ring[i].y < -0.35 * R * 0.95 and ring[(i + 1) % 24].y < -0.35 * R * 0.95:
            continue
        _tube(bm, ring[i], ring[(i + 1) % 24], 0.009 * s, 6)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    rim = props.mesh_obj(bm, "swiggy_helmet_rim", props.mat("swiggy_rim", "#0d0e10", rough=0.6), sharp_deg=80)
    # short black visor peak over the face opening
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, -1.0 * R, 0.32 * R))
                          @ Matrix.Rotation(math.radians(-18), 4, "X") @ Matrix.Diagonal((1.1 * R, 0.09 * R, 0.03 * R, 1)))
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    peak = props.mesh_obj(bm, "swiggy_helmet_peak", props.mat("swiggy_helmet", "#141518", rough=0.28), sharp_deg=40)
    for o in (outer, inner, rim, peak):
        props.rigid(o, arm, {f"hand_{side}": 1.0})
    print("PROP helmet", side, tuple(round(v, 3) for v in ctr))


def swiggy_helmet_worn(ctx):
    """Matte-black open-face MOTORCYCLE helmet WORN on the head, rigid to the head bone, face fully clear.
    Deep shell past the ears and the back of the skull, thick rubber rim, curved peak, chin strap; hair cards
    inside the helmet volume are deleted so nothing pokes through."""
    arm, body = ctx["arm"], ctx["body"]
    s = ctx["height"] / 1.75
    gi = {g.index for g in body.vertex_groups if g.name == "head"}
    pts, allp = [], []
    hb = props.bone_head(arm, "head")
    for v in body.data.vertices:
        if any(g.group in gi and g.weight > 0.5 for g in v.groups):
            co = body.matrix_world @ v.co
            allp.append(co)
            if co.z > hb.z + 0.02:
                pts.append(co)
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    x0, y0 = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    hw, hd = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    top = max(zs)
    chin_z = min(p.z for p in allp if p.y < y0 - 0.02)
    zc = top - hd * 1.05
    pad = 0.016 * s
    rx, ry, rz = hw + pad, hd + pad, top - zc + pad * 2.2
    lift = 0.004 * s
    print("PROP helmet_worn head", round(hw, 3), round(hd, 3), "top", round(top, 3), "chin", round(chin_z, 3))

    def cut(x, y):
        """brim height in unit-sphere z: high over the brow, covers the ears, sweeps down the back of the skull"""
        t = min(max((y + 0.3) / 0.6, 0.0), 1.0)
        front = 0.08 - 0.2 * min(y, 0.0)
        back = -0.12 - 0.55 * abs(x) - 0.65 * max(y, 0.0)
        return front * (1 - t) + back * t

    def shell(scale, flip):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=22, radius=1.0)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < cut(v.co.x, v.co.y)], context="VERTS")
        for v in bm.verts:
            x, y, z = v.co
            v.co = Vector((x0 + x * rx * scale, y0 + y * ry * scale + lift, zc + z * rz * scale))
        if flip:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        return bm

    # hair cards inside the helmet volume poked through the shell (f0 polish)
    for o in [o for o in arm.children if o.name.startswith("hair_cards")]:
        hm = bmesh.new()
        hm.from_mesh(o.data)
        kill = []
        for v in hm.verts:
            w = o.matrix_world @ v.co
            u = Vector(((w.x - x0) / (rx * 1.07), (w.y - y0 - lift) / (ry * 1.07), (w.z - zc) / (rz * 1.07)))
            if u.length < 1.0 and u.z > cut(u.x, u.y) - 0.04:
                kill.append(v)
        bmesh.ops.delete(hm, geom=kill, context="VERTS")
        hm.to_mesh(o.data)
        hm.free()
        print("PROP helmet_worn hair verts removed", len(kill))

    outer_bm = shell(1.0, False)
    # thick (2 cm) rubber trim along the open edge
    rim_bm = bmesh.new()
    for e in outer_bm.edges:
        if len(e.link_faces) == 1:
            _tube(rim_bm, e.verts[0].co.copy(), e.verts[1].co.copy(), 0.0095 * s, 6)
    outer = props.mesh_obj(outer_bm, "swiggy_helmet", props.mat("swiggy_helmet", "#17181b", rough=0.62), sharp_deg=80)
    # subtle roughness variation: a glossier crown patch via a second tone is overkill; vary the trim instead
    rim = props.mesh_obj(rim_bm, "swiggy_helmet_rim", props.mat("swiggy_rim", "#0b0b0d", rough=0.85), sharp_deg=80)
    inner = props.mesh_obj(shell(0.93, True), "swiggy_helmet_liner", props.mat("swiggy_liner", "#26272b", rough=0.9),
                           sharp_deg=80)
    # short curved peak over the brow
    pk = bmesh.new()
    zf = 0.26
    rf = math.sqrt(1 - zf * zf)
    rows = []
    for k in range(11):
        a = math.radians(-62 + 12.4 * k)
        pin = Vector((x0 + rx * rf * math.sin(a), y0 - ry * rf * math.cos(a) + lift, zc + rz * zf))
        pout = pin + Vector((math.sin(a) * 0.03, -math.cos(a) * 0.05, -0.014)) * s
        rows.append((pin, pout))
    for dz in (0.0, -0.004 * s):
        pass
    top_v = [(pk.verts.new(a), pk.verts.new(b)) for a, b in rows]
    bot_v = [(pk.verts.new(a + Vector((0, 0, -0.004 * s))), pk.verts.new(b + Vector((0, 0, -0.004 * s)))) for a, b in rows]
    for k in range(len(rows) - 1):
        pk.faces.new((top_v[k][0], top_v[k][1], top_v[k + 1][1], top_v[k + 1][0]))
        pk.faces.new((bot_v[k][0], bot_v[k + 1][0], bot_v[k + 1][1], bot_v[k][1]))
        pk.faces.new((top_v[k][1], bot_v[k][1], bot_v[k + 1][1], top_v[k + 1][1]))
    pk.normal_update()
    peak = props.mesh_obj(pk, "swiggy_helmet_peak", props.mat("swiggy_helmet", "#17181b", rough=0.4), sharp_deg=50)
    # chin strap: from each ear down the jaw line, under the chin
    sm = bmesh.new()
    path = []
    for sx in (1, -1):
        path.append([Vector((x0 + sx * rx * 0.97, y0 + 0.01 * s, zc - 0.32 * rz)),
                     Vector((x0 + sx * (hw + 0.012 * s), y0 - hd * 0.25, chin_z + 0.06 * s)),
                     Vector((x0 + sx * (hw * 0.55), y0 - hd * 0.62, chin_z - 0.004 * s))])
    full = path[0] + [Vector((x0, y0 - hd * 0.7, chin_z - 0.008 * s))] + path[1][::-1]
    for a, b in zip(full[:-1], full[1:]):
        _tube(sm, a, b, 0.0055 * s, 6)
    strap = props.mesh_obj(sm, "swiggy_helmet_strap", props.mat("swiggy_web", "#0f1012", rough=0.8), sharp_deg=80)
    for o in (outer, rim, inner, peak, strap):
        props.rigid(o, arm, {"head": 1.0})
