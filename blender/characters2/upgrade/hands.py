"""Finger bones for Meshy rigs (which stop at the wrist) + relaxed / grip hand poses.

add_fingers(ctx): per hand, finds the hand's frame from the rest mesh
(wrist, finger direction d, palm normal p, lateral w toward the thumb), splits
the fingertip zone into four lateral bins (index..pinky) and a thumb region,
adds 3-bone chains (index_01_l .. thumb_03_r, UE naming) with Z rolled to the
palm so +X rotation curls toward it, and moves the hand bone's weight onto
them with soft lateral / knuckle blends (geometric auto-weights: generated
hands have fused fingers, so heat weights bleed between them).

pose_actions(arm, grips): keys a natural hand pose into every action:
relaxed cascade (index least, pinky most) or a grip per side
("cylinder" for tumbler/bottle/glass, "phone", "bag" for a strap/handle).
"""

import bpy
import numpy as np
from mathutils import Quaternion, Vector

FINGERS = ("index", "middle", "ring", "pinky")
# fraction of the hand length (wrist -> fingertip) where the knuckles sit
KNUCKLE = 0.5
SEGS = (0.46, 0.30, 0.24)
# relaxed hand (radians per joint) and per-finger cascade
RELAXED = (0.22, 0.42, 0.26)
CASCADE = {"index": 0.75, "middle": 0.9, "ring": 1.05, "pinky": 1.2}
THUMB_RELAXED = (0.05, 0.18, 0.15)
GRIPS = {
    # MCP, PIP, DIP for fingers; thumb chain; spread
    "cylinder": dict(f=(1.0, 1.15, 0.55), t=(0.35, 0.45, 0.35), cascade=0.1),
    "phone": dict(f=(0.75, 0.9, 0.45), t=(0.3, 0.35, 0.25), cascade=0.15),
    "bag": dict(f=(0.9, 1.3, 0.7), t=(0.2, 0.4, 0.3), cascade=0.1),
}


def _hand_frame(arm, body, side):
    mw = arm.matrix_world
    hand = arm.data.bones[f"hand_{side}"]
    fore = arm.data.bones[f"lowerarm_{side}"]
    wrist = mw @ hand.head_local
    g = body.vertex_groups.get(f"hand_{side}")
    co = np.array([body.matrix_world @ v.co for v in body.data.vertices])
    w = np.zeros(len(co))
    for v in body.data.vertices:
        for e in v.groups:
            if e.group == g.index:
                w[v.index] = e.weight
    sel = w > 0.3
    pts = co[sel]
    d0 = np.array((wrist - mw @ fore.head_local).normalized())
    along0 = (pts - np.array(wrist)) @ d0
    pts = pts[along0 > 0]
    # finger direction: wrist -> centroid of the far third of the hand
    along0 = (pts - np.array(wrist)) @ d0
    far = pts[along0 > np.percentile(along0, 70)]
    d = Vector(far.mean(0) - np.array(wrist)).normalized()
    # palm faces the thigh on the same side (A-pose hands hang beside the legs)
    thigh = mw @ arm.data.bones[f"thigh_{side}"].head_local
    toward = Vector((thigh.x, wrist.y, wrist.z)) - wrist
    p = (toward - d * toward.dot(d)).normalized()
    lat = d.cross(p).normalized()
    # thumb is the forward (-Y) side
    if lat.y > 0:
        lat = -lat
    return wrist, d, p, lat, co, w


def sculpt_curl(ctx, deg, sides):
    """meshfix.curl_hands for chosen sides only (same maths, re-implemented so a
    builder wrapper chained on meshfix.curl_hands does not run twice): a hand that
    holds a builder's prop keeps the sculpted grip the prop was placed against."""
    import math as _m

    from mathutils import Matrix

    from meshfix import FINGER, KNUCKLE

    arm, body = ctx["arm"], ctx["body"]
    s = ctx["height"] / 1.75
    mw = arm.matrix_world
    for side in sides:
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
            along = (v.co - wrist).dot(d)
            if along <= k0:
                continue
            t = min(1.0, (along - k0) / fl)
            ang = _m.radians(deg) * (0.35 + 0.65 * t) * min(1.0, w / 0.7)
            pivot = wrist + d * k0
            v.co = pivot + Matrix.Rotation(ang, 3, axis) @ (v.co - pivot)
            moved += 1
        print("HANDS sculpted curl", side, deg, "verts", moved)
    body.data.update()


def add_fingers(ctx, sides=("l", "r")):
    arm, body = ctx["arm"], ctx["body"]
    info = {}
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True)
    frames = {s: _hand_frame(arm, body, s) for s in sides}
    plans = {}
    for side, (wrist, d, p, lat, co, w) in frames.items():
        rel = co - np.array(wrist)
        al = rel @ np.array(d)
        lt = rel @ np.array(lat)
        dp = rel @ np.array(p)
        hand = (w > 0.05) & (al > -0.02)
        L = float(np.percentile(al[hand & (w > 0.3)], 99.5))
        k = KNUCKLE * L
        tip = hand & (al > 0.78 * L)
        a, b = np.percentile(lt[tip], 4), np.percentile(lt[tip], 96)
        width = b - a
        # bins from the thumb side (high lat): index, middle, ring, pinky
        centres = [b - width * (i + 0.5) / 4 for i in range(4)]
        depth = float(np.median(dp[tip]))
        chains = {}
        fl = L - k
        for fname, c in zip(FINGERS, centres):
            base = wrist + d * k + lat * c + p * depth
            chain, pos = [], base
            scale = {"index": 0.97, "middle": 1.0, "ring": 0.97, "pinky": 0.82}[fname]
            for seg in SEGS:
                nxt = pos + d * fl * seg * scale
                chain.append((pos.copy(), nxt.copy()))
                pos = nxt
            chains[fname] = chain
        # thumb: vertices beyond the index edge on the thumb side, along the palm
        th = hand & (lt > b + 0.08 * width) & (al > 0.12 * L) & (al < 0.85 * L)
        if th.sum() > 20:
            tp = co[th]
            trel = rel[th]
            far = tp[np.argmax(trel @ np.array(d) + 0.5 * (trel @ np.array(lat)))]
            tbase = wrist + d * (0.16 * L) + lat * (b + 0.02 * width) + p * depth
            tdir = Vector(far) - tbase
            tl = tdir.length
            tdir.normalize()
            chain, pos = [], tbase
            for seg in (0.4, 0.33, 0.27):
                nxt = pos + tdir * tl * seg
                chain.append((pos.copy(), nxt.copy()))
                pos = nxt
            chains["thumb"] = chain
        plans[side] = dict(chains=chains, k=k, L=L, centres=centres, width=width, b=b, p=p, lat=lat, d=d,
                           wrist=wrist, rel=rel, al=al, lt=lt, th=th)
        print("HANDS", side, "L", round(L, 3), "width", round(width, 3), "thumb verts", int(th.sum()))
    # --- bones
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    inv = arm.matrix_world.inverted()
    for side, pl in plans.items():
        for fname, chain in pl["chains"].items():
            parent = eb[f"hand_{side}"]
            for i, (h, t) in enumerate(chain):
                bn = eb.new(f"{fname}_{i + 1:02d}_{side}")
                bn.head = inv @ h
                bn.tail = inv @ t
                bn.parent = parent
                bn.use_connect = i > 0
                if fname == "thumb":
                    # curl the thumb across the palm toward the index knuckle
                    toward = (pl["wrist"] + pl["d"] * pl["k"] + pl["lat"] * pl["centres"][0]) - h
                    bn.align_roll(inv.to_3x3() @ (pl["p"] * 0.7 + toward.normalized() * 0.3))
                else:
                    bn.align_roll(inv.to_3x3() @ pl["p"])
                parent = bn
    bpy.ops.object.mode_set(mode="OBJECT")
    # --- weights
    for side, pl in plans.items():
        hg = body.vertex_groups[f"hand_{side}"]
        groups = {}
        for fname in pl["chains"]:
            for i in range(3):
                n = f"{fname}_{i + 1:02d}_{side}"
                groups[n] = body.vertex_groups.get(n) or body.vertex_groups.new(name=n)
        k, L, width = pl["k"], pl["L"], pl["width"]
        fl = L - k
        sig = width / 4 * 0.42
        bounds = np.cumsum((0,) + SEGS) * fl + k
        moved = 0
        for v in body.data.vertices:
            wh = next((e.weight for e in v.groups if e.group == hg.index), 0.0)
            if wh < 0.02:
                continue
            i = v.index
            al, lt = pl["al"][i], pl["lt"][i]
            acc = {}
            if pl["th"][i] and "thumb" in pl["chains"]:
                ch = pl["chains"]["thumb"]
                h0 = ch[0][0]
                tdir = (ch[-1][1] - h0)
                tl = tdir.length
                s = (Vector(body.matrix_world @ v.co) - h0).dot(tdir.normalized()) / max(tl, 1e-4)
                f = min(1.0, max(0.0, (s + 0.1) / 0.25))
                seg = 0 if s < 0.4 else (1 if s < 0.73 else 2)
                acc[f"thumb_{seg + 1:02d}_{side}"] = f
            else:
                f = min(1.0, max(0.0, (al - (k - 0.08 * L)) / (0.14 * L)))
                if f <= 0:
                    continue
                ws = np.exp(-0.5 * ((lt - np.array(pl["centres"])) / sig) ** 2)
                ws = ws / max(ws.sum(), 1e-6)
                # segment blend (soft joints)
                sw = []
                for s in range(3):
                    lo, hi = bounds[s], bounds[s + 1]
                    blend = 0.18 * (hi - lo)
                    a = min(1.0, max(0.0, (al - lo + blend) / (2 * blend))) if s > 0 else 1.0
                    b = 1.0 - (min(1.0, max(0.0, (al - hi + blend) / (2 * blend))) if s < 2 else 0.0)
                    sw.append(a * b)
                sw = np.array(sw)
                sw = sw / max(sw.sum(), 1e-6)
                for fi, fname in enumerate(FINGERS):
                    for s in range(3):
                        ww = f * ws[fi] * sw[s]
                        if ww > 0.01:
                            acc[f"{fname}_{s + 1:02d}_{side}"] = ww
            tot = sum(acc.values())
            if tot <= 0:
                continue
            for n, ww in acc.items():
                groups[n].add([i], wh * ww, "REPLACE")
            hg.add([i], wh * max(0.0, 1.0 - tot), "REPLACE")
            moved += 1
        info[side] = moved
        print("HANDS weights", side, "verts", moved)
    return info


def _pose_quats(arm, grip):
    q = {}
    for side in ("l", "r"):
        g = GRIPS.get(grip.get(side, ""), None)
        for fname in FINGERS:
            for s in range(3):
                n = f"{fname}_{s + 1:02d}_{side}"
                if n not in arm.pose.bones:
                    continue
                if g:
                    ang = g["f"][s] * (1 + g["cascade"] * (FINGERS.index(fname) - 1.5) / 1.5)
                else:
                    ang = RELAXED[s] * CASCADE[fname]
                spread = 0.0
                if s == 0 and not g:
                    # fingers fan slightly apart from the middle finger
                    spread = {"index": 0.05, "middle": 0.0, "ring": -0.04, "pinky": -0.1}[fname]
                q[n] = Quaternion((1, 0, 0), ang) @ Quaternion((0, 0, 1), spread)
        for s in range(3):
            n = f"thumb_{s + 1:02d}_{side}"
            if n in arm.pose.bones:
                ang = (g["t"] if g else THUMB_RELAXED)[s]
                q[n] = Quaternion((1, 0, 0), ang)
    return q


def pose_actions(arm, grip=None):
    """Key the hand pose into every action (two keys: constant over the clip)."""
    grip = grip or {}
    q = _pose_quats(arm, grip)
    keep = arm.animation_data.action
    for act in bpy.data.actions:
        arm.animation_data.action = act
        f0, f1 = act.frame_range
        for n, quat in q.items():
            pb = arm.pose.bones[n]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = quat
            for f in (f0, f1):
                pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
    arm.animation_data.action = keep
    # rest-state pose too (select screen / T-pose fallback)
    for n, quat in q.items():
        arm.pose.bones[n].rotation_quaternion = quat
    print("HANDS posed", len(q), "bones, grip", grip)
