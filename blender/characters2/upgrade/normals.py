"""Tangent-space normal map baked from the HI-POLY generator mesh onto the game body.

Source: raw*/tripo.glb next to the rigged GLB (1.4-1.9M tris: real cloth folds,
hair clumps, beard, ears, knuckles), not the 60k tripo_prep.glb.

    hook.post_decimate(ctx) -> bake(ctx, cfg)  rest pose, armature off, right after
                                               decimation and BEFORE meshfix.scale_head /
                                               the finger curl, so face, beard, hair
                                               shell and hands get real detail and the
                                               tangent-space map follows the later
                                               head scale and finger curl
    hook.post_texture(ctx)  -> wire(ctx)       texture.process rebuilds the material;
                                               the image goes back in as normalTexture
    hook.export_options()   -> export_tangents so three.js shades with the same
                                               MikkTSpace frame the bake used

collegeguy u3 chevrons, measured: (1) mostly NOT the bake: the feather streaks
are albedo sheared by the upgrade decimation collapsing across welded UV seams
(fixed in hook.pre_decimate by pinning seam verts); (2) the old GLB had no
tangents, so three.js used per-triangle derivative tangents and the map shaded
as triangle facets on flat cloth (A/B in a headless three.js render); (3) the
60k prep source + point-sampled 1k Tripo knit added hatching and saturated
wrong-hit blobs.

Here: hi-poly source aligned by ICP (RMS logged; refused if large), cage
extrusion / max ray distance from the measured decimation error, 2x supersampled
bake box-filtered down, Tripo NormalGL off by default (UPGRADE_NORMAL_DETAIL),
misses -> flat, own island dilation, MikkTSpace tangents exported.

Env overrides (for builds; profiles.py keys in brackets):
  UPGRADE_NORMALS=1|0           force on / off            [normals]
  UPGRADE_NORMAL_SIZE=1024      output size               [normal_size]
  UPGRADE_NORMAL_STRENGTH=1.0   Normal Map strength       [normal_strength]
  UPGRADE_NORMAL_DETAIL=0       Tripo NormalGL strength on the source (0 = geometry only)
                                                          [normal_detail]
"""

import math
import os
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from PIL import Image

import common

SUPER = 2  # bake at SUPER x the output size, box-filter down (one ray per texel = aliasing)
MAX_RMS = 0.004  # m; body->source alignment residual above this: skip the bake
MARGIN = 16  # px dilation at output size
PAD = 0.0015  # m added to the measured p99 deviations
EXT_RANGE = (0.002, 0.012)  # m clamp for the cage extrusion (outward reach)
IN_RANGE = (0.002, 0.015)  # m clamp for the inward reach below the game surface
DEFAULTS = {"size": 1024, "strength": 1.0, "detail": 0.0}


def _envf(name, default):
    v = os.environ.get(name, "")
    return float(v) if v.strip() else float(default)


def settings(prof):
    env = os.environ.get("UPGRADE_NORMALS", "").strip()
    on = env == "1" if env in ("0", "1") else bool(prof.get("normals", False))
    return {
        "on": on,
        "size": int(_envf("UPGRADE_NORMAL_SIZE", prof.get("normal_size", DEFAULTS["size"]))),
        "strength": _envf("UPGRADE_NORMAL_STRENGTH", prof.get("normal_strength", DEFAULTS["strength"])),
        "detail": _envf("UPGRADE_NORMAL_DETAIL", prof.get("normal_detail", DEFAULTS["detail"])),
    }


# ---------------------------------------------------------------- source + alignment


def _world_verts(obj):
    co = np.zeros(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    mw = np.array(obj.matrix_world)
    return co @ mw[:3, :3].T + mw[:3, 3]


def _import_source(path):
    objs = common.import_glb(path)
    names = [o.name for o in objs]
    for o in objs:
        if o.type != "MESH":
            for ch in list(o.children):
                mw = ch.matrix_world.copy()
                ch.parent = None
                ch.matrix_world = mw
    for n in names:
        o = bpy.data.objects.get(n)
        if o is not None and o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
    if len(meshes) > 1:
        with bpy.context.temp_override(active_object=meshes[0], object=meshes[0],
                                       selected_editable_objects=meshes, selected_objects=meshes):
            bpy.ops.object.join()
    src = meshes[0]
    src.name = "_nrm_src"
    # prep.py's orientation heuristic (arm span on X, facing -Y), baked into the mesh
    common.orient_upright([src])
    src.data.transform(src.matrix_world)
    src.matrix_world = Matrix.Identity(4)
    src.data.update()
    return src


def _similarity(p, q):
    """4x4 similarity (s R, t) minimising |s R p + t - q| (Umeyama)."""
    mp, mq = p.mean(0), q.mean(0)
    x, y = p - mp, q - mq
    u, sv, vt = np.linalg.svd(y.T @ x / len(p))
    d = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        d[2, 2] = -1
    r = u @ d @ vt
    s = float(np.trace(np.diag(sv) @ d) / (x ** 2).sum(1).mean())
    m = np.eye(4)
    m[:3, :3] = s * r
    m[:3, 3] = mq - s * r @ mp
    return m


def _xf(m, p):
    return p @ m[:3, :3].T + m[:3, 3]


def _nearest(bvh, pts):
    out = np.empty_like(pts)
    for i, p in enumerate(pts):
        loc = bvh.find_nearest(Vector(p))[0]
        out[i] = loc if loc is not None else p + 1.0
    return out


def _residual(bvh, m, pts):
    """Map body points into the source frame, snap to the source surface, map back."""
    q = _xf(m, _nearest(bvh, _xf(np.linalg.inv(m), pts)))
    return q, np.linalg.norm(q - pts, axis=1)


def align(src, body):
    """Source -> body similarity: prep.py orient + height/centre fit, the best of
    4 yaw flips (uncle's prep was turned 180 by hand), then trimmed ICP."""
    t0 = time.time()
    bpy.context.view_layer.update()
    b = _world_verts(body)
    s_all = _world_verts(src)
    rng = np.random.default_rng(7)
    pts = b[rng.choice(len(b), min(5000, len(b)), replace=False)]
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(src, dg)
    blo, bhi = b.min(0), b.max(0)
    best = None
    for k in range(4):
        c, sn = round(math.cos(k * math.pi / 2)), round(math.sin(k * math.pi / 2))
        rz = np.array([[c, -sn, 0], [sn, c, 0], [0, 0, 1]], np.float64)
        sr = s_all @ rz.T
        slo, shi = sr.min(0), sr.max(0)
        sc = (bhi[2] - blo[2]) / max(shi[2] - slo[2], 1e-9)
        m = np.eye(4)
        m[:3, :3] = sc * rz
        m[:2, 3] = (blo[:2] + bhi[:2]) / 2 - sc * (slo[:2] + shi[:2]) / 2
        m[2, 3] = blo[2] - sc * slo[2]
        _q, d = _residual(bvh, m, pts)
        rms = float(np.sqrt((d ** 2).mean()))
        print("NORMALS align yaw", k * 90, "rms mm", round(rms * 1000, 2))
        if best is None or rms < best[0]:
            best = (rms, m, k * 90)
    rms0, m, yaw = best
    for _ in range(12):
        q, d = _residual(bvh, m, pts)
        keep = d < max(3 * float(np.median(d)), 0.002)
        m = _similarity(q[keep], pts[keep]) @ m
    _q, d = _residual(bvh, m, pts)
    stats = {"yaw": yaw, "rms0_mm": round(rms0 * 1000, 2), "rms_mm": round(float(np.sqrt((d ** 2).mean())) * 1000, 2),
             "p50_mm": round(float(np.median(d)) * 1000, 2), "p99_mm": round(float(np.percentile(d, 99)) * 1000, 2),
             "scale": round(float(np.cbrt(np.linalg.det(m[:3, :3]))), 5), "s": round(time.time() - t0, 1)}
    print("NORMALS align", stats)
    return m, stats


def deviation(src, body):
    """Signed distance of source vertices from the game surface along its normal
    (+ = source outside): sets cage extrusion and max ray distance."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bb = BVHTree.FromObject(body, dg)
    mw = np.array(body.matrix_world)
    inv = np.linalg.inv(mw)
    s = _world_verts(src)
    rng = np.random.default_rng(3)
    s = s[rng.choice(len(s), min(120000, len(s)), replace=False)]
    sl = _xf(inv, s)
    sd = np.empty(len(sl))
    for i, p in enumerate(sl):
        loc, nrm, _idx, _dist = bb.find_nearest(Vector(p))
        sd[i] = (Vector(p) - loc).dot(nrm) if loc is not None else 0.0
    out = float(np.percentile(np.clip(sd, 0, None), 99))
    inn = float(np.percentile(np.clip(-sd, 0, None), 99))
    print("NORMALS deviation mm out p99", round(out * 1000, 2), "in p99", round(inn * 1000, 2),
          "abs p50", round(float(np.median(np.abs(sd))) * 1000, 2))
    return out, inn


# ---------------------------------------------------------------- bake


def _gpu():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:  # noqa: BLE001
        print("NORMALS GPU setup failed", e)
    sc.cycles.samples = 1


def _pixels(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)[::-1].copy()  # top row first


def _emit_material():
    m = bpy.data.materials.new("_nrm_emit")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1, 1, 1, 1)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def _bake_into(body, img, **kw):
    mats = [s.material for s in body.material_slots if s.material]
    nodes = []
    for m in mats:
        m.use_nodes = True
        node = m.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = img
        m.node_tree.nodes.active = node
        nodes.append((m, node))
    # sentinel fill instead of use_clear (which clears to opaque): texels no ray
    # reaches keep alpha 0, so misses and island coverage can be measured
    w, h = img.size
    img.pixels.foreach_set(np.zeros(w * h * 4, np.float32))
    bpy.ops.object.bake(target="IMAGE_TEXTURES", use_clear=False, **kw)
    for m, node in nodes:
        m.node_tree.nodes.remove(node)


def _dilate(n, valid, iters):
    """Grow valid texels outward by neighbour averaging (keeps mips from bleeding flat)."""
    n = n.copy()
    valid = valid.copy()
    for _ in range(iters):
        acc = np.zeros_like(n)
        cnt = np.zeros(valid.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            v = np.roll(np.roll(valid, dy, 0), dx, 1)
            acc += np.roll(np.roll(n, dy, 0), dx, 1) * v[..., None]
            cnt += v
        take = (cnt > 0) & ~valid
        if not take.any():
            break
        n[take] = acc[take] / cnt[take][..., None]
        valid |= take
    return n, valid


def _mode_detail(src, detail):
    """Scale (or cut) the generator's own NormalGL on the source material."""
    for m in src.data.materials:
        if not (m and m.node_tree):
            continue
        for n in m.node_tree.nodes:
            if n.type == "NORMAL_MAP":
                if detail <= 0:
                    for lk in list(n.outputs["Normal"].links):
                        m.node_tree.links.remove(lk)
                else:
                    n.inputs["Strength"].default_value = detail


def bake(ctx, cfg):
    """Bake the hi-poly normal map onto ctx['body'] (rest pose). Sets ctx['normal_img']."""
    body, work, cid = ctx["body"], ctx["work"], ctx["id"]
    raw = os.path.dirname(os.path.abspath(ctx["orm"]))
    srcp = os.path.join(raw, "tripo.glb")
    if not os.path.exists(srcp):
        print("NORMALS skipped: no hi-poly source", srcp)
        return None
    t0 = time.time()
    arm_mods = [m for m in body.modifiers if m.type == "ARMATURE"]
    for m in arm_mods:
        m.show_render = m.show_viewport = False
    src = _import_source(srcp)
    print("NORMALS source", srcp, "tris", common.tri_count(src))
    m, st = align(src, body)
    if st["rms_mm"] > MAX_RMS * 1000:
        print("NORMALS skipped: source does not fit the body, rms mm", st["rms_mm"], "> limit", MAX_RMS * 1000)
        _cleanup(src, arm_mods)
        return None
    src.data.transform(Matrix(m.tolist()))
    src.data.update()
    out, inn = deviation(src, body)
    ext = float(np.clip(out + PAD, *EXT_RANGE))
    ray = ext + float(np.clip(inn + PAD, *IN_RANGE))
    _mode_detail(src, cfg["detail"])
    _gpu()
    size = cfg["size"]
    big = size * SUPER
    bpy.ops.object.select_all(action="DESELECT")
    src.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    nimg = bpy.data.images.new("_nrm_big", big, big, alpha=True, float_buffer=True)
    nimg.colorspace_settings.name = "Non-Color"
    _bake_into(body, nimg, type="NORMAL", normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y",
               normal_b="POS_Z", use_selected_to_active=True, use_cage=False, cage_extrusion=ext,
               max_ray_distance=ray, margin=0)
    nrm = _pixels(nimg)
    # island mask: the body alone, emission bake, no margin
    em = _emit_material()
    keep = [s.material for s in body.material_slots]
    for s in body.material_slots:
        s.material = em
    src.select_set(False)
    mimg = bpy.data.images.new("_nrm_mask", big, big, alpha=True, float_buffer=True)
    _bake_into(body, mimg, type="EMIT", use_selected_to_active=False, margin=0)
    for s, mat in zip(body.material_slots, keep):
        s.material = mat
    island = _pixels(mimg)[..., 3] > 0.5
    hit = island & (nrm[..., 3] > 0.5)
    print("NORMALS texels island", int(island.sum()), "hit", int(hit.sum()), "alpha>0 outside islands",
          int((~island & (nrm[..., 3] > 0.5)).sum()))
    for im in (nimg, mimg):
        bpy.data.images.remove(im)
    bpy.data.materials.remove(em)
    _cleanup(src, arm_mods)
    miss = island & ~hit
    n = nrm[..., :3] * 2 - 1
    n[~hit] = (0, 0, 1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-8
    n, _ok = _dilate(n, island, MARGIN * SUPER)
    # box-filter SUPER x SUPER, renormalise
    n = n.reshape(size, SUPER, size, SUPER, 3).mean((1, 3))
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-8
    n[..., 2] = np.clip(n[..., 2], 0.0, 1.0)
    rgb = ((n * 0.5 + 0.5) * 255 + 0.5).clip(0, 255).astype(np.uint8)
    path = os.path.join(work, f"normal_{cid}.png")
    Image.fromarray(rgb).save(path)
    Image.fromarray((miss * 255).astype(np.uint8)).resize((size, size)).save(os.path.join(work, f"normal_miss_{cid}.png"))
    img = bpy.data.images.load(path)
    img.name = f"normal_{cid}"
    img.colorspace_settings.name = "Non-Color"
    ctx["normal_img"] = img
    tilt = np.degrees(np.arccos(np.clip(n[..., 2], -1, 1)))
    isl = np.asarray(Image.fromarray((island * 255).astype(np.uint8)).resize((size, size))) > 127
    print("NORMALS baked", path, {"size": size, "detail": cfg["detail"], "ext_mm": round(ext * 1000, 1),
                                  "ray_mm": round(ray * 1000, 1), "miss_pct": round(100 * miss.sum() / max(island.sum(), 1), 2),
                                  "tilt_mean_deg": round(float(tilt[isl].mean()), 2),
                                  "tilt_p99_deg": round(float(np.percentile(tilt[isl], 99)), 1),
                                  "s": round(time.time() - t0, 1)})
    return path


def _cleanup(src, arm_mods):
    me = src.data
    mats = list(me.materials)
    bpy.data.objects.remove(src, do_unlink=True)
    bpy.data.meshes.remove(me)
    for mat in mats:
        if mat and mat.users == 0:
            imgs = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image] if mat.node_tree else []
            bpy.data.materials.remove(mat)
            for im in imgs:
                if im.users == 0:
                    bpy.data.images.remove(im)
    for m in arm_mods:
        m.show_render = m.show_viewport = True


def wire(ctx, strength):
    """Put the baked map into every body material (-> glTF normalTexture, scale = strength)."""
    img = ctx.get("normal_img")
    if img is None:
        return False
    for slot in ctx["body"].material_slots:
        mat = slot.material
        if not (mat and mat.node_tree):
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = "Linear"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = strength
        nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    print("NORMALS wired strength", strength)
    return True
