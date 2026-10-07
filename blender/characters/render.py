"""Cycles stills of a built character (.blend from build.py). Run under the GPU lock:

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b ~/indiranagar/chars/work/<id>/<id>.blend \
        --python ~/indiranagar/blender/characters/render.py -- --id <id> [--render all] [--frame 12] [--clip idle]
"""

import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402


def main():
    args = build.parse_args()
    argv = sys.argv[sys.argv.index("--") + 1:]
    frame = int(argv[argv.index("--frame") + 1]) if "--frame" in argv else 12
    clip = argv[argv.index("--clip") + 1] if "--clip" in argv else "idle"
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    arm.animation_data.action = bpy.data.actions[clip]
    height = arm.get("height", 1.75)
    bpy.context.scene.frame_set(frame)
    build.do_renders(arm, args["id"], args, height, frame=frame)


main()
