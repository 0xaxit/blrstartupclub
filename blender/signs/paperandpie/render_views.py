"""Street-level renders of landmarks/paperandpie.py framed like the reference photos (blind A/B critic).

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b -P ~/indiranagar/blender/signs/paperandpie/render_views.py -- \
        --out ~/indiranagar/work/paperandpie/views [--samples 128] [--views front_dusk,door_day,...] [--scale 1]

Views (module frame, street toward -y), each named after the reference it matches:
  front_dusk  1800x1200  IndianStory facade photo (w_2): dusk, eye level on the door axis, level verticals
  door_day    1024x1024  standing on the steps by the right cheek wall, looking up-left across the door
                         at the sign and emblem, eye level (Zomato ext_34right), day
  left_day    750x515    wide 3/4 from the driveway at the far left, eye level (travellersworld ext_34left)
  front_eve   575x323    straight on from the far footpath edge, bright evening (whatshot ext_front_day)

The module's LIGHTS (downlights, pendants, room fills) become Cycles lamps here; the street, the
neighbours and the kerb are render-only set dressing.
"""

import argparse
import importlib
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kit import core as kit  # noqa: E402

HERE = Path(__file__).resolve().parent

# name: (width, height, eye, target, lens_mm, level, light)
# level=True keeps verticals parallel (camera pitch 0, the target is framed with lens shift).
VIEWS = {
    "front_dusk": (1800, 1200, (0.0, -18.3, 1.8), (0.0, -8.6, 2.0), 24.0, True, "dusk"),
    "door_day": (1024, 1024, (1.0, -11.6, 1.45), (-2.0, -6.3, 3.3), 24.0, False, "day"),
    "left_day": (750, 515, (-3.9, -13.4, 1.5), (0.4, -7.0, 3.0), 19.0, False, "day"),
    "front_eve": (575, 323, (0.2, -30.0, 1.6), (0.2, -8.6, 3.1), 47.0, True, "evening"),
}
KELVIN_2800 = (1.0, 0.66, 0.36)  # warm 2700-2800 K pendants / room fills
KELVIN_3000 = (1.0, 0.75, 0.52)  # 3000 K pin downlights
KELVIN_2400 = (1.0, 0.66, 0.3)  # amber-yellow room fills (w_2 interiors read warm yellow, not pink)  # amber room fills at dusk (w_2 interiors read orange)


# per-view paver tint: the dusk elevation (w_2) shows grey concrete pavers, the older whatshot
# street photo (ext_front_day) red-brown clay pavers
PAVER_TINT = {"default": "#8C857B", "front_eve": "#A08672"}  # worn beige-brown, not salmon


def _set_paver_tint(view):
    mat = bpy.data.materials.get("paperandpie_ref_tex_pavers")
    if mat is None:
        return
    for node in mat.node_tree.nodes:
        if node.type == "MIX" and node.blend_type == "MULTIPLY":
            node.inputs["B"].default_value = kit.srgb(PAVER_TINT.get(view, PAVER_TINT["default"]))


def _tiled(name, mat, x0, y0, x1, y1, z, tile):
    """A flat quad with world-scaled UVs (repeat) for the generated paver textures."""
    verts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    uvs = [[(x0 / tile, y0 / tile), (x1 / tile, y0 / tile), (x1 / tile, y1 / tile), (x0 / tile, y1 / tile)]]
    return kit.mesh_object(name, verts, [(0, 1, 2, 3)], mat, uvs=uvs)


def _paver_mat(path, tint):
    mat = kit.image_material(path, rough=0.85, coat=0.0, name=f"paperandpie_ref_{path.stem}")
    nt = mat.node_tree
    for node in nt.nodes:
        if node.type == "TEX_IMAGE":
            node.extension = "REPEAT"
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs["B"].default_value = kit.srgb(tint)
            nt.links.new(node.outputs["Color"], mix.inputs["A"])
            nt.links.new(mix.outputs["Result"], nt.nodes["Principled BSDF"].inputs["Base Color"])
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.35
            nt.links.new(node.outputs["Color"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    # the pavers are opaque: drop the alpha link so the RGB JPEG never cuts holes
    bsdf = nt.nodes["Principled BSDF"]
    for link in list(bsdf.inputs["Alpha"].links):
        nt.links.remove(link)
    return mat


def _street(module):
    w, d = module.FOOTPRINT
    front = -d / 2
    foot = 14.0  # footpath in front of the plot, then the kerb and the service-road tarmac
    pavers = _paver_mat(HERE / "tex_pavers.jpg", PAVER_TINT["default"])  # worn, dusty grey-brown concrete pavers
    tactile = _paver_mat(HERE / "tex_tactile.jpg", "#B8AE9C")
    kit.flat("ref_drain", "#4A4744", rough=0.8)
    kit.flat("ref_tarmac", "#3E3D3C", rough=0.92)
    with kit.layer("ground"):
        _tiled("ref_footpath", pavers, -40, front - foot, 40, front, 0.02, 2.6)
        _tiled("ref_tactile", tactile, -40, front - 4.9, 40, front - 4.3, 0.025, 3.9)
        _tiled("ref_far_footpath", pavers, -40, front - foot - 30, 40, front - foot - 24, 0.02, 3.9)
        kit.box("kerb", -40, front - foot - 0.25, -0.1, 40, front - foot, 0.14)
        kit.box("paperandpie_menu", -1.1, front - 0.95, 0.02, 0.9, front - 0.25, 0.035)  # coir doormat on the footpath
        kit.box("ref_tarmac", -40, front - foot - 24, -0.2, 40, front - foot - 0.25, -0.08)
        for x in (-12.5, -3.0, 6.5, 16.0):  # drain covers in the footpath edge
            kit.box("ref_drain", x, front - foot + 0.15, 0.02, x + 0.9, front - foot + 0.75, 0.035)
        # overhead cables sagging across the frame top (every Indiranagar street)
        for k, (z, y) in enumerate(((10.2, front - 3.0), (9.6, front - 4.2), (10.8, front - 5.5))):
            pts = [(-40 + i * 8.0, y, z - 0.9 * math.sin(math.pi * ((i % 5) / 5)) ** 2 - 0.1 * k)
                   for i in range(11)]
            for a, b in zip(pts, pts[1:]):
                kit.segment("paint_black", a, b, 0.018, 0.018)
        kit.box("pavers", -w / 2 - 14, front, -0.05, -w / 2, d / 2, 0.02)
        kit.box("pavers", w / 2, front, -0.05, w / 2 + 16, d / 2, 0.02)
        # left: an older two-storey house behind a hedge, with a tin car shed
        kit.box("cream_plaster", -w / 2 - 12, front + 4.0, 0.0, -w / 2 - 0.4, d / 2, 6.6)
        kit.box("concrete", -w / 2 - 12.3, front + 3.4, 6.6, -w / 2 - 0.2, d / 2, 6.85)
        kit.box("white_plaster", -w / 2 - 0.4, front + 0.3, 0.0, -w / 2 - 0.2, front + 4.0, 1.0)
        for k in range(8):
            kit.segment("steel", (-w / 2 - 11.5 + k * 1.5, front + 0.6, 0.0), (-w / 2 - 11.5 + k * 1.5, front + 0.6, 2.9),
                        0.05, 0.05)
        kit.box("rusty_tin", -w / 2 - 12, front + 0.3, 2.9, -w / 2 - 0.6, front + 4.0, 3.0)
        # black steel canopy frame over the neighbour's gate, and its split AC unit
        for k in range(6):
            x = -w / 2 - 4.6 + k * 0.7
            kit.segment("paint_black", (x, front + 0.2, 3.05), (x, front + 3.6, 3.35), 0.025, 0.025)
        kit.segment("paint_black", (-w / 2 - 4.6, front + 0.2, 3.05), (-w / 2 - 1.1, front + 0.2, 3.05), 0.035, 0.035)
        from kit import parts  # noqa: PLC0415

        parts.ac_unit(-w / 2 - 2.2, front + 4.4, 3.4, size=0.8, seed=5)
        # right: a mid-rise office with a silver horizontal-louvre skin and red accents at the base
        x0, x1 = w / 2 + 0.4, w / 2 + 16
        fy = front + 2.0
        top = 13.2  # a four-storey glass office, lower than the old 21 m block
        kit.box("ref_dark_glass", x0 + 0.3, fy + 0.4, 3.6, x1, d / 2, top)
        kit.box("concrete", x0, fy, 0.0, x1, d / 2, 0.3)
        kit.box("paint_black", x0 + 0.3, fy + 1.0, 0.3, x1, fy + 1.1, 3.4)  # recessed shopfront
        kit.box("ref_red", x0 + 0.3, fy + 0.8, 2.9, x0 + 6.0, fy + 1.0, 3.5)  # red fascia
        kit.box("ref_red", x0 + 8.0, fy + 0.8, 0.3, x0 + 8.8, fy + 1.0, 3.4)
        for k in range(int((top - 3.8) / 0.32)):  # horizontal louvre blades in front of the glass
            z = 3.8 + k * 0.32
            kit.box("aluminium", x0, fy - 0.35, z, x1, fy - 0.2, z + 0.05)
        for k in range(10):
            x = x0 + k * 1.6
            kit.box("aluminium", x, fy - 0.4, 3.6, x + 0.08, fy + 0.3, top + 0.2)
        kit.box("aluminium", x0, fy - 0.4, top, x1, d / 2, top + 0.3)
        kit.box("paint_black", x0 + 1.0, fy - 0.45, 3.0, x0 + 4.2, fy - 0.4, 3.5)  # signboard
        # across the road: a row of low shopfronts with red / yellow boards (they mirror in the glass door)
        sy = front - foot - 31.0
        for k, (sx0, sx1, h, board) in enumerate(((-30, -19, 8.5, "ref_red"), (-19, -9, 6.8, "ref_yellow"),
                                                  (-9, 1, 9.5, "ref_red"), (1, 11, 7.2, "ref_teal"),
                                                  (11, 22, 8.0, "ref_red"), (22, 34, 6.5, "ref_yellow"))):
            kit.box("cream_plaster" if k % 2 else "concrete", sx0, sy - 6.0, 0.0, sx1 - 0.2, sy, h)
            kit.box("paint_black", sx0 + 0.6, sy, 0.3, sx1 - 0.8, sy + 0.05, 3.0)  # dark shop openings
            kit.box(board, sx0 + 0.4, sy, 3.2, sx1 - 0.6, sy + 0.12, 4.3)
    from props import avenue_dressing as ad  # noqa: PLC0415  (render-only set dressing)

    ad._materials(kit)  # noqa: SLF001
    with kit.layer("ground"):
        for i, x in enumerate((-14.0, 2.0, 17.0)):
            with kit.at(x, front - foot - 26.0 + i * 1.5, i * 70):
                ad.rain_tree(kit, height=14.0, spread=16.0, seed=3 + i)
    # a rain tree over the footpath at the front left: its canopy throws dappled sun on the facade
    # in the day views (hidden at dusk / evening, where the photos show none)
    with kit.layer("daytree"), kit.at(-10.5, front - 5.5, 40):
        ad.rain_tree(kit, height=13.0, spread=17.0, seed=11)
    with kit.layer("ground"):
        for i, x in enumerate((-w / 2 - 3.0, -w / 2 - 5.2, -w / 2 - 7.4)):
            kit.place("pp_shrub_green", x, front + 0.9, 0.0, height=1.5, rot=i * 1.7, variant=0)


def _materials():
    kit.flat("ref_red", "#B3262B", rough=0.45)
    kit.flat("ref_yellow", "#D9A92B", rough=0.5)
    kit.flat("ref_teal", "#2F6F74", rough=0.5)
    kit.flat("ref_dark_glass", "#7C8FA3", rough=0.08, metal=0.6, coat=0.5)  # blue-silver glass
    kit.textured("rusty_tin", "rusty_corrugated_iron", 2.0, tint="#9A8F86", normal_strength=0.6)


def _camera(name, scale):
    width, height, eye, target, lens, level, _ = VIEWS[name]
    scene = bpy.context.scene
    data = bpy.data.cameras.new(name)
    data.sensor_fit = "HORIZONTAL" if width >= height else "VERTICAL"
    data.sensor_width = 36.0
    data.sensor_height = 36.0
    data.lens = lens
    data.clip_end = 2000
    cam = bpy.data.objects.new(name, data)
    scene.collection.objects.link(cam)
    eye, target = Vector(eye), Vector(target)
    cam.location = eye
    to = target - eye
    yaw = math.atan2(to.x, to.y)
    if level:
        cam.rotation_euler = (math.radians(90), 0.0, -yaw)
        horiz = math.hypot(to.x, to.y)
        # vertical image-plane offset of the target in units of the larger sensor side
        data.shift_y = (to.z / horiz) * lens / 36.0
    else:
        cam.rotation_euler = to.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    return round(width * scale), round(height * scale)


def _world(strength, tint):
    kit.setup_world(strength=strength, rotation_deg=200)
    nt = bpy.context.scene.world.node_tree
    bg = nt.nodes["Background"]
    src = bg.inputs["Color"].links[0].from_socket
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs["B"].default_value = kit.srgb(tint)
    nt.links.new(src, mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bg.inputs["Color"])


def _lamps(module, gain, warm=False):
    for kind, pos, power, size in module.LIGHTS:
        if kind == "spot":
            data = bpy.data.lights.new("dl", "SPOT")
            data.spot_size = math.radians(85)  # narrower cone: visible light pools on walls and steps
            data.spot_blend = 0.55
            data.shadow_soft_size = 0.04
        elif kind in {"area", "area_neutral"}:
            data = bpy.data.lights.new("fill", "AREA")
            data.size = size
        else:
            data = bpy.data.lights.new("pt", "POINT")
            data.shadow_soft_size = size
        data.energy = power * gain
        data.color = KELVIN_3000 if kind == "spot" and not warm else KELVIN_2800
        if kind == "area" and warm:
            data.color = KELVIN_2400
            data.energy *= 1.6
        if kind == "area_neutral":
            data.color = (1.0, 0.93, 0.85)
        obj = bpy.data.objects.new(data.name, data)
        obj.location = pos
        bpy.context.scene.collection.objects.link(obj)


def _set_halo(gain):
    for mat in bpy.data.materials:
        if "halo" not in mat.name:
            continue
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        base = mat.get("base_emission", bsdf.inputs["Emission Strength"].default_value)
        mat["base_emission"] = base
        bsdf.inputs["Emission Strength"].default_value = base * gain


def _light(module, mode):
    view = bpy.context.scene.view_settings
    if mode == "dusk":
        _world(0.7, "#97A1C2")  # dim blue-hour sky, the warm fittings do the work
        bpy.data.objects["sun"].data.energy = 0.0
        view.exposure = 1.75
        _lamps(module, 1.25, warm=True)
        _set_halo(1.0)
    elif mode == "evening":
        _world(1.4, "#E6E2DA")
        sun = bpy.data.objects["sun"]
        sun.data.energy = 0.35
        sun.data.color = (1.0, 0.82, 0.62)  # low warm evening sun
        sun.data.angle = math.radians(15)
        view.exposure = 1.75
        _lamps(module, 1.8, warm=True)  # warm yellow interiors read through the upper glazing
        _set_halo(2.6)
    else:
        _world(2.1, "#FFFFFF")
        sun = bpy.data.objects["sun"]
        sun.data.energy = 3.2  # hard tropical sun, dappled through the rain tree (ext_34right, ext_34left)
        sun.data.angle = math.radians(3.0)
        sun.rotation_euler = (math.radians(40), 0.0, math.radians(-35))  # high, from the front left
        view.exposure = 1.2
        _lamps(module, 0.2)
        _set_halo(4.5)  # the warm-white rim still reads in daylight (ext_34right)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--views", default=",".join(VIEWS))
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--module", default="landmarks.paperandpie")
    args = parser.parse_args(argv)
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    kit.reset()
    kit.build_base_materials()
    _materials()
    module = importlib.import_module(args.module)
    with kit.layer("subject"):
        module.build(kit)
    _street(module)
    kit.finalize()
    for name in args.views.split(","):
        for obj in [o for o in bpy.data.objects if o.type == "LIGHT"]:
            bpy.data.objects.remove(obj)
        _light(module, VIEWS[name][6])
        _set_paver_tint(name)
        for obj in bpy.data.objects:
            if obj.get("layer") == "daytree" or (obj.parent and obj.parent.get("layer") == "daytree"):
                obj.hide_render = VIEWS[name][6] != "day"
        width, height = _camera(name, args.scale)
        kit.render(out / f"view_{name}.png", samples=args.samples, transparent=False, width=width, height=height)
    print(f"DONE views {out}")


main()
