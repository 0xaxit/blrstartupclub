"""Quick Cycles close-ups of a built character for upgrade work.

    ~/opt/blender -b <id>.blend --python closeup.py -- --out dir --parts hand_r,hand_l,face,foot_r,eye \
        [--action idle --frame 12] [--samples 64] [--size 700]

Each part is framed on its bone (or the head for face/eye) in the posed frame.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common  # noqa: E402

FRAMING = {
    # part: (bone, offset from the bone head toward the camera, lens, look offset)
    "hand_r": ("hand_r", Vector((-0.25, -0.35, 0.02)), 60, Vector((0, 0, -0.06))),
    "hand_l": ("hand_l", Vector((0.25, -0.35, 0.02)), 60, Vector((0, 0, -0.06))),
    "face": ("head", Vector((0.12, -0.62, 0.1)), 70, Vector((0, 0, 0.08))),
    "eye": ("head", Vector((0.05, -0.3, 0.12)), 85, Vector((-0.03, 0, 0.1))),
    "foot_r": ("foot_r", Vector((-0.35, -0.45, 0.15)), 60, Vector((0, -0.05, -0.05))),
    "hand_r_front": ("hand_r", Vector((0.0, -0.4, 0.0)), 60, Vector((0, 0, -0.07))),
    "hand_r_side": ("hand_r", Vector((-0.4, 0.0, 0.0)), 60, Vector((0, 0, -0.07))),
    "body_front": ("pelvis", Vector((0.0, -3.2, 0.0)), 50, Vector((0, 0, 0))),
    "body_back": ("pelvis", Vector((0.0, 3.2, 0.0)), 50, Vector((0, 0, 0))),
    "body_side": ("pelvis", Vector((3.2, 0.0, 0.0)), 50, Vector((0, 0, 0))),
    "hip_l": ("pelvis", Vector((0.45, -0.75, 0.2)), 50, Vector((0.12, 0, 0.12))),
    "feet": ("pelvis", Vector((0.5, -1.2, -0.55)), 55, Vector((0, 0, -0.9))),
}


def main():
    a = common.args({"out": "closeups", "parts": "hand_r,face,foot_r", "action": "idle", "frame": "12",
                     "samples": "64", "size": "700"})
    os.makedirs(a["out"], exist_ok=True)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT") or o.name == "Ground"]:
        bpy.data.objects.remove(o, do_unlink=True)
    if a["action"] in bpy.data.actions:
        arm.animation_data.action = bpy.data.actions[a["action"]]
    else:
        arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
    sc = bpy.context.scene
    sc.frame_set(int(a["frame"]))
    s = int(a["size"])
    common.studio(int(a["samples"]), s, s)
    for part in a["parts"].split(","):
        bone, off, lens, look = FRAMING[part]
        pb = arm.pose.bones[bone]
        p = arm.matrix_world @ pb.head
        cam = common.camera("Cam_" + part, p + off, p + look, lens)
        common.render(os.path.join(a["out"], f"{part}.png"), cam)


if __name__ == "__main__":
    main()
