"""collegegirl build: build2.py plus the drink-holding right arm and wine glass.

    ~/opt/blender -b --python collegegirl_build.py -- --id collegegirl --rigged raw/rigged.glb --render all

Same arguments as build2.py. build2.build_clips is wrapped so that, after the
shared clips are retargeted, collegegirl_glass re-poses the right arm in every
clip and adds the glass rigid on hand_r (before export and renders).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build2  # noqa: E402
import chars  # noqa: E402
import collegegirl_glass as cg  # noqa: E402
import collegegirl_hair as ch  # noqa: E402
import texture  # noqa: E402

ch.install()
_process = texture.process


def process(ctx, size):
    _process(ctx, size)
    ch.face_tone(ctx)
    ch.face_fix(ctx)
    ch.limb_fix(ctx)
    ch.hair_roughness(ctx)


texture.process = process

if "--upgrade" in sys.argv:
    # the shared skin pass runs inside hook.post_texture; chain our lid/hair/watch pass after it
    from upgrade import hook as _hook

    _post_texture = _hook.post_texture

    def post_texture(ctx):
        _post_texture(ctx)
        ch.post_face(ctx)

    _hook.post_texture = post_texture

_bake_ao = texture.bake_ao


def bake_ao(body, size, work):
    """The AO bake is black between UV islands; decimated triangles that cross
    an island gap sampled it as dark cracks all over the kurti (v2 mesh has a
    very fragmented atlas). Dilate the islands over the gaps."""
    ao = _bake_ao(body, size, work)
    valid = ao > 0.03
    ao2, _v = build2.common.dilate(ao, valid, iters=24)
    ao2[~_v] = 1.0
    print("TEX cg ao dilated gaps", int((~valid).sum()))
    return ao2


texture.bake_ao = bake_ao

_decimate = build2.decimate_skinned


def decimate_skinned(obj, target):
    """Keep more of the face: the uniform collapse left seam shards on the
    forehead and cheeks (r1 critic: 'grime patches'). Pass 1 protects
    head-weighted verts through a vertex group, pass 2 (build2's) trims the
    rest to the budget."""
    # glTF import splits verts along every UV seam; collapsing those open
    # borders independently tore cracks/shards into the kurti and face (v2)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    print("DEC cg welded seam verts", n0, "->", len(obj.data.vertices))
    tris = build2.common.tri_count(obj)
    if tris <= target:
        return
    hg = obj.vertex_groups.get("head")
    if hg is not None:
        vg = obj.vertex_groups.new(name="dec_w")
        for v in obj.data.vertices:
            w = sum(g.weight for g in v.groups if g.group == hg.index)
            vg.add([v.index], max(0.0, 1.0 - 0.65 * w), "REPLACE")
        mod = obj.modifiers.new("Dec", "DECIMATE")
        mod.ratio = target / tris
        mod.use_collapse_triangulate = True
        mod.vertex_group = "dec_w"
        mod.vertex_group_factor = 10.0
        with build2.bpy.context.temp_override(object=obj, active_object=obj):
            while obj.modifiers[0].name != "Dec":
                build2.bpy.ops.object.modifier_move_up(modifier="Dec")
            build2.bpy.ops.object.modifier_apply(modifier="Dec")
        obj.vertex_groups.remove(obj.vertex_groups["dec_w"])
        print("DEC cg head-protected pass", tris, "->", build2.common.tri_count(obj))
    _decimate(obj, target)


build2.decimate_skinned = decimate_skinned

_build_clips = build2.build_clips


def build_clips(arm):
    speeds = _build_clips(arm)
    cg.hold_pose(arm)
    cg.wine_glass(arm, chars.SPECS["collegegirl"]["height"])
    arm.animation_data.action = build2.bpy.data.actions["idle"]
    return speeds


build2.build_clips = build_clips

if __name__ == "__main__":
    build2.main()
