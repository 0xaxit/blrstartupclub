"""Outskirts: a cheap, low-LOD city ring around the plate, so the map camera never sees a void or a plinth.

district.build_outskirts() calls build(kit, ctx) inside kit.layer("outskirts"); the layer exports as
outskirts.glb (eager). Everything is generated from the plate JSON, deterministically:

  * Roads: every plate road (and the Purple Line viaduct) that reaches the plate edge carries on
    outwards with its class, width, median and footpaths (100 Feet Road, CMH Road, 80 Feet Road,
    Double Road, 12th Main, ...). The blocks between them are split by residential streets into
    city blocks (split streets stop EDGE_KEEP short of the plate, so none dead-ends into a plate house).
  * Blocks: residential lots (recursive splits, inset buildings with storeys by distance), a few parks
    (lawn, ring path, dense groves) and office campuses (towers on a plaza). Lakes that touch the plate
    edge (Plate Lake) continue outwards with the same depth bands and sandy banks (extend_lakes()).
  * Trees: canopy.py crowns (instanced): kerb rows on every street and groves in the open ground.
  * Detail decays outward (distance d from the plate edge):
      d < NEAR   textured facades, parapets, kerbs, lane markings, roof tanks / solar, "near" crowns
      d < MID    painted walls, flat roofs, kerbs, "far" crowns
      beyond     larger lots, plain boxes, sparser roof detail
    Past the ring an apron (APRON_W) of painted far-city ground runs out into the fog.

ctx (types.SimpleNamespace built by district.build_outskirts):
    data, extent (shapely box of the plate), clip (optional box limiting the ring, for iteration),
    face(mat, pts, uvs=None), fill(mat, geom, z, tiled=False), walls(mat, geom, z0, z1, inward=False),
    box(mat, cx, cy, ang, sx, sy, z0, z1, top_mat=None, bottom=True), facade(mat, a, b, z0, z1, u0, bays, tile_h),
    put(key, x, y, rot=0, z=0, scale=1), log(msg), work (Path),
    palette [(name, weight)], styles, roofs [(mat, weight)], foot_w(cls) -> metres, path_classes, big, marked,
    z: dict(road, sidewalk, foot, mark, lake, park), floor_h, parapet_h, bay_w, tile_bays, tile_h,
    deck (z0, z1), pillar_step
Materials are the district's (asphalt, sidewalk, footpath, kerb, yard, garden, grass, park_path, marking,
marking_yellow, water*, sand_shore, viaduct, purple, concrete, facade_*, plain_*, roof_*) plus
outskirts_tower (generated glazing) and outskirts_far (painted far-city ground).
Budget: outskirts.glb <= 2.5 MB, 512 px textures (district.export_outskirts caps them).
"""

import math
import random

import numpy as np
import shapely
from shapely import contains_xy, get_parts
from shapely.affinity import scale as sscale
from shapely.geometry import LineString, Point, Polygon, box as sbox
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from props import canopy

RING_W = 380.0  # built ring beyond the plate edge
APRON_W = 2800.0  # painted far-city ground beyond the ring (fog swallows it)
NEAR = 120.0
MID = 250.0
EDGE_KEEP = 18.0
SEAM_LAP = 0.4
SIDEWALK_W = 1.6
SPLIT_W = 7.0  # residential split streets
SPLIT_W_BIG = 9.0  # every few splits of a big block become a tertiary street
BLOCK_MAX = {"near": 9000.0, "mid": 12000.0, "far": 16000.0}
LOT_AREA = {"near": (130.0, 330.0), "mid": (200.0, 560.0), "far": (320.0, 900.0)}
SETBACK = {"near": (0.9, 1.8), "mid": (1.0, 2.2), "far": (1.2, 2.8)}
FLOORS = {"near": ((2, 8), (3, 30), (4, 34), (5, 20), (6, 8)),
          "mid": ((3, 22), (4, 30), (5, 24), (6, 14), (7, 6), (9, 4)),
          "far": ((3, 18), (4, 26), (5, 24), (6, 16), (8, 10), (10, 6))}
TALL_RATE = {"near": 0.0, "mid": 0.03, "far": 0.05}
PARK_RATE = 0.07
GARDEN_LOT_RATE = {"near": 0.14, "mid": 0.18, "far": 0.22}  # lots left as tree gardens (the reference is lush)
CAMPUS_RATE = {"near": 0.03, "mid": 0.08, "far": 0.1}
STREET_TREE_STEP = {"near": 10.5, "mid": 12.5, "far": 14.0}
YARD_TREE_AREA = {"near": 95.0, "mid": 120.0, "far": 150.0}
PARK_TREE_AREA = 55.0
TANK_RATE = 0.45
SOLAR_RATE = 0.18
EXTEND_STEP = 40.0
# draw calls: every material is one merged draw over the whole ring, so the ring uses a subset
WALL_TONES = ("cream", "white", "butter", "peach", "powder", "blush")
NEAR_TONES = ("cream", "white", "peach", "powder")
NEAR_STYLES = ("modern", "classic")
RING_ROOFS = ("roof_slab", "roof_warm", "roof_coat")
TOWER_TEX_PX = 256
FAR_TEX_PX = 512
FAR_TEX_TILE = 220.0  # metres per far-city texture repeat


def tier_of(d):
    return "near" if d < NEAR else "mid" if d < MID else "far"


def wpick(rng, pairs):
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


# ================================================================ lakes ===
def extend_lakes(data, extent):
    """Full (unclipped) lake polygons: a lake touching the plate edge is mirrored across that edge (and
    corner) and softened, so it carries on into the outskirts. Shared by district.py (depth bands) and
    the outskirts build, so both halves agree on the shoreline."""
    x0, y0, x1, y1 = extent.bounds
    out = []
    for w in data.get("water", []):
        if w.get("kind") == "drain":
            continue
        poly = orient(Polygon(w["ring"]).buffer(0), 1.0)
        if poly.is_empty:
            continue
        bx0, by0, bx1, by1 = poly.bounds
        touch_x = [x for x, hit in ((x0, bx0 <= x0 + 1), (x1, bx1 >= x1 - 1)) if hit]
        touch_y = [y for y, hit in ((y0, by0 <= y0 + 1), (y1, by1 >= y1 - 1)) if hit]
        if not touch_x and not touch_y:
            out.append(poly)
            continue
        parts = [poly]
        for x in touch_x:
            parts.append(sscale(poly, -0.85, 1.0, origin=(x, 0)))
        for y in touch_y:
            parts.append(sscale(poly, 1.0, -0.85, origin=(0, y)))
        for x in touch_x:
            for y in touch_y:
                parts.append(sscale(poly, -0.8, -0.8, origin=(x, y)))
        full = unary_union(parts).buffer(32, quad_segs=8).buffer(-32, quad_segs=8)  # round the mirrored joins
        full = full.buffer(-22, quad_segs=8).buffer(22, quad_segs=8)  # and the mirrored straight corners
        if full.geom_type == "Polygon":
            full = _wobble(full, extent)
        full = full.union(poly)  # never shrink the plate's own shoreline
        out.append(orient(full, 1.0) if full.geom_type == "Polygon" else full)
    return out


def _wobble(poly, extent, amp=10.0):
    """Natural shoreline outside the plate: radial sine wobble growing with distance from the edge."""
    coords = list(shapely.segmentize(poly.exterior, 6.0).coords)[:-1]
    c = poly.centroid
    out, s = [], 0.0
    for i, (x, y) in enumerate(coords):
        if i:
            s += math.dist(coords[i - 1], (x, y))
        k = 0.0 if contains_xy(extent, x, y) else min(1.0, extent.exterior.distance(Point(x, y)) / 30.0)
        if k > 0:
            dx, dy = x - c.x, y - c.y
            n = math.hypot(dx, dy) or 1.0
            off = amp * k * (math.sin(s / 41.0) + 0.6 * math.sin(s / 17.0 + 1.3))
            x, y = x + dx / n * off, y + dy / n * off
        out.append((x, y))
    fixed = Polygon(out).buffer(0)
    return fixed if fixed.geom_type == "Polygon" else poly


# ================================================================ roads ===
def _edge_dist(extent, x, y):
    return extent.exterior.distance(Point(x, y))


def _extend(pts, extent, length, rng, wobble):
    """Polyline continuing `pts` (whose last point sits on the plate edge) outwards."""
    tail = LineString(pts)
    back = tail.interpolate(max(0.0, tail.length - 25.0))
    ex, ey = pts[-1]
    dx, dy = ex - back.x, ey - back.y
    n = math.hypot(dx, dy) or 1.0
    dx, dy = dx / n, dy / n
    # leave the plate outwards: if the tail runs along the edge, bend it out
    cx, cy = extent.centroid.x, extent.centroid.y
    x0, y0, x1, y1 = extent.bounds
    if abs(ex - x0) < 3 or abs(ex - x1) < 3:
        out = (math.copysign(1.0, ex - cx), 0.0)
    else:
        out = (0.0, math.copysign(1.0, ey - cy))
    if dx * out[0] + dy * out[1] < 0.35:
        dx, dy = dx + out[0] * 0.8, dy + out[1] * 0.8
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
    line = [(ex - dx * 2.0, ey - dy * 2.0), (ex, ey)]
    ang = math.atan2(dy, dx)
    s = 0.0
    while s < length:
        ang += math.radians(rng.uniform(-wobble, wobble))
        x, y = line[-1]
        line.append((x + math.cos(ang) * EXTEND_STEP, y + math.sin(ang) * EXTEND_STEP))
        s += EXTEND_STEP
    return line


def extend_roads(ctx, outer, rng):
    """Plate roads that reach the plate edge, continued to the outer ring edge."""
    out = []
    reach = RING_W * 1.8
    for r in ctx.data["roads"]:
        if r["cls"] in ctx.path_classes or r.get("bridge"):
            continue
        pts = [tuple(p) for p in r["pts"]]
        if len(pts) < 2:
            continue
        w = r["width"] * (0.55 if r.get("oneway") and r["cls"] in ctx.big else 1.0)
        for seq in (pts, pts[::-1]):
            if _edge_dist(ctx.extent, *seq[-1]) > 3.0:
                continue
            wob = 1.0 if r["cls"] in ctx.big else 3.0
            line = LineString(_extend(seq, ctx.extent, reach, rng, wob)).intersection(outer)
            for part in get_parts(line):
                if part.geom_type == "LineString" and part.length > 5:
                    out.append({"cls": r["cls"], "w": w, "name": r.get("name"), "line": part,
                                "avenue": bool(r.get("avenue")), "median": 1.8 if r.get("avenue") else 0.0,
                                "foot": 4.0 if r.get("avenue") else ctx.foot_w(r["cls"])})
    return out


def extend_metro(ctx, outer, rng):
    out = []
    for pts in ctx.data.get("metro", {}).get("lines", []):
        pts = [tuple(p) for p in pts]
        for seq in (pts, pts[::-1]):
            if _edge_dist(ctx.extent, *seq[-1]) > 3.0:
                continue
            line = LineString(_extend(seq, ctx.extent, RING_W * 1.8, rng, 0.6)).intersection(outer)
            out += [p for p in get_parts(line) if p.geom_type == "LineString" and p.length > 5]
    return out


# ================================================================ splits ===
def _axis(poly):
    mrr = poly.minimum_rotated_rectangle
    c = list(mrr.exterior.coords)
    a, b = math.dist(c[0], c[1]), math.dist(c[1], c[2])
    if a >= b:
        ux, uy = c[1][0] - c[0][0], c[1][1] - c[0][1]
    else:
        ux, uy = c[2][0] - c[1][0], c[2][1] - c[1][1]
    n = math.hypot(ux, uy) or 1.0
    return ux / n, uy / n, max(a, b), min(a, b)


def _cut(poly, rng, lo=0.38, hi=0.62):
    """Cut line across the polygon's long axis: (centre point, direction along the cut)."""
    ux, uy, _, _ = _axis(poly)
    proj = [p[0] * ux + p[1] * uy for p in poly.exterior.coords]
    t = min(proj) + (max(proj) - min(proj)) * rng.uniform(lo, hi)
    c = poly.centroid
    off = t - (c.x * ux + c.y * uy)
    return (c.x + ux * off, c.y + uy * off), (-uy, ux)


def _band(centre, d, half, far=4000.0):
    cx, cy = centre
    dx, dy = d
    nx, ny = -dy, dx
    return Polygon([(cx - dx * far - nx * half, cy - dy * far - ny * half), (cx + dx * far - nx * half, cy + dy * far - ny * half),
                    (cx + dx * far + nx * half, cy + dy * far + ny * half), (cx - dx * far + nx * half, cy - dy * far + ny * half)])


def split_blocks(ctx, blocks, rng, keep_out):
    """Split big blocks with residential streets. Returns (blocks, streets[dict])."""
    queue = [(b, 0) for b in blocks]
    done, streets = [], []
    keep_pad = keep_out.buffer(SIDEWALK_W)
    while queue:
        poly, depth = queue.pop()
        if poly.area < 60:
            continue
        d = ctx.extent.exterior.distance(poly.centroid)
        tier = tier_of(d)
        _, _, long_, short = _axis(poly)
        if poly.area < BLOCK_MAX[tier] * rng.uniform(0.8, 1.2) or depth > 7 or short < 34:
            done.append(poly)
            continue
        centre, direction = _cut(poly, rng)
        w = SPLIT_W_BIG if (poly.area > 30000 and rng.random() < 0.5) else SPLIT_W
        half = w / 2 + SIDEWALK_W
        band = _band(centre, direction, half).intersection(poly).difference(keep_out)
        line = LineString([(centre[0] - direction[0] * 4000, centre[1] - direction[1] * 4000),
                           (centre[0] + direction[0] * 4000, centre[1] + direction[1] * 4000)])
        line = line.intersection(poly.buffer(SIDEWALK_W + 0.6)).difference(keep_pad)
        segs = [s for s in get_parts(line) if s.geom_type == "LineString" and s.length > 25]
        if not segs or band.is_empty:
            done.append(poly)
            continue
        kids = [k for k in get_parts(poly.difference(band.buffer(0.01))) if k.geom_type == "Polygon"]
        if len(kids) < 2 and max((k.area for k in kids), default=0) > 0.8 * poly.area:
            done.append(poly)
            continue
        for s in segs:
            streets.append({"cls": "tertiary" if w > SPLIT_W else "residential", "w": w, "name": None, "line": s,
                            "avenue": False, "median": 0.0, "foot": 0.0})
        queue += [(k, depth + 1) for k in kids]
    return done, streets


def split_lots(poly, rng, area_rng, depth=0):
    """Recursive half-splits (no streets) down to lots of area in area_rng."""
    target = rng.uniform(*area_rng)
    if poly.area <= target or depth > 9:
        return [poly]
    _, _, long_, short = _axis(poly)
    if long_ < 9:
        return [poly]
    centre, direction = _cut(poly, rng, 0.4, 0.6)
    band = _band(centre, direction, 0.05)
    out = []
    for k in get_parts(poly.difference(band)):
        if k.geom_type == "Polygon" and k.area > 8:
            out += split_lots(k, rng, area_rng, depth + 1)
    return out or [poly]


# ============================================================ materials ===
def materials(kit, ctx):
    from props import ghibli

    if "outskirts_tower" not in kit.MATS:
        n = TOWER_TEX_PX
        img = np.zeros((n, n, 3), dtype=np.float32)
        glass = np.array([0.36, 0.5, 0.6])
        glass_hi = np.array([0.6, 0.72, 0.8])
        frame = np.array([0.93, 0.93, 0.91])
        yy, xx = np.mgrid[0:n, 0:n]
        floor_px = n // 4  # 4 floors per tile
        bay_px = n // 4  # 4 bays per tile
        g = (yy % floor_px) / floor_px
        sky = glass + (glass_hi - glass) * (1 - g)[..., None] * 0.7
        img[:] = sky
        spandrel = (yy % floor_px) < floor_px * 0.22
        mullion = (xx % bay_px) < 3
        img[spandrel] = frame * 0.96
        img[mullion] = frame
        img = img[::-1]  # v = 0 at the bottom of each floor
        image = ghibli.save_image("outskirts_tower_tex", img, ctx.work)
        ghibli.paint(kit, "outskirts_tower", "#FFFFFF", image, tile=1.0, rough=0.35)
    if "outskirts_far" not in kit.MATS:
        image = _far_city_image(ctx.work)
        ghibli.paint(kit, "outskirts_far", "#FFFFFF", image, tile=FAR_TEX_TILE, rough=0.95)
    for m in ("roof_slab", "roof_warm", "roof_coat", "garden", "grass", "yard", "park_path", "sidewalk", "footpath",
              "kerb", "asphalt", "marking", "marking_yellow", "viaduct", "purple", "concrete", "water", "water_mid",
              "water_shallow", "sand_shore"):
        if m not in kit.MATS:
            ghibli.paint(kit, m, "#CCCCCC")
            ctx.log(f"outskirts: material {m} missing, grey stand-in")


def _far_city_image(work):
    """Painted far-city ground for the apron: blocks of roof tones and canopy with pale streets."""
    from props import ghibli

    rng = np.random.default_rng(97)
    n = FAR_TEX_PX
    img = np.zeros((n, n, 3), dtype=np.float32)
    road = np.array([0.74, 0.73, 0.70])
    img[:] = road
    roofs = [np.array(c) for c in ((0.88, 0.86, 0.82), (0.8, 0.78, 0.74), (0.9, 0.8, 0.7), (0.7, 0.71, 0.72),
                                   (0.84, 0.6, 0.5))]
    greens = [np.array(c) for c in ((0.33, 0.52, 0.3), (0.4, 0.6, 0.33), (0.27, 0.45, 0.3))]
    step = n // 8
    for bi in range(8):
        for bj in range(8):
            x0 = bi * step + 3
            y0 = bj * step + 3
            x1 = x0 + step - 6
            y1 = y0 + step - 6
            img[y0:y1, x0:x1] = greens[rng.integers(3)] * 1.05
            for _ in range(rng.integers(5, 11)):
                w, h = rng.integers(6, 22, 2)
                px, py = rng.integers(x0, max(x0 + 1, x1 - w)), rng.integers(y0, max(y0 + 1, y1 - h))
                img[py:py + h, px:px + w] = roofs[rng.integers(len(roofs))] * rng.uniform(0.92, 1.04)
    noise = ghibli.value_noise(n, 12, 41)[..., None]
    for _ in range(240):  # tree clumps over everything
        cx, cy = rng.integers(0, n, 2)
        r = rng.integers(2, 6)
        img[max(0, cy - r):cy + r, max(0, cx - r):cx + r] = greens[rng.integers(3)] * rng.uniform(0.85, 1.1)
    img = img * (0.92 + 0.12 * noise)
    return ghibli.save_image("outskirts_far_tex", np.clip(img, 0, 1), work)


# ============================================================== builders ===
def _ring_pts(poly):
    return list(orient(poly, 1.0).exterior.coords)[:-1]


def building(ctx, poly, floors, tier, rng, tall=False):
    """Walls + roof (+ parapet and roof clutter near the plate). Returns the roof height."""
    H = floors * ctx.floor_h
    ring = _ring_pts(poly)
    if len(ring) < 3:
        return 0.0
    if tall:
        wall = "outskirts_tower"
    elif tier == "near":
        tone = wpick(rng, [(n, w) for n, w in ctx.palette if n in NEAR_TONES])
        wall = f"facade_{tone}_{rng.choice(NEAR_STYLES)}"
    else:
        wall = f"plain_{wpick(rng, [(n, w) for n, w in ctx.palette if n in WALL_TONES])}"
    roof = wpick(rng, [(n, w) for n, w in ctx.roofs if n in RING_ROOFS])
    parapet = tier != "far" or tall
    top = H + (ctx.parapet_h if parapet else 0.0)
    u = 0.0
    u_off = rng.randrange(ctx.tile_bays) / ctx.tile_bays
    for a, b in zip(ring, ring[1:] + ring[:1]):
        L = math.dist(a, b)
        if L < 0.05:
            continue
        if tall:
            ctx.face(wall, [(a[0], a[1], 0.0), (b[0], b[1], 0.0), (b[0], b[1], top), (a[0], a[1], top)],
                     uvs=[(u / 12.0, 0.0), ((u + L) / 12.0, 0.0), ((u + L) / 12.0, top / (4 * ctx.floor_h)),
                          (u / 12.0, top / (4 * ctx.floor_h))])
        elif tier == "near":
            bays = max(1, round(L / ctx.bay_w))
            ctx.facade(wall, a, b, 0.0, top, u_off, bays, ctx.tile_h)
        else:
            ctx.face(wall, [(a[0], a[1], 0.0), (b[0], b[1], 0.0), (b[0], b[1], top), (a[0], a[1], top)],
                     uvs=[(u / 3.0, 0.0), ((u + L) / 3.0, 0.0), ((u + L) / 3.0, top / 3.0), (u / 3.0, top / 3.0)])
        u += L
    inner = poly.buffer(-0.25, join_style="mitre") if parapet else None
    if parapet and inner is not None and inner.geom_type == "Polygon" and not inner.is_empty and inner.area > 4:
        iring = _ring_pts(inner)
        # parapet top (thin band) + inner faces, then the roof slab at H
        ctx.fill(roof, poly.difference(inner), top)
        for a, b in zip(iring, iring[1:] + iring[:1]):
            ctx.face(roof, [(b[0], b[1], H), (a[0], a[1], H), (a[0], a[1], top), (b[0], b[1], top)])
        ctx.face(roof, [(p[0], p[1], H) for p in iring])
    else:
        ctx.face(roof, [(p[0], p[1], top) for p in ring])
    return H


def roof_clutter(ctx, poly, H, rng):
    spots = poly.buffer(-1.4)
    if spots.is_empty or spots.area < 4:
        return
    c = spots.representative_point()
    if rng.random() < TANK_RATE:
        ctx.put("sintex", c.x, c.y, rng.uniform(0, 360), H)
        if poly.area > 140 and rng.random() < 0.4:
            minx, miny, maxx, maxy = spots.bounds
            for _ in range(6):
                x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
                if contains_xy(spots, x, y) and math.dist((x, y), (c.x, c.y)) > 2.2:
                    ctx.put("sintex", x, y, rng.uniform(0, 360), H)
                    break
    if rng.random() < SOLAR_RATE and poly.area > 70:
        ux, uy, _, _ = _axis(poly)
        free = spots.buffer(-1.0)
        if not free.is_empty:
            p = free.representative_point()
            if not rng.random() < TANK_RATE or math.dist((p.x, p.y), (c.x, c.y)) > 2.5:
                ctx.put(f"solar_{rng.choice((2, 3))}", p.x, p.y, math.degrees(math.atan2(uy, ux)), H)


class Trees:
    """Canopy crowns with a minimum spacing (grid hash)."""

    def __init__(self, ctx, rng, min_gap=3.6):
        self.ctx, self.rng, self.gap = ctx, rng, min_gap
        self.grid = {}
        self.count = 0

    def free(self, x, y, gap=None):
        g = gap or self.gap
        gx, gy = int(x // 8), int(y // 8)
        for i in (-1, 0, 1):
            for k in (-1, 0, 1):
                for px, py in self.grid.get((gx + i, gy + k), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < g * g:
                        return False
        return True

    def add(self, x, y, species, tier, z=0.0, h=None, gap=None):
        if not self.free(x, y, gap):
            return False
        self.grid.setdefault((int(x // 8), int(y // 8)), []).append((x, y))
        h = h or canopy.height(species, self.rng, far=tier == "far")
        self.ctx.put(canopy.key(species, "near" if tier == "near" else "far", self.rng), x, y,
                     self.rng.uniform(0, 360), z, h / canopy.REF_H)
        self.count += 1
        return True


def _scatter(poly, area_per, rng, margin=0.0):
    """Random points in a polygon, about one per area_per m2, grown in small clumps."""
    if poly.is_empty or poly.area < area_per * 0.5:
        return []
    inner = poly.buffer(-margin) if margin else poly
    if inner.is_empty:
        return []
    shapely.prepare(inner)
    minx, miny, maxx, maxy = inner.bounds
    target = max(1, int(inner.area / area_per))
    out, tries = [], 0
    while len(out) < target and tries < target * 8:
        tries += 1
        x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
        if contains_xy(inner, x, y):
            out.append((x, y))
            for _ in range(rng.choice((0, 1, 1, 2))):
                a, r = rng.uniform(0, math.tau), rng.uniform(4.0, 6.5)
                qx, qy = x + math.cos(a) * r, y + math.sin(a) * r
                if contains_xy(inner, qx, qy):
                    out.append((qx, qy))
    return out


# ================================================================ build ===
def build(kit, ctx):
    """Build the ring into the current kit layer. Returns a stats dict."""
    rng = random.Random(4041)
    stats = {"buildings": 0, "towers": 0, "parks": 0, "campuses": 0, "street_trees": 0, "yard_trees": 0,
             "park_trees": 0, "tanks_solar": 0}
    materials(kit, ctx)
    E = ctx.extent
    outer = E.buffer(RING_W, join_style="mitre")
    ring = outer.difference(E)
    if ctx.clip is not None:
        ring = ring.intersection(ctx.clip)
    shapely.prepare(ring)
    z = ctx.z

    def dist(x, y):
        return E.exterior.distance(Point(x, y))

    # ---- lakes that carry on across the plate edge
    lakes_full = extend_lakes(ctx.data, E)
    lake_full = unary_union(lakes_full) if lakes_full else Polygon()
    lake = lake_full.difference(E).intersection(ring)

    # ---- roads
    roads = extend_roads(ctx, outer, rng)
    metro = extend_metro(ctx, outer, rng)
    asphalt0 = unary_union([r["line"].buffer(r["w"] / 2, quad_segs=4) for r in roads]) if roads else Polygon()
    big = [r for r in roads if r["foot"] > 0]
    foot0 = unary_union([r["line"].buffer(r["w"] / 2 + r["foot"], quad_segs=4, cap_style="flat") for r in big]) if big else Polygon()
    street0 = asphalt0.buffer(SIDEWALK_W, quad_segs=3).union(foot0)
    lake_zone = lake_full.buffer(4.5) if not lake_full.is_empty else Polygon()
    metro_zone = unary_union([m.buffer(5.0) for m in metro]) if metro else Polygon()
    keep_out = E.buffer(EDGE_KEEP, join_style="mitre")
    blocks = [b for b in get_parts(outer.difference(E).difference(street0).difference(lake_zone)) if b.geom_type == "Polygon"]
    blocks, streets = split_blocks(ctx, blocks, rng, keep_out.union(lake_zone))
    roads_all = roads + streets
    asphalt = unary_union([asphalt0] + [s["line"].buffer(s["w"] / 2, cap_style="flat") for s in streets])
    sidewalk = unary_union([street0] + [s["line"].buffer(s["w"] / 2 + SIDEWALK_W, cap_style="flat") for s in streets])
    asphalt = asphalt.difference(lake_full).intersection(ring)
    foot = foot0.difference(asphalt).difference(lake_full).intersection(ring)
    sidewalk = sidewalk.difference(asphalt).difference(foot).difference(lake_full).intersection(ring)
    shore = lake_full.buffer(4.5).difference(lake_full).difference(asphalt).difference(sidewalk).difference(foot).intersection(ring) if not lake_full.is_empty else Polygon()
    taken = unary_union([asphalt, sidewalk, foot, lake, shore])
    blocks = [b.intersection(ring).difference(taken) for b in blocks]
    blocks = [p for b in blocks for p in get_parts(b) if p.geom_type == "Polygon" and p.area > 40]
    ctx.log(f"outskirts: {len(roads)} extended roads, {len(streets)} split streets, {len(blocks)} blocks, "
            f"{len(metro)} viaduct runs")

    # ---- ground surfaces (disjoint fills)
    near_band = E.buffer(MID, join_style="mitre")
    ctx.fill("asphalt", asphalt, z["road"], tiled=True)
    ctx.fill("sidewalk", sidewalk, z["sidewalk"], tiled=True)
    ctx.fill("footpath", foot, z["foot"], tiled=True)
    ctx.walls("kerb", sidewalk.intersection(near_band), 0.0, z["sidewalk"])
    ctx.walls("kerb", foot.intersection(near_band), 0.0, z["foot"])
    if not lake.is_empty:
        # the water laps SEAM_LAP under the plate's own (same bands, same material, same height), so no
        # hairline opens along the plate edge where the plate's mesh is clipped
        wet = lake_full.intersection(ring.union(E.exterior.buffer(SEAM_LAP))).difference(E.buffer(-SEAM_LAP))
        deep = lake_full.buffer(-14.0).intersection(wet)
        mid = lake_full.buffer(-5.0).intersection(wet)
        ctx.fill("water", deep, z["lake"])
        ctx.fill("water_mid", mid.difference(deep), z["lake"])
        ctx.fill("water_shallow", wet.difference(mid), z["lake"])
        ctx.fill("sand_shore", shore, 0.0)
        ring_pad = ring.buffer(0.5)
        shapely.prepare(ring_pad)
        for part in get_parts(lake_full):
            if part.geom_type != "Polygon":
                continue
            for ring_ in [part.exterior, *part.interiors]:
                pts = list(ring_.coords)
                for a, b in zip(pts, pts[1:]):
                    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    if contains_xy(E, *m) or not contains_xy(ring_pad, *m):
                        continue
                    ctx.face("sand_shore", [(b[0], b[1], z["lake"] - 0.1), (a[0], a[1], z["lake"] - 0.1),
                                            (a[0], a[1], 0.0), (b[0], b[1], 0.0)])
    # 100 Feet Road's raised median (planted)
    for r in roads:
        if r["median"] > 0:
            med = r["line"].buffer(r["median"] / 2, cap_style="flat").intersection(ring)
            ctx.fill("garden", med, 0.3)
            ctx.walls("kerb", med, 0.0, 0.3)

    # ---- markings near the plate
    for r in roads_all:
        if r["cls"] not in ctx.marked or r["w"] < 7.5:
            continue
        offs = [0.0] if r["w"] < 14 else [-r["w"] / 4, r["w"] / 4] if r["median"] else [-r["w"] / 4, 0.0, r["w"] / 4]
        line = r["line"]
        s = 3.0
        while s < line.length:
            p = line.interpolate(s)
            if dist(p.x, p.y) > NEAR + 30:
                s += 7.0
                continue
            q = line.interpolate(min(line.length, s + 0.5))
            o = line.interpolate(max(0.0, s - 0.5))
            dx, dy = q.x - o.x, q.y - o.y
            n = math.hypot(dx, dy) or 1.0
            dx, dy = dx / n, dy / n
            for off in offs:
                cx, cy = p.x - dy * off, p.y + dx * off
                if not contains_xy(asphalt, cx, cy):
                    continue
                mat = "marking_yellow" if off == 0.0 and r["cls"] in ctx.big else "marking"
                ctx.box(mat, cx, cy, math.atan2(dy, dx), 3.0, 0.14, z["mark"] - 0.02, z["mark"], bottom=False)
            s += 7.0

    # ---- metro viaduct carrying on
    d0, d1 = ctx.deck
    for ln in metro:
        ln = ln.intersection(ring.buffer(1.0))
        for part in get_parts(ln):
            if part.geom_type != "LineString":
                continue
            deck = part.buffer(3.8, cap_style="flat", join_style="mitre")
            girder = part.buffer(2.2, cap_style="flat", join_style="mitre")
            ctx.fill("viaduct", deck, d1)
            ctx.fill("viaduct", deck.difference(girder), d0)
            ctx.fill("viaduct", girder, d0 - 1.4)
            ctx.walls("viaduct", deck, d0, d1)
            ctx.walls("viaduct", girder, d0 - 1.4, d0)
            ctx.walls("purple", part.buffer(3.84, cap_style="flat", join_style="mitre"), d0 + 0.55, d0 + 1.05)
            for off in (-3.65, 3.4):
                parapet = part.offset_curve(off, join_style="mitre").buffer(0.13, cap_style="flat")
                ctx.fill("viaduct", parapet, d1 + 1.1)
                ctx.walls("viaduct", parapet, d1, d1 + 1.1)
            s = ctx.pillar_step / 2
            while s < part.length:
                p = part.interpolate(s)
                q = part.interpolate(min(part.length, s + 1))
                o = part.interpolate(max(0.0, s - 1))
                ang = math.atan2(q.y - o.y, q.x - o.x)
                if not contains_xy(E.buffer(2.0), p.x, p.y):
                    ctx.box("viaduct", p.x, p.y, ang, 1.8, 1.8, 0.0, d0 - 2.9, bottom=False)
                    ctx.box("viaduct", p.x, p.y, ang, 2.0, 4.4, d0 - 2.9, d0 - 1.9, bottom=True)
                    ctx.box("viaduct", p.x, p.y, ang, 2.2, 6.8, d0 - 1.9, d0 - 1.4, bottom=True)
                s += ctx.pillar_step

    # ---- trees on the kerbs
    trees = Trees(ctx, rng)
    walkable = unary_union([sidewalk, foot]).buffer(0.2)
    shapely.prepare(walkable)
    for r in roads_all:
        run = canopy.road_species(rng)
        off = r["w"] / 2 + (r["foot"] * 0.55 if r["foot"] else 0.95)
        zz = z["foot"] if r["foot"] else z["sidewalk"]
        mid_pt = r["line"].interpolate(0.5, normalized=True)
        step = STREET_TREE_STEP[tier_of(dist(mid_pt.x, mid_pt.y))]
        for x, y, _ in canopy.row_points(r["line"], off, step, rng):
            if not contains_xy(ring, x, y) or not contains_xy(walkable, x, y) or contains_xy(asphalt, x, y):
                continue
            if not metro_zone.is_empty and contains_xy(metro_zone, x, y):
                continue
            if trees.add(x, y, canopy.street_pick(run, rng), tier_of(dist(x, y)), z=zz, gap=5.0):
                stats["street_trees"] += 1
        if r["median"]:
            for x, y, _ in canopy.row_points(r["line"], 0.0, 13.0, rng, both=False):
                if contains_xy(ring, x, y) and trees.add(x, y, "tabebuia" if rng.random() < 0.3 else run,
                                                         tier_of(dist(x, y)), z=0.3, gap=5.0):
                    stats["street_trees"] += 1

    # ---- blocks: parks, campuses, houses
    for blk in blocks:
        c = blk.representative_point()
        d = dist(c.x, c.y)
        tier = tier_of(d)
        brng = random.Random(int(abs(c.x) * 131 + abs(c.y) * 7))
        if 2500 < blk.area < 26000 and brng.random() < PARK_RATE:
            stats["park_trees"] += _park(ctx, blk, trees, brng, tier, z)
            stats["parks"] += 1
            continue
        if blk.area > 3500 and brng.random() < CAMPUS_RATE[tier]:
            n = _campus(ctx, blk, trees, brng, tier, metro_zone)
            if n:
                stats["campuses"] += 1
                stats["towers"] += n
                continue
        lots = split_lots(blk, brng, LOT_AREA[tier])
        foots = []
        for lot in lots:
            if lot.area < 50 or brng.random() < GARDEN_LOT_RATE[tier]:
                continue
            fp = lot.buffer(-brng.uniform(*SETBACK[tier]), join_style="mitre")
            if fp.is_empty or fp.geom_type != "Polygon" or fp.area < 35:
                continue
            fp = orient(fp.simplify(0.3), 1.0)
            _, _, long_, short = _axis(fp)
            if short < 4.5:
                continue
            if not metro_zone.is_empty and fp.intersects(metro_zone):
                continue
            tall = brng.random() < TALL_RATE[tier] and fp.area > 220
            floors = brng.randint(10, 16) if tall else wpick(brng, FLOORS[tier])
            H = building(ctx, fp, floors, tier, brng, tall=tall)
            foots.append(fp)
            stats["buildings"] += 1
            stats["towers"] += int(tall)
            if tier == "near" and not tall and H > 0:
                roof_clutter(ctx, fp, H + 0.0, brng)
                stats["tanks_solar"] += 1
        built = unary_union(foots).buffer(1.0, join_style="mitre") if foots else Polygon()
        open_ = blk.difference(built)
        lawn = Polygon()
        if not open_.is_empty:  # mitred, simplified: rounded buffers cost ~100k triangles over the ring
            opened = open_.buffer(-2.6, join_style="mitre").buffer(2.6, join_style="mitre")  # no thin verge strips
            lawn = unary_union([g for g in get_parts(opened) if g.area > 70]).simplify(0.4)
        lawn = lawn.intersection(blk)
        ctx.fill("garden", lawn, 0.0)
        ctx.fill("yard", blk.difference(lawn), 0.0)
        for x, y in _scatter(open_, YARD_TREE_AREA[tier], brng, margin=0.9):
            sp = canopy.pick(brng, canopy.YARD_MIX)
            if trees.add(x, y, sp, tier):
                stats["yard_trees"] += 1

    # ---- slivers between the fills (block / street seams) get paving, so no hole shows the sky
    covered = unary_union([taken, *blocks])
    left = ring.difference(covered)
    ctx.fill("yard", left, 0.0, tiled=True)
    stats["sliver_m2"] = round(left.area, 1)

    # ---- apron: painted far city out into the fog
    apron = outer.buffer(APRON_W, join_style="mitre").difference(outer)
    if ctx.clip is not None:
        apron = apron.intersection(ctx.clip.buffer(APRON_W)) if ctx.clip_apron else Polygon()
    for part in get_parts(apron):
        if part.geom_type != "Polygon":
            continue
        for tri in _quads(part):
            ctx.face("outskirts_far", [(x, y, -0.05) for x, y in tri],
                     uvs=[(x / FAR_TEX_TILE, y / FAR_TEX_TILE) for x, y in tri])
    stats["trees"] = trees.count
    return stats


def _quads(poly):
    """Coarse convex pieces of the apron frame (four trapezoids per side, no triangulation slivers)."""
    out = []
    minx, miny, maxx, maxy = poly.bounds
    step = (maxx - minx) / 6
    for i in range(6):
        for j in range(6):
            cell = sbox(minx + i * step, miny + j * step, minx + (i + 1) * step, miny + (j + 1) * step).intersection(poly)
            for g in get_parts(cell):
                if g.geom_type == "Polygon" and g.area > 1:
                    pts = list(orient(g, 1.0).exterior.coords)[:-1]
                    out.append(pts)
    return out


def _park(ctx, blk, trees, rng, tier, z):
    inner = blk.buffer(-0.4)
    if inner.is_empty:
        ctx.fill("grass", blk, z["park"])
        return 0
    core = inner.buffer(-9.0)
    path = Polygon()
    if not core.is_empty and core.geom_type == "Polygon":
        path = core.exterior.buffer(1.2).intersection(inner)
    lawn = inner.difference(path)
    ctx.fill("grass", lawn, z["park"])
    if not path.is_empty:
        ctx.fill("park_path", path, z["park"] + 0.005)
    ctx.fill("yard", blk.difference(inner), 0.0)
    ctx.walls("kerb", inner, 0.0, z["park"])
    keep = path.buffer(1.8) if not path.is_empty else Polygon()
    n = 0
    for x, y in _scatter(lawn.difference(keep), PARK_TREE_AREA, rng, margin=1.5):
        sp = canopy.pick(rng, (("rain", 40), ("gulmohar", 20), ("tabebuia", 16), ("neem", 14), ("mango", 10)))
        n += trees.add(x, y, sp, tier, z=z["park"], gap=4.2)
    return n


def _campus(ctx, blk, trees, rng, tier, metro_zone):
    """Office campus: 1-3 glass towers on a paved plaza ringed with lawn and trees. Returns the tower
    count; 0 means nothing was built (the caller fills the block with houses instead)."""
    plaza = blk.buffer(-3.0, join_style="mitre")
    if plaza.is_empty or plaza.geom_type != "Polygon":
        return 0
    ux, uy, long_, short = _axis(plaza)
    c = plaza.centroid
    n = 1 if long_ < 70 else 2 if long_ < 130 else 3
    made = 0
    towers = []
    for k in range(n):
        t = (k + 0.5) / n - 0.5
        cx, cy = c.x + ux * t * long_ * 0.85, c.y + uy * t * long_ * 0.85
        w = min(long_ / n * 0.7, rng.uniform(22, 36))
        d = min(short * 0.6, rng.uniform(16, 26))
        ang = math.atan2(uy, ux)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [(cx + ca * a - sa * b, cy + sa * a + ca * b) for a, b in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
        fp = Polygon(pts)
        if not plaza.buffer(-2.0).contains(fp) or (not metro_zone.is_empty and fp.intersects(metro_zone)):
            continue
        floors = rng.randint(7, 15) if tier != "near" else rng.randint(5, 9)
        towers.append((fp, floors))
    if not towers:
        return 0
    ctx.fill("garden", blk.difference(plaza), 0.0)
    ctx.fill("footpath", plaza, 0.0)
    for fp, floors in towers:
        building(ctx, fp, floors, tier, rng, tall=True)
        made += 1
    ring_ = blk.difference(plaza).buffer(-0.8)
    for x, y in _scatter(ring_, 40.0, rng):
        trees.add(x, y, canopy.pick(rng, canopy.STREET_MIX), tier, gap=5.0)
    court = plaza.difference(unary_union([fp for fp, _ in towers]).buffer(4.0))
    for x, y in _scatter(court, 140.0, rng, margin=1.0):  # shade trees on the plaza
        trees.add(x, y, canopy.pick(rng, canopy.STREET_MIX), tier, gap=6.0)
    return made
