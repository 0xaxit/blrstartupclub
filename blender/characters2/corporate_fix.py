"""Corporate-only rest-mesh and albedo fixes, run right after texture.process
(corporate_build.py hooks them in front of hair2.add_cards).

drop_wisps       Tripo gave the loose face-framing wisps a pale skin texture;
                 painted dark they read as ear hooks. Their polygons
                 (head-weighted, beside the face, pale and unsaturated) are
                 deleted.
restripe         The generated black/white stripes were jagged and torn (bake
                 seams). Trouser texels are repainted with clean vertical
                 stripes computed from the angle round each leg's bone axis,
                 keeping the generator's low-frequency shading and the AO.
deepen_blouse    The blouse read as shiny pink under daylight: pull the maroon
                 texels to a deep maroon and make the cloth rougher.
"""

import math
import os

import bmesh
import bpy
import numpy as np
from PIL import Image, ImageFilter

import common


def _hex(c):
    return np.array([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


def _weights(body, bones):
    idx = {g.index for g in body.vertex_groups if g.name in bones}
    vw = np.zeros(len(body.data.vertices), np.float32)
    for v in body.data.vertices:
        vw[v.index] = sum(g.weight for g in v.groups if g.group in idx)
    return vw


def _poly_mean(body, vw):
    return np.array([vw[list(p.vertices)].mean() for p in body.data.polygons], np.float32)


def _load(ctx):
    path = os.path.join(ctx["work"], f"albedo_{ctx['id']}.png")
    return path, np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255


def _save(ctx, path, rgb):
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)
    img = common.base_color_image(ctx["body"])
    if img is not None:
        img.reload()


def _sat_lum(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1)
    return (mx - mn) / np.maximum(mx, 1e-4), rgb.mean(-1)


def drop_wisps(ctx, rgb, face):
    body, arm = ctx["body"], ctx["arm"]
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    hw = _poly_mean(body, _weights(body, {"head"}))
    mw = body.matrix_world
    np_ = len(body.data.polygons)
    cand = np.zeros(np_, bool)
    for p in body.data.polygons:
        c = mw @ p.center
        if hw[p.index] >= 0.4 and abs(c.x - head.x) >= 0.058 and head.z - 0.09 < c.z < head.z + 0.07:
            cand[p.index] = True
    valid = face >= 0
    sat, lum = _sat_lum(rgb)
    pale = (sat < 0.24) & (lum > 0.3)
    fv = face[valid]
    tot = np.bincount(fv, minlength=np_).astype(np.float32)
    hit = np.bincount(fv, weights=pale[valid].astype(np.float32), minlength=np_)
    own = cand & (hit / np.maximum(tot, 1) > 0.5)
    # grow through connected pale-ish neighbours once so no stub is left
    ids = set(np.nonzero(own)[0].tolist())
    if not ids:
        print("FIX wisps none")
        return
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.faces.ensure_lookup_table()
    grow = set()
    for i in ids:
        for e in bm.faces[i].edges:
            for f in e.link_faces:
                if f.index not in ids and cand[f.index] and tot[f.index] and hit[f.index] / tot[f.index] > 0.25:
                    grow.add(f.index)
    ids |= grow
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in ids], context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()
    print("FIX wisps deleted polys", len(ids))


def _leg_axis(arm, side):
    mw = arm.matrix_world
    pts = [mw @ arm.data.bones[f"{b}_{side}"].head_local for b in ("thigh", "calf", "foot")]
    return sorted(pts, key=lambda p: -p.z)  # hip, knee, ankle (top first)


def _axis_xy(axis, z):
    """Leg centre (x, y) at height z (arrays), piecewise linear hip->knee->ankle."""
    hip, knee, ank = axis
    cx = np.where(z >= knee.z, np.interp(z, [knee.z, hip.z], [knee.x, hip.x]),
                  np.interp(z, [ank.z, knee.z], [ank.x, knee.x]))
    cy = np.where(z >= knee.z, np.interp(z, [knee.z, hip.z], [knee.y, hip.y]),
                  np.interp(z, [ank.z, knee.z], [ank.y, knee.y]))
    return cx, cy


def restripe(ctx, rgb, pos, face, count=15, black="#1f1f22", white="#d6d3cc"):
    body, arm = ctx["body"], ctx["arm"]
    pel = arm.matrix_world @ arm.data.bones["pelvis"].head_local
    lw = _poly_mean(body, _weights(body, {"pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "spine_01"}))
    valid = face >= 0
    region = np.zeros(face.shape, bool)
    region[valid] = lw[face[valid]] > 0.6
    sat, lum = _sat_lum(rgb)
    z = pos[..., 2]
    x = pos[..., 0]
    whiteish = region & (sat < 0.2) & (lum > 0.55) & (z < pel.z + 0.2) & (z > 0.03)
    if whiteish.sum() < 500:
        print("FIX stripes: no white stripe texels", int(whiteish.sum()))
        return rgb
    ztop = float(np.percentile(z[whiteish & (np.abs(x) < 0.15)], 99.5)) - 0.003
    zbot = float(np.percentile(z[whiteish], 0.3)) + 0.002
    # keep the belt: highest run of mostly-dark rows on the front centre (the
    # arms hang at hip height, so whole-circumference rows never read dark)
    band = region & (np.abs(x) < 0.12) & (pos[..., 1] < 0)
    zb = z[band]
    dark = (lum[band] < 0.22) & (sat[band] < 0.35)
    step = 0.004
    rows = np.arange(pel.z - 0.04, pel.z + 0.2, step)
    frac = []
    for r in rows:
        sel = (zb >= r) & (zb < r + step)
        frac.append(float(dark[sel].mean()) if sel.sum() > 30 else 0.0)
    hi_idx = [i for i, f in enumerate(frac) if f > 0.5]
    if hi_idx:
        i = max(hi_idx)
        top = rows[i]
        while i > 0 and frac[i - 1] > 0.5:
            i -= 1
        ztop = float(rows[i]) - 0.002
        print("FIX stripes belt", round(ztop, 3), round(float(top) + step, 3))
    # polygon-level mask: every texel of a trouser polygon is repainted (a
    # texel colour window left the old black specks and island halos, r1c)
    np_ = len(body.data.polygons)
    fv = face[valid]
    stripe_tex = (sat < 0.3) | (lum < 0.25)  # dark texels have unstable saturation
    tot = np.bincount(fv, minlength=np_).astype(np.float32)
    hit = np.bincount(fv, weights=stripe_tex[valid].astype(np.float32), minlength=np_)
    pz = np.array([(body.matrix_world @ p.center).z for p in body.data.polygons], np.float32)
    own = (lw > 0.35) & (hit / np.maximum(tot, 1) > 0.6) & (pz <= ztop) & (pz >= zbot)
    m = np.zeros(face.shape, bool)
    m[valid] = own[fv]
    m &= (z <= ztop + 0.004)
    # stripes by angle round each leg's axis
    phase = np.zeros(face.shape, np.float32)
    for side, sgn in (("l", 1), ("r", -1)):
        sel = m & ((x * sgn) >= 0)
        cx, cy = _axis_xy(_leg_axis(arm, side), z[sel])
        a = np.arctan2(pos[..., 1][sel] - cy, (x[sel] - cx) * sgn)
        phase[sel] = a / (2 * math.pi) * count
    f = phase - np.floor(phase)
    edge = 0.05
    t = np.clip((np.abs(f - 0.5) - 0.25) / edge + 0.5, 0, 1)  # 0 = middle half (black), 1 = white
    base = _hex(black)[None, None, :] * (1 - t[..., None]) + _hex(white)[None, None, :] * t[..., None]
    # shading from the AO bake only: any blur of the old texels still carried
    # the old stripes and speckled the new ones (r1b)
    aop = os.path.join(ctx["work"], "ao.png")
    if os.path.exists(aop):
        ao = np.asarray(Image.open(aop).convert("L").resize((face.shape[1], face.shape[0]))).astype(np.float32) / 255
        shade = 0.55 + 0.5 * np.clip(ao, 0, 1) ** 1.2
    else:
        shade = np.ones(face.shape, np.float32)
    new = base * shade[..., None]
    out = rgb.copy()
    out[m] = new[m]
    # bleed the new stripes into the UV gutter so mip/bilinear seams stay clean
    grown, gvalid = common.dilate(out * m[..., None], m, iters=4)
    gut = gvalid & ~m & (face < 0)
    out[gut] = grown[gut]
    print("FIX stripes texels", int(m.sum()), "polys", int(own.sum()), "z", round(zbot, 3), round(ztop, 3))
    return out


def deepen_blouse(ctx, rgb, face, target="#541521"):
    body = ctx["body"]
    hw = _poly_mean(body, _weights(body, {"head"}))
    valid = face >= 0
    nothead = np.zeros(face.shape, bool)
    nothead[valid] = hw[face[valid]] < 0.3
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    m = nothead & (r > 0.12) & (r > g * 1.75) & (r > b * 1.35)
    if m.sum() < 1000:
        print("FIX blouse: few texels", int(m.sum()))
        return rgb, m
    lum = rgb.mean(-1)
    shade = np.clip((lum / max(float(lum[m].mean()), 1e-3)) ** 0.75, 0.5, 1.4)[..., None]
    new = _hex(target)[None, None, :] * shade
    mimg = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(
        ImageFilter.GaussianBlur(1))
    ms = (np.asarray(mimg).astype(np.float32) / 255)[..., None] * 0.95
    ms = ms * (nothead | (face < 0))[..., None]
    print("FIX blouse texels", int(m.sum()))
    return rgb * (1 - ms) + new * ms, m


def rougher(ctx, mask, floor=0.86):
    rp = os.path.join(ctx["work"], f"rough_{ctx['id']}.png")
    if not os.path.exists(rp):
        return
    r = np.asarray(Image.open(rp).convert("L")).astype(np.float32) / 255
    mm = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).resize((r.shape[1], r.shape[0]))
                    .filter(ImageFilter.GaussianBlur(2))).astype(np.float32) / 255
    r = r * (1 - mm) + np.maximum(r, floor) * mm
    g = (r * 255).astype(np.uint8)
    Image.fromarray(np.stack([g, g, g], -1)).save(rp)
    for img in bpy.data.images:
        if img.filepath and os.path.basename(img.filepath) == os.path.basename(rp):
            img.reload()
    print("FIX blouse roughness floor", floor)


def slim_ponytail(ctx, k=0.78):
    """Thin the sculpted ponytail toward its own vertical axis (r1 critic: a
    huge two-lump blob). Blended by distance below the tie so the root stays."""
    body, arm = ctx["body"], ctx["arm"]
    mw = arm.matrix_world
    head = mw @ arm.data.bones["head"].head_local
    neck = mw @ arm.data.bones["neck_01"].head_local
    hw = _weights(body, {"head", "neck_01"})
    idx = []
    for v in body.data.vertices:
        c = body.matrix_world @ v.co
        if hw[v.index] > 0.5 and c.y > head.y + 0.045 and neck.z - 0.12 < c.z < head.z + 0.02:
            idx.append(v.index)
    if len(idx) < 30:
        print("FIX ponytail slim: none")
        return
    cs = [body.matrix_world @ body.data.vertices[i].co for i in idx]
    cx = sum(c.x for c in cs) / len(cs)
    cy = sum(c.y for c in cs) / len(cs)
    ztop = max(c.z for c in cs)
    inv = body.matrix_world.inverted()
    for i, c in zip(idx, cs):
        t = min(1.0, max(0.0, (ztop - c.z) / 0.05))
        f = 1 - (1 - k) * t
        c2 = c.copy()
        c2.x = cx + (c.x - cx) * f
        c2.y = cy + (c.y - cy) * f
        body.data.vertices[i].co = inv @ c2
    body.data.update()
    print("FIX ponytail slim verts", len(idx), "k", k)


def run(ctx):
    path, rgb = _load(ctx)
    pos, _nrm, face = common.raster(ctx["body"], rgb.shape[0])
    rgb = restripe(ctx, rgb, pos, face, count=ctx["spec"].get("stripe_count", 15))
    rgb, blouse = deepen_blouse(ctx, rgb, face)
    _save(ctx, path, rgb)
    rougher(ctx, blouse)
    # less grey specular sheen on cloth and skin (blouse read pink, skin waxy)
    for slot in ctx["body"].material_slots:
        nt = slot.material.node_tree if slot.material else None
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
        if bsdf:
            bsdf.inputs["Specular IOR Level"].default_value = ctx["spec"].get("body_specular", 0.3)
    # geometry last: deleting faces invalidates the raster's polygon indices
    drop_wisps(ctx, rgb, face)
    if ctx["spec"].get("ponytail_slim"):
        slim_ponytail(ctx, ctx["spec"]["ponytail_slim"])


def ponytail_cards(ctx, color="#17110f", cards=130):
    """Strand cards down the sculpted ponytail (r1 critic: 'a black blob welded
    to the back of the head'). Shell = dark polygons behind and below the head
    joint; comb field flows away from the tie at the top, with strong gravity."""
    import hair
    import hair2

    body, arm = ctx["body"], ctx["arm"]
    mw = arm.matrix_world
    head = mw @ arm.data.bones["head"].head_local
    neck = mw @ arm.data.bones["neck_01"].head_local
    img = common.base_color_image(body)
    w, h = img.size
    px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[::-1][..., :3]
    hw = _poly_mean(body, _weights(body, {"head", "neck_01"}))
    me = body.data
    uvl = me.uv_layers.active.data
    keep = []
    for p in me.polygons:
        c = body.matrix_world @ p.center
        if hw[p.index] < 0.5 or c.y < head.y + 0.035 or not (neck.z - 0.1 < c.z < head.z + 0.03):
            continue
        uv = [0.0, 0.0]
        for li in p.loop_indices:
            uv[0] += uvl[li].uv.x
            uv[1] += uvl[li].uv.y
        x = int((uv[0] / p.loop_total % 1.0) * (w - 1))
        y = int((1 - uv[1] / p.loop_total % 1.0) * (h - 1))
        if float(px[y, x].mean()) < 0.3 ** 2.2:
            keep.append(p.index)
    if len(keep) < 30:
        print("FIX ponytail shell too small", len(keep))
        return None
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    ks = set(keep)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in ks], context="FACES")
    shell = hair2._Shim.mesh_from_bm(bm, "ponytail_shell_tmp")
    shell.matrix_world = body.matrix_world.copy()
    style = dict(field="whorl", whorl=(0.0, 0.0, 1.0), sweep=(0.0, 0.0, 0.0), gravity=0.9, cards=cards,
                 length=(0.06, 0.12), width=(0.014, 0.022), segs=5, lift=(0.001, 0.004), flyaway=0.04, wave=0.2, zmin=-0.4)
    hctx = {"parts": {"shell": shell}, "arm": arm, "work": ctx["work"], "spec": {"id": ctx["id"] + "_pony"}}
    obj = hair.hair_cards(hair2._Shim, hctx, "shell", style, color, seed=23, name=f"hair_pony_{ctx['id']}")
    bpy.data.objects.remove(shell, do_unlink=True)
    if obj is not None:
        obj.data.shade_smooth()
        for m in obj.data.materials:
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Roughness"].default_value = 0.8
                bsdf.inputs["Specular IOR Level"].default_value = 0.15
        if "keep_res" in obj:
            del obj["keep_res"]
    print("FIX ponytail shell polys", len(keep), "cards", cards)
    return obj
