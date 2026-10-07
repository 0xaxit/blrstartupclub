"""Retarget CMU mocap (cgspeed MotionBuilder-friendly BVH) onto the MPFB
`game_engine` rig and bake in-place loop clips.

World-space delta retarget: for every mapped bone,

    T_world(f) = C * S_world(f) * S_world(rest)^-1 * C^-1 * A_b * T_world(rest)

where S is the source armature, T the target, C a yaw that turns the source
facing onto the target facing and A_b a swing that lines the target rest bone
up with the source rest bone (so the source's T-pose and the MakeHuman A-pose
agree). Unmapped bones (fingers) keep their rest pose plus a relaxed curl.

Root motion: the pelvis keeps its vertical bob and lateral sway; forward
travel is removed (in-place clip) and reported as `speed` (m/s) so the web
player can match stride to ground speed.
"""

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 30

# game_engine bone -> cgspeed CMU bone
BONE_MAP = {
    "pelvis": "Hips",
    "spine_01": "LowerBack",
    "spine_02": "Spine",
    "spine_03": "Spine1",
    "neck_01": "Neck",
    "head": "Head",
    "clavicle_l": "LeftShoulder",
    "upperarm_l": "LeftArm",
    "lowerarm_l": "LeftForeArm",
    "hand_l": "LeftHand",
    "clavicle_r": "RightShoulder",
    "upperarm_r": "RightArm",
    "lowerarm_r": "RightForeArm",
    "hand_r": "RightHand",
    "thigh_l": "LeftUpLeg",
    "calf_l": "LeftLeg",
    "foot_l": "LeftFoot",
    "ball_l": "LeftToeBase",
    "thigh_r": "RightUpLeg",
    "calf_r": "RightLeg",
    "foot_r": "RightFoot",
    "ball_r": "RightToeBase",
}

# Source child used to define each source bone's rest direction.
SRC_CHILD = {
    "LowerBack": ["Spine"],
    "Spine": ["Spine1", "Neck1"],
    "Spine1": ["Neck", "Neck1", "Head"],
    "Neck": ["Neck1", "Head"],
    "Neck1": ["Head"],
    "LeftShoulder": ["LeftArm"],
    "LeftArm": ["LeftForeArm"],
    "LeftForeArm": ["LeftHand"],
    "LeftHand": ["LeftFingerBase", "LeftHandIndex1"],
    "RightShoulder": ["RightArm"],
    "RightArm": ["RightForeArm"],
    "RightForeArm": ["RightHand"],
    "RightHand": ["RightFingerBase", "RightHandIndex1"],
    "LeftUpLeg": ["LeftLeg"],
    "LeftLeg": ["LeftFoot"],
    "LeftFoot": ["LeftToeBase"],
    "RightUpLeg": ["RightLeg"],
    "RightLeg": ["RightFoot"],
    "RightFoot": ["RightToeBase"],
}

# Minimum source segment length (BVH units) to trust as a bone direction.
MIN_SEG = 0.3


def _src_dir(src, name):
    head = _src_head_rest(src, name)
    for child in SRC_CHILD[name]:
        if child not in src.data.bones:
            continue
        vec = _src_head_rest(src, child) - head
        if vec.length > MIN_SEG:
            return vec.normalized()
    return None


# relaxed hand: soft cascade from index to pinky (r2 critic: uniform deep middle-joint curl read as claws)
FINGER_CURL = {"01": 0.34, "02": 0.44, "03": 0.22}
FINGER_CASCADE = {"index": 0.7, "middle": 0.88, "ring": 1.0, "pinky": 1.12}
# gaze levelling: pull the head's look direction toward slightly-below-horizontal (r2 critic: office
# woman stared up at the sky). mix = fraction of the pitch error removed per frame.
GAZE_PITCH_DEG = -5.0
GAZE_MIX = 0.75
GRIP_CURL = {"01": 1.15, "02": 1.35, "03": 0.85}
# Clavicles follow the spine: CMU shoulder joints read as a shrug on the MakeHuman rig.
LOCKED = {"clavicle_l": 0.0, "clavicle_r": 0.0}


def _curl_axes(tgt):
    """Bone-local axis per finger bone that bends it toward the palm."""
    axes = {}
    for s in ("l", "r"):
        rw = {n: _tgt_rest_world(tgt, n) for n in (f"hand_{s}", f"thumb_01_{s}", f"pinky_01_{s}")}
        h = rw[f"hand_{s}"].translation
        fdir = (rw[f"hand_{s}"].to_3x3() @ Vector((0, 1, 0))).normalized()
        tdir = rw[f"thumb_01_{s}"].translation - rw[f"pinky_01_{s}"].translation
        tdir = (tdir - fdir * tdir.dot(fdir)).normalized()
        palm = fdir.cross(tdir).normalized()
        if palm.dot(Vector((-h.x, 0, 0))) < 0:
            palm = -palm
        for b in tgt.data.bones:
            if b.name.endswith("_" + s) and b.name.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb"):
                m = _tgt_rest_world(tgt, b.name).to_3x3()
                y = (m @ Vector((0, 1, 0))).normalized()
                ax = y.cross(palm)
                if ax.length < 1e-4:
                    continue
                axes[b.name] = (m.inverted() @ ax.normalized()).normalized()
    return axes


def import_bvh(path):
    before = set(bpy.data.objects)
    bpy.ops.import_anim.bvh(
        filepath=path,
        global_scale=1.0,
        frame_start=1,
        use_fps_scale=False,
        update_scene_fps=False,
        update_scene_duration=False,
        rotate_mode="NATIVE",
        axis_forward="-Z",
        axis_up="Y",
    )
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    return arm


def _src_rest_world(src, name):
    return src.matrix_world @ src.data.bones[name].matrix_local


def _src_head_rest(src, name):
    return (src.matrix_world @ src.data.bones[name].matrix_local).translation


def _tgt_rest_world(tgt, name):
    return tgt.matrix_world @ tgt.data.bones[name].matrix_local


def _yaw_between(a, b):
    a2 = Vector((a.x, a.y, 0)).normalized()
    b2 = Vector((b.x, b.y, 0)).normalized()
    ang = math.atan2(a2.x * b2.y - a2.y * b2.x, a2.dot(b2))
    return Quaternion((0, 0, 1), ang)


def _hip_height(arm, left, right, foot_l, foot_r, rest_fn):
    hips = (rest_fn(arm, left).translation + rest_fn(arm, right).translation) / 2
    foot = (rest_fn(arm, foot_l).translation + rest_fn(arm, foot_r).translation) / 2
    return hips.z - foot.z


def sample_source(src, start, end, src_fps):
    """World matrices of every source bone at FPS, frames [start, end) in source frames."""
    scene = bpy.context.scene
    step = src_fps / FPS
    out = []
    f = float(start)
    while f < end:
        scene.frame_set(int(f), subframe=f - int(f))
        out.append({pb.name: (src.matrix_world @ pb.matrix).copy() for pb in src.pose.bones})
        f += step
    return out


def bvh_info(path):
    frames, ft = 0, 1 / 120
    with open(path) as fh:
        for line in fh:
            if line.startswith("Frames:"):
                frames = int(line.split()[1])
            elif line.startswith("Frame Time:"):
                ft = float(line.split()[2])
                break
    return frames, round(1 / ft)


def _pose_feature(sample, src_rest_inv):
    vec = []
    for name in ("LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg", "LeftArm", "RightArm", "LeftFoot", "RightFoot"):
        par = {"LeftUpLeg": "Hips", "RightUpLeg": "Hips", "LeftLeg": "LeftUpLeg", "RightLeg": "RightUpLeg",
               "LeftArm": "Spine1", "RightArm": "Spine1", "LeftFoot": "LeftLeg", "RightFoot": "RightLeg"}[name]
        rel = (sample[par].to_quaternion().inverted() @ sample[name].to_quaternion())
        vec.extend(rel[:])
    return vec


def _hip_frame(get):
    """Orthonormal pelvis frame from joint positions: x = hip line, z = up the spine."""
    lh, rh, sp = get("LeftUpLeg"), get("RightUpLeg"), get("Spine")
    x = (lh - rh).normalized()
    mid = (lh + rh) / 2
    z = sp - mid
    z = (z - x * z.dot(x)).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_quaternion()


def find_loop(samples, min_len, max_len, skip=10):
    """Best (a, b) with similar poses and b - a in [min_len, max_len] samples."""
    feats = [_pose_feature(s, None) for s in samples]
    best = (1e9, 0, min_len)
    n = len(samples)
    for a in range(skip, n - min_len - skip):
        for b in range(a + min_len, min(n - skip, a + max_len + 1)):
            d = 0.0
            fa, fb = feats[a], feats[b]
            for i in range(0, len(fa), 4):
                dot = abs(sum(fa[i + k] * fb[i + k] for k in range(4)))
                d += 1 - min(1.0, dot)
            if d < best[0]:
                best = (d, a, b)
    return best


def retarget_clip(src, tgt, samples, name, *, loop=True, inplace=True, blend=4, clip_speed_out=None, height_offset=0.0, clamp_rise=False, hold=None, hold_mix=0.15, grip=None, damp=None, facing="auto"):
    """hold: {bone: world rest-frame rotation (Quaternion)} applied relative to
    spine_03's motion (arm carrying a prop); hold_mix keeps a little mocap.
    grip: {"l"|"r": curl multiplier} for fingers wrapping a held prop."""
    hold = hold or {}
    grip = grip or {}
    damp = {**LOCKED, **(damp or {})}
    """Bake `samples` (from sample_source) onto `tgt` as action `name`."""
    src_bones = src.data.bones
    tgt_bones = tgt.data.bones

    # Facing: source left-hip vector onto target left-hip vector.
    s_left = _src_head_rest(src, "LeftUpLeg") - _src_head_rest(src, "RightUpLeg")
    t_left = _tgt_rest_world(tgt, "thigh_l").translation - _tgt_rest_world(tgt, "thigh_r").translation
    face = _yaw_between(s_left, t_left)

    # Leg-length scale for root translation.
    s_hh = _hip_height(src, "LeftUpLeg", "RightUpLeg", "LeftFoot", "RightFoot", _src_rest_world)
    t_hh = _hip_height(tgt, "thigh_l", "thigh_r", "foot_l", "foot_r", _tgt_rest_world)
    scale = t_hh / s_hh
    # Travel direction over the clip -> target forward (-Y in Blender).
    p0 = samples[0]["Hips"].translation
    p1 = samples[-1]["Hips"].translation
    travel = face @ (p1 - p0)
    travel.z = 0
    dist = travel.length
    if facing != "pelvis" and inplace and dist * scale > 0.3:
        head = _yaw_between(travel, Vector((0, -1, 0)))
    else:
        # Standing clips: face the mean pelvis facing forward (-Y).
        left = Vector()
        for smp in samples:
            left += smp["LeftUpLeg"].translation - smp["RightUpLeg"].translation
        left = face @ left
        head = _yaw_between(left, Vector((1, 0, 0)))
    C = head @ face

    duration = (len(samples) - (1 if loop else 0)) / FPS
    speed = dist * scale / duration if duration > 0 else 0.0
    if clip_speed_out is not None:
        clip_speed_out[name] = speed

    # Per-bone alignment swings A_b (world), target rest -> source rest direction.
    align = {}
    for tb, sb in BONE_MAP.items():
        raw = _src_dir(src, sb) if sb in SRC_CHILD else None
        if raw is not None:
            s_dir = face @ raw
            t_rest = _tgt_rest_world(tgt, tb)
            t_dir = (t_rest.to_3x3() @ Vector((0, 1, 0))).normalized()
            align[tb] = t_dir.rotation_difference(s_dir)
        else:
            align[tb] = Quaternion()

    curl_axes = _curl_axes(tgt)
    hip_rest = _hip_frame(lambda n: _src_head_rest(src, n))
    src_rest_rot = {sb: (_src_rest_world(src, sb)).to_quaternion() for sb in BONE_MAP.values()}
    tgt_rest_world = {b.name: _tgt_rest_world(tgt, b.name) for b in tgt_bones}
    tgt_arm_inv = tgt.matrix_world.inverted()

    # Pelvis translation reference.
    hips_rest = samples[0]["Hips"].translation.copy()
    n = len(samples)
    lin = [(samples[i]["Hips"].translation - hips_rest) for i in range(n)]
    drift = (lin[-1] - lin[0]) if inplace else Vector()

    action = bpy.data.actions.new(name)
    tgt.animation_data_create()
    tgt.animation_data.action = action
    order = [b for b in tgt_bones]  # bones are stored parent-before-child
    for pb in tgt.pose.bones:
        pb.rotation_mode = "QUATERNION"

    per_frame = []
    for i, smp in enumerate(samples):
        world = {}
        basis_q = {}
        basis_loc = {}
        for bone in order:
            nm = bone.name
            rest_w = tgt_rest_world[nm]
            if bone.parent:
                par = bone.parent.name
                rest_rel = tgt_rest_world[par].inverted() @ rest_w
                cand = world[par] @ rest_rel
            else:
                cand = rest_w.copy()
            if nm in hold:
                sp = world["spine_03"].to_quaternion() @ tgt_rest_world["spine_03"].to_quaternion().inverted()
                rot = sp @ hold[nm]
                if nm in BONE_MAP and hold_mix > 0:
                    sb = BONE_MAP[nm]
                    moc = C @ smp[sb].to_quaternion() @ src_rest_rot[sb].inverted() @ face.inverted() @ align[nm] @ rest_w.to_quaternion()
                    rot = rot.slerp(moc, hold_mix)
                desired = Matrix.Translation(cand.translation) @ rot.to_matrix().to_4x4()
            elif nm in BONE_MAP:
                sb = BONE_MAP[nm]
                if nm == "pelvis":
                    # CMU hips joints can carry yaw that LHipJoint/RHipJoint cancel; use the joint positions.
                    delta = C @ (_hip_frame(lambda n: smp[n].translation) @ hip_rest.inverted()) @ face.inverted()
                else:
                    delta = C @ smp[sb].to_quaternion() @ src_rest_rot[sb].inverted() @ face.inverted()
                if nm in damp and bone.parent:
                    # keep only part of this bone's motion relative to its parent
                    par_delta = world[bone.parent.name].to_quaternion() @ tgt_rest_world[bone.parent.name].to_quaternion().inverted()
                    delta = par_delta.slerp(delta, damp[nm]) if par_delta.dot(delta) >= 0 else par_delta.slerp(-delta, damp[nm])
                rot = delta @ align[nm] @ rest_w.to_quaternion()
                if nm in LOCKED and bone.parent:
                    # locked bones keep their rest orientation relative to the parent (no source alignment)
                    par_delta = world[bone.parent.name].to_quaternion() @ tgt_rest_world[bone.parent.name].to_quaternion().inverted()
                    rot = par_delta @ rest_w.to_quaternion()
                loc = cand.translation.copy()
                if nm == "pelvis":
                    off = lin[i] - drift * (i / max(1, n - 1))
                    off = (C @ off) * scale
                    if clamp_rise:
                        off.z = min(off.z, 0.0)
                    off.z += height_offset
                    loc = rest_w.translation + off
                desired = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
            else:
                desired = cand.copy()
                side = nm[-1]
                g = grip.get(side, 0.0)
                if nm.split("_")[0] in ("index", "middle", "ring", "pinky"):
                    seg = nm.split("_")[1]
                    relaxed = FINGER_CURL.get(seg, 0.0) * FINGER_CASCADE.get(nm.split("_")[0], 1.0)
                    curl = relaxed * (1 - g) + GRIP_CURL.get(seg, 0.0) * g
                    desired = cand @ Matrix.Rotation(curl, 4, curl_axes.get(nm, Vector((1, 0, 0))))
                elif nm.startswith("thumb_"):
                    desired = cand @ Matrix.Rotation(0.22 + 0.35 * g, 4, curl_axes.get(nm, Vector((1, 0, 0))))
            if nm == "head" and GAZE_MIX > 0:
                q_now = desired.to_quaternion() @ rest_w.to_quaternion().inverted()
                fwd = q_now @ Vector((0, -1, 0))
                horiz = Vector((fwd.x, fwd.y, 0.0))
                if horiz.length > 1e-4:
                    horiz.normalize()
                    p = math.radians(GAZE_PITCH_DEG)
                    target = horiz * math.cos(p) + Vector((0, 0, math.sin(p)))
                    corr = Quaternion().slerp(fwd.rotation_difference(target), GAZE_MIX)
                    desired = Matrix.Translation(desired.translation) @ (corr @ desired.to_quaternion()).to_matrix().to_4x4()
            world[nm] = desired
            basis = cand.inverted() @ desired
            basis_q[nm] = basis.to_quaternion()
            basis_loc[nm] = basis.translation.copy()
        per_frame.append((basis_q, basis_loc))

    # Seamless loop: blend the last `blend` frames toward the first frame.
    if loop and blend > 0 and n > blend * 2:
        first_q, first_l = per_frame[0]
        for k in range(blend):
            idx = n - blend + k
            w = (k + 1) / (blend + 1)
            q, l = per_frame[idx]
            for nm in q:
                q[nm] = q[nm].slerp(first_q[nm], w) if q[nm].dot(first_q[nm]) >= 0 else q[nm].slerp(-first_q[nm], w)
                l[nm] = l[nm].lerp(first_l[nm], w)

    prev = {}
    for i, (bq, bl) in enumerate(per_frame):
        frame = i + 1
        for nm, q in bq.items():
            if nm in prev and prev[nm].dot(q) < 0:
                q.negate()
            prev[nm] = q
        for pb in tgt.pose.bones:
            nm = pb.name
            if nm not in bq:
                continue
            pb.rotation_quaternion = bq[nm]
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=nm)
            if nm == "pelvis":
                pb.location = bl[nm]
                pb.keyframe_insert("location", frame=frame, group=nm)
    # make quaternion curves continuous handled by exporter (linear sampling)
    action.use_fake_user = True
    return action, speed
