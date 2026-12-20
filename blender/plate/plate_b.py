"""PLATE B (Paper file "upliftingblrmap", artboard "PLATE B — PLAN") -> district.json schema.

Plain Python 3 (no Blender). Run on the render box:
    python3 ~/indiranagar/blender/plate/plate_b.py \
        [--svg ~/indiranagar/blender/plate/plate_b_plan.svg] [--out ~/indiranagar/plate/plate_b.json] \
        [--preview ~/indiranagar/plate/plate_b_preview.png]

then build the map from it:
    ~/opt/blender -b --python ~/indiranagar/blender/district.py -- --osm ~/indiranagar/plate/plate_b.json ...

Plan: 1600 x 1600 px at 0.5 m/px -> an 800 x 800 m square centred on the origin.
x = (px - 800) * 0.5 (east), y = (800 - py) * 0.5 (north); plate-up = map-north.

Roads, metro, stations, lakes and parks come from the SVG. Buildings are procedural: the road
network is polygonised into blocks, each block is cut into house lots (frontage along the block
edge, then an interior grid) and every lot gets a slightly inset footprint. Deterministic (SEED).
The widest N-S avenue is 100 Feet Road (22 m kerb to kerb with a 1.8 m median, 4 m footpaths: road fields
`median_w`, `foot_w`, `avenue`; top-level "avenue"). The six hero offices (built at LANDMARK_SCALE, 3x, by
district.py) line it, alternating sides, fronts facing it across a 4-6 m forecourt; minor-road links under a
plot are dropped, a tertiary street behind one may be nudged back. Between them a continuous street wall of
"commercial_frontage" shops (G+2..G+4) sits right at the footpath; houses fill the blocks behind.
"""

import argparse
import json
import math
import os
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

for _extra in (Path(__file__).resolve().parents[2] / "pylib", Path.home() / "indiranagar" / "pylib"):
    if _extra.is_dir() and str(_extra) not in sys.path:
        sys.path.append(str(_extra))
try:
    import shapely  # noqa: F401
except ImportError:  # ~/indiranagar/pylib is built for Blender's CPython 3.13: re-run under it
    _py = sorted(Path.home().glob("opt/blender*/*/python/bin/python3.*"))
    if not _py or os.environ.get("PLATE_B_REEXEC"):
        raise
    os.environ["PLATE_B_REEXEC"] = "1"
    os.execv(str(_py[-1]), [str(_py[-1]), *sys.argv])

from shapely import STRtree  # noqa: E402
from shapely.geometry import LineString, Point, Polygon, box as sbox  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402
from shapely.ops import substring, unary_union  # noqa: E402

SEED = 20260928
M_PER_PX = 0.5
PLATE_PX = 1600
HALF = PLATE_PX * M_PER_PX / 2  # 400 m
ORIGIN = (12.9770, 77.6415)  # keeps district.py's manifest origin
EARTH_R = 6_371_008.8
M_PER_DEG_LAT = math.pi * EARTH_R / 180
M_PER_DEG_LON = M_PER_DEG_LAT * math.cos(math.radians(ORIGIN[0]))
FLOOR_H = 3.1

ROAD_COLOR = "#7C7B75"
METRO_COLOR = "#7A4FA8"
PARK_FILL = "#BFC7AB"
LAKE_FILL = "#A9CBDC"
# plate stroke width (px) -> (OSM-ish class district.py understands, real width m)
ROAD_CLASS = {26: ("primary", 14.0), 20: ("secondary", 11.0), 16: ("tertiary", 9.0),
              9: ("residential", 6.0), 5: ("living_street", 4.0)}
BIG = {"primary", "secondary"}
# footpath per side (district.py draws raised footpaths for primary/secondary/tertiary)
FOOT = {"primary": 3.0, "secondary": 2.6, "tertiary": 2.2, "residential": 1.8, "living_street": 1.5}
SNAP_M = 15.0  # plan roads stop at the edge of the road they join; extend them onto its centreline
# names (by SVG path order) -- the avenue keywords switch on district.py's pink trees and vendors
ROAD_NAMES = {
    59: "100 Feet Road", 60: "Chinmaya Mission Hospital Road", 54: "80 Feet Road", 55: "Double Road",
    56: "12th Main Road", 57: "12th Main Road", 58: "HAL 2nd Stage Main Road",
    45: "Indiranagar 1st Stage Road", 48: "CMH Link Road", 49: "Jeevan Bhima Nagar Main Road",
    44: "Binnamangala 1st Stage Road", 52: "6th Main Road", 53: "Defence Colony Road",
}
STATIONS = [  # plate station rects in SVG order
    {"id": "swami-vivekananda-rd", "name": "Swami Vivekananda Road"},
    {"id": "indiranagar", "name": "Indiranagar"},
]
# district.py's station model: 130 m platforms, 96 m concourse, stairs to +-59.7 m, width +-15.4 m
STATION_CLEAR = (140.0, 35.0)
METRO_CLEAR = 6.0  # half-width kept free of buildings along the viaduct
LAKE_SHORE = 6.0  # district.py draws a 4.5 m muddy shore
PARK_EDGE = 2.5

# lots / houses
FRONT = (11.0, 16.0)
DEPTH = (15.0, 20.0)
MIN_FRONT = 7.5
MIN_DEPTH = 9.0
GAP_P = 0.1  # empty lots -> yards with trees
MAIN_ROAD_BAND_M = 28.0

LANDMARKS = [  # id, original plate px spot (kept as "point"), footprint at 1x (from blender/landmarks/<id>.py)
    {"id": "devfolio", "px": (1045, 190), "fp": (15.5, 13.0)},
    {"id": "mokobara", "px": (355, 1000), "fp": (12.0, 10.5)},
    {"id": "chumbak", "px": (455, 385), "fp": (11.5, 10.0)},
    {"id": "pixxel", "px": (1320, 548), "fp": (19.0, 16.0)},
    {"id": "kinara", "px": (835, 895), "fp": (14.4, 13.4)},
    {"id": "postman", "px": (1380, 1003), "fp": (18.0, 17.0)},
    # hotspots (real venues on / near 100 Feet Road): built at HOTSPOT_SCALE, footprints from their modules
    {"id": "toit", "px": (600, 420), "fp": (24.0, 22.0), "kind": "hotspot"},
    {"id": "mtr", "px": (560, 330), "fp": (14.0, 24.0), "kind": "hotspot"},
    {"id": "rameshwaram", "px": (1250, 850), "fp": (24.0, 27.0), "kind": "hotspot"},
    {"id": "paperandpie", "px": (1250, 930), "fp": (22.0, 22.0), "kind": "hotspot"},
    {"id": "araku", "px": (600, 480), "fp": (16.0, 22.0), "kind": "hotspot"},
]
HOTSPOT_SCALE = 1.8
HOTSPOT_SCALES = {"rameshwaram": 1.9, "paperandpie": 1.8, "mtr": 1.6, "toit": 1.4, "araku": 1.4}
# Largest set that still fits (2026-10-08 search): 2.0+ on the east side leaves Paper & Pie no spot, and
# the west frontage is depth-limited by 6th Main (Toit fails above 1.4 even with NUDGE_MAX 14).
LANDMARK_PAD = 3.0
# Hero offices are built at LANDMARK_SCALE x their module footprint (district.py LANDMARK_SCALE).
LANDMARK_SCALE = 3.0

# 100 Feet Road: the plate's widest N-S avenue (SVG path 59) is the showpiece street. All six hero
# offices line it, alternating sides, fronts facing it across a small forecourt; the frontage between
# them is a continuous wall of G+2..G+4 shops. Real 100 Feet Road is ~30 m between building lines.
AVENUE_PLATE_IDX = 59
AVENUE_NAME = "100 Feet Road"
AVENUE_W = 22.0  # kerb to kerb incl. the median: 2 x 10.1 m carriageways (three lanes each way)
AVENUE_MEDIAN_W = 1.8  # raised landscaped median with kerbs
AVENUE_FOOT_W = 4.0  # footpath per side -> 30 m between building lines
SIDE_SIGN = {"east": 1, "west": -1}
# (id, side, target s = metres along the avenue from its north end). West side is hemmed in by 6th Main
# Road ~60 m away, so it takes the shallow plots; the metro crossing + Indiranagar station (s ~230-340)
# and the park by the lake (east, s ~610-690) stay clear.
AVENUE_OFFICES = [
    ("chumbak", "west", 45), ("pixxel", "east", 170), ("mokobara", "west", 378),
    ("postman", "east", 525), ("kinara", "west", 636), ("devfolio", "east", 765),
    # hotspots keep the real north-to-south order on each side; placed after the offices, so those stay put.
    # Real venues: Rameshwaram + Paper & Pie (east), MTR, Toit, Araku (west).
    ("rameshwaram", "east", 350), ("paperandpie", "east", 430),
    ("mtr", "west", 105), ("toit", "west", 165), ("araku", "west", 215),
]
OFFICE_S_WINDOW = 45.0  # search +- this around the target
HOTSPOT_S_WINDOW = 120.0  # hotspots may drift further to find a free stretch of frontage
FORECOURTS = (6.0, 5.0, 4.0)  # front of the building to the building line, preferred first
PLOT_SIDE_PAD = 4.0  # plot margin beside and behind the building (kept free of houses)
PLOT_BACK_PAD = 3.0
OFFICE_GAP = 6.0
MERGEABLE = {"residential", "living_street"}  # road links that may be dropped under a plot
NUDGE_CLASSES = {"tertiary"}  # parallel streets behind a plot that may be pushed back a little
NUDGE_MAX = 6.0
NUDGE_CLEAR = 1.2  # building back to the nudged street's footpath
NUDGE_FALL = 70.0
FRONTAGE_W = (8.0, 13.0)
FRONTAGE_D = (13.0, 18.0)
FRONTAGE_LEVELS = ((3, 4, 5), (4, 5, 3))  # G+2..G+4, weights
FRONTAGE_GAP = 0.35
FRONTAGE_ROAD_CLEAR = 1.0
FRONTAGE_OFFICE_CLEAR = 1.5
TEMPLE_NAMES = ["Sri Ganesha Temple", "Sri Anjaneya Temple", "Sri Muneshwara Swamy Temple",
                "Sri Kannika Parameshwari Temple", "Sri Annamma Devi Temple", "Sri Rama Mandira"]


# ------------------------------------------------------------- helpers ---
def to_m(px, py):
    return ((px - PLATE_PX / 2) * M_PER_PX, (PLATE_PX / 2 - py) * M_PER_PX)


def unproject(x, y):
    return (ORIGIN[0] + y / M_PER_DEG_LAT, ORIGIN[1] + x / M_PER_DEG_LON)


def rnd(pts, nd=2):
    return [[round(x, nd), round(y, nd)] for x, y in pts]


def facing(dx, dy):
    """Rotation (deg) turning local front (-y) towards (dx, dy) -- district.py's convention."""
    return math.degrees(math.atan2(dx, -dy))


def oriented_rect(cx, cy, rot, w, d, pad=0.0):
    t = math.radians(rot)
    ca, sa = math.cos(t), math.sin(t)
    hw, hd = w / 2 + pad, d / 2 + pad
    return Polygon([(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))])


def quad(o, e, n, f, d):
    """Lot rectangle: front edge from o along e (length f), depth d along n."""
    return Polygon([(o[0], o[1]), (o[0] + e[0] * f, o[1] + e[1] * f),
                    (o[0] + e[0] * f + n[0] * d, o[1] + e[1] * f + n[1] * d), (o[0] + n[0] * d, o[1] + n[1] * d)])


def local_poly(o, e, n, pts):
    return Polygon([(o[0] + e[0] * u + n[0] * v, o[1] + e[1] * u + n[1] * v) for u, v in pts])


def parts(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"] + \
        [p for g in getattr(geom, "geoms", []) if g.geom_type in ("MultiPolygon", "GeometryCollection") for p in parts(g)]


def insert_points(coords, pts, line):
    """Insert junction points into a polyline at their positions along it."""
    if not pts:
        return coords
    cum = [0.0]
    for a, b in zip(coords, coords[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    items = [(c, tuple(p)) for c, p in zip(cum, coords)]
    for p in pts:
        s = line.project(Point(p))
        if any(math.dist(p, q) < 0.05 for _, q in items):
            continue
        items.append((s, tuple(p)))
    items.sort(key=lambda t: t[0])
    return [p for _, p in items]


# ----------------------------------------------------------------- SVG ---
def parse_svg(text):
    out = {"paths": [], "circles": [], "polygons": [], "stations": []}
    for i, m in enumerate(re.finditer(r'<path d="([^"]+)" stroke="([^"]+)" stroke-width="([\d.]+)"', text)):
        pts = [tuple(map(float, p.split(","))) for p in re.findall(r"(-?[\d.]+,-?[\d.]+)", m.group(1))]
        out["paths"].append({"idx": i, "pts": pts, "stroke": m.group(2), "width": float(m.group(3))})
    for m in re.finditer(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="([^"]+)"', text):
        out["circles"].append({"c": (float(m.group(1)), float(m.group(2))), "r": float(m.group(3)), "fill": m.group(4)})
    for m in re.finditer(r'<polygon points="([^"]+)" fill="([^"]+)"', text):
        pts = [tuple(map(float, p.split(","))) for p in m.group(1).split()]
        out["polygons"].append({"pts": pts, "fill": m.group(2)})
    for m in re.finditer(r'<g transform="translate\(([-\d.]+),([-\d.]+)\) rotate\(([-\d.]+)\)"><rect x="([-\d.]+)" '
                         r'y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"', text):
        out["stations"].append({"c": (float(m.group(1)), float(m.group(2))), "rot": float(m.group(3)),
                                "w": float(m.group(6)), "h": float(m.group(7))})
    return out


# --------------------------------------------------------------- roads ---
def build_roads(svg, square):
    raw = []
    metro_px = []
    for p in svg["paths"]:
        if p["stroke"] == METRO_COLOR:
            metro_px.append(p["pts"])
            continue
        if p["stroke"] != ROAD_COLOR:
            continue
        cls, width = ROAD_CLASS[min(ROAD_CLASS, key=lambda k: abs(k - p["width"]))]
        pts = [to_m(*q) for q in p["pts"]]
        raw.append({"idx": p["idx"], "cls": cls, "width": width, "name": ROAD_NAMES.get(p["idx"]), "pts": pts})

    # snap free ends onto the road they stop at (not ends on the map edge)
    lines = [LineString(r["pts"]) for r in raw]
    edge = square.exterior
    for i, r in enumerate(raw):
        for end in (0, -1):
            p = Point(r["pts"][end])
            if edge.distance(p) < 1.0:
                continue
            best = (SNAP_M, None)
            for j, ln in enumerate(lines):
                if j == i:
                    continue
                d = ln.distance(p)
                if d < best[0]:
                    best = (d, j)
            if best[1] is None or best[0] < 0.05:
                continue
            q = lines[best[1]].interpolate(lines[best[1]].project(p))
            if end == 0:
                r["pts"].insert(0, (q.x, q.y))
            else:
                r["pts"].append((q.x, q.y))
        lines[i] = LineString(r["pts"])

    # clip to the square, then share junction vertices so district.py sees the junctions
    for r in raw:
        clipped = LineString(r["pts"]).intersection(square)
        pieces = [g for g in getattr(clipped, "geoms", [clipped]) if g.geom_type == "LineString" and g.length > 1]
        r["pieces"] = [list(g.coords) for g in pieces]
    flat = [(r, k) for r in raw for k in range(len(r["pieces"]))]
    geoms = [LineString(r["pieces"][k]) for r, k in flat]
    extra = defaultdict(list)
    junctions = []
    for a in range(len(flat)):
        for b in range(a + 1, len(flat)):
            if not geoms[a].intersects(geoms[b]):
                continue
            inter = geoms[a].intersection(geoms[b])
            pts = [inter] if inter.geom_type == "Point" else [g for g in getattr(inter, "geoms", []) if g.geom_type == "Point"]
            for p in pts:
                xy = (round(p.x, 2), round(p.y, 2))
                extra[a].append(xy)
                extra[b].append(xy)
                junctions.append((xy, flat[a][0], flat[b][0]))
    roads = []
    for k, ((r, piece), g) in enumerate(zip(flat, geoms)):
        pts = insert_points([(round(x, 2), round(y, 2)) for x, y in r["pieces"][piece]], extra[k], g)
        roads.append({"id": 700000 + r["idx"] * 10 + piece, "cls": r["cls"], "name": r["name"], "width": r["width"],
                      "oneway": False, "bridge": False, "layer": 0, "pts": rnd(pts), "plate_idx": r["idx"]})
    metro = []
    for pts in metro_px:
        clipped = LineString([to_m(*q) for q in pts]).intersection(square)
        for g in getattr(clipped, "geoms", [clipped]):
            if g.geom_type == "LineString" and g.length > 1:
                metro.append(list(g.coords))
    return roads, junctions, metro


# -------------------------------------------------------------- avenue ---
def road_buffer(road, line=None):
    return (line or LineString(road["pts"])).buffer(road["width"] / 2 + foot_w(road), quad_segs=4)


def foot_w(road):
    return road.get("foot_w") or FOOT[road["cls"]]


def road_links(k, roads):
    """Junction-to-junction intervals (s0, s1) along roads[k] (the ends count as junctions)."""
    line = LineString(roads[k]["pts"])
    cuts = [0.0, line.length]
    for j, other in enumerate(roads):
        if j == k:
            continue
        inter = line.intersection(LineString(other["pts"]))
        if inter.is_empty:
            continue
        pts = [inter] if inter.geom_type == "Point" else [g for g in getattr(inter, "geoms", []) if g.geom_type == "Point"]
        cuts += [line.project(q) for q in pts]
    cuts.sort()
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a > 1.0:
            out.append((a, b))
    return out


def cut_links(road, spans):
    """The road with the stretches in `spans` [(s0, s1), ...] removed: its remaining pieces
    (dict copies; the first keeps the id, the others get id + 5, + 6, ...)."""
    line = LineString(road["pts"])
    keep, at = [], 0.0
    for s0, s1 in sorted(spans):
        keep.append((at, s0))
        at = s1
    keep.append((at, line.length))
    out = []
    for a, b in keep:
        if b - a < 3.0:
            continue
        piece = dict(road, pts=rnd(list(substring(line, a, b).coords)))
        piece["id"] = road["id"] + (4 + len(out) if out else 0)
        out.append(piece)
    return out


def local_rect(cx, cy, rot, u0, v0, u1, v1):
    """Rectangle [u0, u1] x [v0, v1] in the frame of a plot centred at (cx, cy) turned by rot (front = local -y)."""
    t = math.radians(rot)
    ca, sa = math.cos(t), math.sin(t)
    return Polygon([(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))])


class Avenue:
    """Frame along 100 Feet Road: s = metres from its north end, side +1 = east (left of southward travel)."""

    def __init__(self, road):
        self.road = road
        self.line = LineString(road["pts"])
        self.length = self.line.length
        self.kerb = road["width"] / 2 + road["foot_w"]  # building line: the back of the footpath
        self.buffer = self.line.buffer(self.kerb, quad_segs=4)

    def point(self, s):
        p = self.line.interpolate(min(max(s, 0.0), self.length))
        return p.x, p.y

    def normal(self, s0, side, s1=None):
        """Unit normal towards `side` of the chord s0..s1 (default: a 4 m chord around s0)."""
        if s1 is None:
            s0, s1 = s0 - 2.0, s0 + 2.0
        a, b = self.point(max(0.0, s0)), self.point(min(self.length, s1))
        n = math.dist(a, b) or 1.0
        return -(b[1] - a[1]) / n * side, (b[0] - a[0]) / n * side

    def to_sa(self, x, y):
        """(s, signed east offset) of a point."""
        s = self.line.project(Point(x, y))
        px, py = self.point(s)
        nx, ny = self.normal(s, 1)
        return s, (x - px) * nx + (y - py) * ny


def setup_avenue(roads):
    pieces = [r for r in roads if r["plate_idx"] == AVENUE_PLATE_IDX]
    if len(pieces) != 1:
        raise RuntimeError(f"expected one 100 Feet Road piece, got {len(pieces)}")
    road = pieces[0]
    road.update(name=AVENUE_NAME, width=AVENUE_W, median_w=AVENUE_MEDIAN_W, foot_w=AVENUE_FOOT_W, avenue=True)
    return Avenue(road)


def lm_scale(lm):
    return HOTSPOT_SCALES.get(lm["id"], HOTSPOT_SCALE) if lm.get("kind") == "hotspot" else LANDMARK_SCALE


def office_plot(av, fp, side, s, fc, scale=LANDMARK_SCALE):
    """Building rect, plot zone (building + side/back pads + forecourt up to the building line) and rot
    for an office centred at s on `side`, its front facing the avenue across a forecourt of fc m."""
    w, d = fp[0] * scale, fp[1] * scale
    nx, ny = av.normal(s - w / 2, side, s + w / 2)
    px, py = av.point(s)
    off = av.kerb + fc + d / 2
    cx, cy = px + nx * off, py + ny * off
    rot = facing(-nx, -ny)
    bld = oriented_rect(cx, cy, rot, w, d)
    zone = local_rect(cx, cy, rot, -w / 2 - PLOT_SIDE_PAD, -d / 2 - fc - 2.0, w / 2 + PLOT_SIDE_PAD, d / 2 + PLOT_BACK_PAD)
    zone = max(parts(zone.difference(av.buffer)), key=lambda g: g.area)
    return {"xy": (cx, cy), "rot": rot, "bld": bld, "zone": zone, "w": w, "d": d}


def needed_push(av, bld, side, road):
    """How far (m) `road` must move away from the avenue on `side` so its footpath clears the building
    `bld` by NUDGE_CLEAR (0 if it already does). The plot's back pad may then end at that footpath."""
    sa = [av.to_sa(*p) for p in bld.exterior.coords]
    s0, s1 = min(s for s, _ in sa), max(s for s, _ in sa)
    back = max(a * side for _, a in sa)
    clear = road["width"] / 2 + foot_w(road) + NUDGE_CLEAR
    need = 0.0
    for x, y in road["pts"]:
        s, a = av.to_sa(x, y)
        if s0 - PLOT_SIDE_PAD <= s <= s1 + PLOT_SIDE_PAD and a * side > 0:
            need = max(need, back + clear - a * side)
    return need


def place_offices(av, roads, fixed, square):
    """Line the avenue with the hero offices (AVENUE_OFFICES order), fronts facing it across a forecourt.
    Minor-road links under a plot are dropped; a tertiary street running behind a plot may be nudged
    back by up to NUDGE_MAX m. Returns (placed, zones, roads, nudges)."""
    inside = square.buffer(-0.5)
    fps = {lm["id"]: lm for lm in LANDMARKS}
    placed, zones, nudges = [], [], []
    for lm_id, side_name, target in AVENUE_OFFICES:
        lm, side = fps[lm_id], SIDE_SIGN[side_name]
        others = [r for r in roads if r is not av.road]
        nudgeable = [r for r in others if r["cls"] in NUDGE_CLASSES and not LineString(r["pts"]).intersects(av.buffer)]
        hard = unary_union([fixed] + [road_buffer(r) for r in others if r["cls"] not in MERGEABLE and r not in nudgeable])
        soft = []
        for k, r in enumerate(roads):
            if r["cls"] not in MERGEABLE:
                continue
            line = LineString(r["pts"])
            for s0, s1 in road_links(k, roads):
                seg = substring(line, s0, s1)
                soft.append((k, s0, s1, seg.buffer(r["width"] / 2 + foot_w(r), quad_segs=2), seg.length))
        taken = unary_union(zones).buffer(OFFICE_GAP) if zones else Polygon()
        best = None
        window = int(HOTSPOT_S_WINDOW if lm.get("kind") == "hotspot" else OFFICE_S_WINDOW)
        for step in range(-window, window + 1):
            s = target + step
            for fc in FORECOURTS:
                plot = office_plot(av, lm["fp"], side, s, fc, lm_scale(lm))
                zone = plot["zone"]
                if not inside.contains(zone) or zone.intersects(hard) or zone.intersects(taken):
                    continue
                if plot["bld"].distance(av.line) - av.kerb < min(FORECOURTS) - 0.3:
                    continue
                push, pushed = 0.0, []
                for r in nudgeable:
                    if road_buffer(r).intersects(zone):
                        p = needed_push(av, plot["bld"], side, r)
                        push = max(push, p)
                        pushed.append(r["id"])
                if push > NUDGE_MAX:
                    continue
                drop = [(k, s0, s1, n) for k, s0, s1, g, n in soft if g.intersects(zone)]
                score = abs(step) + 0.12 * sum(n for *_, n in drop) + 6 * push + 4 * (FORECOURTS[0] - fc)
                if best is None or score < best["score"]:
                    best = dict(plot, score=score, s=s, fc=fc, drop=drop, push=push, pushed=pushed)
        if best is None:
            raise RuntimeError(f"no spot on {AVENUE_NAME} for {lm_id} ({side_name}, s~{target})")
        by_road = defaultdict(list)
        removed = []
        for k, s0, s1, _ in best["drop"]:
            by_road[k].append((s0, s1))
            removed.append({"id": roads[k]["id"], "cls": roads[k]["cls"], "from": round(s0, 1), "to": round(s1, 1)})
        new_roads = []
        for k, r in enumerate(roads):
            new_roads += cut_links(r, by_road[k]) if k in by_road else [r]
        roads = new_roads
        if best["push"] > 0:
            sa = [av.to_sa(*p) for p in best["zone"].exterior.coords]
            nudges.append({"side": side, "push": best["push"] + 0.4, "s0": min(s for s, _ in sa), "s1": max(s for s, _ in sa),
                           "a0": av.kerb + 2.0, "a1": max(a * side for _, a in sa), "roads": best["pushed"]})
        zones.append(best["zone"])
        print(f"placed {lm_id} {side_name} s={best['s']:.0f} (target {target})")
        placed.append({"lm": lm, "side": side_name, "s": best["s"], "xy": best["xy"], "rot": best["rot"],
                       "scale": lm_scale(lm), "forecourt": best["fc"],
                       "zone": best["zone"], "bld": best["bld"], "removed_roads": removed, "push": best["push"]})
    return placed, zones, roads, nudges


def nudge_field(av, nudges):
    """Smooth displacement: everything beyond a plot's building-line margin on its side moves outwards by
    up to `push` (full weight past the plot's back, cosine fall-off NUDGE_FALL m beyond its ends)."""
    def shift(x, y):
        s, a = av.to_sa(x, y)
        dx = dy = 0.0
        for nd in nudges:
            sa = a * nd["side"]
            e = max(0.0, nd["s0"] - s, s - nd["s1"])
            if sa <= nd["a0"] or e >= NUDGE_FALL:
                continue
            k = nd["push"] * min(1.0, (sa - nd["a0"]) / (nd["a1"] - nd["a0"])) * 0.5 * (1 + math.cos(math.pi * e / NUDGE_FALL))
            nx, ny = av.normal(s, nd["side"])
            dx += nx * k
            dy += ny * k
        return round(x + dx, 2), round(y + dy, 2)
    return shift


def frontage_quad(av, side, s, f, d):
    """Shop lot on the building line from s to s + f, d deep, following the avenue's curve."""
    a, b = av.point(s), av.point(s + f)
    na, nb = av.normal(s, side), av.normal(s + f, side)
    k = av.kerb + 0.15
    return Polygon([(a[0] + na[0] * k, a[1] + na[1] * k), (b[0] + nb[0] * k, b[1] + nb[1] * k),
                    (b[0] + nb[0] * (k + d), b[1] + nb[1] * (k + d)), (a[0] + na[0] * (k + d), a[1] + na[1] * (k + d))])


def avenue_frontage(av, obstacles, inside, rng):
    """A continuous street wall of G+2..G+4 shops on both building lines, wherever the frontage is free."""
    out = []
    shapely.prepare(obstacles)
    for side in (1, -1):
        s = 0.0
        while s < av.length - 5:
            f, d = rng.uniform(*FRONTAGE_W), rng.uniform(*FRONTAGE_D)
            for ff in (f, 0.7 * f, 6.0):
                if s + ff > av.length:
                    continue
                q = frontage_quad(av, side, s, ff, d)
                if inside.contains(q) and not obstacles.intersects(q):
                    nx, ny = av.normal(s + ff / 2, side)
                    out.append({"poly": q, "side": "east" if side > 0 else "west", "rot": facing(-nx, -ny)})
                    s += ff + FRONTAGE_GAP
                    break
            else:
                s += 1.0
    return out


# ----------------------------------------------------------------- lots ---
def fat(poly, min_side):
    if poly.is_empty or poly.geom_type != "Polygon":
        return False
    c = list(poly.minimum_rotated_rectangle.exterior.coords)
    w, h = math.dist(c[0], c[1]), math.dist(c[1], c[2])
    return min(w, h) >= min_side and poly.area >= 0.62 * w * h


def ring_lots(poly, rng, occupied, edge_facing, depth_mid):
    """One ring of lots along every edge of `poly` (longest edge first), each lot = frontage
    quad clipped to the polygon and to the lots already placed, so corners and odd angles fill."""
    lots = []
    coords = list(orient(poly, 1.0).exterior.coords)
    edges = [(math.dist(a, b), a, b) for a, b in zip(coords, coords[1:]) if math.dist(a, b) >= 4.0]
    edges.sort(key=lambda t: -t[0])
    for length, a, b in edges:
        ex, ey = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        e, n = (ex, ey), (-ey, ex)  # CCW exterior -> inward normal is to the left
        count = max(1, round(length / rng.uniform(*FRONT)))
        widths = [rng.uniform(0.8, 1.2) for _ in range(count)]
        scale = length / sum(widths)
        s = 0.0
        for w in widths:
            f = w * scale
            d = depth_mid + rng.uniform(-1.8, 1.8)
            o = (a[0] + ex * s, a[1] + ey * s)
            s += f
            q = quad(o, e, n, f, d).intersection(poly)
            near = [g for g in occupied if g.intersects(q)]
            if near:
                q = q.difference(unary_union(near))
            q = max(parts(q), key=lambda g: g.area, default=Polygon())
            if q.is_empty or q.area < 42 or not fat(q, 5.0):
                continue
            occupied.append(q)
            lots.append({"poly": q, "o": o, "e": e, "n": n, "f": f, "d": d, "edge": edge_facing})
    return lots


def block_lots(block, rng):
    """Concentric rings of lots until the block core is too small (real blocks are 2-4 lots deep)."""
    lots, occupied = [], []
    todo = [(block, True, 0)]
    while todo:
        poly, edge_facing, level = todo.pop(0)
        depth_mid = rng.uniform(*DEPTH)
        lots += ring_lots(poly, rng, occupied, edge_facing, depth_mid)
        if level >= 4:
            continue
        core = poly.buffer(-(depth_mid + rng.uniform(-0.5, 1.0)), join_style="mitre")
        for part in parts(core):
            if part.area > 70 and fat(part.buffer(0), 6.0) or part.area > 400:
                todo.append((part.simplify(0.3), False, level + 1))
    return lots


def footprint(lot, rng):
    """The lot, trimmed by small setbacks (lot-local u along the front, v into the lot); some L-shapes."""
    f, d = lot["f"], lot["d"]
    front = rng.uniform(0.9, 2.3) if lot["edge"] else rng.uniform(0.4, 1.2)
    side_l, side_r = rng.uniform(0.25, 0.8), rng.uniform(0.25, 0.8)
    back = rng.uniform(0.4, 1.8)
    u0, u1 = side_l, f - side_r
    v0, v1 = front, d - back
    if u1 - u0 < 4.5 or v1 - v0 < 5.0:
        return None
    o, e, n = lot["o"], lot["e"], lot["n"]
    big = 60.0  # clipped corner lots: trim only the front and keep a small all-round inset
    trim = local_poly(o, e, n, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    fp = lot["poly"].intersection(trim) if lot["poly"].area > 0.93 * f * d else \
        lot["poly"].buffer(-rng.uniform(0.3, 0.7), join_style="mitre").intersection(
            local_poly(o, e, n, [(-big, v0), (f + big, v0), (f + big, v1 + big), (-big, v1 + big)]))
    fp = max(parts(fp), key=lambda g: g.area, default=Polygon())
    if fp.is_empty:
        return None
    if rng.random() < 0.25 and u1 - u0 > 8 and v1 - v0 > 10:
        cu = rng.uniform(0.3, 0.45) * (u1 - u0)
        cv = rng.uniform(0.3, 0.45) * (v1 - v0)
        notch = [(u1 - cu, v1 - cv), (u1 + 1, v1 - cv), (u1 + 1, v1 + 1), (u1 - cu, v1 + 1)] if rng.random() < 0.5 else \
            [(u0 - 1, v1 - cv), (u0 + cu, v1 - cv), (u0 + cu, v1 + 1), (u0 - 1, v1 + 1)]
        fp = fp.difference(local_poly(o, e, n, notch))
        fp = max(parts(fp), key=lambda g: g.area, default=Polygon())
    fp = fp.simplify(0.25)
    if fp.is_empty or fp.geom_type != "Polygon" or fp.area < 40 or not fat(fp, 4.5) and fp.area < 90:
        return None
    return fp


def pick_levels(rng, main_road):
    if main_road:  # G+2 .. G+5
        return rng.choices((3, 4, 5, 6), weights=(3, 5, 4, 1))[0]
    return rng.choices((2, 3, 4, 5), weights=(2, 5, 4, 1.4))[0]  # G+1 .. G+4, mostly G+2/G+3


# ---------------------------------------------------------------- main ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", default=str(Path(__file__).resolve().parent / "plate_b_plan.svg"))
    ap.add_argument("--out", default="~/indiranagar/plate/plate_b.json")
    ap.add_argument("--preview", default=None, help="optional PNG: 2D plan of the result over the plate")
    args = ap.parse_args()
    rng = random.Random(SEED)
    svg = parse_svg(Path(args.svg).expanduser().read_text())
    square = sbox(-HALF, -HALF, HALF, HALF)

    roads, junctions, metro_lines = build_roads(svg, square)

    # ---- water, parks
    water, parks = [], []
    for i, pg in enumerate(p for p in svg["polygons"] if p["fill"] == LAKE_FILL):
        poly = orient(Polygon([to_m(*q) for q in pg["pts"]]).buffer(0).intersection(square), 1.0)
        for k, part in enumerate(parts(poly)):
            water.append({"id": 800000 + i * 10 + k, "ring": rnd(list(part.exterior.coords)[:-1]),
                          "name": ("Kere" if part.area < 20000 else "Plate Lake") if i else "Kalyani Kere",
                          "kind": "lake", "area": round(part.area, 1)})
    for i, c in enumerate(sorted((c for c in svg["circles"] if c["fill"] == PARK_FILL), key=lambda c: (c["c"][1], c["c"][0]))):
        cx, cy = to_m(*c["c"])
        poly = orient(Point(cx, cy).buffer(c["r"] * M_PER_PX, quad_segs=16).intersection(square), 1.0)
        parks.append({"id": 810000 + i, "kind": "park", "name": f"Park {i + 1}",
                      "ring": rnd(list(poly.exterior.coords)[:-1]), "area": round(poly.area, 1)})
    lake_u = unary_union([Polygon(w["ring"]) for w in water])
    park_u = unary_union([Polygon(p["ring"]) for p in parks])

    # ---- metro + stations
    metro_u = unary_union([LineString(ln).buffer(METRO_CLEAR) for ln in metro_lines])
    stations, station_zones = [], []
    for st, rect in zip(STATIONS, svg["stations"]):
        p = Point(*to_m(*rect["c"]))
        best = (float("inf"), None, 0.0)
        for ln in metro_lines:
            g = LineString(ln)
            s = g.project(p)
            q = g.interpolate(s)
            a, b = g.interpolate(max(0, s - 1)), g.interpolate(min(g.length, s + 1))
            d = q.distance(p)
            if d < best[0]:
                best = (d, q, math.degrees(math.atan2(b.y - a.y, b.x - a.x)))
        q = best[1] or p
        heading = best[2]  # the plate's rect: rotate(140.14) in y-down px == -140.14 deg here, i.e. same axis
        stations.append({"id": st["id"], "name": st["name"], "xy": [round(q.x, 2), round(q.y, 2)],
                         "osm_xy": [round(p.x, 2), round(p.y, 2)], "heading": round(heading, 1),
                         "plate_length": round(rect["w"] * M_PER_PX, 1), "plate_rot_svg": rect["rot"]})
        station_zones.append(oriented_rect(q.x, q.y, heading + 90, STATION_CLEAR[1], STATION_CLEAR[0]))
    station_u = unary_union(station_zones)

    # ---- 100 Feet Road + the hero offices lining it
    fixed = unary_union([metro_u, station_u, lake_u.buffer(LAKE_SHORE), park_u.buffer(PARK_EDGE)])
    av = setup_avenue(roads)
    placed, zones, roads, nudges = place_offices(av, roads, fixed, square)
    if nudges:
        shift = nudge_field(av, nudges)
        for r in roads:
            if r is not av.road:
                r["pts"] = [list(shift(x, y)) for x, y in r["pts"]]
        junctions = [(shift(*xy), ra, rb) for xy, ra, rb in junctions]
    road_lines = [LineString(r["pts"]) for r in roads]
    road_cut = unary_union([road_buffer(r, ln) for r, ln in zip(roads, road_lines)])
    big_lines = [ln for r, ln in zip(roads, road_lines) if r["cls"] in BIG]
    big_tree = STRtree(big_lines)
    blockers = unary_union([road_cut, fixed])
    others_cut = unary_union([road_buffer(r, ln) for r, ln in zip(roads, road_lines) if r is not av.road])
    for k, pl in enumerate(placed):  # a nudged street may take the back pad, never the building
        clash = pl["bld"].buffer(1.0, join_style="mitre").intersection(unary_union([others_cut, fixed])).area
        if clash > 0.5:
            print(f"WARNING: {pl['lm']['id']} building overlaps roads/metro/water by {clash:.1f} m2")
        pl["zone"] = zones[k] = max(parts(pl["zone"].difference(others_cut)), key=lambda g: g.area)
    landmarks = []
    for pl in placed:
        lm, (cx, cy) = pl["lm"], pl["xy"]
        fx, fy = math.sin(math.radians(pl["rot"])), -math.cos(math.radians(pl["rot"]))
        entry = {
            "id": lm["id"], "xy": [round(cx, 2), round(cy, 2)], "point": rnd([to_m(*lm["px"])])[0],
            "plate_px": list(lm["px"]), "rot": round((pl["rot"] + 180) % 360 - 180, 1), "osm_building": None,
            "plot": [round(lm["fp"][0] + 2 * LANDMARK_PAD, 1), round(lm["fp"][1] + 2 * LANDMARK_PAD, 1)],
            "road": AVENUE_NAME, "road_dist": round(av.line.distance(Point(cx, cy)), 1),
            "forecourt": round(pl["forecourt"], 1), "block_area": round(pl["zone"].area),
            "removed_roads": pl["removed_roads"], "remove_buildings": [],
            "side": pl["side"], "avenue_s": round(pl["s"], 1), "front": [round(fx, 4), round(fy, 4)],
            "zone": rnd(list(orient(pl["zone"], 1.0).exterior.coords)[:-1], 1),
        }
        if lm.get("kind") == "hotspot":
            entry["kind"] = "hotspot"
        entry["scale"] = round(pl["scale"], 2)  # always explicit, so district.py never falls back to its own default
        landmarks.append(entry)
    landmark_u = unary_union(zones)

    # ---- the avenue's street wall: shops right at the footpath between the offices
    inside = square.buffer(-0.5)
    frontage = avenue_frontage(av, unary_union([others_cut.buffer(FRONTAGE_ROAD_CLEAR), fixed,
                                                landmark_u.buffer(FRONTAGE_OFFICE_CLEAR)]), inside, rng)
    frontage_u = unary_union([f["poly"] for f in frontage]) if frontage else Polygon()

    # ---- blocks -> lots -> buildings
    free = square.buffer(-0.5).difference(unary_union([blockers, landmark_u, frontage_u.buffer(1.0)]))
    blocks = sorted((b for b in parts(free) if b.area > 60), key=lambda b: (round(b.centroid.y), round(b.centroid.x)))
    buildings, lots_all, hints_trees, leftovers = [], [], [], []
    bid = 900000000
    for k, fr in enumerate(frontage):
        levels = rng.choices(*FRONTAGE_LEVELS)[0]
        buildings.append({"id": 950000000 + k, "ring": rnd(list(orient(fr["poly"], 1.0).exterior.coords)[:-1]),
                          "levels": levels, "tagged_levels": False, "type": "commercial_frontage", "name": None,
                          "main_road": True, "area": round(fr["poly"].area, 1), "avenue_side": fr["side"],
                          "front_rot": round(fr["rot"], 1)})
    for block in blocks:
        blk = block.simplify(0.4)
        if blk.geom_type != "Polygon" or not blk.is_valid:
            blk = block
        lots = block_lots(blk, rng)
        used = unary_union([lt["poly"] for lt in lots]) if lots else Polygon()
        for g in parts(blk.difference(used.buffer(0.2))):
            if g.area > 30:
                leftovers.append(g)
        for lt in lots:
            lots_all.append(lt)
            if rng.random() < GAP_P:
                lt["gap"] = True
                c = lt["poly"].centroid
                for _ in range(rng.randint(1, 3)):
                    hints_trees.append((c.x + rng.uniform(-3, 3), c.y + rng.uniform(-3, 3)))
                continue
            fp = footprint(lt, rng)
            if fp is None:
                continue
            c = fp.centroid
            d = min((big_lines[i].distance(c) for i in big_tree.query(c.buffer(MAIN_ROAD_BAND_M + 40))), default=1e9)
            main_road = d < MAIN_ROAD_BAND_M + math.sqrt(fp.area) / 2
            levels = pick_levels(rng, main_road)
            if main_road:
                btype = rng.choices(("yes", "commercial", "retail", "apartments"), weights=(5, 3, 2, 1))[0]
            else:
                btype = rng.choices(("yes", "house", "residential", "apartments"), weights=(5, 3, 2, 1))[0]
            bid += 1
            lt["bid"] = bid
            buildings.append({"id": bid, "ring": rnd(list(orient(fp, 1.0).exterior.coords)[:-1]), "levels": levels,
                              "tagged_levels": False, "type": btype, "name": None, "main_road": main_road,
                              "area": round(fp.area, 1)})
    by_id = {b["id"]: b for b in buildings}
    for entry, zone in zip(landmarks, zones):
        entry["remove_buildings"] = [b["id"] for b in buildings if zone.intersects(Polygon(b["ring"]).centroid)]

    # ---- temples: a few lots near junctions become temple plots
    jpts = [j[0] for j in junctions if j[1]["cls"] not in ("living_street",) and j[2]["cls"] not in ("living_street",)]
    rng.shuffle(jpts)
    temples = []
    for jx, jy in jpts:
        if len(temples) >= 5:
            break
        if any(math.dist((jx, jy), t["xy"]) < 150 for t in temples):
            continue
        if landmark_u.distance(Point(jx, jy)) < 40 or station_u.distance(Point(jx, jy)) < 20:
            continue
        cands = [lt for lt in lots_all if lt.get("bid") in by_id and lt["edge"] and lt["poly"].distance(Point(jx, jy)) < 16]
        if not cands:
            continue
        lt = min(cands, key=lambda lt: lt["poly"].centroid.distance(Point(jx, jy)))
        large = len(temples) < 2 and lt["f"] >= 12.5 and lt["d"] >= 16.5
        del by_id[lt["bid"]]
        o, e, n = lt["o"], lt["e"], lt["n"]
        if large:
            ring_poly = local_poly(o, e, n, [(0.3, 0.3), (lt["f"] - 0.3, 0.3), (lt["f"] - 0.3, lt["d"] - 0.3), (0.3, lt["d"] - 0.3)])
        else:  # roadside shrine at the lot front, the rest is a yard
            u = lt["f"] / 2
            ring_poly = local_poly(o, e, n, [(u - 3.2, 0.6), (u + 3.2, 0.6), (u + 3.2, 6.8), (u - 3.2, 6.8)])
            hints_trees.append(tuple(local_poly(o, e, n, [(u - 1, 9), (u + 1, 9), (u + 1, 11), (u - 1, 11)]).centroid.coords[0]))
        c = ring_poly.centroid
        temples.append({"id": 850000 + len(temples), "osm_type": "way", "name": TEMPLE_NAMES[len(temples)],
                        "xy": [round(c.x, 2), round(c.y, 2)], "ring": rnd(list(orient(ring_poly, 1.0).exterior.coords)[:-1]),
                        "area": round(ring_poly.area, 1), "is_building": False, "rot": round(facing(-n[0], -n[1]), 1)})
    buildings = [b for b in buildings if b["id"] in by_id]

    # ---- street-life hints
    for g in leftovers:
        k = 1 + int(g.area > 120) + int(g.area > 300)
        for _ in range(k):
            p = g.representative_point() if k == 1 else Point(rng.uniform(g.bounds[0], g.bounds[2]), rng.uniform(g.bounds[1], g.bounds[3]))
            if g.contains(p):
                hints_trees.append((p.x, p.y))
    signals, seen = [], []
    for xy, ra, rb in junctions:
        classes = {ra["cls"], rb["cls"]}
        if classes & BIG and classes <= {"primary", "secondary", "tertiary"}:
            if all(math.dist(xy, s) > 20 for s in seen):
                seen.append(xy)
                signals.append([round(xy[0], 1), round(xy[1], 1)])
    jall = [j[0] for j in junctions if "living_street" not in (j[1]["cls"], j[2]["cls"])]
    bus_stops, cafes = [], []
    for r, ln in zip(roads, road_lines):
        if r["cls"] not in BIG:
            continue
        s = rng.uniform(40, 120)
        while s < ln.length - 20:
            p = ln.interpolate(s)
            if all(math.dist((p.x, p.y), j) > 18 for j in jall):
                q = ln.interpolate(min(ln.length, s + 1))
                ex, ey = q.x - p.x, q.y - p.y
                n = math.hypot(ex, ey) or 1
                side = rng.choice((-1, 1))
                off = r["width"] / 2 + foot_w(r) * 0.5
                bx, by = p.x - ey / n * off * side, p.y + ex / n * off * side
                if not metro_u.contains(Point(bx, by)):
                    bus_stops.append({"xy": [round(bx, 1), round(by, 1)], "name": f"{r['name'] or 'Plate'} Bus Stop"})
            s += rng.uniform(130, 190)
    shops = [b for b in buildings if b["main_road"]]
    rng.shuffle(shops)
    for b in shops[:36]:
        c = Polygon(b["ring"]).centroid
        cafes.append({"xy": [round(c.x, 1), round(c.y, 1)], "kind": rng.choice(("cafe", "restaurant", "fast_food")),
                      "name": None})

    out = {
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bbox": dict(zip(("south", "west"), unproject(-HALF, -HALF))) | dict(zip(("north", "east"), unproject(HALF, HALF))),
        "extent": {"xmin": -HALF, "ymin": -HALF, "xmax": HALF, "ymax": HALF},
        "floor_h": FLOOR_H,
        "source": {"plate": "PLATE B — PLAN (Paper upliftingblrmap)", "m_per_px": M_PER_PX, "seed": SEED},
        "roads": roads,
        "buildings": buildings,
        "water": water,
        "waterways": [],
        "parks": parks,
        "metro": {"lines": [rnd(ln) for ln in metro_lines], "stations": stations, "osm_stations": []},
        "temples": temples,
        "landmarks": landmarks,
        "avenue": {
            "road_id": av.road["id"], "name": AVENUE_NAME, "polyline": av.road["pts"], "width": AVENUE_W,
            "median_w": AVENUE_MEDIAN_W, "foot_w": AVENUE_FOOT_W, "building_line_w": round(2 * av.kerb, 1),
            "length": round(av.length, 1),
            "offices": [{"id": lm["id"], "side": lm["side"], "s": lm["avenue_s"]} for lm in landmarks],
            "nudges": [{k: (round(v, 1) if isinstance(v, float) else v) for k, v in nd.items()} for nd in nudges],
        },
        "hints": {"trees": [[round(x, 1), round(y, 1)] for x, y in hints_trees], "cafes": cafes,
                  "bus_stops": bus_stops, "signals": signals},
    }
    path = Path(args.out).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")))

    by_cls = defaultdict(int)
    for r in roads:
        by_cls[r["cls"]] += 1
    lv = defaultdict(int)
    for b in buildings:
        lv[b["levels"]] += 1
    print(f"square +-{HALF:.0f} m; roads {len(roads)} {dict(by_cls)}; junctions {len(junctions)}")
    print(f"block area {sum(b.area for b in blocks):.0f} m2")
    print(f"blocks {len(blocks)}, lots {len(lots_all)}, buildings {len(buildings)} levels {dict(sorted(lv.items()))}, "
          f"main-road {sum(b['main_road'] for b in buildings)}")
    print(f"water {len(water)}, parks {len(parks)}, metro lines {len(metro_lines)}, stations {[(s['id'], s['xy'], s['heading']) for s in stations]}")
    print(f"temples {len(temples)}; hints trees {len(hints_trees)}, cafes {len(cafes)}, bus stops {len(bus_stops)}, signals {len(signals)}")
    print(f"avenue {av.road['id']} {AVENUE_NAME}: {av.length:.0f} m, width {AVENUE_W} (median {AVENUE_MEDIAN_W}), "
          f"footpaths {AVENUE_FOOT_W}; frontage shops {len(frontage)}; nudges {nudges}")
    for lm in landmarks:
        print(f"  landmark {lm['id']:9s} {lm['side']:4s} s {lm['avenue_s']:6.1f} at {lm['xy']} rot {lm['rot']:6.1f} "
              f"scale {lm['scale']} forecourt {lm['forecourt']} m zone {lm['block_area']} m2 "
              f"removed {[(r['id'], r['cls']) for r in lm['removed_roads']]}")
    print(f"wrote {path} ({path.stat().st_size / 1e6:.2f} MB)")
    if args.preview:  # PIL lives in the system python, shapely in Blender's: draw in a subprocess
        import subprocess
        subprocess.run(["/usr/bin/python3", str(Path(__file__).resolve().parent / "preview.py"), str(path),
                        str(Path(args.preview).expanduser())], check=False)


if __name__ == "__main__":
    main()
