"""Small Bengaluru neighbourhood park (BBMP style) fitted to any polygon.

    build(kit)                                  # default rectangular park, local frame
    build(kit, ring=[(x, y), ...], name=..., gate_toward=(x, y), tree=fn)

Lawn, a ring path around a round central lawn when the plot is roughly square
(otherwise a loop path), benches, lamp posts, a small playground (slide +
swings), trees along the compound wall, and a cream compound wall with a
railing, a gate and a green name board.

`tree(x, y, height, kind)` places vegetation (kind: "tree" | "shrub"). The
district passes one that chooses Poly Haven assets or web LOD trees; the
default uses kit.place() with Poly Haven shrub/jacaranda assets.
"""

import math
import random
from pathlib import Path

from shapely import constrained_delaunay_triangles, get_parts
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import substring, unary_union

from props import ghibli

FOOTPRINT = (40.0, 32.0)
NAME = "Neighbourhood park"

LAWN_Z = 0.07
WALL_H = 1.0
RAIL_H = 1.85
PATH_W = 2.2
GATE_W = 4.0
TREE_SPACING = 8.0
BENCH_SPACING = 11.0
LAMP_SPACING = 18.0
MIN_RING_PARK_AREA = 350.0
PLAYGROUND_MIN_AREA = 900.0


def _materials(kit):
    """Ghibli set (props/ghibli.py); the district registers it first, standalone builds do it here."""
    if "grass" not in kit.MATS:
        ghibli.materials(kit, Path.home() / "indiranagar" / "work" / "ghibli_tex")
    kit.flat("led", "#FFFFFF", rough=0.3, emission=("#FFF5E6", 8.0))
    kit.flat("frame_white", "#F7F4EC", rough=0.8, bevel=True)
    for name, col in (("park_board_green", "#2F7A52"), ("play_red", "#E2674F"), ("play_yellow", "#F7CB4B"),
                      ("play_blue", "#4F90CC"), ("bench_green", "#3F7C5B"), ("park_path", "#F2D5B6")):
        ghibli.paint(kit, name, col, rough=0.85)


# ----------------------------------------------------------- helpers ---
def fill(kit, mat, geom, z):
    """Triangulate a shapely (multi)polygon into flat upward faces at height z."""
    if geom is None or geom.is_empty:
        return
    polys = [g for g in get_parts(geom) if g.geom_type == "Polygon" and g.area > 0.01]
    for poly in polys:
        for tri in get_parts(constrained_delaunay_triangles(poly)):
            pts = list(tri.exterior.coords)[:3]
            area = (pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1]) - (pts[2][0] - pts[0][0]) * (pts[1][1] - pts[0][1])
            if abs(area) < 1e-6:
                continue
            if area < 0:
                pts.reverse()
            kit.polygon(mat, pts, z=z)


def _walk(line, spacing, offset=0.0):
    """Points and unit directions every `spacing` metres along a LineString."""
    length = line.length
    s = offset
    while s < length:
        p = line.interpolate(s)
        q = line.interpolate(min(length, s + 0.5))
        r = line.interpolate(max(0.0, s - 0.5))
        dx, dy = q.x - r.x, q.y - r.y
        n = math.hypot(dx, dy) or 1.0
        yield p.x, p.y, dx / n, dy / n
        s += spacing


def _facing(dx, dy):
    """Rotation (deg) that turns the local front (−y) towards direction (dx, dy)."""
    return math.degrees(math.atan2(dx, -dy))


def _default_tree(kit):
    def tree(x, y, h, kind="tree"):
        if kind == "shrub":
            kit.place("shrub_02", x, y, LAWN_Z, height=h)
        else:
            kit.place("jacaranda_tree", x, y, LAWN_Z, height=h)
    return tree


# ------------------------------------------------------------- props ---
def bench(kit, x, y, rot):
    with kit.at(x, y, rot, z=LAWN_Z):
        kit.box("bench_green", -0.9, -0.22, 0.42, 0.9, 0.22, 0.47)
        kit.box("bench_green", -0.9, 0.18, 0.47, 0.9, 0.24, 0.85)
        for sx in (-0.75, 0.75):
            kit.box("concrete", sx - 0.06, -0.2, 0.0, sx + 0.06, 0.2, 0.42)


def lamp(kit, x, y):
    with kit.at(x, y, 0.0, z=LAWN_Z):
        kit.cyl("black_metal", 0, 0, 0, 0.06, 4.2, segs=8)
        kit.cyl("black_metal", 0, 0, 4.2, 0.22, 0.1, segs=8, r_top=0.05)
        kit.cyl("led", 0, 0, 3.9, 0.16, 0.3, segs=8)


def swings(kit, x, y, rot):
    with kit.at(x, y, rot, z=LAWN_Z):
        for sx in (-1.6, 1.6):
            kit.segment("play_blue", (sx, -0.9, 0), (sx, 0, 2.3), 0.08, 0.08)
            kit.segment("play_blue", (sx, 0.9, 0), (sx, 0, 2.3), 0.08, 0.08)
        kit.segment("play_blue", (-1.7, 0, 2.3), (1.7, 0, 2.3), 0.1, 0.1)
        for sx in (-0.7, 0.7):
            for cx in (sx - 0.22, sx + 0.22):
                kit.segment("steel", (cx, 0, 2.3), (cx, 0, 0.5), 0.02, 0.02)
            kit.box("play_red", sx - 0.25, -0.12, 0.46, sx + 0.25, 0.12, 0.52)


def slide(kit, x, y, rot):
    with kit.at(x, y, rot, z=LAWN_Z):
        kit.box("play_yellow", -0.6, 0.8, 1.45, 0.6, 1.9, 1.55)  # platform
        for sx in (-0.55, 0.55):
            for sy in (0.85, 1.85):
                kit.cyl("play_blue", sx, sy, 0, 0.05, 2.4, segs=6)
            kit.segment("play_blue", (sx, 2.6, 0), (sx, 1.9, 1.5), 0.06, 0.06)  # ladder rails
        for k in range(1, 5):
            z = k * 0.3
            kit.segment("play_blue", (-0.55, 2.6 - z * 0.47, z), (0.55, 2.6 - z * 0.47, z), 0.04, 0.04)
        kit.segment("play_red", (0, 0.8, 1.5), (0, -1.6, 0.25), 0.7, 0.06)  # chute
        for sx in (-0.37, 0.37):
            kit.segment("play_red", (sx, 0.8, 1.62), (sx, -1.6, 0.37), 0.04, 0.22)
        kit.box("play_red", -0.35, -2.1, 0.2, 0.35, -1.5, 0.26)


def see_saw(kit, x, y, rot):
    with kit.at(x, y, rot, z=LAWN_Z):
        kit.box("play_yellow", -0.1, -0.15, 0, 0.1, 0.15, 0.45)
        kit.segment("play_red", (-1.8, 0, 0.3), (1.8, 0, 0.6), 0.25, 0.06)


def name_board(kit, x, y, rot):
    """Green BBMP-style board on two posts; front faces local −y."""
    with kit.at(x, y, rot):
        for sx in (-1.0, 1.0):
            kit.box("black_metal", sx - 0.04, -0.04, 0, sx + 0.04, 0.04, 2.6)
        kit.box("park_board_green", -1.3, -0.05, 1.7, 1.3, 0.05, 2.6)
        kit.box("frame_white", -1.22, -0.07, 1.78, 1.22, -0.05, 1.82)
        kit.box("frame_white", -1.22, -0.07, 2.48, 1.22, -0.05, 2.52)
        kit.box("frame_white", -0.9, -0.07, 2.2, 0.9, -0.05, 2.32)  # name line
        kit.box("frame_white", -0.6, -0.07, 1.98, 0.6, -0.05, 2.06)  # sub line


def gate(kit, x, y, rot):
    with kit.at(x, y, rot):
        for sx in (-GATE_W / 2 - 0.25, GATE_W / 2 + 0.25):
            kit.box("cream_plaster", sx - 0.3, -0.3, 0, sx + 0.3, 0.3, 2.2)
            kit.box("concrete", sx - 0.36, -0.36, 2.2, sx + 0.36, 0.36, 2.35)
        # two open gate leaves swung inwards
        for side in (-1, 1):
            hinge = side * GATE_W / 2
            tip = (hinge - side * 0.4, 1.9)
            kit.segment("black_metal", (hinge, 0.1, 0.1), (*tip, 0.1), 0.04, 0.05)
            kit.segment("black_metal", (hinge, 0.1, 1.5), (*tip, 1.5), 0.04, 0.05)
            for k in range(1, 8):
                t = k / 8
                px, py = hinge + (tip[0] - hinge) * t, 0.1 + (tip[1] - 0.1) * t
                kit.segment("black_metal", (px, py, 0.1), (px, py, 1.5), 0.025, 0.025)


def compound_wall(kit, line):
    """Wall + railing along a LineString; kit.band offsets to the left (inside of a CCW ring)."""
    pts = list(line.coords)
    if len(pts) < 2:
        return
    kit.band("cream_plaster", pts, 0.23, 0.0, WALL_H)
    kit.band("concrete", pts, 0.27, WALL_H, WALL_H + 0.08)
    for x, y, dx, dy in _walk(line, 2.4, offset=0.1):
        nx, ny = -dy * 0.12, dx * 0.12
        kit.box("black_metal", x + nx - 0.03, y + ny - 0.03, WALL_H, x + nx + 0.03, y + ny + 0.03, RAIL_H)
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n < 1e-6:
            continue
        ox, oy = -dy / n * 0.12, dx / n * 0.12
        for z in (WALL_H + 0.35, RAIL_H):
            kit.segment("black_metal", (a[0] + ox, a[1] + oy, z), (b[0] + ox, b[1] + oy, z), 0.04, 0.04)


# -------------------------------------------------------------- build ---
def build(kit, ring=None, name=None, kind="park", gate_toward=None, walled=True, tree=None, seed=0, exclude=None):
    """Build a park. Without `ring`, a FOOTPRINT rectangle in the local frame (gate on −y).

    `exclude` (shapely geometry) is left unfilled, e.g. a playground polygon built separately.
    """
    _materials(kit)
    rng = random.Random(seed)
    tree = tree or _default_tree(kit)
    if ring is None:
        w, d = FOOTPRINT
        ring = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
        gate_toward = gate_toward or (0.0, -d)
    poly = orient(Polygon(ring).buffer(0), 1.0)
    if poly.geom_type != "Polygon" or poly.area < 20:
        return
    name = name or ""
    is_circle = "circle" in name.lower()
    walled = walled and not is_circle and poly.area > 150
    inner = poly.buffer(-0.3, join_style="mitre") if walled else poly
    if exclude is not None and not exclude.is_empty:
        inner = inner.difference(exclude.buffer(0.05))
    if inner.is_empty:
        return
    cx, cy = poly.representative_point().coords[0]
    gx, gy = gate_toward or (cx, cy - 1000)
    boundary = poly.exterior
    gate_s = boundary.project(Point(gx, gy))
    gate_pt = boundary.interpolate(gate_s)

    # ---- layout: ring path + round lawn when the plot is roughly square
    mrr = poly.minimum_rotated_rectangle
    mc = list(mrr.exterior.coords)
    side_a, side_b = math.dist(mc[0], mc[1]), math.dist(mc[1], mc[2])
    axis_deg = math.degrees(math.atan2(mc[1][1] - mc[0][1], mc[1][0] - mc[0][0]))
    squareish = (max(side_a, side_b) / max(min(side_a, side_b), 1e-3) < 1.6
                 and poly.area / max(mrr.area, 1e-3) > 0.72)
    paths, round_lawn, centre = None, None, None
    if kind != "playground" and poly.area > MIN_RING_PARK_AREA and not is_circle:
        if squareish:
            centre = mrr.centroid
            if not inner.contains(centre):
                centre = poly.representative_point()
            radius = 0.34 * min(side_a, side_b)
            ring_path = centre.buffer(radius + PATH_W / 2, quad_segs=10).difference(
                centre.buffer(radius - PATH_W / 2, quad_segs=10))
            spokes = [LineString([gate_pt.coords[0], centre.coords[0]]).buffer(PATH_W / 2, cap_style="flat")]
            for k in range(4):
                ang = math.radians(axis_deg + 90 * k)
                far = (centre.x + math.cos(ang) * 400, centre.y + math.sin(ang) * 400)
                if rng.random() < 0.6:
                    spokes.append(LineString([centre.coords[0], far]).buffer(PATH_W / 2 - 0.3, cap_style="flat")
                                  .difference(centre.buffer(radius)))
            paths = unary_union([ring_path, *spokes]).intersection(inner.buffer(-1.2))
            round_lawn = centre.buffer(radius - PATH_W / 2, quad_segs=10)
        else:
            loop = inner.buffer(-3.2, join_style="round")
            if not loop.is_empty and loop.geom_type == "Polygon":
                loop_path = loop.exterior.buffer(PATH_W / 2)
                entry = LineString([gate_pt.coords[0], loop.exterior.interpolate(loop.exterior.project(gate_pt)).coords[0]])
                paths = unary_union([loop_path, entry.buffer(PATH_W / 2, cap_style="flat")]).intersection(inner)

    # ---- playground patch
    play = None
    if kind == "playground":
        play = inner.buffer(-0.6)
    elif poly.area > PLAYGROUND_MIN_AREA:
        core = inner.buffer(-6.5)
        if not core.is_empty:
            cands = [Point(p) for g in get_parts(core) if g.geom_type == "Polygon" for p in g.exterior.coords]
            far = max(cands, key=lambda p: p.distance(gate_pt))
            play = far.buffer(5.5, quad_segs=6).intersection(inner.buffer(-1.0))
            if paths is not None:
                play = play.difference(paths.buffer(0.4))

    # ---- ground surfaces
    lawn = inner
    for g in (paths, play, round_lawn):
        if g is not None and not g.is_empty:
            lawn = lawn.difference(g)
    fill(kit, "grass", lawn, LAWN_Z)
    if round_lawn is not None:
        fill(kit, "lawn_bright", round_lawn, LAWN_Z)
        # central raised planter with a flagpole
        kit.cyl("kerb", centre.x, centre.y, LAWN_Z, 1.8, 0.45, segs=20)
        kit.cyl("soil", centre.x, centre.y, LAWN_Z, 1.65, 0.5, segs=20)
        kit.cyl("steel", centre.x, centre.y, LAWN_Z, 0.05, 7.5, segs=6)
        for k in range(5):
            ang = k / 5 * math.tau
            tree(centre.x + math.cos(ang) * 1.0, centre.y + math.sin(ang) * 1.0, rng.uniform(0.9, 1.4), "shrub")
    if paths is not None:
        fill(kit, "park_path", paths, LAWN_Z + 0.005)
    if play is not None and not play.is_empty:
        fill(kit, "sand", play, LAWN_Z + 0.005)
        pc = play.representative_point()
        span = math.sqrt(play.area)
        swings(kit, pc.x, pc.y, axis_deg)
        if span > 5:
            ang = math.radians(axis_deg + 90)
            slide(kit, pc.x + math.cos(ang) * 3.2, pc.y + math.sin(ang) * 3.2, axis_deg + 90)
        if span > 8:
            ang = math.radians(axis_deg - 90)
            see_saw(kit, pc.x + math.cos(ang) * 3.4, pc.y + math.sin(ang) * 3.4, axis_deg)

    # ---- benches and lamps along the paths
    if paths is not None and not paths.is_empty:
        if round_lawn is not None:
            radius = math.sqrt(round_lawn.area / math.pi)
            track = centre.buffer(radius + PATH_W / 2 + 0.6, quad_segs=10).exterior
            for x, y, dx, dy in _walk(track, BENCH_SPACING, offset=BENCH_SPACING / 2):
                if paths.buffer(1.0).contains(Point(x, y)) and not (play and play.buffer(1).contains(Point(x, y))):
                    bench(kit, x, y, _facing(centre.x - x, centre.y - y) + 180)
            for x, y, _, _ in _walk(centre.buffer(radius - PATH_W / 2 - 0.5, quad_segs=10).exterior, LAMP_SPACING):
                lamp(kit, x, y)
        else:
            loop = inner.buffer(-3.2 - PATH_W / 2 - 0.6)
            if not loop.is_empty and loop.geom_type == "Polygon":
                for i, (x, y, dx, dy) in enumerate(_walk(loop.exterior, BENCH_SPACING / 1.5, offset=2.0)):
                    if i % 2 == 0:
                        bench(kit, x, y, _facing(-dy, dx) + 180)
                    else:
                        lamp(kit, x, y)

    # ---- trees along the wall, scattered trees and shrubs on the lawn
    edge = inner.buffer(-2.6)
    for part in get_parts(edge):
        if part.geom_type != "Polygon":
            continue
        for x, y, _, _ in _walk(part.exterior, TREE_SPACING * rng.uniform(0.85, 1.15), offset=rng.uniform(0, 3)):
            if paths is not None and paths.buffer(1.5).contains(Point(x, y)):
                continue
            if play is not None and play.buffer(2).contains(Point(x, y)):
                continue
            if Point(x, y).distance(gate_pt) < 4:
                continue
            tree(x, y, rng.uniform(7.0, 11.5), "tree")
            if rng.random() < 0.5:
                tree(x + rng.uniform(-2, 2), y + rng.uniform(-2, 2), rng.uniform(1.0, 1.8), "shrub")
    if lawn.area > 200:
        minx, miny, maxx, maxy = lawn.bounds
        target = int(lawn.area / 260)
        tries = 0
        while target > 0 and tries < target * 20:
            tries += 1
            p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
            if lawn.buffer(-2.0).contains(p):
                tree(p.x, p.y, rng.uniform(6.0, 10.0), "tree")
                target -= 1

    # ---- compound wall with a gap for the gate, gate and name board
    if walled:
        length = boundary.length
        doubled = LineString(list(boundary.coords) + list(boundary.coords)[1:])
        wall = substring(doubled, gate_s + GATE_W / 2 + 0.55, gate_s + length - GATE_W / 2 - 0.55)
        compound_wall(kit, wall)
        q = boundary.interpolate(gate_s + 0.5)
        r = boundary.interpolate(gate_s - 0.5)
        dx, dy = q.x - r.x, q.y - r.y
        n = math.hypot(dx, dy) or 1.0
        dx, dy = dx / n, dy / n
        # CCW ring: outward normal is (dy, -dx); local frame x along the wall, −y outward
        rot = _facing(dy, -dx)
        gate(kit, gate_pt.x, gate_pt.y, rot)
        bx = gate_pt.x + dx * (GATE_W / 2 + 2.2) + dy * 0.9
        by = gate_pt.y + dy * (GATE_W / 2 + 2.2) - dx * 0.9
        name_board(kit, bx, by, rot)
    else:
        kit.band("kerb", list(poly.exterior.coords), 0.2, 0.0, 0.18)
