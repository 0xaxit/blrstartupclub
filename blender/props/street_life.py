"""Bengaluru street life: vendor stalls, road texture, vehicles and pink trees.

Every builder is authored in local metres at the origin, ground at z = 0, with its
front (vehicle nose, stall counter) toward −y. The district scatters them with
`with kit.at(x, y, rot): KINDS[name][0](kit)`.

Textures live in blender/signs/street/ (street.html → headless Chrome):
  bmtc_side.png / bmtc_dest.png  BMTC ordinary (classic red/cream) livery + LED board;
                                 seal = official BMTC logo (Wikimedia Commons, public domain)
  crack.png, litter.png, petals.png, snacks.png, marigold.png, tea_board.png
"""

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

SIGNS = "street"
FOOTPRINT = (34.0, 30.0)  # showcase grid

SKIN = ("#8A5638", "#6B4229", "#A06A45", "#7A4B30")
SHIRTS = ("#F2F2EE", "#3E6FB0", "#C9483B", "#6A8F3A", "#E0B040", "#8C8C8C", "#2F3A56")
SARIS = ("#C2185B", "#E65100", "#6A1B9A", "#00897B", "#F9A825", "#AD1457")
PAINTS = {
    "white": "#EDEDEA",
    "silver": "#A6ABAF",
    "red": "#A51D1D",
    "grey": "#585C60",
    "blue": "#1F3F7A",
    "black": "#15171A",
    "maroon": "#5C1822",
}
AUTO_BODIES = {"green": "#2B7F3A", "teal": "#1F7F6A", "ev_blue": "#2D6FB5"}


# ------------------------------------------------------------ materials ---
def _img_tiled(kit, name, png, tile, rough=0.6):
    """Material that repeats a street/ texture with the kit's box UVs (`tile` metres)."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(kit.sign(png, SIGNS)), check_existing=True)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = rough
    kit.MATS[name] = mat
    kit.TILE[name] = tile
    return mat


def _materials(kit):
    f = kit.flat
    f("street_wood", "#7A4E2D", rough=0.8)
    f("street_wood_dark", "#4E3220", rough=0.85)
    f("street_blue_tin", "#2F74B5", rough=0.45, metal=0.3)
    f("street_steel", "#C8CCCF", rough=0.22, metal=1.0)
    f("street_black_iron", "#1B1B1B", rough=0.6, metal=0.4)
    f("street_tea", "#8A4B1C", rough=0.2)
    f("street_tumbler", "#DCE6E8", rough=0.05, coat=0.5, alpha=0.45)
    f("street_coco_green", "#5E8F2A", rough=0.45)
    f("street_coco_light", "#86A83A", rough=0.45)
    f("street_coco_king", "#D98E2B", rough=0.45)
    f("street_husk", "#8C7440", rough=0.95)
    f("street_husk_fibre", "#B89B67", rough=0.95)
    f("street_dosa", "#D89A3A", rough=0.6)
    f("street_batter", "#EFE8D6", rough=0.4)
    f("street_leaf", "#3E7D2A", rough=0.5)
    f("street_lpg", "#C8242B", rough=0.35, coat=0.4)
    f("street_awning", "#1E63B8", rough=0.6)
    f("street_awning_orange", "#E0701B", rough=0.6)
    f("street_wicker", "#B08A4F", rough=0.9)
    f("street_marigold_y", "#F5C518", rough=0.8)
    f("street_jasmine", "#F7F5EA", rough=0.7)
    f("street_rose", "#B0102A", rough=0.7)
    f("street_mat", "#2C6E9E", rough=0.7)
    f("street_umb_red", "#D2302C", rough=0.6)
    f("street_umb_yellow", "#F2C21B", rough=0.6)
    f("street_hair", "#15110E", rough=0.7)
    f("street_rubber", "#141414", rough=0.85)
    f("street_hub", "#8E9398", rough=0.35, metal=0.9)
    f("street_seat", "#1C1C1C", rough=0.55)
    f("street_headlamp", "#FFF8E8", rough=0.1, emission=("#FFF3D6", 1.5))
    f("street_taillamp", "#C3121B", rough=0.2, emission=("#FF2020", 0.6))
    f("street_indicator", "#F28C1B", rough=0.2)
    f("street_plate_yellow", "#F2C31B", rough=0.4)
    f("street_plate_white", "#F4F4F0", rough=0.4)
    f("street_auto_yellow", "#E89A00", rough=0.55)
    f("street_auto_black", "#161616", rough=0.5)
    f("street_car_glass", "#22313A", rough=0.05, metal=0.2, coat=0.8)
    f("street_bmtc_red", "#A3182A", rough=0.35, coat=0.5)
    f("street_bmtc_cream", "#EFE2BC", rough=0.4, coat=0.4)
    f("street_bus_glass", "#2A3940", rough=0.05, metal=0.1, coat=0.8)
    f("street_bus_door", "#39464C", rough=0.1, metal=0.3)
    f("street_pit_floor", "#3B3128", rough=0.95)
    f("street_puddle", "#4A3B28", rough=0.04, coat=1.0)
    f("street_rubble", "#6F6A63", rough=0.9)
    f("street_rubble_dark", "#34322F", rough=0.9)
    f("street_muck", "#3F3325", rough=0.9)
    f("street_sack", "#E0D9C4", rough=0.8)
    f("street_bag_black", "#121212", rough=0.3, coat=0.4)
    f("street_bag_blue", "#2F6FC0", rough=0.35)
    f("street_bag_pink", "#E26BA0", rough=0.35)
    f("street_bag_white", "#E6EBEE", rough=0.35)
    f("street_bag_green", "#3C8C47", rough=0.35)
    f("street_pet", "#A9CFE0", rough=0.05, coat=0.6, alpha=0.6)
    f("street_pet_green", "#5FAF6A", rough=0.05, coat=0.6, alpha=0.7)
    f("street_cap", "#1E5BD0", rough=0.4)
    f("street_paper", "#EDEBE4", rough=0.9)
    f("street_card", "#A57C4F", rough=0.9)
    f("street_scum", "#56613A", rough=0.5)
    f("street_foam", "#F4F4F0", rough=0.8)
    f("street_thermocol", "#F1F1EC", rough=0.9)
    f("street_lake", "#2F3F2E", rough=0.06, coat=0.6)
    f("street_slipper", "#2B5FAF", rough=0.7)
    f("street_chrome", "#DADDE0", rough=0.12, metal=1.0)
    kit.textured("street_tin", "corrugated_iron_02", 1.2, tint="#C9CCCD", normal_strength=1.2, bevel=False)
    kit.textured("street_plank", "brown_planks_05", 1.5, tint="#B07A50", normal_strength=0.8, bevel=False)
    kit.textured("street_pit_asphalt", "worn_asphalt", 1.5, tint="#8E8B86", normal_strength=1.2, bevel=False)
    kit.textured("street_mud", "brown_mud_02", 1.2, normal_strength=1.0, bevel=False)
    kit.textured("street_road", "asphalt_02", 5.0, normal_strength=0.8, bevel=False)
    _img_tiled(kit, "street_snacks", "snacks.png", 0.55, rough=0.25)
    _img_tiled(kit, "street_marigold", "marigold.png", 0.35, rough=0.8)


def _cloth(kit, hex_color):
    name = f"street_cloth_{hex_color.lstrip('#').lower()}"
    kit.flat(name, hex_color, rough=0.8)
    return name


def _paint(kit, prefix, color):
    hex_color = PAINTS.get(color, AUTO_BODIES.get(color, color))
    name = f"street_{prefix}_{hex_color.lstrip('#').lower()}"
    kit.flat(name, hex_color, rough=0.28, coat=0.8)
    return name


# ------------------------------------------------------ geometry helpers ---
def _prism_x(kit, mat, profile, x0, x1):
    """Prism along local x from a CCW (y, z) side profile (car bodies, cowls)."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    left = [bm.verts.new(m @ Vector((x0, y, z))) for y, z in profile]
    right = [bm.verts.new(m @ Vector((x1, y, z))) for y, z in profile]
    bm.faces.new(list(reversed(left)))
    bm.faces.new(right)
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((left[i], left[j], right[j], right[i]))


def _pole(kit, mat, a, b, r, segs=6):
    """Round rod between two local points (bamboo, rebar, garlands)."""
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r, d.length, segs=segs)


def _wheel(kit, x, y, z, r, w, segs=12, hub=0.55):
    """Tyre with a hub, axle along local x."""
    m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    kit.cone("street_rubber", m, r, r, w, segs=segs)
    kit.cone("street_hub", m, r * hub, r * hub, w + 0.012, segs=max(6, segs // 2))


def _ring(kit, mat, rings):
    """Connect consecutive closed rings of local 3D points with quads."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    prev = None
    for ring in rings:
        cur = [bm.verts.new(m @ Vector(p)) for p in ring]
        if prev:
            n = len(cur)
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((prev[i], prev[j], cur[j], cur[i]))
        prev = cur
    return prev


def _blob(kit, mat, x, y, z, sx, sy, sz, segs=7, rings=5, rot=0.0):
    """Low-poly squashed sphere (bags, coconuts, heads)."""
    with kit.at(x, y, math.degrees(rot), z=z):
        kit.sphere(mat, 0, 0, 0, 1.0, segs=segs, rings=rings, scale=(sx, sy, sz))


# --------------------------------------------------------------- people ---
def _person(kit, x, y, z=0.0, rot=0.0, legs="stand", top="#F2F2EE", bottom="#3A3A3A", skin=None,
            sari=False, seat=0.45, hands=None, helmet=None, seed=0):
    """Stylised low-poly figure facing −y (≈250 tris). legs: stand | sit | floor | ride.

    `hands` = (y, z) local reach target for both hands (cooking, handlebars).
    """
    rnd = random.Random(seed)
    skin = kit.flat(f"street_skin_{seed % len(SKIN)}", skin or SKIN[seed % len(SKIN)], rough=0.6).name
    top_m = _cloth(kit, top)
    bot_m = _cloth(kit, top if sari else bottom)
    with kit.at(x, y, rot, z=z):
        if legs == "stand":
            base = 0.84
            if sari:
                kit.cyl(bot_m, 0, 0, 0.02, 0.2, base - 0.02, segs=8, r_top=0.16)
            else:
                for sx in (-0.08, 0.08):
                    kit.cyl(bot_m, sx, 0, 0.04, 0.07, base - 0.04, segs=6, r_top=0.08)
            for sx in (-0.08, 0.08):
                kit.box("street_rubber", sx - 0.045, -0.1, 0, sx + 0.045, 0.04, 0.05)
        elif legs in ("sit", "ride"):
            base = seat
            knee_y, spread = (-0.4, 0.09) if legs == "sit" else (-0.32, 0.15)
            foot_z = 0.05 if legs == "sit" else max(0.05, seat - 0.5)
            for sx in (-spread, spread):
                kit.segment(bot_m, (sx, 0.02, seat + 0.06), (sx, knee_y, seat + 0.08), 0.13, 0.13)
                kit.segment(bot_m, (sx, knee_y, seat + 0.06), (sx, knee_y - 0.04, foot_z + 0.04), 0.1, 0.1)
                kit.box("street_rubber", sx - 0.045, knee_y - 0.2, foot_z - 0.05, sx + 0.045, knee_y + 0.02, foot_z)
        else:  # floor, cross-legged
            base = 0.14
            kit.cyl(bot_m, 0, -0.08, 0.0, 0.34, 0.16, segs=10, r_top=0.26)
        # torso, neck, head
        kit.cyl(top_m, 0, 0, base, 0.17, 0.56, segs=8, r_top=0.15)
        if sari:
            kit.segment(top_m, (-0.15, -0.1, base + 0.55), (0.14, -0.13, base + 0.1), 0.12, 0.035)
        kit.cyl(skin, 0, 0, base + 0.55, 0.05, 0.08, segs=6)
        head_z = base + 0.72
        kit.sphere(skin, 0, 0, head_z, 0.105, segs=8, rings=6)
        if helmet:
            kit.sphere(_cloth(kit, helmet), 0, 0.01, head_z + 0.03, 0.135, segs=8, rings=6, scale=(1, 1.08, 0.95))
        else:
            kit.sphere("street_hair", 0, 0.02, head_z + 0.03, 0.106, segs=8, rings=5, scale=(1.0, 1.0, 0.85))
            if sari:
                kit.sphere("street_hair", 0, 0.12, head_z - 0.02, 0.05, segs=6, rings=4)
        # arms
        sh_z = base + 0.5
        for sx in (-1, 1):
            shoulder = (sx * 0.2, 0.0, sh_z)
            if hands:
                hy, hz = hands
                elbow = (sx * 0.23, hy * 0.45, sh_z - 0.25)
                hand = (sx * 0.2, hy, hz)
            else:
                swing = rnd.uniform(-0.06, 0.06)
                elbow = (sx * 0.24, swing, sh_z - 0.27)
                hand = (sx * 0.24, swing - 0.05, sh_z - 0.52)
            kit.segment(top_m, shoulder, elbow, 0.085, 0.085)
            kit.segment(skin, elbow, hand, 0.07, 0.07)


# -------------------------------------------------------------- vendors ---
def tea_stall(kit):
    """Tin-roof tea push-cart: big steel kettle on a stove, tumblers, bench, snack strips."""
    _materials(kit)
    # cart body on four iron wheels
    kit.box("street_blue_tin", -0.9, -0.4, 0.32, 0.9, 0.4, 1.0)
    kit.box("street_steel", -0.95, -0.45, 1.0, 0.95, 0.45, 1.03)
    kit.box("street_wood_dark", -0.92, -0.42, 0.3, 0.92, 0.42, 0.34)
    for x in (-0.7, 0.7):
        for y in (-0.3, 0.3):
            _wheel(kit, x - 0.03, y, 0.16, 0.16, 0.06, segs=10)
    kit.decal(kit.sign("tea_board.png", SIGNS), (-0.72, -0.405, 0.5), (0.72, -0.405, 0.5), 0.42)
    # poles + sloping corrugated tin roof
    for x in (-0.88, 0.88):
        kit.cyl("street_black_iron", x, -0.42, 1.03, 0.022, 1.12, segs=6)
        kit.cyl("street_black_iron", x, 0.42, 1.03, 0.022, 0.97, segs=6)
    roof = Matrix.Translation((0, -0.08, 2.08)) @ Matrix.Rotation(math.radians(-9), 4, "X")
    kit.obox("street_tin", roof, 2.3, 1.55, 0.02)
    # stove + big steel kettle (right) and tumbler tray (left)
    kit.cyl("street_black_iron", 0.45, 0.05, 1.03, 0.17, 0.13, segs=10)
    kit.cyl("street_steel", 0.45, 0.05, 1.16, 0.2, 0.34, segs=14, r_top=0.18)
    kit.cyl("street_steel", 0.45, 0.05, 1.5, 0.18, 0.08, segs=14, r_top=0.08)
    kit.sphere("street_black_iron", 0.45, 0.05, 1.6, 0.035, segs=6, rings=4)
    kit.segment("street_steel", (0.3, -0.08, 1.3), (0.16, -0.24, 1.5), 0.05, 0.05)
    kit.segment("street_black_iron", (0.3, 0.05, 1.62), (0.6, 0.05, 1.62), 0.03, 0.03)
    for x in (0.3, 0.6):
        kit.segment("street_black_iron", (x, 0.05, 1.62), (x + (0.03 if x < 0.4 else -0.03), 0.05, 1.47), 0.03, 0.03)
    kit.cyl("street_steel", 0.05, 0.22, 1.03, 0.13, 0.26, segs=10)  # milk vessel
    kit.box("street_steel", -0.7, -0.3, 1.03, -0.15, 0.05, 1.045)
    for i in range(6):
        tx, ty = -0.62 + (i % 3) * 0.18, -0.2 + (i // 3) * 0.16
        kit.cyl("street_tumbler", tx, ty, 1.045, 0.034, 0.1, segs=6, r_top=0.04)
        kit.cyl("street_tea", tx, ty, 1.05, 0.03, 0.075, segs=6)
    # hanging snack-packet strips along the front roof edge
    for x in (-0.8, -0.58, -0.36, 0.3, 0.52, 0.74):
        kit.box("street_snacks", x - 0.05, -0.74, 1.3, x + 0.05, -0.735, 1.98)
        kit.cyl("street_black_iron", x, -0.737, 1.98, 0.005, 0.1, segs=4)
    kit.cyl("street_black_iron", -0.9, -0.737, 2.07, 0.01, 1.8, segs=4, axis="X")
    # customer bench
    kit.box("street_plank", -0.85, -1.45, 0.42, 0.85, -1.15, 0.47)
    for x in (-0.75, 0.75):
        kit.box("street_wood_dark", x - 0.03, -1.42, 0, x + 0.03, -1.18, 0.42)
    # vendor behind the counter, two customers
    _person(kit, 0.15, 0.75, legs="stand", top="#F2F2EE", bottom="#E8E2CF", hands=(-0.45, 1.1), seed=1)
    _person(kit, -0.35, -1.3, rot=180, legs="sit", top=SHIRTS[1], bottom="#2E2E36", hands=(-0.3, 0.95), seed=2)
    _person(kit, 1.2, -1.05, rot=150, legs="stand", top=SARIS[2], sari=True, seed=3)


def coconut_cart(kit):
    """Tender-coconut cart: heap of green coconuts, machete, husks on the ground."""
    _materials(kit)
    rnd = random.Random(41)
    kit.box("street_plank", -0.95, -0.5, 0.62, 0.95, 0.5, 0.68)
    for sx in (-1, 1):
        kit.box("street_wood_dark", -0.95, sx * 0.5 - 0.03, 0.68, 0.95, sx * 0.5 + 0.03, 0.8)
        kit.box("street_wood_dark", sx * 0.95 - 0.03, -0.5, 0.68, sx * 0.95 + 0.03, 0.5, 0.8)
    # two big cart wheels + handles + stand
    for x in (-0.99, 0.93):
        _wheel(kit, x, 0.0, 0.36, 0.36, 0.06, segs=14, hub=0.2)
    kit.cyl("street_black_iron", -1.0, 0.0, 0.36, 0.02, 2.0, segs=6, axis="X")
    for y in (-0.35, 0.35):
        kit.segment("street_wood_dark", (0.9, y, 0.66), (1.7, y, 0.85), 0.05, 0.05)
        kit.segment("street_wood_dark", (-0.85, y, 0.62), (-0.85, y, 0.0), 0.05, 0.05)
    # coconut heap: 3 layers
    greens = ("street_coco_green",) * 4 + ("street_coco_light",) * 2 + ("street_coco_king",)
    layers = ((4, 3, 0.0), (3, 2, 0.19), (2, 1, 0.36))
    for nx, ny, dz in layers:
        for i in range(nx):
            for j in range(ny):
                cx = (i - (nx - 1) / 2) * 0.36 + rnd.uniform(-0.04, 0.04)
                cy = (j - (ny - 1) / 2) * 0.3 + rnd.uniform(-0.03, 0.03)
                _blob(kit, rnd.choice(greens), cx - 0.1, cy, 0.8 + dz, 0.13, 0.12, 0.15, segs=7, rings=5,
                      rot=rnd.uniform(0, math.pi))
    # opened coconut + machete on the corner
    _blob(kit, "street_husk_fibre", 0.7, -0.3, 0.74, 0.1, 0.1, 0.07, segs=6, rings=4)
    blade = Matrix.Translation((0.55, 0.3, 0.7)) @ Matrix.Rotation(0.5, 4, "Z")
    kit.obox("street_steel", blade, 0.34, 0.075, 0.012)
    kit.obox("street_wood_dark", blade @ Matrix.Translation((0.24, 0, 0.005)), 0.14, 0.035, 0.03)
    # husk heap on the ground (front-right)
    for _ in range(9):
        _blob(kit, rnd.choice(("street_husk", "street_husk_fibre", "street_coco_light")),
              1.05 + rnd.uniform(-0.3, 0.3), -0.7 + rnd.uniform(-0.25, 0.25), 0.06,
              0.1, 0.09, 0.07, segs=6, rings=4, rot=rnd.uniform(0, math.pi))
    _person(kit, 0.15, 0.85, legs="stand", top="#E0B040", bottom="#F4F1E6", hands=(-0.45, 0.9), seed=4)


def dosa_stall(kit):
    """Dosa cart: big flat tawa with a dosa, steel batter bucket, plates, small awning, LPG."""
    _materials(kit)
    kit.box("street_steel", -0.85, -0.42, 0.25, 0.85, 0.42, 0.92)
    kit.box("street_steel", -0.9, -0.47, 0.92, 0.9, 0.47, 0.95)
    for x in (-0.65, 0.65):
        for y in (-0.3, 0.3):
            _wheel(kit, x - 0.03, y, 0.13, 0.13, 0.06, segs=10)
    # burner + big tawa with a dosa
    kit.cyl("street_black_iron", -0.3, 0.0, 0.95, 0.28, 0.1, segs=12)
    kit.cyl("street_black_iron", -0.3, 0.0, 1.05, 0.44, 0.025, segs=20)
    kit.cyl("street_dosa", -0.28, -0.02, 1.075, 0.3, 0.006, segs=18)
    # batter bucket with ladle
    kit.cyl("street_steel", 0.35, 0.12, 0.95, 0.15, 0.26, segs=12, r_top=0.16)
    kit.cyl("street_batter", 0.35, 0.12, 1.19, 0.145, 0.015, segs=12)
    kit.segment("street_steel", (0.35, 0.12, 1.18), (0.2, 0.2, 1.45), 0.02, 0.02)
    # plates: stack + served plate with folded dosa on leaf
    kit.cyl("street_steel", 0.68, 0.2, 0.95, 0.13, 0.06, segs=12)
    kit.cyl("street_steel", 0.55, -0.22, 0.95, 0.15, 0.015, segs=12)
    kit.cyl("street_leaf", 0.55, -0.22, 0.965, 0.12, 0.005, segs=10)
    kit.cyl("street_dosa", 0.43, -0.22, 0.99, 0.045, 0.26, segs=8, axis="X")
    kit.sphere("street_batter", 0.6, -0.14, 0.975, 0.035, segs=6, rings=4, scale=(1, 1, 0.5))
    # awning on four poles
    for x in (-0.95, 0.95):
        kit.cyl("street_black_iron", x, 0.45, 0.95, 0.02, 1.25, segs=6)
        kit.cyl("street_black_iron", x, -0.95, 0.95, 0.02, 0.9, segs=6)
    from kit import parts

    parts.awning(-1.05, 1.05, 0.5, 2.22, depth=1.55, drop=0.35, mat="street_awning")
    # LPG cylinder beside the cart
    kit.cyl("street_lpg", 1.05, 0.1, 0.0, 0.15, 0.55, segs=10)
    kit.cyl("street_lpg", 1.05, 0.1, 0.55, 0.15, 0.08, segs=10, r_top=0.06)
    kit.cyl("street_black_iron", 1.05, 0.1, 0.63, 0.04, 0.07, segs=6)
    kit.segment("street_rubber", (1.05, 0.1, 0.68), (0.85, 0.05, 0.95), 0.02, 0.02)
    _person(kit, -0.2, 0.8, legs="stand", top="#F2F2EE", bottom="#39414A", hands=(-0.5, 1.12), seed=5)
    _person(kit, 0.6, -1.0, rot=170, legs="stand", top=SHIRTS[4], bottom="#2F3A56", hands=(-0.3, 1.0), seed=6)


def flower_seller(kit):
    """Flower seller on a mat: marigold + jasmine baskets, hanging garlands, small umbrella."""
    _materials(kit)
    rnd = random.Random(8)
    kit.box("street_mat", -1.0, -0.8, 0.0, 1.0, 0.8, 0.012)
    baskets = (
        (-0.5, -0.35, 0.34, "street_marigold"),
        (0.25, -0.4, 0.3, "street_marigold_y"),
        (0.72, 0.15, 0.26, "street_jasmine"),
        (-0.62, 0.35, 0.22, "street_rose"),
    )
    for bx, by, r, mat in baskets:
        kit.cyl("street_wicker", bx, by, 0.012, r, 0.07, segs=12, r_top=r + 0.03)
        kit.sphere(mat, bx, by, 0.08, r * 0.95, segs=10, rings=5, scale=(1.0, 1.0, 0.35))
        if mat == "street_jasmine":
            for k in range(4):
                rr = r * (0.8 - k * 0.18)
                kit.cyl("street_jasmine", bx, by, 0.12 + k * 0.012, rr, 0.03, segs=10)
                kit.cyl("street_leaf", bx, by, 0.121 + k * 0.012, rr - 0.03, 0.03, segs=10)
    # garland rack behind: bamboo bar on two stands
    for x in (-0.95, 0.95):
        kit.cyl("street_wicker", x, 0.7, 0.0, 0.025, 1.75, segs=5)
    kit.cyl("street_wicker", -1.0, 0.7, 1.72, 0.025, 2.0, segs=5, axis="X")
    colours = ("street_marigold", "street_marigold_y", "street_jasmine", "street_rose")
    for i in range(7):
        gx = -0.8 + i * 0.27
        length = rnd.uniform(0.7, 1.0)
        seq = [colours[(i + k) % 3] for k in range(3)]
        for side in (-0.05, 0.05):
            top, bottom = (gx + side, 0.7, 1.72), (gx, 0.7, 1.72 - length)
            for k, mat in enumerate(seq):
                a = [t + (b - t) * k / 3 for t, b in zip(top, bottom)]
                b = [t + (b - t) * (k + 1) / 3 for t, b in zip(top, bottom)]
                _pole(kit, mat, a, b, 0.03, segs=5)
        kit.cone("street_rose", Matrix.Translation((gx, 0.7, 1.64 - length)), 0.035, 0.0, 0.16, segs=5)
    # small striped umbrella
    ux, uy = 0.85, 0.45
    kit.cyl("street_black_iron", ux, uy, 0.0, 0.018, 1.95, segs=5)
    bm_tip = Vector((ux, uy, 2.05))
    n = 8
    for k in range(n):
        a0, a1 = k * math.tau / n, (k + 1) * math.tau / n
        p0 = Vector((ux + math.cos(a0) * 0.95, uy + math.sin(a0) * 0.95, 1.72))
        p1 = Vector((ux + math.cos(a1) * 0.95, uy + math.sin(a1) * 0.95, 1.72))
        bm = kit.bm_for("street_umb_red" if k % 2 else "street_umb_yellow")
        m = kit.xf()
        verts = [bm.verts.new(m @ v) for v in (p0, p1, bm_tip)]
        bm.faces.new(verts)
        bm.faces.new(list(reversed([bm.verts.new(m @ v) for v in (p0, p1, bm_tip)])))
    _person(kit, 0.05, 0.3, legs="floor", top=SARIS[1], sari=True, hands=(-0.35, 0.35), seed=7)
    _person(kit, -0.3, -1.2, rot=200, legs="stand", top=SARIS[0], sari=True, seed=8)


# --------------------------------------------------------- road texture ---
def _outline(rnd, r, n=14, jitter=0.18):
    """Irregular closed outline: low-frequency lobes + a little per-vertex noise."""
    p1, p2, p3 = (rnd.uniform(0, math.tau) for _ in range(3))
    out = []
    for k in range(n):
        a = k * math.tau / n
        f = 1 + jitter * (1.3 * math.sin(2 * a + p1) + 0.8 * math.sin(3 * a + p2) + 0.4 * math.sin(5 * a + p3))
        f *= 1 + rnd.uniform(-jitter, jitter) * 0.35
        out.append((math.cos(a) * r * f * 1.25, math.sin(a) * r * f * 0.85))
    return out


def pothole(kit, size=1.0, seed=3):
    """Pothole for a road whose surface is at local z = 0.

    Raised crack decal (z = 5 mm) + a pit mesh: broken asphalt lip around a sunken
    muddy floor with a reflective puddle and rubble. Nothing is coplanar with z = 0.
    """
    _materials(kit)
    rnd = random.Random(seed)
    kit.flat_decal(kit.sign("crack.png", SIGNS), 0, 0, 3.3 * size, 3.3 * size, z=0.005,
                   rot_deg=rnd.uniform(0, 360))
    r = 0.5 * size
    base = _outline(rnd, r, n=18, jitter=0.16)
    crest = [rnd.uniform(0.022, 0.045) for _ in base]
    road = "asphalt" if "asphalt" in kit.MATS else "street_pit_asphalt"

    def ring(k, z, jag=0.0):
        return [(x * (k + rnd.uniform(-jag, jag)), y * (k + rnd.uniform(-jag, jag)), z(i) if callable(z) else z)
                for i, (x, y) in enumerate(base)]

    # lip: feathers up from the road (8 mm) to a broken crest, then a dark wall down to the mud
    _ring(kit, road, [ring(1.3, 0.008, 0.05), ring(1.08, lambda i: crest[i], 0.04)])
    _ring(kit, "street_pit_asphalt", [ring(1.08, lambda i: crest[i]), ring(0.98, lambda i: crest[i] * 0.8, 0.03)])
    _ring(kit, "street_mud", [ring(0.98, lambda i: crest[i] * 0.8), ring(0.86, 0.012, 0.04), ring(0.6, 0.009)])
    kit.polygon("street_mud", [(x * 0.6, y * 0.6) for x, y in base], z=0.009)
    puddle = [(x * 0.62 + r * 0.06, y * 0.58) for x, y in _outline(rnd, r, n=14, jitter=0.1)]
    kit.polygon("street_puddle", puddle, z=0.0125)
    for _ in range(int(9 * size) + 3):
        a = rnd.uniform(0, math.tau)
        d = r * rnd.uniform(0.55, 1.35)
        s = rnd.uniform(0.03, 0.07) * size ** 0.5
        m = (Matrix.Translation((math.cos(a) * d, math.sin(a) * d, 0.02 + s * 0.3))
             @ Matrix.Rotation(rnd.uniform(0, 3), 4, "Z") @ Matrix.Rotation(rnd.uniform(-0.4, 0.4), 4, "X"))
        kit.obox(rnd.choice(("street_rubble", "street_rubble_dark", "street_pit_asphalt")), m, s * 1.6, s, s * 0.6)


def trash_pile(kit, size=1.0, seed=5):
    """Roadside garbage heap: plastic bags, bottles, paper, a torn sack."""
    _materials(kit)
    rnd = random.Random(seed)
    s = size
    kit.flat_decal(kit.sign("litter.png", SIGNS), 0, 0, 2.3 * s, 2.3 * s, z=0.006, rot_deg=rnd.uniform(0, 360))
    _blob(kit, "street_muck", 0, 0, 0.0, 0.62 * s, 0.5 * s, 0.16 * s, segs=10, rings=5)
    # torn sack (split open, spilling paper)
    _blob(kit, "street_sack", -0.3 * s, 0.1 * s, 0.14 * s, 0.34 * s, 0.24 * s, 0.2 * s, segs=8, rings=5, rot=0.4)
    flap = Matrix.Translation((-0.05 * s, -0.02 * s, 0.1 * s)) @ Matrix.Rotation(0.4, 4, "Z") @ Matrix.Rotation(0.6, 4, "Y")
    kit.obox("street_sack", flap, 0.28 * s, 0.22 * s, 0.01)
    bags = ("street_bag_black", "street_bag_black", "street_bag_blue", "street_bag_pink", "street_bag_white",
            "street_bag_green")
    for i in range(8):
        a = rnd.uniform(0, math.tau)
        d = rnd.uniform(0.05, 0.5) * s
        bs = rnd.uniform(0.13, 0.22) * s
        bx, by = math.cos(a) * d + 0.1 * s, math.sin(a) * d
        bz = 0.12 * s * (1 - d / (0.6 * s)) + bs * 0.6
        mat = bags[i % len(bags)]
        _blob(kit, mat, bx, by, bz, bs, bs * 0.85, bs * 0.75, segs=7, rings=5, rot=rnd.uniform(0, 3))
        kit.cone(mat, Matrix.Translation((bx, by, bz + bs * 0.75)), bs * 0.25, 0.01, bs * 0.4, segs=5)
    for _ in range(6):
        a = rnd.uniform(0, math.tau)
        d = rnd.uniform(0.3, 0.85) * s
        mat = rnd.choice(("street_pet", "street_pet", "street_pet_green"))
        with kit.at(math.cos(a) * d, math.sin(a) * d, rnd.uniform(0, 360), z=0.045):
            kit.cyl(mat, -0.11, 0, 0, 0.04, 0.2, segs=6, axis="X")
            kit.cyl(mat, 0.09, 0, 0, 0.04, 0.05, segs=6, axis="X", r_top=0.014)
            kit.cyl("street_cap", 0.14, 0, 0, 0.015, 0.02, segs=5, axis="X")
    for _ in range(7):
        a = rnd.uniform(0, math.tau)
        d = rnd.uniform(0.2, 0.9) * s
        if rnd.random() < 0.5:
            kit.sphere("street_paper", math.cos(a) * d, math.sin(a) * d, 0.05, 0.05, segs=5, rings=4)
        else:
            m = (Matrix.Translation((math.cos(a) * d, math.sin(a) * d, 0.03)) @ Matrix.Rotation(rnd.uniform(0, 3), 4, "Z")
                 @ Matrix.Rotation(rnd.uniform(-0.3, 0.3), 4, "X"))
            kit.obox(rnd.choice(("street_paper", "street_card")), m, rnd.uniform(0.15, 0.3), rnd.uniform(0.12, 0.25), 0.008)


def lake_trash(kit, length=10.0, seed=9):
    """Floating debris strip along local x at a lake edge (water surface at z = 0)."""
    _materials(kit)
    rnd = random.Random(seed)
    half = length / 2
    n = max(4, int(length * 1.5))
    # scum band hugging the shore (+y side), wavy lake-side edge
    xs = [-half + length * k / n for k in range(n + 1)]
    lake_edge = [(x, -0.45 - 0.35 * math.sin(x * 1.3 + seed) - rnd.uniform(0, 0.2)) for x in xs]
    band = [*lake_edge, (half, 0.4), (-half, 0.4)]
    kit.polygon("street_scum", band, z=0.004)
    for x in xs[1:-1:3]:
        kit.flat_decal(kit.sign("litter.png", SIGNS), x, 0.0, 1.4, 1.1, z=0.008, rot_deg=rnd.uniform(0, 360))
    for _ in range(int(length * 3.5)):
        x = rnd.uniform(-half, half)
        y = rnd.uniform(-0.8, 0.35)
        kind = rnd.random()
        rot = rnd.uniform(0, 360)
        with kit.at(x, y, rot):
            if kind < 0.3:
                kit.cyl(rnd.choice(("street_pet", "street_pet_green")), -0.1, 0, 0.02, 0.04, 0.2, segs=6, axis="X")
                kit.cyl("street_cap", 0.1, 0, 0.02, 0.015, 0.03, segs=5, axis="X")
            elif kind < 0.55:
                _blob(kit, rnd.choice(("street_bag_white", "street_bag_blue", "street_bag_pink", "street_bag_black")),
                      0, 0, 0.0, rnd.uniform(0.12, 0.25), rnd.uniform(0.1, 0.2), 0.035, segs=6, rings=4)
            elif kind < 0.75:
                for _k in range(3):
                    _blob(kit, "street_foam", rnd.uniform(-0.2, 0.2), rnd.uniform(-0.12, 0.12), 0.0,
                          rnd.uniform(0.08, 0.18), rnd.uniform(0.07, 0.14), 0.05, segs=8, rings=4, rot=rnd.uniform(0, 3))
            elif kind < 0.88:
                kit.box("street_thermocol", -0.12, -0.08, -0.01, 0.12, 0.08, 0.035)
            elif kind < 0.95:
                kit.box("street_slipper", -0.13, -0.05, 0.0, 0.13, 0.05, 0.02)
            else:
                _blob(kit, "street_husk", 0, 0, 0.0, 0.1, 0.09, 0.05, segs=6, rings=4)


# -------------------------------------------------------------- vehicles ---
def auto_rickshaw(kit, body="green"):
    """Bengaluru auto (Bajaj RE style): green body, yellow canopy, black trim. Nose toward −y."""
    _materials(kit)
    paint = _paint(kit, "auto", body)
    yellow, black = "street_auto_yellow", "street_auto_black"
    # chassis, rear passenger tub, engine hump
    kit.box(black, -0.55, -0.95, 0.24, 0.55, 1.25, 0.3)
    _prism_x(kit, paint, [(-0.05, 0.3), (1.3, 0.3), (1.34, 0.72), (1.2, 0.84), (-0.05, 0.84)], -0.66, 0.66)
    kit.box(black, -0.66, -0.05, 0.84, 0.66, 1.2, 0.88)
    # front cowl tapering to the nose, dashboard panel, mudguard
    _prism_x(kit, paint, [(-1.3, 0.34), (-0.8, 0.3), (-0.8, 1.02), (-1.02, 1.0), (-1.28, 0.62)], -0.36, 0.36)
    kit.box(paint, -0.62, -0.84, 0.3, 0.62, -0.76, 1.02)
    kit.box(paint, -0.62, -0.8, 0.3, -0.36, -0.05, 0.42)
    kit.box(paint, 0.36, -0.8, 0.3, 0.62, -0.05, 0.42)
    kit.box(black, -0.12, -1.27, 0.28, 0.12, -0.95, 0.34)
    # headlamp, indicators, handlebar, meter
    kit.cone("street_chrome", Matrix.Translation((0, -1.25, 0.8)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.1, 0.1, 0.06, segs=10)
    kit.cone("street_headlamp", Matrix.Translation((0, -1.285, 0.8)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.08, 0.08, 0.02, segs=10)
    for sx in (-1, 1):
        kit.box("street_indicator", sx * 0.3 - 0.04, -1.1, 0.95, sx * 0.3 + 0.04, -1.04, 0.99)
    kit.segment(black, (-0.4, -0.72, 1.05), (0.4, -0.72, 1.05), 0.04, 0.04)
    kit.box("street_seat", 0.35, -0.78, 1.02, 0.55, -0.74, 1.14)
    # windscreen + pillars
    screen = Matrix.Translation((0, -0.86, 1.3)) @ Matrix.Rotation(math.radians(-12), 4, "X")
    kit.obox("street_car_glass", screen, 1.14, 0.02, 0.56)
    for sx in (-1, 1):
        kit.segment(black, (sx * 0.6, -0.8, 1.0), (sx * 0.6, -0.92, 1.62), 0.04, 0.04)
        kit.segment(black, (sx * 0.62, 0.55, 0.84), (sx * 0.62, 0.55, 1.7), 0.04, 0.04)
    # yellow canopy: roof arc down to the rear panel, closed rear quarters
    arc = [(-0.95, 1.62), (-0.7, 1.74), (0.3, 1.77), (0.9, 1.71), (1.2, 1.56), (1.34, 1.3), (1.36, 0.84)]
    for a, b in zip(arc, arc[1:]):
        kit.segment(yellow, (0, a[0], a[1]), (0, b[0], b[1]), 1.36, 0.05)
    quarter = [(0.55, 0.84), (1.36, 0.84), (1.34, 1.3), (1.2, 1.56), (0.9, 1.71), (0.55, 1.74)]
    for sx in (-1, 1):
        _prism_x(kit, yellow, quarter, sx * 0.68 - 0.015, sx * 0.68 + 0.015)
        kit.segment(black, (sx * 0.69, -0.95, 1.6), (sx * 0.69, 1.3, 1.6), 0.02, 0.05)
    kit.box("street_car_glass", -0.35, 1.365, 1.3, 0.35, 1.38, 1.55)
    # seats
    kit.box("street_seat", -0.35, -0.55, 0.78, 0.35, -0.3, 0.9)
    kit.box("street_seat", -0.6, 0.55, 0.84, 0.6, 1.05, 0.95)
    kit.box("street_seat", -0.6, 1.05, 0.95, 0.6, 1.15, 1.35)
    # tail lamps + yellow commercial plate
    for sx in (-1, 1):
        kit.box("street_taillamp", sx * 0.52 - 0.06, 1.33, 0.5, sx * 0.52 + 0.06, 1.37, 0.6)
    kit.box("street_plate_yellow", -0.18, 1.34, 0.38, 0.18, 1.365, 0.5)
    # three wheels
    _wheel(kit, -0.05, -1.05, 0.21, 0.21, 0.1, segs=12)
    for sx in (-1, 1):
        _wheel(kit, sx * 0.6 - 0.06, 0.85, 0.21, 0.21, 0.12, segs=12)
    kit.box(paint, -0.14, -1.2, 0.4, 0.14, -0.9, 0.44)


def _two_wheeler_rider(kit, seat_y, seat_z, bar_y, bar_z, helmet, seed):
    _person(kit, 0.0, seat_y, legs="ride", seat=seat_z, top=SHIRTS[seed % len(SHIRTS)], bottom="#2E3440",
            hands=(bar_y - seat_y, bar_z), helmet=helmet, seed=seed)


def scooter(kit, paint="red", rider=True):
    """Activa-style scooter, optional helmeted rider. Nose toward −y."""
    _materials(kit)
    p = _paint(kit, "scooter", paint)
    _wheel(kit, -0.045, -0.62, 0.24, 0.24, 0.09, segs=12)
    _wheel(kit, -0.05, 0.6, 0.24, 0.24, 0.1, segs=12)
    # front apron + leg shield, floorboard, rear body, seat
    _prism_x(kit, p, [(-0.8, 0.42), (-0.62, 0.36), (-0.48, 0.42), (-0.44, 1.0), (-0.58, 1.08), (-0.78, 0.7)], -0.2, 0.2)
    kit.box("street_seat", -0.16, -0.46, 0.26, 0.16, 0.06, 0.33)
    _prism_x(kit, p, [(0.02, 0.3), (0.8, 0.44), (0.86, 0.62), (0.72, 0.78), (0.02, 0.74)], -0.19, 0.19)
    kit.box("street_seat", -0.16, 0.0, 0.74, 0.16, 0.72, 0.82)
    kit.box("street_taillamp", -0.1, 0.83, 0.6, 0.1, 0.87, 0.66)
    kit.segment("street_black_iron", (0, -0.62, 0.24), (0, -0.6, 0.95), 0.05, 0.05)
    kit.box(p, -0.1, -0.72, 0.36, 0.1, -0.5, 0.42)
    # handlebar with headlamp cowl and mirrors
    kit.segment("street_auto_black", (-0.36, -0.58, 1.05), (0.36, -0.58, 1.05), 0.035, 0.035)
    kit.box(p, -0.14, -0.66, 0.96, 0.14, -0.5, 1.1)
    kit.box("street_headlamp", -0.08, -0.675, 1.0, 0.08, -0.66, 1.07)
    for sx in (-1, 1):
        kit.segment("street_black_iron", (sx * 0.25, -0.58, 1.05), (sx * 0.3, -0.55, 1.28), 0.015, 0.015)
        kit.box("street_black_iron", sx * 0.3 - 0.05, -0.57, 1.26, sx * 0.3 + 0.05, -0.54, 1.32)
    kit.box("street_plate_white", -0.1, 0.86, 0.46, 0.1, 0.875, 0.56)
    if rider:
        _two_wheeler_rider(kit, 0.32, 0.82, -0.58, 1.05, "#1D1D1D", seed=11)


def bike(kit, paint="black", rider=True):
    """Commuter motorcycle (Splendor style), optional helmeted rider. Nose toward −y."""
    _materials(kit)
    p = _paint(kit, "bike", paint)
    _wheel(kit, -0.045, -0.68, 0.31, 0.31, 0.09, segs=14, hub=0.3)
    _wheel(kit, -0.05, 0.66, 0.31, 0.31, 0.1, segs=14, hub=0.3)
    # engine block, frame, tank, side panel, seat, exhaust
    kit.box("street_hub", -0.13, -0.28, 0.24, 0.13, 0.12, 0.58)
    kit.segment("street_black_iron", (0, -0.48, 1.0), (0, 0.1, 0.6), 0.06, 0.06)
    kit.segment("street_black_iron", (0, 0.05, 0.6), (0, 0.66, 0.31), 0.05, 0.05)
    tank = Matrix.Translation((0, -0.22, 0.86)) @ Matrix.Rotation(math.radians(8), 4, "X")
    kit.obox(p, tank, 0.3, 0.46, 0.2)
    kit.box(p, -0.14, 0.05, 0.55, 0.14, 0.3, 0.8)
    kit.box("street_seat", -0.14, 0.0, 0.8, 0.14, 0.72, 0.88)
    kit.cyl("street_chrome", 0.17, -0.05, 0.3, 0.045, 0.85, segs=8, axis="Y", r_top=0.05)
    kit.box(p, -0.08, 0.6, 0.62, 0.08, 0.95, 0.66)  # rear mudguard
    kit.box("street_taillamp", -0.08, 0.9, 0.66, 0.08, 0.95, 0.72)
    kit.box("street_plate_white", -0.1, 0.94, 0.52, 0.1, 0.955, 0.62)
    # fork, front mudguard, handlebar, round headlamp, mirrors
    for sx in (-0.07, 0.07):
        kit.segment("street_chrome", (sx, -0.68, 0.31), (sx, -0.55, 1.0), 0.035, 0.035)
    kit.box(p, -0.07, -0.85, 0.58, 0.07, -0.55, 0.62)
    kit.segment("street_auto_black", (-0.38, -0.5, 1.08), (0.38, -0.5, 1.08), 0.03, 0.03)
    kit.cone("street_chrome", Matrix.Translation((0, -0.63, 0.98)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.09, 0.08, 0.1, segs=10)
    kit.cone("street_headlamp", Matrix.Translation((0, -0.685, 0.98)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.075, 0.075, 0.02, segs=10)
    for sx in (-1, 1):
        kit.segment("street_black_iron", (sx * 0.26, -0.5, 1.08), (sx * 0.3, -0.47, 1.3), 0.015, 0.015)
        kit.box("street_black_iron", sx * 0.3 - 0.05, -0.49, 1.28, sx * 0.3 + 0.05, -0.46, 1.34)
    if rider:
        _two_wheeler_rider(kit, 0.3, 0.87, -0.5, 1.08, "#B3261E", seed=12)


CAR_SHAPES = {
    # (length, width, lower side profile (y, z), glasshouse profile, roof y-range, wheel y)
    "sedan": (4.4, 1.72,
              [(-2.2, 0.3), (2.2, 0.3), (2.22, 0.62), (2.12, 0.86), (1.3, 0.92), (-0.95, 0.92), (-2.08, 0.78), (-2.24, 0.55)],
              [(-0.95, 0.92), (1.3, 0.92), (0.85, 1.4), (-0.3, 1.44)], (-0.3, 0.85), 1.37),
    "hatch": (3.8, 1.66,
              [(-1.9, 0.3), (1.9, 0.3), (1.93, 0.62), (1.9, 0.92), (-0.85, 0.94), (-1.8, 0.78), (-1.95, 0.55)],
              [(-0.85, 0.94), (1.9, 0.92), (1.78, 1.46), (-0.2, 1.5)], (-0.2, 1.78), 1.25),
}


def car(kit, paint="white", body="sedan"):
    """Indian city car, `body` sedan (Dzire-like) or hatch (Swift-like). Nose toward −y."""
    _materials(kit)
    p = _paint(kit, "car", paint)
    length, width, lower, glass, (r0, r1), wy = CAR_SHAPES[body]
    hw = width / 2
    _prism_x(kit, p, lower, -hw, hw)
    _prism_x(kit, "street_car_glass", glass, -hw + 0.08, hw - 0.08)
    roof_z = max(z for _, z in glass)
    kit.box(p, -hw + 0.1, r0, roof_z - 0.02, hw - 0.1, r1, roof_z + 0.035)
    a0, a1 = glass[0], glass[3]
    c0, c1 = glass[1], glass[2]
    for sx in (-1, 1):
        x = sx * (hw - 0.09)
        kit.segment(p, (x, a0[0], a0[1]), (x, a1[0], a1[1]), 0.07, 0.07)
        kit.segment(p, (x, c0[0], c0[1]), (x, c1[0], c1[1]), 0.09, 0.09)
        kit.segment(p, (x, 0.25, 0.92), (x, 0.25, roof_z), 0.08, 0.06)
        kit.box(p, sx * hw - 0.02 + sx * 0.08, a0[0] + 0.12, 0.98, sx * hw + 0.02 + sx * 0.08, a0[0] + 0.28, 1.08)
        _wheel(kit, sx * (hw - 0.11) - 0.1, -wy, 0.31, 0.31, 0.2, segs=14, hub=0.55)
        _wheel(kit, sx * (hw - 0.11) - 0.1, wy, 0.31, 0.31, 0.2, segs=14, hub=0.55)
        # head + tail lamps
        fy = lower[-1][0]
        kit.box("street_headlamp", sx * 0.55 - 0.18, fy - 0.01, 0.62, sx * 0.55 + 0.18, fy + 0.05, 0.72)
        ry = lower[1][0]
        kit.box("street_taillamp", sx * 0.6 - 0.14, ry, 0.66, sx * 0.6 + 0.14, ry + 0.04, 0.8)
    fy = lower[-1][0]
    ry = lower[1][0]
    kit.box("street_auto_black", -0.4, fy - 0.02, 0.45, 0.4, fy + 0.05, 0.6)
    kit.box("street_auto_black", -hw, fy + 0.02, 0.3, hw, fy + 0.12, 0.42)
    kit.box("street_auto_black", -hw, ry - 0.1, 0.3, hw, ry + 0.03, 0.42)
    kit.box("street_plate_white", -0.25, fy - 0.03, 0.44, 0.25, fy - 0.01, 0.55)
    kit.box("street_plate_white", -0.25, ry + 0.03, 0.46, 0.25, ry + 0.05, 0.57)


def bmtc_bus(kit):
    """BMTC ordinary city bus, classic red/cream livery; doors on the kerb (+x) side. Nose toward −y."""
    _materials(kit)
    red, cream = "street_bmtc_red", "street_bmtc_cream"
    half_w, y0, y1 = 1.275, -5.5, 5.5
    fa, ra = -3.25, 2.6  # axles
    arch = lambda c: [(c - 0.66, 0.42), (c - 0.6, 0.86), (c - 0.35, 1.08), (c + 0.35, 1.08), (c + 0.6, 0.86), (c + 0.66, 0.42)]  # noqa: E731
    lower = [(y0, 0.42), *arch(fa), *arch(ra), (y1, 0.42), (y1, 1.3), (y0, 1.3)]
    _prism_x(kit, red, lower, -half_w, half_w)
    kit.box("street_auto_black", -half_w + 0.02, y0 + 0.05, 0.36, half_w - 0.02, y1 - 0.05, 0.42)
    # cream sill stripe, window band, pillars, cream roof band + roof
    kit.box(cream, -half_w - 0.005, y0, 1.18, half_w + 0.005, y1, 1.3)
    kit.box("street_bus_glass", -half_w + 0.03, y0 + 0.1, 1.3, half_w - 0.03, y1 - 0.1, 2.32)
    n_bays = 9
    for i in range(n_bays + 1):
        py = y0 + 0.35 + i * (y1 - y0 - 0.7) / n_bays
        for sx in (-1, 1):
            kit.box(red, sx * half_w - 0.03, py - 0.07, 1.3, sx * half_w + 0.01 * sx, py + 0.07, 2.32)
    for sx in (-1, 1):
        kit.box(red, sx * half_w - 0.03, y0, 1.3, sx * half_w + 0.005 * sx, y0 + 0.35, 2.32)
        kit.box(red, sx * half_w - 0.03, y1 - 0.35, 1.3, sx * half_w + 0.005 * sx, y1, 2.32)
    kit.box(red, -half_w, y0, 1.72, half_w, y1, 1.78)  # window mid-rail
    kit.box(cream, -half_w, y0, 2.32, half_w, y1, 2.86)
    kit.box(red, -half_w - 0.004, y0, 2.62, half_w + 0.004, y1, 2.68)
    _prism_x(kit, cream, [(y0 + 0.05, 2.86), (y1 - 0.05, 2.86), (y1 - 0.25, 3.02), (y0 + 0.25, 3.02)], -half_w + 0.12, half_w - 0.12)
    kit.box("street_hub", -0.5, -1.0, 3.0, 0.5, 0.0, 3.1)  # roof hatch
    # doors on the kerb (+x) side
    for d0, d1 in ((-2.45, -1.4), (1.0, 1.95)):
        kit.box("street_bus_door", half_w - 0.02, d0, 0.45, half_w + 0.02, d1, 2.28)
        kit.box("street_auto_black", half_w + 0.005, (d0 + d1) / 2 - 0.015, 0.45, half_w + 0.025, (d0 + d1) / 2 + 0.015, 2.28)
    # livery decals: official BMTC seal + ಬೆಂಮಸಾ BMTC (Kannada shaped in Chrome)
    side = kit.sign("bmtc_side.png", SIGNS)
    kit.decal(side, (-half_w - 0.012, 1.55, 0.52), (-half_w - 0.012, -1.95, 0.52), 0.62)
    kit.decal(side, (half_w + 0.03, -1.25, 0.55), (half_w + 0.03, 0.85, 0.55), 0.37)
    # front: windscreen, LED destination board, lamps, grille, bumper, plate, mirrors
    kit.box("street_bus_glass", -half_w + 0.08, y0 - 0.02, 1.2, half_w - 0.08, y0 + 0.05, 2.42)
    kit.box("street_auto_black", -0.02, y0 - 0.03, 1.2, 0.02, y0, 2.42)
    kit.decal(kit.sign("bmtc_dest.png", SIGNS), (-1.1, y0 - 0.025, 2.47), (1.1, y0 - 0.025, 2.47), 0.3, emission=1.2)
    kit.box("street_auto_black", -half_w, y0 - 0.12, 0.35, half_w, y0 + 0.05, 0.58)
    kit.box("street_auto_black", -0.6, y0 - 0.02, 0.7, 0.6, y0, 1.0)
    for sx in (-1, 1):
        for k in (0, 1):
            cx = sx * (0.95 - k * 0.22)
            kit.box("street_headlamp", cx - 0.09, y0 - 0.03, 0.78, cx + 0.09, y0, 0.92)
        kit.segment("street_auto_black", (sx * half_w, y0 + 0.2, 2.2), (sx * (half_w + 0.3), y0 - 0.15, 2.25), 0.04, 0.04)
        kit.box("street_auto_black", sx * (half_w + 0.3) - 0.06, y0 - 0.2, 1.85, sx * (half_w + 0.3) + 0.06, y0 - 0.1, 2.25)
        kit.box("street_taillamp", sx * 1.05 - 0.1, y1, 0.7, sx * 1.05 + 0.1, y1 + 0.03, 1.05)
    kit.box("street_plate_yellow", -0.3, y0 - 0.13, 0.4, 0.3, y0 - 0.11, 0.54)
    # rear: window, route board, engine grille, plate
    kit.box("street_bus_glass", -1.0, y1 - 0.02, 1.45, 1.0, y1 + 0.02, 2.2)
    kit.decal(kit.sign("bmtc_dest.png", SIGNS), (0.9, y1 + 0.025, 2.4), (-0.9, y1 + 0.025, 2.4), 0.25, emission=1.2)
    kit.box("street_auto_black", -0.9, y1, 0.55, 0.9, y1 + 0.02, 1.0)
    kit.box("street_plate_yellow", -0.3, y1 + 0.02, 0.4, 0.3, y1 + 0.04, 0.54)
    # wheels (dual rear)
    for sx in (-1, 1):
        _wheel(kit, sx * 1.02 - 0.15, fa, 0.5, 0.5, 0.3, segs=16, hub=0.5)
        _wheel(kit, sx * 0.98 - 0.22, ra, 0.5, 0.5, 0.44, segs=16, hub=0.5)
    # a few passengers visible through the glass
    rnd = random.Random(14)
    for i in range(7):
        py = -4.2 + i * 1.3
        sx = rnd.choice((-0.8, 0.8))
        _blob(kit, _cloth(kit, rnd.choice(SHIRTS + SARIS)), sx, py, 1.3, 0.2, 0.16, 0.28, segs=6, rings=4)
        kit.sphere("street_hair", sx, py, 1.72, 0.11, segs=6, rings=4)


# ----------------------------------------------------------- pink trees ---
def _pink_leaves_material(leaves):
    """Copy of the jacaranda leaves material with its diffuse recoloured to Tabebuia pink."""
    import numpy as np

    name = "street_tabebuia_leaves"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = leaves.copy()
    mat.name = name
    for node in mat.node_tree.nodes:
        img = getattr(node, "image", None)
        if node.bl_idname != "ShaderNodeTexImage" or img is None or "diff" not in img.name:
            continue
        pink = img.copy()
        pink.name = "street_tabebuia_diff"
        w, h = pink.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)
        rgb = px[..., :3]
        lum = rgb @ np.array([0.3, 0.59, 0.11], dtype=np.float32)
        lum = np.clip(lum / max(float(np.percentile(lum[lum > 0.05], 70)), 1e-3), 0, 1.3)[..., None]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        wave = 0.5 + 0.5 * np.sin(xx * 0.045 + np.sin(yy * 0.031) * 2.2) * np.cos(yy * 0.052 - xx * 0.013)
        rose = np.array([0.99, 0.68, 0.83], dtype=np.float32)
        magenta = np.array([0.93, 0.46, 0.7], dtype=np.float32)
        blossom = (rose * wave[..., None] + magenta * (1 - wave[..., None])) * (0.35 + 0.75 * lum)
        keep_green = (wave > 0.86)[..., None]  # a few leafy sprigs survive the bloom
        px[..., :3] = np.where(keep_green, rgb, np.clip(blossom, 0, 1))
        pink.pixels.foreach_set(px.ravel())
        pink.filepath_raw = str(bpy.app.tempdir) + "/street_tabebuia_diff.png"
        pink.file_format = "PNG"
        pink.save()
        pink.pack()
        node.image = pink
        # Drive colour + alpha straight from the texture: the web LOD drops the
        # vertex-colour attribute the Poly Haven graph multiplies alpha by.
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        links = mat.node_tree.links
        for socket in ("Base Color", "Alpha"):
            for link in list(bsdf.inputs[socket].links):
                links.remove(link)
        links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
    return mat


def _register_pink_tree(kit):
    if "pink_tree" in kit.VARIANTS:
        return
    for src in kit.load_asset("jacaranda_tree"):  # WEB-aware LOD
        obj = src.copy()
        obj.data = src.data.copy()
        obj.name = "pink_tree_src"
        for i, mat in enumerate(obj.data.materials):
            if mat and "leaves" in mat.name:
                obj.data.materials[i] = _pink_leaves_material(mat)
        obj["size"] = src["size"]
        kit.register_variant("pink_tree", obj)


def pink_tree(kit, height=8.0, blossom=True):
    """Pink trumpet tree (Tabebuia rosea): pink-tinted Poly Haven jacaranda + fallen blossom.

    First call registers the "pink_tree" variant, so `kit.place("pink_tree", ...)` works afterwards.
    """
    _materials(kit)
    _register_pink_tree(kit)
    kit.place("pink_tree", 0, 0, 0.0, height=height)
    if blossom:
        kit.flat_decal(kit.sign("petals.png", SIGNS), 0, 0, height * 1.15, height * 1.15, z=0.007,
                       rot_deg=kit.rng.uniform(0, 360))


# ------------------------------------------------------------- registry ---
KINDS = {
    "tea_stall": (tea_stall, (3.2, 3.4)),
    "coconut_cart": (coconut_cart, (3.0, 2.4)),
    "dosa_stall": (dosa_stall, (2.6, 2.6)),
    "flower_seller": (flower_seller, (2.6, 2.8)),
    "pothole": (pothole, (2.4, 2.4)),
    "trash_pile": (trash_pile, (2.2, 2.2)),
    "auto_rickshaw": (auto_rickshaw, (1.4, 2.7)),
    "scooter": (scooter, (0.8, 1.8)),
    "bike": (bike, (0.8, 2.0)),
    "car": (car, (1.8, 4.5)),
    "bmtc_bus": (bmtc_bus, (2.6, 11.2)),
}


def _road_patch(kit, x0, y0, x1, y1):
    kit.box("street_road", x0, y0, 0.0, x1, y1, 0.03)


def build(kit, variant="showcase"):
    """Preview layouts: showcase (everything), vendors, vehicles, road, trees."""
    _materials(kit)
    variant = variant or "showcase"
    z = 0.03
    show = variant == "showcase"
    if variant in ("showcase", "vendors"):
        ox, oy = (-10.0, -8.0) if show else (0.0, 0.0)
        for i, name in enumerate(("tea_stall", "coconut_cart", "dosa_stall", "flower_seller")):
            with kit.at(ox + (i % 2) * 4.2 - 2.1, oy + (i // 2) * 4.0 - 2.0):
                KINDS[name][0](kit)
    if variant in ("showcase", "vehicles"):
        ox, oy = (5.0, -8.0) if show else (0.0, 0.0)
        _road_patch(kit, ox - 7.5, oy - 5.0, ox + 7.5, oy + 5.0)
        with kit.at(ox, oy + 3.0, 90, z=z):
            bmtc_bus(kit)
        row = (
            (-6.0, lambda: auto_rickshaw(kit)),
            (-4.2, lambda: scooter(kit, paint="red")),
            (-3.0, lambda: bike(kit, paint="black")),
            (-1.2, lambda: car(kit, paint="white", body="sedan")),
            (1.1, lambda: car(kit, paint="red", body="hatch")),
            (3.0, lambda: auto_rickshaw(kit, body="ev_blue")),
            (4.4, lambda: scooter(kit, paint="blue", rider=False)),
            (5.6, lambda: bike(kit, paint="red", rider=False)),
        )
        for x, fn in row:
            with kit.at(ox + x, oy - 1.8, z=z):
                fn()
    if variant in ("showcase", "road"):
        ox, oy = (-10.0, 7.0) if show else (0.0, 0.0)
        _road_patch(kit, ox - 5.0, oy - 4.5, ox + 5.0, oy + 0.5)
        with kit.at(ox - 3.0, oy - 2.0, z=z):
            pothole(kit, size=1.0)
        with kit.at(ox + 0.4, oy - 2.2, z=z):
            pothole(kit, size=1.6, seed=8)
        with kit.at(ox + 3.4, oy - 2.0, z=z):
            trash_pile(kit, size=1.0)
        kit.box("street_lake", ox - 5.0, oy + 0.5, 0.0, ox + 5.0, oy + 4.5, 0.02)
        kit.box("earth", ox - 5.0, oy + 4.5, 0.0, ox + 5.0, oy + 5.5, 0.12)
        with kit.at(ox, oy + 3.6, z=0.02):
            lake_trash(kit, length=9.0)
    if variant in ("showcase", "trees"):
        ox, oy = (6.0, 8.0) if show else (0.0, 0.0)
        for i, h in enumerate((8.0, 6.5)):
            with kit.at(ox - 4.0 + i * 8.0, oy):
                pink_tree(kit, height=h)
