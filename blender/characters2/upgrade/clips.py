"""Meshy mocap clips -> the game's idle/walk/jog/run/jump on any Meshy-rigged character.

The clips were bought once from Meshy's animation library by rigging the techie
mesh with `enable_animation` (see UPGRADE.md, spend.log). Every Meshy rig has the
same 24 bone names, so the source armatures are kept in one library blend:

    $BLENDER_BIN -b --python clips.py -- --make-lib      # GLBs in ANIM_DIR -> meshy_clips.blend

build(ctx) then retargets each clip onto the renamed game rig with the world-space
delta retarget of characters/retarget.py (source = Meshy names) and measures the
ground speed from the planted foot, so the web player's stride matching
(`clip_speeds`) removes foot sliding.

Clip sources (Meshy action ids): idle 252 Idle_12, walk 30 Casual_Walk,
walk_f 1 Walking_Woman, jog 14 Run_02, run 530 run_fast_3, sprint 16 RunFast, jump 466 Regular_Jump.

Game clips: idle, walk (stroll ~0.7 m/s), jog (~4 m/s, the player's 4.6 m/s "walk"),
run (sprint, the player's 8.5 m/s), jump. character-model.tsx picks the
locomotion clip whose clip_speed best matches the ground speed.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "characters"))

import retarget as rt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))  # blender/, for blr_paths
import blr_paths  # noqa: E402

ANIM_DIR = str(blr_paths.CHARS2_DIR / "anim")
LIB = os.path.join(ANIM_DIR, "meshy_clips.blend")
SOURCES = {"idle": "idle.glb", "walk": "walk.glb", "walk_f": "walk_f.glb", "jog": "jog.glb",
           "run": "run.glb", "sprint": "sprint.glb", "jump": "jump.glb"}

# game_engine bone -> Meshy bone
MESHY_MAP = {
    "pelvis": "Hips", "spine_01": "Spine02", "spine_02": "Spine01", "spine_03": "Spine", "neck_01": "neck",
    "head": "Head", "clavicle_l": "LeftShoulder", "upperarm_l": "LeftArm", "lowerarm_l": "LeftForeArm",
    "hand_l": "LeftHand", "clavicle_r": "RightShoulder", "upperarm_r": "RightArm",
    "lowerarm_r": "RightForeArm", "hand_r": "RightHand", "thigh_l": "LeftUpLeg", "calf_l": "LeftLeg",
    "foot_l": "LeftFoot", "ball_l": "LeftToeBase", "thigh_r": "RightUpLeg", "calf_r": "RightLeg",
    "foot_r": "RightFoot", "ball_r": "RightToeBase",
}
MESHY_CHILD = {
    "Spine02": ["Spine01"], "Spine01": ["Spine"], "Spine": ["neck"], "neck": ["Head"], "Head": ["head_end"],
    "LeftShoulder": ["LeftArm"], "LeftArm": ["LeftForeArm"], "LeftForeArm": ["LeftHand"],
    "RightShoulder": ["RightArm"], "RightArm": ["RightForeArm"], "RightForeArm": ["RightHand"],
    "LeftUpLeg": ["LeftLeg"], "LeftLeg": ["LeftFoot"], "LeftFoot": ["LeftToeBase"],
    "RightUpLeg": ["RightLeg"], "RightLeg": ["RightFoot"], "RightFoot": ["RightToeBase"],
}

# per game clip: library source, loop, optional trim (source frames at 30 fps)
# amp: rotation amplitude about the clip mean (walk: Casual_Walk's arms barely
# swing, u5 critics "arms hang dead"; jog: a softer stride, u5 "hyperextended back leg")
# arm_in: degrees the upper arms swing toward the body (the bulky-garment A-pose rig
# holds them splayed, u3 critic: "arm hangs straight and splayed away")
# leg_out: degrees the thighs swing outward (Meshy runs cross the feet onto one line,
# read from behind in-game as a scissor step, u1 critic)
CLIPS = {
    "idle": dict(src="idle", arm_in=2.0),
    "walk": dict(src="walk", leg_out=2.0, arm_in=3.0, amp={"upperarm_l": 1.5, "upperarm_r": 1.5}),
    "jog": dict(src="jog", leg_out=4.5, amp={"calf_l": 0.8, "calf_r": 0.8, "thigh_l": 0.85, "thigh_r": 0.85}),
    "run": dict(src="sprint", leg_out=4.0),
    "jump": dict(src="jump", loop=False),
}
# a clip's feet are "planted" below this height above their lowest point (m)
PLANT_EPS = 0.03


def make_lib():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    for name, fn in SOURCES.items():
        path = os.path.join(ANIM_DIR, fn)
        if not os.path.exists(path):
            print("LIB missing", path)
            continue
        before = set(bpy.data.objects)
        acts_before = set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == "ARMATURE")
        for o in new:
            if o is not arm:
                bpy.data.objects.remove(o, do_unlink=True)
        arm.name = f"src_{name}"
        act = next(a for a in bpy.data.actions if a not in acts_before)
        act.name = f"meshy_{name}"
        act.use_fake_user = True
        arm.animation_data.action = act
        print("LIB", name, act.frame_range[:])
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)
    bpy.ops.wm.save_as_mainfile(filepath=LIB)
    print("LIB saved", LIB)


def _load_src(name):
    """Append src_<name> (armature + its action) from the library."""
    with bpy.data.libraries.load(LIB, link=False) as (src, dst):
        dst.objects = [f"src_{name}"]
    obj = dst.objects[0]
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _frames(src):
    a, b = src.animation_data.action.frame_range
    return int(math.floor(a)), int(math.ceil(b))


def _foot_track(arm, action, n):
    arm.animation_data.action = action
    out = []
    for f in range(1, n + 1):
        bpy.context.scene.frame_set(f)
        out.append({s: (arm.matrix_world @ arm.pose.bones[f"ball_{s}"].head).copy() for s in ("l", "r")})
    return out


def planted_speed(arm, action, n):
    """Ground speed that keeps the planted foot still: for every contact
    segment (consecutive frames with the toe near its lowest height) the toe's
    backward travel over the segment's duration, averaged by duration."""
    tr = _foot_track(arm, action, n)
    zmin = min(min(p["l"].z, p["r"].z) for p in tr)
    dist = dur = 0.0
    for s in ("l", "r"):
        seg = []
        for i in range(n + 1):
            down = i < n and tr[i][s].z < zmin + PLANT_EPS
            if down:
                seg.append(i)
                continue
            if len(seg) >= 2:
                a, b = tr[seg[0]][s], tr[seg[-1]][s]
                dist += Vector((b.x - a.x, b.y - a.y)).length
                dur += (seg[-1] - seg[0]) / rt.FPS
            seg = []
    return dist / dur if dur > 0 else 0.0


def stance_speed(arm, action, n):
    """Skirt clips: their short, damped strides break planted_speed's contact
    segments. Mean horizontal speed of whichever toe is lowest, over frames where
    that toe is within 5 cm of the floor (the stance foot moves back at body speed)."""
    tr = _foot_track(arm, action, n)
    zmin = min(min(p["l"].z, p["r"].z) for p in tr)
    vals = []
    for i in range(n):
        j = (i + 1) % n
        s = "l" if tr[i]["l"].z <= tr[i]["r"].z else "r"
        if tr[i][s].z > zmin + 0.05 or tr[j][s].z > zmin + 0.08:
            continue
        a, b = tr[i][s], tr[j][s]
        vals.append(Vector((b.x - a.x, b.y - a.y)).length * rt.FPS)
    return sum(vals) / len(vals) if vals else 0.0


def ground(arm, action, n, loop=True):
    """Shift the pelvis so the clip's planted toes sit at their rest height
    (Meshy clips float 1-4 cm or sink on other rigs)."""
    rest = min((arm.matrix_world @ arm.data.bones[f"ball_{s}"].head_local).z for s in ("l", "r"))
    tr = _foot_track(arm, action, n)
    zs = sorted(min(p["l"].z, p["r"].z) for p in tr)
    # planted level: low percentile for loops, the first frame (standing take-off) for the jump
    planted = zs[len(zs) // 10] if loop else min(tr[0]["l"].z, tr[0]["r"].z)
    dz = rest - planted
    if abs(dz) < 0.003:
        return 0.0
    pel = arm.data.bones["pelvis"]
    local = pel.matrix_local.to_3x3().inverted() @ (arm.matrix_world.to_3x3().inverted() @ Vector((0, 0, dz)))
    path = 'pose.bones["pelvis"].location'
    for c in _fcurves(action):
        if c.data_path == path:
            for k in c.keyframe_points:
                k.co[1] += local[c.array_index]
                k.handle_left[1] += local[c.array_index]
                k.handle_right[1] += local[c.array_index]
            c.update()
    return dz


def _fcurves(act):
    if hasattr(act, "fcurves") and len(act.fcurves):
        return list(act.fcurves)
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def swing(arm, action, swings):
    """Pre-multiply a world swing about Y at the joint onto every key: {bone: deg}
    (same convention as build2.swing_bones: + lowers a +X-side limb inward)."""
    from mathutils import Quaternion
    for name, deg in swings.items():
        rest = (arm.matrix_world @ arm.data.bones[name].matrix_local).to_quaternion()
        q_local = rest.inverted() @ Quaternion((0, 1, 0), math.radians(deg)) @ rest
        path = f'pose.bones["{name}"].rotation_quaternion'
        curves = sorted((c for c in _fcurves(action) if c.data_path == path), key=lambda c: c.array_index)
        if len(curves) != 4:
            continue
        for pts in zip(*(c.keyframe_points for c in curves)):
            q2 = q_local @ Quaternion([k.co[1] for k in pts])
            for k, v in zip(pts, q2):
                k.co[1] = v
                k.handle_left[1] = v
                k.handle_right[1] = v
        for c in curves:
            c.update()


def _trim_jump(src, f0, f1):
    """Take-off to landing: frames where both feet are off their standing height."""
    sc = bpy.context.scene
    zs = []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        zs.append(min((src.matrix_world @ src.pose.bones[b].head).z for b in ("LeftToeBase", "RightToeBase")))
    ground = min(zs)
    air = [i for i, z in enumerate(zs) if z > ground + 0.06]
    if not air:
        return f0, f1
    # start at lift-off: the game plays the clip once the body is already airborne
    a = max(0, air[0] - 1)
    b = min(len(zs) - 1, air[-1] + 3)
    return f0 + a, f0 + b


def scale_amplitude(action, amps):
    """Scale each bone's rotation about its per-clip mean: {bone: factor}."""
    from mathutils import Quaternion
    for name, k in amps.items():
        path = f'pose.bones["{name}"].rotation_quaternion'
        curves = sorted((c for c in _fcurves(action) if c.data_path == path), key=lambda c: c.array_index)
        if len(curves) != 4:
            continue
        keys = list(zip(*(c.keyframe_points for c in curves)))
        qs = [Quaternion([kp.co[1] for kp in pts]) for pts in keys]
        mean = Quaternion((0, 0, 0, 0))
        for q in qs:
            mean = Quaternion([a + b * (1 if q.dot(qs[0]) >= 0 else -1) for a, b in zip(mean, q)])
        mean.normalize()
        for pts, q in zip(keys, qs):
            # works for k > 1 too (slerp refuses to extrapolate)
            d = mean.inverted() @ q
            if d.w < 0:
                d.negate()
            axis, ang = d.to_axis_angle()
            q2 = mean @ Quaternion(axis, ang * k)
            if q2.dot(q) < 0:
                q2.negate()
            for kp, v in zip(pts, q2):
                kp.co[1] = v
                kp.handle_left[1] = v
                kp.handle_right[1] = v
        for c in curves:
            c.update()


# ankle-length garments (mundu, saree, long kurta) wrap the legs in one tube: a real
# jog/run kicks the heel through the back of it and splits it into trouser legs
# (uncle u1/u3). Skirt gait per clip, applied after the retarget:
#   thigh  hip swing amplitude about the clip mean
#   calf   knee flexion scale toward straight, then a soft clamp at calf_max (deg)
#   sway   lateral pelvis shift (m) toward the planted foot + pelvis roll (deg)
#   speed_ratio  (clip, k): declare k x that clip's speed instead of measuring (a damped
#          sprint has almost no planted-foot contact, so the measure is noise)
#   slide  the declared clip speed is raised by this factor, so the loader plays the
#          short-stride clip at a sane cadence (feet slide a little at 4.6 m/s)
SKIRT_GAIT = {
    "walk": dict(thigh=0.9, calf=0.85, calf_max=38, sway=0.012, roll=1.5, slide=1.0),
    "jog": dict(thigh=0.58, calf=0.5, calf_max=40, sway=0.016, roll=2.0, slide=1.5),
    "run": dict(thigh=0.7, calf=0.55, calf_max=50, sway=0.016, roll=2.0, slide=1.9, speed_ratio=("jog", 1.45)),
}


def scale_flexion(action, bone, scale, cmax):
    """Hinge joint: scale the rotation angle (deg) toward the rest pose, then
    soft-clamp it above 0.75*cmax (the heel must not kick out of the hem)."""
    from mathutils import Quaternion
    path = f'pose.bones["{bone}"].rotation_quaternion'
    curves = sorted((c for c in _fcurves(action) if c.data_path == path), key=lambda c: c.array_index)
    if len(curves) != 4:
        return
    knee = math.radians(cmax * 0.75)
    top = math.radians(cmax)
    for pts in zip(*(c.keyframe_points for c in curves)):
        q = Quaternion([k.co[1] for k in pts])
        if q.w < 0:
            q.negate()
        axis, ang = q.to_axis_angle()
        a = ang * scale
        if a > knee:
            a = min(top, knee + (a - knee) * 0.35)
        q2 = Quaternion(axis, a)
        for k, v in zip(pts, q2):
            k.co[1] = v
            k.handle_left[1] = v
            k.handle_right[1] = v
    for c in curves:
        c.update()


def pelvis_sway(arm, action, n, shift, roll_deg):
    """Hip sway for clips that have none: shift the pelvis sideways toward the
    planted foot and roll it (the swing-side hip drops), keyed on every frame."""
    from mathutils import Quaternion
    tr = _foot_track(arm, action, n)
    d = [t["r"].z - t["l"].z for t in tr]  # > 0: left foot planted (left is +X)
    span = max(max(abs(x) for x in d), 1e-4)
    s = [x / span for x in d]
    for _ in range(2):
        s = [(s[i - 1] + 2 * s[i] + s[(i + 1) % len(s)]) / 4 for i in range(len(s))]
    pel = arm.data.bones["pelvis"]
    inv_bone = pel.matrix_local.to_3x3().inverted()
    inv_w = arm.matrix_world.to_3x3().inverted()
    rest = (arm.matrix_world @ pel.matrix_local).to_quaternion()
    loc = {c.array_index: c for c in _fcurves(action) if c.data_path == 'pose.bones["pelvis"].location'}
    rot = sorted((c for c in _fcurves(action) if c.data_path == 'pose.bones["pelvis"].rotation_quaternion'),
                 key=lambda c: c.array_index)
    for i in range(min(n, len(s))):
        off = inv_bone @ (inv_w @ Vector((shift * s[i], 0, 0)))
        for axis, c in loc.items():
            if i < len(c.keyframe_points):
                k = c.keyframe_points[i]
                k.co[1] += off[axis]
                k.handle_left[1] += off[axis]
                k.handle_right[1] += off[axis]
        if len(rot) == 4 and i < len(rot[0].keyframe_points):
            q_local = rest.inverted() @ Quaternion((0, 1, 0), math.radians(roll_deg * s[i])) @ rest
            q2 = q_local @ Quaternion([c.keyframe_points[i].co[1] for c in rot])
            for c, v in zip(rot, q2):
                k = c.keyframe_points[i]
                k.co[1] = v
                k.handle_left[1] = v
                k.handle_right[1] = v
    for c in list(loc.values()) + rot:
        c.update()


def build(ctx, walk="walk", gaze_mix=0.35, skirt=False):
    """Bake the game clips onto ctx["arm"] (game bone names). Returns clip speeds."""
    arm = ctx["arm"]
    sc = bpy.context.scene
    sc.render.fps = rt.FPS
    rt.BONE_MAP = {k: v for k, v in MESHY_MAP.items() if k in arm.data.bones}
    rt.SRC_CHILD = MESHY_CHILD
    rt.LOCKED = {}
    rt.GAZE_MIX = gaze_mix
    rt._curl_axes = lambda tgt: {}
    clips = dict(CLIPS)
    clips["walk"] = dict(CLIPS["walk"], src=walk)
    speeds = {}
    for name, c in clips.items():
        src = _load_src(c["src"])
        f0, f1 = _frames(src)
        loop = c.get("loop", True)
        if not loop:
            f0, f1 = _trim_jump(src, f0, f1)
        smp = rt.sample_source(src, f0, f1 + 1, rt.FPS)
        if loop:
            # Meshy loops end on the first pose: the loop blend closes the seam
            act, sp = rt.retarget_clip(src, arm, smp, name, loop=True, blend=3,
                                       facing="pelvis" if name == "idle" else "auto")
        else:
            act, sp = rt.retarget_clip(src, arm, smp, name, loop=False, clamp_rise=True)
        n = len(smp)
        if c.get("amp"):
            scale_amplitude(act, c["amp"])
        gait = SKIRT_GAIT.get(name) if skirt else None
        if gait:
            # toes: a bending ball bone folds the flat sandal sole
            scale_amplitude(act, {"thigh_l": gait["thigh"], "thigh_r": gait["thigh"], "ball_l": 0.3, "ball_r": 0.3})
            for bone in ("calf_l", "calf_r"):
                scale_flexion(act, bone, gait["calf"], gait["calf_max"])
        if c.get("arm_in"):
            swing(arm, act, {"upperarm_l": c["arm_in"], "upperarm_r": -c["arm_in"]})
        if c.get("leg_out"):
            swing(arm, act, {"thigh_l": -c["leg_out"], "thigh_r": c["leg_out"]})
        dz = ground(arm, act, n, loop)
        if gait and gait["sway"]:
            pelvis_sway(arm, act, n, gait["sway"], gait["roll"])
        print("CLIP", name, "frames", n, "ground shift", round(dz, 3))
        if name in ("walk", "jog", "run"):
            foot = stance_speed(arm, act, n) if gait else planted_speed(arm, act, n)
            print("CLIP", name, "root speed", round(sp, 3), "planted-foot speed", round(foot, 3))
            sp = foot or sp
            if gait:
                sp *= gait["slide"]
                if gait.get("speed_ratio") and gait["speed_ratio"][0] in speeds:
                    sp = speeds[gait["speed_ratio"][0]] * gait["speed_ratio"][1]
        speeds[name] = round(sp, 3)
        bpy.data.objects.remove(src, do_unlink=True)
    for act in list(bpy.data.actions):
        if act.name not in clips:
            bpy.data.actions.remove(act)
    for act in bpy.data.actions:
        act.use_fake_user = True
    arm.animation_data.action = bpy.data.actions["idle"]
    print("CLIPS meshy", speeds)
    return speeds


if __name__ == "__main__":
    if "--make-lib" in sys.argv:
        make_lib()
