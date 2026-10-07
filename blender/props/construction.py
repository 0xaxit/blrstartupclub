"""Construction props: a messy half-built RCC house and a Namma Metro pier site.

Authored in local metres at the origin, ground z = 0, front (street) toward −y.
The work-zone board uses the official Namma Metro logo (Wikimedia Commons
"Namma Metro Logo.png", public domain, BMRCL) rendered in blender/signs/street/.
"""

import math
import random

import bpy
from mathutils import Matrix, Vector

from kit import parts

SIGNS = "street"
FOOTPRINT = (40.0, 26.0)  # showcase

FLOOR_H = 3.1
SLAB_T = 0.15


# ------------------------------------------------------------ materials ---
def _img_tiled(kit, name, png, tile, rough=0.5):
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(kit.sign(png, SIGNS)), check_existing=True)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    kit.MATS[name] = mat
    kit.TILE[name] = tile
    return mat


def _materials(kit):
    t, f = kit.textured, kit.flat
    t("constr_concrete", "brushed_concrete", 2.5, tint="#E2DFD8", normal_strength=0.8, bevel=False)
    t("constr_concrete_fresh", "brushed_concrete", 2.5, tint="#C4C0B7", normal_strength=0.8, bevel=False)
    t("constr_brick", "red_brick_03", 1.4, tint="#E09070", normal_strength=1.2, bevel=False)
    t("constr_brick_stack", "red_bricks_04", 0.7, tint="#E09070", normal_strength=1.0, bevel=False)
    t("constr_sand", "coast_sand_01", 1.5, tint="#E2C9A0", normal_strength=1.0, bevel=False)
    t("constr_gravel", "gravel_floor", 1.2, tint="#B8B4AE", normal_strength=1.4, bevel=False)
    t("constr_tin", "corrugated_iron_02", 1.6, tint="#B9BEC0", normal_strength=1.4, bevel=False)
    t("constr_tin_rust", "rusty_corrugated_iron", 1.6, normal_strength=1.4, bevel=False)
    t("constr_plywood", "plywood", 1.2, tint="#C9A77A", normal_strength=0.6, bevel=False)
    t("constr_dirt", "dry_ground_01", 3.0, tint="#B89A7A", normal_strength=1.0, bevel=False)
    t("constr_mud", "brown_mud_02", 2.0, normal_strength=1.0, bevel=False)
    f("constr_rebar", "#6E3B22", rough=0.55, metal=0.7)
    f("constr_bamboo", "#B8985A", rough=0.65)
    f("constr_bamboo_old", "#8C7447", rough=0.75)
    f("constr_lash", "#3C2E22", rough=0.9)
    f("constr_tarp_blue", "#1D5FB6", rough=0.5)
    f("constr_tarp_green", "#2F8A48", rough=0.5)
    f("constr_net", "#3F8A50", rough=0.8, alpha=0.4)
    f("constr_mixer_orange", "#E0661A", rough=0.45, coat=0.3)
    f("constr_mixer_drum", "#E8A417", rough=0.45, coat=0.3)
    f("constr_black", "#191919", rough=0.6)
    f("constr_rubber", "#141414", rough=0.85)
    f("constr_steel", "#8E979C", rough=0.35, metal=0.9)
    f("constr_form_steel", "#5E6C74", rough=0.5, metal=0.7)
    f("constr_crane_yellow", "#F2B705", rough=0.4, coat=0.4)
    f("constr_cable", "#202020", rough=0.5, metal=0.5)
    f("constr_glass", "#23333C", rough=0.05, coat=0.8)
    f("constr_water_drum", "#2466B0", rough=0.45)
    f("constr_cone", "#F05A16", rough=0.45)
    f("constr_white", "#F2F2EE", rough=0.45)
    f("constr_cement_grey", "#9A9892", rough=0.9)
    f("constr_post", "#5A4A3A", rough=0.8)
    f("constr_green_panel", "#2F8A48", rough=0.5)
    _img_tiled(kit, "constr_hazard", "hazard.png", 1.0)


# ------------------------------------------------------------- helpers ---
def _pole(kit, mat, a, b, r, segs=5):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    kit.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r, d.length, segs=segs)


def _heap(kit, mat, x, y, r, h, segs=10, seed=0):
    """Irregular conical heap (sand, gravel)."""
    rnd = random.Random(seed)
    bm = kit.bm_for(mat)
    m = kit.xf()
    base = [bm.verts.new(m @ Vector((x + math.cos(a) * r * rnd.uniform(0.85, 1.1),
                                     y + math.sin(a) * r * rnd.uniform(0.8, 1.1), 0.0)))
            for a in (k * math.tau / segs for k in range(segs))]
    mid = [bm.verts.new(m @ Vector((x + math.cos(a) * r * 0.55 * rnd.uniform(0.85, 1.1),
                                    y + math.sin(a) * r * 0.55 * rnd.uniform(0.85, 1.1), h * rnd.uniform(0.55, 0.7))))
           for a in (k * math.tau / segs + 0.2 for k in range(segs))]
    tip = bm.verts.new(m @ Vector((x + rnd.uniform(-0.1, 0.1) * r, y + rnd.uniform(-0.1, 0.1) * r, h)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((base[i], base[j], mid[j], mid[i]))
        bm.faces.new((mid[i], mid[j], tip))


def _wheel(kit, x, y, z, r, w, segs=12, axis="X"):
    rot = Matrix.Rotation(math.pi / 2, 4, "Y" if axis == "X" else "X")
    kit.cone("constr_rubber", Matrix.Translation((x, y, z)) @ rot, r, r, w, segs=segs)
    kit.cone("constr_steel", Matrix.Translation((x, y, z)) @ rot, r * 0.5, r * 0.5, w + 0.01, segs=max(6, segs // 2))


def _person(kit, x, y, rot=0.0, shirt="#E0661A", helmet="#F2C200", seed=0):
    """Low-poly site worker facing −y (hard hat, work shirt)."""
    skin = kit.flat(f"constr_skin_{seed % 3}", ("#7A4B30", "#8A5638", "#6B4229")[seed % 3], rough=0.6).name
    sh = kit.flat(f"constr_cloth_{shirt.lstrip('#').lower()}", shirt, rough=0.8).name
    trousers = kit.flat("constr_cloth_trousers", "#3B3F46", rough=0.8).name
    hat = kit.flat(f"constr_cloth_{helmet.lstrip('#').lower()}", helmet, rough=0.4).name
    with kit.at(x, y, rot):
        for sx in (-0.08, 0.08):
            kit.cyl(trousers, sx, 0, 0.04, 0.07, 0.8, segs=6, r_top=0.08)
        kit.cyl(sh, 0, 0, 0.84, 0.17, 0.56, segs=8, r_top=0.15)
        kit.sphere(skin, 0, 0, 1.56, 0.105, segs=8, rings=6)
        kit.sphere(hat, 0, 0, 1.6, 0.13, segs=8, rings=4, scale=(1, 1.1, 0.75))
        for sx in (-1, 1):
            kit.segment(sh, (sx * 0.2, 0, 1.34), (sx * 0.24, -0.05, 1.07), 0.085, 0.085)
            kit.segment(skin, (sx * 0.24, -0.05, 1.07), (sx * 0.24, -0.1, 0.84), 0.07, 0.07)


def _cement_mixer(kit, x, y, rot=0.0):
    with kit.at(x, y, rot):
        kit.box("constr_mixer_orange", -0.45, -0.35, 0.35, 0.45, 0.35, 0.55)
        kit.box("constr_mixer_orange", 0.25, -0.3, 0.55, 0.6, 0.3, 0.95)  # engine hood
        drum = Matrix.Translation((-0.1, 0, 1.05)) @ Matrix.Rotation(math.radians(-55), 4, "Y")
        kit.cone("constr_mixer_drum", drum, 0.46, 0.22, 0.55, segs=14)
        kit.cone("constr_mixer_drum", drum @ Matrix.Translation((0, 0, -0.45)), 0.3, 0.46, 0.35, segs=14)
        kit.cone("constr_black", drum @ Matrix.Translation((0, 0, 0.28)), 0.22, 0.2, 0.04, segs=12)
        for sx in (-1, 1):
            kit.segment("constr_mixer_orange", (-0.1, sx * 0.4, 0.55), (-0.1, sx * 0.5, 1.15), 0.06, 0.06)
            _wheel(kit, 0.05, sx * 0.47, 0.28, 0.28, 0.14, axis="Y")
        kit.segment("constr_mixer_orange", (-0.45, 0, 0.45), (-1.2, 0, 0.5), 0.06, 0.06)
        kit.box("constr_steel", -1.25, -0.1, 0.0, -1.15, 0.1, 0.5)


def _brick_stack(kit, x, y, w=1.2, d=0.7, h=0.8):
    kit.box("constr_brick_stack", x - w / 2, y - d / 2, 0.0, x + w / 2, y + d / 2, h)


def _cement_bags(kit, x, y, n=4):
    for i in range(n):
        kit.place("cement_bag", x + (i % 2) * 0.48 - 0.24, y, 0.0 + (i // 2) * 0.17, rot=math.pi / 2 + (i % 2) * 0.05,
                  scale=1.0, tilt=0.0)


# ------------------------------------------------------------ half built ---
def half_built(kit, w=10.0, d=12.0, floors=3, progress=0.6, seed=3):
    """Half-constructed RCC frame house on a fenced site (front toward −y).

    progress 0..1: how many slabs are cast, how far the brick infill has climbed.
    Bare column stubs with rebar stick out above the last slab.
    """
    _materials(kit)
    rnd = random.Random(seed)
    yard_front, yard_back = 4.0, 1.5
    by = (yard_front - yard_back) / 2  # building centre y
    x0, x1 = -w / 2, w / 2
    y0, y1 = by - d / 2, by + d / 2
    nx = max(2, round(w / 3.4)) + 1
    ny = max(2, round(d / 3.6)) + 1
    xs = [x0 + (x1 - x0) * i / (nx - 1) for i in range(nx)]
    ys = [y0 + (y1 - y0) * j / (ny - 1) for j in range(ny)]
    slabs = max(1, min(floors, round(floors * progress + 0.25)))
    col = 0.15  # half column size

    # ground: plinth + site dirt
    kit.box("constr_dirt", -w / 2 - 2.4, -d / 2 - 2.7, 0.0, w / 2 + 2.4, d / 2 + 2.7, 0.02)
    kit.box("constr_concrete", x0 - 0.2, y0 - 0.2, 0.0, x1 + 0.2, y1 + 0.2, 0.45)

    for level in range(slabs):
        zb = 0.45 + level * FLOOR_H
        zt = zb + FLOOR_H
        for x in xs:
            for y in ys:
                kit.box("constr_concrete", x - col, y - col, zb, x + col, y + col, zt - SLAB_T)
        # beams + slab (fresh concrete on the latest slab)
        mat = "constr_concrete_fresh" if level == slabs - 1 else "constr_concrete"
        for x in xs:
            kit.box(mat, x - 0.12, y0 - col, zt - SLAB_T - 0.35, x + 0.12, y1 + col, zt - SLAB_T)
        for y in ys:
            kit.box(mat, x0 - col, y - 0.12, zt - SLAB_T - 0.35, x1 + col, y + 0.12, zt - SLAB_T)
        kit.box(mat, x0 - 0.3, y0 - 0.3, zt - SLAB_T, x1 + 0.3, y1 + 0.3, zt)
        # sunshade chajja over front openings
        kit.box(mat, x0, y0 - 0.9, zt - SLAB_T - 0.5, x1, y0 - 0.3, zt - SLAB_T - 0.42)
        _infill(kit, rnd, level, slabs, progress, xs, ys, zb, zt - SLAB_T - 0.35, col)

    # column stubs with rebar sticking out above the last slab
    ztop = 0.45 + slabs * FLOOR_H
    stub = 0.9 if slabs < floors else 0.45
    for x in xs:
        for y in ys:
            kit.box("constr_concrete_fresh", x - col, y - col, ztop, x + col, y + col, ztop + stub)
            for dx in (-0.09, 0.09):
                for dy in (-0.09, 0.09):
                    top = ztop + stub + rnd.uniform(0.8, 1.3)
                    lean = (rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06))
                    _pole(kit, "constr_rebar", (x + dx, y + dy, ztop + stub - 0.1),
                          (x + dx + lean[0], y + dy + lean[1], top), 0.012, segs=4)
    # parapet start + stair headroom block on the roof
    kit.box("constr_brick", x0, y1 - 3.2, ztop, x0 + 2.6, y1, ztop + 1.1)
    # shuttering + steel props for the next slab over one bay
    if slabs < floors:
        sx0, sx1, sy0, sy1 = xs[0], xs[1], ys[-2], ys[-1]
        kit.box("constr_plywood", sx0 - 0.2, sy0 - 0.2, ztop + 2.6, sx1 + 0.2, sy1 + 0.2, ztop + 2.64)
        for px in (sx0 + 0.6, (sx0 + sx1) / 2, sx1 - 0.6):
            for py in (sy0 + 0.6, (sy0 + sy1) / 2, sy1 - 0.6):
                kit.cyl("constr_steel", px, py, ztop, 0.03, 2.6, segs=5)
    # rooftop: blue tarp over stacked material, water drum
    _heap(kit, "constr_tarp_blue", x1 - 1.8, y0 + 1.8, 1.0, 0.55, segs=8, seed=9)
    kit.box("constr_tarp_blue", x1 - 2.7, y0 + 1.0, ztop, x1 - 0.9, y0 + 2.6, ztop + 0.03)
    kit.cyl("constr_water_drum", x1 - 1.0, y1 - 1.0, ztop, 0.3, 0.85, segs=10)

    _scaffold(kit, rnd, x0, x1, y0, ztop, stub)
    _site(kit, rnd, w, d, x0, x1, y0, y1, by, yard_front)


def _infill(kit, rnd, level, slabs, progress, xs, ys, zb, ztop, col):
    """Brick infill on perimeter bays: complete below, climbing on the latest level."""
    climbing = level == slabs - 1 and progress < 0.95
    full_h = ztop - zb
    bays = []
    for a, b in zip(xs, xs[1:]):
        bays.append(((a + col, ys[0]), (b - col, ys[0]), "front"))
        bays.append(((a + col, ys[-1]), (b - col, ys[-1]), "back"))
    for a, b in zip(ys, ys[1:]):
        bays.append(((xs[0], a + col), (xs[0], b - col), "side"))
        bays.append(((xs[-1], a + col), (xs[-1], b - col), "side"))
    for (ax, ay), (bx, by_), face in bays:
        if level == 0 and face == "front" and rnd.random() < 0.5:
            continue  # future shop shutter openings
        h = full_h
        if climbing:
            if rnd.random() < 0.35:
                continue
            h = full_h * rnd.uniform(0.2, 0.75)
        t = 0.115
        along_x = abs(bx - ax) > abs(by_ - ay)
        lo = (min(ax, bx), min(ay, by_))
        hi = (max(ax, bx), max(ay, by_))

        def wall(u0, u1, z0, z1, lo=lo, hi=hi, along_x=along_x, t=t):
            if u1 - u0 < 0.05 or z1 - z0 < 0.05:
                return
            if along_x:
                kit.box("constr_brick", u0, lo[1] - t, zb + z0, u1, lo[1] + t, zb + z1)
            else:
                kit.box("constr_brick", lo[0] - t, u0, zb + z0, lo[0] + t, u1, zb + z1)

        u0, u1 = (lo[0], hi[0]) if along_x else (lo[1], hi[1])
        span = u1 - u0
        if h >= full_h * 0.99 and span > 1.8:
            # window opening in the middle of full bays
            wa, wb = u0 + span * 0.3, u1 - span * 0.3
            wall(u0, wa, 0, h)
            wall(wb, u1, 0, h)
            wall(wa, wb, 0, 0.9)
            wall(wa, wb, 2.1, h)
            # lintel
            if along_x:
                kit.box("constr_concrete", wa - 0.15, lo[1] - t, zb + 2.1, wb + 0.15, lo[1] + t, zb + 2.25)
            else:
                kit.box("constr_concrete", lo[0] - t, wa - 0.15, zb + 2.1, lo[0] + t, wb + 0.15, zb + 2.25)
        else:
            # ragged top: two courses of different heights
            cut = u0 + span * rnd.uniform(0.3, 0.7)
            wall(u0, cut, 0, h)
            wall(cut, u1, 0, max(0.2, h - rnd.uniform(0.2, 0.6)))


def _scaffold(kit, rnd, x0, x1, y0, ztop, stub):
    """Bamboo scaffolding lashed together along the front face, with tarps and a shade net."""
    top = ztop + stub + 1.2
    lines = (y0 - 1.25, y0 - 0.55)
    n = max(3, round((x1 - x0) / 1.6)) + 1
    standards = [x0 - 0.4 + (x1 - x0 + 0.8) * i / (n - 1) for i in range(n)]
    for y in lines:
        for x in standards:
            h = top + rnd.uniform(-0.6, 0.6)
            lean = rnd.uniform(-0.08, 0.08)
            _pole(kit, rnd.choice(("constr_bamboo", "constr_bamboo_old")), (x, y, 0), (x + lean, y, h), 0.04)
    levels = [1.2 + 1.7 * k for k in range(int((top - 1.0) / 1.7))]
    for z in levels:
        for y in lines:
            _pole(kit, "constr_bamboo", (standards[0] - 0.3, y, z + rnd.uniform(-0.05, 0.05)),
                  (standards[-1] + 0.3, y, z + rnd.uniform(-0.05, 0.05)), 0.032)
        for x in standards[::2]:
            _pole(kit, "constr_bamboo_old", (x, lines[0] - 0.15, z + 0.05), (x, y0 + 0.2, z + 0.05), 0.03)
            for y in lines:
                kit.box("constr_lash", x - 0.05, y - 0.05, z - 0.06, x + 0.05, y + 0.05, z + 0.06)
        # plank walkway
        kit.box("constr_plywood", standards[0], lines[0] - 0.05, z + 0.08, standards[-1], lines[1] + 0.05, z + 0.11)
    # diagonal braces on the outer line
    for i in range(0, n - 1, 2):
        a, b = standards[i], standards[i + 1]
        _pole(kit, "constr_bamboo_old", (a, lines[0] - 0.06, 0.2), (b, lines[0] - 0.06, min(top - 0.5, 5.5)), 0.03)
    # tarps draped over the scaffold rails (blue + green, sagging, uneven), torn shade net
    zt = levels[-1] if levels else 2.0
    drapes = ((standards[0], standards[2], zt, "constr_tarp_blue", 0.12),
              (standards[-3], standards[-1] + 0.2, zt - 1.7, "constr_tarp_green", -0.1),
              (standards[1], standards[2] + 0.4, 1.0 + 1.7, "constr_tarp_green", 0.05))
    for xa, xb, ztop_t, mat, twist in drapes:
        span = xb - xa
        drop = rnd.uniform(1.3, 1.8)
        for k in range(3):
            ua, ub = xa + span * k / 3, xa + span * (k + 1) / 3
            sag = 0.12 * math.sin(math.pi * (k + 0.5) / 3)
            m = (Matrix.Translation(((ua + ub) / 2, lines[0] - 0.12 - sag, ztop_t - drop / 2 - sag * 2))
                 @ Matrix.Rotation(twist + rnd.uniform(-0.08, 0.08), 4, "X") @ Matrix.Rotation(rnd.uniform(-0.05, 0.05), 4, "Y"))
            kit.obox(mat, m, ub - ua + 0.02, 0.015, drop * rnd.uniform(0.85, 1.0))
        _pole(kit, mat, (xa, lines[0] - 0.1, ztop_t + 0.02), (xb, lines[0] - 0.1, ztop_t + 0.02), 0.05, segs=5)
    kit.box("constr_net", standards[3], lines[0] - 0.1, zt - 1.5, standards[-4], lines[0] - 0.09, zt + 0.9)


def _site(kit, rnd, w, d, x0, x1, y0, y1, by, yard_front):
    """Yard clutter + corrugated tin site fence."""
    fy0 = y0 - yard_front + 0.8
    # sand + gravel heaps, bricks, cement bags, mixer, water drum, rebar bundle
    _heap(kit, "constr_sand", x0 + 1.2, fy0 + 1.6, 1.2, 0.8, seed=1)
    _heap(kit, "constr_gravel", x0 + 3.4, fy0 + 1.3, 0.95, 0.6, seed=2)
    _brick_stack(kit, x1 - 1.4, fy0 + 1.1)
    _brick_stack(kit, x1 - 1.4, fy0 + 2.0, h=0.55)
    _cement_bags(kit, x1 - 3.2, fy0 + 0.9)
    _cement_mixer(kit, 0.6, fy0 + 1.7, rot=20)
    kit.cyl("constr_water_drum", x0 + 4.9, fy0 + 0.8, 0.0, 0.3, 0.9, segs=10)
    for k in range(6):
        kit.cyl("constr_rebar", x0 + 0.5, fy0 + 3.0 + k * 0.03, 0.03 + (k % 2) * 0.03, 0.012, w * 0.8, segs=4, axis="X")
    _person(kit, 1.6, fy0 + 1.9, rot=200, seed=1)
    _person(kit, x0 + 1.9, fy0 + 2.4, rot=30, shirt="#2F6FB0", helmet="#F2F2EE", seed=2)
    # fence: front with a gate gap, sides, back
    fx0, fx1 = -w / 2 - 2.4, w / 2 + 2.4
    fyb = d / 2 + 2.7
    fyf = -d / 2 - 2.7
    gate = (-1.8, 1.8)
    runs = [((fx0, fyf), (gate[0], fyf)), ((gate[1], fyf), (fx1, fyf)),
            ((fx1, fyf), (fx1, fyb)), ((fx1, fyb), (fx0, fyb)), ((fx0, fyb), (fx0, fyf))]
    for (ax, ay), (bx, by_) in runs:
        length = math.hypot(bx - ax, by_ - ay)
        n = max(1, round(length / 2.0))
        for i in range(n):
            t0, t1 = i / n, (i + 1) / n
            pa = (ax + (bx - ax) * t0, ay + (by_ - ay) * t0)
            pb = (ax + (bx - ax) * t1, ay + (by_ - ay) * t1)
            mat = "constr_tin_rust" if rnd.random() < 0.3 else "constr_tin"
            h = 2.1 + rnd.uniform(-0.1, 0.1)
            kit.segment(mat, (pa[0], pa[1], h / 2 + 0.05), (pb[0], pb[1], h / 2 + 0.05), 0.02, h)
            kit.cyl("constr_post", pa[0], pa[1], 0.0, 0.04, 2.2, segs=5)
    # swung-open gate leaf
    kit.segment("constr_tin", (gate[1], fyf, 1.1), (gate[1] + 0.9, fyf - 1.4, 1.1), 0.02, 2.0)


# ----------------------------------------------------------- metro site ---
PIER_R = 0.95
PIER_CAST = 6.0
SHUTTER_TOP = 8.6
CAGE_TOP = 11.2


def metro_pillar_site(kit):
    """Namma Metro pier under construction on a road median, front (traffic) toward −y."""
    _materials(kit)
    rnd = random.Random(12)
    kit.box("constr_mud", -6.0, -9.0, 0.0, 6.0, 9.0, 0.02)
    # pile cap + cast pier + shuttering + rebar cage
    kit.box("constr_concrete", -2.2, -2.2, 0.0, 2.2, 2.2, 0.35)
    kit.cyl("constr_concrete", 0, 0, 0.35, PIER_R, PIER_CAST - 0.35, segs=24)
    with kit.at(0, 0):
        n = 12
        for k in range(n):
            a = k * math.tau / n
            m = Matrix.Translation((math.cos(a) * (PIER_R + 0.05), math.sin(a) * (PIER_R + 0.05), (PIER_CAST + SHUTTER_TOP) / 2)) \
                @ Matrix.Rotation(a, 4, "Z")
            kit.obox("constr_form_steel", m, 0.06, 2 * PIER_R * math.sin(math.pi / n) + 0.05, SHUTTER_TOP - PIER_CAST)
            kit.obox("constr_form_steel", m @ Matrix.Translation((0.07, 0, 0)), 0.08, 0.08, SHUTTER_TOP - PIER_CAST)
        for z in (PIER_CAST + 0.4, PIER_CAST + 1.3, SHUTTER_TOP - 0.3):
            kit.cyl("constr_crane_yellow", 0, 0, z, PIER_R + 0.16, 0.12, segs=12)
    for k in range(20):
        a = k * math.tau / 20
        x, y = math.cos(a) * (PIER_R - 0.1), math.sin(a) * (PIER_R - 0.1)
        _pole(kit, "constr_rebar", (x, y, SHUTTER_TOP - 0.5), (x, y, CAGE_TOP + rnd.uniform(-0.2, 0.2)), 0.02, segs=4)
    for z in [SHUTTER_TOP + 0.3 * i for i in range(1, 9)]:
        pts = [(math.cos(k * math.tau / 16) * (PIER_R - 0.08), math.sin(k * math.tau / 16) * (PIER_R - 0.08)) for k in range(17)]
        for a, b in zip(pts, pts[1:]):
            kit.segment("constr_rebar", (*a, z), (*b, z), 0.02, 0.02)
    # work platform around the shutter top with railing
    zp = SHUTTER_TOP - 0.05
    kit.box("constr_plywood", -1.9, -1.9, zp - 0.08, 1.9, -PIER_R - 0.15, zp)
    kit.box("constr_plywood", -1.9, PIER_R + 0.15, zp - 0.08, 1.9, 1.9, zp)
    kit.box("constr_plywood", -1.9, -1.9, zp - 0.08, -PIER_R - 0.15, 1.9, zp)
    kit.box("constr_plywood", PIER_R + 0.15, -1.9, zp - 0.08, 1.9, 1.9, zp)
    parts.railing([(-1.9, -1.9), (1.9, -1.9), (1.9, 1.9), (-1.9, 1.9), (-1.9, -1.9)], zp, 1.0, step=0.95,
                  mat="constr_crane_yellow", top=0.04)
    # steel access tower with ladder (right of the pier)
    tx, ty = 2.4, 0.0
    for dx in (-0.5, 0.5):
        for dy in (-0.5, 0.5):
            kit.cyl("constr_steel", tx + dx, ty + dy, 0.0, 0.03, zp, segs=5)
    z = 0.0
    while z < zp:
        for dy in (-0.5, 0.5):
            kit.segment("constr_steel", (tx - 0.5, ty + dy, z + 0.1), (tx + 0.5, ty + dy, z + 0.1), 0.04, 0.04)
        kit.segment("constr_steel", (tx - 0.5, ty - 0.5, z + 0.1), (tx + 0.5, ty + 0.5, z + 1.5), 0.03, 0.03)
        z += 1.5
    for k in range(int(zp / 0.3)):
        kit.segment("constr_steel", (tx + 0.5, ty - 0.2, k * 0.3 + 0.2), (tx + 0.5, ty + 0.2, k * 0.3 + 0.2), 0.02, 0.02)
    kit.box("constr_plywood", tx - 0.6, ty - 0.6, zp - 0.08, tx + 0.6, ty + 0.6, zp)
    _person(kit, 1.2, -1.4, rot=-30, seed=4)
    with kit.at(-1.3, 1.2, z=zp):
        _person(kit, 0, 0, rot=150, shirt="#2F6FB0", seed=5)

    _mobile_crane(kit)
    # ground clutter: stacked shutter panels, rebar bundle, generator, cabin
    for k in range(4):
        kit.box("constr_form_steel", -4.8, 3.5 + k * 0.02, 0.02 + k * 0.08, -2.8, 4.5, 0.08 + k * 0.08)
    for k in range(8):
        kit.cyl("constr_rebar", -5.2, 5.5 + (k % 4) * 0.05, 0.03 + (k // 4) * 0.05, 0.016, 6.0, segs=4, axis="X")
    kit.box("constr_green_panel", -5.3, -6.6, 0.0, -3.9, -5.6, 1.1)  # generator
    kit.box("constr_black", -5.2, -6.65, 0.3, -4.0, -6.6, 0.9)
    kit.box("constr_white", 2.0, 5.2, 0.0, 5.6, 7.6, 2.5)  # site cabin
    kit.box("constr_glass", 2.5, 5.18, 1.1, 3.6, 5.2, 1.9)
    kit.box("constr_green_panel", 4.0, 5.17, 0.0, 4.9, 5.2, 2.1)
    _heap(kit, "constr_gravel", -3.5, -3.2, 1.1, 0.7, seed=6)
    _barricades(kit)
    # Namma Metro work-zone board facing traffic (−y)
    bx, by = -2.2, -9.35
    for x in (bx - 1.3, bx + 1.3):
        kit.cyl("constr_steel", x, by + 0.1, 0.0, 0.05, 3.1, segs=6)
    kit.decal(kit.sign("metro_board.png", SIGNS), (bx - 1.35, by, 1.3), (bx + 1.35, by, 1.3), 1.8,
              backing=True, backing_mat="constr_white")
    # cones on the road edge
    for x in (-5.0, -3.2, 1.0, 2.8, 4.6):
        kit.cone("constr_cone", Matrix.Translation((x, -10.2, 0.36)), 0.16, 0.03, 0.7, segs=8)
        kit.cone("constr_white", Matrix.Translation((x, -10.2, 0.45)), 0.105, 0.085, 0.12, segs=8)
        kit.box("constr_black", x - 0.2, -10.4, 0.0, x + 0.2, -10.0, 0.03)


def _barricades(kit):
    """Yellow-black striped steel barricade panels around the site, gate on the front."""
    xs, ys = (-6.2, 6.2), (-9.2, 9.2)
    runs = [((xs[0], ys[0]), (-0.2, ys[0])), ((3.6, ys[0]), (xs[1], ys[0])),
            ((xs[1], ys[0]), (xs[1], ys[1])), ((xs[1], ys[1]), (xs[0], ys[1])), ((xs[0], ys[1]), (xs[0], ys[0]))]
    for (ax, ay), (bx, by) in runs:
        length = math.hypot(bx - ax, by - ay)
        n = max(1, round(length / 2.0))
        for i in range(n):
            t0, t1 = i / n, (i + 1) / n
            pa = (ax + (bx - ax) * t0, ay + (by - ay) * t0)
            pb = (ax + (bx - ax) * t1, ay + (by - ay) * t1)
            kit.segment("constr_hazard", (*pa, 1.0), (*pb, 1.0), 0.03, 1.1)
            kit.segment("constr_white", (*pa, 0.33), (*pb, 0.33), 0.035, 0.08)
            for p in (pa,):
                kit.box("constr_black", p[0] - 0.05, p[1] - 0.05, 0.0, p[0] + 0.05, p[1] + 0.05, 1.7)
                kit.box("constr_black", p[0] - 0.25, p[1] - 0.2, 0.0, p[0] + 0.25, p[1] + 0.2, 0.06)
            kit.box("constr_cone", pa[0] - 0.06, pa[1] - 0.06, 1.7, pa[0] + 0.06, pa[1] + 0.06, 1.8)


def _mobile_crane(kit):
    """Truck-mounted telescopic crane parked beside the pier, boom over the rebar cage."""
    cx, cy = 4.4, -3.6
    y = "constr_crane_yellow"
    with kit.at(cx, cy):
        kit.box(y, -1.2, -4.0, 0.9, 1.2, 3.2, 1.6)  # carrier deck
        kit.box("constr_black", -1.1, -4.0, 0.55, 1.1, 3.2, 0.9)
        kit.box(y, -1.2, -5.4, 0.9, 1.2, -4.0, 3.2)  # cab
        kit.box("constr_glass", -1.0, -5.43, 2.0, 1.0, -5.39, 3.0)
        for sx in (-1, 1):
            kit.box("constr_glass", sx * 1.2 - 0.02, -5.2, 2.0, sx * 1.2 + 0.02, -4.2, 2.9)
        for wy in (-4.4, -2.2, 1.0, 2.5):
            for sx in (-1, 1):
                _wheel(kit, sx * 1.05 - (0.4 if sx > 0 else 0), wy, 0.55, 0.55, 0.4, segs=14)
        # outriggers
        for oy in (-3.2, 2.6):
            for sx in (-1, 1):
                ox = sx * 2.3
                kit.segment(y, (sx * 1.1, oy, 1.05), (ox, oy, 1.05), 0.3, 0.3)
                kit.box("constr_black", ox - 0.1, oy - 0.1, 0.1, ox + 0.1, oy + 0.1, 1.0)
                kit.box("constr_plywood", ox - 0.35, oy - 0.35, 0.0, ox + 0.35, oy + 0.35, 0.1)
        # turret + counterweight
        kit.cyl("constr_black", 0, 1.2, 1.6, 0.9, 0.3, segs=16)
        kit.box(y, -1.1, 0.3, 1.9, 1.1, 3.4, 3.0)
        kit.box("constr_black", -1.0, 2.6, 1.9, 1.0, 3.35, 3.2)
        kit.box("constr_glass", 0.9, 0.35, 2.2, 1.12, 1.2, 2.9)
    # telescopic boom: three nested box sections from turret to above the pier
    root = Vector((cx - 0.3, cy + 1.6, 3.0))
    tip = Vector((0.4, 0.2, CAGE_TOP + 3.6))
    d = tip - root
    rot = d.to_track_quat("X", "Z").to_matrix().to_4x4()
    sections = ((0.0, 0.45, 0.7, 0.8), (0.4, 0.75, 0.55, 0.62), (0.7, 1.0, 0.42, 0.48))
    for a, b, wdt, hgt in sections:
        pa, pb = root + d * a, root + d * b
        kit.obox(y, Matrix.Translation((pa + pb) / 2) @ rot, (pb - pa).length, wdt, hgt)
    _pole(kit, y, (cx - 0.3, cy + 0.2, 2.9), tuple(root + d * 0.3), 0.14, segs=8)  # luffing ram
    hook_z = CAGE_TOP + 1.2
    kit.segment("constr_cable", (tip.x, tip.y, tip.z - 0.2), (tip.x, tip.y, hook_z + 0.4), 0.025, 0.025)
    kit.box(y, tip.x - 0.2, tip.y - 0.15, hook_z, tip.x + 0.2, tip.y + 0.15, hook_z + 0.45)
    kit.box("constr_black", tip.x - 0.04, tip.y - 0.04, hook_z - 0.35, tip.x + 0.04, tip.y + 0.04, hook_z)


# ------------------------------------------------------------- registry ---
KINDS = {
    "half_built": (half_built, (15.0, 17.5)),
    "metro_pillar_site": (metro_pillar_site, (13.0, 21.0)),
}


def build(kit, variant="showcase"):
    """Preview layouts: showcase (both), half_built, metro."""
    variant = variant or "showcase"
    if variant == "half_built":
        half_built(kit)
    elif variant == "metro":
        metro_pillar_site(kit)
    else:
        with kit.at(-9.0, 0.0):
            half_built(kit)
        with kit.at(10.0, 0.0):
            metro_pillar_site(kit)
