"""collegegirl hair fixes (patched into hair2/texture by collegegirl_build.py).

The concept brings one braid forward over her left shoulder; Tripo sculpted
the hair gathered from the back of the head into a big smooth mass behind the
left ear, which read as a grey sack from behind (r0). Fixes:

  * shell(ctx, lum_max): the hair shell also takes the dark polygons behind the
    neck line down to the shoulders (not the front braid), so strand cards
    cover the gathered mass as well as the scalp
  * STYLE: pulled_back with roots allowed below the head joint
  * skin cards like the body (head/neck/upper spine) instead of rigid on the
    head, so cards over the gathered mass follow the mesh under them
  * hair_roughness(ctx): the sculpted hair texels get matte roughness (the
    generator's glossy hair caught a grey sheen)
"""

import os

import bmesh
import numpy as np
from mathutils import Vector
from PIL import Image

import hair
import hair2
import props

HAIR_BONES = ("head", "neck_01", "spine_03", "spine_02", "clavicle_l", "clavicle_r")
# r1 critic: helmet hair, no flyaways -> more lift and flyaways
# r4 critic (v2): noisy, dithered black spikes -> fewer, wider, calmer clumps
STYLE = dict(hair.STYLES["pulled_back"], zmin=float(os.environ.get("CG_HAIR_ZMIN", -0.2)), cards=300, lift=(0.002, 0.006),
             width=(0.03, 0.045), flyaway=float(os.environ.get("CG_HAIR_FLY", 0.02)), wave=0.35)
_CTX = {}
# how far below the shoulder line the shell reaches behind / in front (m); env for the v2 loose-hair mesh
BEHIND_DZ = float(os.environ.get("CG_HAIR_BEHIND_DZ", 0.01))
FRONT_DZ = float(os.environ["CG_HAIR_FRONT_DZ"]) if "CG_HAIR_FRONT_DZ" in os.environ else None


def shell(ctx, lum_max):
    body, arm = ctx["body"], ctx["arm"]
    _CTX["body"] = body
    rgb = hair2._albedo(body)
    h, w = rgb.shape[:2]
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    neck = arm.matrix_world @ arm.data.bones["neck_01"].head_local
    sh_z = (arm.matrix_world @ arm.data.bones["clavicle_l"].head_local).z
    gi = body.vertex_groups["head"].index
    me = body.data
    uvl = me.uv_layers.active.data
    hw = np.zeros(len(me.vertices), np.float32)
    for v in me.vertices:
        hw[v.index] = sum(g.weight for g in v.groups if g.group == gi)
    keep = []
    for p in me.polygons:
        c = p.center
        scalp = hw[list(p.vertices)].mean() >= 0.6 and c.z >= head.z + 0.04
        behind = c.y > neck.y + 0.005 and c.z > sh_z + BEHIND_DZ
        # loose hair falling over the front of the shoulders (concept v2)
        front = FRONT_DZ is not None and c.z > sh_z + FRONT_DZ and abs(c.x) > 0.05
        if not (scalp or behind or front):
            continue
        uv = sum((uvl[li].uv for li in p.loop_indices), Vector((0, 0))) / p.loop_total
        x = int((uv.x % 1.0) * (w - 1))
        y = int((1 - uv.y % 1.0) * (h - 1))
        if float(rgb[y, x].mean()) < (lum_max ** 2.2):
            keep.append(p.index)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    ks = set(keep)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in ks], context="FACES")
    obj = hair2._Shim.mesh_from_bm(bm, "hair_shell_tmp")
    obj.matrix_world = body.matrix_world.copy()
    print("HAIR cg shell polys", len(keep))
    return obj


def skin_cards(obj, arm, _bone):
    body = _CTX.get("body")
    if body is None:
        props.rigid(obj, arm, {"head": 1.0})
        return
    props.skin_like_body(obj, arm, props.body_kd(body, HAIR_BONES), k=8)


def hair_roughness(ctx, lum_max=0.14, rough=0.82):
    work, cid = ctx["work"], ctx["id"]
    rp = os.path.join(work, f"rough_{cid}.png")
    ap = os.path.join(work, f"albedo_{cid}.png")
    if not (os.path.exists(rp) and os.path.exists(ap)):
        return
    r = np.asarray(Image.open(rp).convert("L")).astype(np.float32) / 255
    a = np.asarray(Image.open(ap).convert("RGB").resize((r.shape[1], r.shape[0]))).astype(np.float32) / 255
    dark = a.mean(-1) < lum_max
    r = np.where(dark, np.maximum(r, rough), r)
    em = os.path.join(work, "eyes_mask.png")
    if os.path.exists(em):
        eyes = np.asarray(Image.open(em).convert("L").resize((r.shape[1], r.shape[0]))) > 127
        r = np.where(eyes, np.maximum(r, float(os.environ.get("CG_EYE_ROUGH", 0.55))), r)
        print("TEX cg eye roughness texels", int(eyes.sum()))
    g = (r * 255).astype(np.uint8)
    Image.fromarray(np.stack([g, g, g], -1)).save(rp)
    import bpy
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == os.path.abspath(rp):
            img.reload()
    print("TEX cg hair roughness texels", int(dark.sum()))


def install():
    hair.STYLES["pulled_back_cg"] = STYLE
    hair2.hair_shell = shell
    hair2._Shim.rigid = staticmethod(skin_cards)


def face_tone(ctx, mix=0.85):
    """Pull the face/neck skin to spec face_target (or skin_target): the pale,
    pinkish face texels fall partly outside texture.skin_mask, and a strong
    global skin_mix also turned the mustard kurti peach (r1/r2)."""
    import bpy
    from PIL import ImageFilter

    import common
    import texture

    body, work, cid = ctx["body"], ctx["work"], ctx["id"]
    ap = os.path.join(work, f"albedo_{cid}.png")
    im = Image.open(ap).convert("RGB")
    size = im.size[0]
    rgb = np.asarray(im).astype(np.float32) / 255
    _pos, _nrm, face = common.raster(body, size)
    gi = body.vertex_groups["head"].index
    gn = body.vertex_groups["neck_01"].index if "neck_01" in body.vertex_groups else -1
    me = body.data
    vw = np.zeros(len(me.vertices), np.float32)
    for v in me.vertices:
        vw[v.index] = sum(g.weight for g in v.groups if g.group in (gi, gn))
    pw = np.array([vw[list(p.vertices)].mean() for p in me.polygons], np.float32)
    hw = np.where(face >= 0, pw[np.clip(face, 0, None)], 0.0)
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    # broad mask (a narrow skin test left blotches on the forehead, r3); keep eye whites and hair out
    sclera = (sat < 0.14) & (mx > 0.55)
    skinish = (r >= g * 0.95) & (sat < 0.7) & (mx > 0.3) & ~sclera
    head = skinish & (hw > 0.35)
    if head.sum() < 200:
        print("TEX cg face tone skipped", int(head.sum()))
        return
    tgt = ctx["spec"].get("face_target") or ctx["spec"]["skin_target"]
    ref = texture._hex(tgt)
    cur = rgb[head].mean(0)
    gain = ref / np.maximum(cur, 1e-3)
    soft = np.clip((hw - 0.2) / 0.4, 0, 1) * skinish
    soft = np.asarray(Image.fromarray((soft * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))
                      ).astype(np.float32)[..., None] / 255 * mix
    out = np.clip(rgb * (1 - soft) + np.clip(rgb * gain, 0, 1) * soft, 0, 1)
    Image.fromarray((out * 255 + 0.5).astype(np.uint8)).save(ap)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == os.path.abspath(ap):
            img.reload()
    print("TEX cg face tone head", (cur * 255).round().tolist(), "-> ref", (ref * 255).round().tolist(),
          "texels", int(head.sum()))


def _masked_blur(rgb, m, radius):
    from PIL import ImageFilter

    def blur(a):
        return np.asarray(Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(radius))).astype(np.float32) / 255
    num = np.stack([blur(rgb[..., c] * m) for c in range(3)], -1)
    den = blur(m)[..., None]
    return num / np.maximum(den, 1e-3)


def face_fix(ctx, smooth=0.8, iris_hex="#4a2f1f"):
    """r1 critic: grey-blue glassy eyes, grey-green grime blotches on the face,
    kurti colour drifting to khaki in-game.
      * face skin: frequency split, keep fine detail, replace the blotchy
        mid/low band with a masked blur of the face skin
      * irises: grey/blue texels in the eye band (front of the head, eye
        height) recoloured to dark brown, keeping their shading
      * kurti: mustard texels on torso/arm polygons get a little more
        saturation and value so the print survives the toon shader
    """
    import bpy

    import common

    body, arm, work, cid = ctx["body"], ctx["arm"], ctx["work"], ctx["id"]
    ap = os.path.join(work, f"albedo_{cid}.png")
    rgb = np.asarray(Image.open(ap).convert("RGB")).astype(np.float32) / 255
    size = rgb.shape[0]
    pos, nrm, face = common.raster(body, size)
    me = body.data

    def poly_w(names):
        idx = {body.vertex_groups[n].index for n in names if n in body.vertex_groups}
        vw = np.zeros(len(me.vertices), np.float32)
        for v in me.vertices:
            vw[v.index] = sum(g.weight for g in v.groups if g.group in idx)
        pw = np.array([vw[list(p.vertices)].mean() for p in me.polygons], np.float32)
        return np.where(face >= 0, pw[np.clip(face, 0, None)], 0.0)

    hw = poly_w(("head",))
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    top = max((body.matrix_world @ v.co).z for v in me.vertices)
    s = ctx["height"] / 1.66
    # --- irises
    eye_lo, eye_hi = (float(x) for x in os.environ.get("CG_EYE_BAND", "0.165,0.105").split(","))
    eye_band = (pos[..., 2] > top - eye_lo * s) & (pos[..., 2] < top - eye_hi * s)
    eye_x = (np.abs(pos[..., 0]) > 0.012 * s) & (np.abs(pos[..., 0]) < 0.058 * s)
    front = nrm[..., 1] < -0.35
    # grey/blue/green-grey irises: not skin-warm (r clearly above g), not the white sclera
    coolgrey = (r < g * 1.08) & (sat < 0.4) & (mx > 0.12) & (mx < 0.8) & ~((sat < 0.1) & (mx > 0.62))
    iris = (hw > 0.5) & eye_band & eye_x & front & coolgrey
    if "CG_EYE_CENTER" in os.environ:
        # measured eye centres (front ortho albedo lookup): |x|, drop below the top; the grey-brown iris
        # is warm enough to pass as skin, so take the disc instead of a colour test (v2)
        ex, ez = (float(v) for v in os.environ["CG_EYE_CENTER"].split(","))
        rad = float(os.environ.get("CG_IRIS_R", 0.0075)) * s
        dx = np.abs(np.abs(pos[..., 0]) - ex * s)
        dz = pos[..., 2] - (top - ez * s)
        disc = (dx * dx + dz * dz < rad * rad) & front & (hw > 0.5)
        iris = disc & (rgb.mean(-1) < 0.55) & ~((sat < 0.12) & (mx > 0.6))
    # v2: the irises are brown in the atlas but read grey-green: a glossy eye mirrors the grey sky.
    # Save the eye region so hair_roughness can matte it down.
    eyes = (hw > 0.5) & eye_band & eye_x & front
    Image.fromarray((eyes * 255).astype(np.uint8)).save(os.path.join(work, "eyes_mask.png"))
    n_iris = int(iris.sum())
    if n_iris:
        tgt = np.array([int(iris_hex[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
        lum = rgb.mean(-1)
        lm = float(lum[iris].mean())
        shade = np.clip(lum / max(lm, 1e-3), 0.5, 1.6)[..., None]
        rgb = np.where(iris[..., None], np.clip(tgt * shade, 0, 1), rgb)
    # --- face skin smoothing (not eyes, brows, lips, hair)
    sclera = (sat < 0.14) & (mx > 0.55)
    lips = (sat > 0.42) & (r > g * 1.45)
    skin = (hw > 0.45) & (r >= g * 0.95) & (mx > 0.3) & (sat < 0.7) & ~sclera & ~lips & ~iris
    m = skin.astype(np.float32)
    base = _masked_blur(rgb, m, 14)
    fine = rgb - _masked_blur(rgb, m, 2.5)
    new = np.clip(base + fine * 0.9, 0, 1)
    soft = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(
        __import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(2))).astype(np.float32)[..., None] / 255
    rgb = rgb * (1 - soft * smooth) + new * soft * smooth
    # --- kurti: mustard texels on torso/arms
    tw = poly_w(("spine_01", "spine_02", "spine_03", "pelvis", "clavicle_l", "clavicle_r", "upperarm_l",
                 "upperarm_r", "lowerarm_l", "lowerarm_r"))
    hue_y = (r > g) & (g > b * 1.25) & (sat > 0.35) & (mx > 0.45)
    kurti = (tw > 0.5) & hue_y
    k = kurti[..., None].astype(np.float32)
    gray = rgb.mean(-1, keepdims=True)
    vivid = np.clip((gray + (rgb - gray) * 1.18) * 1.06, 0, 1)
    rgb = rgb * (1 - k) + vivid * k
    Image.fromarray((rgb * 255 + 0.5).astype(np.uint8)).save(ap)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == os.path.abspath(ap):
            img.reload()
    print("TEX cg face_fix iris", n_iris, "skin", int(skin.sum()), "kurti", int(kurti.sum()))


def limb_fix(ctx, mix=0.6):
    """r2 critic: grey, desaturated forearms/hands next to the face; white
    scrunchie on the gathered hair read as a bun with a white band in-game.
      * forearm/hand skin texels pulled toward skin_target
      * light, low-saturation texels on the hair behind the neck -> hair black
    """
    import bpy
    from PIL import ImageFilter

    import common
    import texture

    body, arm, work, cid = ctx["body"], ctx["arm"], ctx["work"], ctx["id"]
    ap = os.path.join(work, f"albedo_{cid}.png")
    rgb = np.asarray(Image.open(ap).convert("RGB")).astype(np.float32) / 255
    size = rgb.shape[0]
    pos, _nrm, face = common.raster(body, size)
    me = body.data

    def poly_w(names):
        idx = {body.vertex_groups[n].index for n in names if n in body.vertex_groups}
        vw = np.zeros(len(me.vertices), np.float32)
        for v in me.vertices:
            vw[v.index] = sum(g.weight for g in v.groups if g.group in idx)
        pw = np.array([vw[list(p.vertices)].mean() for p in me.polygons], np.float32)
        return np.where(face >= 0, pw[np.clip(face, 0, None)], 0.0)

    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lw = poly_w(("lowerarm_l", "lowerarm_r", "hand_l", "hand_r"))
    skin = (lw > 0.5) & (r > g) & (g > b * 0.9) & (sat > 0.12) & (sat < 0.65) & (mx > 0.25)
    # the kurti cuff is mustard (high saturation, g close to r): keep it out
    skin &= ~((g > r * 0.72) & (sat > 0.45))
    n_skin = int(skin.sum())
    if n_skin > 200:
        tgt = texture._hex(ctx["spec"]["skin_target"])
        cur = rgb[skin].mean(0)
        gain = tgt / np.maximum(cur, 1e-3)
        m = np.asarray(Image.fromarray((skin * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
                       ).astype(np.float32)[..., None] / 255 * mix
        rgb = rgb * (1 - m) + np.clip(rgb * gain, 0, 1) * m
    # scrunchie / light band on the hair behind the neck
    neck = arm.matrix_world @ arm.data.bones["neck_01"].head_local
    hw = poly_w(("head", "neck_01", "spine_03"))
    # near-white, unsaturated (skin at the nape is saturated, so it stays)
    band = (hw > 0.3) & (pos[..., 1] > neck.y + 0.01) & (pos[..., 2] > neck.z - 0.05) & (mx > 0.5) & (sat < 0.2)
    n_band = int(band.sum())
    rgb = np.where(band[..., None], np.array([0.07, 0.055, 0.05], np.float32) * (0.7 + 0.6 * rgb), rgb)
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(ap)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == os.path.abspath(ap):
            img.reload()
    print("TEX cg limb_fix skin", n_skin, "hair band", n_band)


def _poly_w(ctx, face, names):
    body = ctx["body"]
    me = body.data
    idx = {body.vertex_groups[n].index for n in names if n in body.vertex_groups}
    vw = np.zeros(len(me.vertices), np.float32)
    for v in me.vertices:
        vw[v.index] = sum(g.weight for g in v.groups if g.group in idx)
    pw = np.array([vw[list(p.vertices)].mean() for p in me.polygons], np.float32)
    return np.where(face >= 0, pw[np.clip(face, 0, None)], 0.0)


def post_face(ctx):
    """After the shared --upgrade skin pass (needs ctx["face_lm"/"face_fp"] from skin.process):
      * lower-lid smudge: the generator's dark under-eye shadow read as painted makeup
        ('heavy smudged sockets', finisher critics) -> lifted toward the cheek tone
      * hair tone: pure-black sculpted hair -> very dark brown with a little warmth
      * watch: the blue dial / chunky look -> dark slate
    Texture-only (albedo file), so it is glTF-safe."""
    import bpy

    import common

    lm, fp = ctx.get("face_lm"), ctx.get("face_fp")
    work, cid = ctx["work"], ctx["id"]
    ap = os.path.join(work, f"albedo_{cid}.png")
    rgb = np.asarray(Image.open(ap).convert("RGB")).astype(np.float32) / 255
    size = rgb.shape[0]
    _pos, _nrm, face = common.raster(ctx["body"], size)
    lum = rgb.mean(-1)
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    n_lid = 0
    if lm and fp is not None and lm.get("eyes_ok"):
        ref = float(np.median(lum[fp["sel"] & (np.abs(fp["x"]) < 0.05) & (fp["z"] < lm["eye_z"] - 0.02)
                                  & (fp["z"] > lm["eye_z"] - 0.045) & (lum > 0.3)]))
        for ex, ez in lm["eyes"].values():
            dx, dz = fp["x"] - ex, fp["z"] - ez
            ymed = float(np.median(fp["y"][fp["sel"] & (np.hypot(dx, dz) < 0.008)]))
            zone = fp["sel"] & (np.abs(fp["y"] - ymed) < 0.008) & (dz < -0.0042) & (dz > -0.014) & (np.abs(dx) < 0.021)
            fall = np.clip(1 - (np.abs(dx) / 0.021) ** 2, 0, 1) * np.clip((dz + 0.014) / 0.004, 0, 1) \
                * np.clip((-0.0042 - dz) / 0.0025, 0, 1)
            dark = np.clip((ref * 0.95 - lum) / max(ref * 0.5, 1e-3), 0, 1)
            w = (zone * fall * dark * 0.75).astype(np.float32)
            gain = np.clip(ref / np.maximum(lum, 0.03), 1.0, 2.6)
            rgb = np.where(zone[..., None], rgb * (1 - w[..., None]) + np.clip(rgb * gain[..., None], 0, 1) * w[..., None], rgb)
            n_lid += int((w > 0.05).sum())
    # hair: lift the black floor toward a warm dark brown
    hw = _poly_w(ctx, face, ("head",))
    hair = (face >= 0) & (hw > 0.5) & (lum < 0.17) & (sat < 0.6)
    lift = np.clip(1 - lum / 0.17, 0, 1)[..., None] * np.array([0.032, 0.020, 0.012], np.float32)
    rgb = np.where(hair[..., None], np.clip(rgb + lift, 0, 1), rgb)
    # watch: blue dial on the left wrist
    lw = _poly_w(ctx, face, ("lowerarm_l", "hand_l"))
    blue = (lw > 0.4) & (rgb[..., 2] > rgb[..., 0] * 1.12) & (mx > 0.18)
    g = rgb.mean(-1, keepdims=True)
    rgb = np.where(blue[..., None], g * np.array([0.42, 0.45, 0.5], np.float32), rgb)
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(ap)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == os.path.abspath(ap):
            img.reload()
    print("TEX cg post_face lid", n_lid, "hair", int(hair.sum()), "watch", int(blue.sum()))
