"""Reference-matched Cycles stills of landmarks/rameshwaram.py for blind A/B checks (run on m071).

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b -P blender/signs/rameshwaram/render_refs.py -- \
        --out ~/indiranagar/work/rameshwaram/views [--views street,wide,sign,lockup] [--samples 128]

Builds the landmark on a small street set (100 Feet Road footpath and carriageway in front, avenue
trees, white apartment neighbours, a galvanised street light and overhead cables, autos and a few
passers-by; none of this is part of the module) under an overcast sky, and renders cameras framed
like the reference photos:
  street  from the footpath, looking up at the tower (official site photo)
  wide    across the road, the whole frontage (launch video)
  sign    the tower's kolam and name band over the canopy (launch video)
  lockup  the lockup block beside the pavilion (launch video)
"""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from kit import core as kit  # noqa: E402

VIEWS = {
    # name: (camera position, look-at target, lens mm, lens shift y); framed like the reference photos
    # (the shift stands in for the photos being upper crops of taller phone frames)
    "street": ((-1.2, -19.0, 2.4), (0.3, 0.0, 12.0), 18, 0.0),  # official site photo, held high, looking up
    "wide": ((-2.6, -24.5, 1.7), (-1.2, -4.0, 8.3), 19, 0.0),  # launch video: whole frontage from the far kerb
    "sign": ((1.5, -40.0, 1.8), (0.2, 0.0, 7.4), 50, 0.0),  # launch video: kolam + name band over canopy
    "lockup": ((4.9, -14.6, 1.75), (8.1, -8.9, 2.8), 28, 0.0),  # launch video: the lockup block
}
FY = -13.5  # plot front edge (footpath starts here)
MUTED = ("shirt_m", "jeans_m", "office_m", "kurta_m", "jeans_w", "office_w", "salwar", "shirt_m", "kurta_w", "saree")


def _apartment(x0, x1, y0, y1, floors, seed):
    """Plain white Bengaluru apartment block: window grid with grilles, balconies, AC boxes."""
    import random

    rng = random.Random(seed)
    fh = 3.0
    top = floors * fh
    kit.box("set_white", x0, y0, 0.0, x1, y1, top)
    kit.box("set_white", x0 - 0.15, y0 - 0.15, top, x1 + 0.15, y1 + 0.15, top + 0.9)
    n = max(2, int((x1 - x0) / 3.2))
    for f in range(1, floors):
        z = f * fh
        kit.box("set_white", x0, y0 - 1.0, z - 0.12, x1, y0, z + 0.05)  # balcony slab
        kit.box("set_white", x0, y0 - 1.0, z + 0.05, x1, y0 - 0.9, z + 0.45)  # balcony upstand
        kit.box("set_grille", x0, y0 - 1.0, z + 0.9, x1, y0 - 0.95, z + 0.96)  # MS railing top
        for k in range(int((x1 - x0) / 0.15)):
            bx = x0 + 0.07 + k * 0.15
            kit.box("set_grille", bx - 0.012, y0 - 0.99, z + 0.45, bx + 0.012, y0 - 0.96, z + 0.9)
    for f in range(floors):
        z = f * fh + 1.0
        for k in range(n):
            wx = x0 + (k + 0.5) * (x1 - x0) / n
            kit.box("set_glass", wx - 0.7, y0 - 0.02, z, wx + 0.7, y0, z + 1.3)
            for b in range(8):
                bx = wx - 0.63 + b * 0.18
                kit.box("set_grille", bx - 0.018, y0 - 0.08, z, bx + 0.018, y0 - 0.05, z + 1.3)
            for gz in (z + 0.43, z + 0.87):
                kit.box("set_grille", wx - 0.7, y0 - 0.08, gz - 0.018, wx + 0.7, y0 - 0.05, gz + 0.018)
            kit.box("set_white", wx - 0.85, y0 - 0.4, z + 1.45, wx + 0.85, y0, z + 1.55)  # sunshade
            kit.box("set_stain", wx - 0.55 + rng.uniform(-0.2, 0.2), y0 - 0.012, z - 0.9, wx - 0.25, y0 - 0.005, z)
            if rng.random() < 0.3:
                kit.box("set_white", wx + 0.8, y0 - 1.3, z + 0.3, wx + 1.5, y0 - 1.0, z + 0.8)
    # side face windows (seen obliquely): glass behind a grille, with a sunshade and a drain pipe
    for f in range(floors):
        z = f * fh + 1.0
        for yy in (y0 + 2.5, y0 + 7.0):
            for xf, sx in ((x0, -1), (x1, 1)):
                kit.box("set_glass", xf - 0.02, yy - 0.6, z, xf + 0.02, yy + 0.6, z + 1.2)
                for b in range(7):
                    by = yy - 0.54 + b * 0.18
                    kit.box("set_grille", xf + sx * 0.04 - 0.015, by - 0.015, z, xf + sx * 0.07 + 0.015, by + 0.015,
                            z + 1.2)
                kit.box("set_white", min(xf, xf + sx * 0.4), yy - 0.75, z + 1.3, max(xf, xf + sx * 0.4), yy + 0.75,
                        z + 1.4)
    for xf, sx in ((x0, -1), (x1, 1)):
        kit.cyl("set_grille", xf + sx * 0.12, y0 + 4.7, 0.0, 0.06, top, segs=6)


def _modern_neighbour(x0, x1, y0, y1, floors):
    """Modern white-and-beige block: deep recessed window bays with beige reveals, a terracotta-red
    roof edge."""
    fh = 3.2
    top = floors * fh
    kit.box("set_white", x0, y0, 0.0, x1, y1, top)
    kit.box("set_terracotta", x0 - 0.35, y0 - 0.5, top, x1 + 0.35, y1 + 0.35, top + 0.35)
    kit.box("set_terracotta", x0 - 0.2, y0 - 0.35, top + 0.35, x1 + 0.2, y1 + 0.2, top + 0.6)
    bays = max(2, int((x1 - x0) / 4.2))
    for f in range(floors):
        z = f * fh + 0.7
        for k in range(bays):
            cx = x0 + (k + 0.5) * (x1 - x0) / bays
            w = 1.3
            # beige reveal frame proud of the facade, the glass set 0.5 m back
            kit.box("set_beige", cx - w - 0.18, y0 - 0.55, z - 0.18, cx + w + 0.18, y0, z + 2.0)
            kit.box("set_shadow", cx - w, y0 - 0.56, z, cx + w, y0 - 0.05, z + 1.82)
            kit.box("set_glass", cx - w + 0.1, y0 - 0.1, z + 0.1, cx + w - 0.1, y0 - 0.06, z + 1.72)
            kit.box("set_grille", cx - w, y0 - 0.5, z + 0.95, cx + w, y0 - 0.44, z + 1.0)
        kit.box("set_beige", x0, y0 - 0.2, f * fh - 0.1, x1, y0, f * fh + 0.12)


def street_set():
    from props import people_vehicles as pv
    from props import trees

    kit.flat("set_white", "#DCD8CE", rough=0.85)  # weathered off-white
    kit.flat("set_stain", "#A9A397", rough=0.9)  # monsoon streaks under sills and slabs
    kit.flat("set_glass", "#5E6A74", rough=0.15, metal=0.2)
    kit.flat("set_grille", "#6E7174", rough=0.5, metal=0.6)
    kit.flat("set_galv", "#A4A8AA", rough=0.4, metal=0.8)
    kit.flat("set_wire", "#151515", rough=0.6)
    kit.flat("set_beige", "#CDBB9C", rough=0.8)
    kit.flat("set_terracotta", "#9C3F2A", rough=0.75)
    kit.flat("set_shadow", "#2A2826", rough=0.9)
    with kit.layer("set"):
        kit.box("pavers", -60, FY - 4.0, 0.0, 60, FY, 0.18)  # footpath
        kit.box("kerb", -60, FY - 4.2, 0.0, 60, FY - 4.0, 0.2)
        kit.box("asphalt", -60, FY - 40.0, -0.05, 60, FY - 4.0, 0.02)
        for x in (-20.0, -10.0, 0.0, 10.0, 20.0):
            kit.box("marking", x - 1.5, FY - 15.1, 0.02, x + 1.5, FY - 14.95, 0.03)
        _apartment(12.0, 26.0, -6.0, 14.0, 5, 1)  # right neighbour: white apartments
        _modern_neighbour(-27.0, -12.2, -9.0, 12.0, 4)  # left neighbour
        kit.box("concrete", -60, 16.0, 0.0, 60, 40.0, 11.0)  # backdrop row
        # galvanised street light on the footpath and overhead cables along it
        px, py = 3.2, FY - 1.6
        kit.cyl("set_galv", px, py, 0.18, 0.16, 11.0, segs=10, r_top=0.08)
        kit.segment("set_galv", (px, py, 10.8), (px, py - 1.8, 11.3), 0.08, 0.08)
        kit.box("set_galv", px - 0.2, py - 2.3, 11.15, px + 0.2, py - 1.6, 11.3)
        # a loose bundle of cables with different heights, sags and thicknesses (low enough to pass
        # under the name band in the across-road views)
        cables = (((-40, FY - 3.4), (px, py), 6.0, 0.9, 0.0, 0.008), ((px, py), (40, FY - 3.1), 6.3, 1.6, 0.0, 0.007),
                  ((-40, FY - 3.2), (px, py), 5.5, 1.7, 0.3, 0.011), ((-40, FY - 3.7), (40, FY - 3.9), 6.8, 2.6, -0.3, 0.005))
        for a, b, z, sag, dy, r in cables:
            n = 16
            pts = []
            for i in range(n + 1):
                t = i / n
                pts.append(((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1] + dy, z - sag * 4 * t * (1 - t)))
            for p, q in zip(pts, pts[1:]):
                kit.segment("set_wire", p, q, r, r)
        work = Path(tempfile.gettempdir()) / "rameshwaram_trees"
        work.mkdir(exist_ok=True)
        trees.materials(kit, work)
        for x, h, sp, v in ((-12.5, 12.0, "rain", 0), (9.5, 10.0, "neem", 2), (21.0, 12.0, "rain", 1)):
            with kit.at(x, FY - 2.2, 40.0 * v, z=0.18, scale=h / trees.REF_H):
                trees.build(kit, sp, variant=v)
        pv.materials(kit)
        with kit.at(26.0, FY - 6.5, 90.0):  # traffic kept off to the side, out of the frontage views
            pv.auto_rickshaw(kit, 402)
        import random

        rng = random.Random(77)
        # the footpath crowd spilling out of the queue: knots of families and friends near the
        # entrance gap, a second queue line along the railing, and a few passers-by further off
        k = 0
        groups = ((-1.8, 0.8, 9), (0.6, 1.0, 6), (-4.6, 1.1, 4), (7.0, 2.9, 3), (-9.5, 2.2, 2), (8.2, 1.3, 2))
        for gx, gd, n in groups:
            for _ in range(n):
                x = gx + rng.gauss(0, 0.6)
                if abs(x - px) < 0.6:
                    continue
                with kit.at(x, FY - max(0.35, gd + rng.gauss(0, 0.35)), rng.uniform(0, 360), z=0.18):
                    pv.person(kit, 3000 + k * 13, pose=rng.choice(("stand", "talk", "talk", "phone")),
                              outfit=rng.choice(MUTED))
                k += 1
        for _ in range(5):
            x = rng.choice((rng.uniform(-16, -11), rng.uniform(11, 17)))
            with kit.at(x, FY - rng.uniform(1.0, 3.0), rng.choice((90, 270)) + rng.uniform(-15, 15), z=0.18):
                pv.person(kit, 3000 + k * 13, pose=rng.choice(("walk", "phone_walk")))
            k += 1
        for i, (x, y, yaw) in enumerate(((-24.0, FY - 9.0, 90), (22.0, FY - 8.2, 90))):
            with kit.at(x, y, yaw):
                pv.scooter(kit, 520 + i * 5)
        with kit.at(-26.0, FY - 12.0, 90.0):
            pv.car(kit, 610, body="sedan")
        pv.bake(kit, layers=["set"])


def overcast(strength=1.0):
    """Soft overcast sky: an even pale grey dome, the sun turned right down."""
    world = bpy.context.scene.world
    nt = world.node_tree
    bg = nt.nodes["Background"]
    for link in list(bg.inputs["Color"].links):
        nt.links.remove(link)
    bg.inputs["Color"].default_value = (0.84, 0.86, 0.9, 1.0)
    bg.inputs["Strength"].default_value = strength
    sun = bpy.data.objects["sun"].data
    sun.energy = 0.9
    sun.angle = 0.3


def pavilion_bounce():
    """Warm light spilling out of the lit hall onto the steps, the forecourt and the canopy soffit
    (stands in for the many festoon and pendant lamps the module only suggests with emitters)."""
    data = bpy.data.lights.new("rc_bounce", "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = 15.0, 6.0
    data.energy = 1100.0
    data.color = (1.0, 0.78, 0.5)
    obj = bpy.data.objects.new("rc_bounce", data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (-2.2, -4.0, 3.7)  # just under the hall ceiling, shining down and out


def glare():
    """A soft fog-glow bloom on the render (the halo round the lit signs); best effort across
    compositor API versions."""
    scene = bpy.context.scene
    try:
        tree = bpy.data.node_groups.new("rc_glare", "CompositorNodeTree")
        scene.compositing_node_group = tree
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = tree.nodes.new("CompositorNodeRLayers")
        gl = tree.nodes.new("CompositorNodeGlare")
        out = tree.nodes.new("NodeGroupOutput")
        settings = {"Type": "Fog Glow", "Quality": "High", "Threshold": 1.6, "Size": 0.45, "Strength": 0.5}
        for name, val in settings.items():
            if name in gl.inputs:
                gl.inputs[name].default_value = val
        tree.links.new(rl.outputs["Image"], gl.inputs["Image"])
        tree.links.new(gl.outputs["Image"], out.inputs[0])
        return True
    except (AttributeError, KeyError, TypeError, RuntimeError) as err:
        print("GLARE unavailable:", err)
        return False


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--views", default=",".join(VIEWS))
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--variant", default=None)
    args = ap.parse_args(argv)
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    import importlib

    kit.reset()
    kit.build_base_materials()
    module = importlib.import_module("landmarks.rameshwaram")
    with kit.layer("subject"):
        module.build(kit, variant=args.variant)
    street_set()
    kit.finalize()
    kit.setup_world(strength=1.1, rotation_deg=200)
    overcast(1.7)  # the references are overcast, a bright white sky
    pavilion_bounce()
    scene = bpy.context.scene
    print("GLARE", glare())
    for name in args.views.split(","):
        pos, target, lens, shift = VIEWS[name]
        pos, target = Vector(pos), Vector(target)
        kit.camera(target, pos - target, (pos - target).length, lens=lens)
        scene.camera.data.shift_y = shift
        kit.render(out / f"view_{name}.png", samples=args.samples, transparent=False,
                   width=args.width, height=args.height)
        print("RENDERED", name, scene.camera.location[:])
    print("DONE views")


main()
