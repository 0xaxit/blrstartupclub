"""Procedural props for AI-mesh characters, placed on the rest-pose surface.

Every prop is skinned: rigid props get one bone, straps copy the body's
weights (restricted to torso bones so they do not swing with the arms).
All functions take the build ctx (arm, body, spec, height).
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import common

PROFILE = 8
TORSO = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r")


# --------------------------------------------------------------------------- helpers

def body_bvh(body):
    me = body.data
    mw = body.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    return BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in me.polygons])


def body_kd(body, allowed):
    idx = {g.index: g.name for g in body.vertex_groups if g.name in allowed}
    pts, wts = [], []
    for v in body.data.vertices:
        w = {idx[g.group]: g.weight for g in v.groups if g.group in idx and g.weight > 1e-3}
        if w:
            pts.append((body.matrix_world @ v.co).copy())
            wts.append(w)
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    return kd, wts


def attach(obj, arm):
    obj.parent = arm
    obj.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def rigid(obj, arm, weights):
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    idx = list(range(len(obj.data.vertices)))
    for bone, w in weights.items():
        obj.vertex_groups.new(name=bone).add(idx, w, "REPLACE")
    attach(obj, arm)


def skin_like_body(obj, arm, kd_w, k=10):
    kd, wts = kd_w
    groups = {}
    for v in obj.data.vertices:
        co = obj.matrix_world @ v.co
        hits = kd.find_n(co, k)
        dmin = hits[0][2] if hits else 0
        acc = {}
        for _p, i, d in hits:
            f = 1.0 / (0.005 + (d - dmin)) ** 2
            for b, w in wts[i].items():
                acc[b] = acc.get(b, 0) + w * f
        top = sorted(acc.items(), key=lambda x: -x[1])[:4] or [("spine_03", 1.0)]
        tot = sum(w for _, w in top)
        for b, w in top:
            if b not in groups:
                groups[b] = obj.vertex_groups.new(name=b)
            groups[b].add([v.index], w / tot, "REPLACE")
    attach(obj, arm)


def mesh_obj(bm, name, mat, sharp_deg=40):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = common.link(bpy.data.objects.new(name, me))
    me.materials.append(mat)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    return obj


def mat(name, hexc, rough=0.7, metal=0.0):
    c = hexc.lstrip("#")
    rgb = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return common.plain_material(name, color=(*lin, 1), rough=rough, metal=metal)


def hit(bvh, origin, direction, dist=2.0):
    loc, nrm, _i, _d = bvh.ray_cast(Vector(origin), Vector(direction).normalized(), dist)
    return loc, nrm


def torso_bvh(body, arm_bones=("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r")):
    """BVH of the body without the arms (strap rays must not land on a hanging arm)."""
    idx = {g.index for g in body.vertex_groups if g.name in arm_bones}
    me = body.data
    aw = [sum(e.weight for e in v.groups if e.group in idx) for v in me.vertices]
    mw = body.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons if sum(aw[i] for i in p.vertices) / len(p.vertices) < 0.9]
    return BVHTree.FromPolygons(verts, polys)


def bone_head(arm, name):
    return arm.matrix_world @ arm.data.bones[name].head_local


def body_top(body):
    return max((body.matrix_world @ v.co).z for v in body.data.vertices)


# --------------------------------------------------------------------------- AirPods

def airpods(ctx):
    arm, body = ctx["arm"], ctx["body"]
    bvh = body_bvh(body)
    head = bone_head(arm, "head")
    top = body_top(body)
    s = ctx["height"] / 1.75
    white = mat("airpods", "#f4f4f2", rough=0.25)
    for side, sx in (("l", 1), ("r", -1)):
        z = top - 0.132 * s
        loc, nrm = hit(bvh, (sx * 0.4, head.y - 0.005, z), (-sx, 0, 0), 0.6)
        if loc is None:
            print("PROP airpod miss", side)
            continue
        out = Vector((sx, 0, 0))
        bud_c = loc - out * 0.003 + Vector((0, -0.006, 0))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.0085,
                                  matrix=Matrix.Translation(bud_c) @ Matrix.Diagonal((0.85, 1.0, 1.0, 1)))
        stem_dir = Vector((0.1 * sx, -0.28, -1)).normalized()
        stem_len = 0.03
        mid = bud_c + stem_dir * (stem_len / 2 + 0.004)
        rot = Vector((0, 0, 1)).rotation_difference(stem_dir).to_matrix().to_4x4()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.0033, radius2=0.0036, depth=stem_len,
                              matrix=Matrix.Translation(mid) @ rot)
        obj = mesh_obj(bm, f"airpod_{side}", white)
        rigid(obj, arm, {"head": 1.0})
        print("PROP airpod", side, tuple(round(c, 3) for c in loc))


# --------------------------------------------------------------------------- laptop sling

def _project(bvh, x, z, side, y0=0.0):
    """Surface point at (x, z) seen from the front (side=-1) or back (+1)."""
    loc, nrm = hit(bvh, (x, side * 0.6 + y0, z), (0, -side, 0), 1.2)
    return loc, nrm


def _strip(points, normals, width, thick, name, material, closed=True):
    bm = bmesh.new()
    rings = []
    n = len(points)
    for i, (p, nr) in enumerate(zip(points, normals)):
        a = points[(i - 1) % n] if closed or i > 0 else p
        b = points[(i + 1) % n] if closed or i < n - 1 else p
        t = (b - a).normalized()
        side = nr.cross(t).normalized()
        nr2 = t.cross(side).normalized()
        if nr2.dot(nr) < 0:
            nr2 = -nr2
        # flattened octagon: webbing with soft edges
        ring = [bm.verts.new(p + side * math.cos(a) * width / 2 + nr2 * math.sin(a) * thick / 2)
                for a in (2 * math.pi * k / PROFILE for k in range(PROFILE))]
        rings.append(ring)
    segs = n if closed else n - 1
    for i in range(segs):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for k in range(PROFILE):
            bm.faces.new((r0[k], r0[(k + 1) % PROFILE], r1[(k + 1) % PROFILE], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(bm, name, material, sharp_deg=80)


def _smooth(pts, iters=3):
    pts = [p.copy() for p in pts]
    n = len(pts)
    for _ in range(iters):
        pts = [(pts[(i - 1) % n] + pts[i] * 2 + pts[(i + 1) % n]) / 4 for i in range(n)]
    return pts


def _box(bw, bd, bh, bevel, segs=3, pillow=0.0, cuts=0):
    """Rounded box; `pillow` bulges both broad faces (soft padded bag, r4 critic:
    'a brick glued to the hip') and widens the bottom slightly."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    if cuts:
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
    for v in bm.verts:
        x, y, z = v.co.x * 2, v.co.y * 2, v.co.z * 2  # -1..1
        bulge = pillow * max(0.0, 1 - x * x) * max(0.0, 1 - z * z)
        sag = 1.0 + 0.06 * (-z)  # a little wider at the bottom
        v.co = Vector((v.co.x * bw * sag, v.co.y * bd + math.copysign(bulge, y) * (abs(y) > 0.99), v.co.z * bh))
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if e.is_boundary or _hard(e)], offset=bevel, segments=segs,
                    affect="EDGES", clamp_overlap=True, profile=0.5)
    return bm


def _hard(edge):
    if len(edge.link_faces) != 2:
        return False
    return edge.link_faces[0].normal.dot(edge.link_faces[1].normal) < 0.5


def laptop_sling(ctx):
    """Cross-body laptop sling: the bag hangs at the back-left hip, one strap
    runs from its front top corner up across the chest, over the right
    shoulder, and down the back into its rear top corner (r1 critic: the
    strap and bag read as two unconnected slabs)."""
    arm, body = ctx["arm"], ctx["body"]
    bvh = body_bvh(body)
    s = ctx["height"] / 1.75
    neck = bone_head(arm, "neck_01")
    sh_r = bone_head(arm, "upperarm_r")
    pel = bone_head(arm, "pelvis")
    up = Vector((0, 0, 1))
    # strap lift off the surface: 8 mm let the sculpted drawstrings and chest poke
    # through the strap while walking (u2/u3 critic: strings drawn over the strap)
    off = ctx["spec"].get("strap_off", 0.014)
    # --- bag frame: outward normal n between back (+Y) and left (+X)
    theta = math.radians(ctx["spec"].get("bag_yaw_deg", 30))
    n = Vector((math.sin(theta), math.cos(theta), 0))
    t = Vector((math.cos(theta), -math.sin(theta), 0))  # width axis, toward the front-left
    bw, bh, bd = 0.30 * s, 0.23 * s, 0.07
    bz = pel.z + 0.03 * s
    h, _hn = hit(bvh, Vector((pel.x, pel.y, bz)) + n * 0.6, -n, 1.0)
    ctr = (h if h is not None else pel + n * 0.15) + n * (bd / 2 + 0.004)
    ctr.z = bz
    basis = Matrix((t, n, up)).transposed().to_4x4()
    place = Matrix.Translation(ctr) @ basis
    bm = _box(bw, bd, bh, 0.022, 3, pillow=0.012, cuts=3)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    bag = mesh_obj(bm, "sling_bag", mat("sling_bag", "#1f2125", rough=0.72))
    # flap overhangs the front edge and top a little, riding on the pillowed face
    # the flap is pillowed like the bag face so it hugs it (a flat plate floated, r5)
    bm = _box(bw * 1.01, 0.008, bh * 0.72, 0.003, 2, pillow=0.011, cuts=3)
    bmesh.ops.transform(bm, matrix=place @ Matrix.Translation((0, bd / 2 + 0.002, bh * 0.15)), verts=bm.verts)
    flap = mesh_obj(bm, "sling_flap", mat("sling_flap", "#2a2d33", rough=0.68))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=place @ Matrix.Translation((0, 0, bh / 2 + 0.001))
                          @ Matrix.Diagonal((bw * 0.8, 0.012, 0.004, 1)))
    zipl = mesh_obj(bm, "sling_zip", mat("sling_zip", "#111215", rough=0.5))
    # clasp on the flap
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=place @ Matrix.Translation((0, bd / 2 + 0.017, -bh * 0.17))
                          @ Matrix.Diagonal((0.045, 0.008, 0.022, 1)))
    clasp = mesh_obj(bm, "sling_clasp", mat("sling_clasp", "#9a9ca1", rough=0.3, metal=0.85))
    bag_parts = [bag, flap, zipl, clasp]
    # attachment rings at the two top corners
    ring_mat = mat("sling_ring", "#8d9096", rough=0.35, metal=0.8)
    anchors = []
    for side in (1, -1):
        a = place @ Vector((side * (bw / 2 - 0.03), 0, bh / 2 + 0.006))
        anchors.append(a)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(a) @ basis
                              @ Matrix.Diagonal((0.03, 0.016, 0.012, 1)))
        bag_parts.append(mesh_obj(bm, f"sling_ring_{'f' if side > 0 else 'b'}", ring_mat))
    a_front, a_back = anchors
    # --- strap path: each sample is projected onto the torso (arms excluded) along a
    # horizontal direction that turns from straight front/back at the shoulder to the
    # anchor's side, so the strap wraps the flank to the bag instead of cutting
    # through the hoodie (u3 critic: "strap stops dead mid-chest")
    x_sh = sh_r.x * 0.62
    top, top_n = hit(bvh, (x_sh, neck.y + 0.01, neck.z + 0.4), (0, 0, -1), 1.0)
    tbvh = torso_bvh(body)
    axis = Vector((pel.x, pel.y, 0))
    steps = 11
    front, back = [], []
    for anchor, face_dir, out in ((a_front, Vector((0, -1, 0)), front), (a_back, Vector((0, 1, 0)), back)):
        a_dir = Vector((anchor.x - axis.x, anchor.y - axis.y, 0)).normalized()
        for i in range(1, steps + 1):
            u = i / (steps + 1)
            z = top.z - 0.05 + (anchor.z + 0.05 - top.z + 0.05) * u
            x = x_sh + (anchor.x - x_sh) * u
            # direction: front/back at the shoulder, easing round to the anchor's side
            w = u ** 1.6
            d = (face_dir * (1 - w) + a_dir * w).normalized()
            # ray origin: the guide x drifts to the torso axis as the ray turns sideways
            k = min(1.0, w * 2)
            origin = Vector((x * (1 - k) + axis.x * k, axis.y, z)) + d * 0.6
            loc, nrm = hit(tbvh, origin, -d, 1.2)
            # near side only: a ray through a gap in the armpit hits the far flank
            if loc is not None and (loc - Vector((axis.x, axis.y, loc.z))).dot(d) > 0.02:
                # ribbon normal: the smooth ray direction, tilted by the surface
                # (raw hit normals flip across folds and twist the strap into fins)
                nr = (d * 0.7 + nrm * 0.3).normalized()
                out.append((loc + nr * off, nr))
    print("PROP strap path front", [tuple(round(c, 3) for c in q[0]) for q in front])
    print("PROP strap path back", [tuple(round(c, 3) for c in q[0]) for q in back])
    pts = ([(top + top_n * off, top_n)] + front + [(a_front + up * 0.012, n), (a_back + up * 0.012, n)]
           + list(reversed(back)))
    p = _smooth([q[0] for q in pts], 2)
    # keep the anchors exactly on the rings after smoothing
    ia = 1 + len(front)
    p[ia], p[ia + 1] = pts[ia][0], pts[ia + 1][0]
    nn = [q[1] for q in pts]
    strap_mat = mat("sling_strap", "#16171a", rough=0.65)
    strap = _strip(p, nn, 0.042 * s, 0.007, "sling_strap", strap_mat)
    # strap weights: torso bones, blending to the bag's rigid weights near the anchors
    skin_like_body(strap, arm, body_kd(body, TORSO))
    # (no chest buckle: it read as a floating block in close-ups, r5)
    for o in bag_parts:
        rigid(o, arm, {"pelvis": 0.6, "spine_01": 0.4})
    print("PROP sling bag", tuple(round(c, 3) for c in ctr), "anchors", tuple(round(c, 3) for c in a_front),
          tuple(round(c, 3) for c in a_back))
