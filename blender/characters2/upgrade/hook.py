"""build2.py --upgrade entry points (the shared upgrade passes; notes lived outside this repo).

    build2.py ... --upgrade          # everything below
    UPGRADE_SKIP=mesh,clips,hands,face,shoes,normals build2.py ... --upgrade   # opt parts out

Hooks, in build order:
  pre_decimate(o,t)  weld glTF seam splits + head-protecting two-stage decimation
                     (UV seams pinned first) + corner-UV re-projection, so the
                     welded seams no longer smear albedo; AO gap dilation
  post_decimate(ctx) normal map baked from the hi-poly tripo.glb in the rest pose,
                     before meshfix.scale_head / finger curl (normals.py; opt-in per
                     profile or UPGRADE_NORMALS=1|0)
  curl_deg(deg)      build2 runs meshfix.curl_hands at 0 deg (finger bones curl instead)
  post_texture(ctx)  face/eye/skin + shoe passes on the finished albedo (skin.py),
                     then the baked normal map is wired into the new body material
  clips(ctx)         Meshy mocap clips (clips.py), then finger bones + hand pose
                     (hands.py); returns clip_speeds for the GLB extras
  export_options()   extra glTF export args (tangents when a normal map ships)
Per-character choices (walk variant, grips, shoe style) live in profiles.py.
"""

import os

from upgrade import clips as _clips
from upgrade import hands as _hands
from upgrade import normals as _normals
from upgrade import profiles
from upgrade import skin as _skin

SKIP = set(filter(None, os.environ.get("UPGRADE_SKIP", "").split(",")))
PIN = float(os.environ.get("UPGRADE_DEC_PIN", "0.5"))
SEAM_FACTOR = float(os.environ.get("UPGRADE_DEC_SEAMF", "10"))
UV_REPAIR = os.environ.get("UPGRADE_UV_REPAIR", "1") != "0"


def pre_decimate(obj, target):
    """Before build2's uniform decimation (from collegegirl_build.py, proven there):
    weld the glTF seam splits (open UV-seam borders collapse independently and
    tear into dark cracks / face 'grime' shards), then a head-protecting pass
    that spends the budget cut on the body first, in two stages (UV-seam verts
    pinned for the first UPGRADE_DEC_PIN share of the cut), then corner UVs are
    re-projected onto the original island surface. Idempotent.
    Env: UPGRADE_DEC_PIN (0.5; 0 = no pinned stage), UPGRADE_UV_REPAIR (1),
    UPGRADE_DEC_SEAMF (vertex-group factor of the pinned stage, 10)."""
    if "mesh" in SKIP:
        return
    import bmesh
    import bpy

    import common

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    seam_v = _seam_verts(obj)
    tris = common.tri_count(obj)
    print("MESH welded seam verts", n0, "->", len(obj.data.vertices), "tris", tris, "target", target,
          "uv-seam verts", len(seam_v))
    hg = obj.vertex_groups.get("head")
    if hg is None or tris <= target * 1.02:
        return
    snap = _uv_snapshot(obj) if UV_REPAIR else None
    # two collapse stages: the first PIN share of the cut with UV-seam verts pinned
    # (no cross-island UV smear), the rest free (keeps the decimation error low;
    # all-pinned pushed collegeguy's source deviation p99 from 1.6 to 7.6 mm),
    # then the corner UVs of the free stage are re-projected (_uv_repair).
    t1 = int(round(tris - PIN * (tris - target)))
    for stage, (goal, seam_w) in enumerate(((t1, 0.0), (target, 1.0))):
        cur = common.tri_count(obj)
        if goal >= cur * 0.999:
            continue
        vg = obj.vertex_groups.new(name="dec_w")
        for v in obj.data.vertices:
            w = sum(g.weight for g in v.groups if g.group == hg.index)
            vw = max(0.0, 1.0 - 0.65 * w)
            vg.add([v.index], vw * seam_w if v.index in seam_v else vw, "REPLACE")
        mod = obj.modifiers.new("DecUp", "DECIMATE")
        mod.ratio = goal / cur
        mod.use_collapse_triangulate = True
        mod.vertex_group = "dec_w"
        mod.vertex_group_factor = 10.0 if seam_w else SEAM_FACTOR
        with bpy.context.temp_override(object=obj, active_object=obj):
            while obj.modifiers[0].name != "DecUp":
                bpy.ops.object.modifier_move_up(modifier="DecUp")
            bpy.ops.object.modifier_apply(modifier="DecUp")
        obj.vertex_groups.remove(obj.vertex_groups["dec_w"])
        if stage == 0:
            seam_v = _seam_verts(obj)
        print("MESH head-protected decimation stage", stage, cur, "->", common.tri_count(obj),
              "seams pinned", seam_w == 0.0)
    if snap is not None:
        _uv_repair(obj, snap)


def _seam_verts(obj):
    """Verts on UV seams of the welded mesh (edges whose faces disagree on corner UVs)."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uvl = bm.loops.layers.uv.active
    out = set()
    for e in bm.edges:
        if len(e.link_loops) != 2:
            continue
        a, b = e.link_loops
        # b runs the edge the other way: a.v == b.link_loop_next.v
        if ((a[uvl].uv - b.link_loop_next[uvl].uv).length > 1e-5
                or (a.link_loop_next[uvl].uv - b[uvl].uv).length > 1e-5):
            out.update((e.verts[0].index, e.verts[1].index))
    bm.free()
    return out


def _uv_snapshot(obj):
    """Welded pre-decimation mesh: per-island BVHs with corner UVs. The collapse
    merges across the welded UV seams and interpolates corner UVs between atlas
    islands, which smears the albedo into feather/chevron streaks (collegeguy tee)
    and stair-stepped plaid (uncle); _uv_repair re-projects them afterwards."""
    import numpy as np
    from mathutils.bvhtree import BVHTree

    me = obj.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    co = [v.co.copy() for v in me.vertices]
    tris = [(tuple(t.vertices), tuple(t.loops), t.polygon_index) for t in me.loop_triangles]
    # islands: faces joined across edges whose corner UVs agree on both sides
    parent = list(range(len(me.polygons)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    edge_side = {}
    for p in me.polygons:
        n = p.loop_total
        for k in range(n):
            la, lb = p.loop_start + k, p.loop_start + (k + 1) % n
            va, vb = me.loops[la].vertex_index, me.loops[lb].vertex_index
            key = (min(va, vb), max(va, vb))
            uva = uv[la].uv.copy() if va < vb else uv[lb].uv.copy()
            uvb = uv[lb].uv.copy() if va < vb else uv[la].uv.copy()
            other = edge_side.get(key)
            if other is None:
                edge_side[key] = (p.index, uva, uvb)
            elif (other[1] - uva).length < 1e-5 and (other[2] - uvb).length < 1e-5:
                parent[find(p.index)] = find(other[0])
    island = np.array([find(i) for i in range(len(me.polygons))])
    by = {}
    for t in tris:
        by.setdefault(island[t[2]], []).append(t)
    bvhs = {}
    for isl, ts in by.items():
        bvhs[isl] = (BVHTree.FromPolygons(co, [t[0] for t in ts]),
                     [(t[0], [uv[li].uv.copy() for li in t[1]]) for t in ts])
    allbvh = BVHTree.FromPolygons(co, [t[0] for t in tris])
    tri_island = [island[t[2]] for t in tris]
    print("MESH uv snapshot islands", len(bvhs))
    return {"co": co, "all": allbvh, "tri_island": tri_island, "isl": bvhs}


def _uv_repair(obj, snap):
    """Re-project every decimated corner UV onto the original surface of the
    face's own island (face island = island under its centroid)."""
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform

    me = obj.data
    uv = me.uv_layers.active.data
    co = snap["co"]
    moved = 0
    worst = 0.0
    for p in me.polygons:
        c = p.center
        _loc, _n, ti, _d = snap["all"].find_nearest(c)
        if ti is None:
            continue
        bvh, tri_uv = snap["isl"][snap["tri_island"][ti]]
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            loc, _n, k, _d = bvh.find_nearest(v)
            if k is None:
                continue
            (a, b, cc), (ua, ub, uc) = tri_uv[k][0], tri_uv[k][1]
            q = barycentric_transform(loc, co[a], co[b], co[cc], ua.to_3d(), ub.to_3d(), uc.to_3d())
            new = Vector((q.x, q.y))
            dd = (new - uv[li].uv).length
            if dd > 1e-4:
                moved += 1
                worst = max(worst, dd)
            uv[li].uv = new
    print("MESH uv repair corners moved", moved, "of", len(me.loops), "max uv shift", round(worst, 4))


def _install_ao_dilation():
    """texture.bake_ao is black between UV islands; decimated triangles crossing a
    gap sample it as dark cracks. Dilate the islands over the gaps (collegegirl)."""
    import texture

    if getattr(texture.bake_ao, "_upgrade", False) or "mesh" in SKIP:
        return
    inner = texture.bake_ao

    def bake_ao(body, size, work, *args, **kw):
        import common

        ao = inner(body, size, work, *args, **kw)
        valid = ao > 0.03
        ao2, ok = common.dilate(ao, valid, iters=24)
        ao2[~ok] = 1.0
        print("MESH ao gaps dilated", int((~valid).sum()))
        return ao2

    bake_ao._upgrade = True
    texture.bake_ao = bake_ao


_install_ao_dilation()


def post_decimate(ctx):
    """Right after decimation, rest pose: bake the hi-poly normal map (normals.py)."""
    cfg = _normals.settings(profiles.get(ctx["id"]))
    ctx["normal_cfg"] = cfg
    if "normals" in SKIP or not cfg["on"]:
        return
    _normals.bake(ctx, cfg)


def export_options():
    """MikkTSpace tangents in the GLB when a normal map ships: three.js then uses the
    bake's tangent frame instead of per-triangle screen-derivative tangents."""
    return {"export_tangents": True} if _UP_NORMALS["wired"] else {}


_UP_NORMALS = {"wired": False}


def curl_deg(deg):
    """Sculpted curl to use: 0 when finger bones replace it (meshfix.curl_hands
    still runs so builder wrappers chained on it, e.g. uncle skirt weights, fire)."""
    return deg if "hands" in SKIP else 0


def post_texture(ctx):
    prof = profiles.get(ctx["id"])
    hold = prof.get("hold", "")
    if hold and "hands" not in SKIP and ctx["spec"].get("hand_curl"):
        # the prop-holding hand keeps the sculpted curl its prop was placed against
        _hands.sculpt_curl(ctx, ctx["spec"]["hand_curl"], hold)
    _skin.process(ctx, prof, skip=SKIP)
    # normal map baked at post_decimate (hi-poly source); texture.process replaced
    # the material, so wire the image into the new one (before the eye copy)
    cfg = ctx.get("normal_cfg") or _normals.settings(prof)
    if "normals" not in SKIP and _normals.wire(ctx, cfg["strength"]):
        _UP_NORMALS["wired"] = True
    if "face" not in SKIP:
        _skin.eye_material(ctx)


def clips(ctx, fallback):
    """fallback: build2.build_clips (CMU) when clips are skipped."""
    prof = profiles.get(ctx["id"])
    arm = ctx["arm"]
    if "clips" in SKIP:
        speeds = fallback(arm)
    else:
        speeds = _clips.build(ctx, walk=prof.get("walk", "walk"), skirt=prof.get("skirt", False))
    if "hands" not in SKIP:
        sides = tuple(x for x in ("l", "r") if x not in prof.get("hold", ""))
        if sides:
            _hands.add_fingers(ctx, sides)
        _hands.pose_actions(arm, prof.get("grip"))
    return speeds
