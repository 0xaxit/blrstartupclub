"""Build one playable Indiranagar character as a rigged, animated web GLB.

Run in Blender 5.2 with the MPFB extension + makehuman_system_assets (inputs and outputs live under
$BLR_CHARS_DIR, default $BLR_WORK_DIR/chars; see blender/README.md):

    $BLENDER_BIN -b --python blender/characters/build.py -- \
        --id techie [--out $BLR_CHARS_DIR/out] [--work $BLR_CHARS_DIR/work] \
        [--render none|preview|all] [--samples 128] [--no-export]

Pipeline: MakeHuman body (MPFB2, CC0 output) with South Indian macro mix and a
tinted skin -> MakeHuman CC0 garments recoloured / re-patterned in UV space
from a rest-position raster -> procedural garments and props (hood, mundu,
kurti hem, bags, drinks) skinned from the body's weights -> official logo
decals -> CMU mocap clips (idle / walk / run / jump) retargeted to the shared
`game_engine` skeleton -> decimate to <= 25k tris -> GLB (Draco, WebP 1k).

Spec per character lives in specs.py. Frame: Blender Z up, character faces -Y
(glTF +Z); the web CharacterModel turns it to face -Z.
"""

import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import blr_paths  # noqa: E402

sys.path.insert(0, str(blr_paths.CHARS_DIR / "pylib"))

import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

import hair  # noqa: E402
import mh  # noqa: E402
import retarget as rt  # noqa: E402
import specs  # noqa: E402

BVH_DIR = str(blr_paths.CHARS_DIR / "dl" / "bvh")
LOGO_DIR = str(blr_paths.CHARS_DIR / "logos")

TOP_BONES = {"spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r",
             "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"}
BOTTOM_BONES = {"thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"}


# --------------------------------------------------------------------------- args

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = {"id": "techie", "out": str(blr_paths.CHARS_DIR / "out"), "work": str(blr_paths.CHARS_DIR / "work"),
            "render": "preview", "samples": 128, "export": True, "size": 1024}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--no-export":
            args["export"] = False
        elif a.startswith("--"):
            args[a[2:]] = argv[i + 1]
            i += 1
        i += 1
    for k in ("out", "work"):
        args[k] = os.path.expanduser(args[k])
    args["samples"] = int(args["samples"])
    args["size"] = int(args["size"])
    return args


# --------------------------------------------------------------------------- scene utils

def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.actions, bpy.data.armatures):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def mesh_from_bm(bm, name):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me))


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def apply_modifier(obj, name):
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=name)


def mat_principled(name, color=(0.8, 0.8, 0.8, 1), image=None, rough=0.85, metal=0.0, alpha=1.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if image.name.endswith("_a") or alpha == "tex":
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
            m.surface_render_method = "DITHERED"
    if isinstance(alpha, float) and alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    return m


def load_image(path, name):
    img = bpy.data.images.load(path, check_existing=False)
    img.name = name
    return img


# --------------------------------------------------------------------------- body

# A relaxed closed-mouth smile (FACS AU12 lip-corner puller, a little eye squint) and a
# rounder South Indian face. Expression units ship with MPFB as plain targets.
EXPR = "expression/units/caucasian/"
# a warm open smile that shows the teeth (the teeth_base proxy is added to every character)
# a closed-lip, relaxed smile: r1-r3 stacked 0.82 corner-puller + mouth-open, which read as a grimace
# r3: warmer closed-lip smile with raised cheeks (corner puller + upper-lip elevation, more eye squint).
# Open smiles were tried (mouth-parling / upward-retraction) but the MakeHuman teeth proxy reads as dark,
# gappy lower teeth, which looked worse than a closed smile.
SMILE = [(EXPR + "mouth-corner-puller", 0.3), (EXPR + "mouth-elevation", 0.2), (EXPR + "eye-left-slit", 0.16),
         (EXPR + "eye-right-slit", 0.16)]
# MakeHuman's default limbs and neck read long next to real photos: shorten a little for everyone.
PROPORTIONS = [("neck/measure-neck-height-decr", 0.35), ("arms/measure-upperarm-length-decr", 0.22),
               ("arms/measure-lowerarm-length-decr", 0.2)]
FACE_DEFAULT = [
    (EXPR + "mouth-corner-puller", 0.3), (EXPR + "eye-left-slit", 0.14), (EXPR + "eye-right-slit", 0.14),
    ("head/head-round", 0.3), ("cheek/l-cheek-volume-incr", 0.3), ("cheek/r-cheek-volume-incr", 0.3),
]

def build_body(spec, S):
    macro = S["Target"].get_default_macro_info_dict()
    macro.update(spec["macro"])
    macro["race"] = dict(spec["race"])
    bm = S["Human"].create_human(macro_detail_dict=macro)
    troot = S["Location"].get_mpfb_data("targets")
    extra = []
    for item in filter(None, os.environ.get("FACE_EXTRA", "").split(",")):
        k, _s, w = item.partition(":")
        extra.append((k, float(w)))
    tlist = list(PROPORTIONS) + list(spec.get("targets", [])) + list(spec.get("face", FACE_DEFAULT)) + extra
    smile_env = [(EXPR + k, float(w)) for k, _s, w in
                 (i.partition(":") for i in filter(None, os.environ.get("SMILE", "").split(",")))]
    tlist += smile_env or list(spec.get("face_extra", SMILE))
    for tname, w in tlist:
        path = os.path.join(troot, tname + ".target.gz")
        S["Target"].load_target(bm, path, weight=w)
    S["Human"].set_character_skin(mh.asset(S, spec["skin"] + ".mhmat", "skins"), bm, skin_type="GAMEENGINE")
    S["Human"].add_builtin_rig(bm, "game_engine")
    parts = [("eyes", "low-poly", "Eyes"), ("eyebrows", spec.get("eyebrows", "eyebrow001"), "Eyebrows"),
             ("eyelashes", "eyelashes01", "Eyelashes")]
    if spec.get("teeth", True):
        parts.append(("teeth", "teeth_base", "Teeth"))
    if spec.get("hair"):
        parts.append(("hair", spec["hair"], "Hair"))
    for c in spec.get("clothes", []):
        parts.append(("clothes", c, "Clothes"))
    arm = bm.parent
    mhclo_of = {}
    for sub, f, t in parts:
        before = set(arm.children)
        path = mh.asset(S, f + ".mhclo", sub)
        S["Human"].add_mhclo_asset(path, bm, asset_type=t, material_type="GAMEENGINE", subdiv_levels=0)
        for o in set(arm.children) - before:
            if o.type == "MESH":
                mhclo_of[o.name] = path
    for o in arm.children:
        if o.type == "MESH":
            o["mpfb_part"] = True
    if spec.get("rest_arm_deg", 16):
        repose_rest(arm, bm, mhclo_of, spec.get("rest_arm_deg", 16))
    return bm, arm


# --------------------------------------------------------------------------- relaxed rest pose

def _load_mhclo_refs(path):
    """Clothes vertex -> (ref verts, weights) from an .mhclo file (MPFB parser rules)."""
    refs = []
    status = ""
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            if words[0] == "verts":
                status = "v"
                continue
            if status == "v":
                if len(words) == 1 and words[0].lstrip("-").isdigit():
                    v = int(words[0])
                    refs.append(((v, v, v), (1.0, 0.0, 0.0)))
                    continue
                if len(words) >= 9:
                    try:
                        refs.append(((int(words[0]), int(words[1]), int(words[2])),
                                     (float(words[3]), float(words[4]), float(words[5]))))
                        continue
                    except ValueError:
                        pass
                status = ""
    return refs


def _eval_coords(obj, keep=("ARMATURE",)):
    """Evaluated vertex coords (object space) with only modifiers of the given types enabled."""
    saved = [(m, m.show_viewport) for m in obj.modifiers]
    for m, _s in saved:
        m.show_viewport = m.type in keep
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    co = [v.co.copy() for v in me.vertices]
    ev.to_mesh_clear()
    for m, s in saved:
        m.show_viewport = s
    return co


def _tri_frame(a, b, c):
    e1 = b - a
    n = e1.cross(c - a)
    if e1.length < 1e-7 or n.length < 1e-10:
        return None
    e1.normalize()
    n.normalize()
    return Matrix((e1, n.cross(e1), n)).transposed()


def repose_rest(arm, body, mhclo_of, down_deg):
    """Lower the MakeHuman A-pose arms to `down_deg` from vertical and make that the
    bind pose. Garments are re-fitted to the posed body through their MHCLO
    reference triangles instead of being linear-blend skinned, so the shoulders
    drape instead of ballooning into square pads once the arms hang down."""
    down = Vector((0, 0, -1))
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for s in ("l", "r"):
        b = arm.data.bones[f"upperarm_{s}"]
        d = (b.tail_local - b.head_local).normalized()
        cur = d.angle(down)
        axis = d.cross(down)
        if axis.length < 1e-6:
            continue
        q = Quaternion(axis.normalized(), cur - math.radians(down_deg))
        R = b.matrix_local.to_quaternion()
        arm.pose.bones[f"upperarm_{s}"].rotation_quaternion = R.inverted() @ q @ R
        print("REPOSE", s, "from", round(math.degrees(cur), 1), "to", down_deg)
    bpy.context.view_layer.update()
    rest = _eval_coords(body, keep=())
    posed = _eval_coords(body, keep=("ARMATURE",))
    for o in [c for c in arm.children if c.type == "MESH" and c is not body]:
        path = mhclo_of.get(o.name)
        refs = _load_mhclo_refs(path) if path else []
        if o.data.shape_keys:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        if len(refs) != len(o.data.vertices):
            # fall back to linear-blend skinning for anything we cannot re-fit
            new = _eval_coords(o, keep=("ARMATURE",))
            print("REPOSE LBS", o.name, len(refs), len(o.data.vertices))
        else:
            new = []
            for v, (vs, ws) in zip(o.data.vertices, refs):
                a0, a1, a2 = (rest[i] for i in vs)
                p0, p1, p2 = (posed[i] for i in vs)
                b_rest = a0 * ws[0] + a1 * ws[1] + a2 * ws[2]
                b_pose = p0 * ws[0] + p1 * ws[1] + p2 * ws[2]
                fr, fp = _tri_frame(a0, a1, a2), _tri_frame(p0, p1, p2)
                d = v.co - b_rest
                if fr is not None and fp is not None:
                    d = (fp @ fr.transposed()) @ d
                new.append(b_pose + d)
        for v, c in zip(o.data.vertices, new):
            v.co = c
        o.data.update()
    if body.data.shape_keys:
        with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body]):
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    for v, c in zip(body.data.vertices, posed):
        v.co = c
    body.data.update()
    bpy.context.view_layer.objects.active = arm
    with bpy.context.temp_override(object=arm, active_object=arm, selected_objects=[arm]):
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode="OBJECT")


def assets_of(arm):
    return {o.name.split(".", 1)[1] if "." in o.name else o.name: o
            for o in bpy.data.objects if o.parent == arm and o.type == "MESH"}


def bone_head(arm, name):
    return arm.matrix_world @ arm.data.bones[name].head_local


def bone_tail(arm, name):
    return arm.matrix_world @ arm.data.bones[name].tail_local


def weights_of(obj):
    """Per-vertex {group name: weight}."""
    names = {g.index: g.name for g in obj.vertex_groups}
    return [{names[g.group]: g.weight for g in v.groups if g.group in names} for v in obj.data.vertices]


def unmask_body(body, garment, keep_fn):
    """Remove body vertices from a garment's Delete group where keep_fn(co, w) is True."""
    vg = body.vertex_groups.get("Delete." + garment)
    if vg is None:
        return
    ws = weights_of(body)
    idx = [v.index for v, w in zip(body.data.vertices, ws) if keep_fn(v.co, w)]
    if idx:
        vg.remove(idx)


def arm_param(arm, co, side, bone="upperarm"):
    h = bone_head(arm, f"{bone}_{side}")
    t = bone_tail(arm, f"{bone}_{side}")
    d = t - h
    return (Vector(co) - h).dot(d) / d.length_squared


def delete_faces(obj, pred):
    """Delete faces where pred(face_center, vertex_weight_dicts) is True."""
    ws = weights_of(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if pred(f.calc_center_median(), [ws[v.index] for v in f.verts])]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    return len(kill)


def bake_body(body, S):
    S["Export"].bake_modifiers_remove_helpers(body, bake_masks=True, bake_subdiv=False,
                                              remove_helpers=True, also_proxy=True)
    if body.data.shape_keys:
        with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body]):
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)


# --------------------------------------------------------------------------- skinning helpers

def bone_groups(arm):
    return [b.name for b in arm.data.bones if b.use_deform and b.name != "Root"]


def body_kd(body, arm, allowed=None):
    """KD tree over the skinned surface: body plus every garment (the body is
    masked away under clothes, so garments carry the torso's weights)."""
    bones = set(bone_groups(arm))
    if allowed:
        bones &= set(allowed)
    sources = [body] + [o for o in arm.children if o.type == "MESH" and o is not body
                        and o.get("mpfb_part") and len(o.vertex_groups) > 0]
    pts, wts = [], []
    for src in sources:
        names = {g.index: g.name for g in src.vertex_groups if g.name in bones}
        for v in src.data.vertices:
            w = {names[g.group]: g.weight for g in v.groups if g.group in names and g.weight > 1e-3}
            if w:
                pts.append((src.matrix_world @ v.co).copy())
                wts.append(w)
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    return kd, wts


def skin_from_body(obj, arm, kd_w, k=12, max_inf=4):
    kd, wts = kd_w
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    groups = {}
    for v in obj.data.vertices:
        co = obj.matrix_world @ v.co
        acc = {}
        hits = kd.find_n(co, k)
        dmin = hits[0][2] if hits else 0
        for _p, i, d in hits:
            f = 1.0 / (0.004 + (d - dmin)) ** 2
            for b, w in wts[i].items():
                acc[b] = acc.get(b, 0) + w * f
        top = sorted(acc.items(), key=lambda x: -x[1])[:max_inf]
        tot = sum(w for _, w in top) or 1
        for b, w in top:
            if b not in groups:
                groups[b] = obj.vertex_groups.new(name=b)
            groups[b].add([v.index], w / tot, "REPLACE")
    attach(obj, arm)


def rigid(obj, arm, bone):
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    vg = obj.vertex_groups.new(name=bone)
    vg.add([v.index for v in obj.data.vertices], 1.0, "REPLACE")
    attach(obj, arm)


def attach(obj, arm):
    mw = obj.matrix_world.copy()
    obj.parent = arm
    obj.matrix_world = mw
    if not any(m.type == "ARMATURE" for m in obj.modifiers):
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm


def body_bvh(body):
    me = body.data
    verts = [body.matrix_world @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    return BVHTree.FromPolygons(verts, polys)


def _smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def snug_shoulders(spec, arm, body, parts, radius=0.16, gap=0.005):
    """Pull tops back onto the deltoids. MakeHuman garments keep their A-pose offset
    over the shoulder cap, which reads as square foam pads once the arms hang down;
    within `radius` of each shoulder joint, vertices standing further than `gap` off
    the (unmasked) body are moved in along the surface normal, with a smooth falloff."""
    bvh = body_bvh(body)
    keys = [k for k in spec.get("clothes", []) if not k.startswith("shoes")]
    joints = [bone_head(arm, f"upperarm_{s}") for s in ("l", "r")]
    for key in keys:
        o = parts.get(key)
        if o is None:
            continue
        inv = o.matrix_world.inverted()
        moved = 0
        for v in o.data.vertices:
            co = o.matrix_world @ v.co
            w = max(_smoothstep(1.0 - (co - j).length / radius) for j in joints)
            if w <= 0.0:
                continue
            loc, nrm, _i, _d = bvh.find_nearest(co)
            if loc is None:
                continue
            off = (co - loc).dot(nrm)
            if off <= gap:
                continue
            v.co = inv @ (co - nrm * (off - gap) * w)
            moved += 1
        # relax the shoulder region so the low-poly cap rounds off instead of creasing
        nbrs = {}
        for e in o.data.edges:
            i, j = e.vertices
            nbrs.setdefault(i, []).append(j)
            nbrs.setdefault(j, []).append(i)
        wts = {}
        for v in o.data.vertices:
            co = o.matrix_world @ v.co
            w = max(_smoothstep(1.0 - (co - jt).length / radius) for jt in joints)
            if w > 0.0 and len(nbrs.get(v.index, ())) >= 3:
                wts[v.index] = w * 0.5
        for _ in range(3):
            cos = [v.co.copy() for v in o.data.vertices]
            for i, w in wts.items():
                avg = sum((cos[j] for j in nbrs[i]), Vector()) / len(nbrs[i])
                o.data.vertices[i].co = cos[i].lerp(avg, w)
        for i in wts:
            co = o.matrix_world @ o.data.vertices[i].co
            loc, nrm, _x, _d = bvh.find_nearest(co)
            if loc is not None and (co - loc).dot(nrm) < gap * 0.6:
                o.data.vertices[i].co = inv @ (loc + nrm * gap * 0.6)
        o.data.update()
        print("SNUG", key, moved)


def push_outside(obj, bvh, margin):
    """Move vertices of obj that are closer than margin to (or inside) the body surface outward."""
    for v in obj.data.vertices:
        co = obj.matrix_world @ v.co
        loc, nrm, _i, dist = bvh.find_nearest(co)
        if loc is None:
            continue
        side = (co - loc).dot(nrm)
        if side < margin:
            new = loc + nrm * margin
            v.co = obj.matrix_world.inverted() @ new


# --------------------------------------------------------------------------- UV raster & texture ops

def raster(obj, size):
    """Rest-position raster in UV space: pos (H,W,3), nrm (H,W,3), face (H,W) (-1 = empty)."""
    me = obj.data
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data
    uv = np.zeros(len(uvl) * 2, np.float32)
    uvl.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    co = np.zeros(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(obj.matrix_world)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    no = np.zeros(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("normal", no)
    no = no.reshape(-1, 3)
    n = len(me.loop_triangles)
    loops = np.zeros(n * 3, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    loops = loops.reshape(-1, 3)
    verts = np.zeros(n * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", verts)
    verts = verts.reshape(-1, 3)
    polys = np.zeros(n, np.int32)
    me.loop_triangles.foreach_get("polygon_index", polys)
    H = W = size
    pos = np.zeros((H, W, 3), np.float32)
    nrm = np.zeros((H, W, 3), np.float32)
    face = np.full((H, W), -1, np.int32)
    for t in range(n):
        p = uv[loops[t]].copy()
        p[:, 0] = (p[:, 0] % 1.0) * W if (p[:, 0].max() > 1.0001 or p[:, 0].min() < -1e-4) else p[:, 0] * W
        p[:, 1] = (1.0 - p[:, 1]) * H
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        l3 = 1 - l1 - l2
        eps = -0.02
        inside = (l1 >= eps) & (l2 >= eps) & (l3 >= eps)
        if not inside.any():
            continue
        bary = np.stack([l1[inside], l2[inside], l3[inside]], -1)
        yy = (ys[inside] - 0.5).astype(int)
        xx = (xs[inside] - 0.5).astype(int)
        pos[yy, xx] = bary @ co[verts[t]]
        nrm[yy, xx] = bary @ no[verts[t]]
        face[yy, xx] = polys[t]
    return pos, nrm, face


def dilate(arr, valid, iters=6):
    arr = arr.copy()
    valid = valid.copy()
    for _ in range(iters):
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh = np.roll(np.roll(arr, dy, 0), dx, 1)
            sv = np.roll(np.roll(valid, dy, 0), dx, 1)
            take = sv & ~valid
            arr[take] = sh[take]
            valid = valid | take
    return arr, valid


def img_to_np(path, size):
    im = Image.open(path).convert("RGBA")
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255.0


def np_to_png(arr, path):
    a = np.clip(arr * 255 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(a, "RGBA" if a.shape[2] == 4 else "RGB").save(path)
    return path


def srgb(c):
    return np.array([int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5)], np.float32)


def lum(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def shading_of(rgb, mask, strength=1.0, blur=0):
    """Relative shading (folds, seams) of a texture region, ~1.0 at the region median.
    blur (px) softens printed artwork in the source garment so only folds survive."""
    L = lum(rgb)
    if blur:
        L = np.asarray(Image.fromarray((np.clip(L, 0, 1) * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(blur))).astype(np.float32) / 255.0
    med = np.median(L[mask]) if mask.any() else 0.5
    s = (L / max(med, 1e-3))
    s = np.clip(s, 0.35, 1.6)
    return 1 + (s - 1) * strength


def face_regions(obj, arm, waist_z):
    """Classify faces as 'top' or 'bottom' by bone weights, then by UV island majority."""
    ws = weights_of(obj)
    me = obj.data
    raw = []
    for p in me.polygons:
        top = bot = 0.0
        for vi in p.vertices:
            for b, w in ws[vi].items():
                if b in TOP_BONES:
                    top += w
                elif b in BOTTOM_BONES:
                    bot += w
                elif b == "pelvis":
                    if (obj.matrix_world @ me.vertices[vi].co).z > waist_z:
                        top += w
                    else:
                        bot += w
        raw.append("top" if top >= bot else "bottom")
    # UV islands via union-find over edges with continuous UVs
    parent = list(range(len(me.polygons)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    uvl = me.uv_layers.active.data
    edge_map = {}
    for p in me.polygons:
        for li in p.loop_indices:
            lp = me.loops[li]
            nxt = me.loops[p.loop_indices[(list(p.loop_indices).index(li) + 1) % p.loop_total]]
            key = tuple(sorted((lp.vertex_index, nxt.vertex_index)))
            uva = tuple(round(x, 4) for x in uvl[li].uv)
            uvb = tuple(round(x, 4) for x in uvl[nxt.index].uv)
            ent = {lp.vertex_index: uva, nxt.vertex_index: uvb}
            if key in edge_map:
                op, oent = edge_map[key]
                if all(oent[k] == ent[k] for k in ent):
                    ra, rb = find(op), find(p.index)
                    if ra != rb:
                        parent[ra] = rb
            else:
                edge_map[key] = (p.index, ent)
    votes = {}
    for i, r in enumerate(raw):
        root = find(i)
        v = votes.setdefault(root, [0, 0])
        v[0 if r == "top" else 1] += me.polygons[i].area
    return ["top" if votes[find(i)][0] >= votes[find(i)][1] else "bottom" for i in range(len(raw))]


# ---- patterns: fn(pos (N,3), nrm (N,3)) -> rgb (N,3)

def pat_solid(color):
    c = srgb(color)
    return lambda pos, nrm: np.broadcast_to(c, pos.shape).copy()


def pat_leg_stripes(a, b, width, duty=0.5):
    ca, cb = srgb(a), srgb(b)

    def f(pos, nrm):
        xc = np.where(pos[:, 0] >= 0, 0.09, -0.09)
        ang = np.arctan2(pos[:, 1] - 0.0, pos[:, 0] - xc)
        s = ang * 0.075 / width
        on = (s - np.floor(s)) < duty
        return np.where(on[:, None], ca, cb)
    return f


def pat_check(base, line1, line2, period):
    cb, c1, c2 = srgb(base), srgb(line1), srgb(line2)

    def f(pos, nrm):
        u = (pos[:, 0] + pos[:, 1] * 0.7) / period
        v = pos[:, 2] / period
        fu = u - np.floor(u)
        fv = v - np.floor(v)
        out = np.broadcast_to(cb, pos.shape).copy()
        bu = fu < 0.22
        bv = fv < 0.22
        out[bu] = out[bu] * 0.45 + c1 * 0.55
        out[bv] = out[bv] * 0.45 + c1 * 0.55
        thin_u = np.abs(fu - 0.6) < 0.04
        thin_v = np.abs(fv - 0.6) < 0.04
        out[thin_u | thin_v] = c2
        return out
    return f


def pat_block_print(base, motif, accent, period):
    cb, cm, ca = srgb(base), srgb(motif), srgb(accent)

    def f(pos, nrm):
        ang = np.arctan2(pos[:, 1], pos[:, 0])
        u = ang * 0.16 / period
        v = pos[:, 2] / period
        row = np.floor(v)
        u = u + 0.5 * (row % 2)
        fu = u - np.floor(u) - 0.5
        fv = v - row - 0.5
        r = np.sqrt(fu * fu + fv * fv)
        petal = np.abs(np.cos(np.arctan2(fv, fu) * 3)) * 0.18 + 0.12
        out = np.broadcast_to(cb, pos.shape).copy()
        out[r < petal] = cm
        out[r < 0.07] = ca
        return out
    return f


def recolor(obj, arm, size, rules, out_path, base_path, waist_z, extra=None):
    """rules: {'top'|'bottom': (pattern_fn, shade_strength) or None}. Writes out_path."""
    base = img_to_np(base_path, size)
    pos, nrm, face = raster(obj, size)
    regions = face_regions(obj, arm, waist_z)
    reg_arr = np.array([0 if r == "top" else 1 for r in regions] + [2], np.int32)
    region_img = reg_arr[face]  # face -1 -> index -1 -> 2
    region_img[face < 0] = 2
    out = base.copy()
    for ri, key in ((0, "top"), (1, "bottom")):
        rule = rules.get(key)
        if rule is None:
            continue
        pat, strength = rule[0], rule[1]
        blur = rule[2] if len(rule) > 2 else 0
        mask = region_img == ri
        p2, m2 = dilate(pos, mask, 5)
        n2, _ = dilate(nrm, mask, 5)
        grow = m2 & ~(region_img == (1 - ri))
        cols = pat(p2[grow], n2[grow])
        sh = shading_of(base[..., :3], mask, strength, blur)[grow]
        out[grow, :3] = np.clip(cols * sh[:, None], 0, 1)
    if extra:
        extra(out, pos, nrm, face, region_img)
    np_to_png(out, out_path)
    return out_path


def tint_texture(src, dst, target_hex, size, keep_alpha=True, contrast=1.0):
    a = img_to_np(src, size)
    rgb = a[..., :3]
    m = a[..., 3] > 0.5
    mean = rgb[m].mean(0) if m.any() else rgb.reshape(-1, 3).mean(0)
    tgt = srgb(target_hex)
    L = lum(rgb)
    Lm = L[m].mean() if m.any() else L.mean()
    rel = np.clip(((L / max(Lm, 1e-3)) - 1) * contrast + 1, 0.2, 2.2)
    # keep a little of the original chroma variation (lips, cheeks)
    chroma = rgb / np.maximum(L[..., None], 1e-3)
    chroma_mean = mean / max(lum(mean[None])[0], 1e-3)
    var = np.clip(chroma / chroma_mean, 0.7, 1.4)
    out = tgt * rel[..., None] * (var ** 0.5)
    a[..., :3] = np.clip(out, 0, 1)
    if not keep_alpha:
        a[..., 3] = 1
    np_to_png(a, dst)
    return dst


def fix_eye_texture(src, dst, iris_hex="#3a2314", size=256):
    """MakeHuman 'brown' eyes read maroon: repaint the iris dark brown and calm the sclera veins."""
    a = img_to_np(src, size)
    rgb = a[..., :3]
    L = lum(rgb)
    mx, mn = rgb.max(-1), rgb.min(-1)
    iris = ((rgb[..., 0] - rgb[..., 2]) > 0.1) & ((mx - mn) > 0.12) & (L < 0.55)
    tgt = srgb(iris_hex)
    rel = np.clip(L / max(float(np.median(L[iris])) if iris.any() else 0.3, 1e-3), 0.25, 1.8)
    rgb[iris] = np.clip(tgt * rel[iris][:, None], 0, 1)
    sclera = (L > 0.5) & ~iris
    white = srgb("#ece8e2")
    rgb[sclera] = np.clip(white * (L[sclera] / max(float(np.median(L[sclera])), 1e-3))[:, None] * 0.97, 0, 1)
    a[..., :3] = rgb
    np_to_png(a, dst)
    return dst


def paint_stubble(body, png_path, strength=0.5, color_hex="#1b1512", size=1024, moustache_band=True, seed=3):
    """Darken the beard area of the skin texture (UV raster at rest) with a speckled stubble."""
    base = img_to_np(png_path, size)
    pos, _nrm, face = raster(body, size)
    valid = face >= 0
    lips = np.array([tuple(p) for p in lip_top(body)], np.float32)
    ears = ear_points(body) or {}
    mc = lips.mean(0)
    lz0, lz1 = float(lips[:, 2].min()), float(lips[:, 2].max())
    lhw = float(np.abs(lips[:, 0] - mc[0]).max())
    ear_y = float(np.mean([e["center"].y for e in ears.values()])) if ears else mc[1] + 0.09
    ear_x = float(np.mean([abs(e["center"].x) for e in ears.values()])) if ears else 0.075
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]

    def ramp(v, lo, hi):
        return np.clip((v - lo) / (hi - lo), 0.0, 1.0)

    # soft 3D masks (no hard box edges -> no blotches): below the mouth corners down under the jaw,
    # forward of the ears; a moustache band above the upper lip
    jaw = ramp(mc[2] + 0.012 - z, 0.0, 0.018) * ramp(z - (mc[2] - 0.095), 0.0, 0.02) \
        * ramp((ear_y - 0.01) - y, 0.0, 0.025) * ramp((ear_x - 0.004) - np.abs(x), 0.0, 0.015)
    must = ramp(z - (lz1 - 0.002), 0.0, 0.003) * ramp((lz1 + 0.02) - z, 0.0, 0.006) \
        * ramp((lhw + 0.012) - np.abs(x - mc[0]), 0.0, 0.01) * (y < mc[1] + 0.025)
    lip = ramp((lhw + 0.001) - np.abs(x - mc[0]), 0.0, 0.004) * ramp(z - (lz0 - 0.004), 0.0, 0.003) \
        * ramp((lz1 + 0.001) - z, 0.0, 0.002) * (y < mc[1] + 0.014)
    region = np.maximum(jaw, must if moustache_band else 0.0) * (1.0 - lip) * valid
    rng = np.random.default_rng(seed)
    # fine hair dots (1-2 texels) over a light shadow tone
    speck = rng.random((size, size)).astype(np.float32)
    dots = (speck > 0.55).astype(np.float32) * rng.uniform(0.6, 1.0, (size, size)).astype(np.float32)
    dots = np.asarray(Image.fromarray((dots * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.45))) / 255.0
    m = region * (0.38 + 0.62 * dots)
    col = srgb(color_hex)
    k = (m * strength)[..., None]
    base[..., :3] = base[..., :3] * (1 - k) + col * k
    np_to_png(base, png_path)
    return png_path


def material_image_path(obj):
    for s in obj.material_slots:
        if s.material and s.material.node_tree:
            for n in s.material.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and "diffuse" in n.label.lower():
                    return bpy.path.abspath(n.image.filepath)
    for s in obj.material_slots:
        if s.material and s.material.node_tree:
            for n in s.material.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    return bpy.path.abspath(n.image.filepath)
    return None


def set_single_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


# --------------------------------------------------------------------------- geometry builders

def lathe(profile, segs, name, uv_fn=None, cap_top=False, cap_bottom=True):
    """profile: [(r, z)] bottom->top. uv_fn(theta, z, r) -> (u, v)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rings = []
    for r, z in profile:
        ring = []
        for i in range(segs):
            th = 2 * math.pi * i / segs
            ring.append(bm.verts.new((r * math.sin(th), -r * math.cos(th), z)))
        rings.append(ring)
    for j in range(len(rings) - 1):
        for i in range(segs):
            a, b = rings[j][i], rings[j][(i + 1) % segs]
            c, d = rings[j + 1][(i + 1) % segs], rings[j + 1][i]
            f = bm.faces.new((a, b, c, d))
            if uv_fn:
                for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                    th = 2 * math.pi * ii / segs
                    lp[uvl].uv = uv_fn(th, profile[jj][1], profile[jj][0])
    if cap_bottom and profile[0][0] > 1e-4:
        f = bm.faces.new(list(reversed(rings[0])))
        if uv_fn:
            for lp in f.loops:
                lp[uvl].uv = uv_fn(0.0, profile[0][1], 0.0)
    if cap_top and profile[-1][0] > 1e-4:
        f = bm.faces.new(rings[-1])
        if uv_fn:
            for lp in f.loops:
                lp[uvl].uv = uv_fn(0.0, profile[-1][1], 0.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_from_bm(bm, name)


def rounded_box(size, name, bevel=0.02, segs=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, affect="EDGES", profile=0.5)
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            c = lp.vert.co
            if abs(n.y) > 0.6:
                lp[uvl].uv = (c.x / size[0] + 0.5, c.z / size[2] + 0.5)
            elif abs(n.x) > 0.6:
                lp[uvl].uv = (c.y / size[1] + 0.5, c.z / size[2] + 0.5)
            else:
                lp[uvl].uv = (c.x / size[0] + 0.5, c.y / size[1] + 0.5)
    return mesh_from_bm(bm, name)


def ribbon(points, normals, width, name, thick=0.004, sides=10):
    """Strap along points; normals give the outward direction (ribbon lies on surface).

    Normals are smoothed and made orthogonal to the path so the strap cannot twist into
    faceted slabs, and the cross-section is a flattened ellipse (rolled edges) shaded smooth."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    n = len(points)
    tans = [(points[min(i + 1, n - 1)] - points[max(i - 1, 0)]).normalized() for i in range(n)]
    nrm = [v.normalized() for v in normals]
    for _ in range(6):
        nrm = [nrm[0]] + [(nrm[i - 1] + nrm[i] * 2 + nrm[i + 1]).normalized() for i in range(1, n - 1)] + [nrm[-1]]
    frames = []
    for t, nm in zip(tans, nrm):
        nm = (nm - t * nm.dot(t)).normalized()
        frames.append((t.cross(nm).normalized(), nm))
    rows = []
    for p, (side, nm) in zip(points, frames):
        ring = []
        for k in range(sides):
            a = 2 * math.pi * k / sides
            ring.append(bm.verts.new(p + side * (math.cos(a) * width / 2) + nm * (thick / 2 + math.sin(a) * thick / 2)))
        rows.append(ring)
    # u across the width (0 -> 1, mirrored on the underside), v along the length (metres)
    acc = [0.0]
    for i in range(1, n):
        acc.append(acc[-1] + (points[i] - points[i - 1]).length)
    u_of = [0.5 + 0.5 * math.cos(2 * math.pi * k / sides) for k in range(sides)]
    for i in range(n - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            f = bm.faces.new((rows[i][k], rows[i][k2], rows[i + 1][k2], rows[i + 1][k]))
            f.smooth = True
            for lp, (kk, ii) in zip(f.loops, ((k, i), (k2, i), (k2, i + 1), (k, i + 1))):
                lp[uvl].uv = (u_of[kk], acc[ii])
    for ring, cap in ((rows[0], True), (rows[-1], True)):
        if cap:
            bm.faces.new(ring)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_from_bm(bm, name)


def surface_path(bvh, pts, offset, smooth=4, post=0):
    """Project a polyline onto the body surface, smooth, offset outward. Returns points, normals."""
    proj = []
    for p in pts:
        loc, _n, _i, _d = bvh.find_nearest(p)
        proj.append(loc if loc is not None else p)
    for _ in range(smooth):
        proj = [proj[0]] + [(proj[i - 1] + proj[i] * 2 + proj[i + 1]) / 4 for i in range(1, len(proj) - 1)] + [proj[-1]]
    pts = proj
    out, nrms = [], []
    for p in pts:
        loc, nrm, _i, _d = bvh.find_nearest(p)
        if loc is None:
            out.append(p)
            nrms.append(Vector((0, -1, 0)))
            continue
        out.append(loc + nrm * offset)
        nrms.append(nrm)
    # nearest-point re-projection can jump between faces: relax the offset path a little too
    # (only for closed loops like chains: on straps this cut the path through the shoulders)
    for _ in range(post):
        out = [out[0]] + [(out[i - 1] + out[i] * 2 + out[i + 1]) / 4 for i in range(1, len(out) - 1)] + [out[-1]]
    return out, nrms


def surface_hit(bvh, origin, direction, dist=2.0):
    """First hit of a ray; returns (location, normal) or (None, None)."""
    loc, nrm, _i, _d = bvh.ray_cast(origin, direction, dist)
    return loc, nrm


def polyline(ctrl, per=6):
    pts = []
    for a, b in zip(ctrl[:-1], ctrl[1:]):
        for i in range(per):
            pts.append(a.lerp(b, i / per))
    pts.append(ctrl[-1])
    return pts


def decal(targets_bvh, image, name, center, width, height, direction=Vector((0, 1, 0)), up=Vector((0, 0, 1)),
          offset=0.003, res=8, start=0.6):
    """Grid decal projected along `direction` onto a surface (BVH). center is on the near side."""
    right = direction.cross(up).normalized()
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = []
    for j in range(res + 1):
        row = []
        for i in range(res + 1):
            u, v = i / res, j / res
            p = center + right * (u - 0.5) * width + up * (v - 0.5) * height
            origin = p - direction * start
            hit, nrm, _i, _d = targets_bvh.ray_cast(origin, direction, start * 2)
            if hit is None:
                hit, nrm = p, -direction
            row.append((bm.verts.new(hit + nrm * offset), (u, v)))
        grid.append(row)
    for j in range(res):
        for i in range(res):
            q = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
            f = bm.faces.new([x[0] for x in q])
            for lp, (_v, uv) in zip(f.loops, q):
                lp[uvl].uv = uv
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = mesh_from_bm(bm, name)
    # make faces point away from the surface (toward -direction)
    me = obj.data
    if me.polygons and me.polygons[0].normal.dot(direction) > 0:
        for p in me.polygons:
            p.flip()
    mat = mat_principled("logo_" + name, image=image, rough=0.7, alpha="tex")
    set_single_material(obj, mat)
    obj["keep_res"] = True
    return obj


def bvh_of(objs):
    verts, polys = [], []
    for o in objs:
        base = len(verts)
        dg = bpy.context.evaluated_depsgraph_get()
        me = o.data
        verts.extend(o.matrix_world @ v.co for v in me.vertices)
        polys.extend(tuple(base + i for i in p.vertices) for p in me.polygons)
    return BVHTree.FromPolygons(verts, polys)


def logo_image(fname, name, recolor_hex=None, pad=0.06, bg=None, max_px=512):
    im = Image.open(os.path.join(LOGO_DIR, fname)).convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    if recolor_hex:
        c = srgb(recolor_hex)
        a = np.asarray(im).astype(np.float32) / 255
        a[..., :3] = c
        im = Image.fromarray((a * 255).astype(np.uint8), "RGBA")
    w, h = im.size
    p = int(max(w, h) * pad)
    canvas = Image.new("RGBA", (w + 2 * p, h + 2 * p), (0, 0, 0, 0) if bg is None else bg)
    canvas.alpha_composite(im, (p, p))
    canvas.thumbnail((max_px, max_px), Image.LANCZOS)
    path = os.path.join(WORK, f"logo_{name}.png")
    canvas.save(path)
    img = load_image(path, f"logo_{name}")
    return img, canvas.size[0] / canvas.size[1]


# --------------------------------------------------------------------------- landmarks on the body

def ear_points(body):
    vg = body.vertex_groups.get("ears")
    pts = {"l": [], "r": []}
    if vg is None:
        return None
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == vg.index and g.weight > 0.5:
                co = body.matrix_world @ v.co
                pts["l" if co.x > 0 else "r"].append(co)
    res = {}
    for s, ps in pts.items():
        if not ps:
            continue
        c = sum(ps, Vector()) / len(ps)
        low = min(ps, key=lambda p: p.z)
        outer = max(ps, key=lambda p: abs(p.x))
        res[s] = {"center": c, "lobe": low, "outer": outer}
    return res


def lip_top(body):
    vg = body.vertex_groups.get("lips")
    pts = []
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == vg.index and g.weight > 0.5:
                pts.append(body.matrix_world @ v.co)
    return pts


def hand_frame(arm, side, posed=None):
    """World frame of a hand at rest: origin, finger dir, thumb dir, palm normal (toward body)."""
    h = bone_head(arm, f"hand_{side}")
    t = bone_tail(arm, f"hand_{side}")
    fdir = (t - h).normalized()
    thumb = bone_head(arm, f"thumb_01_{side}")
    pinky = bone_head(arm, f"pinky_01_{side}")
    tdir = (thumb - pinky)
    tdir = (tdir - fdir * tdir.dot(fdir)).normalized()
    palm = fdir.cross(tdir).normalized()
    if palm.dot(Vector((-h.x, 0, 0))) < 0:
        palm = -palm
    return h, fdir, tdir, palm


# --------------------------------------------------------------------------- hold pose (arm carrying a drink)

def hold_pose(arm, side, upper_dir, fore_dir, twist_deg=0.0, hand_bend_deg=0.0):
    """World rest-frame rotations for upperarm/lowerarm/hand so the forearm is raised."""
    out = {}
    rest = {n: (arm.matrix_world @ arm.data.bones[n].matrix_local) for n in
            (f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}")}
    for bone, d in ((f"upperarm_{side}", upper_dir), (f"lowerarm_{side}", fore_dir), (f"hand_{side}", fore_dir)):
        r = rest[bone].to_quaternion()
        y = r @ Vector((0, 1, 0))
        swing = y.rotation_difference(Vector(d).normalized())
        q = swing @ r
        if bone.startswith("lowerarm") or bone.startswith("hand"):
            q = Quaternion(Vector(d).normalized(), math.radians(twist_deg)) @ q
        if bone.startswith("hand") and hand_bend_deg:
            q = q @ Quaternion((1, 0, 0), math.radians(hand_bend_deg))
        out[bone] = q
    return out


def posed_hand_matrix(arm, hold, side):
    """World matrix of the hand bone in the hold pose (at rest spine)."""
    up = f"upperarm_{side}"
    lo = f"lowerarm_{side}"
    ha = f"hand_{side}"
    b_up = arm.data.bones[up]
    b_lo = arm.data.bones[lo]
    b_ha = arm.data.bones[ha]
    head_up = arm.matrix_world @ b_up.head_local
    m_up = Matrix.Translation(head_up) @ hold[up].to_matrix().to_4x4()
    head_lo = m_up @ Vector((0, b_up.length, 0))
    m_lo = Matrix.Translation(head_lo) @ hold[lo].to_matrix().to_4x4()
    head_ha = m_lo @ Vector((0, b_lo.length, 0))
    m_ha = Matrix.Translation(head_ha) @ hold[ha].to_matrix().to_4x4()
    return m_ha, b_ha.length


def pose_prop_to_rest(obj, arm, hold, side):
    """A prop modelled in the posed hand frame is moved into the rest (bind) hand frame."""
    m_posed, _ = posed_hand_matrix(arm, hold, side)
    m_rest = arm.matrix_world @ arm.data.bones[f"hand_{side}"].matrix_local
    obj.data.transform(m_rest @ m_posed.inverted())
    obj.data.update()


# --------------------------------------------------------------------------- export & render

def web_materials(objs, size_map):
    """Rebuild every material as a plain Principled with a resized base-colour image."""
    done = {}
    for o in objs:
        for slot in o.material_slots:
            m = slot.material
            if m is None or m.name in done:
                continue
            nt = m.node_tree
            img = None
            alpha_linked = False
            if nt:
                for n in nt.nodes:
                    if n.type == "BSDF_PRINCIPLED":
                        alpha_linked = n.inputs["Alpha"].is_linked
                for n in nt.nodes:
                    if n.type == "TEX_IMAGE" and n.image and ("normal" not in n.label.lower()):
                        img = n.image
                        break
            px = size_map(m.name)
            if img is not None:
                src = bpy.path.abspath(img.filepath) if img.filepath else None
                path = os.path.join(WORK, f"tex_{m.name.replace('.', '_')}.png")
                if src and os.path.exists(src):
                    im = Image.open(src).convert("RGBA")
                    im.thumbnail((px, px), Image.LANCZOS)
                    if not alpha_linked:
                        im = im.convert("RGB")
                    im.save(path)
                    img = load_image(path, f"tex_{m.name}" + ("_a" if alpha_linked else ""))
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
            col = tuple(bsdf.inputs["Base Color"].default_value) if bsdf else (0.8, 0.8, 0.8, 1)
            rough = bsdf.inputs["Roughness"].default_value if bsdf else 0.85
            metal = bsdf.inputs["Metallic"].default_value if bsdf else 0.0
            a = bsdf.inputs["Alpha"].default_value if bsdf and not alpha_linked else 1.0
            name = m.name
            new = mat_principled(name + "_web", color=col, image=img, rough=max(rough, 0.35), metal=metal,
                                 alpha="tex" if alpha_linked else float(a))
            done[name] = new
        for i, slot in enumerate(o.material_slots):
            if slot.material and slot.material.name in done:
                o.material_slots[i].material = done[slot.material.name]
    for m, new in done.items():
        pass


def decimate(obj, ratio):
    if ratio >= 0.999:
        return
    mod = obj.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    # decimate must come before the armature modifier to apply
    with bpy.context.temp_override(object=obj, active_object=obj):
        while obj.modifiers[0].name != "Dec":
            bpy.ops.object.modifier_move_up(modifier="Dec")
    apply_modifier(obj, "Dec")


def export_glb(arm, path):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    for o in arm.children:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    kw = dict(filepath=path, export_format="GLB", use_selection=True, export_skins=True,
              export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True,
              export_image_format="WEBP", export_image_quality=88,
              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
              export_def_bones=True, export_yup=True, export_apply=False, export_materials="EXPORT",
              export_morph=False, export_extras=True, export_optimize_animation_size=True)
    try:
        bpy.ops.export_scene.gltf(**kw)
    except TypeError as e:
        print("GLTF kw error", e)
        for k in ("export_optimize_animation_size", "export_def_bones", "export_image_quality"):
            kw.pop(k, None)
        bpy.ops.export_scene.gltf(**kw)


HDRI = str(blr_paths.CHARS_DIR / "hdri" / "palermo_sidewalk_2k.hdr")
BACKPLATE = str(blr_paths.CHARS_DIR / "refs" / "bg_jayanagar.jpg")


def render_shading():
    """Offline-only material tweaks for Cycles stills (the GLB keeps plain PBR for the toon look):
    subsurface skin with a little sheen variation, glossy eyes, soft cloth."""
    for m in bpy.data.materials:
        if not m.node_tree:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        n = m.name.lower()
        if "body" in n or n.startswith("skin"):
            bsdf.inputs["Subsurface Weight"].default_value = 0.22
            bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.25)
            bsdf.inputs["Subsurface Scale"].default_value = 0.012
            bsdf.inputs["Roughness"].default_value = 0.52
            bsdf.inputs["Specular IOR Level"].default_value = 0.45
            nt = m.node_tree
            if not any(x.type == "BUMP" for x in nt.nodes):
                # pores (fine cellular) + soft micro-relief
                pores = nt.nodes.new("ShaderNodeTexVoronoi")
                pores.inputs["Scale"].default_value = 2600.0
                pores.feature = "F1"
                noise = nt.nodes.new("ShaderNodeTexNoise")
                noise.inputs["Scale"].default_value = 700.0
                noise.inputs["Detail"].default_value = 4.0
                mix = nt.nodes.new("ShaderNodeMath")
                mix.operation = "MULTIPLY_ADD"
                mix.inputs[1].default_value = 0.6
                nt.links.new(pores.outputs["Distance"], mix.inputs[0])
                nt.links.new(noise.outputs["Fac"], mix.inputs[2])
                bump = nt.nodes.new("ShaderNodeBump")
                bump.inputs["Strength"].default_value = 0.12
                bump.inputs["Distance"].default_value = 0.0004
                nt.links.new(mix.outputs[0], bump.inputs["Height"])
                nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
                # roughness variation: oilier (glossier) patches, broad noise
                rn = nt.nodes.new("ShaderNodeTexNoise")
                rn.inputs["Scale"].default_value = 18.0
                rmap = nt.nodes.new("ShaderNodeMapRange")
                rmap.inputs["To Min"].default_value = 0.36
                rmap.inputs["To Max"].default_value = 0.62
                nt.links.new(rn.outputs["Fac"], rmap.inputs["Value"])
                nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])
        elif "low-poly" in n or n.startswith("eyes"):
            bsdf.inputs["Roughness"].default_value = 0.06
            bsdf.inputs["Specular IOR Level"].default_value = 0.8
        elif "hair" in n or "short" in n or "braid" in n or "ponytail" in n:
            # r2 critic: glossy anisotropic cards glinted as white/grey streaks -> softer, duller sheen
            bsdf.inputs["Roughness"].default_value = 0.58
            bsdf.inputs["Specular IOR Level"].default_value = 0.28
            bsdf.inputs["Coat Weight"].default_value = 0.0
            if "Anisotropic" in bsdf.inputs:
                bsdf.inputs["Anisotropic"].default_value = 0.3
                nt = m.node_tree
                if not any(x.type == "TANGENT" for x in nt.nodes):
                    tg = nt.nodes.new("ShaderNodeTangent")
                    tg.direction_type = "UV_MAP"
                    nt.links.new(tg.outputs["Tangent"], bsdf.inputs["Tangent"])
        elif any(k in n for k in ("glass", "steel", "tumbler", "bottle", "kingfisher", "airpod", "jhumka")):
            pass
        elif "teeth" in n:
            bsdf.inputs["Roughness"].default_value = 0.3
            bsdf.inputs["Subsurface Weight"].default_value = 0.1
            nt = m.node_tree
            tex = next((x for x in nt.nodes if x.type == "TEX_IMAGE"), None)
            if tex is not None and not any(x.type == "HUE_SAT" for x in nt.nodes):
                # MakeHuman teeth texture renders grey/dirty in the mouth shadow: cleaner, brighter enamel
                hs = nt.nodes.new("ShaderNodeHueSaturation")
                hs.inputs["Saturation"].default_value = 0.6
                hs.inputs["Value"].default_value = 1.45
                nt.links.new(tex.outputs["Color"], hs.inputs["Color"])
                nt.links.new(hs.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            bsdf.inputs["Roughness"].default_value = max(0.7, bsdf.inputs["Roughness"].default_value)
            bsdf.inputs["Sheen Weight"].default_value = 0.25
            bsdf.inputs["Sheen Roughness"].default_value = 0.5
            if any(k in n for k in ("logo", "decal", "tape", "buckle", "clip", "card", "heel", "stud", "chain",
                                    "bangle", "watch", "bindi")):
                continue
            nt = m.node_tree
            if not any(x.type == "BUMP" for x in nt.nodes):
                # cloth: soft wrinkles + fine weave
                wr = nt.nodes.new("ShaderNodeTexNoise")
                wr.inputs["Scale"].default_value = 22.0
                wr.inputs["Detail"].default_value = 3.0
                wr.inputs["Distortion"].default_value = 0.6
                weave = nt.nodes.new("ShaderNodeTexWave")
                weave.inputs["Scale"].default_value = 900.0
                weave.wave_type = "RINGS"
                mixw = nt.nodes.new("ShaderNodeMath")
                mixw.operation = "MULTIPLY_ADD"
                mixw.inputs[1].default_value = 0.08
                nt.links.new(weave.outputs["Fac"], mixw.inputs[0])
                nt.links.new(wr.outputs["Fac"], mixw.inputs[2])
                bump = nt.nodes.new("ShaderNodeBump")
                bump.inputs["Strength"].default_value = 0.35
                bump.inputs["Distance"].default_value = 0.004
                nt.links.new(mixw.outputs[0], bump.inputs["Height"])
                nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def setup_render(samples, size):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type != "CPU"
            break
        except Exception:  # noqa: BLE001
            continue
    sc.cycles.device = "GPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x = size
    sc.render.resolution_y = int(size * 1.25)
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    world = bpy.data.worlds.get("W") or bpy.data.worlds.new("W")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if os.path.exists(HDRI) and not any(n.type == "TEX_ENVIRONMENT" for n in nt.nodes):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(HDRI, check_existing=True)
        mapping = nt.nodes.new("ShaderNodeMapping")
        coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping.inputs["Rotation"].default_value = (0, 0, math.radians(200))
        nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs[0])
        bg.inputs[1].default_value = 0.7
    elif not os.path.exists(HDRI):
        bg.inputs[0].default_value = (0.62, 0.66, 0.72, 1)
        bg.inputs[1].default_value = 0.55
    # ground: shadow catcher on a transparent film (composited over a street backplate)
    if "Ground" not in bpy.data.objects:
        bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
        g = bpy.context.active_object
        g.name = "Ground"
        g.data.materials.append(mat_principled("ground_render", color=(0.42, 0.40, 0.38, 1), rough=0.9))
    bpy.data.objects["Ground"].is_shadow_catcher = True
    if "Backdrop" in bpy.data.objects:
        bpy.data.objects["Backdrop"].hide_render = True
    # key (warm late-morning sun), soft fill, cool rim from behind
    sun = bpy.data.objects.get("Sun") or link(bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")))
    sun.data.energy = 3.2
    sun.data.color = (1.0, 0.92, 0.82)
    sun.data.angle = math.radians(2.5)
    sun.rotation_euler = (math.radians(50), math.radians(8), math.radians(-35))
    fill = bpy.data.objects.get("Fill") or link(bpy.data.objects.new("Fill", bpy.data.lights.new("Fill", "AREA")))
    fill.data.energy = 120
    fill.data.size = 3
    fill.location = (2.5, -3.0, 2.0)
    fill.rotation_euler = (Vector((0, 0, 1.2)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    rim = bpy.data.objects.get("Rim") or link(bpy.data.objects.new("Rim", bpy.data.lights.new("Rim", "AREA")))
    rim.data.energy = 260
    rim.data.size = 1.2
    rim.data.color = (0.85, 0.92, 1.0)
    rim.location = (-1.6, 2.4, 2.3)
    rim.rotation_euler = (Vector((0, 0, 1.3)) - rim.location).to_track_quat("-Z", "Y").to_euler()
    render_shading()


def composite_backplate(path, blur=3.0, plate=None):
    """Put a transparent-film render over a softly blurred Bengaluru footpath photo."""
    plate = plate or BACKPLATE
    if not os.path.exists(plate):
        return path
    fg = Image.open(path).convert("RGBA")
    W, H = fg.size
    bg = Image.open(plate).convert("RGB")
    s = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * s) + 1, int(bg.height * s) + 1), Image.LANCZOS)
    left = (bg.width - W) // 2
    top = max(0, (bg.height - H) // 2)
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(blur)).convert("RGBA")
    bg.alpha_composite(fg)
    bg.convert("RGB").save(path)
    return path


def camera(name, loc, target, lens):
    cam = bpy.data.objects.get(name) or link(bpy.data.objects.new(name, bpy.data.cameras.new(name)))
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    return cam


def ground_to_feet():
    """Shadow catcher at the lowest evaluated vertex of the character in the current frame, so the
    feet stand on it (clips can lift the whole body a few cm)."""
    g = bpy.data.objects.get("Ground")
    if g is None:
        return
    dg = bpy.context.evaluated_depsgraph_get()
    zmin = None
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name in ("Ground", "Backdrop") or o.hide_render:
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        for v in me.vertices:
            z = (mw @ v.co).z
            if zmin is None or z < zmin:
                zmin = z
        ev.to_mesh_clear()
    if zmin is not None:
        g.location.z = zmin


def render(path, cam, backplate=True):
    sc = bpy.context.scene
    ground_to_feet()
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    if backplate and sc.render.film_transparent:
        composite_backplate(path)


# --------------------------------------------------------------------------- animation

CLIPS = {
    "idle": dict(file="82_08.bvh", t0=0.0, t1=5.0, lo=2.5, hi=4.5,
                 damp={"spine_01": 0.35, "spine_02": 0.35, "spine_03": 0.35, "neck_01": 0.25, "head": 0.25}),
    "walk": dict(file="02_01.bvh", lo=0.9, hi=1.4),
    "run": dict(file="16_35.bvh", lo=0.5, hi=0.9),
    "jump": dict(file="16_01.bvh", t0=0.76, t1=1.84, loop=False),
}


def build_clips(arm, spec):
    speeds = {}
    hold = spec.get("_hold")
    grip = spec.get("grip")
    for name, c in CLIPS.items():
        path = os.path.join(BVH_DIR, c["file"])
        frames, fps = rt.bvh_info(path)
        src = rt.import_bvh(path)
        f0 = 1 + int(c.get("t0", 0) * fps)
        f1 = min(frames, 1 + int(c.get("t1", 1e9) * fps))
        smp = rt.sample_source(src, f0, f1, fps)
        if c.get("loop", True):
            _d, a, b = rt.find_loop(smp, int(c["lo"] * rt.FPS), int(c["hi"] * rt.FPS))
            smp = smp[a:b + 1]
            act, sp = rt.retarget_clip(src, arm, smp, name, hold=hold, grip=grip, damp=c.get("damp"),
                                       facing="pelvis" if name == "idle" else "auto")
        else:
            act, sp = rt.retarget_clip(src, arm, smp, name, loop=False, clamp_rise=True, hold=hold, grip=grip)
        speeds[name] = round(sp, 3)
        bpy.data.objects.remove(src, do_unlink=True)
    # drop the imported BVH source actions; keep the four clips
    for act in list(bpy.data.actions):
        if act.name not in CLIPS:
            bpy.data.actions.remove(act)
    for act in bpy.data.actions:
        act.use_fake_user = True
    arm.animation_data.action = bpy.data.actions["idle"]
    return speeds


# --------------------------------------------------------------------------- main

WORK = ""


def main():
    global WORK
    args = parse_args()
    cid = args["id"]
    spec = specs.SPECS[cid]
    WORK = os.path.join(args["work"], cid)
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(args["out"], exist_ok=True)
    clear_scene()
    S = mh.services()
    body, arm = build_body(spec, S)
    parts = assets_of(arm)
    print("PARTS", list(parts))
    ctx = {"S": S, "body": body, "arm": arm, "parts": parts, "work": WORK, "spec": spec, "size": args["size"]}
    # garment surgery before masks are baked
    if spec.get("pre"):
        spec["pre"](ctx, sys.modules[__name__])
    snug_shoulders(spec, arm, body, parts)
    bake_body(body, S)
    ctx["bvh"] = body_bvh(body)
    ctx["kd"] = body_kd(body, arm)
    # skin
    skin_src = material_image_path(body)
    skin_png = tint_texture(skin_src, os.path.join(WORK, "skin.png"), spec["skin_tone"], 1024,
                            contrast=spec.get("skin_contrast", 0.9))
    if spec.get("stubble"):
        st = spec["stubble"]
        paint_stubble(body, skin_png, strength=st.get("strength", 0.5), color_hex=st.get("color", "#1b1512"),
                      moustache_band=st.get("moustache", True))
    set_image(body, skin_png, "skin_" + cid)
    for key in list(parts):
        o = parts[key]
        if key.startswith("eyebrow") or key.startswith("eyelash"):
            src = material_image_path(o)
            set_image(o, tint_texture(src, os.path.join(WORK, key + ".png"), "#120d0b", 256), key + "_" + cid)
        elif key == "low-poly":
            src = material_image_path(o)
            set_image(o, fix_eye_texture(src, os.path.join(WORK, "eyes.png")), "eyes_" + cid)
        elif key == spec.get("hair"):
            src = material_image_path(o)
            set_image(o, tint_texture(src, os.path.join(WORK, "hair.png"), spec.get("hair_tone", "#16110f"), 1024,
                                      contrast=1.2), "hair_" + cid)
    if spec.get("hair_style") and spec.get("hair") in parts:
        if spec.get("pre_hair"):
            spec["pre_hair"](ctx, sys.modules[__name__])
        hair.darken_shell(sys.modules[__name__], ctx, spec["hair"], spec.get("hair_under", "#0c0908"))
        hair.hair_cards(sys.modules[__name__], ctx, spec["hair"], spec["hair_style"], spec.get("hair_card", "#241a14"),
                        grey=spec.get("hair_grey", False))
    if spec.get("post"):
        spec["post"](ctx, sys.modules[__name__])
    teeth = parts.get("teeth_base")
    if teeth is not None:
        teeth["dec_bias"] = 0.1
    # procedural meshes come out of bmesh flat-shaded, which read as faceted slabs in r1-r3:
    # shade them smooth and keep only genuinely hard edges (> 50 deg) sharp
    for o in arm.children:
        if o.type == "MESH" and not o.get("mpfb_part") and not any(p.use_smooth for p in o.data.polygons):
            o.data.shade_smooth()
            o.data.set_sharp_from_angle(angle=math.radians(50))
    # budget
    meshes = [o for o in arm.children if o.type == "MESH"]
    total = sum(tri_count(o) for o in meshes)
    print("TRIS before", total, {o.name: tri_count(o) for o in meshes})
    budget = spec.get("tri_budget", 24000)
    if total > budget:
        fixed = sum(tri_count(o) for o in meshes if o.get("keep_res"))
        flex = [o for o in meshes if not o.get("keep_res")]
        flex_tris = sum(tri_count(o) for o in flex)
        ratio = max(0.2, (budget - fixed) / max(flex_tris, 1))
        for o in flex:
            r = ratio * o.get("dec_bias", 1.0)
            decimate(o, min(1.0, r))
    meshes = [o for o in arm.children if o.type == "MESH"]
    total = sum(tri_count(o) for o in meshes)
    print("TRIS after", total, {o.name: tri_count(o) for o in meshes})
    # animation
    speeds = build_clips(arm, spec)
    print("SPEEDS", speeds)
    height = max((o.matrix_world @ Vector(b)).z for o in meshes for b in o.bound_box)
    arm["character_id"] = cid
    arm["clip_speeds"] = json.dumps(speeds)
    arm["height"] = round(height, 3)
    info = {"id": cid, "tris": total, "height": round(height, 3), "speeds": speeds}
    for o in [arm] + list(arm.children):
        for k in list(o.keys()):
            if k.startswith("MPFB") or k.startswith("Mh") or k in ("keep_res", "dec_bias", "mpfb_part"):
                del o[k]
    if args["export"]:
        size_map = spec.get("tex_size") or (lambda n: 1024)
        web_materials(meshes, size_map)
        glb = os.path.join(args["out"], f"{cid}.glb")
        export_glb(arm, glb)
        info["glb_mb"] = round(os.path.getsize(glb) / 1e6, 3)
    with open(os.path.join(WORK, "info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print("INFO", json.dumps(info))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, f"{cid}.blend"))
    if args["render"] != "none":
        do_renders(arm, cid, args, height)


def set_image(obj, path, name):
    img = load_image(path, name)
    for s in obj.material_slots:
        m = s.material
        if not m or not m.node_tree:
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and "normal" not in n.label.lower():
                n.image = img
            if n.type == "NORMAL_MAP":
                pass
        # drop normal maps (toon look, glTF-clean)
        for n in list(m.node_tree.nodes):
            if n.type == "NORMAL_MAP" or (n.type == "TEX_IMAGE" and "normal" in n.label.lower()):
                m.node_tree.nodes.remove(n)


def do_renders(arm, cid, args, height, frame=12):
    sc = bpy.context.scene
    setup_render(args["samples"], 1024)
    sc.frame_set(frame)
    head = arm.matrix_world @ arm.pose.bones["head"].head
    out = os.path.join(args["work"], "renders")
    os.makedirs(out, exist_ok=True)
    if args["render"] in ("all", "face"):
        # tight, nearly frontal face shot (expression / hair / skin checks and blind pairs)
        sc.render.resolution_x = 768
        sc.render.resolution_y = 768
        face = camera("CamFace", (head.x + 0.1, head.y - 0.7, head.z + 0.07), (head.x, head.y - 0.02, head.z + 0.045), 70)
        render(composite_target(out, f"{cid}_face.png"), face)
        setup_render(args["samples"], 1024)
        if args["render"] == "face":
            return
    full = camera("CamFull", (1.05, -3.3, height * 0.58), (0, 0, height * 0.5), 55)
    render(composite_target(out, f"{cid}_full.png"), full)
    if args["render"] == "all":
        close = camera("CamClose", (head.x + 0.28, head.y - 0.95, head.z + 0.03), (head.x, head.y, head.z - 0.07), 65)
        render(composite_target(out, f"{cid}_close.png"), close)
        back = camera("CamBack", (-1.3, 3.2, height * 0.6), (0, 0, height * 0.5), 55)
        render(composite_target(out, f"{cid}_back.png"), back)
    if args["render"] in ("all", "portrait"):
        sc.render.resolution_x = 512
        sc.render.resolution_y = 512
        port = camera("CamPortrait", (head.x + 0.32, head.y - 0.95, head.z + 0.08), (head.x, head.y, head.z + 0.02), 85)
        png = composite_target(out, f"{cid}_portrait.png")
        render(png, port)
        Image.open(png).convert("RGB").resize((192, 192), Image.LANCZOS).save(
            os.path.join(args["out"], f"{cid}.webp"), quality=86)


def composite_target(out, name):
    return os.path.join(out, name)


if __name__ == "__main__":
    main()
