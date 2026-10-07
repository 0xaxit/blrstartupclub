"""Strand cards over the AI mesh's sculpted hair (breaks up 'helmet hair').

The generated body is one mesh, so the hair shell is found per polygon:
mostly skinned to `head`, above the ear line, and dark in the albedo. Those
polygons are copied into a temporary shell object and handed to
characters/hair.py (hair_cards), through a small shim for the helpers it
expects from the old build module. The cards are rigid on the head bone.

spec["hair_cards"] = dict(style="crop"|"sweep"|"combed"|..., color="#1c1512",
                          cards=360, lum_max=0.3)
"""

import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import common
import props

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "characters"))
import hair  # noqa: E402


class _Shim:
    """The subset of characters/build.py that hair.hair_cards calls."""

    @staticmethod
    def bone_head(arm, name):
        return arm.matrix_world @ arm.data.bones[name].head_local

    @staticmethod
    def mesh_from_bm(bm, name):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        return common.link(bpy.data.objects.new(name, me))

    @staticmethod
    def load_image(path, name):
        img = bpy.data.images.load(path)
        img.name = name
        return img

    @staticmethod
    def mat_principled(name, image=None, rough=0.5, alpha=None):
        return common.plain_material(name, image=image, rough=rough, alpha=alpha)

    @staticmethod
    def set_single_material(obj, mat):
        obj.data.materials.clear()
        obj.data.materials.append(mat)

    @staticmethod
    def rigid(obj, arm, bone):
        props.rigid(obj, arm, {bone: 1.0})

    @staticmethod
    def tri_count(obj):
        return common.tri_count(obj)


def _albedo(body):
    img = common.base_color_image(body)
    w, h = img.size
    px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[::-1]  # top row first
    return px[..., :3]


def hair_shell(ctx, lum_max):
    body, arm = ctx["body"], ctx["arm"]
    rgb = _albedo(body)
    h, w = rgb.shape[:2]
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    gi = body.vertex_groups["head"].index
    me = body.data
    uvl = me.uv_layers.active.data
    hw = np.zeros(len(me.vertices), np.float32)
    for v in me.vertices:
        hw[v.index] = sum(g.weight for g in v.groups if g.group == gi)
    keep = []
    for p in me.polygons:
        if hw[list(p.vertices)].mean() < 0.6 or p.center.z < head.z + 0.04:
            continue
        uv = sum((uvl[li].uv for li in p.loop_indices), Vector((0, 0))) / p.loop_total
        x = int((uv.x % 1.0) * (w - 1))
        y = int((1 - uv.y % 1.0) * (h - 1))
        c = rgb[y, x]
        # albedo pixels are linear in Blender; lum_max is sRGB-ish, compare in linear
        if float(c.mean()) < (lum_max ** 2.2):
            keep.append(p.index)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    drop = [f for f in bm.faces if f.index not in set(keep)]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    shell = _Shim.mesh_from_bm(bm, "hair_shell_tmp")
    shell.matrix_world = body.matrix_world.copy()
    print("HAIR shell polys", len(keep))
    return shell


def add_cards(ctx, cfg):
    shell = hair_shell(ctx, cfg.get("lum_max", 0.3))
    style = dict(hair.STYLES[cfg.get("style", "crop")])
    if cfg.get("cards"):
        style["cards"] = cfg["cards"]
    hctx = {"parts": {"shell": shell}, "arm": ctx["arm"], "work": ctx["work"], "spec": {"id": ctx["id"]}}
    obj = hair.hair_cards(_Shim, hctx, "shell", style, cfg.get("color", "#1c1512"), name=f"hair_cards_{ctx['id']}")
    bpy.data.objects.remove(shell, do_unlink=True)
    if obj is not None:
        obj.data.shade_smooth()
        # thin cards at grazing angles caught a white specular halo in Cycles (r4)
        for m in obj.data.materials:
            bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Roughness"].default_value = 0.8
                bsdf.inputs["Specular IOR Level"].default_value = 0.15
        for k in ("keep_res",):
            if k in obj:
                del obj[k]
    return obj
