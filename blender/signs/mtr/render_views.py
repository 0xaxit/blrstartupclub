"""Reference-matched street views of the MTR landmark for blind A/B critique (run on m071).

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b ~/indiranagar/work/mtr/rN/mtr.blend \
        -P blender/signs/mtr/render_views.py -- --out ~/indiranagar/work/mtr/rN/views [--samples 128]

Opens the .blend written by kit/preview.py (module in local frame, front toward -y), adds
throwaway street context (footpath, neighbours, cables) that is NOT part of the landmark, and
renders cameras framed like the reference photos:
  front  ~ refs/yp472580 (day, eye level, looking up at the fascia; 4:3)
  door   ~ refs/yp472579 (day, close on doorway + gate; 3:4)
  night  ~ refs/mp1 (night, wide front-left; 4:3)
  wide   ~ day version of the night framing
"""

import argparse
import math
import sys

from pathlib import Path

import bpy
from mathutils import Vector

FY = -10.4
HERE = Path(__file__).resolve().parent


def mat(name, color, rough=0.8, emission=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    if emission:
        b.inputs["Emission Color"].default_value = (*emission[0], 1.0)
        b.inputs["Emission Strength"].default_value = emission[1]
    return m


def image_mat(name, path):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
    return m


def cube(name, lo, hi, material, tile=None, uv_front=False):
    me = bpy.data.meshes.new(name)
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me.from_pydata(v, [], f)
    if tile:
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            n = poly.normal
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                if abs(n.z) > 0.5:
                    uv.data[li].uv = (co.x / tile, co.y / tile)
                elif abs(n.x) > 0.5:
                    uv.data[li].uv = (co.y / tile, co.z / tile)
                else:
                    uv.data[li].uv = (co.x / tile, co.z / tile)
    if uv_front:  # whole image on the -y face
        uv = me.uv_layers.new(name="UVMap")
        for li, loop in enumerate(me.loops):
            co = me.vertices[loop.vertex_index].co
            uv.data[li].uv = ((co.x - x0) / (x1 - x0), (co.z - z0) / (z1 - z0))
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def context_props():
    grey = mat("ctx_grey_house", (0.36, 0.42, 0.5), 0.9)
    pale = mat("ctx_pale", (0.62, 0.6, 0.56), 0.9)
    frame = mat("ctx_concrete_frame", (0.16, 0.12, 0.08), 0.9)  # weathered bamboo scaffold
    road = mat("ctx_road", (0.08, 0.08, 0.085), 0.95)
    grille = mat("ctx_grille", (0.03, 0.03, 0.035), 0.5)
    glass = mat("ctx_window", (0.05, 0.06, 0.07), 0.2)
    notice = mat("ctx_notice", (0.85, 0.55, 0.15), 0.6)
    notice2 = mat("ctx_notice2", (0.2, 0.45, 0.8), 0.6)
    shop = mat("ctx_shop_sign", (0.8, 0.8, 0.82), 0.4, emission=((1.0, 0.95, 0.9), 0.1))
    shop_red = mat("ctx_shop_red", (0.8, 0.1, 0.1), 0.4, emission=((1.0, 0.2, 0.15), 0.4))
    pav = bpy.data.materials.get("mtr_pavers") or mat("ctx_footpath", (0.33, 0.32, 0.3), 0.9)
    kerb = mat("ctx_kerb", (0.55, 0.54, 0.5), 0.9)
    cube("ctx_foot", (-30, -15.2, -0.05), (30, -12.0, 0.06), pav, tile=1.2)
    cube("ctx_kerb", (-30, -15.4, -0.1), (30, -15.2, 0.12), kerb)
    cube("ctx_road", (-30, -40, -0.1), (30, -15.4, 0.0), road)
    # left neighbour: blue-grey house with windows behind a black grille gate and notice boards
    cube("ctx_left_house", (-15, -8.0, 0), (-6.3, 4, 7.0), grey)
    for x in (-13.5, -11.0, -8.6):
        for z in (1.2, 4.3):
            cube(f"ctx_lwin{x}{z}", (x, -8.05, z), (x + 1.2, -7.98, z + 1.3), glass)
    cube("ctx_left_slab", (-15, -9.0, 3.1), (-6.3, -8.0, 3.25), pale)
    blue = mat("ctx_blue_gate", (0.02, 0.12, 0.42), 0.5)  # blue painted gate frame (bars stay black)
    cube("ctx_gate_fascia", (-12.6, FY - 0.3, 2.35), (-6.2, FY + 0.1, 2.6), blue)
    cube("ctx_gate_plate", (-12.6, FY - 0.03, 1.2), (-6.3, FY + 0.03, 1.3), blue)
    for i in range(20):
        x = -12.6 + i * 0.3
        cube(f"ctx_bar{i}", (x, FY - 0.02, 0.1), (x + 0.04, FY + 0.02, 2.2), grille)
    cam = mat("ctx_cctv", (0.85, 0.85, 0.82), 0.5)
    cube("ctx_cctv", (-6.9, FY - 0.35, 2.6), (-6.7, FY - 0.05, 2.72), cam)
    cube("ctx_rail", (-12.6, FY - 0.03, 2.1), (-6.3, FY + 0.03, 2.18), grille)
    cube("ctx_rail2", (-12.6, FY - 0.03, 0.1), (-6.3, FY + 0.03, 0.18), grille)
    board = image_mat("ctx_noparking", HERE / "tex_noparking.png")
    cube("ctx_notice_a", (-7.7, FY - 0.06, 1.0), (-6.75, FY - 0.04, 1.95), board, uv_front=True)
    del notice, notice2
    # a leafy rain tree overhanging the left neighbour's gate
    leaf = mat("ctx_leaf", (0.035, 0.08, 0.025), 0.8)
    leaf2 = mat("ctx_leaf2", (0.06, 0.12, 0.035), 0.8)
    trunk = mat("ctx_trunk", (0.12, 0.1, 0.08), 0.9)
    cube("ctx_trunk", (-10.3, -8.5, 0), (-9.9, -8.1, 5.5), trunk)
    import random  # noqa: PLC0415
    rnd = random.Random(8)
    # a ragged, see-through crown of individual leaves: ~90 twigs, each a spray of small leaf cards
    verts, faces, mids = [], [], []
    for _ in range(150):
        c = Vector((rnd.uniform(-12.3, -7.2), rnd.uniform(-11.6, -8.2), rnd.uniform(5.6, 8.8)))
        spread = rnd.uniform(0.25, 0.45)
        for _ in range(170):
            p = c + Vector((rnd.gauss(0, spread), rnd.gauss(0, spread * 0.8), rnd.gauss(0, spread * 0.45)))
            a = rnd.uniform(0, math.tau)
            d = Vector((math.cos(a), math.sin(a), rnd.uniform(-0.6, 0.2))).normalized() * rnd.uniform(0.14, 0.22)
            side = d.cross(Vector((0.3, -0.5, 1.0))).normalized() * rnd.uniform(0.05, 0.08)
            i0 = len(verts)
            verts += [tuple(p), tuple(p + d * 0.5 + side), tuple(p + d), tuple(p + d * 0.5 - side)]
            faces.append((i0, i0 + 1, i0 + 2, i0 + 3))
            mids.append(1 if rnd.random() < 0.3 else 0)
    me = bpy.data.meshes.new("ctx_canopy")
    me.from_pydata(verts, [], faces)
    me.materials.append(leaf)
    me.materials.append(leaf2)
    for poly, mi in zip(me.polygons, mids):
        poly.material_index = mi
    ob = bpy.data.objects.new("ctx_canopy", me)
    bpy.context.scene.collection.objects.link(ob)
    for k in range(5):  # a few branches into the crown
        a = k / 5 * math.tau
        cube(f"ctx_branch{k}", (-10.15 + 1.2 * math.cos(a) - 0.06, -8.3 + 0.8 * math.sin(a) - 0.06, 5.0),
             (-10.15 + 1.2 * math.cos(a) + 0.06, -8.3 + 0.8 * math.sin(a) + 0.06, 6.6), trunk)
    cube("ctx_left_pillar2", (-13.1, FY - 0.2, 0), (-12.6, FY + 0.3, 2.6), pale)
    # right neighbour: a finished, plastered G+3 with lit shop windows and a bamboo scaffold on
    # its face, then a lit shop beyond
    cube("ctx_right_bldg", (6.4, -9.6, 0), (14.5, 4.0, 12.6), mat("ctx_right_grey", (0.12, 0.12, 0.115), 0.9))
    lit = mat("ctx_lit_window", (0.22, 0.22, 0.2), 0.3, emission=((1.0, 0.9, 0.7), 0.1))
    for z in (4.2, 7.4, 10.4):
        for x in (7.0, 9.6, 12.2):
            cube(f"ctx_rwin{x}{z}", (x, -9.65, z), (x + 1.8, -9.6, z + 1.4), lit if (x + z) % 3 < 1.5 else glass)
    cube("ctx_right_shop", (6.6, -9.7, 0.3), (14.3, -9.6, 2.9), glass)  # shuttered at night
    cube("ctx_right_shop_sign", (6.6, -9.8, 3.0), (14.3, -9.7, 3.7), shop)
    for x in (6.6, 8.6, 10.6, 12.6, 14.4):
        cube(f"ctx_scaf{x}", (x, -10.3, 3.8), (x + 0.07, -10.23, 12.6), frame)
    for z in (4.5, 6.5, 8.5, 10.5, 12.5):
        cube(f"ctx_scafh{z}", (6.6, -10.3, z), (14.47, -10.23, z + 0.07), frame)
    cube("ctx_shop", (15.0, -9.8, 0), (22, 2, 4.0), pale)
    cube("ctx_shop_sign", (15.2, -9.92, 2.8), (20.0, -9.82, 3.6), shop)
    cube("ctx_shop_logo", (15.4, -9.95, 2.9), (16.2, -9.9, 3.5), shop_red)
    # overhead cable
    cab = bpy.data.curves.new("ctx_cable", "CURVE")
    cab.dimensions = "3D"
    cab.bevel_depth = 0.012
    sp = cab.splines.new("POLY")
    pts = [(-20 + 4 * i, -13.0 + 0.2 * i, 7.8 - 0.9 * math.sin(math.pi * i / 10)) for i in range(11)]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1.0)
    ob = bpy.data.objects.new("ctx_cable", cab)
    ob.data.materials.append(grille)
    bpy.context.scene.collection.objects.link(ob)


def overcast():
    """Soft white overcast sky, weak sun: the day references are all overcast."""
    world = bpy.context.scene.world
    nt = world.node_tree
    bg = nt.nodes["Background"]
    for link in list(bg.inputs["Color"].links):
        nt.links.remove(link)
    bg.inputs["Color"].default_value = (0.82, 0.85, 0.88, 1.0)
    bg.inputs["Strength"].default_value = 1.25
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" and ob.data.type == "SUN":
            ob.data.energy = 0.9


GLOW = {"bulb": 10.0, "globe": 12.0, "tubelight": 0.5, "logo_red": 3.0, "logo_slice": 36.0, "logo_side": 3.0,
        "sign_1924_in": 6.0, "sign_1924_side": 3.0, "sign_1924_line": 1.0,
        "sign_1924": 2.4, "sign_blade": 12.0, "sign_red": 0.35, "glass_roof": 0.2, "lamp_warm": 1.2,
        "window_lit": 60.0, "ctx_shop": 3.0, "ctx_lit_window": 1.2}
NEON_ORANGE = (1.0, 0.13, 0.0, 1.0)  # linear; the 1924 tubes glow orange-red, not yellow


def boost_signs():
    """Night: the channel letters, monogram and blade box are lit; scale their emission up."""
    for m in bpy.data.materials:
        if not m.use_nodes or "Principled BSDF" not in m.node_tree.nodes:
            continue
        for key, factor in GLOW.items():
            if key in m.name:
                inp = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
                inp.default_value *= factor
                break
    for m in bpy.data.materials:
        if m.name.startswith("img_tex_menu") or m.name.startswith("img_tex_kannada") or m.name.startswith(
                "img_tex_roofboard"):
            b = m.node_tree.nodes["Principled BSDF"]
            tex = next(n for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
            m.node_tree.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 0.02 if "roofboard" in m.name else 1.2
    for name in ("mtr_sign_1924", "mtr_sign_1924_side"):
        m = bpy.data.materials.get(name)
        if m:
            m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = NEON_ORANGE
    word = bpy.data.materials.get("mtr_sign_word_chrome")
    if word:  # at night the letter faces are backlit: the logotype reads white on the dark red panel
        b = word.node_tree.nodes["Principled BSDF"]
        for link in list(b.inputs["Emission Color"].links):
            word.node_tree.links.remove(link)
        b.inputs["Emission Color"].default_value = (0.92, 0.93, 0.96, 1.0)
        b.inputs["Emission Strength"].default_value = 2.2
    side = bpy.data.materials.get("mtr_sign_word_side")
    if side:  # the white acrylic returns are lit from inside: a white halo round each letter
        b = side.node_tree.nodes["Principled BSDF"]
        b.inputs["Emission Color"].default_value = (1.0, 0.97, 0.94, 1.0)
        b.inputs["Emission Strength"].default_value = 0.6


def place_camera(eye, target, lens):
    cam_data = bpy.data.cameras.new("refcam")
    cam_data.lens = lens
    cam_data.sensor_width = 36
    cam = bpy.data.objects.new("refcam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = Vector(eye)
    cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return cam


def sky(strength):
    world = bpy.context.scene.world
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = strength


def night():
    sky(0.004)
    boost_signs()
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" and ob.data.type == "SUN":
            ob.data.energy = 0.0
    for name, loc, energy, color, size in (
        ("n_portico", (-3.4, FY - 0.5, 2.6), 110, (0.95, 0.97, 1.0), 1.0),  # tube light under the fascia
        ("n_corridor", (-3.4, FY + 2.0, 2.4), 60, (1.0, 0.6, 0.3), 1.2),
        ("n_corridor2", (-3.4, FY + 6.0, 2.4), 75, (1.0, 0.6, 0.3), 1.2),
        ("n_bay", (4.6, FY + 1.6, 2.9), 300, (0.9, 0.95, 1.0), 1.2),
        ("n_gate", (1.5, FY - 1.2, 3.0), 35, (1.0, 0.88, 0.72), 1.5),
        ("n_frame", (10.0, -11.5, 6.0), 15, (0.85, 0.9, 1.0), 2.0),
        ("n_street", (-2.0, -17.0, 5.0), 80, (1.0, 0.62, 0.3), 1.5),
    ):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (0.0, 0.0, 0.0) if name != "n_sign" else (math.radians(80), 0, 0)
        if name == "n_street":
            lo.rotation_euler = (math.radians(20), 0, 0)  # pools on the footpath, no wall wash
        if name == "n_gate":  # faces the gate (+y)
            lo.rotation_euler = (math.radians(75), 0, 0)
        bpy.context.scene.collection.objects.link(lo)
    # a cool LED streetlamp pool on the footpath in front of the gate
    ld = bpy.data.lights.new("n_lamp", "SPOT")
    ld.energy = 700
    ld.color = (1.0, 0.8, 0.55)  # warm sodium-ish pool, as in the night photo
    ld.spot_size = math.radians(80)
    ld.spot_blend = 0.6
    ld.shadow_soft_size = 0.3
    lo = bpy.data.objects.new("n_lamp", ld)
    lo.location = (1.5, FY - 4.5, 7.5)
    bpy.context.scene.collection.objects.link(lo)


VIEWS = {
    "front": {"eye": (-3.4, FY - 7.0, 1.6), "target": (-2.34, FY - 0.08, 3.3), "lens": 26, "w": 1080, "h": 810},
    "door": {"eye": (-2.7, FY - 5.3, 1.7), "target": (-2.3, FY, 1.75), "lens": 24, "w": 825, "h": 1100},
    # the night photo is a low, very wide phone shot from the front-left
    "night": {"eye": (-3.4, FY - 7.0, 1.3), "target": (0.9, FY, 3.5), "lens": 14, "w": 800, "h": 600,
              "night": True},
    "blade": {"eye": (-5.0, FY - 3.5, 5.2), "target": (-1.2, FY + 0.8, 6.4), "lens": 35, "w": 800, "h": 600},
    "wide": {"eye": (-2.2, FY - 8.2, 1.55), "target": (-0.4, FY, 3.6), "lens": 16, "w": 800, "h": 600},
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--views", default="front,door,wide,night")
    args = ap.parse_args(argv)
    from pathlib import Path  # noqa: PLC0415

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    context_props()
    overcast()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 64
    # phone photos keep the sign's saturated crimson / orange; AgX would desaturate them to salmon
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.film_transparent = False
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    scene.cycles.device = "GPU"
    names = args.views.split(",")
    for name in [n for n in names if not VIEWS[n].get("night")] + [n for n in names if VIEWS[n].get("night")]:
        v = VIEWS[name]
        if v.get("night"):
            night()
        place_camera(v["eye"], v["target"], v["lens"])
        scene.render.resolution_x = v["w"]
        scene.render.resolution_y = v["h"]
        scene.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print("VIEW", name, out / f"{name}.png")


main()
