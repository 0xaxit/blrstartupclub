"""Reusable Bengaluru building parts built on kit.core (all in the current local frame)."""

import math

from mathutils import Matrix, Vector

from kit import core as kit


def sintex(x, y, z, r=0.62, h=1.1):
    """Yellow Sintex water tank (the rooftop signature of Bengaluru)."""
    kit.cyl("sintex_yellow", x, y, z, r, h, segs=32)
    kit.cyl("sintex_yellow", x, y, z + h, r, 0.25, segs=32, r_top=r * 0.4)
    kit.cyl("paint_black", x, y, z + h + 0.25, r * 0.35, 0.08, segs=24)
    for k in range(3):
        kit.cyl("sintex_yellow", x, y, z + 0.2 + k * 0.3, r + 0.02, 0.04, segs=32)


def grey_tank(x, y, z, r=0.8, h=1.3):
    """Ribbed grey water tank."""
    kit.cyl("tank_grey", x, y, z, r, h, segs=40)
    kit.cyl("tank_grey", x, y, z + h, r, 0.3, segs=40, r_top=r * 0.4)
    kit.cyl("tank_grey", x, y, z + h + 0.3, r * 0.33, 0.1, segs=24)
    for k in range(5):
        kit.cyl("tank_grey", x, y, z + 0.15 + k * h / 5, r + 0.03, 0.05, segs=40)


def ac_unit(x, y, z, size=0.95, seed=0):
    """Rooftop AC condenser: box + black fan disc + grille spokes. (x, y) = min corner."""
    kit.box("ac_grey", x, y, z, x + size, y + size, z + size * 0.8)
    c = Vector((x + size / 2, y + size / 2, z + size * 0.8))
    kit.cyl("paint_black", c.x, c.y, c.z, size * 0.38, 0.02, segs=32)
    for k in range(6):
        a = k * math.pi / 6 + seed
        d = Vector((math.cos(a), math.sin(a), 0)) * size * 0.38
        kit.segment("aluminium", c + Vector((0, 0, 0.03)) - d, c + Vector((0, 0, 0.03)) + d, 0.02, 0.01)


def solar_panel(x, y, z, w=1.7, d=1.0, tilt_deg=20, rot_deg=0):
    """Tilted solar panel on an aluminium stand, centred at (x, y)."""
    with kit.at(x, y, rot_deg, z=z):
        m = Matrix.Translation((0, 0, 0.55)) @ Matrix.Rotation(math.radians(-tilt_deg), 4, "X")
        kit.obox("solar", m, w, d, 0.04)
        kit.obox("aluminium", m @ Matrix.Translation((0, 0, -0.03)), w + 0.06, d + 0.06, 0.03)
        for dx in (-w * 0.4, w * 0.4):
            kit.box("aluminium", dx - 0.03, 0.2, 0, dx + 0.03, 0.26, 0.7)


def dish(x, y, z, r=0.45, rot_deg=0):
    """Satellite dish on a post, facing local −y then rotated."""
    with kit.at(x, y, rot_deg, z=z):
        kit.cyl("aluminium", 0, 0, 0, 0.04, 0.8, segs=8)
        m = Matrix.Translation((0, -0.1, 0.95)) @ Matrix.Rotation(math.radians(70), 4, "X")
        kit.cone("paint_white", m, r, r * 0.15, 0.18, segs=24)
        kit.segment("aluminium", (0, -0.1, 0.95), (0, -0.45, 1.05), 0.02, 0.02)


def railing(points, z0, height=1.0, step=0.14, mat="black_metal", top=0.05):
    """Baluster railing along a local polyline [(x, y), ...]."""
    acc = 0.0
    for a, b in zip(points, points[1:]):
        seg = math.dist(a, b)
        n = 0
        while acc + n * step < seg:
            t = (acc + n * step) / seg
            kit.cyl(mat, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z0, 0.012, height, segs=6)
            n += 1
        acc = (acc + n * step) - seg
    for a, b in zip(points, points[1:]):
        kit.segment(mat, (*a, z0 + height), (*b, z0 + height), top, top * 0.8)


def awning(x0, x1, y, z, depth=0.9, drop=0.35, mat="awning"):
    """Sloped fabric/metal awning over a shopfront on the −y face (front at y)."""
    h = drop
    profile_back = Vector((0, y, z))
    length = math.hypot(depth, h)
    ang = math.atan2(h, depth)
    m = Matrix.Translation(((x0 + x1) / 2, y - depth / 2, z - h / 2)) @ Matrix.Rotation(ang, 4, "X")
    kit.obox(mat, m, x1 - x0, length, 0.03)
    kit.box(mat, x0, y - depth - 0.02, z - h - 0.25, x1, y - depth, z - h)
    return profile_back


def planter(cx, cy, w=1.0, d=0.5, h=0.45, mat="concrete", plants=("shrub_03", "fern_02"), z=0.0):
    """Box planter with a couple of Poly Haven plants."""
    kit.box(mat, cx - w / 2, cy - d / 2, z, cx + w / 2, cy + d / 2, z + h)
    kit.box("soil", cx - w / 2 + 0.05, cy - d / 2 + 0.05, z + h - 0.05, cx + w / 2 - 0.05, cy + d / 2 - 0.05, z + h - 0.02)
    n = max(1, int(w / 0.5))
    for i in range(n):
        px = cx - w / 2 + (i + 0.5) * w / n
        kit.place(plants[i % len(plants)], px, cy, z + h - 0.03, height=kit.rng.uniform(0.45, 0.8))


def stair(x0, x1, y_front, z_top, steps=3, tread=0.3, mat="concrete"):
    """Straight flight rising towards +y, ending at z_top at y_front."""
    rise = z_top / steps
    for i in range(steps):
        y = y_front - (steps - i) * tread
        kit.box(mat, x0, y, 0, x1, y_front, rise * (i + 1))
