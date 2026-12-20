"""Project the Overpass extract to local metres and emit district.json.

Plain Python 3 (no Blender). Run after fetch.py:
    python3 blender/osm/project.py [--raw $BLR_WORK_DIR/osm/raw.json] [--out $BLR_WORK_DIR/osm/district.json]

Coordinates: equirectangular around ORIGIN, x = east, y = north, metres.
"""

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blr_paths  # noqa: E402

BBOX = (12.966, 77.634, 12.988, 77.650)  # south, west, north, east
ORIGIN = (12.9770, 77.6415)
EARTH_R = 6_371_008.8
M_PER_DEG_LAT = math.pi * EARTH_R / 180
M_PER_DEG_LON = M_PER_DEG_LAT * math.cos(math.radians(ORIGIN[0]))

ROAD_WIDTH = {
    "motorway": 18.0,
    "trunk": 18.0,
    "primary": 16.0,
    "primary_link": 8.0,
    "secondary": 12.0,
    "secondary_link": 7.0,
    "tertiary": 10.0,
    "tertiary_link": 6.0,
    "unclassified": 7.0,
    "residential": 7.0,
    "living_street": 6.0,
    "service": 4.5,
    "pedestrian": 5.0,
    "track": 3.0,
    "footway": 2.0,
    "path": 2.0,
    "steps": 2.0,
    "cycleway": 2.0,
}
WIDE_PRIMARY = 18.0
WIDE_PRIMARY_NAMES = ("100 feet", "100 ft", "hundred feet")
SKIP_FOOTWAY = {"sidewalk", "crossing", "traffic_island"}
BIG_ROADS = {"primary", "secondary", "trunk", "motorway"}
MAIN_ROAD_BAND_M = 28.0  # buildings this close to a primary/secondary road grow taller
FLOOR_H = 3.1
MIN_BUILDING_AREA = 6.0
SNAP_RADIUS_M = 30.0
GRID_CELL = 50.0

STATIONS = [
    {"id": "indiranagar", "name": "Indiranagar", "lat": 12.97833, "lon": 77.63866},
    {"id": "swami-vivekananda-rd", "name": "Swami Vivekananda Road", "lat": 12.98593, "lon": 77.64490},
]

LANDMARKS = [
    {"id": "devfolio", "lat": 12.98128, "lon": 77.64043, "osm": 331330199},
    {"id": "chumbak", "lat": 12.97818, "lon": 77.64224},
    {"id": "pixxel", "lat": 12.97827, "lon": 77.64520},
    {"id": "kinara", "lat": 12.97632, "lon": 77.64128, "osm": 343451179},
    {"id": "postman", "lat": 12.97383, "lon": 77.64440},
    {"id": "mokobara", "lat": 12.97007, "lon": 77.64071},
]


# ------------------------------------------------------------ geometry ---
def project(lat: float, lon: float) -> tuple[float, float]:
    return ((lon - ORIGIN[1]) * M_PER_DEG_LON, (lat - ORIGIN[0]) * M_PER_DEG_LAT)


def geom_xy(geometry: list[dict]) -> list[tuple[float, float]]:
    return [project(p["lat"], p["lon"]) for p in geometry if p]


SW = project(BBOX[0], BBOX[1])
NE = project(BBOX[2], BBOX[3])
XMIN, YMIN = SW
XMAX, YMAX = NE


def inside_bbox(p: tuple[float, float]) -> bool:
    return XMIN <= p[0] <= XMAX and YMIN <= p[1] <= YMAX


def signed_area(ring: list[tuple[float, float]]) -> float:
    s = 0.0
    for i, (x0, y0) in enumerate(ring):
        x1, y1 = ring[(i + 1) % len(ring)]
        s += x0 * y1 - x1 * y0
    return s / 2


def centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    a = signed_area(ring)
    if abs(a) < 1e-9:
        n = len(ring)
        return (sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n)
    cx = cy = 0.0
    for i, (x0, y0) in enumerate(ring):
        x1, y1 = ring[(i + 1) % len(ring)]
        f = x0 * y1 - x1 * y0
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    return (cx / (6 * a), cy / (6 * a))


def clean_ring(pts: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """Drop the closing duplicate and near-duplicate points; return CCW ring or None if degenerate."""
    ring = []
    for p in pts:
        if not ring or math.dist(p, ring[-1]) > 0.05:
            ring.append(p)
    if len(ring) > 1 and math.dist(ring[0], ring[-1]) <= 0.05:
        ring.pop()
    if len(ring) < 3 or abs(signed_area(ring)) < 1.0:
        return None
    if signed_area(ring) < 0:
        ring.reverse()
    return ring


def point_in_ring(p: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    x, y = p
    inside = False
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


def seg_closest(p, a, b) -> tuple[float, tuple[float, float]]:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / ll))
    q = (ax + dx * t, ay + dy * t)
    return math.dist(p, q), q


def ring_distance(p, ring) -> float:
    if point_in_ring(p, ring):
        return 0.0
    return min(seg_closest(p, ring[i], ring[(i + 1) % len(ring)])[0] for i in range(len(ring)))


def clip_polygon(ring: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """Sutherland-Hodgman against the bbox rectangle."""
    def clip(pts, inside, cross):
        out = []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cross(prev, cur))
        return out

    def x_cut(xc):
        return lambda a, b: (xc, a[1] + (b[1] - a[1]) * (xc - a[0]) / (b[0] - a[0]))

    def y_cut(yc):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (yc - a[1]) / (b[1] - a[1]), yc)

    pts = ring
    for inside, cross in (
        (lambda p: p[0] >= XMIN, x_cut(XMIN)),
        (lambda p: p[0] <= XMAX, x_cut(XMAX)),
        (lambda p: p[1] >= YMIN, y_cut(YMIN)),
        (lambda p: p[1] <= YMAX, y_cut(YMAX)),
    ):
        if not pts:
            return None
        pts = clip(pts, inside, cross)
    return clean_ring(pts) if pts else None


def clip_polyline(pts: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Liang-Barsky per segment; returns the in-bbox pieces."""
    pieces, cur = [], []
    for a, b in zip(pts, pts[1:]):
        t0, t1 = 0.0, 1.0
        dx, dy = b[0] - a[0], b[1] - a[1]
        ok = True
        for p, q in ((-dx, a[0] - XMIN), (dx, XMAX - a[0]), (-dy, a[1] - YMIN), (dy, YMAX - a[1])):
            if p == 0:
                if q < 0:
                    ok = False
                    break
                continue
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
        if not ok or t0 > t1:
            if len(cur) > 1:
                pieces.append(cur)
            cur = []
            continue
        pa = (a[0] + dx * t0, a[1] + dy * t0)
        pb = (a[0] + dx * t1, a[1] + dy * t1)
        if not cur or math.dist(cur[-1], pa) > 1e-6:
            if len(cur) > 1:
                pieces.append(cur)
            cur = [pa]
        cur.append(pb)
        if t1 < 1.0:
            pieces.append(cur)
            cur = []
    if len(cur) > 1:
        pieces.append(cur)
    return pieces


def stitch(ways: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Join way pieces that share endpoints (for relation rings and the metro line)."""
    pending = [list(w) for w in ways if len(w) > 1]
    out = []
    while pending:
        line = pending.pop(0)
        grown = True
        while grown:
            grown = False
            for i, w in enumerate(pending):
                if math.dist(line[-1], w[0]) < tol:
                    line += w[1:]
                elif math.dist(line[-1], w[-1]) < tol:
                    line += w[-2::-1]
                elif math.dist(line[0], w[-1]) < tol:
                    line = w[:-1] + line
                elif math.dist(line[0], w[0]) < tol:
                    line = w[::-1][:-1] + line
                else:
                    continue
                pending.pop(i)
                grown = True
                break
        out.append(line)
    return out


def rnd(pts, nd=2):
    return [[round(x, nd), round(y, nd)] for x, y in pts]


# ------------------------------------------------------------ elements ---
def element_rings(el: dict) -> list[list[tuple[float, float]]]:
    """Outer rings of a closed way or a multipolygon relation."""
    if el["type"] == "way":
        ring = clean_ring(geom_xy(el.get("geometry", [])))
        return [ring] if ring else []
    if el["type"] == "relation":
        outers = [geom_xy(m["geometry"]) for m in el.get("members", [])
                  if m.get("role", "outer") in ("outer", "") and m.get("geometry")]
        rings = []
        for line in stitch(outers):
            ring = clean_ring(line)
            if ring:
                rings.append(ring)
        return rings
    return []


def element_point(el: dict) -> tuple[float, float] | None:
    if el["type"] == "node":
        return project(el["lat"], el["lon"])
    rings = element_rings(el)
    if rings:
        return centroid(max(rings, key=lambda r: abs(signed_area(r))))
    return None


class SegGrid:
    """Uniform grid over polyline segments for nearest-road queries."""

    def __init__(self):
        self.cells = defaultdict(list)

    def add(self, a, b, payload):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        for gx in range(int(x0 // GRID_CELL), int(x1 // GRID_CELL) + 1):
            for gy in range(int(y0 // GRID_CELL), int(y1 // GRID_CELL) + 1):
                self.cells[(gx, gy)].append((a, b, payload))

    def near(self, p, radius):
        r = int(math.ceil(radius / GRID_CELL))
        gx, gy = int(p[0] // GRID_CELL), int(p[1] // GRID_CELL)
        seen = set()
        for i in range(gx - r, gx + r + 1):
            for j in range(gy - r, gy + r + 1):
                for item in self.cells.get((i, j), ()):
                    if id(item) not in seen:
                        seen.add(id(item))
                        yield item

    def nearest(self, p, radius, accept=None):
        best = (float("inf"), None, None)
        for a, b, payload in self.near(p, radius):
            if accept and not accept(payload):
                continue
            d, q = seg_closest(p, a, b)
            if d < best[0]:
                best = (d, q, payload)
        return best


def parse_levels(tags: dict) -> float | None:
    for key in ("building:levels", "levels"):
        if key in tags:
            try:
                return max(1.0, float(tags[key].split(";")[0]))
            except ValueError:
                pass
    if "height" in tags:
        try:
            return max(1.0, round(float(tags["height"].rstrip(" m")) / FLOOR_H))
        except ValueError:
            pass
    return None


def procedural_levels(osm_id: int, main_road: bool) -> int:
    rng = random.Random(osm_id)
    if main_road:  # G+3 .. G+6
        return rng.choices((4, 5, 6, 7), weights=(3, 4, 3, 1))[0]
    return rng.choices((2, 3, 4, 5), weights=(3, 4, 3, 1))[0]  # G+1 .. G+4


def road_width(cls: str, tags: dict) -> float:
    name = (tags.get("name") or "").lower()
    if cls == "primary" and any(k in name for k in WIDE_PRIMARY_NAMES):
        return WIDE_PRIMARY
    if "width" in tags:
        try:
            return max(2.0, min(24.0, float(tags["width"].rstrip(" m"))))
        except ValueError:
            pass
    if "lanes" in tags and cls in ("secondary", "tertiary", "residential", "unclassified"):
        try:
            return max(ROAD_WIDTH[cls], float(tags["lanes"]) * 3.3)
        except ValueError:
            pass
    return ROAD_WIDTH[cls]


def main_axis_deg(ring) -> float:
    """Direction (deg) of the longest edge, for snapping landmark rotation to the plot."""
    best, ang = 0.0, 0.0
    for i, a in enumerate(ring):
        b = ring[(i + 1) % len(ring)]
        d = math.dist(a, b)
        if d > best:
            best, ang = d, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    return ang


def oriented_extent(ring, rot_deg, c):
    """Width/depth of ring in the frame rotated by rot_deg about c."""
    t = math.radians(rot_deg)
    ct, st = math.cos(t), math.sin(t)
    us = [(p[0] - c[0]) * ct + (p[1] - c[1]) * st for p in ring]
    vs = [-(p[0] - c[0]) * st + (p[1] - c[1]) * ct for p in ring]
    return max(us) - min(us), max(vs) - min(vs)


# ---------------------------------------------------------------- main ---
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default=str(blr_paths.OSM_DIR / "raw.json"))
    parser.add_argument("--out", default=str(blr_paths.OSM_DIR / "district.json"))
    args = parser.parse_args()
    raw = json.loads(Path(args.raw).expanduser().read_text())
    elements = raw["elements"]

    roads, buildings, water, waterways, parks, metro_ways, temples = [], [], [], [], [], [], []
    hints = {"trees": [], "cafes": [], "bus_stops": [], "signals": []}
    station_nodes = []
    grid = SegGrid()
    seen = set()

    for el in elements:
        key = (el["type"], el["id"])
        if key in seen:
            continue
        seen.add(key)
        tags = el.get("tags", {})
        hw = tags.get("highway")

        # ---- roads
        if el["type"] == "way" and hw in ROAD_WIDTH and tags.get("area") != "yes":
            if hw == "footway" and tags.get("footway") in SKIP_FOOTWAY:
                continue
            if tags.get("tunnel") in ("yes", "building_passage") or tags.get("indoor") == "yes":
                continue
            for piece in clip_polyline(geom_xy(el.get("geometry", []))):
                road = {
                    "id": el["id"],
                    "cls": hw,
                    "name": tags.get("name"),
                    "width": road_width(hw, tags),
                    "oneway": tags.get("oneway") in ("yes", "1", "true"),
                    "bridge": tags.get("bridge") not in (None, "no"),
                    "layer": int(tags.get("layer", "0")) if tags.get("layer", "0").lstrip("-").isdigit() else 0,
                    "pts": rnd(piece),
                }
                if "lanes" in tags:
                    road["lanes"] = tags["lanes"]
                roads.append(road)
                for a, b in zip(piece, piece[1:]):
                    grid.add(a, b, road)

        # ---- railway
        if el["type"] == "way" and tags.get("railway") == "subway" and tags.get("bridge") == "viaduct":
            metro_ways.append(geom_xy(el["geometry"]))
        if el["type"] == "node" and tags.get("railway") in ("station", "stop"):
            station_nodes.append({"name": tags.get("name"), "xy": project(el["lat"], el["lon"]), "kind": tags["railway"]})

        # ---- hints
        if el["type"] == "node":
            p = project(el["lat"], el["lon"])
            if inside_bbox(p):
                if tags.get("natural") == "tree":
                    hints["trees"].append([round(p[0], 1), round(p[1], 1)])
                elif tags.get("amenity") in ("cafe", "fast_food", "restaurant"):
                    hints["cafes"].append({"xy": [round(p[0], 1), round(p[1], 1)], "kind": tags["amenity"], "name": tags.get("name")})
                if hw == "bus_stop":
                    hints["bus_stops"].append({"xy": [round(p[0], 1), round(p[1], 1)], "name": tags.get("name")})
                elif hw == "traffic_signals":
                    hints["signals"].append([round(p[0], 1), round(p[1], 1)])

    # ---- second pass: polygons (needs the road grid for main-road levels)
    for el in elements:
        tags = el.get("tags", {})
        if el["type"] == "node":
            continue
        is_water = tags.get("natural") == "water" or ("water" in tags and tags.get("natural") in (None, "water"))
        if "building" in tags and el["type"] in ("way", "relation") and not is_water:
            for ring in element_rings(el):
                area = abs(signed_area(ring))
                c = centroid(ring)
                if area < MIN_BUILDING_AREA or not inside_bbox(c):
                    continue
                levels = parse_levels(tags)
                d, _, _ = grid.nearest(c, MAIN_ROAD_BAND_M + 40, accept=lambda r: r["cls"] in BIG_ROADS)
                main_road = d < MAIN_ROAD_BAND_M + math.sqrt(area) / 2
                buildings.append({
                    "id": el["id"],
                    "ring": rnd(ring),
                    "levels": levels if levels is not None else procedural_levels(el["id"], main_road),
                    "tagged_levels": levels is not None,
                    "type": tags.get("building"),
                    "name": tags.get("name"),
                    "main_road": main_road,
                    "area": round(area, 1),
                })
        if is_water:
            for ring in element_rings(el):
                ring = clip_polygon(ring)
                if ring:
                    water.append({"id": el["id"], "ring": rnd(ring), "name": tags.get("name"),
                                  "kind": tags.get("water", "water"), "area": round(abs(signed_area(ring)), 1)})
        if el["type"] == "way" and "waterway" in tags:
            for piece in clip_polyline(geom_xy(el["geometry"])):
                waterways.append({"id": el["id"], "kind": tags["waterway"], "name": tags.get("name"),
                                  "tunnel": tags.get("tunnel") not in (None, "no") or tags.get("covered") == "yes",
                                  "pts": rnd(piece)})
        if tags.get("leisure") in ("park", "garden", "playground"):
            for ring in element_rings(el):
                ring = clip_polygon(ring)
                if ring:
                    parks.append({"id": el["id"], "kind": tags["leisure"], "name": tags.get("name"),
                                  "ring": rnd(ring), "area": round(abs(signed_area(ring)), 1)})

    # ---- temples (hindu places of worship)
    building_by_id = {b["id"]: b for b in buildings}
    bgrid = defaultdict(list)
    for b in buildings:
        c = centroid(b["ring"])
        bgrid[(int(c[0] // GRID_CELL), int(c[1] // GRID_CELL))].append(b)

    def buildings_near(p, r=1):
        gx, gy = int(p[0] // GRID_CELL), int(p[1] // GRID_CELL)
        for i in range(gx - r, gx + r + 1):
            for j in range(gy - r, gy + r + 1):
                yield from bgrid.get((i, j), ())

    for el in elements:
        tags = el.get("tags", {})
        if tags.get("amenity") != "place_of_worship" or tags.get("religion") != "hindu":
            continue
        p = element_point(el)
        if not p or not inside_bbox(p):
            continue
        temple = {"id": el["id"], "osm_type": el["type"], "name": tags.get("name"), "xy": [round(p[0], 2), round(p[1], 2)]}
        if el["type"] != "node":
            rings = element_rings(el)
            if rings:
                ring = max(rings, key=lambda r: abs(signed_area(r)))
                temple["ring"] = rnd(ring)
                temple["area"] = round(abs(signed_area(ring)), 1)
                temple["is_building"] = el["id"] in building_by_id
        else:
            host = next((b for b in buildings_near(p) if point_in_ring(p, b["ring"])), None)
            if host:
                temple["inside_building"] = host["id"]
                temple["host_area"] = host["area"]
        d, q, road = grid.nearest(p, 80)
        if road:
            temple["rot"] = round(math.degrees(math.atan2(q[0] - p[0], -(q[1] - p[1]))), 1)
        temples.append(temple)

    # ---- metro
    metro_lines = []
    for line in stitch(metro_ways, tol=1.0):
        for piece in clip_polyline(line):
            metro_lines.append(rnd(piece))
    stations = []
    for st in STATIONS:
        p = project(st["lat"], st["lon"])
        # align the station box with the viaduct: nearest line point + direction
        best = (float("inf"), None, 0.0)
        for line in metro_lines:
            for a, b in zip(line, line[1:]):
                d, q = seg_closest(p, a, b)
                if d < best[0]:
                    best = (d, q, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
        q = best[1] or p
        stations.append({"id": st["id"], "name": st["name"], "xy": [round(q[0], 2), round(q[1], 2)],
                         "osm_xy": [round(p[0], 2), round(p[1], 2)], "heading": round(best[2], 1)})

    # ---- landmarks
    landmarks = []
    for lm in LANDMARKS:
        p = project(lm["lat"], lm["lon"])
        host = building_by_id.get(lm.get("osm"))
        if host is None:
            cands = [b for b in buildings_near(p) if point_in_ring(p, b["ring"])]
            if cands:
                host = min(cands, key=lambda b: b["area"])
            else:
                near = [(ring_distance(p, b["ring"]), b) for b in buildings_near(p)]
                near = [nb for nb in near if nb[0] < SNAP_RADIUS_M]
                host = min(near, key=lambda nb: nb[0])[1] if near else None
        centre = centroid(host["ring"]) if host else p
        d, q, road = grid.nearest(centre, 120, accept=lambda r: r["cls"] not in ("footway", "path", "steps", "cycleway"))
        face = math.degrees(math.atan2(q[0] - centre[0], -(q[1] - centre[1]))) if q else 0.0
        rot = face
        if host:  # snap to the plot's own axes (nearest of the 4 orientations to the road-facing one)
            axis = main_axis_deg(host["ring"])
            options = [axis + k * 90 for k in range(4)]
            rot = min(options, key=lambda a: abs((a - face + 180) % 360 - 180))
        rot = (rot + 180) % 360 - 180
        remove = []
        plot_w = plot_d = None
        if host:
            plot_w, plot_d = oriented_extent(host["ring"], rot, centre)
            remove.append(host["id"])
            # also any other small building whose centroid sits inside the host plot
            for b in buildings_near(centre):
                if b["id"] != host["id"] and point_in_ring(centroid(b["ring"]), host["ring"]):
                    remove.append(b["id"])
        landmarks.append({
            "id": lm["id"], "xy": [round(centre[0], 2), round(centre[1], 2)],
            "point": [round(p[0], 2), round(p[1], 2)], "rot": round(rot, 1),
            "osm_building": host["id"] if host else None,
            "plot": [round(plot_w, 1), round(plot_d, 1)] if host else None,
            "road": road["name"] if road else None, "road_dist": round(d, 1) if road else None,
            "remove_buildings": remove,
        })

    out = {
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bbox": {"south": BBOX[0], "west": BBOX[1], "north": BBOX[2], "east": BBOX[3]},
        "extent": {"xmin": round(XMIN, 2), "ymin": round(YMIN, 2), "xmax": round(XMAX, 2), "ymax": round(YMAX, 2)},
        "floor_h": FLOOR_H,
        "roads": roads,
        "buildings": buildings,
        "water": water,
        "waterways": waterways,
        "parks": parks,
        "metro": {"lines": metro_lines, "stations": stations, "osm_stations": [
            {"name": s["name"], "kind": s["kind"], "xy": rnd([s["xy"]])[0]} for s in station_nodes]},
        "temples": temples,
        "landmarks": landmarks,
        "hints": hints,
    }
    path = Path(args.out).expanduser()
    path.write_text(json.dumps(out, separators=(",", ":")))

    by_cls = defaultdict(int)
    for r in roads:
        by_cls[r["cls"]] += 1
    print(f"extent x {XMIN:.0f}..{XMAX:.0f} m, y {YMIN:.0f}..{YMAX:.0f} m "
          f"({XMAX - XMIN:.0f} x {YMAX - YMIN:.0f} m)")
    print(f"roads {len(roads)} {dict(sorted(by_cls.items(), key=lambda kv: -kv[1]))}")
    tagged = sum(b["tagged_levels"] for b in buildings)
    print(f"buildings {len(buildings)} (tagged levels {tagged}, main-road {sum(b['main_road'] for b in buildings)})")
    print(f"water {len(water)}, waterways {len(waterways)} (open {sum(not w['tunnel'] for w in waterways)})")
    print(f"parks {len(parks)} ({', '.join(sorted({p['kind'] for p in parks}))})")
    print(f"metro lines {len(metro_lines)} ({sum(len(line) for line in metro_lines)} pts), stations {len(stations)}")
    print(f"temples {len(temples)}")
    print(f"hints trees {len(hints['trees'])}, cafes {len(hints['cafes'])}, bus stops {len(hints['bus_stops'])}, signals {len(hints['signals'])}")
    for lm in landmarks:
        print(f"  landmark {lm['id']:9s} at {lm['xy']} rot {lm['rot']:6.1f} plot {lm['plot']} "
              f"osm {lm['osm_building']} remove {len(lm['remove_buildings'])} road {lm['road']} ({lm['road_dist']} m)")
    print(f"wrote {path} ({path.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
