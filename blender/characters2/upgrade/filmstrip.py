"""Side-view filmstrips of every clip (ground line visible) for gait / grounding checks.

    ~/opt/blender -b <id>.blend --python filmstrip.py -- --out dir [--frames 8] [--yaw 90] [--samples 16]
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common  # noqa: E402
from PIL import Image  # noqa: E402


def main():
    a = common.args({"out": "strips", "frames": "8", "yaw": "90", "samples": "16", "clips": ""})
    os.makedirs(a["out"], exist_ok=True)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT") or o.name == "Ground"]:
        bpy.data.objects.remove(o, do_unlink=True)
    h = float(arm.get("height", 1.72))
    common.studio(int(a["samples"]), 360, 520)
    me = bpy.data.meshes.new("Ground")
    s = 4
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    g = common.link(bpy.data.objects.new("Ground", me))
    g.data.materials.append(common.plain_material("grid", color=(0.35, 0.36, 0.4, 1)))
    yaw = math.radians(float(a["yaw"]))
    d = Vector((math.sin(yaw), -math.cos(yaw), 0))
    cam = common.camera("Cam", Vector((0, 0, h * 0.5)) + d * 4.2 + Vector((0, 0, 0.1)), (0, 0, h * 0.5), 50)
    names = a["clips"].split(",") if a["clips"] else [x.name for x in bpy.data.actions]
    rows = []
    for name in names:
        act = bpy.data.actions[name]
        arm.animation_data.action = act
        f0, f1 = act.frame_range
        n = int(a["frames"])
        ims = []
        for i in range(n):
            f = int(round(f0 + (f1 - f0) * i / n))
            bpy.context.scene.frame_set(f)
            p = os.path.join(a["out"], f"{name}_{i}.png")
            common.render(p, cam)
            ims.append(Image.open(p).convert("RGB"))
        row = Image.new("RGB", (sum(i.width for i in ims), ims[0].height))
        x = 0
        for im in ims:
            row.paste(im, (x, 0))
            x += im.width
        rows.append(row)
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet = sheet.resize((sheet.width // 2, sheet.height // 2))
    sheet.save(os.path.join(a["out"], "strips.png"))
    print("STRIPS", os.path.join(a["out"], "strips.png"))


if __name__ == "__main__":
    main()
