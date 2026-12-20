"""Rigged AI mesh -> playable web GLB for the Indiranagar game.

    $BLENDER_BIN -b --python build2.py -- --id techie --rigged raw/rigged.glb \
        [--work $BLR_CHARS2_DIR/techie] [--out $BLR_CHARS2_DIR/out] \
        [--height 1.74] [--tris 28000] [--tex 2048] [--render none|preview|all] [--samples 96]

Input is a Meshy-rigged GLB (see PIPELINE.md). Steps:
 1. import, orient (face -Y), scale to --height, feet on z=0
 2. rename the provider skeleton to the game's `game_engine` bone names (RIG_MAP)
 3. decimate the skinned body to the tri budget (props included)
 4. texture pass (texture.py): warm the skin, sharpen, stamp official logos
 5. props from the character's spec in chars.py (AirPods, sling bag, ...)
 6. retarget the shared CMU clips idle/walk/run/jump with characters/retarget.py
 7. export Draco GLB with WebP textures + `clip_speeds`/`height` extras
 8. optional Cycles renders (full/close/back/face/portrait + <id>.webp)
"""

import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "characters"))

import chars  # noqa: E402
import common  # noqa: E402
import hair2  # noqa: E402
import meshfix  # noqa: E402
import props  # noqa: E402
import retarget as rt  # noqa: E402
import texture  # noqa: E402
import blr_paths  # noqa: E402

BVH_DIR = str(blr_paths.CHARS_DIR / "dl" / "bvh")
# opt-in shared upgrades (Meshy mocap, finger bones, face/skin/shoe passes): upgrade/hook.py, UPGRADE.md
UPGRADE = "--upgrade" in sys.argv
_UP_CTX = {}

# game_engine name -> candidate names in provider rigs (lower-case, prefixes stripped)
RIG_MAP = {
    "pelvis": ["hips", "pelvis", "hip"],
    "spine_01": ["spine", "spine0", "spine_01"],
    "spine_02": ["spine01", "spine1", "spine_02"],
    "spine_03": ["spine02", "spine2", "chest", "spine_03"],
    "neck_01": ["neck", "neck1", "neck_01"],
    "head": ["head"],
    "clavicle_l": ["leftshoulder", "l_clavicle", "clavicle_l"],
    "upperarm_l": ["leftarm", "leftupperarm", "upperarm_l"],
    "lowerarm_l": ["leftforearm", "leftlowerarm", "lowerarm_l"],
    "hand_l": ["lefthand", "hand_l"],
    "clavicle_r": ["rightshoulder", "r_clavicle", "clavicle_r"],
    "upperarm_r": ["rightarm", "rightupperarm", "upperarm_r"],
    "lowerarm_r": ["rightforearm", "rightlowerarm", "lowerarm_r"],
    "hand_r": ["righthand", "hand_r"],
    "thigh_l": ["leftupleg", "leftthigh", "thigh_l"],
    "calf_l": ["leftleg", "leftshin", "calf_l"],
    "foot_l": ["leftfoot", "foot_l"],
    "ball_l": ["lefttoebase", "lefttoe", "ball_l"],
    "thigh_r": ["rightupleg", "rightthigh", "thigh_r"],
    "calf_r": ["rightleg", "rightshin", "calf_r"],
    "foot_r": ["rightfoot", "foot_r"],
    "ball_r": ["righttoebase", "righttoe", "ball_r"],
}

CLIPS = {
    "idle": dict(file="82_08.bvh", t0=0.0, t1=5.0, lo=2.5, hi=4.5,
                 damp={"spine_01": 0.35, "spine_02": 0.35, "spine_03": 0.35, "neck_01": 0.25, "head": 0.25}),
    # lowerarm damp: the elbow flex swung the forearm up like an offered palm (r3).
    # amp: arm swing scaled about its mean pose (the swing flung the arm forward, r5);
    # damping upperarm toward its parent instead lifts the arms back to the A-pose.
    "walk": dict(file=os.environ.get("WALK_BVH", "02_01.bvh"), lo=0.9, hi=1.4, damp={"lowerarm_l": 0.4, "lowerarm_r": 0.4},
                 amp={"upperarm_l": 0.65, "upperarm_r": 0.65}),
    "run": dict(file="16_35.bvh", lo=0.5, hi=0.9),
    "jump": dict(file="16_01.bvh", t0=0.76, t1=1.84, loop=False),
}


# degrees the upper arms are swung toward the body after retargeting
ARM_IN_DEG = float(os.environ.get("ARM_IN_DEG", 6))
# degrees the thighs are swung outward (the CMU walk crosses the feet on this rig)
LEG_OUT_DEG = float(os.environ.get("LEG_OUT_DEG", 5.0))
# forearm pronation (deg, left; right mirrored) added to every clip; see twist_bones
FOREARM_TWIST = 25.0


def _key(name):
    n = name.lower()
    for pre in ("mixamorig:", "mixamorig_", "armature_", "def-", "bip01_", "bip01 "):
        if n.startswith(pre):
            n = n[len(pre):]
    return n.replace(" ", "").replace("-", "").replace(".", "")


SPINE = ("spine_01", "spine_02", "spine_03")


def _spine_chain(arm, pelvis, neck):
    """Bones strictly between pelvis and neck, bottom-up (hierarchy, not names:
    Meshy names them Spine02 -> Spine01 -> Spine from the hips up)."""
    chain = []
    b = arm.data.bones[neck].parent
    while b is not None and b.name != pelvis:
        chain.append(b.name)
        b = b.parent
    return list(reversed(chain))


def rename_bones(arm):
    by_key = {_key(b.name): b.name for b in arm.data.bones}
    done = {}
    for tgt in ("pelvis", "neck_01"):
        for c in RIG_MAP[tgt]:
            if c in by_key:
                done[tgt] = by_key[c]
                break
    if "pelvis" in done and "neck_01" in done:
        chain = _spine_chain(arm, done["pelvis"], done["neck_01"])
        if len(chain) >= 3:
            pick = [chain[0], chain[len(chain) // 2], chain[-1]]
        elif len(chain) == 2:
            pick = [chain[0], None, chain[1]]
        else:
            pick = [None, None, chain[0]] if chain else [None, None, None]
        for tgt, src in zip(SPINE, pick):
            if src:
                done[tgt] = src
    for tgt, cands in RIG_MAP.items():
        if tgt in done or tgt in SPINE:
            continue
        for c in cands:
            if c in by_key and by_key[c] not in done.values():
                done[tgt] = by_key[c]
                break
    for tgt, src in done.items():
        arm.data.bones[src].name = tgt
    missing = [k for k in RIG_MAP if k not in done]
    print("RIG renamed", len(done), "missing", missing, "all", [b.name for b in arm.data.bones])
    return missing


def normalise(arm, meshes, height):
    """Face -Y, feet at z=0, centred, scaled to `height`; bake object transforms."""
    common.orient_upright([arm] + meshes)
    bpy.ops.object.select_all(action="DESELECT")
    for o in [arm] + meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = common.bounds(meshes)
    s = height / (hi.z - lo.z)
    arm.location = Vector((-(lo.x + hi.x) / 2 * s, -(lo.y + hi.y) / 2 * s, -lo.z * s))
    arm.scale = (s, s, s)
    bpy.context.view_layer.update()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in meshes:
        if o.parent is not arm:
            mw = o.matrix_world.copy()
            o.parent = arm
            o.matrix_world = mw
    lo, hi = common.bounds(meshes)
    print("NORM bounds", tuple(round(x, 3) for x in lo), tuple(round(x, 3) for x in hi))


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    if arm.animation_data:
        arm.animation_data.action = None
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.view_layer.update()


def decimate_skinned(obj, target):
    if UPGRADE:
        __import__("upgrade.hook").hook.pre_decimate(obj, target)
    tris = common.tri_count(obj)
    if tris <= target:
        return
    mod = obj.modifiers.new("Dec", "DECIMATE")
    mod.ratio = target / tris
    mod.use_collapse_triangulate = True
    mod.use_symmetry = False
    with bpy.context.temp_override(object=obj, active_object=obj):
        while obj.modifiers[0].name != "Dec":
            bpy.ops.object.modifier_move_up(modifier="Dec")
        bpy.ops.object.modifier_apply(modifier="Dec")


def build_clips(arm):
    if UPGRADE:
        from upgrade import hook
        return hook.clips(_UP_CTX, _cmu_clips)
    return _cmu_clips(arm)


def _cmu_clips(arm):
    # the rig has no finger bones: skip the finger-curl pass, keep everything else
    if "thumb_01_l" not in arm.data.bones:
        rt._curl_axes = lambda tgt: {}
    rt.BONE_MAP = {k: v for k, v in rt.BONE_MAP.items() if k in arm.data.bones}
    rt.LOCKED = {k: v for k, v in rt.LOCKED.items() if k in arm.data.bones}
    speeds = {}
    for name, c in CLIPS.items():
        path = os.path.join(BVH_DIR, c["file"])
        frames, fps = rt.bvh_info(path)
        src = rt.import_bvh(path)
        f0 = 1 + int(c.get("t0", 0) * fps)
        f1 = min(frames, 1 + int(c.get("t1", 1e9) * fps))
        smp = rt.sample_source(src, f0, f1, fps)
        if c.get("loop", True):
            _d, a, b = rt.find_loop(smp, int(c["lo"] * rt.FPS), int(c["hi"] * rt.FPS))
            smp = smp[a:b + 1]
            _act, sp = rt.retarget_clip(src, arm, smp, name, damp=c.get("damp"),
                                        facing="pelvis" if name == "idle" else "auto")
        else:
            _act, sp = rt.retarget_clip(src, arm, smp, name, loop=False, clamp_rise=True, damp=c.get("damp"))
        speeds[name] = round(sp, 3)
        if c.get("amp"):
            scale_amplitude(arm, bpy.data.actions[name], c["amp"])
        bpy.data.objects.remove(src, do_unlink=True)
    for act in list(bpy.data.actions):
        if act.name not in CLIPS:
            bpy.data.actions.remove(act)
    for act in bpy.data.actions:
        act.use_fake_user = True
    swing_bones(arm, {"upperarm_l": ARM_IN_DEG, "upperarm_r": -ARM_IN_DEG,
                      "thigh_l": -LEG_OUT_DEG, "thigh_r": LEG_OUT_DEG})
    tw = float(os.environ.get("FOREARM_TWIST", FOREARM_TWIST))
    twist_bones(arm, {"lowerarm_l": tw * 0.6, "hand_l": tw * 0.4, "lowerarm_r": -tw * 0.6, "hand_r": -tw * 0.4})
    arm.animation_data.action = bpy.data.actions["idle"]
    return speeds


def swing_bones(arm, swings):
    """Pre-multiply a world-space swing (about world Y at the joint) onto every
    key of each bone: {bone: degrees}. Positive lowers a +X-side limb toward
    the body. Used to bring the mocap arms in to the torso (r1/r2 critic: arms
    held out on the bulky hoodie) and to widen the catwalk leg crossing."""
    from mathutils import Quaternion
    for name, deg in swings.items():
        if not deg or name not in arm.data.bones:
            continue
        rest = (arm.matrix_world @ arm.data.bones[name].matrix_local).to_quaternion()
        q_local = rest.inverted() @ Quaternion((0, 1, 0), math.radians(deg)) @ rest
        path = f'pose.bones["{name}"].rotation_quaternion'
        for act in bpy.data.actions:
            curves = sorted((c for c in _fcurves(act) if c.data_path == path), key=lambda c: c.array_index)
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


def scale_amplitude(arm, action, amps):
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
            q2 = mean.slerp(q, k)
            for kp, v in zip(pts, q2):
                kp.co[1] = v
                kp.handle_left[1] = v
                kp.handle_right[1] = v
        for c in curves:
            c.update()


def twist_bones(arm, twists):
    """Post-multiply a twist about each bone's own axis onto every key:
    {bone: degrees}. Fixes a rest-pose roll mismatch between the generated
    mesh (palms forward) and the mocap T-pose (palms down), which read as
    palms held out / broken wrists (r2)."""
    from mathutils import Quaternion
    for name, deg in twists.items():
        if not deg or name not in arm.data.bones:
            continue
        tw = Quaternion((0, 1, 0), math.radians(deg))
        path = f'pose.bones["{name}"].rotation_quaternion'
        for act in bpy.data.actions:
            curves = sorted((c for c in _fcurves(act) if c.data_path == path), key=lambda c: c.array_index)
            if len(curves) != 4:
                continue
            for pts in zip(*(c.keyframe_points for c in curves)):
                q2 = Quaternion([k.co[1] for k in pts]) @ tw
                for k, v in zip(pts, q2):
                    k.co[1] = v
                    k.handle_left[1] = v
                    k.handle_right[1] = v
            for c in curves:
                c.update()


def _fcurves(act):
    """Action fcurves across Blender's layered (5.x) and legacy layouts."""
    if hasattr(act, "fcurves") and len(act.fcurves):
        return list(act.fcurves)
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def check_bone_order(arm):
    seen = set()
    for b in arm.data.bones:
        if b.parent and b.parent.name not in seen:
            raise RuntimeError(f"bone order: {b.name} before parent {b.parent.name}")
        seen.add(b.name)


def export_glb(arm, path):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    for o in arm.children:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_skins=True,
        export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_image_format="WEBP", export_image_quality=86,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
        export_def_bones=True, export_yup=True, export_apply=False, export_materials="EXPORT",
        export_morph=False, export_extras=True, export_optimize_animation_size=True,
        **(__import__("upgrade.hook").hook.export_options() if UPGRADE else {}))


def main():
    a = common.args({"id": "techie", "rigged": "", "work": "", "out": str(blr_paths.CHARS2_DIR / "out"),
                     "height": "", "tris": "28000", "tex": "2048", "render": "preview", "samples": "96"})
    cid = a["id"]
    spec = chars.SPECS[cid]
    work = a["work"] or str(blr_paths.CHARS2_DIR / cid)
    os.makedirs(work, exist_ok=True)
    os.makedirs(a["out"], exist_ok=True)
    height = float(a["height"] or spec.get("height", 1.72))
    common.clear_scene()
    objs = common.import_glb(a["rigged"])
    arm = next(o for o in objs if o.type == "ARMATURE")
    meshes = [o for o in objs if o.type == "MESH"]
    for o in [o for o in objs if o.type not in ("ARMATURE", "MESH")]:
        # glTF importer wraps things in empties; keep the world pose then drop them
        for ch in list(o.children):
            mw = ch.matrix_world.copy()
            ch.parent = None
            ch.matrix_world = mw
        bpy.data.objects.remove(o, do_unlink=True)
    for o in [m for m in meshes if not any(md.type == "ARMATURE" for md in m.modifiers)]:
        print("DROP unskinned mesh", o.name)
        bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    reset_pose(arm)
    normalise(arm, meshes, height)
    missing = rename_bones(arm)
    if any(m in missing for m in ("pelvis", "head", "thigh_l", "thigh_r", "foot_l", "foot_r", "upperarm_l",
                                  "upperarm_r", "lowerarm_l", "lowerarm_r")):
        raise RuntimeError(f"rig is missing core bones: {missing}")
    check_bone_order(arm)
    if len(meshes) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
    body = next(o for o in arm.children if o.type == "MESH")
    body.name = f"{cid}_body"
    for m in list(body.modifiers):
        if m.type == "ARMATURE":
            m.object = arm
    # prep.py leaves the generator's ORM next to the rigged GLB (same UV layout)
    orm = os.path.join(os.path.dirname(os.path.abspath(a["rigged"])), "orm.png")
    ctx = {"id": cid, "arm": arm, "body": body, "work": work, "spec": spec, "height": height, "orm": orm}
    _UP_CTX.update(ctx)
    # budget: props are small and fixed; the body gets the rest
    prop_budget = spec.get("prop_tris", 2500)
    decimate_skinned(body, int(a["tris"]) - prop_budget)
    body.data.shade_smooth()
    if UPGRADE:
        __import__("upgrade.hook").hook.post_decimate(ctx)  # hi-poly normal bake, rest pose
    if spec.get("head_scale"):
        meshfix.scale_head(ctx, spec["head_scale"])
    if spec.get("hand_curl"):
        meshfix.curl_hands(ctx, __import__("upgrade.hook").hook.curl_deg(spec["hand_curl"]) if UPGRADE else spec["hand_curl"])
    texture.process(ctx, int(a["tex"]))
    if UPGRADE:
        __import__("upgrade.hook").hook.post_texture(ctx)
    if spec.get("hair_cards"):
        hair2.add_cards(ctx, spec["hair_cards"])
    for fn in spec.get("props", []):
        getattr(props, fn)(ctx)
    meshes = [o for o in arm.children if o.type == "MESH"]
    tris = sum(common.tri_count(o) for o in meshes)
    print("TRIS", tris, {o.name: common.tri_count(o) for o in meshes})
    speeds = build_clips(arm)
    print("SPEEDS", speeds)
    arm.name = f"{cid}_rig"
    arm["character_id"] = cid
    arm["clip_speeds"] = json.dumps(speeds)
    arm["height"] = round(height, 3)
    info = {"id": cid, "tris": tris, "height": height, "speeds": speeds}
    glb = os.path.join(a["out"], f"{cid}.glb")
    export_glb(arm, glb)
    info["glb_mb"] = round(os.path.getsize(glb) / 1e6, 3)
    with open(os.path.join(work, "info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print("INFO", json.dumps(info))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(work, f"{cid}.blend"))
    if a["render"] != "none":
        import shots
        shots.do_renders(arm, cid, work, a["out"], a["render"], int(a["samples"]), height)


if __name__ == "__main__":
    main()
