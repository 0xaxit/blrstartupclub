"""Cycles stills of a built character (+ the select-screen portrait webp).

Called from build2.py, or standalone on the saved .blend:

    $BLENDER_BIN -b work/techie.blend --python shots.py -- --id techie \
        --work $BLR_CHARS2_DIR/techie --out $BLR_CHARS2_DIR/out --render all [--frame 12]

Views: full (3/4 front), close (upper body), back, face, portrait
(192 px webp for character-select.tsx). --render preview = full + face.
"""

import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blr_paths  # noqa: E402
import common  # noqa: E402
from PIL import Image  # noqa: E402


def ground():
    me = bpy.data.meshes.new("Ground")
    s = 6
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    g = common.link(bpy.data.objects.new("Ground", me))
    g.is_shadow_catcher = True
    return g


def do_renders(arm, cid, work, out, mode, samples, height, frame=12):
    sc = bpy.context.scene
    sc.frame_set(frame)
    common.studio(samples, 900, 1200, bg=(0.74, 0.74, 0.76))
    ground()
    rdir = os.path.join(work, "renders")
    os.makedirs(rdir, exist_ok=True)
    head = arm.matrix_world @ arm.pose.bones["head"].head
    shots = []
    full = common.camera("CamFull", (1.05, -3.3, height * 0.58), (0, 0, height * 0.5), 55)
    shots.append(("full", full, 900, 1200))
    face = common.camera("CamFace", (head.x + 0.1, head.y - 0.75, head.z + 0.08), (head.x, head.y, head.z + 0.06), 70)
    shots.append(("face", face, 800, 800))
    if mode == "all":
        close = common.camera("CamClose", (head.x + 0.35, head.y - 1.25, head.z - 0.05),
                              (head.x, head.y, head.z - 0.2), 55)
        shots.append(("close", close, 900, 1000))
        back = common.camera("CamBack", (-1.2, 3.3, height * 0.6), (0, 0, height * 0.5), 55)
        shots.append(("back", back, 900, 1200))
        backc = common.camera("CamBackClose", (-0.45, 1.6, head.z - 0.25), (0.02, 0, head.z - 0.42), 50)
        shots.append(("backclose", backc, 900, 1000))
        port = common.camera("CamPortrait", (head.x + 0.32, head.y - 0.95, head.z + 0.08),
                             (head.x, head.y, head.z + 0.02), 85)
        shots.append(("portrait", port, 512, 512))
    for name, cam, w, h in shots:
        sc.render.resolution_x = w
        sc.render.resolution_y = h
        p = os.path.join(rdir, f"{cid}_{name}.png")
        common.render(p, cam)
        if name == "portrait":
            Image.open(p).convert("RGB").resize((192, 192), Image.LANCZOS).save(
                os.path.join(out, f"{cid}.webp"), quality=86)
    print("RENDERS", rdir)


def main():
    a = common.args({"id": "techie", "work": "", "out": str(blr_paths.CHARS2_DIR / "out"), "render": "all",
                     "samples": "96", "frame": "12"})
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT") or o.name == "Ground"]:
        bpy.data.objects.remove(o, do_unlink=True)
    height = float(arm.get("height", 1.72))
    do_renders(arm, a["id"], a["work"], a["out"], a["render"], int(a["samples"]), height, int(a["frame"]))


if __name__ == "__main__":
    main()
