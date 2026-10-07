"""Rest-mesh fixes for AI-generated characters (run before texturing/props).

curl_hands(ctx, deg): the generator gives straight, fused fingers and the
Meshy rig has no finger bones, so hands read as paddles held out (r1/r2
critic). Bend everything past the knuckle line toward the palm, increasing
along the finger (a soft half-fist). Palm direction = from the hand toward the
thigh on the same side (A-pose: hands hang beside the legs).
"""

import math

from mathutils import Matrix, Vector

KNUCKLE = 0.085  # m from the wrist joint to the knuckle line (1.75 m adult)
FINGER = 0.085  # finger length past the knuckles


def curl_hands(ctx, deg):
    arm, body = ctx["arm"], ctx["body"]
    s = ctx["height"] / 1.75
    mw = arm.matrix_world
    for side in ("l", "r"):
        hand = arm.data.bones[f"hand_{side}"]
        fore = arm.data.bones[f"lowerarm_{side}"]
        wrist = mw @ hand.head_local
        d = (wrist - mw @ fore.head_local).normalized()
        thigh = mw @ arm.data.bones[f"thigh_{side}"].head_local
        toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
        palm = (toward - d * toward.dot(d)).normalized()
        axis = d.cross(palm).normalized()
        g = body.vertex_groups.get(f"hand_{side}")
        if g is None:
            continue
        k0, fl = KNUCKLE * s, FINGER * s
        moved = 0
        for v in body.data.vertices:
            w = next((e.weight for e in v.groups if e.group == g.index), 0.0)
            if w < 0.3:
                continue
            p = v.co - wrist
            along = p.dot(d)
            if along <= k0:
                continue
            # progressive curl: angle grows with distance past the knuckles
            t = min(1.0, (along - k0) / fl)
            ang = math.radians(deg) * (0.35 + 0.65 * t) * min(1.0, w / 0.7)
            pivot = wrist + d * k0
            rot = Matrix.Rotation(ang, 3, axis)
            v.co = pivot + rot @ (v.co - pivot)
            moved += 1
        print("MESHFIX curl", side, "verts", moved, "palm", tuple(round(c, 2) for c in palm))
    body.data.update()


def scale_head(ctx, factor):
    """Shrink the head about the neck joint, blended by the head skin weight
    (r3 critic: head reads 8-10% too big -> toy/bobblehead)."""
    if abs(factor - 1.0) < 1e-4:
        return
    arm, body = ctx["arm"], ctx["body"]
    pivot = arm.matrix_world @ arm.data.bones["head"].head_local
    g = body.vertex_groups.get("head")
    if g is None:
        return
    n = 0
    for v in body.data.vertices:
        w = next((e.weight for e in v.groups if e.group == g.index), 0.0)
        if w <= 0:
            continue
        k = 1.0 + (factor - 1.0) * w
        v.co = pivot + (v.co - pivot) * k
        n += 1
    body.data.update()
    print("MESHFIX head scale", factor, "verts", n)
