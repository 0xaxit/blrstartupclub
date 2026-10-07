"""Walk colliders for the web viewer's first-person Explore mode.

Plain Python 3 (no Blender). Reads the plate JSON that district.py builds from, plus each
landmark module's FOOTPRINT (parsed as text, no bpy), and writes a compact colliders.json:

    python3 ~/indiranagar/blender/plate/export_colliders.py \
        [--plate ~/indiranagar/plate/plate_b.json] [--out ~/indiranagar/out_plate/colliders.json]

Mirrors district.py's placement rules: buildings removed under landmark plots and temple
compounds are dropped, landmark plots are FOOTPRINT x scale rotated by rot, metro pillars
repeat every PILLAR_STEP away from stations, station legs sit on the station grid.

100 Feet Road: when district.py's --web export wrote avenue_colliders.json next to --out, its
as-built obstacles are merged in: the shop frontages (their building bodies, forecourts left
walkable) replace the plate's commercial_frontage lots, the raised median and the bus shelters
become low solids, avenue tree trunks and poles become circles, metro pillars/station legs come
from the build (legs and escalator blocks over the avenue are dropped there), and every avenue office gets an
explicit Explore spawn [x, z, yaw, pitch] on the near lane facing its front.

Output coordinates are three.js metres (x = east, z = -north) quantised to decimetres and
stored as integers. Shapes are flat arrays [x0, z0, x1, z1, ...].
"""

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

for _extra in (Path(__file__).resolve().parents[2] / "pylib", Path.home() / "indiranagar" / "pylib"):
    if _extra.is_dir() and str(_extra) not in sys.path:
        sys.path.append(str(_extra))
try:
    import shapely  # noqa: F401
except ImportError:  # ~/indiranagar/pylib is built for Blender's CPython: re-run under it
    _py = sorted(Path.home().glob("opt/blender*/*/python/bin/python3.*"))
    if not _py or os.environ.get("COLLIDERS_REEXEC"):
        raise
    os.environ["COLLIDERS_REEXEC"] = "1"
    os.execv(str(_py[-1]), [str(_py[-1]), *sys.argv])

from shapely import STRtree  # noqa: E402
from shapely.geometry import LineString, Polygon  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402

BLENDER_DIR = Path(__file__).resolve().parents[1]
# Keep in step with district.py.
FLOOR_H = 3.1
PARAPET_H = 0.9
LANDMARK_SCALE = 3.0
PILLAR_STEP = 27.0
PILLAR_R = 1.0
STATION_LEG_R = 0.7
STATION_CLEAR = 75.0
SMALL_TYPES = ("roof", "carport", "shed", "garage", "garages", "hut", "kiosk")
TEMPLE_FOOTPRINTS = {"small": (3.0, 3.0), "large": (12.0, 16.0)}
SIMPLIFY = 0.25
PARK_SIMPLIFY = 1.0
ROAD_SIMPLIFY = 0.5
DM = 10.0  # decimetres per metre
FOOTPRINT_RE = re.compile(r"^FOOTPRINT\s*=\s*\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)", re.M)


def q(v):
    return int(round(v * DM))


def flat(pts):
    """(x, y-north) metres -> [x, z, ...] decimetres, z = -north."""
    out = []
    for x, y in pts:
        out += [q(x), q(-y)]
    return out


def ring_pts(poly):
    return list(poly.exterior.coords)[:-1]


def oriented_rect(cx, cy, rot, w, d, pad=0.0):
    t = math.radians(rot)
    ca, sa = math.cos(t), math.sin(t)
    hw, hd = w / 2 + pad, d / 2 + pad
    return Polygon([(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))])


def local_to_world(cx, cy, rot, u, v):
    t = math.radians(rot)
    return cx + math.cos(t) * u - math.sin(t) * v, cy + math.sin(t) * u + math.cos(t) * v


def landmark_footprint(lm_id, fallback):
    path = BLENDER_DIR / "landmarks" / f"{lm_id}.py"
    if path.is_file():
        m = FOOTPRINT_RE.search(path.read_text())
        if m:
            return float(m.group(1)), float(m.group(2))
    return tuple(fallback or (16.0, 16.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plate", default="~/indiranagar/plate/plate_b.json")
    ap.add_argument("--out", default="~/indiranagar/out_plate/colliders.json")
    ap.add_argument("--avenue", default=None, help="district.py's avenue_colliders.json (default: next to --out)")
    args = ap.parse_args()
    data = json.loads(Path(args.plate).expanduser().read_text())
    ext = data["extent"]
    av_path = Path(args.avenue or Path(args.out).expanduser().parent / "avenue_colliders.json").expanduser()
    av = json.loads(av_path.read_text()) if av_path.is_file() else None
    frontage_ids = set(av["frontage_ids"]) if av else set()

    buildings = data["buildings"]
    polys = [Polygon(b["ring"]) for b in buildings]
    tree = STRtree(polys)
    removed = set()

    def remove_under(footprint):
        for i in tree.query(footprint, predicate="intersects"):
            if footprint.contains(polys[i].centroid) or polys[i].intersection(footprint).area > 0.2 * polys[i].area:
                removed.add(buildings[i]["id"])

    # ---- landmarks (district.place_landmarks)
    landmarks = []
    for lm in data["landmarks"]:
        fp = landmark_footprint(lm["id"], lm.get("plot"))
        scale = float(lm.get("scale", LANDMARK_SCALE))
        w, d = fp[0] * scale, fp[1] * scale
        x, y = lm["xy"]
        rot = lm["rot"]
        removed.update(lm.get("remove_buildings", []))
        remove_under(oriented_rect(x, y, rot, w, d, pad=2.5))
        r = math.radians(rot)
        fx, fy = math.sin(r), -math.cos(r)  # local -y (street front) in world
        ex, ey = x + fx * d / 2, y + fy * d / 2
        landmarks.append({
            "id": lm["id"],
            "x": q(x), "z": q(-y), "rot": round(rot, 2), "w": q(w), "d": q(d),
            "poly": flat(ring_pts(oriented_rect(x, y, rot, w, d))),
            "front": [round(fx, 4), round(-fy, 4)],
            "entrance": [q(ex), q(-ey)],
        })
        sp = (av or {}).get("spawns", {}).get(lm["id"])
        if sp:  # [x, z] decimetres, yaw / pitch radians (explore-colliders.ts yawTowards convention)
            landmarks[-1]["spawn"] = [q(sp["x"]), q(-sp["y"]), sp["yaw"], sp["pitch"]]

    # ---- temples (district.place_temples); the model sits at xy with the variant footprint
    temples = []
    for t in data.get("temples", []):
        x, y = t["xy"]
        rot = t.get("rot", 0.0)
        if "ring" in t:
            variant = "large" if t.get("area", 0) > 60 else "small"
            if t.get("is_building"):
                removed.add(t["id"])
            remove_under(Polygon(t["ring"]))
        elif t.get("inside_building"):
            if t.get("host_area", 1e9) > 140:
                continue
            removed.add(t["inside_building"])
            variant = "small"
        else:
            continue
        fw, fd = TEMPLE_FOOTPRINTS[variant]
        temples.append([q(6.0)] + flat(ring_pts(oriented_rect(x, y, rot, fw, fd))))

    # ---- buildings (district.build_building filters)
    solid = []
    for b in buildings:
        if b["id"] in removed or b["id"] in frontage_ids or len(b["ring"]) < 3:
            continue
        try:
            poly = orient(Polygon(b["ring"]).simplify(0.15), 1.0)
        except (ValueError, TypeError):
            continue
        if poly.geom_type != "Polygon" or not poly.is_valid or poly.area < 6:
            continue
        poly = poly.simplify(SIMPLIFY)
        levels = int(round(max(1, min(b["levels"], 30))))
        if (b.get("type") or "yes") in SMALL_TYPES:
            levels = 1
        solid.append([q(levels * FLOOR_H + PARAPET_H)] + flat(ring_pts(poly)))

    # ---- 100 Feet Road as built (district.py): frontages, median, shelters
    if av:
        for key in ("frontages", "medians", "shelters"):
            for height, ring in av[key]:
                solid.append([q(height)] + flat(ring))

    # ---- lakes: no-walk zones (drains too, if any)
    water = [flat(ring_pts(Polygon(w["ring"]).buffer(0).simplify(SIMPLIFY))) for w in data["water"]]

    # ---- metro (district.build_metro)
    pillars = []
    stations = data["metro"]["stations"]
    for pts in data["metro"]["lines"]:
        ln = LineString(pts)
        s = PILLAR_STEP / 2
        while s < ln.length:
            p = ln.interpolate(s)
            if all(math.dist((p.x, p.y), st["xy"]) > STATION_CLEAR for st in stations):
                pillars.append([q(p.x), q(-p.y), q(PILLAR_R)])
            s += PILLAR_STEP
    stairs = []
    for st in stations:
        cx, cy = st["xy"]
        heading = st["heading"]
        hl = st.get("plate_length", 130.0) / 2
        u = -hl + 5
        while u < hl:
            for v in (-9.0, 9.0):
                wx, wy = local_to_world(cx, cy, heading, u, v)
                pillars.append([q(wx), q(-wy), q(STATION_LEG_R)])
            u += 15.0
        for u in (-52.0, 52.0):
            for side in (-1, 1):
                wx, wy = local_to_world(cx, cy, heading, u, side * 14.0)
                stairs.append([q(6.5)] + flat(ring_pts(oriented_rect(wx, wy, heading, 15.4, 2.8))))

    if av:  # the build is authoritative: pillars/legs/stairs as placed, plus avenue trunks and poles
        pillars = [[q(x), q(-y), q(r)] for x, y, r in av["pillars"] + av["trunks"] + av["poles"]]
        if "stairs" in av:
            stairs = [[q(h)] + flat(ring) for h, ring in av["stairs"]]

    # ---- minimap-only layers
    roads = []
    for r in data["roads"]:
        line = LineString(r["pts"]).simplify(ROAD_SIMPLIFY)
        roads.append([q(r["width"])] + flat(line.coords))
    parks = [flat(ring_pts(Polygon(p["ring"]).buffer(0).simplify(PARK_SIMPLIFY))) for p in data["parks"]]
    metro = [flat(LineString(pts).simplify(ROAD_SIMPLIFY).coords) for pts in data["metro"]["lines"]]

    out = {
        "version": 1,
        "units": "decimetres; three.js x = east, z = -north; shapes are flat [x0, z0, x1, z1, ...]",
        "bounds": [q(ext["xmin"]), q(-ext["ymax"]), q(ext["xmax"]), q(-ext["ymin"])],
        "buildings": solid,  # [height, ...ring]
        "temples": temples,  # [height, ...ring]
        "stairs": stairs,  # [height, ...ring]
        "landmarks": landmarks,
        "water": water,  # no-walk rings
        "pillars": pillars,  # [x, z, radius]
        "roads": roads,  # [width, ...centreline]
        "parks": parks,
        "metro": metro,
    }
    path = Path(args.out).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(out, separators=(",", ":"))
    path.write_text(text)
    if av:
        print(f"merged {av_path.name}: {len(av['frontages'])} frontages, {len(av['medians'])} median pieces, "
              f"{len(av['shelters'])} shelters, {len(av['trunks'])} trunks, {len(av['poles'])} poles, "
              f"{len(av['spawns'])} spawns")
    print(f"wrote {path} ({len(text) / 1024:.0f} KB): {len(solid)} buildings ({len(removed)} removed), "
          f"{len(landmarks)} landmarks, {len(temples)} temples, {len(water)} water, {len(pillars)} pillars, "
          f"{len(stairs)} stairs, {len(roads)} roads")


if __name__ == "__main__":
    main()
