"""Quick look at a raw image->3D GLB: stats plus a 4-view contact sheet.

    ~/opt/blender -b --python preview.py -- --glb in.glb --out sheet.png [--samples 32]

Prints tri count, bounds, materials and texture sizes, then renders front,
three-quarter, back and a face close-up with Cycles (GPU) under flat studio
light, and pastes them into one sheet. Used to pick between providers.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def main():
    a = common.args({"glb": "", "out": "sheet.png", "samples": "32", "size": "640"})
    common.clear_scene()
    objs = common.import_glb(a["glb"])
    common.orient_upright(objs)
    meshes = [o for o in objs if o.type == "MESH"]
    tris = sum(common.tri_count(o) for o in meshes)
    lo, hi = common.bounds(meshes)
    print("STATS tris", tris, "bounds", tuple(round(x, 3) for x in lo), tuple(round(x, 3) for x in hi))
    for m in bpy.data.materials:
        imgs = [n.image for n in (m.node_tree.nodes if m.node_tree else []) if n.type == "TEX_IMAGE" and n.image]
        print("MAT", m.name, [(i.name, tuple(i.size)) for i in imgs])
    print("ARMATURES", [(o.name, len(o.data.bones)) for o in objs if o.type == "ARMATURE"])
    for o in objs:
        if o.type == "ARMATURE":
            print("BONES", [b.name for b in o.data.bones])
    # normalise: feet on z=0, centred, height ~1.75 for framing only
    h = hi.z - lo.z
    size = int(a["size"])
    common.studio(int(a["samples"]), size, size)
    cz = lo.z + h * 0.5
    views = [("front", 0), ("threeq", 35), ("back", 180)]
    paths = []
    base = os.path.splitext(a["out"])[0]
    ctr = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, cz))
    for name, yaw in views:
        r = h * 1.9
        ang = math.radians(yaw)
        # glTF import: character faces -Y in Blender
        loc = ctr + Vector((math.sin(ang) * r, -math.cos(ang) * r, 0.05 * h))
        cam = common.camera("Cam_" + name, loc, ctr, 50)
        p = f"{base}_{name}.png"
        common.render(p, cam)
        paths.append(p)
    head = Vector((ctr.x, ctr.y, hi.z - h * 0.07))
    cam = common.camera("Cam_face", head + Vector((0.05 * h, -0.42 * h, 0.01 * h)), head, 70)
    p = f"{base}_face.png"
    common.render(p, cam)
    paths.append(p)
    common.sheet(paths, a["out"])


if __name__ == "__main__":
    main()
