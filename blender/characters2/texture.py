"""Albedo pass for AI-generated character textures.

process(ctx, size):
  * warm the skin: texels whose colour reads as skin are pulled toward
    spec["skin_target"] by ratio (keeps the generator's pores/shading)
  * light unsharp mask (generators hand back soft atlases)
  * stamp official logos (spec["logos"]) by projecting them from the front or
    back onto the rest-pose surface through a UV-space position raster, so the
    print lives in the texture (no floating decal) and bends with the fabric
"""

import os

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageFilter

import blr_paths
import common

LOGO_DIR = str(blr_paths.CHARS_DIR / "logos")


def _hex(c):
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def skin_mask(rgb):
    """Soft 0..1 mask of skin-coloured texels (sRGB float HxWx3)."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(-1)
    mn = rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    # skin: red > green > blue, moderately saturated, not too dark
    order = (r > g) & (g > b * 0.92)
    hue_ok = ((r - g) / np.maximum(mx - mn, 1e-4)) < 0.75  # excludes pure reds (lips kept partly)
    m = order & (sat > 0.16) & (sat < 0.75) & (mx > 0.22) & hue_ok
    return m.astype(np.float32)


def warm_skin(rgb, target_hex, mix):
    m = skin_mask(rgb)
    if m.sum() < 100:
        print("TEX skin texels too few", m.sum())
        return rgb
    mean = (rgb * m[..., None]).reshape(-1, 3).sum(0) / m.sum()
    tgt = _hex(target_hex)
    gain = tgt / np.maximum(mean, 1e-3)
    print("TEX skin mean", (mean * 255).round().tolist(), "target", (tgt * 255).round().tolist(),
          "texels", int(m.sum()))
    mimg = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
    ms = np.asarray(mimg).astype(np.float32)[..., None] / 255 * mix
    return np.clip(rgb * (1 - ms) + np.clip(rgb * gain, 0, 1) * ms, 0, 1)


def stamp_logo(rgb, pos, nrm, face, ctx, logo):
    arm = ctx["arm"]
    neck = arm.data.bones["neck_01"].head_local
    chest = arm.data.bones["spine_03"].head_local
    im = Image.open(os.path.join(LOGO_DIR, logo["file"])).convert("RGBA")
    im = im.crop(im.getbbox())
    la = np.asarray(im).astype(np.float32) / 255
    lh, lw = la.shape[:2]
    w = logo["width"]
    h = w * lh / lw
    cx = logo.get("x", 0.0)
    cz = neck.z - logo["below_neck"]
    front = logo.get("side", "front") == "front"
    sgn = -1 if front else 1
    valid = face >= 0
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ny = nrm[..., 1] * sgn
    side_ok = (y - chest.y) * sgn > 0
    # from the front the viewer's right is +X; from the back it is -X
    u = (x - cx) / w + 0.5 if front else (cx - x) / w + 0.5
    v = (cz + h / 2 - z) / h
    sel = valid & side_ok & (ny > 0.25) & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    if not sel.any():
        print("TEX logo missed the surface", logo["file"])
        return rgb
    px = np.clip((u[sel] * lw).astype(int), 0, lw - 1)
    py = np.clip((v[sel] * lh).astype(int), 0, lh - 1)
    src = la[py, px]
    base = rgb[sel]
    lum = base.mean(-1, keepdims=True)
    fabric = np.clip((lum / max(float(lum.mean()), 1e-3)) ** 0.5, 0.75, 1.15)  # fold shading shows through
    ink = np.clip(src[:, :3] * fabric, 0, 1)
    a = src[:, 3:4] * 0.97
    rgb[sel] = base * (1 - a) + ink * a
    print("TEX logo", logo["file"], "texels", int(sel.sum()), "size m", round(w, 3), round(h, 3))
    return rgb


def face_bone_weight(body, bones):
    """Per-polygon mean weight of `bones` (region masks from the skin weights)."""
    idx = {g.index for g in body.vertex_groups if g.name in bones}
    vw = np.zeros(len(body.data.vertices), np.float32)
    for v in body.data.vertices:
        vw[v.index] = sum(g.weight for g in v.groups if g.group in idx)
    out = np.zeros(len(body.data.polygons), np.float32)
    for p in body.data.polygons:
        out[p.index] = vw[list(p.vertices)].mean()
    return out


def recolor_garment(rgb, face, body, g):
    """Pull a garment's texels toward g["target"] (keeps the knit/folds as a
    ratio). Texels qualify when their polygon is mostly skinned to none of
    g["exclude"] bones and their colour is inside the sat/lum window."""
    excl = face_bone_weight(body, set(g.get("exclude", ())))
    valid = face >= 0
    region = np.zeros(face.shape, bool)
    region[valid] = excl[face[valid]] < 0.35
    mx = rgb.max(-1)
    mn = rgb.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    lum = rgb.mean(-1)
    not_blue = rgb[..., 2] <= np.maximum(rgb[..., 0], rgb[..., 1]) + 0.02  # keep denim out
    dark_warm = (sat < g.get("warm_sat_max", 0.45)) & (lum < g.get("warm_lum_max", 0.22))  # brown hem/cuff bleed
    m = (region & ((sat < g.get("sat_max", 0.2)) | dark_warm) & (lum < g.get("lum_max", 0.4))
         & not_blue & (skin_mask(rgb) < 0.5))
    if m.sum() < 100:
        print("TEX garment empty", g)
        return rgb
    mean = rgb[m].reshape(-1, 3).mean(0)
    gain = _hex(g["target"]) / np.maximum(mean, 1e-3)
    # polygon majority vote: texels of garment polygons that fell outside the
    # colour window are generator bleed (brown/blue jagged hem and cuffs, r3);
    # repaint them with the garment's mean colour at their own brightness
    nf = int(face.max()) + 1
    fv = face[valid]
    tot = np.bincount(fv, minlength=nf).astype(np.float32)
    hit = np.bincount(fv, weights=m[valid].astype(np.float32), minlength=nf)
    own = np.zeros(nf, bool)
    own[: len(excl)] = (hit / np.maximum(tot, 1) > g.get("vote", 0.55)) & (excl[:nf] < 0.35)
    stray = np.zeros(face.shape, bool)
    stray[valid] = own[fv] & ~m[valid]
    if stray.any():
        l_st = np.clip(lum[stray] / max(float(lum[m].mean()), 1e-3), 0.6, 1.3)[:, None]
        rgb = rgb.copy()
        rgb[stray] = mean[None, :] * l_st
        m = m | stray
        print("TEX garment stray texels repainted", int(stray.sum()))
    # grow the mask over island borders first: seam texels are darker/greyer
    # (bake bleed) and fell outside the window, leaving dark crack lines (r2)
    # luminance-only recolour: the per-channel gain kept the generator's brown/blue
    # tints on the hem and cuffs (r4 critic: "brown band under the hem")
    lum_m = max(float(lum[m].mean()), 1e-3)
    # compressed shading: the heather knit + AO turned into camouflage blotches at full contrast (r5)
    shade = np.clip((lum / lum_m) ** g.get("shade_gamma", 0.6), g.get("shade_min", 0.8), g.get("shade_max", 1.2))[..., None]
    recol = np.clip(_hex(g["target"])[None, None, :] * shade, 0, 1)
    mimg = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))
    mimg = mimg.filter(ImageFilter.GaussianBlur(1.5))
    ms = np.asarray(mimg).astype(np.float32)[..., None] / 255 * g.get("mix", 0.85)
    ms = ms * region[..., None] + ms * (face < 0)[..., None]
    print("TEX garment", g["target"], "mean", (mean * 255).round().tolist(), "texels", int(m.sum()))
    return np.clip(rgb * (1 - ms) + recol * ms, 0, 1)


def bake_ao(body, size, work, samples=64, distance=0.12):
    """Cycles AO bake of the rest pose into the body's UVs -> HxW float array.
    Folds, armpits and the hood crease read in the toon shader, which has no
    normal maps (r1 critic: 'one navy-black blob')."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:  # noqa: BLE001
        print("AO GPU setup failed", e)
    sc.cycles.samples = samples
    if sc.world is None:
        sc.world = bpy.data.worlds.new("AOWorld")
    sc.world.light_settings.distance = distance
    img = bpy.data.images.new("ao_bake", size, size, float_buffer=False)
    mat = body.data.materials[0]
    nt = mat.node_tree
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = img
    nt.nodes.active = node
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    # bake the rest pose: mute the armature modifier meanwhile
    mods = [m for m in body.modifiers if m.type == "ARMATURE"]
    for m in mods:
        m.show_render = False
        m.show_viewport = False
    bpy.ops.object.bake(type="AO", margin=8, use_clear=True)
    for m in mods:
        m.show_render = True
        m.show_viewport = True
    path = os.path.join(work, "ao.png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    nt.nodes.remove(node)
    ao = np.asarray(Image.open(path).convert("L")).astype(np.float32) / 255
    print("TEX ao mean", round(float(ao.mean()), 3))
    return ao


def process(ctx, size):
    body = ctx["body"]
    spec = ctx["spec"]
    work = ctx["work"]
    img = common.base_color_image(body)
    tmp = os.path.join(work, "_albedo_src.png")
    img.filepath_raw = tmp
    img.file_format = "PNG"
    img.save()
    im = Image.open(tmp).convert("RGB")
    if im.size[0] != size:
        im = im.resize((size, size), Image.LANCZOS)
    if spec.get("sharpen"):
        im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=int(spec["sharpen"]), threshold=2))
    rgb = np.asarray(im).astype(np.float32) / 255
    if spec.get("skin_target"):
        rgb = warm_skin(rgb, spec["skin_target"], spec.get("skin_mix", 0.5))
    need_raster = spec.get("logos") or spec.get("garments")
    if need_raster:
        # raster in world space of the rest pose (arm at identity, meshes baked)
        pos, nrm, face = common.raster(body, size)
    for g in spec.get("garments", []):
        rgb = recolor_garment(rgb, face, body, g)
    if spec.get("ao"):
        ao = bake_ao(body, size, work)
        k = spec["ao"]
        # soft multiply; the AO gradient reads as folds under toon light
        rgb = rgb * (1 - k + k * np.clip(ao, 0, 1) ** 1.2)[..., None]
    for logo in spec.get("logos", []):
        rgb = stamp_logo(rgb, pos, nrm, face, ctx, logo)
    out = os.path.join(work, f"albedo_{ctx['id']}.png")
    Image.fromarray((rgb * 255 + 0.5).astype(np.uint8)).save(out)
    new = bpy.data.images.load(out)
    new.name = f"albedo_{ctx['id']}"
    mat = common.plain_material(f"{ctx['id']}_body", image=new, rough=0.78)
    orm = ctx.get("orm", "")
    if os.path.exists(orm) and spec.get("roughness_map", True):
        # generator roughness (G of ORM), skin a little glossier than cloth for T-zone sheen (r4 critic)
        o = np.asarray(Image.open(orm).convert("RGB")).astype(np.float32) / 255
        r = o[..., 1]
        sm = np.asarray(Image.fromarray((skin_mask(np.asarray(Image.open(out).convert("RGB").resize(
            (r.shape[1], r.shape[0]))).astype(np.float32) / 255) * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(2))).astype(np.float32) / 255
        r = np.clip(r * (1 - 0.12 * sm) + 0.08, 0.5, 1.0)
        rp = os.path.join(work, f"rough_{ctx['id']}.png")
        g = (r * 255).astype(np.uint8)
        Image.fromarray(np.stack([g, g, g], -1)).save(rp)
        rimg = bpy.data.images.load(rp)
        rimg.colorspace_settings.name = "Non-Color"
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = rimg
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        print("TEX roughness map", rp, "mean", round(float(r.mean()), 3))
    body.data.materials.clear()
    body.data.materials.append(mat)
    print("TEX wrote", out)
