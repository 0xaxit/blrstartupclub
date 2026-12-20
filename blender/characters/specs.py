"""The six playable Bengaluru characters: body, garments, props, logos.

Each spec: MPFB macro + race mix, skin (MakeHuman CC0 skin texture, tinted),
hair, CC0 garments, then `pre` (garment surgery before masks bake) and `post`
(recolour, procedural garments, props, logo decals) hooks that receive
(ctx, B) where B is the build module.

Ids are used by the web roster (components/indiranagar/game/characters/roster.ts).
"""

import math
import os

import blr_paths
from mathutils import Matrix, Quaternion, Vector

SOUTH_INDIAN = {"african": 0.18, "asian": 0.07, "caucasian": 0.75}  # r7: less african (critic: rider read African-American)

TORSO = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r")
DOWN = Vector((0, 0, -1))
FWD = Vector((0, -1, 0))
BACK = Vector((0, 1, 0))


# --------------------------------------------------------------------------- shared helpers

def waist_z(B, arm):
    return B.bone_head(arm, "pelvis").z + 0.05


def garment_texture(ctx, B, key, rules, extra=None, name=None):
    o = ctx["parts"][key]
    src = B.material_image_path(o)
    out = os.path.join(ctx["work"], f"{name or key}.png")
    B.recolor(o, ctx["arm"], 1024, rules, out, src, waist_z(B, ctx["arm"]), extra)
    B.set_image(o, out, f"{name or key}_{ctx['spec']['id']}")
    return o


def region_verts(B, o, arm, which):
    regions = B.face_regions(o, arm, waist_z(B, arm))
    vs = set()
    for p, r in zip(o.data.polygons, regions):
        if r == which:
            vs.update(p.vertices)
    return vs


def inflate(o, verts, amount):
    for i in verts:
        v = o.data.vertices[i]
        v.co += v.normal * amount


def mat(B, name, hexcol, rough=0.8, metal=0.0, alpha=1.0):
    c = B.srgb(hexcol)
    lin = [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c]
    return B.mat_principled(name, color=(lin[0], lin[1], lin[2], 1), rough=rough, metal=metal, alpha=alpha)


def cylinder(B, name, p0, p1, r0, r1, segs=10):
    """Tapered tube between two points (capped)."""
    axis = (p1 - p0)
    length = axis.length
    obj = B.lathe([(r0, 0.0), (r1, length)], segs, name, cap_top=True)
    rot = Vector((0, 0, 1)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
    obj.data.transform(Matrix.Translation(p0) @ rot)
    return obj


def sphere(B, name, center, radii, segs=10, rings=6):
    prof = []
    for j in range(rings + 1):
        a = -math.pi / 2 + math.pi * j / rings
        prof.append((max(math.cos(a), 1e-4) * 1.0, math.sin(a)))
    obj = B.lathe(prof, segs, name, cap_bottom=False, cap_top=False)
    obj.data.transform(Matrix.Translation(center) @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1)))
    return obj


def join(B, objs, name):
    import bpy
    base = objs[0]
    with bpy.context.temp_override(active_object=base, selected_editable_objects=objs, object=base):
        bpy.ops.object.join()
    base.name = name
    base.data.name = name
    return base


def strap(B, ctx, ctrl, width, name, material, offset=0.012, bvh=None, per=6, allowed=None, thick=0.004,
          buckle_at=None, buckle_mat=None, sides=10, radial=False):
    """Webbing strap projected onto the (clothed) body. buckle_at: fractions along it for adjusters."""
    pts = B.polyline(ctrl, per)
    if radial:
        # hanging items on the front (lanyard): cast toward the spine so it rides over the collar
        pts, nrms = radial_path(B, ctx, bvh or ctx["bvh"], smooth_ctrl(pts), offset + thick / 2)
    else:
        pts, nrms = B.surface_path(bvh or ctx["bvh"], pts, offset + thick / 2, smooth=10)
        # extra normal smoothing so the webbing lies flat instead of faceting into slabs
        for _ in range(10):
            nrms = [nrms[0]] + [(nrms[i - 1] + nrms[i] * 2 + nrms[i + 1]).normalized()
                                for i in range(1, len(nrms) - 1)] + [nrms[-1]]
    o = B.ribbon(pts, nrms, width, name, thick=thick, sides=sides)
    B.set_single_material(o, material)
    kd = B.body_kd(ctx["body"], ctx["arm"], allowed or TORSO)
    B.skin_from_body(o, ctx["arm"], kd)
    for k, f in enumerate(buckle_at or ()):
        i = max(1, min(len(pts) - 2, int(round(f * (len(pts) - 1)))))
        t = (pts[i + 1] - pts[i - 1]).normalized()
        buckle(B, ctx, pts[i] + nrms[i] * (thick + 0.002), t, nrms[i], width * 1.25, f"{name}_buckle{k}",
               buckle_mat or mat(B, "buckle_plastic", "#1a1a1a", rough=0.45), kd)
    return o


def smooth_ctrl(pts, iters=3):
    """Round the corners of a control polyline (keeps the end points)."""
    for _ in range(iters):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    return pts


def _core_point(ctx, p):
    """Nearest point on the torso core: the spine axis from the pelvis up to just below the neck.
    Casting from outside toward it lands on the chest/back horizontally and on the shoulder
    tops from above, so a strap never jumps sideways between folds (r2 critic: faceted slabs)."""
    arm = ctx["arm"]
    a = bone_head_w(arm, "pelvis")
    b = bone_head_w(arm, "neck_01") + Vector((0, 0, -0.14))
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return a + ab * t


def bone_head_w(arm, name):
    return arm.matrix_world @ arm.data.bones[name].head_local


def _outer_radius(bvh, c, d, layer_gap=0.035, reach=0.45):
    """Distance from the core to the outermost torso layer along d. Marches outward through
    skin and cloth layers and stops at the first air gap wider than layer_gap, so an arm hanging
    beside the torso is never mistaken for the torso surface (r6: straps looped out over it)."""
    t, last = 0.0, None
    for _ in range(10):
        loc, _n, _i, _dist = bvh.ray_cast(c + d * (t + 1e-4), d, reach - t)
        if loc is None:
            break
        r = (loc - c).length
        if last is not None and r - last > layer_gap:
            break
        last, t = r, r
    return last


def radial_path(B, ctx, bvh, pts, offset, window=2, smooth=6):
    """Lay a strap on the outermost surface like taut webbing.

    Each point is cast from outside toward the torso core; the hit radius is max-filtered over a
    small window (the strap bridges folds and collar gaps instead of dipping into them) and then
    smoothed, and the normal is the smoothed radial direction, so the ribbon lies flat and cannot
    twist or facet."""
    dirs, radii = [], []
    for p in pts:
        c = _core_point(ctx, p)
        d = p - c
        d = d.normalized() if d.length > 1e-6 else Vector((0, -1, 0))
        dirs.append(d)
        radii.append(_outer_radius(bvh, c, d))
    known = [r for r in radii if r is not None]
    fallback = sum(known) / len(known) if known else 0.15
    n = len(pts)
    for i in range(n):
        if radii[i] is None:
            radii[i] = next((radii[j] for j in range(i, n) if radii[j] is not None), fallback)
    radii = [max(radii[max(0, i - window):i + window + 1]) for i in range(n)]
    for _ in range(smooth):
        radii = [radii[0]] + [(radii[i - 1] + radii[i] * 2 + radii[i + 1]) / 4 for i in range(1, n - 1)] + [radii[-1]]
        dirs = [dirs[0]] + [(dirs[i - 1] + dirs[i] * 2 + dirs[i + 1]).normalized() for i in range(1, n - 1)] + [dirs[-1]]
    out = [_core_point(ctx, p) + d * (r + offset) for p, d, r in zip(pts, dirs, radii)]
    return out, dirs


def buckle(B, ctx, p, t, n, w, name, material, kd):
    """Small ladder-lock / slider on a strap: rounded plate oriented on the strap."""
    o = B.rounded_box((w, 0.006, 0.026), name, bevel=0.002, segs=1)
    side = t.cross(n).normalized()
    t2 = n.cross(side).normalized()
    rot = Matrix((side, -n, t2)).transposed().to_4x4()
    o.data.transform(Matrix.Translation(p) @ rot)
    B.set_single_material(o, material)
    B.skin_from_body(o, ctx["arm"], kd)
    o["keep_res"] = True
    return o


def set_weights(o, arm, fn):
    """Replace skin weights with fn(world co) -> {bone: weight}."""
    for g in list(o.vertex_groups):
        o.vertex_groups.remove(g)
    groups = {}
    for v in o.data.vertices:
        w = fn(o.matrix_world @ v.co)
        tot = sum(w.values()) or 1.0
        for b, x in w.items():
            if x <= 1e-4:
                continue
            if b not in groups:
                groups[b] = o.vertex_groups.new(name=b)
            groups[b].add([v.index], x / tot, "REPLACE")


def torso_points(ctx):
    """World body vertices that are not arms/hands (the arms hang beside the hips in the bind pose,
    so they must not widen waist/hip cross-sections)."""
    if "_torso_pts" not in ctx:
        body = ctx["body"]
        names = {g.index: g.name for g in body.vertex_groups}
        ws = [{names[g.group]: g.weight for g in v.groups if g.group in names} for v in body.data.vertices]
        arms = ("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")
        ctx["_torso_pts"] = [body.matrix_world @ v.co for v, w in zip(body.data.vertices, ws)
                             if sum(x for k, x in w.items() if k.startswith(arms)) < 0.2]
    return ctx["_torso_pts"]


def slice_ring(ctx, z, band=0.01, xmax=0.3):
    """Centre and radii of the body's cross-section at height z."""
    pts = torso_points(ctx)
    sl = [p for p in pts if abs(p.z - z) < band and abs(p.x) < xmax]
    xs = [p.x for p in sl]
    ys = [p.y for p in sl]
    return (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2


def studs(B, ctx, color="#d9b35a", r=0.0028):
    ears = B.ear_points(ctx["body"])
    gold = mat(B, "stud_gold", color, rough=0.3, metal=0.9)
    objs = []
    for s, e in ears.items():
        sgn = 1 if s == "l" else -1
        o = sphere(B, f"stud_{s}", e["lobe"] + Vector((sgn * 0.002, -0.002, 0.002)), (r, r * 0.7, r), 8, 4)
        B.set_single_material(o, gold)
        objs.append(o)
    o = join(B, objs, "studs")
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def stripe_image(B, ctx, name, base, stripes, size=256):
    """Texture across a ribbon's width (u) - stripes: [(u0, u1, hex)]."""
    import numpy as np
    img = np.ones((size, size, 4), np.float32)
    img[..., :3] = B.srgb(base)
    u = np.linspace(0, 1, size)[None, :].repeat(size, 0)
    for u0, u1, col in stripes:
        img[(u >= u0) & (u <= u1), :3] = B.srgb(col)
    path = os.path.join(ctx["work"], f"{name}.png")
    B.np_to_png(img, path)
    return B.load_image(path, name)


def cloth_bvh(B, ctx, keys):
    return B.bvh_of([ctx["body"]] + [ctx["parts"][k] for k in keys])


def airpods(B, ctx):
    ears = B.ear_points(ctx["body"])
    m = mat(B, "airpod_white", "#e9e9e6", rough=0.4)
    objs = []
    for s, e in ears.items():
        sgn = 1 if s == "l" else -1
        c = e["center"] + Vector((-sgn * 0.002, -0.006, -0.005))
        bud = sphere(B, f"airpod_{s}", c, (0.0042, 0.0046, 0.0044))
        stem = cylinder(B, f"airpod_stem_{s}", c + Vector((0, -0.0015, -0.002)), c + Vector((0, -0.004, -0.0165)), 0.0019, 0.0017, 8)
        for o in (bud, stem):
            B.set_single_material(o, m)
        objs += [bud, stem]
    o = join(B, objs, "airpods")
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def jhumkas(B, ctx):
    ears = B.ear_points(ctx["body"])
    gold = mat(B, "jhumka_gold", "#d4a73c", rough=0.3, metal=0.9)
    objs = []
    for s, e in ears.items():
        sgn = 1 if s == "l" else -1
        # the stud sits on the front of the lobe; the dome hangs straight under it on a short hook
        top = e["lobe"] + Vector((sgn * 0.001, -0.0015, 0.003))
        stud = sphere(B, f"jh_stud_{s}", top, (0.003, 0.0018, 0.003), 10, 5)
        hook = cylinder(B, f"jh_hook_{s}", top, top + Vector((0, 0, -0.004)), 0.0007, 0.0007, 6)
        dome_top = top + Vector((0, 0, -0.004))
        k_s = 0.72
        bell = B.lathe([(0.0008 * k_s, 0.0), (0.0035 * k_s, -0.002 * k_s), (0.0075 * k_s, -0.007 * k_s),
                        (0.0105 * k_s, -0.014 * k_s), (0.0118 * k_s, -0.019 * k_s), (0.0122 * k_s, -0.0205 * k_s),
                        (0.0108 * k_s, -0.021 * k_s)], 16, f"jh_bell_{s}", cap_bottom=True)
        bell.data.transform(Matrix.Translation(dome_top))
        beads = []
        for k in range(8):
            a = 2 * math.pi * k / 8
            beads.append(sphere(B, f"jh_bead_{s}{k}", dome_top + Vector((0.0118 * k_s * math.cos(a),
                                                                            0.0118 * k_s * math.sin(a),
                                                                            -0.0235 * k_s)), (0.0013,) * 3, 6, 3))
        for o in [stud, hook, bell] + beads:
            B.set_single_material(o, gold)
        objs += [stud, hook, bell] + beads
    o = join(B, objs, "jhumkas")
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def moustache(B, ctx, color="#15110f", thick=0.0042, width=0.058, droop=0.006):
    pts = B.lip_top(ctx["body"])
    top = max(pts, key=lambda p: p.z)
    front = min(p.y for p in pts)
    z = top.z + 0.006
    ctrl = []
    n = 13
    for i in range(n):
        t = i / (n - 1) * 2 - 1
        x = t * width / 2
        yy = front + 0.0045 + abs(t) ** 2 * 0.012
        zz = z - abs(t) ** 1.6 * droop
        c = Vector((x, yy, zz))
        loc, nrm, _i, _d = ctx["bvh"].find_nearest(c)
        if loc is not None:
            c = loc + nrm * (thick * 0.55)
        ctrl.append(c)
    import bmesh
    import bpy
    bm = bmesh.new()
    rings = []
    for i, c in enumerate(ctrl):
        t = abs(i / (n - 1) * 2 - 1)
        r = thick * (1 - 0.6 * t ** 2)
        ring = []
        for k in range(8):
            a = 2 * math.pi * k / 8
            ring.append(bm.verts.new(c + Vector((0, math.cos(a) * r * 0.3, math.sin(a) * r * 0.85))))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(8):
            f = bm.faces.new((a[k], a[(k + 1) % 8], b[(k + 1) % 8], b[k]))
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = B.mesh_from_bm(bm, "moustache")
    B.set_single_material(o, mat(B, "moustache_hair", color, rough=0.92))
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def torus(B, name, center, axis, R, r, segs=16, tube=5):
    """Ring of major radius R around `axis` through `center` (tube radius r)."""
    import bmesh
    axis = axis.normalized()
    ref = Vector((1, 0, 0)) if abs(axis.x) < 0.9 else Vector((0, 1, 0))
    e1 = axis.cross(ref).normalized()
    e2 = axis.cross(e1).normalized()
    bm = bmesh.new()
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        radial = e1 * math.cos(a) + e2 * math.sin(a)
        ring = []
        for j in range(tube):
            b = 2 * math.pi * j / tube
            ring.append(bm.verts.new(center + radial * (R + r * math.cos(b)) + axis * (r * math.sin(b))))
        rings.append(ring)
    for i in range(segs):
        for j in range(tube):
            bm.faces.new((rings[i][j], rings[(i + 1) % segs][j], rings[(i + 1) % segs][(j + 1) % tube],
                          rings[i][(j + 1) % tube]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return B.mesh_from_bm(bm, name)


def eye_centre(ctx):
    eyes = ctx["parts"].get("low-poly")
    vs = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    return sum(vs, Vector()) / len(vs), max(v.x for v in vs) - min(v.x for v in vs)


def bindi(B, ctx, color="#8a0f22", r=0.0034):
    """Small bindi between the brows, on the skin."""
    c, _w = eye_centre(ctx)
    z = c.z + 0.024
    loc, nrm, _i, _d = ctx["bvh"].ray_cast(Vector((0, -0.6, z)), Vector((0, 1, 0)), 1.0)
    if loc is None:
        return None
    o = cylinder(B, "bindi", loc - nrm * 0.0004, loc + nrm * 0.0009, r, r * 0.96, 12)
    B.set_single_material(o, mat(B, "bindi_red", color, rough=0.35))
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def nose_stud(B, ctx, side="l"):
    """Tiny gold stud on the nostril wing (found from the nose tip: the frontmost face vertex
    between the upper lip and the eyes)."""
    body = ctx["body"]
    ec, _w = eye_centre(ctx)
    lips = B.lip_top(body)
    lz = max(p.z for p in lips)
    cand = [body.matrix_world @ v.co for v in body.data.vertices]
    cand = [p for p in cand if lz + 0.005 < p.z < ec.z - 0.01 and abs(p.x) < 0.02]
    if not cand:
        return None
    tip = min(cand, key=lambda p: p.y)
    sgn = 1 if side == "l" else -1
    loc, nrm, _i, _d = ctx["bvh"].find_nearest(tip + Vector((sgn * 0.0155, 0.011, 0.0015)))
    if loc is None:
        return None
    o = sphere(B, "nose_stud", loc + nrm * 0.0009, (0.0015, 0.0015, 0.0015), 8, 4)
    B.set_single_material(o, mat(B, "stud_gold_nose", "#e2bd5a", rough=0.2, metal=1.0))
    B.rigid(o, ctx["arm"], "head")
    o["keep_res"] = True
    return o


def tube(B, pts, r, name, sides=5):
    """Round tube along a polyline (chains, cords)."""
    import bmesh
    bm = bmesh.new()
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        e1 = t.cross(ref).normalized()
        e2 = t.cross(e1).normalized()
        rings.append([bm.verts.new(p + (e1 * math.cos(2 * math.pi * k / sides) + e2 * math.sin(2 * math.pi * k / sides)) * r)
                      for k in range(sides)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(sides):
            bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return B.mesh_from_bm(bm, name)


def gold_chain(B, ctx, keys, drop=0.07, width=0.0026, name="gold_chain"):
    """Thin chain round the neck base, dipping at the front."""
    arm = ctx["arm"]
    n = B.bone_head(arm, "neck_01")
    cx, cy, rx, ry = slice_ring(ctx, n.z + 0.005, band=0.012, xmax=0.12)
    ctrl = []
    for i in range(65):
        a = 2 * math.pi * i / 64
        z = n.z - 0.005 - drop * max(0.0, math.cos(a)) ** 2
        ctrl.append(Vector((cx + (rx + 0.01) * math.sin(a), cy - (ry + 0.01) * math.cos(a), z)))
    bv = cloth_bvh(B, ctx, keys) if keys else ctx["bvh"]
    pts, _nrms = B.surface_path(bv, ctrl, 0.003 + width / 2, smooth=8, post=2)
    o = tube(B, pts, width / 2, name)
    B.set_single_material(o, mat(B, "chain_gold", "#dcb454", rough=0.22, metal=1.0))
    B.skin_from_body(o, arm, B.body_kd(ctx["body"], arm, ("spine_03", "neck_01", "clavicle_l", "clavicle_r")))
    o["keep_res"] = True
    return o


def wrist_frame(ctx, side="l", at=0.93):
    arm = ctx["arm"]
    h = B_bone(arm, f"lowerarm_{side}", "head")
    t = B_bone(arm, f"lowerarm_{side}", "tail")
    return h.lerp(t, at), (t - h).normalized()


def B_bone(arm, name, which):
    b = arm.data.bones[name]
    return arm.matrix_world @ (b.head_local if which == "head" else b.tail_local)


def wrist_radius(ctx, side, c, axis):
    body = ctx["body"]
    names = {g.index: g.name for g in body.vertex_groups}
    best = 0.0
    for v in body.data.vertices:
        co = body.matrix_world @ v.co
        d = co - c
        along = d.dot(axis)
        if abs(along) > 0.012:
            continue
        rad = (d - axis * along).length
        if rad < 0.06 and any(names.get(g.group, "").startswith(("lowerarm_" + side, "hand_" + side)) for g in v.groups):
            best = max(best, rad)
    return best or 0.028


def bangles(B, ctx, side="l", colors=("#b3121f", "#d4a73c", "#0e6b3a", "#d4a73c", "#b3121f")):
    c, axis = wrist_frame(ctx, side, 0.9)
    R = wrist_radius(ctx, side, c, axis) + 0.006
    objs = []
    for k, col in enumerate(colors):
        o = torus(B, f"bangle_{side}{k}", c - axis * (0.0065 * k) + Vector((0, 0, -0.004 * k)), axis, R, 0.0022,
                  18, 4)
        gold = col.lower() == "#d4a73c"
        B.set_single_material(o, mat(B, f"bangle_{col[1:]}", col, rough=0.2 if gold else 0.12,
                                     metal=1.0 if gold else 0.0))
        objs.append(o)
    o = join(B, objs, f"bangles_{side}")
    B.rigid(o, ctx["arm"], f"lowerarm_{side}")
    o["keep_res"] = True
    return o


def wristwatch(B, ctx, side="l", strap_hex="#2b2420", face_hex="#e9e4d8", metal=False):
    c, axis = wrist_frame(ctx, side, 0.86)
    R = wrist_radius(ctx, side, c, axis) + 0.002
    band = torus(B, f"watch_band_{side}", c, axis, R, 0.004, 18, 4)
    B.set_single_material(band, mat(B, "watch_strap", strap_hex, rough=0.35 if metal else 0.6,
                                    metal=0.9 if metal else 0.0))
    # dial on the back of the wrist (outward = away from the body's centre line)
    out = Vector((c.x, 0, 0)).normalized() if abs(c.x) > 1e-3 else Vector((1, 0, 0))
    out = (out - axis * out.dot(axis)).normalized()
    dial = cylinder(B, f"watch_dial_{side}", c + out * (R - 0.001), c + out * (R + 0.006), 0.014, 0.013, 14)
    B.set_single_material(dial, mat(B, "watch_dial", face_hex, rough=0.25, metal=0.6))
    o = join(B, [band, dial], f"watch_{side}")
    B.rigid(o, ctx["arm"], f"lowerarm_{side}")
    o["keep_res"] = True
    return o


def hold_right(B, ctx, twist=0.0, bend=0.0, upper=(-0.14, -0.2, -1.0), fore=(0.28, -1.0, 0.5)):
    hold = B.hold_pose(ctx["arm"], "r", Vector(upper), Vector(fore), twist, bend)
    ctx["spec"]["_hold"] = hold
    ctx["spec"]["grip"] = {"r": 1.0}
    return hold


def prop_in_hand(B, ctx, obj, hold, up_offset=0.0, palm_offset=0.035, along=0.5):
    """obj is modelled upright with its grip centre at the origin; place it in the posed right hand."""
    arm = ctx["arm"]
    m_ha, L = B.posed_hand_matrix(arm, hold, "r")
    rest = arm.matrix_world @ arm.data.bones["hand_r"].matrix_local
    _h, _f, _t, palm_rest = B.hand_frame(arm, "r")
    rot = m_ha.to_quaternion() @ rest.to_quaternion().inverted()
    palm = rot @ palm_rest
    centre = m_ha @ Vector((0, L * along, 0)) + palm * palm_offset + Vector((0, 0, up_offset))
    obj.data.transform(Matrix.Translation(centre))
    B.pose_prop_to_rest(obj, arm, hold, "r")
    B.rigid(obj, arm, "hand_r")
    obj["keep_res"] = True
    return obj


def bag_box(B, ctx, name, size, centre, material, bevel=0.03, allowed=("pelvis", "spine_01", "spine_02", "spine_03"),
            snug=None, bvh=None, gap=0.012):
    """snug: direction the bag sits along from the body (e.g. BACK); centre is then pushed to touch."""
    if snug is not None:
        far = centre + snug * 0.8
        loc, _n = B.surface_hit(bvh or ctx["bvh"], far, -snug, 1.6)
        if loc is not None:
            half = abs(Vector(size).dot(Vector((abs(snug.x), abs(snug.y), abs(snug.z))))) / 2
            centre = centre.copy()
            if abs(snug.y) > 0.5:
                centre.y = loc.y + snug.y * (half + gap)
            elif abs(snug.x) > 0.5:
                centre.x = loc.x + snug.x * (half + gap)
    o = B.rounded_box(size, name, bevel=bevel)
    o.data.transform(Matrix.Translation(centre))
    B.set_single_material(o, material)
    B.skin_from_body(o, ctx["arm"], B.body_kd(ctx["body"], ctx["arm"], allowed))
    return o


# --------------------------------------------------------------------------- 1. techie

def techie_post(ctx, B):
    arm = ctx["arm"]
    top_key = "male_casualsuit02"
    top = ctx["parts"][top_key]

    def pocket(out, pos, nrm, face, region):
        # kangaroo pocket seam + ribbed hem/cuffs, slightly darker
        import numpy as np
        sel = region == 0
        z = pos[..., 2]
        pz = B.bone_head(arm, "pelvis").z
        front = pos[..., 1] < -0.02
        edge = (np.abs(np.abs(pos[..., 0]) - (0.12 - (z - pz - 0.02) * 0.35)) < 0.004) & (z > pz + 0.02) & (z < pz + 0.17)
        topline = (np.abs(z - (pz + 0.17)) < 0.003) & (np.abs(pos[..., 0]) < 0.075)
        m = sel & front & (edge | topline)
        out[m, :3] *= 0.55
        rib = sel & (z < pz + 0.005)
        out[rib, :3] *= 0.8

    garment_texture(ctx, B, top_key, {"top": (B.pat_solid("#2a2c31"), 0.6, 9)}, pocket, name="hoodie")
    tv = region_verts(B, top, arm, "top")
    inflate(top, tv, 0.007)
    bv = cloth_bvh(B, ctx, [top_key])
    # hood lying on the back: a soft pouch below the nape plus a rolled collar
    n = B.bone_head(arm, "neck_01")
    loc, _nn = B.surface_hit(bv, Vector((0, 0.8, n.z - 0.07)), Vector((0, -1, 0)), 1.6)
    by = loc.y if loc is not None else n.y + 0.08
    pouch = sphere(B, "hood_pouch", Vector((0, by + 0.012, n.z - 0.085)), (0.13, 0.04, 0.1), 14, 8)
    import bmesh
    bm = bmesh.new()
    ring = []
    nu, nv = 16, 6
    # hood collar: only round the sides and back of the neck (the front stays open like a real hood)
    for i in range(nu):
        a = math.radians(62 + (298 - 62) * i / (nu - 1))
        row = []
        for j in range(nv):
            b = 2 * math.pi * j / nv
            R = 0.074 + 0.018 * math.cos(b)
            cx, cy = R * math.sin(a), n.y + 0.012 - R * math.cos(a) * 0.95
            cz = n.z - 0.045 + 0.018 * math.sin(b) - 0.02 * max(0, -math.cos(a))
            row.append(bm.verts.new((cx, cy, cz)))
        ring.append(row)
    for i in range(nu - 1):
        for j in range(nv):
            bm.faces.new((ring[i][j], ring[i + 1][j], ring[i + 1][(j + 1) % nv], ring[i][(j + 1) % nv]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    col = B.mesh_from_bm(bm, "hood_collar")
    hood = join(B, [pouch, col], "hood")
    B.push_outside(hood, bv, 0.006)
    hood_mat = mat(B, "hoodie_hood", "#2a2c31", rough=0.95)
    B.set_single_material(hood, hood_mat)
    B.skin_from_body(hood, arm, B.body_kd(ctx["body"], arm, ("spine_03", "neck_01", "spine_02")))
    hood["keep_res"] = True
    # drawstrings
    white = mat(B, "hoodie_string", "#e9e9e6", rough=0.8)
    s3 = B.bone_head(arm, "spine_03")
    for sgn in (1, -1):
        # round cords hanging from the hood eyelets, with aglets (r2: were flat floating bars)
        side = 'l' if sgn > 0 else 'r'
        ctrl = [Vector((sgn * 0.034, -0.3, n.z - 0.07)), Vector((sgn * 0.037, -0.3, n.z - 0.13)),
                Vector((sgn * 0.041, -0.3, n.z - 0.2))]
        pts, _d = radial_path(B, ctx, bv, B.polyline(ctrl, 6), 0.0045)
        cord = tube(B, pts, 0.0026, f"string_{side}", sides=6)
        tip = tube(B, [pts[-1], pts[-1] + Vector((0, 0, -0.022))], 0.0032, f"aglet_{side}", sides=6)
        B.set_single_material(cord, white)
        B.set_single_material(tip, mat(B, "hoodie_aglet", "#c9ccd0", rough=0.35, metal=0.6))
        for o in (cord, tip):
            B.skin_from_body(o, arm, B.body_kd(ctx["body"], arm, ("spine_03",)))
            o["keep_res"] = True
    # Devfolio logo (official white wordmark + blue badge), centre chest
    img, aspect = B.logo_image("devfolio_white.png", "devfolio")
    w = 0.17
    lz = n.z - 0.235
    B.skin_from_body(B.decal(bv, img, "devfolio_chest", Vector((0, -0.3, lz)), w, w / aspect,
                             direction=BACK), arm, ctx["kd"])
    airpods(B, ctx)
    # laptop sling: strap right shoulder -> across chest -> left hip; bag behind left hip
    pz = B.bone_head(arm, "pelvis").z
    cr = B.bone_tail(arm, "clavicle_r")
    strap_mat = mat(B, "sling_strap", "#1c1d20", rough=0.7)
    ctrl = [Vector((cr.x * 0.6, cr.y + 0.04, cr.z + 0.07)), Vector((cr.x * 0.66, -0.2, s3.z + 0.02)),
            Vector((cr.x * 1.02, -0.12, pz + 0.12)), Vector((cr.x * 1.1, 0.02, pz + 0.04)), Vector((cr.x * 1.0, 0.14, pz + 0.04))]
    strap(B, ctx, ctrl, 0.032, "sling_strap_front", strap_mat, bvh=bv, offset=0.011, thick=0.004,
          buckle_at=(0.3,))
    ctrl_b = [Vector((cr.x * 0.6, cr.y + 0.04, cr.z + 0.07)), Vector((cr.x * 0.7, 0.2, s3.z + 0.0)),
              Vector((cr.x * 0.95, 0.15, pz + 0.12)), Vector((cr.x * 0.95, 0.14, pz + 0.04))]
    strap(B, ctx, ctrl_b, 0.032, "sling_strap_back", strap_mat, bvh=bv, offset=0.011, thick=0.004)
    bag_mat = mat(B, "sling_bag", "#23262b", rough=0.75)
    bag_box(B, ctx, "sling_bag", (0.33, 0.07, 0.25), Vector((cr.x * 0.55, 0.2, pz - 0.05)), bag_mat, snug=BACK,
            bvh=bv)


# --------------------------------------------------------------------------- 2. corporate

def id_card_image(B, ctx):
    """Employee ID card face: colour band, photo (the character's own portrait), name, barcode.
    Deliberately generic (no company brand)."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 216, 340
    im = Image.new("RGB", (W, H), (247, 247, 244))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 58), fill=(31, 79, 163))
    d.rectangle((0, H - 16, W, H), fill=(31, 79, 163))
    d.ellipse((W // 2 - 9, 12, W // 2 + 9, 30), fill=(247, 247, 244))
    font_dir = "/usr/share/fonts/truetype/dejavu/"
    try:
        f_big = ImageFont.truetype(font_dir + "DejaVuSans-Bold.ttf", 24)
        f_small = ImageFont.truetype(font_dir + "DejaVuSans.ttf", 15)
    except OSError:
        f_big = f_small = ImageFont.load_default()
    portrait = str(blr_paths.CHARS_DIR / "out" / "corporate.webp")
    box = (48, 70, W - 48, 70 + 130)
    if os.path.exists(portrait):
        ph = Image.open(portrait).convert("RGB").resize((box[2] - box[0], box[3] - box[1]))
        im.paste(ph, box[:2])
    else:
        d.rectangle(box, fill=(200, 205, 212))
    d.rectangle(box, outline=(120, 120, 120), width=2)
    d.text((W // 2, 222), "PRIYA R", font=f_big, fill=(20, 20, 24), anchor="mm")
    d.text((W // 2, 250), "EMPLOYEE  #20417", font=f_small, fill=(70, 70, 76), anchor="mm")
    import random as _r
    rr = _r.Random(4)
    x = 36
    while x < W - 36:
        w = rr.choice((1, 2, 3))
        d.rectangle((x, 272, x + w - 1, 308), fill=(25, 25, 25))
        x += w + rr.choice((1, 2, 3))
    path = os.path.join(ctx["work"], "id_card.png")
    im.save(path)
    return B.load_image(path, "img_id_card")


def corporate_pre(ctx, B):
    """Blouse from the elegant suit (skirt removed) over the casual suit's trousers (tee removed)."""
    arm = ctx["arm"]
    pz = B.bone_head(arm, "pelvis").z

    def dominance(wts):
        bot = sum(sum(v for k, v in w.items() if k in B.BOTTOM_BONES) for w in wts)
        top = sum(sum(v for k, v in w.items() if k in B.TOP_BONES) for w in wts)
        return top, bot

    def skirt(c, wts):
        top, bot = dominance(wts)
        return c.z < pz - 0.06 or (bot > top and c.z < pz + 0.0)

    def tee(c, wts):
        top, bot = dominance(wts)
        return c.z > pz + 0.035 or (top > bot and c.z > pz - 0.02)

    B.delete_faces(ctx["parts"]["female_elegantsuit01"], skirt)
    B.delete_faces(ctx["parts"]["female_casualsuit01"], tee)


def corporate_post(ctx, B):
    arm = ctx["arm"]
    blouse_key = "female_elegantsuit01"
    pants_key = "female_casualsuit01"
    garment_texture(ctx, B, blouse_key, {"top": (B.pat_solid("#7b2336"), 0.75, 6),
                                         "bottom": (B.pat_solid("#7b2336"), 0.75, 6)}, name="corporate_blouse")
    garment_texture(ctx, B, pants_key, {
        "top": (B.pat_leg_stripes("#f1f0ea", "#151515", 0.0125, duty=0.22), 0.5),
        "bottom": (B.pat_leg_stripes("#f1f0ea", "#151515", 0.0125, duty=0.22), 0.5),
    }, name="corporate_trousers")
    blouse = ctx["parts"][blouse_key]
    pz = B.bone_head(arm, "pelvis").z
    # blouse hem sits over the trouser waistband
    hem = [v.index for v in blouse.data.vertices if (blouse.matrix_world @ v.co).z < pz + 0.05]
    inflate(blouse, hem, 0.006)
    garment_texture(ctx, B, "shoes04", {"top": (B.pat_solid("#121212"), 0.6), "bottom": (B.pat_solid("#121212"), 0.6)},
                    name="corporate_shoes")
    # block heels under each heel
    black = mat(B, "heel_black", "#101010", rough=0.35)
    for s in ("l", "r"):
        f = B.bone_head(arm, f"foot_{s}")
        h = cylinder(B, f"heel_{s}", Vector((f.x, f.y + 0.035, 0.0)), Vector((f.x, f.y + 0.03, 0.045)), 0.009, 0.013, 8)
        B.set_single_material(h, black)
        B.rigid(h, arm, f"foot_{s}")
    bv = cloth_bvh(B, ctx, [blouse_key])
    s3 = B.bone_head(arm, "spine_03")
    n = B.bone_head(arm, "neck_01")
    # ID lanyard: one loop round the back of the neck down to the card clip
    ncx, ncy, nrx, nry = slice_ring(ctx, n.z + 0.01, band=0.012, xmax=0.12)
    card_z = s3.z - 0.12
    loc, _nrm, _i, _d = bv.ray_cast(Vector((0, -0.6, card_z)), Vector((0, 1, 0)), 1.0)
    cy = (loc.y if loc else -0.12) - 0.01
    ctrl = [Vector((0.012, cy, card_z + 0.05)), Vector((0.035, cy, s3.z)), Vector((nrx + 0.005, ncy - 0.01, n.z - 0.01)),
            Vector((nrx * 0.7, ncy + nry + 0.01, n.z + 0.0)), Vector((0.0, ncy + nry + 0.015, n.z - 0.005)),
            Vector((-nrx * 0.7, ncy + nry + 0.01, n.z + 0.0)), Vector((-nrx - 0.005, ncy - 0.01, n.z - 0.01)),
            Vector((-0.035, cy, s3.z)), Vector((-0.012, cy, card_z + 0.05))]
    blue = mat(B, "lanyard_blue", "#1f4fa3", rough=0.7)
    strap(B, ctx, ctrl, 0.016, "lanyard", blue, offset=0.006, bvh=bv, per=5, thick=0.0014, sides=6,
          allowed=("spine_02", "spine_03", "neck_01"), radial=True)
    clip = B.rounded_box((0.014, 0.006, 0.02), "id_clip", bevel=0.002, segs=1)
    clip.data.transform(Matrix.Translation(Vector((0, cy - 0.002, card_z + 0.05))))
    B.set_single_material(clip, mat(B, "id_clip_metal", "#b9bcc0", rough=0.3, metal=0.8))
    card = B.rounded_box((0.054, 0.003, 0.085), "id_card", bevel=0.002, segs=1)
    card.data.transform(Matrix.Translation(Vector((0, cy - 0.003, card_z))))
    B.set_single_material(card, B.mat_principled("id_card_print", image=id_card_image(B, ctx), rough=0.3))
    for o in (clip, card):
        B.skin_from_body(o, arm, B.body_kd(ctx["body"], arm, ("spine_02", "spine_03")))
        o["keep_res"] = True
    studs(B, ctx)
    scalp_under(B, ctx)
    bindi(B, ctx, color="#7d1020", r=0.0026)
    gold_chain(B, ctx, [blouse_key], drop=0.05, width=0.0018, name="chain_thin")
    wristwatch(B, ctx, "l", strap_hex="#c9a35a", face_hex="#f2efe8", metal=True)
    # tote on the right shoulder
    cr = B.bone_tail(arm, "clavicle_r")
    tan = mat(B, "tote_leather", "#2e1f18", rough=0.45)
    strap(B, ctx, [Vector((cr.x * 0.65, cr.y - 0.03, cr.z + 0.06)), Vector((cr.x * 0.95, -0.1, s3.z - 0.1)),
                   Vector((-0.2, -0.05, pz + 0.12))], 0.022, "tote_strap_f", tan, bvh=bv, per=5, offset=0.006)
    strap(B, ctx, [Vector((cr.x * 0.65, cr.y + 0.03, cr.z + 0.06)), Vector((cr.x * 0.95, 0.12, s3.z - 0.1)),
                   Vector((-0.2, 0.12, pz + 0.12))], 0.022, "tote_strap_b", tan, bvh=bv, per=5, offset=0.006)
    bag_box(B, ctx, "tote_bag", (0.07, 0.34, 0.3), Vector((-0.22, 0.05, pz - 0.05)), tan, bevel=0.02,
            allowed=("pelvis", "spine_01", "spine_02"), snug=Vector((-1, 0, 0)), bvh=bv)


# --------------------------------------------------------------------------- 3. college girl

def kurti_hem(B, ctx, material, z_top, z_bot, flare=0.02):
    """Front and back skirt panels of a kurti (side slits) from the body silhouette."""
    import bmesh
    body = ctx["body"]
    arm = ctx["arm"]
    verts = torso_points(ctx)
    nz = 7
    nth = 13
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for panel, (a0, a1) in (("front", (-78, 78)), ("back", (102, 258))):
        rows = []
        for j in range(nz):
            t = j / (nz - 1)
            z = z_top + (z_bot - z_top) * t
            sl = [p for p in verts if abs(p.z - z) < 0.02 and abs(p.x) < 0.25]
            if not sl:
                sl = [Vector((0.17, 0, z)), Vector((-0.17, 0, z)), Vector((0, 0.12, z)), Vector((0, -0.12, z))]
            xs = [p.x for p in sl]
            ys = [p.y for p in sl]
            cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
            rx = (max(xs) - min(xs)) / 2 + 0.018 + flare * t
            ry = (max(ys) - min(ys)) / 2 + 0.02 + flare * t * 0.8
            row = []
            for i in range(nth):
                a = math.radians(a0 + (a1 - a0) * i / (nth - 1))
                row.append(bm.verts.new((cx + rx * math.sin(a), cy - ry * math.cos(a), z)))
            rows.append(row)
        for j in range(nz - 1):
            for i in range(nth - 1):
                f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
                for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                    lp[uvl].uv = (ii / (nth - 1), 1 - jj / (nz - 1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = B.mesh_from_bm(bm, "kurti_hem")
    sol = o.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.005
    B.apply_modifier(o, "Sol")
    B.set_single_material(o, material)
    B.skin_from_body(o, arm, B.body_kd(body, arm, ("pelvis", "thigh_l", "thigh_r", "spine_01")), k=24)
    return o


def pattern_image(B, ctx, pat, name, size=512, scale=(0.6, 0.35)):
    """Flat texture of a pattern for procedural garments (u around, v down)."""
    import numpy as np
    u, v = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size))
    ang = (u - 0.5) * math.pi * 1.6
    pos = np.stack([np.sin(ang) * 0.16, -np.cos(ang) * 0.16, (1 - v) * scale[1]], -1).reshape(-1, 3)
    rgb = pat(pos, pos).reshape(size, size, 3)
    img = np.concatenate([rgb, np.ones((size, size, 1), np.float32)], -1)
    path = os.path.join(ctx["work"], f"{name}.png")
    B.np_to_png(img, path)
    return B.load_image(path, name)


def drink_girl(B, ctx):
    hold = hold_right(B, ctx, twist=0.0)
    glass = B.lathe([(0.032, 0.0), (0.032, 0.002), (0.004, 0.006), (0.003, 0.085), (0.02, 0.098), (0.036, 0.13),
                     (0.037, 0.17), (0.032, 0.2)], 16, "wine_glass", cap_bottom=True, cap_top=False)
    glass_m = mat(B, "wine_glass", "#dfe8ee", rough=0.1, alpha=0.35)
    B.set_single_material(glass, glass_m)
    wine = B.lathe([(0.0, 0.1), (0.021, 0.103), (0.032, 0.128), (0.0335, 0.145)], 14, "wine", cap_bottom=False,
                   cap_top=True)
    B.set_single_material(wine, mat(B, "red_wine", "#5e0d1c", rough=0.2))
    o = join(B, [glass, wine], "wine_glass")
    o.data.transform(Matrix.Translation(Vector((0, 0, -0.07))))
    return prop_in_hand(B, ctx, o, hold, palm_offset=0.03, along=0.55)


def cut_ponytail(ctx, B):
    """Remove the hanging tail of the ponytail01 shell (a braid replaces it)."""
    shell = ctx["parts"]["ponytail01"]
    head = B.bone_head(ctx["arm"], "head")

    def tail(c, _w):
        return c.z < head.z + 0.035 and c.y > head.y + 0.025

    B.delete_faces(shell, tail)


def braid(B, ctx, hex_color="#15100d", length=0.42):
    """Plaited braid from the nape down the back: alternating tilted lobes along the back surface."""
    arm = ctx["arm"]
    head = B.bone_head(arm, "head")
    shell = ctx["parts"]["ponytail01"]
    vs = [shell.matrix_world @ v.co for v in shell.data.vertices]
    back = max(vs, key=lambda p: p.y if p.z < head.z + 0.06 else -9)
    start = Vector((0.0, back.y - 0.004, min(back.z, head.z + 0.04)))
    keys = [k for k in ctx["parts"] if k.startswith("female_") or k.startswith("male_")]
    bv = cloth_bvh(B, ctx, keys)
    lobes = []
    n = int(length / 0.026)
    pts = []
    for i in range(n + 1):
        z = start.z - length * i / n
        loc, nrm, _i, _d = bv.ray_cast(Vector((0, 0.6, z)), Vector((0, -1, 0)), 1.0)
        y = (loc.y + 0.02) if loc is not None and z < head.z - 0.03 else start.y + 0.012 * i / max(n, 1)
        pts.append(Vector((0.0, max(y, start.y - 0.02), z)))
    for i in range(1, len(pts) - 1):
        pts[i] = (pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4
    for i, p in enumerate(pts[:-1]):
        t = i / max(n - 1, 1)
        sc = 1.0 - 0.42 * t
        sgn = 1 if i % 2 == 0 else -1
        lobe = sphere(B, f"braid_lobe{i}", Vector((0, 0, 0)), (0.0165 * sc, 0.012 * sc, 0.021 * sc), 10, 6)
        lobe.data.transform(Matrix.Translation(p + Vector((sgn * 0.006 * sc, 0, 0))) @
                            Matrix.Rotation(math.radians(28 * sgn), 4, "Y"))
        lobes.append(lobe)
    tuft = B.lathe([(0.009, 0.0), (0.012, -0.02), (0.006, -0.05), (0.001, -0.07)], 8, "braid_tuft", cap_bottom=False)
    tuft.data.transform(Matrix.Translation(pts[-1] + Vector((0, 0, 0.012))))
    tie = torus(B, "braid_tie", pts[-1] + Vector((0, 0, 0.012)), Vector((0, 0, 1)), 0.0085, 0.0025, 10, 4)
    B.set_single_material(tie, mat(B, "braid_tie", "#8c1f3a", rough=0.6))
    o = join(B, lobes + [tuft], "braid")
    B.set_single_material(o, mat(B, "hair_braid", hex_color, rough=0.42))
    o = join(B, [o, tie], "braid")
    hz = head.z

    def wfn(co):
        t = min(1.0, max(0.0, (hz + 0.02 - co.z) / 0.16))
        u = min(1.0, max(0.0, (hz - 0.14 - co.z) / 0.2))
        return {"head": 1.0 - t, "neck_01": t * (1 - u), "spine_03": t * u}

    set_weights(o, arm, wfn)
    B.attach(o, arm)
    o["keep_res"] = True
    return o


def girl_post(ctx, B):
    arm = ctx["arm"]
    key = "female_casualsuit01"
    kurti = B.pat_block_print("#d59a2c", "#8c1f3a", "#12706e", 0.045)
    scalp_under(B, ctx)
    garment_texture(ctx, B, key, {"top": (kurti, 0.55, 9)}, name="girl_outfit")
    pz = B.bone_head(arm, "pelvis").z
    img = pattern_image(B, ctx, kurti, "kurti_print")
    km = B.mat_principled("kurti_cloth", image=img, rough=0.9)
    kurti_hem(B, ctx, km, pz + 0.04, pz - 0.16)
    braid(B, ctx)
    jhumkas(B, ctx)
    bindi(B, ctx)
    nose_stud(B, ctx, "l")
    gold_chain(B, ctx, [key], drop=0.075, width=0.0022)
    bangles(B, ctx, "l")
    drink_girl(B, ctx)


# --------------------------------------------------------------------------- 4. college guy

def kingfisher_bottle(B, ctx):
    """650 ml bottle textured with the official product shot (kingfisherdrinks.com)."""
    from PIL import Image
    src = Image.open(os.path.join(B.LOGO_DIR, "KINGFISHER_650ml_BOTTLE-no-shadow-1.png")).convert("RGBA")
    bb = src.getbbox()
    src = src.crop(bb)
    w, h = src.size
    path = os.path.join(ctx["work"], "kingfisher_bottle.png")
    canvas = Image.new("RGBA", (256, 1024), (0, 0, 0, 0))
    canvas.paste(src.resize((256, 1024), Image.LANCZOS), (0, 0))
    canvas.convert("RGB").save(path)
    img = B.load_image(path, "img_kingfisher_bottle")
    H = 0.29
    rmax = 0.0385
    prof = [(0.034, 0.0), (0.0385, 0.006), (0.0385, 0.16), (0.036, 0.185), (0.024, 0.215), (0.0145, 0.24),
            (0.013, 0.275), (0.0145, 0.28), (0.0145, 0.29)]

    def uv(th, z, r):
        x = 0.5 + 0.5 * (r * math.sin(th)) / rmax * (1.0 if math.cos(th) <= 0 else 0.97)
        return (x, z / H)
    b = B.lathe(prof, 16, "kingfisher_bottle", uv_fn=uv, cap_top=True)
    B.set_single_material(b, B.mat_principled("img_kingfisher_bottle", image=img, rough=0.25))
    b.data.transform(Matrix.Translation(Vector((0, 0, -0.1))))
    return b


def backpack(B, ctx, bv, name, size, color, trim_hex, strap_w=0.045, drop=0.0, logo=None):
    """Padded backpack: body + front pocket + top handle, shoulder straps anchored on the pack
    top and bottom corners, sliders on the front."""
    arm = ctx["arm"]
    s2 = B.bone_head(arm, "spine_02")
    s3 = B.bone_head(arm, "spine_03")
    pz = B.bone_head(arm, "pelvis").z
    loc, _n, _i, _d = bv.ray_cast(Vector((0, 0.6, s2.z)), Vector((0, -1, 0)), 1.0)
    back_y = loc.y if loc else 0.12
    w, d, h = size
    cy = back_y + d / 2 + 0.012
    cz = s2.z + 0.03 - drop
    body_m = mat(B, name + "_fabric", color, rough=0.8)
    trim = mat(B, name + "_trim", trim_hex, rough=0.7)
    # padded strap with stitched edges (texture across the width)
    webbing = B.mat_principled(name + "_webbing", image=stripe_image(
        B, ctx, name + "_webbing", trim_hex, [(0.0, 0.06, "#0d0d0d"), (0.12, 0.14, "#4a4a4a"), (0.86, 0.88, "#4a4a4a"),
                                              (0.94, 1.0, "#0d0d0d")]), rough=0.7)
    allowed = ("pelvis", "spine_01", "spine_02", "spine_03")
    pack = bag_box(B, ctx, name, size, Vector((0, cy, cz)), body_m, bevel=min(0.05, d * 0.4), allowed=allowed)
    pocket = bag_box(B, ctx, name + "_pocket", (w * 0.72, 0.05, h * 0.42), Vector((0, cy + d / 2 + 0.012, cz - h * 0.2)),
                     body_m, bevel=0.018, allowed=allowed)
    handle = B.lathe([(0.006, 0.0), (0.006, 0.07)], 6, name + "_handle", cap_top=True)
    handle.data.transform(Matrix.Translation(Vector((0, cy - d * 0.2, cz + h / 2 - 0.01))) @
                          Matrix.Rotation(math.radians(90), 4, "Y") @ Matrix.Translation(Vector((0, 0, -0.035))))
    B.set_single_material(handle, trim)
    B.skin_from_body(handle, arm, B.body_kd(ctx["body"], arm, allowed))
    for sgn in (1, -1):
        c = B.bone_tail(arm, "clavicle_l" if sgn > 0 else "clavicle_r")
        top = Vector((sgn * w * 0.28, cy - d / 2 + 0.005, cz + h / 2 - 0.03))
        # r6: strap rides mid-trapezius and down the pec, not over the deltoid/arm
        ctrl = [top, Vector((c.x * 0.58, c.y + 0.03, c.z + 0.075)), Vector((c.x * 0.62, -0.2, s3.z + 0.02)),
                Vector((sgn * 0.12, -0.2, s3.z - 0.12)), Vector((sgn * 0.155, -0.06, pz + 0.16)),
                Vector((sgn * w * 0.42, cy - d / 2 + 0.005, cz - h / 2 + 0.04))]
        strap(B, ctx, ctrl, strap_w, f"{name}_strap_{sgn}", webbing, bvh=bv, offset=0.011, thick=0.009,
              buckle_at=(0.62,))
    if logo is not None:
        img, aspect = logo
        pb = B.bvh_of([pack])
        lw = w * 0.78
        B.skin_from_body(B.decal(pb, img, name + "_logo", Vector((0, cy + 0.6, cz + h * 0.08)), lw, lw / aspect,
                                 direction=FWD), arm, B.body_kd(ctx["body"], arm, allowed))
    return pack, pocket


def guy_post(ctx, B):
    arm = ctx["arm"]
    key = "male_casualsuit03"
    garment_texture(ctx, B, key, {"top": (B.pat_check("#d9d5cb", "#34435e", "#7c8491", 0.05), 0.8)},
                    name="guy_shirt")
    bv = cloth_bvh(B, ctx, [key])
    backpack(B, ctx, bv, "backpack", (0.3, 0.14, 0.42), "#2f3a48", "#262b33")
    moustache(B, ctx, color="#1a1411", width=0.062, thick=0.0056, droop=0.01)
    hold = hold_right(B, ctx, upper=(-0.12, -0.05, -1.0), fore=(0.18, -0.8, -0.6))
    prop_in_hand(B, ctx, kingfisher_bottle(B, ctx), hold, palm_offset=0.03, along=0.5)


# --------------------------------------------------------------------------- 5. swiggy rider

def swiggy_marks(B, ctx):
    """Mono-white versions of the official 2024 Swiggy logo: the pin (white glyph of the app
    icon, without the squircle) and the pin + wordmark lockup."""
    import numpy as np
    from PIL import Image
    src = Image.open(os.path.join(B.LOGO_DIR, "Swiggy_Logo_2024.webp")).convert("RGBA")
    a = np.asarray(src).astype(np.float32) / 255
    split = 400
    icon, word = a[:, :split].copy(), a[:, split:].copy()
    whiteish = (icon[..., 0] > 0.8) & (icon[..., 1] > 0.8) & (icon[..., 2] > 0.8) & (icon[..., 3] > 0.5)
    pin = np.zeros_like(icon)
    pin[whiteish] = 1.0
    word_w = np.zeros_like(word)
    word_w[..., :3] = 1.0
    word_w[..., 3] = word[..., 3]

    def crop(arr):
        im = Image.fromarray((arr * 255).astype(np.uint8), "RGBA")
        return im.crop(im.getbbox())

    pin_im, word_im = crop(pin), crop(word_w)
    gap = int(pin_im.height * 0.25)
    wh = int(pin_im.height * 0.62)
    word_im = word_im.resize((int(word_im.width * wh / word_im.height), wh), Image.LANCZOS)
    lock = Image.new("RGBA", (pin_im.width + gap + word_im.width, pin_im.height), (0, 0, 0, 0))
    lock.alpha_composite(pin_im, (0, 0))
    lock.alpha_composite(word_im, (pin_im.width + gap, (pin_im.height - wh) // 2 + int(wh * 0.08)))
    out = {}
    for name, im in (("swiggy_pin", pin_im), ("swiggy_lockup", lock)):
        pad = int(max(im.size) * 0.05)
        c = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
        c.alpha_composite(im, (pad, pad))
        c.thumbnail((512, 512), Image.LANCZOS)
        path = os.path.join(ctx["work"], f"logo_{name}.png")
        c.save(path)
        out[name] = (B.load_image(path, f"logo_{name}"), c.width / c.height)
    return out


def polo_collar(B, ctx, color_mat):
    """Folded polo collar round the neckline, open at the placket."""
    import bmesh
    arm = ctx["arm"]
    n = B.bone_head(arm, "neck_01")
    z0 = n.z - 0.035
    cx, cy, rx, ry = slice_ring(ctx, z0 + 0.02, band=0.012, xmax=0.12)
    prof = [(0.006, 0.0), (0.01, 0.03), (0.022, 0.024), (0.034, -0.008)]
    nth, a0, a1 = 26, 16, 344
    bm = bmesh.new()
    rows = []
    for dr, dz in prof:
        row = []
        for i in range(nth):
            ang = math.radians(a0 + (a1 - a0) * i / (nth - 1))
            row.append(bm.verts.new((cx + (rx + dr) * math.sin(ang), cy - (ry + dr) * math.cos(ang), z0 + dz)))
        rows.append(row)
    for j in range(len(rows) - 1):
        for i in range(nth - 1):
            bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = B.mesh_from_bm(bm, "polo_collar")
    sol = o.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.003
    B.apply_modifier(o, "Sol")
    B.set_single_material(o, color_mat)
    B.skin_from_body(o, arm, B.body_kd(ctx["body"], arm, ("spine_03", "neck_01")))
    o["keep_res"] = True
    return o


def head_cap(B, ctx, name, material, offset, above_eye, slope):
    """Copy of the body's scalp above a plane (front edge `above_eye` over the eyes, dipping `slope` m per m
    toward the nape), pushed out along the normals: hugs the real skull (beanie, scalp under-layer)."""
    import bmesh
    import bpy
    body = ctx["body"]
    eye, _w = eye_centre(ctx)
    mw = body.matrix_world
    vs = [mw @ v.co for v in body.data.vertices]
    front_y = min(v.y for v in vs if v.z > eye.z)

    def cut_z(y):
        return eye.z + above_eye - slope * (y - front_y)

    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.transform(mw)
    keep_head = {v for v in bm.verts if v.co.z >= cut_z(v.co.y) and abs(v.co.x) < 0.14}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(v in keep_head for v in f.verts)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    # snap the stair-stepped rim of whole faces onto the cut plane for a clean edge
    for v in bm.verts:
        if v.is_boundary and abs(v.co.x) < 0.135:
            v.co.z = min(v.co.z, cut_z(v.co.y) - 0.002)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * offset
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    B.link(o)
    me.materials.append(material)
    me.shade_smooth()
    B.rigid(o, ctx["arm"], "head")
    return o, cut_z


def trim_above(ctx, obj_name, cut_z, margin=0.0):
    """Delete faces of an arm child whose centre is above the cap plane (hair under a beanie)."""
    import bmesh
    for o in ctx["arm"].children:
        if o.type != "MESH" or not (o.name == obj_name or o.name.endswith("." + obj_name)):
            continue
        mw = o.matrix_world
        bm = bmesh.new()
        bm.from_mesh(o.data)
        kill = [f for f in bm.faces if (lambda c: c.z > cut_z(c.y) - margin)(mw @ f.calc_center_median())]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bm.to_mesh(o.data)
        bm.free()


def beanie(B, ctx, shell_key, hex_color="#2b2d33", cuff_hex="#1f2126"):
    """Knit beanie hugging the skull, with a turned-up cuff; the hair under it is trimmed away."""
    knit = mat(B, "beanie_knit", hex_color, rough=1.0)
    cuff = mat(B, "beanie_cuff", cuff_hex, rough=1.0)
    o, cut_z = head_cap(B, ctx, "beanie", knit, 0.013, 0.06, 0.25)
    o.data.materials.append(cuff)
    mw = o.matrix_world
    for poly in o.data.polygons:
        c = mw @ poly.center
        if c.z - cut_z(c.y) < 0.035:
            poly.material_index = 1
    for v in o.data.vertices:
        c = mw @ v.co
        if c.z - cut_z(c.y) < 0.035:
            v.co += v.normal * 0.004
    trim_above(ctx, "hair_cards", cut_z, margin=0.004)
    trim_above(ctx, shell_key, cut_z, margin=0.004)
    o["keep_res"] = True
    return o


def scalp_under(B, ctx, hex_color="#120d0b"):
    """Dark scalp layer just over the skin under long hair, so partings never show bright skin."""
    o, _cut = head_cap(B, ctx, "scalp_under", mat(B, "scalp_under", hex_color, rough=0.9), 0.0015, 0.085, 0.9)
    return o


def swiggy_post(ctx, B):
    import numpy as np
    arm = ctx["arm"]
    key = "male_casualsuit04"
    n = B.bone_head(arm, "neck_01")
    s3 = B.bone_head(arm, "spine_03")

    def placket(out, pos, nrm, face, region):
        top = region == 0
        x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
        front = y < -0.03
        z1, z0 = n.z - 0.03, n.z - 0.17
        dark = B.srgb("#c85f0d")
        edge = top & front & (z < z1) & (z > z0) & (np.abs(np.abs(x) - 0.017) < 0.0022)
        bottom = top & front & (np.abs(z - z0) < 0.0022) & (np.abs(x) < 0.017)
        out[edge | bottom, :3] = dark
        for bz in (n.z - 0.07, n.z - 0.12):
            btn = top & front & ((x ** 2 + (z - bz) ** 2) < 0.0045 ** 2)
            out[btn, :3] = B.srgb("#f1efe9")
        # chest pocket on the right chest
        px0, px1, pz0, pz1 = -0.12, -0.045, n.z - 0.215, n.z - 0.13
        box = top & front & (x > px0) & (x < px1) & (z > pz0) & (z < pz1)
        inner = (x > px0 + 0.0025) & (x < px1 - 0.0025) & (z > pz0 + 0.0025) & (z < pz1 - 0.0025)
        out[box & ~inner, :3] = dark
        out[box & inner, :3] *= 0.96

    orange = "#fc8019"
    garment_texture(ctx, B, key, {"top": (B.pat_solid(orange), 0.45, 9), "bottom": (B.pat_solid("#26292e"), 0.8)},
                    placket, name="swiggy_uniform")
    polo_collar(B, ctx, mat(B, "swiggy_collar", "#f07512", rough=0.85))
    bv = cloth_bvh(B, ctx, [key])
    marks = swiggy_marks(B, ctx)
    lock, la = marks["swiggy_lockup"]
    pin, pa = marks["swiggy_pin"]
    # left chest: logo lockup; sleeves: pin
    B.skin_from_body(B.decal(bv, lock, "swiggy_chest", Vector((0.066, -0.3, n.z - 0.15)), 0.1, 0.1 / la,
                             direction=BACK, res=12), arm, ctx["kd"])
    for s, sgn in (("l", 1), ("r", -1)):
        h = B.bone_head(arm, f"upperarm_{s}")
        t = B.bone_tail(arm, f"upperarm_{s}")
        c = h.lerp(t, 0.28)
        B.skin_from_body(B.decal(bv, pin, f"swiggy_sleeve_{s}", Vector((c.x + sgn * 0.3, c.y, c.z)), 0.062, 0.062 / pa,
                                 direction=Vector((-sgn, 0, 0)), res=6), arm,
                         B.body_kd(ctx["body"], arm, (f"upperarm_{s}",)))
    # insulated delivery backpack with reflective tape and the logo
    pack, _pocket = backpack(B, ctx, bv, "swiggy_bag", (0.42, 0.26, 0.44), orange, "#2a2a2a", strap_w=0.048,
                             drop=-0.02, logo=(lock, la))
    tape = mat(B, "reflective_tape", "#cfd3d6", rough=0.22, metal=0.35)
    bb = pack.bound_box
    ys = [pack.matrix_world @ Vector(c) for c in bb]
    cyb = (max(p.y for p in ys) + min(p.y for p in ys)) / 2
    czb = (max(p.z for p in ys) + min(p.z for p in ys)) / 2
    for k, dz in enumerate((-0.15, 0.17)):
        band = B.rounded_box((0.43, 0.27, 0.022), f"swiggy_tape_{k}", bevel=0.006, segs=1)
        band.data.transform(Matrix.Translation(Vector((0, cyb, czb + dz))))
        B.set_single_material(band, tape)
        B.skin_from_body(band, arm, B.body_kd(ctx["body"], arm, ("pelvis", "spine_01", "spine_02", "spine_03")))
        band["keep_res"] = True
    pb = B.bvh_of([pack])
    for sgn in (1, -1):
        B.skin_from_body(B.decal(pb, pin, f"swiggy_bag_side_{sgn}", Vector((sgn * 0.6, cyb, czb + 0.01)), 0.1, 0.1 / pa,
                                 direction=Vector((-sgn, 0, 0))), arm,
                         B.body_kd(ctx["body"], arm, ("pelvis", "spine_01", "spine_02", "spine_03")))
    moustache(B, ctx, color="#1a1411", width=0.064, thick=0.0058, droop=0.011)
    # r7: riders in Bengaluru almost always wear a beanie / monkey cap under or instead of the helmet
    beanie(B, ctx, "short04")


# --------------------------------------------------------------------------- 6. uncle

def uncle_pre(ctx, B):
    arm = ctx["arm"]
    body = ctx["body"]
    shirt = "male_casualsuit03"

    def sleeve_cut(center, wts):
        for w in wts:
            if any(k.startswith("lowerarm") or k.startswith("hand") for k in w if w[k] > 0.3):
                return True
        side = "l" if center.x > 0 else "r"
        up = sum(w.get(f"upperarm_{side}", 0) for w in wts) / len(wts)
        return up > 0.4 and B.arm_param(arm, center, side) > 0.55

    def pants_cut(center, wts):
        bot = sum(sum(v for k, v in w.items() if k in B.BOTTOM_BONES) for w in wts)
        top = sum(sum(v for k, v in w.items() if k in B.TOP_BONES) for w in wts)
        return bot > top and center.z < B.bone_head(arm, "pelvis").z + 0.02

    o = ctx["parts"][shirt]
    B.delete_faces(o, lambda c, w: sleeve_cut(c, w) or pants_cut(c, w))

    def unmask(co, w):
        if any(w.get(k, 0) > 0.2 for k in ("lowerarm_l", "lowerarm_r", "hand_l", "hand_r")):
            return True
        for s in ("l", "r"):
            if w.get(f"upperarm_{s}", 0) > 0.4 and B.arm_param(arm, co, s) > 0.5:
                return True
        return False

    B.unmask_body(body, shirt, unmask)


def drape(a, t):
    """Radial scale of the wrap at angle a, height fraction t (0 waist -> 1 hem): soft vertical folds
    that grow toward the hem, a little fuller at the front where the cloth overlaps."""
    folds = 0.03 * math.sin(7 * a + 0.7) + 0.016 * math.sin(13 * a + 2.1) + 0.01 * math.sin(3 * a + 1.3)
    return 1.0 + (t ** 1.15) * folds + 0.012 * max(0.0, math.cos(a)) * t


def mundu_panel(B, ctx, z_top, z_bot, rings, img_path):
    """Outer overlapping end of the mundu across the front: its free vertical edge (with the kasavu
    border) runs down the character's left of centre, and flares a little toward the hem."""
    import bmesh
    # r2 critic: edge read as a centre racing stripe -> sits further off-centre and swings open
    # diagonally toward the hem, the way a worn wrap parts over the shin
    a0, a1 = math.radians(-70), math.radians(30)
    nz, nth = len(rings), 14
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rows = []
    for j, (cx, cy, rx, ry, z) in enumerate(rings):
        t = j / (nz - 1)
        row = []
        for i in range(nth):
            u = i / (nth - 1)
            a = a0 + (a1 + math.radians(12) * t - a0) * u
            k = drape(a, t) + 0.028 + 0.02 * u * t + 0.012 * u ** 3 * t
            row.append(bm.verts.new((cx + rx * k * math.sin(a), cy - ry * k * math.cos(a), z)))
        rows.append(row)
    for j in range(nz - 1):
        for i in range(nth - 1):
            f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uvl].uv = (ii / (nth - 1), 1 - jj / (nz - 1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = B.mesh_from_bm(bm, "mundu_panel")
    sol = o.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.004
    B.apply_modifier(o, "Sol")
    B.set_single_material(o, B.mat_principled("mundu_panel_cotton", image=B.load_image(img_path, "mundu_panel_img"),
                                              rough=0.95))
    o["keep_res"] = True
    return o


def mundu(B, ctx, z_top, z_bot):
    import bmesh
    import numpy as np
    body = ctx["body"]
    arm = ctx["arm"]
    verts = torso_points(ctx)
    panel_rings = []
    nz, nth = 14, 40
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rows = []
    for j in range(nz):
        t = j / (nz - 1)
        z = z_top + (z_bot - z_top) * t
        sl = [p for p in verts if abs(p.z - z) < 0.025 and abs(p.x) < 0.26]
        zz = min(z, z_top)
        if len(sl) < 8:
            sl = [Vector((0.16, 0.0, zz)), Vector((-0.16, 0.0, zz)), Vector((0, 0.1, zz)), Vector((0, -0.1, zz))]
        xs = [p.x for p in sl]
        ys = [p.y for p in sl]
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        rx = max((max(xs) - min(xs)) / 2 + 0.02, 0.16) + 0.018 * t
        ry = max((max(ys) - min(ys)) / 2 + 0.025, 0.11) + 0.014 * t
        if t > 0.35:
            rx = max(rx, prev_rx)
            ry = max(ry, prev_ry)
        prev_rx, prev_ry = rx, ry
        panel_rings.append((cx, cy, rx, ry, z))
        row = []
        for i in range(nth):
            a = 2 * math.pi * i / nth
            k = drape(a, t)
            row.append(bm.verts.new((cx + rx * k * math.sin(a), cy - ry * k * math.cos(a), z)))
        rows.append(row)
    for j in range(nz - 1):
        for i in range(nth):
            a, b = rows[j][i], rows[j][(i + 1) % nth]
            c, d = rows[j + 1][(i + 1) % nth], rows[j + 1][i]
            f = bm.faces.new((a, b, c, d))
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uvl].uv = (ii / nth, 1 - jj / (nz - 1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = B.mesh_from_bm(bm, "mundu")
    sol = o.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.005
    B.apply_modifier(o, "Sol")
    # texture: off-white cotton weave with a gold kasavu border at the hem and the front edge
    size = 512
    u, v = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size))
    base = np.ones((size, size, 3), np.float32) * B.srgb("#f2eee4")
    weave = 1 + 0.035 * np.sin(u * 900) * np.sin(v * 700)
    base *= weave[..., None]
    gold = B.srgb("#c9a147")
    # thin kasavu: a narrow zari band and a hairline below it (r2 critic: too thick and flat)
    hem = (v < 0.058) & (v > 0.04)
    hem2 = (v < 0.029) & (v > 0.023)
    plain = base.copy()
    base[hem | hem2] = gold
    img = np.concatenate([np.flipud(base), np.ones((size, size, 1), np.float32)], -1)
    path = os.path.join(ctx["work"], "mundu.png")
    B.np_to_png(img, path)
    # overlap panel: hem border plus the vertical kasavu border along its free edge (u -> 1)
    pimg = plain.copy()
    pimg[hem | hem2 | ((u > 0.935) & (u < 0.962) & (v > 0.02)) | ((u > 0.976) & (u < 0.983) & (v > 0.02))] = gold
    ppath = os.path.join(ctx["work"], "mundu_panel.png")
    B.np_to_png(np.concatenate([np.flipud(pimg), np.ones((size, size, 1), np.float32)], -1), ppath)
    B.set_single_material(o, B.mat_principled("mundu_cotton", image=B.load_image(path, "mundu_cotton"), rough=0.95))
    B.skin_from_body(o, arm, B.body_kd(body, arm, ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "spine_01")),
                     k=40)
    # Cloth-like weights: the wrap hangs from the pelvis and is pushed by both thighs, blended by
    # side, so the fabric between the legs follows their average instead of stretching.
    L = max(z_top - z_bot, 1e-3)

    def wfn(co):
        t = min(1.0, max(0.0, (z_top - co.z) / L))
        side = max(-1.0, min(1.0, co.x / 0.2))
        k = 0.62 * t ** 0.8
        return {"pelvis": 1.0 - k, "thigh_l": k * (0.5 + 0.5 * side), "thigh_r": k * (0.5 - 0.5 * side)}

    set_weights(o, arm, wfn)
    panel = mundu_panel(B, ctx, z_top, z_bot, panel_rings, ppath)
    set_weights(panel, arm, wfn)
    B.attach(panel, arm)
    return o


def waist_roll(B, ctx, z, wrap):
    """Rolled-over waist of the mundu (sized from the wrap's top ring) with the tucked front flap."""
    arm = ctx["arm"]
    top = [wrap.matrix_world @ v.co for v in wrap.data.vertices]
    zt = max(p.z for p in top)
    ring_pts = [p for p in top if p.z > zt - 0.004]
    xs, ys = [p.x for p in ring_pts], [p.y for p in ring_pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    rx, ry = (max(xs) - min(xs)) / 2 + 0.004, (max(ys) - min(ys)) / 2 + 0.004
    z = zt - 0.008
    ring = B.lathe([(1.0, -0.012), (1.03, 0.0), (1.0, 0.012)], 28, "mundu_roll", cap_bottom=False)
    ring.data.transform(Matrix.Translation(Vector((cx, cy, z))) @ Matrix.Diagonal((rx, ry, 1.0, 1.0)))
    flap = B.rounded_box((0.07, 0.01, 0.1), "mundu_tuck", bevel=0.004, segs=1)
    flap.data.transform(Matrix.Translation(Vector((cx - 0.03, cy - ry - 0.004, z - 0.05))) @
                        Matrix.Rotation(math.radians(-8), 4, "Y"))
    o = join(B, [ring, flap], "mundu_waist")
    B.set_single_material(o, mat(B, "mundu_roll_cotton", "#efebe0", rough=0.95))
    set_weights(o, arm, lambda co: {"pelvis": 1.0})
    B.attach(o, arm)
    o["keep_res"] = True
    return o


def angavastram(B, ctx):
    """Shoulder cloth over the left shoulder, hanging front and back, with zari borders."""
    arm = ctx["arm"]
    s3 = B.bone_head(arm, "spine_03")
    c = B.bone_tail(arm, "clavicle_l")
    bv = cloth_bvh(B, ctx, ["male_casualsuit03"])
    ctrl = [Vector((0.07, -0.3, s3.z - 0.3)), Vector((0.09, -0.25, s3.z - 0.05)), Vector((c.x * 0.75, c.y - 0.06, c.z + 0.05)),
            Vector((c.x * 0.8, c.y + 0.05, c.z + 0.07)), Vector((0.1, 0.25, s3.z - 0.05)), Vector((0.09, 0.3, s3.z - 0.34))]
    img = stripe_image(B, ctx, "angavastram_cloth", "#f3efe4",
                       [(0.0, 0.05, "#c9a147"), (0.075, 0.09, "#c9a147"), (0.91, 0.925, "#c9a147"), (0.95, 1.0, "#c9a147")])
    m = B.mat_principled("angavastram_cloth", image=img, rough=0.95)
    o = strap(B, ctx, ctrl, 0.2, "angavastram", m, offset=0.012, bvh=bv, per=6, thick=0.004,
              allowed=("spine_02", "spine_03", "clavicle_l", "neck_01"))
    o["keep_res"] = True
    return o


def uncle_post(ctx, B):
    arm = ctx["arm"]
    body = ctx["body"]
    key = "male_casualsuit03"
    uncle_check = B.pat_check("#eef1f4", "#9fb6cf", "#c7d3e0", 0.03)
    # "bottom" too: leftover jeans faces at the hem showed as a blue band above the mundu
    garment_texture(ctx, B, key, {"top": (uncle_check, 0.8), "bottom": (uncle_check, 0.8)}, name="uncle_shirt")
    shirt = ctx["parts"][key]
    inflate(shirt, region_verts(B, shirt, arm, "top"), 0.004)
    pz = B.bone_head(arm, "pelvis").z
    # hide legs under the mundu (above the ankles) so they never poke through
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(body.data)
    kill = [f for f in bm.faces if 0.17 < f.calc_center_median().z < pz - 0.02 and abs(f.calc_center_median().x) < 0.25]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    wrap = mundu(B, ctx, pz + 0.06, 0.11)
    waist_roll(B, ctx, pz + 0.055, wrap)
    angavastram(B, ctx)  # r7: shoulder cloth, the critic's missing cultural signature
    wristwatch(B, ctx, "l", strap_hex="#b8bcc2", face_hex="#efe9da", metal=True)
    moustache(B, ctx, color="#3f3a36", width=0.062, thick=0.0052, droop=0.01)  # dark salt-and-pepper, not white bars
    # sandals: sole + strap per foot
    leather = mat(B, "chappal_leather", "#5a3a26", rough=0.7)
    for s in ("l", "r"):
        f = B.bone_head(arm, f"foot_{s}")
        ball = B.bone_head(arm, f"ball_{s}")
        L = (ball - f).length + 0.07
        mid = (f + ball) / 2 + Vector((0, 0.0, 0))
        sole = B.rounded_box((0.108, L + 0.06, 0.02), f"chappal_{s}", bevel=0.007, segs=1)
        sole.data.transform(Matrix.Translation(Vector((mid.x, mid.y + 0.012, 0.009))))
        B.set_single_material(sole, mat(B, "chappal_sole", "#2b1d15", rough=0.8))
        B.rigid(sole, arm, f"foot_{s}")
        st = cylinder(B, f"chappal_strap_{s}", Vector((mid.x - 0.05, ball.y + 0.012, 0.028)),
                      Vector((mid.x + 0.05, ball.y + 0.012, 0.028)), 0.014, 0.014, 8)
        st.data.transform(Matrix.Diagonal((1, 1, 0.8, 1)))
        B.set_single_material(st, leather)
        B.rigid(st, arm, f"ball_{s}")
    # steel tumbler of filter coffee
    hold = hold_right(B, ctx)
    steel = mat(B, "steel_tumbler", "#c9ccd0", rough=0.25, metal=0.9)
    t = B.lathe([(0.026, 0.0), (0.028, 0.004), (0.033, 0.1), (0.034, 0.105), (0.031, 0.105)], 18, "tumbler",
                cap_bottom=True)
    B.set_single_material(t, steel)
    coffee = B.lathe([(0.0, 0.09), (0.031, 0.09)], 14, "coffee_top", cap_bottom=False, cap_top=False)
    B.set_single_material(coffee, mat(B, "filter_coffee", "#b98a5c", rough=0.6))
    o = join(B, [t, coffee], "tumbler")
    o.data.transform(Matrix.Translation(Vector((0, 0, -0.05))))
    prop_in_hand(B, ctx, o, hold, palm_offset=0.035, along=0.55)
    _ = body


# --------------------------------------------------------------------------- specs

def _tex(size_default=1024):
    def f(name):
        n = name.lower()
        if any(k in n for k in ("eyebrow", "eyelash", "low-poly", "eye")):
            return 256
        if "logo" in n or "img_" in n or "kurti" in n or "mundu" in n or "shoes" in n:
            return 512
        return size_default
    return f


SPECS = {
    "techie": dict(
        id="techie", macro=dict(gender=1.0, age=0.4, muscle=0.5, weight=0.55, height=0.6, proportions=0.6),
        race=SOUTH_INDIAN, skin="young_african_male", skin_tone="#8e5e43", hair="short02",
        eyebrows="eyebrow001", hair_style="crop", hair_card="#1f1712",
        targets=[("nose/nose-flaring-incr", 0.12), ("head/head-square", 0.15),
                 ("chin/chin-bones-incr", 0.25)],
        stubble=dict(strength=0.42, color="#17110e"),
        clothes=["male_casualsuit02", "shoes05"], post=techie_post, tex_size=_tex()),
    "corporate": dict(
        id="corporate", macro=dict(gender=0.0, age=0.45, muscle=0.45, weight=0.5, height=0.55, proportions=0.65,
                                   cupsize=0.5),
        race=SOUTH_INDIAN, skin="young_african_female", skin_tone="#a26d4f", hair="ponytail01",
        eyebrows="eyebrow009", hair_style="pulled_back", hair_card="#1d1511", clothes=["female_elegantsuit01", "female_casualsuit01", "shoes04"],
        pre=corporate_pre, post=corporate_post, tex_size=_tex()),
    "collegegirl": dict(
        id="collegegirl", macro=dict(gender=0.0, age=0.3, muscle=0.4, weight=0.5, height=0.72, proportions=0.65),
        race=SOUTH_INDIAN, skin="young_african_female", skin_tone="#9a6446", hair="ponytail01",
        eyebrows="eyebrow009", hair_style="pulled_back", hair_card="#1a1310", pre_hair=cut_ponytail, clothes=["female_casualsuit01", "shoes05"], post=girl_post, tex_size=_tex()),
    "collegeguy": dict(
        id="collegeguy", macro=dict(gender=1.0, age=0.38, muscle=0.5, weight=0.58, height=0.6, proportions=0.55),
        race=SOUTH_INDIAN, skin="young_african_male", skin_tone="#8d5c40", hair="short01",
        eyebrows="eyebrow001", hair_style="sweep", hair_card="#1c1411", targets=[("head/head-fat-incr", 0.25)],
        stubble=dict(strength=0.55, color="#140f0c"),
        clothes=["male_casualsuit03", "shoes02"], post=guy_post, tex_size=_tex()),
    "swiggy": dict(
        id="swiggy", macro=dict(gender=1.0, age=0.48, muscle=0.55, weight=0.5, height=0.55, proportions=0.6),
        race=SOUTH_INDIAN, skin="young_african_male", skin_tone="#865a3f", hair="short04",
        eyebrows="eyebrow001", hair_style="crop", hair_card="#1a1310", targets=[("head/head-square", 0.2)],
        stubble=dict(strength=0.72, color="#120d0a"),
        clothes=["male_casualsuit04", "shoes02"], post=swiggy_post, tex_size=_tex()),
    "uncle": dict(
        id="uncle", macro=dict(gender=1.0, age=0.9, muscle=0.3, weight=0.42, height=0.48, proportions=0.5),
        race=SOUTH_INDIAN, skin="old_african_male", skin_tone="#7e543c", skin_contrast=1.15, hair="short02",
        hair_tone="#8c8883", eyebrows="eyebrow001", hair_style="combed", hair_card="#9a958e", hair_grey=True,
        hair_under="#4a4643",
        targets=[("stomach/stomach-pregnant-incr", 0.12)],
        face=[("expression/units/caucasian/mouth-corner-puller", 0.28), ("head/head-age-incr", 0.4)],
        stubble=dict(strength=0.6, color="#a19b94", moustache=False),
        clothes=["male_casualsuit03"], pre=uncle_pre, post=uncle_post, tex_size=_tex()),
}
