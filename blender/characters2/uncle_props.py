"""Uncle-only pieces for build2.py (called from uncle_build.py).

hold_pose(arm)      right arm fixed in a "coffee hold": elbow at the side,
                    forearm forward, palm up. Written into every clip
                    (lowerarm_r/hand_r constant, upperarm_r swing damped).
tumbler_davara(ctx) steel filter-coffee tumbler standing in its davara, built
                    in the held pose on the right palm, then mapped back to the
                    rest pose and skinned rigidly to hand_r (moves with the bone).
skirt_weights(ctx)  the mundu is one tube of cloth: blend the left/right leg
                    weights across the front and back so it deforms like a
                    wrapped skirt instead of splitting into trouser legs.
"""

import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import common
import props

# forearm direction in armature space (character faces -Y, right side is -X)
FORE_DIR = Vector((0.3, -1.0, 0.06)).normalized()
UPPER_AMP = {"walk": 0.3, "run": 0.35, "jump": 0.5, "idle": 1.0}
# a wrapped mundu restricts the gait: shorter stride and much less heel kick
# (r2 critic: the lifted foot punched a black paddle out through the hem)
LEG_AMP = {"walk": {"thigh_l": 0.8, "thigh_r": 0.8, "calf_l": 0.55, "calf_r": 0.55},
           "run": {"thigh_l": 0.85, "thigh_r": 0.85, "calf_l": 0.6, "calf_r": 0.6}}
STRIDE_SCALE = {"walk": 0.84, "run": 0.88}
HOLD_BONES = ("lowerarm_r", "hand_r")


# --------------------------------------------------------------------- skirt

def _cloth_verts(body):
    """Vertices whose albedo is mundu cloth (white or gold border), not sandal
    leather or skin: inside the foot footprint only colour tells them apart."""
    import hair2
    rgb = hair2._albedo(body) ** (1 / 2.2)
    h, w = rgb.shape[:2]
    me = body.data
    uvl = me.uv_layers.active.data
    out = set()
    for p in me.polygons:
        for li in p.loop_indices:
            uv = uvl[li].uv
            c = rgb[int((1 - uv.y % 1.0) * (h - 1)), int((uv.x % 1.0) * (w - 1))]
            mx, mn = float(c.max()), float(c.min())
            sat = (mx - mn) / max(mx, 1e-4)
            white = mx > 0.62 and sat < 0.2
            gold = mx > 0.55 and 0.2 <= sat < 0.75 and c[0] >= c[1] >= c[2] and (c[1] - c[2]) > 0.6 * (c[0] - c[2])
            if white or gold:
                out.add(me.loops[li].vertex_index)
    return out


def _drop_hem_cap(body, ank, near_foot, cloth=None):
    """Tripo closes the bottom of the mundu tube with a flat downward-facing
    sheet between hem and ankles; it stretched into flat flaps when the legs
    moved (r3). Delete it (sandal soles sit lower and are kept)."""
    import bmesh as _bm
    bm = _bm.new()
    bm.from_mesh(body.data)
    mw = body.matrix_world
    rot = mw.to_3x3()
    drop = []
    for f in bm.faces:
        n = (rot @ f.normal).normalized()
        c = mw @ f.calc_center_median()
        if abs(n.z) > 0.6 and 0.025 < c.z < ank + 0.14 and not near_foot(c, 0.05):
            # v2: only the white/gold cap; the footbed/toe box of the sandal also faces up
            if cloth is None or sum(v.index in cloth for v in f.verts) >= 2:
                drop.append(f)
    _bm.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()
    print("MESHFIX hem cap faces dropped", len(drop))


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def skirt_weights(ctx, top_frac=0.9, hem_follow=0.4, split=0.75, smooth=2, pel_floor=0.08, blend=0.0):
    """Re-weight mundu vertices (below the hip joint, above the ankles).

    Each vertex gets pelvis near the waist fading out down the cloth, and a
    leg share split between left and right by its lateral position, so the
    centre front/back hangs between the legs. `hem_follow` is how much of the
    leg weight near the hem goes to the calves (lets the hem swing with the
    stride without tearing).

    v2 (blend > 0): the left/right split is normalised by the cloth's own
    half-width at that height (`blend` = fraction of it the blend spans), so
    the wide lower mundu blends both thighs instead of splitting into two
    trouser legs, and `pel_floor` keeps part of the pelvis on the whole tube
    so the cloth swings less than the legs."""
    arm, body = ctx["arm"], ctx["body"]
    mw = arm.matrix_world

    def bh(n):
        return mw @ arm.data.bones[n].head_local

    pel = bh("pelvis")
    thl, thr = bh("thigh_l"), bh("thigh_r")
    knl, knr = bh("calf_l"), bh("calf_r")
    ank = min(bh("foot_l").z, bh("foot_r").z)
    hip_z = (thl.z + thr.z) / 2
    knee_z = (knl.z + knr.z) / 2
    half = max(abs(thl.x - thr.x) / 2, 0.06)
    z_top = hip_z + (pel.z - hip_z) * top_frac
    z_bot = 0.012  # the hem hangs to ~3 cm above the floor at the sides, below the ankle joints
    # the hem hangs down past the ankle joints: keep only the real feet/sandals
    # (close to a foot bone) on their Meshy weights (r3: hem corners flapped with the feet)
    foot_segs = []
    for sd in ("l", "r"):
        b = arm.data.bones.get(f"ball_{sd}") or arm.data.bones[f"foot_{sd}"]
        foot_segs.append((bh(f"foot_{sd}"), mw @ b.tail_local))

    def near_foot(co, r=0.075):
        """Horizontal footprint test (heel 5 cm behind the ankle joint to the
        toe tip): the soles sit ~12 cm below the ankle joint, so a 3D distance
        to the bone missed them and tore the sandals (r3)."""
        p2 = Vector((co.x, co.y, 0.0))
        for a, b in foot_segs:
            a2, b2 = Vector((a.x, a.y, 0.0)), Vector((b.x, b.y, 0.0))
            d = (b2 - a2).normalized()
            a2 = a2 - d * 0.05
            b2 = b2 + d * 0.03
            ab = b2 - a2
            t = max(0.0, min(1.0, (p2 - a2).dot(ab) / max(ab.length_squared, 1e-8)))
            if (p2 - (a2 + ab * t)).length < r:
                return True
        return False
    _drop_hem_cap(body, ank, near_foot, _cloth_verts(body) if blend > 0 else None)
    cloth = _cloth_verts(body)
    width = _cloth_width(body, cloth, near_foot, z_bot, z_top) if blend > 0 else None
    names = ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r")
    groups = {n: body.vertex_groups.get(n) or body.vertex_groups.new(name=n) for n in names}
    legset = {g.index for g in body.vertex_groups if g.name.startswith(("thigh_", "calf_", "foot_", "ball_"))}
    torso = {g.index for g in body.vertex_groups if g.name in ("pelvis", "spine_01")}
    n = 0
    touched = []
    for v in body.data.vertices:
        co = body.matrix_world @ v.co
        if co.z > z_top or co.z < z_bot:
            continue
        if co.z < ank + 0.02 and near_foot(co, 0.058) and (v.index not in cloth or co.z < 0.05):
            continue
        if blend > 0 and co.z < ank + 0.02 and (co.z < 0.032 or (near_foot(co, 0.12) and v.index not in cloth)):
            continue  # v2: the A-pose sandal's outer rim sits > 6 cm off the foot line (sole "teeth" in the jog)
        wl = sum(g.weight for g in v.groups if g.group in legset | torso)
        if wl < 0.5:
            continue  # hands hanging beside the thigh etc.
        # pelvis share: 1 at the waist, 0 by mid-thigh
        p = float(_smoothstep(hip_z - 0.25, z_top, co.z))
        p = max(p, pel_floor)
        # left share across the body (character's left is +X)
        if width is None:
            lft = float(_smoothstep(-half * split, half * split, co.x))
        else:
            wz = max(float(np.interp(co.z, width[0], width[1])), half)
            lft = float(_smoothstep(-blend * wz, blend * wz, co.x))
        # below the knees part of the leg share moves to the calves
        c = float(_smoothstep(knee_z + 0.05, ank + 0.05, co.z)) * hem_follow
        leg = 1 - p
        new = {"pelvis": p, "thigh_l": leg * lft * (1 - c), "thigh_r": leg * (1 - lft) * (1 - c),
               "calf_l": leg * lft * c, "calf_r": leg * (1 - lft) * c}
        for g in list(v.groups):
            body.vertex_groups[g.group].remove([v.index])
        for name, w in new.items():
            if w > 1e-3:
                groups[name].add([v.index], w, "REPLACE")
        n += 1
        touched.append(v.index)
    _smooth_weights(body, touched, names, smooth)
    _fix_sides(body, arm, set(touched))
    print("MESHFIX skirt verts", n, "z", round(z_bot, 3), "..", round(z_top, 3), "half", round(half, 3))


def _fix_sides(body, arm, skip):
    """Meshy leaves stray weights on the OPPOSITE leg on some ankle/sandal
    vertices (a right-foot strap vertex weighted to calf_l): in the walk they
    stretch into long slivers. Move any opposite-side leg weight onto the
    same-side bone of the same kind."""
    mw = body.matrix_world
    knee_z = (mw @ arm.data.bones["calf_l"].head_local).z
    idx = {g.name: g.index for g in body.vertex_groups}
    kinds = ("thigh", "calf", "foot", "ball")
    moved = 0
    for v in body.data.vertices:
        co = mw @ v.co
        if v.index in skip or co.z > knee_z + 0.05 or abs(co.x) < 0.035:
            continue
        side, other = ("l", "r") if co.x > 0 else ("r", "l")
        w = {g.group: g.weight for g in v.groups}
        for k in kinds:
            gi_o, gi_s = idx.get(f"{k}_{other}"), idx.get(f"{k}_{side}")
            if gi_o is None or gi_s is None or w.get(gi_o, 0) < 1e-3:
                continue
            body.vertex_groups[gi_s].add([v.index], w.get(gi_s, 0) + w[gi_o], "REPLACE")
            body.vertex_groups[gi_o].remove([v.index])
            moved += 1
    print("MESHFIX opposite-leg weights moved", moved)


def _cloth_width(body, cloth, near_foot, z_lo, z_hi, band=0.03):
    """Half-width of the mundu tube per height band (95th percentile of |x|)."""
    mw = body.matrix_world
    pts = {}
    for i in cloth:
        co = mw @ body.data.vertices[i].co
        if z_lo < co.z < z_hi and not near_foot(co, 0.06):
            pts.setdefault(int(co.z / band), []).append(abs(co.x))
    zs = sorted(pts)
    if not zs:
        return (np.array([0.0, 1.0]), np.array([0.1, 0.1]))
    xs = np.array([(k + 0.5) * band for k in zs])
    ws = np.array([float(np.percentile(pts[k], 95)) for k in zs])
    for _ in range(2):  # light smoothing along height
        ws = np.convolve(np.pad(ws, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
    return (xs, ws)


def _smooth_weights(body, verts, names, iters, radius=0.04):
    """Smooth the skirt weights over a spatial radius (r3: the overlap flap and
    hem corners tore away when neighbouring layers got different legs). Uses
    positions, not edges: split seam vertices must get identical weights or
    the cloth cracks open along the seams."""
    if iters <= 0 or not verts:
        return
    from mathutils.kdtree import KDTree
    me = body.data
    mw = body.matrix_world
    gi = {body.vertex_groups[n].index: n for n in names}
    kd = KDTree(len(verts))
    for k, i in enumerate(verts):
        kd.insert(mw @ me.vertices[i].co, k)
    kd.balance()
    nbr = [[j for _co, j, _d in kd.find_range(mw @ me.vertices[i].co, radius)] for i in verts]
    w = np.zeros((len(verts), len(names)), np.float32)
    col = {n: c for c, n in enumerate(names)}
    for k, i in enumerate(verts):
        for g in me.vertices[i].groups:
            if g.group in gi:
                w[k, col[gi[g.group]]] = g.weight
    for _ in range(iters):
        w = np.stack([w[nb].mean(0) for nb in nbr])
    w /= np.maximum(w.sum(1, keepdims=True), 1e-6)
    groups = [body.vertex_groups[n] for n in names]
    for k, i in enumerate(verts):
        for c, g in enumerate(groups):
            if w[k, c] > 1e-3:
                g.add([i], float(w[k, c]), "REPLACE")
            else:
                g.remove([i])


# --------------------------------------------------------------------- hold pose

def _fcurves(act):
    if hasattr(act, "fcurves") and len(act.fcurves):
        return list(act.fcurves)
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def _quat_curves(act, bone):
    path = f'pose.bones["{bone}"].rotation_quaternion'
    cs = sorted((c for c in _fcurves(act) if c.data_path == path), key=lambda c: c.array_index)
    return cs if len(cs) == 4 else None


def _set_curves(cs, fn):
    for pts in zip(*(c.keyframe_points for c in cs)):
        q = fn(Quaternion([k.co[1] for k in pts]))
        for k, val in zip(pts, q):
            k.co[1] = val
            k.handle_left[1] = val
            k.handle_right[1] = val
    for c in cs:
        c.update()


def _scale_about_mean(cs, k):
    qs = [Quaternion([kp.co[1] for kp in pts]) for pts in zip(*(c.keyframe_points for c in cs))]
    mean = Quaternion((0, 0, 0, 0))
    for q in qs:
        sgn = 1 if q.dot(qs[0]) >= 0 else -1
        mean = Quaternion([a + b * sgn for a, b in zip(mean, q)])
    mean.normalize()
    _set_curves(cs, lambda q: mean.slerp(q, k))


def _palm_rest(arm):
    """Rest palm normal of the right hand (A-pose: toward the right thigh)."""
    mw = arm.matrix_world
    hand = arm.data.bones["hand_r"]
    wrist = mw @ hand.head_local
    d = (wrist - mw @ arm.data.bones["lowerarm_r"].head_local).normalized()
    thigh = mw @ arm.data.bones["thigh_r"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    return (toward - d * toward.dot(d)).normalized()


def hold_pose(arm, legs=True):
    """Solve the coffee hold on the idle mid frame, write it into every clip."""
    sc = bpy.context.scene
    idle = bpy.data.actions["idle"]
    arm.animation_data.action = idle
    f0, f1 = idle.frame_range
    sc.frame_set(int((f0 + f1) / 2))
    bpy.context.view_layer.update()
    pbs = arm.pose.bones
    # 1. forearm: minimal swing from its current direction to FORE_DIR
    pb = pbs["lowerarm_r"]
    cur = (pb.tail - pb.head).normalized()
    rot = cur.rotation_difference(FORE_DIR).to_matrix().to_4x4()
    m = pb.matrix.copy()
    loc = m.translation.copy()
    m.translation = Vector()
    m = rot @ m
    m.translation = loc
    pb.matrix = m
    bpy.context.view_layer.update()
    # 2. hand: align (bone axis, palm normal) to (forearm axis tilted a bit down, up)
    ph = pbs["hand_r"]
    rest = arm.data.bones["hand_r"]
    d_rest = (rest.tail_local - rest.head_local).normalized()
    p_rest = _palm_rest(arm)
    p_rest = (p_rest - d_rest * p_rest.dot(d_rest)).normalized()
    fore = (pb.tail - pb.head).normalized()
    d_tgt = (fore + Vector((0, 0, -0.12))).normalized()
    p_tgt = Vector((0, 0, 1))
    p_tgt = (p_tgt - d_tgt * p_tgt.dot(d_tgt)).normalized()

    def frame(d, p):
        return Matrix((d, p, d.cross(p))).transposed()

    r = frame(d_tgt, p_tgt) @ frame(d_rest, p_rest).inverted()
    mh = r.to_4x4() @ rest.matrix_local.to_3x3().to_4x4()
    mh.translation = ph.matrix.translation.copy()
    ph.matrix = mh
    bpy.context.view_layer.update()
    held = {n: pbs[n].rotation_quaternion.copy() for n in HOLD_BONES}
    # 3. write: constant lowerarm/hand, damped upper arm swing
    for act in bpy.data.actions:
        for n in HOLD_BONES:
            cs = _quat_curves(act, n)
            if cs:
                _set_curves(cs, lambda _q, h=held[n]: h)
        amp = UPPER_AMP.get(act.name, 0.5)
        cs = _quat_curves(act, "upperarm_r")
        if cs and amp < 1:
            qs = [Quaternion([k.co[1] for k in pts]) for pts in zip(*(c.keyframe_points for c in cs))]
            mean = Quaternion((0, 0, 0, 0))
            for q in qs:
                s = 1 if q.dot(qs[0]) >= 0 else -1
                mean = Quaternion([a + b * s for a, b in zip(mean, q)])
            mean.normalize()
            _set_curves(cs, lambda q, mu=mean, k=amp: mu.slerp(q, k))
        for bone, k in (LEG_AMP.get(act.name, {}) if legs else {}).items():
            cs = _quat_curves(act, bone)
            if cs:
                _scale_about_mean(cs, k)
    arm.animation_data.action = idle
    sc.frame_set(int((f0 + f1) / 2))
    bpy.context.view_layer.update()
    print("PROP hold pose", {n: tuple(round(x, 3) for x in q) for n, q in held.items()})


# --------------------------------------------------------------------- tumbler

def _steel_image(work):
    """Albedo strip with baked highlight bands: the game's toon shader drops
    metalness, so the steel read has to live in the colour (u = around)."""
    w, h = 256, 8
    u = np.linspace(0, 1, w, endpoint=False)
    base = 0.66 + 0.08 * np.cos(u * 2 * math.pi * 2)
    for c, s, a in ((0.12, 0.035, 0.3), (0.2, 0.07, 0.12), (0.62, 0.05, 0.15), (0.43, 0.1, -0.15),
                    (0.85, 0.09, -0.1)):
        base += a * np.exp(-((u - c) ** 2) / (2 * s * s))
    base = np.clip(base, 0.2, 0.98)
    rgb = np.stack([base * 0.97, base * 0.99, base * 1.02], -1)
    img = np.ones((h, w, 4), np.float32)
    img[..., :3] = np.clip(rgb, 0, 1)[None]  # image is sRGB: store display values
    im = bpy.data.images.new("uncle_steel", w, h)
    im.pixels[:] = img.ravel()
    p = os.path.join(work, "uncle_steel.png")
    im.filepath_raw = p
    im.file_format = "PNG"
    im.save()
    return im


def _lathe(bm, profile, segs, uvs=True):
    """Revolve [(r, z)] around Z; returns the ring vert lists. UV u = angle."""
    rings = []
    for r, z in profile:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z))
                      for k in range(segs)])
    uv = bm.loops.layers.uv.verify()
    nprof = len(profile)
    for i in range(nprof - 1):
        for k in range(segs):
            k2 = (k + 1) % segs
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            if uvs:
                for lp, (uu, vv) in zip(f.loops, ((k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1))):
                    lp[uv].uv = (uu / segs, vv / max(nprof - 1, 1))
    return rings


def _cap(bm, ring, uv_xy=(0.5, 0.5)):
    f = bm.faces.new(ring)
    uv = bm.loops.layers.uv.verify()
    for lp in f.loops:
        lp[uv].uv = uv_xy
    return f


def tumbler_davara(ctx, s=1.0):
    arm = ctx["arm"]
    work = ctx["work"]
    steel_img = _steel_image(work)
    steel = common.plain_material("uncle_steel", image=steel_img, rough=0.16, metal=0.85)
    coffee = props.mat("uncle_coffee", "#b98a5c", rough=0.55)
    segs = 40
    bm = bmesh.new()
    # davara: wide low bowl with a flared, rolled rim (m, base at z=0)
    dav = [(0.0, 0.0), (0.030, 0.0), (0.036, 0.002), (0.041, 0.010), (0.045, 0.022), (0.049, 0.034),
           (0.054, 0.041), (0.056, 0.043), (0.055, 0.045), (0.051, 0.043), (0.046, 0.036), (0.042, 0.024),
           (0.038, 0.012), (0.032, 0.005), (0.0, 0.004)]
    _lathe(bm, [(r * s, z * s) for r, z in dav], segs)
    # tumbler standing in it: tapered cup, rolled lip, 90 mm
    t0 = 0.004
    tum = [(0.0, t0), (0.024, t0), (0.026, t0 + 0.004), (0.028, t0 + 0.03), (0.031, t0 + 0.06),
           (0.0335, t0 + 0.084), (0.0352, t0 + 0.088), (0.0346, t0 + 0.091), (0.0328, t0 + 0.089),
           (0.031, t0 + 0.08)]
    rings = _lathe(bm, [(r * s, z * s) for r, z in tum], segs)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body_bm = bm
    # coffee surface just below the lip (the top is what the third-person camera sees)
    cbm = bmesh.new()
    ring = [cbm.verts.new((0.0308 * s * math.cos(2 * math.pi * k / segs), 0.0308 * s * math.sin(2 * math.pi * k / segs),
                           (t0 + 0.079) * s)) for k in range(segs)]
    _cap(cbm, ring)
    del rings
    # place in the held pose: davara base resting on the palm / curled fingers
    pbs = arm.pose.bones
    ph = pbs["hand_r"]
    mw = arm.matrix_world
    wrist = mw @ ph.head
    along = (mw.to_3x3() @ (ph.tail - ph.head)).normalized()
    up = Vector((0, 0, 1))
    base = wrist + along * 0.075 * s + up * 0.028 * s
    place = Matrix.Translation(base)
    # posed -> rest: inverse of the hand's skinning matrix
    skin = mw @ ph.matrix @ arm.data.bones["hand_r"].matrix_local.inverted() @ mw.inverted()
    to_rest = skin.inverted() @ place
    bmesh.ops.transform(body_bm, matrix=to_rest, verts=body_bm.verts)
    bmesh.ops.transform(cbm, matrix=to_rest, verts=cbm.verts)
    cup = props.mesh_obj(body_bm, "uncle_tumbler_davara", steel, sharp_deg=89)
    cof = props.mesh_obj(cbm, "uncle_coffee", coffee)
    for o in (cup, cof):
        props.rigid(o, arm, {"hand_r": 1.0})
    print("PROP tumbler+davara at", tuple(round(c, 3) for c in base), "tris",
          common.tri_count(cup) + common.tri_count(cof))
    return cup


# --------------------------------------------------------------------- grey hair shell

def grey_hair_shell(ctx, lum_max):
    """hair2.hair_shell picks DARK head polygons; the uncle's hair is grey, so
    pick low-saturation polygons instead (skin is saturated brown). Front-facing
    polygons below the hairline (eye whites, moustache) are left out."""
    import hair2
    body, arm = ctx["body"], ctx["arm"]
    rgb = hair2._albedo(body)
    h, w = rgb.shape[:2]
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    top = max((body.matrix_world @ v.co).z for v in body.data.vertices)
    gi = body.vertex_groups["head"].index
    me = body.data
    uvl = me.uv_layers.active.data
    hw = np.zeros(len(me.vertices), np.float32)
    for v in me.vertices:
        hw[v.index] = sum(g.weight for g in v.groups if g.group == gi)
    keep = []
    for p in me.polygons:
        if hw[list(p.vertices)].mean() < 0.6 or p.center.z < head.z + 0.04:
            continue
        if p.normal.y < -0.45 and p.center.z < top - 0.075:
            continue  # face: eyes, brows, moustache
        uv = sum((uvl[li].uv for li in p.loop_indices), Vector((0, 0))) / p.loop_total
        c = rgb[int((1 - uv.y % 1.0) * (h - 1)), int((uv.x % 1.0) * (w - 1))] ** (1 / 2.2)
        mx, mn = float(c.max()), float(c.min())
        sat = (mx - mn) / max(mx, 1e-4)
        if sat < 0.16 and mx > 0.25:
            keep.append(p.index)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    ks = set(keep)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in ks], context="FACES")
    shell = hair2._Shim.mesh_from_bm(bm, "hair_shell_tmp")
    shell.matrix_world = body.matrix_world.copy()
    print("HAIR grey shell polys", len(keep))
    return shell


# --------------------------------------------------------------------- texture padding

def pad_albedo(ctx, iters=24):
    """Fill the UV gutters with the colour of the nearest island (edge padding).
    The generator's gutters are mid grey; in-game, at lower mip levels, that
    grey bled into the white mundu islands as dark crack lines (r3)."""
    from PIL import Image, ImageDraw
    body, work, cid = ctx["body"], ctx["work"], ctx["id"]
    path = os.path.join(work, f"albedo_{cid}.png")
    im = Image.open(path).convert("RGB")
    w, h = im.size
    mask = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(mask)
    me = body.data
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        pts = [((uvl[li].uv.x % 1.0) * w, (1 - uvl[li].uv.y % 1.0) * h) for li in p.loop_indices]
        dr.polygon(pts, fill=255)
    rgb = np.asarray(im).astype(np.float32)
    known = np.asarray(mask) > 0
    # shrink the island mask by a pixel: the generator's border texels are already grey-tinted
    k2 = known.copy()
    k2[1:, :] &= known[:-1, :]
    k2[:-1, :] &= known[1:, :]
    k2[:, 1:] &= known[:, :-1]
    k2[:, :-1] &= known[:, 1:]
    known = k2
    acc = rgb * known[..., None]
    cnt = known.astype(np.float32)
    for _ in range(iters):
        s = np.zeros_like(acc)
        c = np.zeros_like(cnt)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            s += np.roll(np.roll(acc, dy, 0), dx, 1)
            c += np.roll(np.roll(cnt, dy, 0), dx, 1)
        grow = (~known) & (c > 0)
        acc[grow] = s[grow] / c[grow][:, None]
        cnt[grow] = 1.0
        known = known | grow
    out = np.where(known[..., None], acc, rgb)
    Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(path)
    for img in bpy.data.images:
        if img.name.startswith(f"albedo_{cid}"):
            img.reload()
    print("TEX padded gutters", int((np.asarray(mask) == 0).sum()), "px")


# --------------------------------------------------------------------- gingham

def _box_blur(a, r, passes=3):
    """Separable box blur of an (H, W, C) float array (edge-clamped)."""
    out = a
    for _ in range(passes):
        for ax in (0, 1):
            pad = [(0, 0)] * out.ndim
            pad[ax] = (r + 1, r)
            c = np.cumsum(np.pad(out, pad, mode="edge"), axis=ax)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
            lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
            out = (hi - lo) / (2 * r + 1)
    return out


def _stripe(u, cell, soft=0.12):
    """1 on every other `cell`-wide band, soft edges."""
    s = np.sin(np.pi * u / cell)
    return np.clip(0.5 + 0.5 * s / soft, 0.0, 1.0)


def gingham(ctx, cell=0.034, size_px_blur=38, shade_keep=0.25):
    """Replace the generator's smeared check with a regular gingham that is
    projected in 3D (rest pose) onto the shirt, so the squares stay square
    across the UV islands and decimated triangles (critics: 'brush-smeared
    check'). The old albedo's low-frequency shading (folds, AO) is kept."""
    from PIL import Image

    import texture
    body, work, cid = ctx["body"], ctx["work"], ctx["id"]
    path = os.path.join(work, f"albedo_{cid}.png")
    im = Image.open(path).convert("RGB")
    size = im.size[0]
    rgb = np.asarray(im).astype(np.float32) / 255
    pos, nrm, face = common.raster(body, size)
    valid = face >= 0
    excl = texture.face_bone_weight(body, {"head", "neck_01", "hand_l", "hand_r", "pelvis", "thigh_l", "thigh_r"})
    me = body.data
    mw = body.matrix_world
    zc = np.array([(mw @ p.center).z for p in me.polygons], np.float32)
    bluish = rgb[..., 2] > rgb[..., 0] + 0.02
    lum = rgb.mean(-1)
    # texel-level mask (polygon votes left jagged holes whose old check showed as zigzags):
    # shirt height band, not skin, not warm-white cloth, then a morphological closing
    from PIL import ImageFilter
    skin = texture.skin_mask(rgb) > 0.5
    ex_t = np.zeros(face.shape, np.float32)
    ex_t[valid] = excl[face[valid]]
    base = valid & (pos[..., 2] > 0.88) & (pos[..., 2] < 1.5) & (ex_t < 0.6) & ~skin
    warm_white = (rgb[..., 2] <= rgb[..., 0]) & (lum > 0.55)
    col = (bluish | (lum < 0.42)) & ~warm_white
    m0 = Image.fromarray(((base & col) * 255).astype(np.uint8))
    closed = np.asarray(m0.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11))) > 127
    region = closed & base & ~warm_white
    if region.sum() < 1000:
        print("TEX gingham: no shirt texels", int(region.sum()))
        return
    # palette: the concept's blue / white (the generator's own shirt is AO-darkened and smeared)
    white = np.array([0.88, 0.91, 0.96], np.float32)
    dark = np.array([0.22, 0.34, 0.58], np.float32)
    mid = white * 0.66 + dark * 0.34
    # 3D gingham: the torso is one cylinder (arc length around the body axis, so the
    # squares stay square and no projection seams zigzag), each sleeve one cylinder
    # around its upper-arm bone
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    yc = float(y[region].mean())
    n_cells = 16  # stripes around the body: 2*pi*R = n * cell closes the pattern at the back
    rad = n_cells * cell / math.pi
    u = rad * np.arctan2(x, -(y - yc)) + cell * 0.5
    v = z.copy()
    arm = ctx["arm"]
    wmat = arm.matrix_world
    for side in ("l", "r"):
        w_arm = texture.face_bone_weight(body, {f"upperarm_{side}", f"lowerarm_{side}"})
        sleeve = np.zeros(face.shape, bool)
        sleeve[valid] = w_arm[face[valid]] > 0.5
        sleeve &= region
        if not sleeve.any():
            continue
        bone = arm.data.bones[f"upperarm_{side}"]
        h = np.array(wmat @ bone.head_local)
        d = np.array(wmat @ bone.tail_local) - h
        d /= np.linalg.norm(d)
        e1 = np.cross(d, [0.0, 0.0, 1.0])
        e1 = e1 / np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        p = pos[sleeve] - h
        t = p @ d
        rv = p - t[:, None] * d
        ang = np.arctan2(rv @ e2, rv @ e1)
        u[sleeve] = t
        v[sleeve] = ang * 0.055
    bu, bv = _stripe(u, cell), _stripe(v, cell)
    # both bands: dark; one band: mid; none: white
    t = bu * bv
    one = np.clip(bu + bv - 2 * t, 0, 1)
    pat = white * (1 - one - t)[..., None] + mid * one[..., None] + dark * t[..., None]
    # low-frequency shading of the old texture (folds, AO), mask-aware
    m3 = region[..., None].astype(np.float32)
    r = size_px_blur
    num = _box_blur(rgb.mean(-1, keepdims=True) * m3, r)
    den = _box_blur(m3, r)
    low = num / np.maximum(den, 1e-3)
    ref = float(low[region].mean())
    shade = np.clip((low / ref) ** 0.9, 0.78, 1.1)
    # the baked AO on the coarse decimated shirt triangles is a sawtooth: keep only a trace of it
    shade = 1.0 + (shade - 1.0) * shade_keep
    new = np.clip(pat * shade, 0, 1)
    # feather the region edge a little so seams against skin/mundu do not ring
    soft = np.clip(_box_blur(m3, 1), 0, 1) * region[..., None]
    out = rgb * (1 - soft) + new * soft
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)
    Image.fromarray((region * 255).astype(np.uint8)).resize((1024, 1024)).save(os.path.join(work, "gingham_mask.png"))
    print("TEX gingham texels", int(region.sum()), "cell", cell, "size", size)


def hem_border(ctx, width=0.026, gold=(0.80, 0.60, 0.30)):
    """Redraw the kasavu hem band as one straight gold stripe. The generator's
    border is broken into ragged patches across the UV islands (critic: 'ragged
    hem'); the band height is found from where its gold texels sit."""
    from PIL import Image

    import texture
    body, work, cid = ctx["body"], ctx["work"], ctx["id"]
    path = os.path.join(work, f"albedo_{cid}.png")
    im = Image.open(path).convert("RGB")
    size = im.size[0]
    rgb = np.asarray(im).astype(np.float32) / 255
    pos, nrm, face = common.raster(body, size)
    valid = face >= 0
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    lum = rgb.mean(-1)
    is_gold = (mx > 0.55) & (sat > 0.22) & (sat < 0.8) & (rgb[..., 0] >= rgb[..., 1]) & (rgb[..., 1] >= rgb[..., 2])
    z = pos[..., 2]
    low = valid & (z > 0.03) & (z < 0.25) & is_gold & (texture.skin_mask(rgb) < 0.5)
    if low.sum() < 300:
        print("TEX hem border: no gold texels", int(low.sum()))
        return
    hist, edges = np.histogram(z[low], bins=np.arange(0.03, 0.25, 0.004))
    zc = float(edges[int(hist.argmax())] + 0.002)
    lo, hi = zc - width / 2, zc + width / 2
    # cloth texels only: not skin, not leather/sole (dark), not the foot
    cloth = valid & ~(texture.skin_mask(rgb) > 0.5) & (lum > 0.4)
    band = cloth & (z >= lo) & (z <= hi)
    edge = np.clip(np.minimum(z - lo, hi - z) / 0.003, 0, 1)
    base_lum = float(lum[band].mean()) if band.any() else 1.0
    g = np.array(gold, np.float32)
    shade = np.clip(lum / max(base_lum, 1e-3), 0.85, 1.1)[..., None]
    paint = np.clip(g[None, None, :] * shade, 0, 1)
    # thin inner dark-gold line 1 cm above the band
    line = cloth & (z > hi + 0.006) & (z < hi + 0.010)
    a = (band * edge)[..., None]
    out = rgb * (1 - a) + paint * a
    a2 = (line * 0.55)[..., None]
    out = out * (1 - a2) + (g * 0.72)[None, None, :] * a2
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)
    print("TEX hem border z", round(lo, 3), "..", round(hi, 3), "texels", int(band.sum()))
