"""Shared helpers for the characters2 pipeline (AI mesh -> rigged web GLB).

Imported by the other scripts in this folder; they run under Blender 5.2 with
$BLR_CHARS_DIR/pylib (PIL, numpy) on sys.path.
"""

import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # blender/, for blr_paths

import blr_paths  # noqa: E402

sys.path.insert(0, str(blr_paths.CHARS_DIR / "pylib"))

from PIL import Image  # noqa: E402


def args(defaults):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = dict(defaults)
    i = 0
    while i < len(argv):
        k = argv[i]
        if k.startswith("--"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out[k[2:]] = argv[i + 1]
                i += 1
            else:
                out[k[2:]] = "1"
        i += 1
    for k, v in out.items():
        if isinstance(v, str) and v.startswith("~"):
            out[k] = os.path.expanduser(v)
    return out


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def tri_count(obj):
    me = obj.data
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def bounds(objs, evaluated=False):
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type != "MESH":
            continue
        src = o.evaluated_get(dg) if evaluated else o
        me = src.to_mesh() if evaluated else src.data
        mw = src.matrix_world
        for v in me.vertices:
            p = mw @ v.co
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
        if evaluated:
            src.to_mesh_clear()
    return lo, hi


def orient_upright(objs):
    """Rotate the imported roots about Z so the arm span lies on X and the
    character faces -Y (Blender side of the glTF +Z-forward contract).

    Arm span = the wider horizontal extent of the A-pose. Facing sign comes
    from the shoes: the toe box sticks out in front of the ankles."""
    import math

    import numpy as np
    from mathutils import Matrix

    meshes = [o for o in objs if o.type == "MESH"]

    def verts():
        pts = []
        for o in meshes:
            co = np.zeros(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            mw = np.array(o.matrix_world)
            pts.append(co @ mw[:3, :3].T + mw[:3, 3])
        return np.concatenate(pts)

    roots = [o for o in objs if o.parent is None]

    def turn(angle):
        rot = Matrix.Rotation(angle, 4, "Z")
        for r in roots:
            r.matrix_world = rot @ r.matrix_world
        bpy.context.view_layer.update()

    p = verts()
    ext = p.max(0) - p.min(0)
    if ext[1] > ext[0]:
        turn(math.pi / 2)
        p = verts()
    z0, z1 = p[:, 2].min(), p[:, 2].max()
    h = z1 - z0
    # shoe centroid sits ahead of the shin centroid (foot length ~ 4x heel overhang)
    feet = p[p[:, 2] < z0 + 0.03 * h]
    shins = p[(p[:, 2] > z0 + 0.15 * h) & (p[:, 2] < z0 + 0.25 * h)]
    fwd = float(feet[:, 1].mean() - shins[:, 1].mean())
    # fwd < 0: the shoes point toward -Y, i.e. the character already faces -Y
    if fwd > 0:
        turn(math.pi)
    print("ORIENT ext", ext.round(3).tolist(), "fwd", round(float(fwd), 4))


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def camera(name, loc, target, lens):
    cam = bpy.data.objects.get(name) or link(bpy.data.objects.new(name, bpy.data.cameras.new(name)))
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    return cam


def studio(samples, w, h, bg=(0.78, 0.78, 0.8)):
    """Cycles GPU, soft key/fill/rim area lights, flat light-grey world."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:  # noqa: BLE001
        print("GPU setup failed", e)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x = w
    sc.render.resolution_y = h
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("W")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (*bg, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    sc.world = world
    for name, loc, energy, size in (("Key", (2.2, -3.0, 3.2), 420, 2.5), ("Fill", (-2.8, -2.2, 1.8), 160, 3.0),
                                    ("Rim", (0.5, 3.2, 2.8), 260, 2.0)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        lo = link(bpy.data.objects.new(name, ld))
        lo.location = loc
        d = Vector((0, 0, 1.0)) - Vector(loc)
        lo.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def render(path, cam):
    sc = bpy.context.scene
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def sheet(paths, out, height=640):
    ims = [Image.open(p).convert("RGB") for p in paths]
    ims = [i.resize((int(i.width * height / i.height), height)) for i in ims]
    s = Image.new("RGB", (sum(i.width for i in ims), height), "white")
    x = 0
    for i in ims:
        s.paste(i, (x, 0))
        x += i.width
    s.save(out)
    print("SHEET", out)


# ------------------------------------------------------------------ UV raster (from characters/build.py)

import numpy as np  # noqa: E402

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




def base_color_image(obj):
    for slot in obj.material_slots:
        m = slot.material
        if not (m and m.node_tree):
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and bsdf.inputs["Base Color"].is_linked:
            node = bsdf.inputs["Base Color"].links[0].from_node
            if node.type == "TEX_IMAGE" and node.image:
                return node.image
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and "color" in n.image.name.lower():
                return n.image
    return None


def plain_material(name, image=None, color=(0.8, 0.8, 0.8, 1), rough=0.8, metal=0.0, alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha == "tex":
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
            if hasattr(m, "blend_method"):
                m.blend_method = "BLEND"
    return m


def base_color_only(obj, size, workdir, name="albedo"):
    """Replace every material with one plain Principled using the base-colour
    image resized to `size` (PNG in workdir). Returns the PNG path."""
    img = base_color_image(obj)
    path = os.path.join(workdir, f"{name}.png")
    if img is None:
        print("WARN no base colour image on", obj.name)
        return None
    tmp = os.path.join(workdir, f"_{name}_src.png")
    img.filepath_raw = tmp
    img.file_format = "PNG"
    img.save()
    im = Image.open(tmp).convert("RGB")
    if im.size[0] != size:
        im = im.resize((size, size), Image.LANCZOS)
    im.save(path)
    os.remove(tmp)
    new = bpy.data.images.load(path)
    new.name = name
    mat = plain_material(name, image=new)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return path
