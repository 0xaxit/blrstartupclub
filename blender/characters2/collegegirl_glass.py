"""collegegirl: right-arm drink-holding pose + a wine glass in the right hand.

Called from collegegirl_build.py after build2.build_clips:

  hold_pose(arm)   re-keys upperarm_r / lowerarm_r / hand_r in every clip so the
                   forearm comes forward at waist height with the palm facing
                   in (the hand is fixed relative to the chest, so the glass
                   stays upright; a little of the mocap swing is kept on the
                   upper arm and forearm so the arm is not frozen)
  wine_glass(arm, height)
                   lathed red-wine glass (clear bowl, stem, foot) with a little
                   red wine, built upright in world space at the posed idle
                   hand and mapped back into the rest pose, rigid on hand_r.

Materials: glass is alpha-blended (opacity < 1 survives the game's toon
conversion; transmission is kept for Cycles), wine is a dark red with a
little transparency. Env overrides for tuning: CG_UP, CG_FORE, CG_HAND
("x,y,z" chest-frame directions), CG_GRIP ("along,palm,up" metres).
"""

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

import common
import props

SEGS = 16


def _vec(env, default):
    v = os.environ.get(env)
    return Vector([float(x) for x in v.split(",")]) if v else Vector(default)


# rest/armature frame: character faces -Y, her right side is -X, up is +Z
D_UP = _vec("CG_UP", (-0.08, -0.22, -1.0)).normalized()  # upper arm hangs, a little forward
D_FORE = _vec("CG_FORE", (0.3, -1.0, 0.55)).normalized()  # forearm forward, rising a little, inward
D_HAND = _vec("CG_HAND", (0.22, -1.0, 0.3)).normalized()  # hand continues the forearm
GRIP = _vec("CG_GRIP", (0.075, 0.024, 0.0))  # along the hand, toward the palm, up
KEEP = {"upperarm_r": 0.12, "lowerarm_r": 0.1, "hand_r": 0.0}  # share of the mocap motion kept


def _fcurves(act):
    if hasattr(act, "fcurves") and len(act.fcurves):
        return list(act.fcurves)
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def _frames(act, bone):
    path = f'pose.bones["{bone}"].rotation_quaternion'
    for c in _fcurves(act):
        if c.data_path == path:
            return sorted({int(round(k.co[0])) for k in c.keyframe_points})
    return []


def _palm_rest(arm):
    """Rest palm normal of the right hand: toward the thigh, orthogonal to the hand (as meshfix.curl_hands)."""
    hand = arm.data.bones["hand_r"]
    wrist = hand.head_local
    d = (hand.tail_local - hand.head_local).normalized()
    thigh = arm.data.bones["thigh_r"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    return (toward - d * toward.dot(d)).normalized()


def _frame(y, p):
    y = y.normalized()
    p = (p - y * p.dot(y)).normalized()
    return Matrix((y, p, y.cross(p))).transposed()  # columns y, p, y x p


def _targets(arm):
    """Rest-space target rotations (3x3, armature space) for the three bones."""
    out = {}
    for name, d in (("upperarm_r", D_UP), ("lowerarm_r", D_FORE)):
        rb = arm.data.bones[name].matrix_local.to_3x3()
        y = rb.col[1].normalized()
        out[name] = y.rotation_difference(d).to_matrix() @ rb
    rb = arm.data.bones["hand_r"].matrix_local.to_3x3()
    y_rest = rb.col[1].normalized()
    p_rest = _palm_rest(arm)
    # palm faces in toward the body midline (+X), fingers forward and curled round the stem
    p_tgt = Vector((1.0, 0.15, 0.0))
    rot = _frame(D_HAND, p_tgt) @ _frame(y_rest, p_rest).transposed()
    out["hand_r"] = rot @ rb
    return out


def hold_pose(arm):
    tg = _targets(arm)
    chest_rest = arm.data.bones["spine_03"].matrix_local
    sc = bpy.context.scene
    keep_action = arm.animation_data.action
    for act in list(bpy.data.actions):
        frames = _frames(act, "upperarm_r")
        if not frames:
            continue
        arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and act.slots and arm.animation_data.action_slot is None:
            arm.animation_data.action_slot = act.slots[0]
        for f in frames:
            sc.frame_set(f)
            chest = arm.pose.bones["spine_03"].matrix @ chest_rest.inverted()
            rot_c = chest.to_3x3().normalized()
            for name in ("upperarm_r", "lowerarm_r", "hand_r"):
                pb = arm.pose.bones[name]
                pb.rotation_mode = "QUATERNION"
                q_orig = pb.rotation_quaternion.copy()
                m = (rot_c @ tg[name]).to_4x4()
                m.translation = pb.matrix.translation
                pb.matrix = m
                bpy.context.view_layer.update()
                q_new = pb.rotation_quaternion.copy()
                if q_new.dot(q_orig) < 0:
                    q_new.negate()
                q = q_new.slerp(q_orig, KEEP[name]) if KEEP[name] else q_new
                pb.rotation_quaternion = q
                bpy.context.view_layer.update()
                pb.keyframe_insert("rotation_quaternion", frame=f, group=name)
        print("HOLD", act.name, "frames", len(frames))
    arm.animation_data.action = keep_action
    sc.frame_set(1)


# --------------------------------------------------------------------------- glass

# (radius, z) in metres, foot at z=0, measured off a standard 350 ml red-wine glass
OUTER = [(0.0, 0.0), (0.034, 0.0), (0.0355, 0.002), (0.033, 0.0045), (0.009, 0.007), (0.0036, 0.013),
         (0.0031, 0.04), (0.0034, 0.07), (0.0055, 0.082), (0.012, 0.09), (0.024, 0.101), (0.035, 0.117),
         (0.0415, 0.14), (0.0415, 0.162), (0.038, 0.183), (0.0335, 0.2)]
INNER = [(0.032, 0.2), (0.0365, 0.183), (0.0398, 0.162), (0.0398, 0.14), (0.0335, 0.118),
         (0.0225, 0.1025), (0.011, 0.0925), (0.004, 0.087), (0.0, 0.086)]
WINE_TOP = 0.126
STEM_GRIP_Z = 0.045


def _inner_r(z):
    pts = sorted(INNER, key=lambda p: p[1])
    for (r0, z0), (r1, z1) in zip(pts, pts[1:]):
        if z0 <= z <= z1:
            return r0 + (r1 - r0) * (z - z0) / max(z1 - z0, 1e-6)
    return pts[-1][0]


def _lathe(profile, closed_axis=True):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / SEGS), r * math.sin(2 * math.pi * k / SEGS), z))
                          for k in range(SEGS)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for k in range(SEGS):
                bm.faces.new((a[0], b[k], b[(k + 1) % SEGS]))
        elif len(b) == 1:
            for k in range(SEGS):
                bm.faces.new((a[k], b[0], a[(k + 1) % SEGS]))
        else:
            for k in range(SEGS):
                bm.faces.new((a[k], b[k], b[(k + 1) % SEGS], a[(k + 1) % SEGS]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def _glass_mat():
    m = bpy.data.materials.new("collegegirl_wine_cup")  # no "glass": the toon pass repaints dark *glass* materials
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.42, 0.5, 0.56, 1)  # toon lift turned 0.9 white into a paper cup (r1 in-game)
    b.inputs["Roughness"].default_value = 0.04
    b.inputs["IOR"].default_value = 1.45
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Alpha"].default_value = 0.14
    b.inputs["Specular IOR Level"].default_value = 0.6
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    return m


def _wine_mat():
    m = bpy.data.materials.new("red_wine")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.26, 0.004, 0.02, 1)
    b.inputs["Roughness"].default_value = 0.08
    b.inputs["IOR"].default_value = 1.34
    b.inputs["Transmission Weight"].default_value = 0.35
    b.inputs["Alpha"].default_value = 0.9
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    return m


def wine_glass(arm, height):
    # r4 critic: glass looked huge in her hand; scale with her height and a touch smaller
    s = height / 1.75 * float(os.environ.get("CG_GLASS_SCALE", 0.88))
    act = bpy.data.actions.get("idle")
    if act is not None:
        arm.animation_data.action = act
        fr = _frames(act, "hand_r")
        bpy.context.scene.frame_set(fr[len(fr) // 2] if fr else 1)
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    ph = arm.pose.bones["hand_r"].matrix  # armature space, posed
    rh = arm.data.bones["hand_r"].matrix_local
    wrist = ph.translation
    d = ph.to_3x3().col[1].normalized()
    palm = (ph.to_3x3() @ (rh.to_3x3().inverted() @ _palm_rest(arm))).normalized()
    grip = wrist + d * GRIP.x * s + palm * GRIP.y * s + Vector((0, 0, GRIP.z))
    base = grip - Vector((0, 0, STEM_GRIP_Z * s))
    # posed armature space -> rest armature space, rigid on the hand
    to_rest = rh @ ph.inverted()
    place = mw @ to_rest @ Matrix.Translation(base) @ Matrix.Scale(s, 4)
    objs = []
    bm = _lathe(OUTER + INNER)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    g = props.mesh_obj(bm, "wine_glass", _glass_mat(), sharp_deg=50)
    objs.append(g)
    # wine: fills the bowl bottom up to WINE_TOP, a hair inside the inner wall
    zs = [0.0875, 0.092, 0.1, 0.108, 0.117, WINE_TOP]
    prof = [(0.0, 0.0872)] + [(max(_inner_r(z) - 0.0012, 0.001), z) for z in zs[1:]] + [(0.0, WINE_TOP)]
    bm = _lathe(prof)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    w = props.mesh_obj(bm, "red_wine", _wine_mat(), sharp_deg=60)
    objs.append(w)
    for o in objs:
        props.rigid(o, arm, {"hand_r": 1.0})
    print("PROP wine_glass grip", tuple(round(c, 3) for c in (mw @ grip)), "tris",
          sum(common.tri_count(o) for o in objs))
    return objs
