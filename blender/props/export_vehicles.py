"""Traffic assets for the Indiranagar game: the lane graph (lanes.json) and the vehicle templates (vehicles.glb).

Owned by the traffic agent. Two modes, both run on m071:

    # 1) lane graph: Blender's bundled python (the shapely in ~/indiranagar/pylib is built for it), no Blender
    BP=~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13
    $BP ~/indiranagar/blender/props/export_vehicles.py lanes \
        --plate ~/indiranagar/plate/plate_b.json \
        --out ~/indiranagar/out_traffic/lanes.json
    python3 ~/indiranagar/blender/props/export_vehicles.py preview ~/indiranagar/out_traffic/lanes.json lanes.png

    # 2) vehicle / walker templates: Blender, one root node per template
    ~/opt/blender -b --python ~/indiranagar/blender/props/export_vehicles.py -- vehicles \
        --out ~/indiranagar/out_traffic/vehicles.glb [--render ~/indiranagar/out_traffic/lineup.png]

Install: scp m071:~/indiranagar/out_traffic/{lanes.json,vehicles.glb} public/indiranagar/

lanes.json (web frame: x = east, y = up, z = -north, metres; India drives on the LEFT):
    lanes[]      {id, kind: lane|connector, road, edge, dir (+1 along the road's point order, -1 against),
                  index (0 = median side ... count-1 = kerb), count, width, speed (m/s), bus (bool),
                  pts [[x, z], ...], next [lane ids], junction (connector / lane-end junction id or -1),
                  turn (connectors: straight|left|right|uturn), group (lane ends at a signal: 0|1, else -1),
                  stops [s, ...] (bus stops, metres along the lane)}
    junctions[]  {id, x, z, signal (bool), degree}
    walks[]      {id, road, y, pts [[x, z], ...]} footpath centre lines for pedestrians, dogs and the cow
    roads[]      {id, name, cls, width, median, pts} carriageway centre lines (for the in-road/kerb test)
    y            road surface height

vehicles.glb: one root node per template, named `veh_<kind>_<variant>` (kind: auto, car, scooter, bike, bus) or
`walker_<n>`, `dog_<n>`, `cow_<n>`. Template frame: feet / tyres on y = 0, nose toward +z (web), centred on the
wheelbase. Children are the body meshes (one per material) and `wheel_<i>` nodes whose origin is the axle centre
(axle along x), so the viewer can spin them about local x. Root extras: kind, length, width, height, wheel radius.

Static traffic in the eager GLBs that the moving traffic replaces (the viewer hides these instances by position,
leaving the ones parked at the kerb; the integrator can drop them from the build instead):
    avenue.glb  inst.avenue.dr_auto_[0-4]__*, dr_car_[0-9]__*, dr_bus__*, dr_bus_1__*, dr_bike_r*__*,
                dr_scooter_r*__* and their plates (inst.avenue.pv_plates) whose centre is on the
                carriageway (|t| < kerb - 2 m)
    props.glb   inst.props._src_sl.{auto_rickshaw,car.<paint>,bike,scooter,bmtc_bus}__* instances that sit
                inside a road's carriageway (more than 1.4 m in from its edge); kerb-parked ones stay
Kerb-parked vehicles that stay (the ones above outside the carriageway, plus avenue.glb
inst.avenue.dr_pk2w_N__* and inst.avenue.dr_auto_parked__*) become avoidance circles: moving traffic
squeezes past or changes lane, pedestrians step round them. avenue.glb's dr_signal props are linked to
the simulated signal phases (the baked always-red lens dr_signal__dr_sig_red is hidden and a live lens
drawn); junctions without a signal prop run unsignalled.
"""

import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
BLENDER_DIR = HERE.parents[1]
PYLIB = Path.home() / "indiranagar" / "pylib"

ROAD_Y = 0.02
MIN_ROAD_W = 6.0  # living streets (4 m) carry no simulated traffic
LANE_TARGET_W = 3.4
SPEED = {"primary": 11.5, "secondary": 9.7, "tertiary": 8.3, "residential": 6.4}  # m/s (41/35/30/23 km/h)
BUS_CLASSES = ("primary", "secondary")
EDGE_SNAP = 3.0  # road end within this of another road's line -> T junction
NODE_MERGE = 9.0  # junction points closer than this merge into one node
SIGNAL_RADIUS = 28.0
STOP_RADIUS = 20.0
WALK_OFFSET_SIDE = 0.8  # side streets: walkers on the pale strip just past the edge
AVENUE_FOOT_CENTRE = 13.1
BOUND = 399.0
SAMPLE = 3.0


# ------------------------------------------------------------------ geometry helpers ---
def to_web(p):
    return [round(p[0], 2), round(-p[1], 2)]


def seg_len(pts):
    return sum(math.dist(pts[i - 1], pts[i]) for i in range(1, len(pts)))


def resample(pts, step=SAMPLE):
    """Polyline resampled to at most `step` spacing (keeps every source vertex)."""
    out = [tuple(pts[0])]
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        d = math.dist(a, b)
        n = max(1, math.ceil(d / step))
        for k in range(1, n + 1):
            t = k / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    dedup = [out[0]]
    for p in out[1:]:
        if math.dist(p, dedup[-1]) > 0.05:
            dedup.append(p)
    return dedup


def tangents(pts):
    out = []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        out.append((dx / n, dy / n))
    return out


def offset_left(pts, d):
    """Offset a polyline (plate frame, y north) by d to the LEFT of its direction (CCW normal)."""
    ts = tangents(pts)
    return [(p[0] - t[1] * d, p[1] + t[0] * d) for p, t in zip(pts, ts)]


def trim(pts, s0, s1):
    """Sub-polyline between arc lengths s0 and s1 (0 <= s0 < s1 <= length)."""
    out = []
    acc = 0.0
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        d = math.dist(a, b)
        if d <= 0:
            continue
        lo, hi = acc, acc + d
        if hi >= s0 and lo <= s1:
            ta = max(0.0, (s0 - lo) / d)
            tb = min(1.0, (s1 - lo) / d)
            pa = (a[0] + (b[0] - a[0]) * ta, a[1] + (b[1] - a[1]) * ta)
            pb = (a[0] + (b[0] - a[0]) * tb, a[1] + (b[1] - a[1]) * tb)
            if not out or math.dist(out[-1], pa) > 0.05:
                out.append(pa)
            out.append(pb)
        acc = hi
    return out


def project(pts, q):
    """(arc length, distance) of the closest point on the polyline to q."""
    best = (0.0, float("inf"))
    acc = 0.0
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        d = math.sqrt(L2)
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
        px, py = a[0] + dx * t, a[1] + dy * t
        dist = math.hypot(q[0] - px, q[1] - py)
        if dist < best[1]:
            best = (acc + d * t, dist)
        acc += d
    return best


def bezier(p0, t0, p1, t1, handle, step=2.0):
    c0 = (p0[0] + t0[0] * handle, p0[1] + t0[1] * handle)
    c1 = (p1[0] - t1[0] * handle, p1[1] - t1[1] * handle)
    approx = math.dist(p0, c0) + math.dist(c0, c1) + math.dist(c1, p1)
    n = max(4, math.ceil(approx / step))
    out = []
    for k in range(n + 1):
        u = k / n
        a, b, c, d = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
        out.append((a * p0[0] + b * c0[0] + c * c1[0] + d * p1[0], a * p0[1] + b * c0[1] + c * c1[1] + d * p1[1]))
    return out


def signed_angle(a, b):
    return math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


# ------------------------------------------------------------------ lane graph ---
def build_lanes(plate):
    sys.path.insert(0, str(PYLIB))
    from shapely.geometry import LineString, MultiPoint, Point  # noqa: PLC0415

    roads = []
    for r in plate["roads"]:
        if r["width"] < MIN_ROAD_W:
            continue
        pts = [tuple(p) for p in r["pts"]]
        if r.get("avenue"):
            pts = [tuple(p) for p in plate["avenue"]["polyline"]]
        pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 0.05]
        if len(pts) < 2 or seg_len(pts) < 8:
            continue
        roads.append({"id": r["id"], "name": r.get("name"), "cls": r["cls"], "w": r["width"],
                      "median": float(r.get("median_w") or 0.0), "pts": pts, "line": LineString(pts)})

    # ---- junction points: crossings + T ends snapped onto another road ----
    raw = []
    for i, a in enumerate(roads):
        for b in roads[i + 1:]:
            inter = a["line"].intersection(b["line"])
            if inter.is_empty:
                continue
            geoms = getattr(inter, "geoms", [inter])
            for g in geoms:
                if isinstance(g, Point):
                    raw.append((g.x, g.y))
                elif hasattr(g, "coords"):
                    raw.extend(tuple(c) for c in list(g.coords)[:1])
    for a in roads:
        for end in (a["pts"][0], a["pts"][-1]):
            if abs(end[0]) >= BOUND or abs(end[1]) >= BOUND:
                continue
            pe = Point(end)
            for b in roads:
                if b is a:
                    continue
                d = b["line"].distance(pe)
                if d < EDGE_SNAP + b["w"] / 2:
                    q = b["line"].interpolate(b["line"].project(pe))
                    raw.append((q.x, q.y))
    # merge close points (greedy clustering)
    nodes = []
    for p in raw:
        for n in nodes:
            if math.dist(p, (n["x"], n["y"])) < NODE_MERGE:
                n["pts"].append(p)
                n["x"] = sum(q[0] for q in n["pts"]) / len(n["pts"])
                n["y"] = sum(q[1] for q in n["pts"]) / len(n["pts"])
                break
        else:
            nodes.append({"x": p[0], "y": p[1], "pts": [p]})
    for i, n in enumerate(nodes):
        n["id"] = i
        n["roads"] = set()

    # ---- split every road at the junctions it passes through ----
    edges = []
    for r in roads:
        L = seg_len(r["pts"])
        cuts = []
        for n in nodes:
            s, d = project(r["pts"], (n["x"], n["y"]))
            if d < max(r["w"] / 2, 4.0) + 2.0:
                cuts.append((s, n["id"]))
                n["roads"].add(r["id"])
        cuts.sort()
        stops = []
        for s, nid in cuts:
            if stops and abs(s - stops[-1][0]) < 3.0:
                continue
            stops.append((s, nid))
        # road ends that are not junctions become terminal nodes
        if not stops or stops[0][0] > 3.0:
            p = r["pts"][0]
            nodes.append({"id": len(nodes), "x": p[0], "y": p[1], "pts": [p], "roads": {r["id"]},
                          "terminal": True})
            stops.insert(0, (0.0, nodes[-1]["id"]))
        if stops[-1][0] < L - 3.0:
            p = r["pts"][-1]
            nodes.append({"id": len(nodes), "x": p[0], "y": p[1], "pts": [p], "roads": {r["id"]},
                          "terminal": True})
            stops.append((L, nodes[-1]["id"]))
        for (s0, n0), (s1, n1) in zip(stops, stops[1:]):
            if s1 - s0 < 2.0 or n0 == n1:
                continue
            edges.append({"id": len(edges), "road": r, "s0": s0, "s1": s1, "n0": n0, "n1": n1,
                          "pts": trim(r["pts"], s0, s1)})

    node_by_id = {n["id"]: n for n in nodes}
    road_w = {r["id"]: r["w"] for r in roads}
    for n in nodes:
        n["radius"] = 0.0 if n.get("terminal") else max(road_w[rid] for rid in n["roads"]) / 2 + 1.0

    # ---- lanes ----
    lanes = []

    def add_lane(**kw):
        kw["id"] = len(lanes)
        kw.setdefault("next", [])
        kw.setdefault("stops", [])
        kw.setdefault("group", -1)
        lanes.append(kw)
        return kw

    edge_lanes = {}  # (edge id, dir) -> [lanes by index]
    for e in edges:
        r = e["road"]
        half = (r["w"] - r["median"]) / 2
        count = max(1, round(half / LANE_TARGET_W))
        lw = half / count
        L = seg_len(e["pts"])
        for direction in (1, -1):
            base = e["pts"] if direction > 0 else list(reversed(e["pts"]))
            start_node = node_by_id[e["n0"] if direction > 0 else e["n1"]]
            end_node = node_by_id[e["n1"] if direction > 0 else e["n0"]]
            t0 = min(start_node["radius"] * 1.05, L * 0.45)
            t1 = min(end_node["radius"] * 1.05, L * 0.45)
            if L - t0 - t1 < 1.5:
                continue
            row = []
            for i in range(count):
                off = r["median"] / 2 + (i + 0.5) * lw
                pts = offset_left(resample(base, 2.0), off)
                lpts = trim(pts, t0 * (seg_len(pts) / L), seg_len(pts) - t1 * (seg_len(pts) / L))
                lpts = resample(lpts, SAMPLE)
                if len(lpts) < 2:
                    continue
                row.append(add_lane(kind="lane", road=r["id"], edge=e["id"], dir=direction, index=i, count=count,
                                    width=round(lw, 2), speed=SPEED.get(r["cls"], 6.4),
                                    bus=r["cls"] in BUS_CLASSES, pts=lpts, start=start_node["id"],
                                    end=end_node["id"], junction=end_node["id"]))
            if row:
                edge_lanes[(e["id"], direction)] = row

    # ---- connectors at each node ----
    incoming, outgoing = {}, {}
    for (eid, d), row in edge_lanes.items():
        incoming.setdefault(row[0]["end"], []).append(row)
        outgoing.setdefault(row[0]["start"], []).append(row)

    def end_tangent(lane):
        a, b = lane["pts"][-2], lane["pts"][-1]
        n = math.dist(a, b) or 1.0
        return ((b[0] - a[0]) / n, (b[1] - a[1]) / n)

    def start_tangent(lane):
        a, b = lane["pts"][0], lane["pts"][1]
        n = math.dist(a, b) or 1.0
        return ((b[0] - a[0]) / n, (b[1] - a[1]) / n)

    for n in nodes:
        ins = incoming.get(n["id"], [])
        outs = outgoing.get(n["id"], [])
        terminal = n.get("terminal")
        boundary = terminal and (abs(n["x"]) >= BOUND - 1 or abs(n["y"]) >= BOUND - 1)
        n["degree"] = len({row[0]["edge"] for row in ins} | {row[0]["edge"] for row in outs})
        for row_in in ins:
            e_in = row_in[0]["edge"]
            tin = end_tangent(row_in[0])
            for row_out in outs:
                e_out = row_out[0]["edge"]
                same = e_out == e_in
                if same and not (terminal and not boundary) and n["degree"] > 1:
                    continue
                if same and boundary:
                    continue
                tout = start_tangent(row_out[0])
                ang = signed_angle(tin, tout)
                if same:
                    turn = "uturn"
                elif abs(ang) < math.radians(35):
                    turn = "straight"
                elif ang > 0:
                    turn = "left"
                else:
                    turn = "right"
                if abs(ang) > math.radians(150) and not same:
                    continue  # a hairpin onto a road we just left
                nin, nout = len(row_in), len(row_out)
                for lane_in in row_in:
                    i = lane_in["index"]
                    if turn == "straight":
                        j = round(i * (nout - 1) / (nin - 1)) if nin > 1 else nout - 1
                    elif turn == "left":
                        if i != nin - 1:
                            continue
                        j = nout - 1
                    else:  # right turn and U-turn: from the median lane into the median lane
                        if i != 0:
                            continue
                        j = 0
                    lane_out = row_out[min(j, nout - 1)]
                    p0, p1 = lane_in["pts"][-1], lane_out["pts"][0]
                    t0, t1 = end_tangent(lane_in), start_tangent(lane_out)
                    gap = math.dist(p0, p1)
                    handle = gap * (0.55 if turn == "uturn" else 0.38)
                    pts = bezier(p0, t0, p1, t1, max(handle, 1.0))
                    conn = add_lane(kind="connector", road=lane_in["road"], edge=-1, dir=0, index=0, count=1,
                                    width=lane_in["width"], speed=round(min(lane_in["speed"], lane_out["speed"]) *
                                                                        (0.85 if turn == "straight" else 0.55), 2),
                                    bus=lane_in["bus"] and lane_out["bus"], pts=pts, junction=n["id"],
                                    turn=turn, start=n["id"], end=n["id"])
                    conn["next"] = [lane_out["id"]]
                    lane_in["next"].append(conn["id"])

    # ---- signals: group approaches by axis ----
    sig_pts = [tuple(p) for p in plate.get("hints", {}).get("signals", [])]
    for n in nodes:
        n["signal"] = False
        if n.get("terminal") or n.get("degree", 0) < 3:
            continue
        if not any(math.dist((n["x"], n["y"]), q) < SIGNAL_RADIUS for q in sig_pts):
            continue
        n["signal"] = True
        rows = incoming.get(n["id"], [])
        if not rows:
            continue
        ref = end_tangent(rows[0][0])
        for row in rows:
            t = end_tangent(row[0])
            axis = abs(ref[0] * t[0] + ref[1] * t[1])  # |cos| of the angle between the approach axes
            g = 0 if axis > 0.6 else 1
            for lane in row:
                lane["group"] = g

    # ---- bus stops: kerb lanes of bus roads near the plate's stop hints ----
    kerb_lanes = [ln for ln in lanes if ln["kind"] == "lane" and ln["bus"] and ln["index"] == ln["count"] - 1]
    for stop in plate.get("hints", {}).get("bus_stops", []):
        q = tuple(stop["xy"])
        best_by_dir = {}
        for ln in kerb_lanes:
            s, d = project(ln["pts"], q)
            if d > STOP_RADIUS:
                continue
            L = seg_len(ln["pts"])
            if s < 12.0 or s > L - 6.0:
                continue
            key = (ln["road"], ln["dir"])
            if key not in best_by_dir or d < best_by_dir[key][0]:
                best_by_dir[key] = (d, ln, s)
        for d, ln, s in best_by_dir.values():
            ln["stops"].append(round(s, 1))

    # ---- walks: footpath centre lines ----
    walks = []
    for r in roads:
        if r["w"] < MIN_ROAD_W:
            continue
        off = AVENUE_FOOT_CENTRE if r["median"] > 0 else r["w"] / 2 + WALK_OFFSET_SIDE
        base = resample(r["pts"], 4.0)
        for side in (1, -1):
            pts = offset_left(base, off * side)
            walks.append({"id": len(walks), "road": r["id"], "y": 0.2 if r["median"] > 0 else 0.06,
                          "pts": [to_web(p) for p in resample(pts, 6.0)]})

    # ---- output ----
    out_lanes = []
    for ln in lanes:
        item = {"id": ln["id"], "kind": ln["kind"], "road": ln["road"], "edge": ln["edge"], "dir": ln["dir"],
                "index": ln["index"], "count": ln["count"], "width": ln["width"], "speed": ln["speed"],
                "bus": ln["bus"], "junction": ln["junction"], "group": ln["group"],
                "pts": [to_web(p) for p in ln["pts"]], "next": ln["next"]}
        if ln.get("turn"):
            item["turn"] = ln["turn"]
        if ln["stops"]:
            item["stops"] = sorted(ln["stops"])
        out_lanes.append(item)
    out = {
        "version": 1,
        "coords": "three.js: x = east, y = up, z = -north; metres; drive on the left",
        "y": ROAD_Y,
        "lanes": out_lanes,
        "junctions": [{"id": n["id"], "x": round(n["x"], 2), "z": round(-n["y"], 2), "signal": n.get("signal", False),
                       "degree": n.get("degree", 0)} for n in nodes],
        "walks": walks,
        "roads": [{"id": rr["id"], "name": rr.get("name"), "cls": rr["cls"], "width": rr["width"],
                   "median": float(rr.get("median_w") or 0.0),
                   "pts": [to_web(p) for p in resample(plate["avenue"]["polyline"] if rr.get("avenue") else rr["pts"],
                                                         8.0)]} for rr in plate["roads"]],
    }
    stats = {
        "roads": len(roads), "nodes": len(nodes), "edges": len(edges),
        "lanes": sum(1 for ln in lanes if ln["kind"] == "lane"),
        "connectors": sum(1 for ln in lanes if ln["kind"] == "connector"),
        "dead_ends": sum(1 for ln in lanes if ln["kind"] == "lane" and not ln["next"]),
        "signals": sum(1 for n in nodes if n.get("signal")),
        "stops": sum(len(ln["stops"]) for ln in lanes),
        "walks": len(walks),
        "lane_km": round(sum(seg_len(ln["pts"]) for ln in lanes) / 1000, 2),
    }
    return out, stats


def preview(data, path, size=1600):
    from PIL import Image, ImageDraw  # noqa: PLC0415

    img = Image.new("RGB", (size, size), (246, 244, 238))
    dr = ImageDraw.Draw(img)

    def px(p):
        return ((p[0] + 400) / 800 * size, (p[1] + 400) / 800 * size)

    for r in data["roads"]:
        dr.line([px(p) for p in r["pts"]], fill=(210, 205, 196), width=max(1, int(r["width"] / 800 * size)))
    for w in data["walks"]:
        dr.line([px(p) for p in w["pts"]], fill=(170, 200, 160), width=1)
    rng = random.Random(3)
    for ln in data["lanes"]:
        if ln["kind"] == "connector":
            col = (230, 140, 40)
        else:
            col = (40, 90, 200) if ln["dir"] > 0 else (200, 50, 70)
        dr.line([px(p) for p in ln["pts"]], fill=col, width=1)
        if ln["kind"] == "lane" and len(ln["pts"]) > 2 and rng.random() < 0.5:
            a, b = ln["pts"][len(ln["pts"]) // 2 - 1], ln["pts"][len(ln["pts"]) // 2]
            pa, pb = px(a), px(b)
            dr.ellipse([pb[0] - 2, pb[1] - 2, pb[0] + 2, pb[1] + 2], fill=col)
        for s in ln.get("stops", []):
            acc = 0.0
            for i in range(1, len(ln["pts"])):
                d = math.dist(ln["pts"][i - 1], ln["pts"][i])
                if acc + d >= s:
                    q = px(ln["pts"][i])
                    dr.rectangle([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], outline=(0, 140, 0), width=2)
                    break
                acc += d
    for j in data["junctions"]:
        q = px((j["x"], j["z"]))
        col = (220, 0, 0) if j["signal"] else (60, 60, 60)
        dr.ellipse([q[0] - 3, q[1] - 3, q[0] + 3, q[1] + 3], outline=col, width=2)
    img.save(path)


def main_lanes(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plate", default=str(Path.home() / "indiranagar/plate/plate_b.json"))
    ap.add_argument("--out", default=str(Path.home() / "indiranagar/out_traffic/lanes.json"))
    ap.add_argument("--preview", default=None)
    args = ap.parse_args(argv)
    plate = json.loads(Path(args.plate).expanduser().read_text())
    data, stats = build_lanes(plate)
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    print(f"LANES {json.dumps(stats)} bytes={out.stat().st_size}")
    if args.preview:
        try:
            preview(data, Path(args.preview).expanduser())
        except ImportError:  # Blender's python has no PIL: `python3 export_vehicles.py preview LANES PNG`
            print("PREVIEW skipped (no PIL); run the preview mode with the system python3")



# ------------------------------------------------------------------ vehicle templates (Blender) ---
AUTO_SEEDS = (400, 403, 401)  # green + yellow hood, black + yellow, green under a black hood (props/avenue_dressing)
CARS = (("hatch_white", "hatch", "#E9E9E4", 300), ("sedan_silver", "sedan", "#A7ABAE", 301),
        ("hatch_red", "hatch", "#A31E23", 302), ("suv_white", "suv", "#E9E9E4", 303),
        ("sedan_grey", "sedan", "#6B6F73", 304), ("hatch_blue", "hatch", "#23407A", 305),
        ("suv_black", "suv", "#17181A", 306), ("hatch_yellow", "hatch", "#D8A21E", 308))
SCOOTERS = ((502, False), (507, "side"), (512, True), (521, False))
BIKES = ((516, True), (529, False), (537, False))
BUSES = ((0, "blue"), (2, "classic"))
WALKER_SEEDS = (0, 1, 2, 4, 5, 7, 8, 11)
DOG_COATS = (("#B8844E", "#8A5A2E"), ("#2A2522", "#4A3F38"), ("#D9C3A0", "#A07850"))


class Tagger:
    """Routes faces a builder adds while a tag is active into their own part (wheel_i / leg_i)."""

    def __init__(self, pv):
        self.pv = pv
        self.tag = None
        self.count = 0
        self.orig_add = pv.Geo.add
        self.orig_commit = pv.commit
        tagger = self

        def add(geo, *a, **k):
            n0 = len(geo.faces)
            tagger.orig_add(geo, *a, **k)
            if tagger.tag is not None:
                tags = geo.__dict__.setdefault("tags", {})
                for fi in range(n0, len(geo.faces)):
                    tags[fi] = tagger.tag

        pv.Geo.add = add
        for name in ("wheel", "_tw_alloy", "_tw_spoked", "_tw_tyre"):
            setattr(pv, name, self.wrap(getattr(pv, name), "wheel"))
        pv._legs = self.wrap(pv._legs, "pleg")
        pv.commit = self.commit

    def wrap(self, fn, kind):
        tagger = self

        def inner(*a, **k):
            if tagger.tag is not None:
                return fn(*a, **k)
            tagger.tag = f"{kind}_{tagger.count}"
            tagger.count += 1
            try:
                return fn(*a, **k)
            finally:
                tagger.tag = None

        return inner

    def reset(self):
        self.count = 0

    def commit(self, kit, geo, **kw):
        tags = geo.__dict__.get("tags", {})
        if not tags:
            return self.orig_commit(kit, geo, **kw)
        groups = {}
        for fi in range(len(geo.faces)):
            tag = tags.get(fi, "body")
            if tag.startswith("pleg"):  # a person's legs come from one _legs call: split by side
                idx = geo.faces[fi][0]
                cx = sum(geo.verts[i].x for i in idx) / len(idx)
                tag = "leg_0" if cx >= 0 else "leg_1"
            groups.setdefault(tag, []).append(fi)
        base = kit.current_layer()
        for tag, fis in groups.items():
            sub = self.pv.Geo()
            sub.reg = geo.reg
            remap = {}
            for fi in fis:
                idx, col, mat, gw = geo.faces[fi]
                new = []
                for i in idx:
                    if i not in remap:
                        remap[i] = len(sub.verts)
                        sub.verts.append(geo.verts[i])
                    new.append(remap[i])
                sub.faces.append((tuple(new), col, mat, gw))
            if tag == "body":
                sub.plates = geo.plates
            with kit.layer(f"{base}|{tag}"):
                self.orig_commit(kit, sub, **kw)
        return None


def _dog(pv, g, coat, dark, tagger):
    """Bengaluru street dog (Indian pariah): 0.55 m at the shoulder, 0.95 m nose to rump, sickle tail."""
    M = pv.MATTE
    g.ellipsoid((0, 0.02, 0.44), (0.12, 0.3, 0.13), 10, 7, coat, M)
    g.ellipsoid((0, -0.2, 0.47), (0.125, 0.14, 0.155), 10, 7, coat, M)
    g.ellipsoid((0, -0.02, 0.37), (0.09, 0.22, 0.07), 8, 5, pv.blend(coat, "#F0E2C8", 0.35), M)
    g.tube([(0, -0.28, 0.52), (0, -0.37, 0.62)], [0.07, 0.058], n=8, col=coat, mat=M)
    g.ellipsoid((0, -0.42, 0.66), (0.075, 0.095, 0.075), 8, 6, coat, M)
    g.ellipsoid((0, -0.52, 0.635), (0.04, 0.07, 0.038), 8, 5, dark, M)
    g.ellipsoid((0, -0.585, 0.648), (0.018, 0.014, 0.014), 6, 4, "#151312", pv.GLOSS)
    for s in (1, -1):
        g.tube([(s * 0.045, -0.41, 0.71), (s * 0.055, -0.4, 0.79)], [0.03, 0.004], n=5, col=dark, mat=M)
        g.ellipsoid((s * 0.038, -0.49, 0.685), (0.011, 0.008, 0.009), 5, 3, "#151312", pv.GLOSS)
    g.tube([(0, 0.3, 0.5), (0, 0.4, 0.6), (0, 0.38, 0.7), (0.02, 0.3, 0.7)], [0.035, 0.028, 0.02, 0.008], n=6,
           col=coat, mat=M)
    legs = ((1, -0.2), (-1, -0.2), (1, 0.21), (-1, 0.21))
    for i, (s, y) in enumerate(legs):
        tagger.tag = f"leg_{i}"
        g.tube([(s * 0.07, y, 0.42), (s * 0.068, y - 0.01, 0.2), (s * 0.066, y - 0.015, 0.03)], [0.038, 0.024, 0.02],
               n=6, col=coat, mat=M)
        g.ellipsoid((s * 0.066, y - 0.035, 0.022), (0.026, 0.04, 0.02), 6, 3, dark, M)
        tagger.tag = None


def _cow(pv, g, tagger):
    """Hallikar-type zebu cow, the kind that parks itself on Bengaluru side streets: grey-white, hump, dewlap,
    long swept horns (painted tips), 1.3 m at the hump."""
    M = pv.MATTE
    hide, shade_c, dark = "#D8D4CB", "#B9B2A6", "#3A3530"
    g.ellipsoid((0, 0.05, 1.02), (0.3, 0.78, 0.34), 12, 8, hide, M)
    g.ellipsoid((0, -0.55, 1.08), (0.27, 0.3, 0.33), 10, 7, hide, M)
    g.ellipsoid((0, -0.52, 1.38), (0.14, 0.17, 0.13), 8, 6, shade_c, M)  # hump
    g.ellipsoid((0, -0.72, 0.82), (0.06, 0.2, 0.2), 8, 6, hide, M)  # dewlap
    g.tube([(0, -0.78, 1.18), (0, -0.98, 1.2)], [0.14, 0.11], n=8, col=hide, mat=M)
    g.ellipsoid((0, -1.1, 1.14), (0.12, 0.2, 0.13), 10, 7, hide, M)
    g.ellipsoid((0, -1.28, 1.06), (0.085, 0.08, 0.075), 8, 5, dark, M)
    for s in (1, -1):
        g.tube([(s * 0.07, -1.02, 1.25), (s * 0.16, -1.0, 1.38), (s * 0.19, -0.96, 1.5)], [0.028, 0.02, 0.008], n=6,
               colfn=lambda i, k, cc: ("#C98A2E" if i >= 2 else "#6B5E50", M))
        g.ellipsoid((s * 0.16, -1.02, 1.16), (0.09, 0.03, 0.035), 6, 4, shade_c, M)
        g.ellipsoid((s * 0.085, -1.18, 1.18), (0.014, 0.012, 0.014), 5, 3, "#141210", pv.GLOSS)
    g.tube([(0, 0.8, 1.2), (0, 0.9, 0.9), (0, 0.92, 0.55)], [0.035, 0.025, 0.02], n=6, col=hide, mat=M)
    g.ellipsoid((0, 0.92, 0.48), (0.04, 0.04, 0.09), 6, 4, dark, M)
    legs = ((1, -0.5), (-1, -0.5), (1, 0.55), (-1, 0.55))
    for i, (s, y) in enumerate(legs):
        tagger.tag = f"leg_{i}"
        g.tube([(s * 0.17, y, 0.95), (s * 0.16, y + 0.02, 0.5), (s * 0.155, y, 0.08)], [0.08, 0.05, 0.042], n=7,
               col=hide, mat=M)
        g.ellipsoid((s * 0.155, y - 0.01, 0.045), (0.05, 0.06, 0.045), 6, 3, dark, M)
        tagger.tag = None


def main_vehicles(argv):
    import bpy  # noqa: PLC0415
    from mathutils import Matrix, Vector  # noqa: PLC0415

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path.home() / "indiranagar/out_traffic/vehicles.glb"))
    ap.add_argument("--render", default=None)
    ap.add_argument("--samples", type=int, default=48)
    args = ap.parse_args(argv)

    sys.path.insert(0, str(BLENDER_DIR))
    sys.path.insert(0, str(PYLIB))
    from kit import core as kit  # noqa: PLC0415
    from props import people_vehicles as pv  # noqa: PLC0415

    kit.reset()
    kit.WEB = True
    kit.build_base_materials()
    pv.materials(kit)
    tagger = Tagger(pv)

    templates = []  # (name, kind, fn)
    for i, seed in enumerate(AUTO_SEEDS):
        templates.append((f"veh_auto_{i}", "auto", lambda seed=seed: pv.auto_rickshaw(kit, seed)))
    for name, body, paint, seed in CARS:
        templates.append((f"veh_car_{name}", "car", lambda seed=seed, body=body, paint=paint: pv.car(kit, seed, body, paint)))
    for i, (seed, pil) in enumerate(SCOOTERS):
        templates.append((f"veh_scooter_{i}", "scooter",
                          lambda seed=seed, pil=pil: pv.scooter(kit, seed, rider=True, pillion=pil)))
    for i, (seed, pil) in enumerate(BIKES):
        templates.append((f"veh_bike_{i}", "bike",
                          lambda seed=seed, pil=pil: pv.motorcycle(kit, seed, rider=True, pillion=pil)))
    for seed, livery in BUSES:
        templates.append((f"veh_bus_{livery}", "bus", lambda seed=seed: pv.bus(kit, seed)))
    for i, seed in enumerate(WALKER_SEEDS):
        templates.append((f"walker_{i}", "walker", lambda seed=seed: pv.person(kit, seed, pose="stand")))

    def dog_fn(coat, dark):
        g = pv.Geo()
        _dog(pv, g, coat, dark, tagger)
        pv.commit(kit, g, grime=0.2, grime_top=0.3, mottle=0.3, seed=7)

    def cow_fn():
        g = pv.Geo()
        _cow(pv, g, tagger)
        pv.commit(kit, g, grime=0.45, grime_top=0.5, mottle=0.35, seed=11)

    for i, (coat, dark) in enumerate(DOG_COATS):
        templates.append((f"dog_{i}", "dog", lambda coat=coat, dark=dark: dog_fn(coat, dark)))
    templates.append(("cow_0", "cow", cow_fn))

    for name, _kind, fn in templates:
        tagger.reset()
        with kit.layer(name):
            fn()
    made = pv.bake(kit)
    made += kit.finalize()

    # ---- assemble: root empty per template, body meshes, one joined object per wheel / leg ----
    stats = {}
    roots = []
    by_layer = {}
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.get("layer"):
            by_layer.setdefault(o["layer"], []).append(o)
    for name, kind, _fn in templates:
        root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(root)
        root["kind"] = kind
        roots.append(root)
        parts = {k: v for k, v in by_layer.items() if k == name or k.startswith(name + "|")}
        tris = 0
        for layer_name, objs in sorted(parts.items()):
            tag = layer_name.split("|", 1)[1] if "|" in layer_name else "body"
            for o in objs:
                tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
            if tag == "body":
                for o in objs:
                    o.name = f"{name}__{o.active_material.name if o.active_material else 'mat'}"
                    o.parent = root
                continue
            target = objs[0]
            if len(objs) > 1:
                with bpy.context.temp_override(active_object=target, selected_editable_objects=objs,
                                               selected_objects=objs):
                    bpy.ops.object.join()
            vs = [v.co for v in target.data.vertices]
            lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
            hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
            if tag.startswith("wheel"):
                pivot = (lo + hi) / 2
            else:  # leg: hinge at the hip, top centre of the limb
                top = [v for v in vs if v.z > hi.z - 0.03]
                pivot = Vector((sum(v.x for v in top) / len(top), sum(v.y for v in top) / len(top), hi.z))
            target.data.transform(Matrix.Translation(-pivot))
            target.location = pivot
            target.name = tag
            target.parent = root
        lo, hi = kit.bounds([c for c in root.children])
        stats[name] = {"tris": tris, "size": [round(hi.x - lo.x, 2), round(hi.y - lo.y, 2), round(hi.z - lo.z, 2)],
                       "parts": sorted(parts)}
        print(f"TEMPLATE {name} tris={tris} size={stats[name]['size']} parts={len(parts)}")

    # ---- export (roots + children; Draco + WebP like the district layers) ----
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for root in roots:
        root.select_set(True)
        for c in root.children_recursive:
            c.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_extras=True,
        export_image_format="WEBP",
        export_image_quality=80,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
    )
    total = sum(v["tris"] for v in stats.values())
    print(f"VEHICLES glb={out} mb={out.stat().st_size / 1e6:.2f} templates={len(roots)} tris={total}")
    (out.parent / "vehicles_stats.json").write_text(json.dumps(stats, indent=1))

    if args.render:
        x = 0.0
        for root in roots:
            lo, hi = kit.bounds(list(root.children))
            w = hi.x - lo.x
            root.location = (x + w / 2, 0, 0)
            x += w + 0.6
        with kit.layer("ground"):
            kit.box("asphalt", -2, -8, -0.05, x + 2, 8, 0.0)
        kit.finalize()
        kit.setup_world()
        kit.camera((x / 2, 0, 1.0), Vector((-0.35, -1.0, 0.45)), x * 0.62, lens=50)
        kit.render(Path(args.render).expanduser(), samples=args.samples, transparent=False, width=2400, height=700)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    mode = argv[0] if argv else "lanes"
    if mode == "lanes":
        main_lanes(argv[1:])
    elif mode == "preview":
        preview(json.loads(Path(argv[1]).expanduser().read_text()), Path(argv[2]).expanduser())
    elif mode == "vehicles":
        main_vehicles(argv[1:])
