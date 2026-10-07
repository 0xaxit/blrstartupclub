"""Street-level renders of landmarks/araku.py framed like the reference photos (for the blind A/B critic).

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b -P ~/indiranagar/blender/signs/araku/render_views.py -- \
        --out ~/indiranagar/work/araku/views [--samples 128] [--views front,close,night]

Views (local frame of the module, street toward -y):
  front  1500x1000, eye level on 12th Main, axis on the door: matches JAZ Architect 014-01 / Zomato
  close  600x800 portrait, long lens on the door and fascia: matches Design Pataki photo 5
Both use a shift lens (verticals kept parallel), cool neutral daylight from the front left (so the
stand-off letters cast a tight shadow down-right), a warm interior glow, thin architectural glass (Fresnel
reflection, no refraction; render only, the web GLB keeps its alpha glass) and a street behind the camera
(buildings and trees) for the glass to reflect.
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

VIEWS = {
    # name: (width, height, camera (x, y, z), look-at height, lens mm, visible width at the glass line m)
    "front": (1500, 1000, None, None, None, 10.0),
    "close": (600, 800, None, None, None, 4.85),
}


def _street(module):
    w, d = module.FOOTPRINT
    for i, col in enumerate(("#C8373B", "#E3B23C", "#2F8C86", "#D9722E", "#4E8A3A", "#2F5C9A")):
        kit.flat(f"rv_awning{i}", col, rough=0.6)
    with kit.layer("ground"):
        kit.box("pavers", -30, -d / 2 - 3.2, -0.05, 30, d / 2, 0.0)  # footpath and plot
        kit.box("kerb", -30, -d / 2 - 3.4, -0.05, 30, -d / 2 - 3.2, 0.12)
        kit.box("asphalt", -30, -d / 2 - 16, -0.2, 30, -d / 2 - 3.4, -0.05)
        # plain white neighbours either side, so the frame edges are not sky
        for x0, x1 in ((-w / 2 - 12, -w / 2 - 0.3), (w / 2 + 0.3, w / 2 + 12)):
            kit.box("white_plaster", x0, -d / 2 + 4.0, 0.0, x1, d / 2, 11.0)
        # the far side of 12th Main, for the glass to reflect: a row of houses and street trees
        y = -d / 2 - 18
        x = -34.0
        for i, (width, height) in enumerate(((9, 9.5), (7, 12), (10, 7.5), (8, 10.5), (9, 13), (8, 8))):
            kit.box("white_plaster" if i % 2 else "concrete", x, y - 10, 0.0, x + width - 0.4, y, height)
            # shopfront awnings and signs across the road: colour for the glass to reflect
            kit.box(f"rv_awning{i}", x + 1.0, y, 2.6, x + width - 1.4, y + 1.2,
                    3.2)
            x += width
    with kit.layer("street_trees"):
        from props import trees

        work = Path("/tmp/araku_trees")
        work.mkdir(exist_ok=True)
        trees.materials(kit, work)
        for i, (x, sp) in enumerate(((-16, "rain"), (-4, "honge"), (9, "rain"), (20, "neem"))):
            with kit.at(x, -d / 2 - 15, 50 * i, scale=1.0):
                trees.build(kit, sp, variant=i % 3)


def _real_glass():
    """Render-only: swap the alpha glass for thin architectural glass (clear transparency plus a Fresnel
    glossy reflection, no refraction offset), so the curved drums read by their reflections."""
    for name in ("araku_glass", "araku_door_glass"):
        mat = bpy.data.materials.get(name)
        if not mat:
            continue
        nt = mat.node_tree
        for node in list(nt.nodes):
            if node.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(node)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        clear = nt.nodes.new("ShaderNodeBsdfTransparent")
        clear.inputs["Color"].default_value = (0.86, 0.92, 0.9, 1.0)  # faint green-grey float glass
        gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Roughness"].default_value = 0.01
        fres = nt.nodes.new("ShaderNodeFresnel")
        fres.inputs["IOR"].default_value = 1.52
        lift = nt.nodes.new("ShaderNodeMath")
        lift.operation = "MULTIPLY_ADD"
        lift.inputs[1].default_value = 0.75
        lift.inputs[2].default_value = 0.3  # street reflections half-veil the interior, as in the photos
        nt.links.new(fres.outputs["Fac"], lift.inputs[0])
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lift.outputs["Value"], mix.inputs["Fac"])
        nt.links.new(clear.outputs["BSDF"], mix.inputs[1])
        nt.links.new(gloss.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def _matte_letters():
    """Render-only: the channel letters are satin-painted; damp their sky specular so they read near-black."""
    mat = bpy.data.materials.get("araku_logo")
    if mat:
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Specular IOR Level"].default_value = 0.12
        bsdf.inputs["Base Color"].default_value = (0.012, 0.018, 0.04, 1.0)  # dark navy


def _camera(module, name):
    width, height, _, _, _, visible = VIEWS[name]
    scene = bpy.context.scene
    data = bpy.data.cameras.new(name)
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    data.clip_end = 2000
    cam = bpy.data.objects.new(name, data)
    scene.collection.objects.link(cam)
    glass_y = module.YG
    if name == "front":
        # JAZ 014-01: ~9 m back from the glass, eye 1.8 m, 32 mm-equivalent, doors just right of centre
        eye = Vector((module.X_DOOR - 0.1, glass_y - 9.0, 1.8))
        z_lo = -0.87  # frame bottom at the glass plane: the bottom step's tread just in frame
    else:
        # Design Pataki 5: long lens from across 12th Main, doors right of centre, upper glass in frame
        eye = Vector((module.X_DOOR - 0.45, glass_y - 14.0, 2.4))
        z_lo = 0.7  # the fascia and the planted upper glass in frame, the lower steps cut off
    dist = glass_y - eye.y
    data.lens = 36.0 * dist / visible
    vis_h = visible * height / width
    z_hi = z_lo + vis_h
    centre_z = (z_lo + z_hi) / 2
    largest = max(visible, vis_h)
    data.shift_y = (centre_z - eye.z) / largest
    cam.location = eye
    cam.rotation_euler = (math.radians(90), 0.0, 0.0)  # level, looking +y
    scene.camera = cam
    return width, height


def _light():
    """Cool neutral daylight outside, a strong warm (~3000 K) glow inside for contrast."""
    kit.setup_world(strength=1.0, rotation_deg=200)
    sun = bpy.data.objects["sun"]
    sun.data.energy = 2.6
    sun.data.angle = math.radians(6)  # crisp, tight letter shadows
    sun.data.color = (1.0, 0.95, 0.88)  # late-day, slightly warm
    # light travelling into the facade from the front left and above: a tight letter shadow down-right
    sun.rotation_euler = Vector((0.35, 0.6, -0.65)).to_track_quat("-Z", "Y").to_euler()
    view = bpy.context.scene.view_settings
    if hasattr(view, "use_white_balance"):
        view.use_white_balance = True
        view.white_balance_temperature = 6500.0  # neutral: the white fascia reads cool white, not beige
        view.white_balance_tint = 0.0
    view.exposure = 0.2
    # render-only fill: the cafe's own warm ceiling light on both floors
    for x, y, z, size, power in ((-4.0, -2.5, 3.8, 3.5, 110), (2.5, -2.5, 3.8, 3.5, 100), (5.2, -3.5, 3.8, 2.0, 70),
                                 (1.0, 0.5, 3.8, 3.0, 90), (1.0, 4.0, 3.8, 2.0, 60), (-2.0, -3.5, 8.4, 6.0, 900),
                                 (5.2, -3.8, 8.4, 3.0, 90)):
        data = bpy.data.lights.new("fill", "AREA")
        data.shape = "SQUARE"
        data.size = size
        data.energy = power
        data.color = (1.0, 0.78, 0.52)  # ~2700 K: the golden interior of the dusk photos
        obj = bpy.data.objects.new("fill", data)
        obj.location = (x, y, z)
        bpy.context.scene.collection.objects.link(obj)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--views", default="front,close")
    parser.add_argument("--module", default="landmarks.araku")
    args = parser.parse_args(argv)
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    kit.reset()
    kit.build_base_materials()
    module = importlib.import_module(args.module)
    _street(module)
    with kit.layer("subject"):
        module.build(kit)
    kit.finalize()
    _real_glass()
    _matte_letters()
    _light()
    for name in args.views.split(","):
        width, height = _camera(module, name)
        # the Design Pataki close-up is a bright midday shot; the JAZ front is dusk
        bpy.context.scene.view_settings.exposure = 0.4 if name == "close" else 0.2
        kit.render(out / f"view_{name}.png", samples=args.samples, transparent=False, width=width, height=height)
    print(f"DONE views {out}")


main()
