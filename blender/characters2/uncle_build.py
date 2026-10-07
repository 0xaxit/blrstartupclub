"""build2.py for the uncle, plus his character-specific passes (uncle_props.py).

    ~/opt/blender -b --python uncle_build.py -- <build2.py args>

Hooks (shared scripts stay untouched):
  after curl_hands -> skirt_weights (mundu deforms as one wrapped tube)
  after build_clips -> hold_pose (right arm carries the coffee in every clip)
                       + tumbler_davara (steel tumbler in its davara, rigid on hand_r)
"""

import os
import sys

# his belly and loose shirt: the shared 6 degree arm-in swing pushed the
# forearms into the shirt (r0 renders); swing them slightly out instead
os.environ.setdefault("ARM_IN_DEG", "-4")  # r2: free hand sank into the waist roll; -7 flung it out

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import math  # noqa: E402

import bpy  # noqa: E402
from mathutils import Matrix  # noqa: E402

import build2  # noqa: E402
import chars  # noqa: E402
import common  # noqa: E402
import hair2  # noqa: E402
import meshfix  # noqa: E402
import uncle_props  # noqa: E402

_curl = meshfix.curl_hands
_clips = build2.build_clips
CTX = {}


def curl_then_skirt(ctx, deg):
    CTX.update(ctx)
    _curl(ctx, deg)
    if ctx["spec"].get("skirt", True):
        uncle_props.skirt_weights(ctx, **ctx["spec"].get("skirt_args", {}))


def clips_then_hold(arm):
    speeds = _clips(arm)
    # the --upgrade Meshy clips get their skirt gait in upgrade/clips.py (SKIRT_GAIT)
    uncle_props.hold_pose(arm, legs=not build2.UPGRADE)
    uncle_props.tumbler_davara(CTX, CTX["spec"].get("tumbler_scale", 1.0))
    # stride shortened by uncle_props.LEG_AMP: scale the ground speed the loader
    # matches playback to, so the feet do not slide
    for clip, k in ({} if build2.UPGRADE else uncle_props.STRIDE_SCALE).items():
        if clip in speeds:
            speeds[clip] = round(speeds[clip] * k, 3)
    return speeds


_orient = common.orient_upright


def orient_flipped(objs):
    """The shoe-vs-shin facing test is a coin toss under an ankle-length mundu
    (the sandals barely show). After it runs, check the Meshy rig's
    `headfront` bone, which sits in front of the face, and turn 180 degrees
    if it points to +Y."""
    _orient(objs)
    arm = next((o for o in objs if o.type == "ARMATURE"), None)
    if arm is None:
        return
    bones = {b.name.lower(): b for b in arm.data.bones}
    hf, hd = bones.get("headfront"), bones.get("head")
    if hf is None or hd is None:
        print("ORIENT uncle: no headfront bone, left as is")
        return
    mw = arm.matrix_world
    dy = (mw @ hf.head_local).y - (mw @ hd.head_local).y
    if dy > 0:
        rot = Matrix.Rotation(math.pi, 4, "Z")
        for r in [o for o in objs if o.parent is None]:
            r.matrix_world = rot @ r.matrix_world
        bpy.context.view_layer.update()
    print("ORIENT uncle headfront dy", round(dy, 3), "flipped" if dy > 0 else "ok")


if chars.SPECS["uncle"].get("flip_facing"):
    common.orient_upright = orient_flipped
if chars.SPECS["uncle"].get("hair_style_extra"):
    import hair  # noqa: E402  (characters/hair.py, on sys.path via build2)

    hair.STYLES["combed"] = {**hair.STYLES["combed"], **chars.SPECS["uncle"]["hair_style_extra"]}
if chars.SPECS["uncle"].get("grey_hair"):
    hair2.hair_shell = uncle_props.grey_hair_shell
meshfix.curl_hands = curl_then_skirt

import texture  # noqa: E402

_texture = texture.process


def texture_then_pad(ctx, size):
    _texture(ctx, size)
    if ctx["spec"].get("gingham"):
        uncle_props.gingham(ctx, **ctx["spec"]["gingham"])
    if ctx["spec"].get("hem_border"):
        uncle_props.hem_border(ctx, **ctx["spec"]["hem_border"])
    uncle_props.pad_albedo(ctx)


texture.process = texture_then_pad
build2.build_clips = clips_then_hold

if __name__ == "__main__":
    build2.main()
