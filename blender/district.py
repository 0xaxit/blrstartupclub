"""Indiranagar district from OpenStreetMap, built with blender/kit.

Needs ~/indiranagar/osm/district.json (blender/osm/fetch.py + project.py) and
shapely in ~/indiranagar/pylib (pip --target, see the report / README of the run).

    B=~/opt/blender; D=~/indiranagar/blender/district.py
    $B -b --python $D -- --web                 # GLBs + manifest -> ~/indiranagar/out
    $B -b --python $D -- --render all          # Cycles hero + top-down ortho
    options: --crop x0,y0,x1,y1  --samples N  --size PX  --save-blend

World: metres, x = east, y = north, z up, origin at lat 12.9770 lon 77.6415.
Layers: "district" (ground, roads incl. 100 Feet Road's carriageway/footpaths, buildings, water, parks,
metro), "props" (street life, temples, street trees), "avenue" (100 Feet Road's shop frontages and
dressing: trees, poles, shelters, parked and moving life), "landmark-<id>".
    --render critic                            eye-level stills of 100 Feet Road matching the critic refs
"""

import argparse
import importlib
import json
import math
import os
import random
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

BLENDER_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BLENDER_DIR))
for _extra in (BLENDER_DIR.parent / "pylib", Path.home() / "indiranagar" / "pylib"):
    if _extra.is_dir() and str(_extra) not in sys.path:
        sys.path.append(str(_extra))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from shapely import STRtree, affinity, contains_xy, get_parts  # noqa: E402
from shapely.geometry import LineString, Point, Polygon, box as sbox  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from kit import core as kit  # noqa: E402
from props import ghibli  # noqa: E402
from props import park as park_mod  # noqa: E402
from props import trees as trees_mod  # noqa: E402

# ------------------------------------------------------------ constants ---
FLOOR_H = 3.1
PARAPET_H = 0.9
ROAD_Z = 0.02
PATH_Z = 0.04
FOOT_Z = 0.20  # = ROAD_Z + props/avenue.py KERB_H, so side-street footpaths meet 100 Feet Road's flush
MARK_Z = 0.05
LAKE_Z = -0.35
SIDEWALK_W = 1.6  # pale strip along side streets that have no mapped footpath
SIDEWALK_Z = 0.06
YARD_W = 3.5
YARD_TREE_AREA = 150.0  # one yard/garden tree per this many m2 of open ground (Ghibli: lush)
BOUGAIN_RATE = 0.3  # paved compound around each house; open land beyond it becomes lawn
DRAIN_Z = -0.9
PARK_Z = park_mod.LAWN_Z
BAY_W = 3.2
FACADE_TILE_BAYS = 4
FACADE_TILE_H = 2 * FLOOR_H
PILLAR_STEP = 27.0
DECK_Z0, DECK_Z1 = 10.8, 12.4
GRID_TILE = 250.0

PATH_CLASSES = {"footway", "path", "steps", "cycleway", "pedestrian", "track"}
BIG = {"primary", "secondary", "trunk", "motorway"}
MARKED = {"primary", "secondary", "tertiary", "trunk"}
FOOT_W = {"primary": 3.0, "primary_link": 2.0, "secondary": 2.6, "secondary_link": 2.0,
          "tertiary": 2.2, "tertiary_link": 1.8, "trunk": 3.0}


def foot_w(road):
    """Footpath width per side: the road's own `foot_w` (100 Feet Road) or the class default."""
    return road.get("foot_w") or FOOT_W[road["cls"]]


SIDE_STREETS = {"residential", "living_street", "unclassified", "service"}
PALETTE = [  # name, plaster tint, weight (Ghibli pastel: Koriko / Howl's town in Bengaluru sun)
    ("cream", "#F7E2B8", 6), ("white", "#F9F0DE", 3), ("butter", "#F6D67E", 4), ("peach", "#F6BF98", 4),
    ("blush", "#F1B3AE", 3), ("sage", "#C0DAA4", 3), ("powder", "#B8D4EC", 3), ("apricot", "#F2B283", 1),
    ("mint", "#B3DEC9", 1), ("lilac", "#D8C8E8", 1),
]
FACADE_STYLES = ("classic", "modern", "old")
ROOFS = (("roof_slab", 5), ("roof_warm", 5), ("roof_coat", 2), ("roof_redoxide", 2), ("roof_coral_flat", 1))
PITCHED = (("terracotta", 5), ("roof_coral", 3), ("roof_teal", 1))  # tiled roofs on small houses
GABLE_RATE = 0.42  # share of small rectangular houses with a tiled pitched roof
LANDMARK_INFO = {
    "devfolio": ("Devfolio", "2586 Labs, home of India's hackathon builders"),
    "chumbak": ("Chumbak", "Quirky Indian design store"),
    "pixxel": ("Pixxel", "Hyperspectral earth-imaging satellites"),
    "kinara": ("Kinara Capital", "Collateral-free MSME business loans"),
    "postman": ("Postman", "The API platform, Bengaluru office"),
    "mokobara": ("Mokobara", "Luggage for modern travellers"),
    "toit": ("Toit", "Brewpub"),
    "mtr": ("MTR 1924", "Mavalli Tiffin Rooms, since 1924"),
    "rameshwaram": ("The Rameshwaram Cafe", "Darshini, ghee podi idli"),
    "araku": ("Araku Coffee", "Specialty coffee"),
    "paperandpie": ("Paper & Pie", "Cafe and bakery"),
}
# Food / culture hotspots: built like offices (landmark modules) but written to manifest["hotspots"].
# local entrance = the gate in module metres (x right, y front = -y), before the placement scale/rotation.
HOTSPOTS = {
    "toit": {"id": "toit", "category": "brewpub", "entrance": (0.0, -11.6), "radius": 8.0},
    "mtr": {"id": "mtr", "category": "restaurant", "entrance": (-3.4, -10.6), "radius": 8.0},
    "rameshwaram": {"id": "rameshwaram", "category": "darshini", "entrance": (0.0, -9.5), "radius": 8.0},
    "araku": {"id": "araku", "category": "cafe", "entrance": (1.0, -8.5), "radius": 8.0},
    "paperandpie": {"id": "paper-and-pie", "category": "cafe", "entrance": (0.0, -11.2), "radius": 8.0},
}
STATIC_LANE_VEHICLES = False  # moving traffic (game/traffic) replaces the baked vehicles in side-road lanes

ARGS = None
DATA = None
CROP = None
rng = random.Random(1311)
LOG = []


def log(msg):
    line = f"[district {time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.append(line)


# ============================================================ utilities ===
def planar_uv(pts, tile):
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = pts[0], pts[1], pts[2]
    nx = (y1 - y0) * (z2 - z0) - (z1 - z0) * (y2 - y0)
    ny = (z1 - z0) * (x2 - x0) - (x1 - x0) * (z2 - z0)
    nz = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    ax, ay, az = abs(nx), abs(ny), abs(nz)
    if az >= ax and az >= ay:
        return [(p[0] / tile, p[1] / tile) for p in pts]
    if ax >= ay:
        return [(p[1] / tile, p[2] / tile) for p in pts]
    return [(p[0] / tile, p[2] / tile) for p in pts]


class Acc:
    """Fast per-(layer, material) mesh accumulator with explicit UVs (from_pydata)."""

    def __init__(self):
        self.data = defaultdict(lambda: ([], [], []))

    def face(self, mat, pts, uvs=None, layer=None):
        verts, faces, loops = self.data[(layer or kit.current_layer(), mat)]
        i = len(verts)
        verts.extend(pts)
        faces.append(tuple(range(i, i + len(pts))))
        loops.extend(uvs if uvs is not None else planar_uv(pts, kit.TILE.get(mat, 1.0)))

    @staticmethod
    def _weld(verts, faces, loops):
        """Share coincident vertices (faces were appended as unconnected soup). UVs stay per loop and the
        mesh stays flat-shaded, so nothing changes visually, but the glTF exporter can now merge loops
        with equal normal + UV: ~3x fewer vertices on the big ground fills (web budget)."""
        index, out_v, out_f, out_l = {}, [], [], []
        pos = 0
        for f in faces:
            ids = []
            for vi in f:
                p = verts[vi]
                key = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
                k = index.get(key)
                if k is None:
                    k = index[key] = len(out_v)
                    out_v.append(p)
                ids.append(k)
            uv = loops[pos:pos + len(f)]
            pos += len(f)
            if len(set(ids)) < len(ids):  # collapsed by the weld: skip the degenerate face
                continue
            out_f.append(tuple(ids))
            out_l.extend(uv)
        return out_v, out_f, out_l

    def build(self):
        made = []
        for (layer_name, mat), (verts, faces, loops) in self.data.items():
            if not faces:
                continue
            verts, faces, loops = self._weld(verts, faces, loops)
            mesh = bpy.data.meshes.new(f"{layer_name}__acc_{mat}")
            mesh.from_pydata(verts, [], faces)
            uv = mesh.uv_layers.new(name="UVMap")
            uv.data.foreach_set("uv", [c for p in loops for c in p])
            mesh.materials.append(kit.MATS[mat])
            mesh.validate(clean_customdata=False)
            obj = bpy.data.objects.new(mesh.name, mesh)
            bpy.context.scene.collection.objects.link(obj)
            obj["layer"] = layer_name
            made.append(obj)
        self.data.clear()
        return made


ACC = Acc()


def tri_cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])


def triangles(geom):
    out = []
    if geom is None or geom.is_empty:
        return out
    if not geom.is_valid:
        geom = shapely.make_valid(geom)
    for poly in get_parts(geom):
        if poly.geom_type == "GeometryCollection" or poly.geom_type == "MultiPolygon":
            out.extend(triangles(poly))
            continue
        if poly.geom_type != "Polygon" or poly.area < 0.01:
            continue
        for tri in get_parts(shapely.constrained_delaunay_triangles(poly)):
            c = tri.exterior.coords
            a, b, d = c[0], c[1], c[2]
            cr = tri_cross(a, b, d)
            if abs(cr) < 1e-8:
                continue
            out.append((a, b, d) if cr > 0 else (a, d, b))
    return out


def tiles_of(geom, size=GRID_TILE):
    """Split a big geometry into grid tiles (faster triangulation)."""
    if geom.is_empty:
        return
    minx, miny, maxx, maxy = geom.bounds
    x = math.floor(minx / size) * size
    while x < maxx:
        y = math.floor(miny / size) * size
        while y < maxy:
            part = geom.intersection(sbox(x, y, x + size, y + size))
            if not part.is_empty:
                yield part
            y += size
        x += size


def flat_fill(mat, geom, z, tiled=False):
    parts = tiles_of(geom) if tiled else [geom]
    for part in parts:
        for a, b, c in triangles(part):
            ACC.face(mat, [(a[0], a[1], z), (b[0], b[1], z), (c[0], c[1], z)])


def rings_of(geom):
    for poly in get_parts(geom):
        if poly.geom_type == "Polygon":
            poly = orient(poly, 1.0)
            yield list(poly.exterior.coords)
            for hole in poly.interiors:
                yield list(hole.coords)
        elif poly.geom_type in ("MultiPolygon", "GeometryCollection"):
            yield from rings_of(poly)


KERB_SIMPLIFY = 0.02  # web: ring tolerance (m) for the low ground walls; buffered curves carry many tiny segments


def prism_sides(mat, geom, z0, z1, inward=False):
    """Vertical walls along every ring of a polygon (outward-facing unless inward)."""
    if kit.WEB and z1 - z0 < 0.25:  # kerbs and slab edges: sub-2 cm detail is invisible from eye level
        geom = geom.simplify(KERB_SIMPLIFY, preserve_topology=True)
    for ring in rings_of(geom):
        for a, b in zip(ring, ring[1:]):
            if math.dist(a, b) < 1e-3:
                continue
            quad = [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)]
            if inward:
                quad = [quad[1], quad[0], quad[3], quad[2]]
            ACC.face(mat, quad)


def acc_box(mat, cx, cy, ang, sx, sy, z0, z1, top_mat=None, bottom=True, back=True):
    """Box on the ACC; back=False leaves out the +v side (the face flush against a wall: never seen)."""
    ca, sa = math.cos(ang), math.sin(ang)
    hx, hy = sx / 2, sy / 2
    ring = [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
    ACC.face(top_mat or mat, [(x, y, z1) for x, y in ring])
    if bottom:
        ACC.face(mat, [(x, y, z0) for x, y in reversed(ring)])
    for i in range(4):
        if i == 2 and not back:
            continue
        a, b = ring[i], ring[(i + 1) % 4]
        ACC.face(mat, [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)])


def facing(dx, dy):
    """Rotation (deg) turning local front (−y) towards (dx, dy)."""
    return math.degrees(math.atan2(dx, -dy))


def walk(line, spacing, offset=0.0, jitter=0.0):
    length = line.length
    s = offset
    while s < length:
        p = line.interpolate(s)
        q = line.interpolate(min(length, s + 0.5))
        r = line.interpolate(max(0.0, s - 0.5))
        dx, dy = q.x - r.x, q.y - r.y
        n = math.hypot(dx, dy) or 1.0
        yield p.x, p.y, dx / n, dy / n
        s += spacing * (1 + rng.uniform(-jitter, jitter))


def in_crop(pts):
    if CROP is None:
        return True
    x0, y0, x1, y1 = CROP
    return any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in pts)


# ======================================================= instancing ===
SOURCES = {}  # key -> builder(kit)
PLACED = defaultdict(list)  # key -> [(layer, Matrix)]


def put(key, x, y, rot=0.0, z=0.0, scale=1.0):
    if kit.current_layer() in ("district", "props") and on_avenue(*(kit.xf() @ Vector((x, y, 0.0)))[:2]):
        return  # 100 Feet Road is dressed by props/avenue_dressing.py: no generic life on it
    m = (kit.xf() @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(rot), 4, "Z")
         @ Matrix.Diagonal((scale, scale, scale, 1.0)))
    PLACED[key].append((kit.current_layer(), m))


def build_sources():
    for key in list(PLACED):
        with kit.layer(f"_src_{key}"), kit.at(0, 0, 0):
            try:
                SOURCES[key](kit)
            except Exception:  # a broken module must not stop the district
                log(f"source {key} failed:\n{traceback.format_exc()}")


def instantiate(made):
    scene = bpy.context.scene
    coll = bpy.data.collections.new("sources")
    scene.collection.children.link(coll)
    parts_by_key = defaultdict(list)
    names = set(bpy.context.view_layer.objects.keys())
    for obj in list(bpy.context.scene.objects):
        layer_name = obj.get("layer", "")
        if layer_name.startswith("_src_") and obj.type == "MESH" and obj.name in names:
            parts_by_key[layer_name[5:]].append(obj)
    _ = made
    count = 0
    for key, parts in parts_by_key.items():
        for part in parts:
            part["base"] = [list(r) for r in part.matrix_basis]
            if part.name.startswith("_src_"):
                part.modifiers.clear()
            try:
                part.data.shade_smooth()
                part.data.set_sharp_from_angle(angle=math.radians(35))
            except (AttributeError, TypeError):
                pass
            for c in part.users_collection:
                c.objects.unlink(part)
            coll.objects.link(part)
        empties = {}
        for layer_name, m in PLACED.get(key, ()):
            for part in parts:
                ek = (layer_name, part.name)
                if ek not in empties:
                    empty = bpy.data.objects.new(f"inst.{layer_name}.{part.name}", None)
                    scene.collection.objects.link(empty)
                    empty["layer"] = layer_name
                    empties[ek] = empty
                inst = bpy.data.objects.new(f"{part.name}.i", part.data)
                scene.collection.objects.link(inst)
                inst["layer"] = layer_name
                inst.parent = empties[ek]
                inst.matrix_basis = m @ Matrix(part["base"])
                count += 1
    bpy.context.view_layer.layer_collection.children["sources"].exclude = True
    log(f"instanced {count} objects from {len(parts_by_key)} sources")


# ========================================================== materials ===
def make_image(name, arr, path):
    h, w, _ = arr.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(arr, 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    return img


def _rect_painter(img, sx, sz):
    H, W, _ = img.shape

    def rect(x0, z0, x1, z1, col, a=1.0):
        c0, c1 = int(round(x0 * sx)), int(round(x1 * sx))
        r0, r1 = int(round(z0 * sz)), int(round(z1 * sz))
        r0, r1, c0, c1 = max(r0, 0), min(r1, H), max(c0, 0), min(c1, W)
        if r1 <= r0 or c1 <= c0:
            return
        img[r0:r1, c0:c1] *= (1 - a)
        img[r0:r1, c0:c1] += np.array(col, dtype=np.float32) * a

    return rect


# Ghibli facades: flat painted walls, teal/brown frames, shutters and flower boxes, no grime.
WINDOW_FRAMES = [(0.24, 0.56, 0.57), (0.2, 0.47, 0.5), (0.55, 0.36, 0.23), (0.45, 0.3, 0.2), (0.3, 0.5, 0.66)]
SHUTTERS = [(0.33, 0.63, 0.6), (0.47, 0.67, 0.47), (0.6, 0.4, 0.26), (0.4, 0.6, 0.76), (0.86, 0.5, 0.4)]
FLOWERS = [(0.93, 0.38, 0.42), (0.98, 0.66, 0.3), (0.95, 0.55, 0.75), (0.99, 0.9, 0.5)]
GLASS = (0.25, 0.42, 0.53)
GLASS_HI = (0.62, 0.8, 0.86)
WALL_TRIM = (1.0, 0.99, 0.96)
SOFT_SHADE = (0.45, 0.32, 0.36)  # warm-violet painted shadow


def _window(rect, r, x0, z0, x1, z1, frame, kind):
    """Painted window: cream sill, coloured frame, blue glass with a pale sky wash, cross bars."""
    rect(x0 - 0.14, z0 - 0.14, x1 + 0.14, z0 - 0.03, WALL_TRIM)  # sill
    rect(x0 - 0.1, z0 - 0.07, x1 + 0.1, z1 + 0.08, frame)
    rect(x0, z0, x1, z1, GLASS)
    h = z1 - z0
    for k in range(3):  # sky wash, lighter towards the top
        rect(x0, z0 + h * (0.45 + 0.18 * k), x1, z1, GLASS_HI, 0.18)
    rect(x0 + 0.08, z0 + h * 0.35, x0 + 0.22, z1 - 0.1, GLASS_HI, 0.35)  # painted glint
    if r.random() < 0.3:  # curtain
        cc = (0.99, 0.94, 0.84) if r.random() < 0.6 else (0.96, 0.72, 0.7)
        cw = (x1 - x0) * r.uniform(0.2, 0.35)
        rect(x0, z0, x0 + cw, z1, cc, 0.9)
        rect(x1 - cw, z0, x1, z1, cc, 0.9)
    rect((x0 + x1) / 2 - 0.05, z0, (x0 + x1) / 2 + 0.05, z1, frame)  # mullion
    rect(x0, z0 + h * 0.62, x1, z0 + h * 0.62 + 0.08, frame)  # transom
    if kind == "grille":
        for gx in np.arange(x0 + 0.2, x1 - 0.1, 0.28):
            rect(gx, z0, gx + 0.035, z1, frame, 0.9)
    rect(x0, z1 - 0.1, x1, z1, SOFT_SHADE, 0.25)  # soft shade under the lintel


def _facade_variant(style, seed):
    """One residential facade tile, FACADE_TILE_BAYS bays x 2 floors (12.8 m x 6.2 m)."""
    r = np.random.default_rng(seed)
    W, H = 1024, 512
    sx, sz = W / (FACADE_TILE_BAYS * BAY_W), H / FACADE_TILE_H
    img = np.full((H, W), 0.965, dtype=np.float32)
    img += 0.025 * (ghibli.value_noise(W, 128, seed + 1)[::2] - 0.5)
    ghibli.strokes(img, r, 700, (20, 50), (4, 9), 0.02, angle=0.1, spread=0.3)
    img = np.repeat(img[..., None], 3, axis=2)
    rect = _rect_painter(img, sx, sz)
    frame = WINDOW_FRAMES[r.integers(len(WINDOW_FRAMES))]
    if style == "modern":
        frame = (0.94, 0.93, 0.9) if r.random() < 0.5 else (0.3, 0.5, 0.55)
    shutter = SHUTTERS[r.integers(len(SHUTTERS))]
    shutter_rate = {"old": 0.75, "classic": 0.35, "modern": 0.0}[style]
    for fl in range(2):
        zb = fl * FLOOR_H
        rect(0, zb, W / sx, zb + 0.24, WALL_TRIM, 0.8)  # slab band
        rect(0, zb + 0.24, W / sx, zb + 0.32, SOFT_SHADE, 0.08)
        for bay in range(FACADE_TILE_BAYS):
            xb = bay * BAY_W
            if style == "modern":
                kind = r.choice(["wide", "wide", "door", "small"], p=[0.4, 0.15, 0.3, 0.15])
            elif style == "old":
                kind = r.choice(["window", "grille", "small", "blank"], p=[0.35, 0.35, 0.15, 0.15])
            else:
                kind = r.choice(["window", "grille", "door", "small", "blank"], p=[0.3, 0.2, 0.25, 0.1, 0.15])
            if kind == "blank":
                continue
            if kind == "door":
                x0, x1, z0, z1 = xb + 0.8, xb + 2.4, zb + 0.3, zb + 2.4
            elif kind == "small":
                x0, x1, z0, z1 = xb + 1.15, xb + 2.05, zb + 1.4, zb + 2.25
            elif kind == "wide":
                x0, x1, z0, z1 = xb + 0.4, xb + 2.8, zb + 0.95, zb + 2.35
            else:
                x0, x1, z0, z1 = xb + 0.85, xb + 2.35, zb + 0.9, zb + 2.3
            if kind in ("window", "grille") and r.random() < shutter_rate:  # open shutters
                rect(x0 - 0.62, z0 - 0.02, x0 - 0.14, z1 + 0.04, shutter)
                rect(x1 + 0.14, z0 - 0.02, x1 + 0.62, z1 + 0.04, shutter)
                for zz in np.arange(z0 + 0.12, z1, 0.18):
                    rect(x0 - 0.56, zz, x0 - 0.2, zz + 0.04, SOFT_SHADE, 0.2)
                    rect(x1 + 0.2, zz, x1 + 0.56, zz + 0.04, SOFT_SHADE, 0.2)
            _window(rect, r, x0, z0, x1, z1, frame, "grille" if kind == "grille" else "plain")
            if kind == "door":  # balcony railing in the frame colour
                rect(xb + 0.3, zb + 1.02, xb + 2.9, zb + 1.1, frame)
                if style == "modern":
                    rect(xb + 0.3, zb + 0.3, xb + 2.9, zb + 1.02, (0.8, 0.9, 0.92), 0.45)
                else:
                    for gx in np.arange(xb + 0.36, xb + 2.9, 0.22):
                        rect(gx, zb + 0.3, gx + 0.05, zb + 1.02, frame, 0.95)
            elif kind != "small" and r.random() < 0.3:  # flower box under the window
                rect(x0 - 0.05, z0 - 0.4, x1 + 0.05, z0 - 0.14, (0.55, 0.36, 0.24))
                for k in range(int((x1 - x0) / 0.18)):
                    fx = x0 + 0.02 + k * 0.18
                    rect(fx, z0 - 0.16, fx + 0.16, z0 + 0.12, (0.36, 0.62, 0.3))
                    if r.random() < 0.7:
                        rect(fx + 0.03, z0 - 0.04, fx + 0.13, z0 + 0.1, FLOWERS[r.integers(len(FLOWERS))])
            if kind != "small":  # chajja lip and its soft painted shadow
                rect(x0 - 0.35, z1 + 0.16, x1 + 0.35, z1 + 0.28, WALL_TRIM)
                rect(x0 - 0.35, z1 + 0.02, x1 + 0.35, z1 + 0.16, SOFT_SHADE, 0.14)
    return np.clip(img, 0, 1)


def facade_images(work):
    """Residential facade tiles (three styles) and a ground-floor shopfront texture."""
    res = [make_image(f"facade_res_{st}", _facade_variant(st, 40 + i), Path(work) / f"facade_res_{st}.png")
           for i, st in enumerate(FACADE_STYLES)]
    r = np.random.default_rng(42)

    # ---- shopfronts: 1024 x 256 = 12.8 m x 3.1 m; striped awnings and painted signboards
    W2, H2 = 1024, 256
    sx2, sz2 = W2 / (FACADE_TILE_BAYS * BAY_W), H2 / FLOOR_H
    shop = np.full((H2, W2), 0.95, dtype=np.float32)
    ghibli.strokes(shop, r, 250, (15, 40), (4, 8), 0.02, spread=0.3)
    shop = np.repeat(shop[..., None], 3, axis=2)
    srect = _rect_painter(shop, sx2, sz2)
    boards = [(0.88, 0.45, 0.36), (0.27, 0.6, 0.6), (0.98, 0.82, 0.38), (0.45, 0.66, 0.42), (0.4, 0.58, 0.78),
              (0.98, 0.95, 0.88), (0.84, 0.5, 0.62), (0.95, 0.62, 0.36)]
    for bay in range(FACADE_TILE_BAYS):
        xb = bay * BAY_W
        col = boards[r.integers(len(boards))]
        if r.random() < 0.65:  # open shop, warm interior with shelves of goods
            srect(xb + 0.15, 0.1, xb + 3.05, 2.2, (0.5, 0.34, 0.24))
            srect(xb + 0.25, 0.2, xb + 2.95, 2.1, (0.98, 0.86, 0.62))
            for k in range(4):
                srect(xb + 0.4 + k * 0.65, 0.9 + (k % 2) * 0.3, xb + 0.85 + k * 0.65, 1.75,
                      FLOWERS[(bay + k) % len(FLOWERS)], 0.7)
            srect(xb + 0.25, 0.1, xb + 2.95, 0.7, (0.62, 0.44, 0.3))  # counter
        else:  # rolled shutter in a soft pastel
            base = (0.74, 0.84, 0.82) if r.random() < 0.5 else (0.86, 0.82, 0.74)
            srect(xb + 0.15, 0.1, xb + 3.05, 2.2, base)
            for zz in np.arange(0.18, 2.2, 0.14):
                srect(xb + 0.15, zz, xb + 3.05, zz + 0.03, SOFT_SHADE, 0.12)
        for k in range(8):  # striped awning
            c = col if k % 2 == 0 else (1.0, 0.98, 0.94)
            srect(xb + 0.1 + k * 0.375, 2.15, xb + 0.1 + (k + 1) * 0.375, 2.45, c)
        srect(xb + 0.1, 2.12, xb + 3.1, 2.17, SOFT_SHADE, 0.25)
        srect(xb + 0.05, 2.5, xb + 3.15, 3.0, col)  # signboard
        ink = (1.0, 0.98, 0.94) if sum(col) < 2.2 else (0.3, 0.25, 0.28)
        for k in range(r.integers(3, 7)):
            srect(xb + 0.3 + k * 0.42, 2.62, xb + 0.62 + k * 0.42, 2.88, ink, 0.9)
        srect(xb, 0.0, xb + 0.15, 3.1, WALL_TRIM)
    srect(0, 3.0, W2 / sx2, 3.1, WALL_TRIM)
    shop_img = make_image("facade_shop", np.clip(shop, 0, 1), Path(work) / "facade_shop.png")
    return res, shop_img


def image_mat(name, image, tint=None, rough=0.85):
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = kit.srgb(tint)
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


def build_materials(work):
    ghibli.materials(kit, work)  # stylised same-name materials first: they win over kit's Poly Haven sets
    kit.build_base_materials()
    res, shop = facade_images(work)
    tex = ghibli.TEXTURES
    for name, tint, _ in PALETTE:
        for st, img in zip(FACADE_STYLES, res):
            image_mat(f"facade_{name}_{st}", img, tint=tint, rough=0.9)
        ghibli.paint(kit, f"plain_{name}", tint, tex["paint"], tile=3.0)
    image_mat("facade_shop", shop, rough=0.9)
    for name, col in (("roof_slab", "#E6DAC6"), ("roof_warm", "#EDD2B8"), ("roof_coat", "#F2ECE2"),
                      ("roof_redoxide", "#DE8260"), ("roof_coral_flat", "#F0A07F")):
        ghibli.paint(kit, name, col, tex["paint"], tile=5.0)
    for name, col in (("terracotta", "#DC7049"), ("roof_coral", "#EE8C69"), ("roof_teal", "#62A6A2")):
        ghibli.paint(kit, name, col, tex["tiles"], tile=3.0)
    ghibli.paint(kit, "ground", "#F2E9D9", tex["ground"], tile=5.0)
    ghibli.paint(kit, "yard", "#EEE3CF", tex["ground"], tile=5.0)
    ghibli.paint(kit, "sand_shore", "#F2E0B4", tex["ground"], tile=5.0)
    ghibli.paint(kit, "sidewalk", "#EADFCB", tex["slab"], tile=2.5)
    ghibli.paint(kit, "footpath", "#F0E6D3", tex["slab"], tile=2.5)
    ghibli.paint(kit, "park_path", "#F2D5B6", tex["slab"], tile=2.5)
    ghibli.paint(kit, "dist_sintex", "#FFD23C", rough=0.75, bevel=True)
    ghibli.paint(kit, "dist_solar", "#4A70AE", rough=0.6)
    ghibli.paint(kit, "dist_solar_frame", "#E4E6E3", rough=0.8)
    ghibli.paint(kit, "dist_door", "#4F8E8B", rough=0.85)
    trees_mod.materials(kit, work)
    # bright teal lake: deep centre, lighter bands towards the banks (web toon pass: "water*")
    for name, col, rough in (("water", "#2E9DBA", 0.25), ("water_mid", "#4DB8C6", 0.25),
                             ("water_shallow", "#8AD5CD", 0.3), ("drain_water", "#62AA9A", 0.3)):
        ghibli.paint(kit, name, col, tex["ground"], tile=14.0, rough=rough)
    ghibli.paint(kit, "broken_paver", "#D6C2A2")
    ghibli.paint(kit, "leaf_green", "#5FA348")
    ghibli.paint(kit, "leaf_dark", "#3F7A45")
    ghibli.paint(kit, "leaf_pink", "#F2A6C4")
    ghibli.paint(kit, "reed", "#8DB255")
    kit.flat("standin_magenta", "#FF00CC", rough=0.5, emission=("#FF00CC", 0.4))
    ghibli.paint(kit, "marking_yellow", "#F2CD62")
    ghibli.paint(kit, "tarp_blue", "#4F86C6")
    ghibli.paint(kit, "roof_white", "#F7F4EE", rough=0.8, bevel=True)
    ghibli.paint(kit, "barricade", "#3F7BC0")
    for i, col in enumerate(("#E8664A", "#4F93DC", "#F6CF45", "#FFFFFF", "#8C68B8", "#55B874")):
        ghibli.paint(kit, f"cloth_{i}", col)
    for i, col in enumerate(("#4A4442", "#EEEAE2", "#6C9AD6", "#E27C52", "#86A85A")):
        ghibli.paint(kit, f"trash_{i}", col)


# ======================================================= stand-in props ===
def wheel(k, x, y, r, w):
    k.cyl("rubber", x - w / 2, y, r, r, w, segs=10, axis="X")


def sb_auto(k, **_):
    k.flat("auto_green", "#1F6B3A", rough=0.35, coat=0.6, bevel=True)
    k.flat("auto_yellow", "#F2C21B", rough=0.4, coat=0.4, bevel=True)
    k.box("auto_green", -0.65, -1.3, 0.25, 0.65, 1.3, 0.85)
    k.box("auto_yellow", -0.65, -0.2, 0.85, 0.65, 1.2, 1.67)
    k.box("auto_yellow", -0.68, -1.0, 1.67, 0.68, 1.25, 1.77)
    k.box("glass", -0.55, -1.02, 0.95, 0.55, -0.96, 1.6)
    k.box("black_metal", -0.04, -1.02, 0.85, 0.04, -0.2, 0.9)
    wheel(k, 0, -0.95, 0.22, 0.12)
    wheel(k, -0.62, 0.85, 0.22, 0.12)
    wheel(k, 0.62, 0.85, 0.22, 0.12)


def sb_car(k, paint="white", **_):
    cols = {"white": "#EDEDED", "red": "#9E1B1B", "silver": "#9EA4A8", "blue": "#2C4F86", "black": "#1A1B1D"}
    mat = f"car_{paint}"
    k.flat(mat, cols.get(paint, "#EDEDED"), rough=0.25, coat=1.0, bevel=True)
    k.box(mat, -0.87, -2.1, 0.3, 0.87, 2.1, 0.95)
    k.box(mat, -0.8, -0.9, 0.95, 0.8, 1.2, 1.45)
    k.box("glass", -0.81, -0.95, 1.0, 0.81, 1.25, 1.4)
    for x in (-0.8, 0.8):
        for y in (-1.35, 1.35):
            wheel(k, x, y, 0.32, 0.2)


def sb_scooter(k, **_):
    k.flat("scooter_paint", "#B8302A", rough=0.3, coat=0.8)
    k.box("scooter_paint", -0.18, -0.7, 0.25, 0.18, 0.7, 0.6)
    k.box("rubber", -0.15, 0.0, 0.6, 0.15, 0.65, 0.72)
    k.segment("black_metal", (0, -0.7, 0.5), (0, -0.55, 1.05), 0.05, 0.05)
    k.segment("black_metal", (-0.35, -0.55, 1.05), (0.35, -0.55, 1.05), 0.04, 0.04)
    wheel(k, 0, -0.65, 0.25, 0.1)
    wheel(k, 0, 0.65, 0.25, 0.1)


def sb_bus(k, **_):
    k.flat("bus_blue", "#2F6FB8", rough=0.35, coat=0.5, bevel=True)
    k.box("bus_blue", -1.28, -6.0, 0.35, 1.28, 6.0, 3.2)
    k.box("paint_white", -1.29, -6.0, 1.0, 1.29, 6.0, 1.3)
    k.box("glass", -1.3, -5.6, 1.45, 1.3, 5.6, 2.55)
    k.box("glass", -1.1, -6.02, 1.3, 1.1, -5.98, 2.8)
    for x in (-1.2, 1.2):
        for y in (-4.0, 3.6):
            wheel(k, x, y, 0.5, 0.3)


def cart_base(k):
    k.box("deck", -0.8, -0.45, 0.7, 0.8, 0.45, 0.8)
    for x in (-0.75, 0.75):
        wheel(k, x, 0.0, 0.35, 0.06)


def umbrella(k, mat, h=2.3, r=1.2):
    k.cyl("black_metal", 0, 0.2, 0.8, 0.03, h - 0.8, segs=6)
    k.cyl(mat, 0, 0.2, h, r, 0.5, segs=10, r_top=0.05)


def sb_tea(k, **_):
    cart_base(k)
    k.box("paint_white", -0.7, -0.35, 0.8, 0.7, 0.35, 1.3)
    k.cyl("steel", -0.3, 0, 1.3, 0.2, 0.4, segs=12)
    k.cyl("steel", 0.3, 0, 1.3, 0.12, 0.25, segs=10)
    k.flat("tarp_blue", "#2A63B8", rough=0.6)
    k.box("tarp_blue", -1.0, -0.8, 2.2, 1.0, 0.8, 2.25)
    for x in (-0.9, 0.9):
        k.box("black_metal", x - 0.02, 0.6, 0.8, x + 0.02, 0.64, 2.2)


def sb_coconut(k, **_):
    k.flat("coconut", "#5C8A2E", rough=0.6)
    cart_base(k)
    for i in range(14):
        k.sphere("coconut", -0.6 + (i % 7) * 0.2, -0.2 + (i // 7) * 0.35, 0.92 + (i % 2) * 0.12, 0.13, segs=6, rings=4)


def sb_dosa(k, **_):
    k.flat("umbrella_red", "#C8322A", rough=0.6)
    cart_base(k)
    k.box("steel", -0.75, -0.4, 0.8, 0.75, 0.4, 1.0)
    k.cyl("black_metal", 0.2, 0, 1.0, 0.35, 0.03, segs=12)
    umbrella(k, "umbrella_red")


def sb_flower(k, **_):
    for name, col in (("marigold", "#F29A1B"), ("jasmine", "#F4F2E8"), ("rose", "#D23A63")):
        k.flat(name, col, rough=0.8)
    k.box("deck", -0.7, -0.5, 0.0, 0.7, 0.5, 0.6)
    for i, mat in enumerate(("marigold", "jasmine", "rose", "marigold")):
        k.sphere(mat, -0.45 + i * 0.3, 0.0, 0.65, 0.16, segs=6, rings=4, scale=(1, 2.2, 0.6))
    umbrella(k, "tarp_blue")


SIZE_R = {"s": 0.45, "m": 0.8, "l": 1.3}


def sb_pothole(k, size="m", **_):
    k.flat("pothole", "#1F1C19", rough=0.95)
    k.flat("puddle", "#3E4238", rough=0.05)
    r = SIZE_R.get(size, 0.8)
    k.cyl("pothole", 0, 0, 0.0, r, 0.012, segs=9)
    k.cyl("puddle", 0.1 * r, 0, 0.0, r * 0.55, 0.016, segs=8)


def sb_trash(k, size="m", **_):
    s = {"s": 0.7, "m": 1.0, "l": 1.5}.get(size, 1.0)
    k.sphere("earth", 0, 0, 0, 1.1 * s, segs=8, rings=4, scale=(1.3, 1.0, 0.35))
    local = random.Random(int(s * 10))
    for i in range(int(9 * s)):
        a = local.uniform(0, math.tau)
        rr = local.uniform(0.1, 1.0) * s
        k.sphere(f"trash_{i % 5}", math.cos(a) * rr, math.sin(a) * rr, 0.25 * s, local.uniform(0.18, 0.35) * s,
                 segs=6, rings=4, scale=(1, 1, 0.8))


def sb_reeds(k, **_):
    local = random.Random(3)
    for _ in range(9):
        x, y = local.uniform(-0.7, 0.7), local.uniform(-0.7, 0.7)
        k.cyl("reed", x, y, 0, 0.06, local.uniform(1.0, 1.9), segs=4, r_top=0.005)


def sb_debris(k, **_):
    local = random.Random(5)
    for i in range(6):
        x, y = local.uniform(-1.5, 1.5), local.uniform(-1.5, 1.5)
        k.box(f"trash_{(i + 1) % 5}", x - 0.15, y - 0.08, 0, x + 0.15, y + 0.08, 0.06)
    k.box("reed", -1.2, -0.6, 0, 0.8, 0.5, 0.02)  # algae mat


def sb_sintex(k, **_):
    """Chunky yellow Sintex tank sized to read from the aerial camera (1000-1500 l)."""
    k.cyl("concrete", 0, 0, 0, 1.2, 0.15, segs=10)  # stand
    k.cyl("dist_sintex", 0, 0, 0.15, 1.05, 1.6, segs=16)  # exaggerated like the plate so it reads from the air
    k.cyl("dist_sintex", 0, 0, 1.75, 1.05, 0.38, segs=16, r_top=0.42)
    k.cyl("dist_sintex", 0, 0, 2.13, 0.4, 0.12, segs=12)
    for z in (0.55, 1.1):
        k.cyl("dist_sintex", 0, 0, z, 1.09, 0.07, segs=16)


def sb_old_tank(k, **_):
    k.cyl("tank_grey", 0, 0, 0, 0.7, 1.2, segs=10)
    k.cyl("paint_black", 0, 0, 1.2, 0.3, 0.06, segs=8)


def sb_solar(k, n=1, **_):
    """Row of n tilted blue panels on an aluminium frame, centred at the origin."""
    w = 1.05
    for i in range(n):
        x = (i - (n - 1) / 2) * (w + 0.08)
        m = Matrix.Translation((x, 0, 0.75)) @ Matrix.Rotation(math.radians(-15), 4, "X")
        k.obox("dist_solar", m, w, 1.9, 0.05)
        k.obox("dist_solar_frame", m @ Matrix.Translation((0, 0, -0.04)), w + 0.06, 1.96, 0.03)
    half = (n * (w + 0.08)) / 2
    for x in (-half, half):
        k.box("aluminium", x - 0.03, 0.4, 0, x + 0.03, 0.46, 1.0)
        k.box("aluminium", x - 0.03, -0.46, 0, x + 0.03, -0.4, 0.5)


def sb_laundry(k, **_):
    for x in (-2.0, 2.0):
        k.box("black_metal", x - 0.03, -0.03, 0, x + 0.03, 0.03, 1.8)
    k.segment("black_metal", (-2.0, 0, 1.75), (2.0, 0, 1.75), 0.01, 0.01)
    for i in range(6):
        x = -1.7 + i * 0.62
        k.box(f"cloth_{i % 6}", x, -0.01, 1.05 + (i % 2) * 0.2, x + 0.45, 0.01, 1.74)


def sb_temple(k, variant="small", **_):
    s = 1.0 if variant == "small" else 2.6
    k.box("standin_magenta", -1.5 * s, -1.5 * s, 0, 1.5 * s, 1.5 * s, 3.0 * s)
    k.cyl("standin_magenta", 0, 0, 3.0 * s, 1.4 * s, 2.5 * s, segs=4, r_top=0.1)


def sb_half_built(k, w=10, d=12, floors=3, **_):
    for f in range(floors + 1):
        k.box("concrete", -w / 2, -d / 2, f * FLOOR_H, w / 2, d / 2, f * FLOOR_H + 0.2)
    for x in np.linspace(-w / 2 + 0.2, w / 2 - 0.2, 3):
        for y in np.linspace(-d / 2 + 0.2, d / 2 - 0.2, 3):
            k.box("concrete", x - 0.15, y - 0.15, 0, x + 0.15, y + 0.15, floors * FLOOR_H)
            k.box("steel", x - 0.08, y - 0.08, floors * FLOOR_H, x + 0.08, y + 0.08, floors * FLOOR_H + 1.2)
    k.box("tarp_blue", -w / 2, -d / 2 - 0.05, FLOOR_H, w / 2, -d / 2, 2 * FLOOR_H)


def sb_metro_site(k, **_):
    k.cyl("viaduct", 0, 0, 0, 1.0, 6.0, segs=16)
    for a in range(8):
        ang = a / 8 * math.tau
        k.box("steel", math.cos(ang) * 0.8 - 0.03, math.sin(ang) * 0.8 - 0.03, 6.0,
              math.cos(ang) * 0.8 + 0.03, math.sin(ang) * 0.8 + 0.03, 8.5)
    for sx, sy, ex, ey in ((-3, -1.6, 3, -1.6), (-3, 1.6, 3, 1.6), (-3, -1.6, -3, 1.6), (3, -1.6, 3, 1.6)):
        k.segment("barricade", (sx, sy, 0.5), (ex, ey, 0.5), 0.08, 1.0)


# ======================================================= module probes ===
MODULES = {}


def module(name):
    if name not in MODULES:
        try:
            MODULES[name] = importlib.import_module(name)
            log(f"module {name}: loaded")
        except Exception as exc:  # missing or broken module -> stand-in
            MODULES[name] = None
            log(f"module {name}: stand-in ({type(exc).__name__}: {exc})")
    return MODULES[name]


STANDIN = {
    "tea_stall": sb_tea, "coconut_cart": sb_coconut, "dosa_stall": sb_dosa, "flower_seller": sb_flower,
    "pothole": sb_pothole, "trash_pile": sb_trash, "auto_rickshaw": sb_auto, "scooter": sb_scooter,
    "bike": sb_scooter, "car": sb_car, "bmtc_bus": sb_bus,
}
SL_KWARGS = {"pothole": ("size", {"s": 0.5, "m": 0.9, "l": 1.4}), "trash_pile": ("size", {"s": 0.7, "m": 1.0, "l": 1.5})}


def street_source(kind, variant=None):
    """Instancing key for a street-life kind (module builder, else stand-in)."""
    key = f"sl.{kind}" + (f".{variant}" if variant else "")
    if key in SOURCES:
        return key

    def run(k):
        sl = module("props.street_life")
        fn = None
        if sl is not None and kind in getattr(sl, "KINDS", {}):
            fn = sl.KINDS[kind][0]
        kwargs = {}
        if kind == "car" and variant:
            kwargs = {"paint": variant}
        elif kind in SL_KWARGS and variant:
            kwargs = {SL_KWARGS[kind][0]: SL_KWARGS[kind][1][variant]}
        if fn is not None:
            try:
                fn(k, **kwargs)
                return
            except TypeError:
                try:
                    fn(k)
                    return
                except Exception:
                    log(f"street_life {kind} failed:\n{traceback.format_exc()}")
            except Exception:
                log(f"street_life {kind} failed:\n{traceback.format_exc()}")
        STANDIN[kind](k, size=variant, paint=variant)

    SOURCES[key] = run
    return key


def init_sources():
    SOURCES.update({
        "sintex": sb_sintex, "old_tank": sb_old_tank, "laundry": sb_laundry,
        "reeds": sb_reeds, "debris": sb_debris,
    })
    for n in (2, 3, 4):
        SOURCES[f"solar_{n}"] = lambda k, n=n: sb_solar(k, n=n)
    for sp in trees_mod.SPECIES:
        for v in range(trees_mod.VARIANTS):
            SOURCES[f"tree_{sp}_{v}"] = lambda k, sp=sp, v=v: trees_mod.build(k, sp, v)


# ================================================================ trees ===
# Plot + street-front strips kept free of trees so landmarks stay visible (filled by place_landmarks).
LANDMARK_CLEAR = []
# Hero offices are built at LANDMARK_SCALE (3×) their module size so they read from the
# aerial overview like the "Urban cityscape" reference (Paper node 9X-0). A landmark
# entry in the map JSON may override it with "scale".
LANDMARK_SCALE = 3.0
# street/yard tree mix (plate B: rain trees and neem-like crowns, gulmohar and pink accents)
# (props/trees.py leaf-card family, the same construction as the avenue trees)
TREE_MIX = (("rain", 28), ("neem", 24), ("mango", 14), ("honge", 14), ("gulmohar", 8), ("tabebuia", 4),
            ("coconut", 6), ("areca", 2))
KIND_SPECIES = {"shrub": "shrub", "pink": "tabebuia", "bougain": "bougain", "gulmohar": "gulmohar",
                "rain": "rain", "neem": "neem", "mango": "mango", "honge": "honge", "coconut": "coconut",
                "areca": "areca"}


def tree(x, y, h, kind="tree", z=0.0):
    """Instance a procedural tree (props/trees.py) of height h; same meshes for web and Cycles."""
    if any(contains_xy(zone, x, y) for zone in LANDMARK_CLEAR) or on_avenue(x, y):
        return
    species = KIND_SPECIES.get(kind)
    if species is None:
        species = rng.choices([t[0] for t in TREE_MIX], weights=[t[1] for t in TREE_MIX])[0]
    key = f"tree_{species}_{rng.randrange(trees_mod.VARIANTS)}"
    put(key, x, y, rng.uniform(0, 360), z, scale=h / trees_mod.REF_H)


# ================================================================ scene ===
class World:
    """Shared spatial state built from district.json."""

    def __init__(self, data):
        ext = data["extent"]
        self.rect = sbox(ext["xmin"], ext["ymin"], ext["xmax"], ext["ymax"])
        if CROP:
            self.rect = sbox(*CROP)
        self.roads = [r for r in data["roads"] if in_crop(r["pts"])]
        self.buildings = [b for b in data["buildings"] if in_crop([centroid_of(b["ring"])])]
        self.water = [w for w in data["water"] if in_crop(w["ring"])]
        self.waterways = [w for w in data["waterways"] if in_crop(w["pts"])]
        self.parks = [p for p in data["parks"] if in_crop(p["ring"])]
        self.removed = set()
        self.frontage_ids = set()  # commercial_frontage plots built by props/frontage.py
        self.station_legs = []
        self.station_stairs = []
        for r in self.roads:
            w = r["width"]
            if r["oneway"] and r["cls"] in BIG:
                w *= 0.55
            r["w"] = w
            r["line"] = LineString(r["pts"])
        self.asphalt = [r for r in self.roads if r["cls"] not in PATH_CLASSES]
        self.big = [r for r in self.asphalt if r["cls"] in FOOT_W]
        self.road_tree = STRtree([r["line"] for r in self.asphalt])
        self.junctions = self._junctions()

    def _junctions(self):
        seen = defaultdict(set)
        for i, r in enumerate(self.asphalt):
            for p in r["pts"]:
                seen[(round(p[0], 1), round(p[1], 1))].add(i)
        return [k for k, v in seen.items() if len(v) >= 2]

    def nearest_road(self, geom, accept=None, max_distance=150):
        idx = self.road_tree.query(geom.buffer(max_distance))
        best = (float("inf"), None)
        for i in idx:
            r = self.asphalt[i]
            if accept and not accept(r):
                continue
            d = r["line"].distance(geom)
            if d < best[0]:
                best = (d, r)
        return best


def centroid_of(ring):
    return (sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))


def build_ground(world):
    t0 = time.time()
    # 100 Feet Road (carriageway, footpaths, junction mouths up to the building line) and the office
    # aprons are built by build_avenue_road; generic surfaces stop at their edge
    av_cut = unary_union([AV["zone"], *[a["poly"] for a in AV["aprons"]]]) if AV else Polygon()
    asphalt = unary_union([r["line"].buffer(r["w"] / 2, quad_segs=4) for r in world.asphalt if not r.get("avenue")])
    asphalt = asphalt.difference(av_cut).intersection(world.rect)
    park_polys = [orient(Polygon(p["ring"]).buffer(0), 1.0) for p in world.parks]
    park_union = unary_union(park_polys) if park_polys else Polygon()
    paths = []
    for r in world.roads:
        if r["cls"] not in PATH_CLASSES:
            continue
        if not park_union.is_empty and r["line"].intersection(park_union).length > 0.5 * r["line"].length:
            continue
        paths.append(r["line"].buffer(max(r["w"], 1.6) / 2, quad_segs=2))
    path_geom = unary_union(paths).difference(asphalt).difference(av_cut).intersection(world.rect) if paths else Polygon()

    lakes = [orient(Polygon(w["ring"]).buffer(0), 1.0) for w in world.water if w["kind"] != "drain"]
    drain_polys = [orient(Polygon(w["ring"]).buffer(0), 1.0) for w in world.water if w["kind"] == "drain"]
    channels = []
    for ww in world.waterways:
        if ww["tunnel"]:
            continue
        width = {"canal": 6.0, "stream": 4.0, "river": 8.0, "ditch": 1.8}.get(ww["kind"], 2.8)
        channels.append(LineString(ww["pts"]).buffer(width / 2, cap_style="flat"))
    channel = unary_union(channels + drain_polys).difference(asphalt).intersection(world.rect) if channels or drain_polys else Polygon()
    lake_geom = unary_union(lakes).intersection(world.rect) if lakes else Polygon()
    shore = lake_geom.buffer(4.5).difference(lake_geom).difference(asphalt).intersection(world.rect) if lakes else Polygon()
    coping = channel.buffer(0.3).difference(channel).difference(asphalt) if not channel.is_empty else Polygon()

    footpath = unary_union([
        r["line"].buffer(r["w"] / 2 + foot_w(r), quad_segs=4, cap_style="flat") for r in world.big if not r.get("avenue")
    ]).difference(asphalt).difference(lake_geom.buffer(4.5)).difference(coping.buffer(0.01)).difference(channel)
    footpath = footpath.difference(park_union).difference(av_cut).intersection(world.rect)
    footpath = footpath.buffer(-0.05).buffer(0.05)
    log(f"ground unions {time.time() - t0:.1f}s")

    with kit.layer("district"):
        # earth block under the tile, a subtle edge like the devfolio diorama
        minx, miny, maxx, maxy = world.rect.bounds
        kit.box("earth", minx, miny, outskirts_earth_floor(-8.0), maxx, maxy, DRAIN_Z - 0.4)  # below sunken lakes/drains [outskirts: thin]
        taken = unary_union([asphalt, path_geom, footpath, park_union, lake_geom, shore, channel, coping, av_cut])
        ground = world.rect.difference(taken)
        # no bare dirt: a pale sidewalk strip along every street, paved compounds around
        # the houses, and lawn/garden on the open land that is left
        sidewalk = asphalt.buffer(SIDEWALK_W, quad_segs=3).intersection(ground).buffer(-0.05).buffer(0.05)
        bld = unary_union([Polygon(b["ring"]).buffer(0) for b in world.buildings if len(b["ring"]) >= 3])
        yard = bld.buffer(YARD_W, quad_segs=3).intersection(ground).difference(sidewalk)
        lawn = ground.difference(sidewalk).difference(yard).buffer(-0.05).buffer(0.05)
        yard = ground.difference(sidewalk).difference(lawn)
        flat_fill("yard", yard, 0.0, tiled=True)
        flat_fill("garden", lawn, 0.01, tiled=True)
        flat_fill("sidewalk", sidewalk, SIDEWALK_Z, tiled=True)
        prism_sides("kerb", sidewalk, 0.0, SIDEWALK_Z)
        flat_fill("asphalt", asphalt, ROAD_Z, tiled=True)
        if not kit.WEB:  # the 2 cm asphalt edge sits behind the sidewalk's taller kerb wall almost everywhere
            prism_sides("kerb", asphalt, 0.0, ROAD_Z)
        flat_fill("footpath", path_geom, PATH_Z, tiled=True)
        flat_fill("footpath", footpath, FOOT_Z, tiled=True)
        prism_sides("kerb", footpath, 0.0, FOOT_Z)
        # broken footpath: missing slabs show soil
        minx, miny, maxx, maxy = footpath.bounds if not footpath.is_empty else (0, 0, 0, 0)
        target = int(footpath.area / 45)
        tries = 0
        shapely.prepare(footpath)
        while target > 0 and tries < target * 10:
            tries += 1
            x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
            if contains_xy(footpath, x, y):
                s = rng.uniform(0.45, 0.75)
                acc_box("broken_paver", x, y, rng.uniform(0, 3.14), s, s * rng.uniform(0.8, 1.6), FOOT_Z - 0.1, FOOT_Z + 0.004, bottom=False)
                target -= 1
        # lakes: sunken water, muddy banks and shore
        deep, mid = outskirts_lake_bands(lake_geom)  # [outskirts] = buffer(-14), buffer(-5) unless the ring is on
        flat_fill("water", deep, LAKE_Z)
        flat_fill("water_mid", mid.difference(deep), LAKE_Z)
        flat_fill("water_shallow", lake_geom.difference(mid), LAKE_Z)
        outskirts_lake_banks(lake_geom)  # [outskirts] prism_sides("sand_shore", ...) minus the plate-edge seam
        flat_fill("sand_shore", shore, 0.0)
        # open storm drains: concrete channels with murky water
        flat_fill("drain_water", channel, DRAIN_Z)
        prism_sides("concrete", channel, DRAIN_Z - 0.2, 0.3, inward=True)
        flat_fill("concrete", coping, 0.3)
        prism_sides("concrete", channel.buffer(0.3), 0.0, 0.3)
    world.asphalt_geom = asphalt
    world.ground = ground
    world.lawn = lawn
    world.footpath = footpath
    world.lakes = lake_geom
    world.channel = channel
    world.park_union = park_union
    world.shore = shore
    shapely.prepare(asphalt)
    log(f"ground done {time.time() - t0:.1f}s")


def build_markings(world):
    jgrid = defaultdict(list)
    for j in world.junctions:
        jgrid[(int(j[0] // 30), int(j[1] // 30))].append(j)

    def near_junction(x, y, r):
        gx, gy = int(x // 30), int(y // 30)
        for i in (-1, 0, 1):
            for k in (-1, 0, 1):
                for j in jgrid.get((gx + i, gy + k), ()):
                    if (j[0] - x) ** 2 + (j[1] - y) ** 2 < r * r:
                        return True
        return False

    with kit.layer("district"):
        for r in world.asphalt:
            if r["cls"] not in MARKED or r["w"] < 7.5 or r.get("avenue"):
                continue
            offsets = [0.0]
            if r["w"] >= 14:
                offsets = [-r["w"] / 4, 0.0, r["w"] / 4]
            median = r.get("median_w") or 0.0
            if median:  # two lane dividers per carriageway, none under the median
                lane = (r["w"] - median) / 2 / 3
                offsets = [sign * (median / 2 + k * lane) for sign in (-1, 1) for k in (1, 2)]
            if r["oneway"]:
                offsets = [o for o in (-r["w"] / 6, r["w"] / 6)] if r["w"] >= 7 else []
            for x, y, dx, dy in walk(r["line"], 7.0, offset=2.0):
                if near_junction(x, y, 14.0):
                    continue
                nx, ny = -dy, dx
                for o in offsets:
                    cx, cy = x + nx * o, y + ny * o
                    if on_avenue(cx, cy):
                        continue
                    mat ="marking_yellow" if (o == 0.0 and r["cls"] in BIG and not r["oneway"]) else "marking"
                    acc_box(mat, cx, cy, math.atan2(dy, dx), 3.0, 0.14, MARK_Z - 0.02, MARK_Z, bottom=False)
        # zebra crossings at signals
        count = 0
        for sx, sy in DATA["hints"]["signals"]:
            if not in_crop([(sx, sy)]):
                continue
            p = Point(sx, sy)
            legs = [r for r in world.asphalt if r["cls"] in FOOT_W and r["line"].distance(p) < 5.0 and not r.get("avenue")]
            if not legs:
                continue
            cross_w = max(r["w"] for r in legs)
            for r in legs:
                s = r["line"].project(p)
                for sign in (-1, 1):
                    s2 = s + sign * (cross_w / 2 + 3.0)
                    if not 0 < s2 < r["line"].length:
                        continue
                    q = r["line"].interpolate(s2)
                    q2 = r["line"].interpolate(min(r["line"].length, s2 + 0.5))
                    q1 = r["line"].interpolate(max(0, s2 - 0.5))
                    dx, dy = q2.x - q1.x, q2.y - q1.y
                    n = math.hypot(dx, dy) or 1
                    dx, dy = dx / n, dy / n
                    ang = math.atan2(dy, dx)
                    for o in np.arange(-r["w"] / 2 + 0.6, r["w"] / 2 - 0.5, 1.0):
                        cx, cy = q.x - dy * o, q.y + dx * o
                        if contains_xy(world.asphalt_geom, cx, cy) and not on_avenue(cx, cy, 1.5):
                            acc_box("marking", cx, cy, ang, 3.0, 0.5, MARK_Z - 0.02, MARK_Z, bottom=False)
                    count += 1
        log(f"zebra crossings {count}")


# ======================================================== 100 Feet Road ===
# The showpiece avenue (plate JSON road with "avenue": true) is built by the dedicated modules:
# props/avenue.py (carriageway, median, kerbs, footpaths, junction mouths up to the building line,
# driveways), props/frontage.py (the shop street wall) and props/avenue_dressing.py (trees, poles,
# shelters, gantries, signals, parked and moving life). Generic roads, footpaths, markings and
# street life stop at the avenue's building line (AV["zone"]).
AV = {}
_AV_PADS = {}
AV_SEED = 7
AV_SIGNAL_OFFSET = 10.0  # avenue_dressing puts junction signals 10 m before the junction centre
OFFICE_CLEAR_PAD = 3.0  # sightline zone beyond each office plot edge: no poles, shelters, parked cars
OFFICE_TREE_PAD = -2.0  # no kerb trees across the middle of an office front (plot edges may keep theirs)
VISIBLE_HOTSPOT_TREE_PAD = 4.0  # mature crowns at plot edges hid the Toit and ARAKU signs from the road
VISIBLE_HOTSPOTS = {"toit", "araku"}
OFFICE_DRIVE_W = 4.5
FRONTAGE_DRIVE_RATE = 0.3
MAJOR = {"primary", "secondary", "tertiary", "trunk"}
TRUNK_R = 0.5  # walk-collider radius of an avenue tree trunk
POLE_R = 0.25
SHELTER_HALF = (4.1, 1.1)  # BBMP shelter footprint half extents (along, across the road)
# walkable depth behind the plot line before a frontage building starts (forecourt + podium steps)
FRONTAGE_SETBACK = {"glass_box": 2.4, "acp_showroom": 2.4, "mixed_commercial": 2.4, "rooftop_billboard": 2.4,
                    "converted_bungalow": 0.3}


def on_avenue(x, y, pad=0.3):
    """True inside 100 Feet Road's footprint (building line to building line), grown by `pad`."""
    if not AV:
        return False
    zone = _AV_PADS.get(pad)
    if zone is None:
        zone = AV["zone"].buffer(pad) if pad else AV["zone"]
        shapely.prepare(zone)
        _AV_PADS[pad] = zone
    return contains_xy(zone, x, y)


def on_carriageway(x, y, pad=0.0):
    return bool(AV) and AV["centre"].distance(Point(x, y)) < AV["c"] + pad


def av_s(x, y):
    """Distance along the built (filleted) avenue centreline."""
    return AV["mod"].Line.project_on(AV["fl"].v, x, y)


def av_st(x, y):
    """(s, t) of a point: t > 0 to the left of travel (east; props/avenue.py convention)."""
    fl = AV["fl"]
    s = av_s(x, y)
    px, py = fl.xy(s)
    a = fl.angle(s)
    return s, -(x - px) * math.sin(a) + (y - py) * math.cos(a)


def _points(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "Point":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "Point"]


def avenue_mouths(world):
    """Side-road mouths on each side of the avenue: where each cross road meets the building line.

    One junction per side at the s where the side road's centre crosses that building line, so the
    generic road beyond lines up with the avenue's kerbed mouth even for oblique crossings; its width
    along the avenue is w / sin(angle). Mouths closer than a corner pair are merged."""
    raw_line, c, B, R = AV["raw_line"], AV["c"], AV["B"], AV["R"]
    found = {1: [], -1: []}
    for r in world.asphalt:
        if r.get("avenue") or r["line"].distance(raw_line) > B + 1:
            continue
        for side in (1, -1):
            at_b = _points(r["line"].intersection(raw_line.offset_curve(side * B)))
            at_c = _points(r["line"].intersection(raw_line.offset_curve(side * c)))
            for p in at_b:
                sb = raw_line.project(p)
                near = [q for q in at_c if q.distance(p) < 3 * (B - c)]
                cot = 0.0
                if near:
                    q = min(near, key=p.distance)
                    cot = max(-1.5, min(1.5, (sb - raw_line.project(q)) / (B - c)))
                w = r["w"] * math.sqrt(1 + cot * cot)
                found[side].append({"side": side, "lo": sb - w / 2, "hi": sb + w / 2, "cls": {r["cls"]}, "ids": {r["id"]}})
    mouths = []
    for side, ms in found.items():
        merged = []
        for m in sorted(ms, key=lambda q: q["lo"]):
            if merged and m["lo"] - merged[-1]["hi"] < 2 * R + 1.0:
                pm = merged[-1]
                pm["hi"] = max(pm["hi"], m["hi"])
                pm["cls"] |= m["cls"]
                pm["ids"] |= m["ids"]
            else:
                merged.append(m)
        for m in merged:
            m["s"] = (m["lo"] + m["hi"]) / 2
            m["w"] = m["hi"] - m["lo"]
            m["fs"] = AV["fl"].from_raw(m["s"])  # on the built line
            mouths.append(m)
    return mouths


def avenue_offices():
    out = []
    for lm in DATA["landmarks"]:
        if lm.get("road") != DATA["avenue"]["name"] or not in_crop([lm["xy"]]):
            continue
        mod = module(f"landmarks.{lm['id']}")
        fp = getattr(mod, "FOOTPRINT", None) if mod else None
        fp = tuple(fp) if fp else tuple(lm.get("plot") or (16.0, 16.0))
        scale = float(lm.get("scale", LANDMARK_SCALE))
        w, d = fp[0] * scale, fp[1] * scale
        x, y = lm["xy"]
        r = math.radians(lm["rot"])
        fx, fy = math.sin(r), -math.cos(r)
        ex, ey = x + fx * d / 2, y + fy * d / 2  # plot front centre (the viewer's "entrance")
        s, t = av_st(ex, ey)
        out.append({"id": lm["id"], "hotspot": lm["id"] in HOTSPOTS, "x": x, "y": y, "rot": lm["rot"], "w": w, "d": d, "ex": ex, "ey": ey,
                    "s": s, "side": 1 if t > 0 else -1, "s0": s - w / 2, "s1": s + w / 2,
                    "raw_s": AV["raw_line"].project(Point(ex, ey))})
    return out


def office_block(side, s, pad):
    return any(o["side"] == side and o["s0"] - pad < s < o["s1"] + pad for o in AV["offices"])


def blocked_hotspot_tree(side, s):
    return any(o["id"] in VISIBLE_HOTSPOTS and o["side"] == side
               and o["s0"] - VISIBLE_HOTSPOT_TREE_PAD < s < o["s1"] + VISIBLE_HOTSPOT_TREE_PAD
               for o in AV["offices"])


def in_mouth(side, s, pad):
    return any(m["side"] == side and m["fs"] - m["w"] / 2 - pad < s < m["fs"] + m["w"] / 2 + pad for m in AV["mouths"])


def frontage_plots(world):
    """The commercial_frontage lots as plot rectangles whose front sits on the avenue's building line."""
    fr_mod = module("props.frontage")
    if fr_mod is None:
        return []
    centre, B = AV["centre"], AV["B"]
    plots = []
    for b in world.buildings:
        if b.get("type") != "commercial_frontage" or b["id"] in world.removed:
            continue
        ring = [tuple(p) for p in b["ring"]]
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        if len(ring) != 4:
            continue
        edges = [(ring[i], ring[(i + 1) % 4]) for i in range(4)]
        mids = [((a[0] + e[0]) / 2, (a[1] + e[1]) / 2) for a, e in edges]
        fi = min(range(4), key=lambda i: centre.distance(Point(mids[i])))
        fm, bm = mids[fi], mids[(fi + 2) % 4]
        w = (math.dist(*edges[fi]) + math.dist(*edges[(fi + 2) % 4])) / 2
        d0 = math.dist(fm, bm)
        ux, uy = (bm[0] - fm[0]) / d0, (bm[1] - fm[1]) / d0
        gap = centre.distance(Point(fm)) - B  # plate leaves 0.15 m: close it, the shop stands on the line
        d = d0 + gap
        fx, fy = fm[0] - ux * gap, fm[1] - uy * gap
        s, t = av_st(fx, fy)
        plots.append({"id": b["id"], "cx": fx + ux * d / 2, "cy": fy + uy * d / 2, "w": w, "d": d,
                      "rot": b.get("front_rot", facing(-ux, -uy)), "side": 1 if t > 0 else -1, "s": s,
                      "floors": int(b["levels"]), "raw_s": AV["raw_line"].project(Point(fx, fy))})
    # styles: seeded per plot, never the same style twice in a row along a side
    for side in (1, -1):
        prev, prev_end = None, -1e9
        for p in sorted((p for p in plots if p["side"] == side), key=lambda q: q["s"]):
            rng_p = random.Random(p["id"])
            style = rng_p.choices(fr_mod.STYLES, fr_mod.STYLE_WEIGHTS)[0]
            adjacent = p["s"] - p["w"] / 2 - prev_end < 3.0
            while adjacent and style == prev:
                style = rng_p.choices(fr_mod.STYLES, fr_mod.STYLE_WEIGHTS)[0]
            p["style"] = style
            prev, prev_end = style, p["s"] + p["w"] / 2
    return plots


def avenue_driveways():
    """Dropped-kerb driveways: two at every office forecourt, one at about a third of the shop plots."""
    out, taken = [], []

    def add(raw_s, side, w):
        fs = AV["fl"].from_raw(raw_s)
        if in_mouth(side, fs, AV["R"] + w / 2 + 3.0) or any(sd == side and abs(fs - q) < w + 3 for sd, q in taken):
            return
        taken.append((side, fs))
        out.append({"s": round(raw_s, 2), "side": "left" if side > 0 else "right", "width": w})

    for o in AV["offices"]:
        for k in (-0.3, 0.3):
            add(o["raw_s"] + k * o["w"], o["side"], OFFICE_DRIVE_W)
    for p in AV["frontage"]:
        if p["w"] >= 9.0 and random.Random(p["id"] * 3 + 1).random() < FRONTAGE_DRIVE_RATE:
            add(p["raw_s"], p["side"], 3.4)
    return out


def office_aprons():
    """Paved apron from the back of the footpath (FOOT_Z) down to each office plot's front (z = 0)."""
    fl, B, n = AV["fl"], AV["B"], 10
    out = []
    for o in AV["offices"]:
        t = math.radians(o["rot"])
        ca, sa = math.cos(t), math.sin(t)
        P, Q = [], []
        for i in range(n + 1):
            u = -o["w"] / 2 + o["w"] * i / n
            v = -o["d"] / 2
            px, py = o["x"] + ca * u - sa * v, o["y"] + sa * u + ca * v
            P.append((px, py))
            Q.append(fl.xy(av_s(px, py), o["side"] * B))
        poly = Polygon(Q + P[::-1]).buffer(0)
        if poly.area < 1.0:
            continue
        out.append({"id": o["id"], "P": P, "Q": Q, "poly": poly})
    return out


def plan_avenue(world):
    road = next((r for r in world.asphalt if r.get("avenue")), None)
    if road is None or not DATA.get("avenue"):
        return
    avm = module("props.avenue")
    if avm is None:
        return
    raw = [tuple(map(float, p)) for p in road["pts"]]
    fl = avm.Line(raw)
    c, fw = road["width"] / 2, foot_w(road)
    centre = LineString(fl.v)
    AV.update(road=road, mod=avm, raw=raw, raw_line=LineString(raw), fl=fl, centre=centre, c=c, fw=fw, B=c + fw,
              R=min(avm.CORNER_R, fw - 0.5), median=road.get("median_w") or 0.0,
              zone=centre.buffer(c + fw, cap_style="flat"))
    AV["mouths"] = avenue_mouths(world)
    AV["junctions"] = [{"s": round(m["s"], 2), "width": round(m["w"], 2), "side": "left" if m["side"] > 0 else "right",
                        "stub": 0.0} for m in AV["mouths"]]
    AV["offices"] = avenue_offices()
    AV["frontage"] = frontage_plots(world)
    AV["driveways"] = avenue_driveways()
    AV["aprons"] = office_aprons()
    log(f"avenue plan: {fl.L:.0f} m, {len(AV['junctions'])} mouths "
        f"{[(round(m['s']), m['side'], round(m['w'], 1)) for m in AV['mouths']]}, {len(AV['offices'])} offices, "
        f"{len(AV['frontage'])} frontage plots, {len(AV['driveways'])} driveways")


def build_avenue_road(world):
    """Carriageway, median, kerbs, footpaths and junction mouths (district layer) + office aprons."""
    if not AV:
        return
    road = AV["road"]
    with kit.layer("district"):
        info = AV["mod"].build_avenue(kit, AV["raw"], carriage_w=road["width"], median_w=AV["median"], foot_w=AV["fw"],
                                      seed=AV_SEED, junctions=AV["junctions"], driveways=AV["driveways"], z0=ROAD_Z)
        zt = info["levels"]["footpath"]
        for ap in AV["aprons"]:
            P, Q = ap["P"], ap["Q"]
            for i in range(len(P) - 1):
                pts = [(*Q[i], zt), (*Q[i + 1], zt), (*P[i + 1], 0.0), (*P[i], 0.0)]
                if tri_cross(pts[0], pts[1], pts[2]) < 0:
                    pts = pts[::-1]
                ACC.face("avenue_pavers_grey", pts, uvs=[(p[0] / 1.6, p[1] / 1.6) for p in pts])
            for (q, p, q2) in ((Q[0], P[0], Q[1]), (Q[-1], P[-1], Q[-2])):  # tapered side walls
                tri = [(*q, 0.0), (*p, 0.0), (*q, zt)]
                ox, oy = q[0] - q2[0], q[1] - q2[1]  # outward, away from the apron
                nx, ny, _ = kit_normal(tri)
                if nx * ox + ny * oy < 0:
                    tri = tri[::-1]
                ACC.face("concrete", tri)
    AV["info"] = info
    AV["levels"] = info["levels"]
    extra = extra_tree_pits(info)
    log(f"avenue road: {len(extra)} extra tree pits in the gaps; length {info['length']} m, {len(info['tree_pits'])} tree pits, {len(info['pole_spots'])} poles, "
        f"{len(info['bus_stop_spots'])} bus stops, {len(info['parking_slots'])} parking slots, "
        f"{len(info['crossings'])} crossings, levels {info['levels']}")


def extra_tree_pits(info):
    """Top up props/avenue.py's tree pits (junction ramps on both footpaths leave long bare gaps) to an
    irregular 9-14 m rhythm: bare-earth pits at the same kerb offset, clear of mouths, crossing ramps,
    driveways, bus stops and poles. Appended to info["tree_pits"]."""
    fl, c, R, zt = AV["fl"], AV["c"], AV["R"], info["levels"]["footpath"]
    rng_x = random.Random(AV_SEED * 101)
    ramps = [z for j in info["junctions"] for z in (j["z1"], j["z2"])]
    drives = [(AV["fl"].from_raw(d["s"]), 1 if d["side"] == "left" else -1, d["width"]) for d in AV["driveways"]]
    added = []
    for side in (1, -1):
        taken = sorted(e["s"] for e in info["tree_pits"] if e["side"] == side)
        poles = [e["s"] for e in info["pole_spots"] if e["side"] == side]
        stops = [e["s"] for e in info["bus_stop_spots"] if e["side"] == side]

        def free(s, taken=taken, poles=poles, stops=stops, side=side):
            return (6.0 < s < fl.L - 6.0 and not in_mouth(side, s, R + 2.0)
                    and all(abs(s - z) > 3.4 for z in ramps)
                    and all(not (sd == side and abs(s - ds) < w / 2 + 1.4) for ds, sd, w in drives)
                    and all(abs(s - q) > 7.5 for q in stops) and all(abs(s - q) > 2.2 for q in poles)
                    and all(abs(s - q) > 6.0 for q in taken))

        s = 4.0
        while s < fl.L - 6.0:
            prev = max((q for q in taken if q <= s), default=-1e9)
            nxt = min((q for q in taken if q > s), default=1e9)
            if s - prev >= 8.5 and nxt - s >= 6.0 and free(s):
                t = side * (c + 0.85)
                x, y = fl.xy(s, t)
                pts = []
                rot = rng_x.uniform(0, math.pi)
                for k in range(11):
                    a = math.tau * k / 11
                    j = rng_x.uniform(0.8, 1.12)
                    u, v = math.cos(a) * 0.66 * j, math.sin(a) * 0.56 * j
                    pts.append((x + u * math.cos(rot) - v * math.sin(rot), y + u * math.sin(rot) + v * math.cos(rot), zt + 0.005))
                if tri_cross(pts[0], pts[1], pts[2]) < 0:
                    pts = pts[::-1]
                with kit.layer("district"):
                    ACC.face("avenue_soil", pts, uvs=[(q[0] / 2.5, q[1] / 2.5) for q in pts])
                e = {"x": round(x, 3), "y": round(y, 3), "z": round(zt, 3), "s": round(s, 2), "side": side,
                     "kind": "earth", "r": 0.45, "extra": True}
                info["tree_pits"].append(e)
                added.append(e)
                taken.append(s)
                taken.sort()
                s += rng_x.uniform(9.0, 14.0)
            else:
                s += 0.5
    return added


def kit_normal(pts):
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = pts[0], pts[1], pts[2]
    return ((y1 - y0) * (z2 - z0) - (z1 - z0) * (y2 - y0), (z1 - z0) * (x2 - x0) - (x1 - x0) * (z2 - z0),
            (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0))


def build_frontages(world):
    """The avenue's street wall: one props/frontage.py building per commercial_frontage plot."""
    if not AV or not AV["frontage"]:
        return
    fr_mod = module("props.frontage")
    fr_mod.materials(kit)
    zt = AV["levels"]["footpath"]
    styles = defaultdict(int)
    with kit.layer("avenue"):
        for p in AV["frontage"]:
            if p["id"] in world.removed:
                continue
            p["floors"] = frontage_floors(p)
            with kit.at(p["cx"], p["cy"], p["rot"]):
                # plinth at footpath level so the forecourt meets the footpath flush, no step, no gap
                kit.box("fr_forecourt", -p["w"] / 2, -p["d"] / 2, 0.0, p["w"] / 2, p["d"] / 2, zt)
                try:
                    with kit.at(0, 0, 0, z=zt):
                        res = fr_mod.build_frontage(kit, p["w"], p["d"], p["floors"], style=p["style"], seed=p["id"] % 100000)
                    p["height"] = res["height"] + zt
                    styles[res["style"]] += 1
                except Exception:
                    log(f"frontage {p['id']} failed:\n{traceback.format_exc()}")
                    p["height"] = zt
                    continue
            world.frontage_ids.add(p["id"])
    log(f"frontages {len(world.frontage_ids)}/{len(AV['frontage'])}: {dict(styles)}")


def frontage_floors(p):
    """Storeys for an avenue frontage: 100 Feet Road is G+2..G+4 commercial (3-5 storeys) whatever the
    OSM levels say; converted bungalows stay G+1. Wide mixed blocks cap at 4 (web triangle budget)."""
    if p["style"] == "converted_bungalow":
        return min(2, max(1, p["floors"]))
    rng_f = random.Random(p["id"] * 7 + 3)
    floors = max(p["floors"], rng_f.choices((3, 4, 5), (0.3, 0.42, 0.28))[0])
    if p["style"] in ("mixed_commercial", "rooftop_billboard") and p["w"] > 17.0:
        floors = min(floors, 4)
    return min(floors, 5)


def fob_blocked(side, s):
    fob = AV.get("fob")
    return bool(fob) and any(sd == side and a < s < b for sd, a, b in fob["clear"])


def avenue_extras_ctx():
    """Plain-data view of the built avenue for props/avenue_extras.py."""
    info, fl = AV["info"], AV["fl"]
    L = fl.L
    metro = AV.get("metro")

    def metro_blocked(s):
        if metro is None:
            return False
        return LineString([fl.xy(s - 3, -AV["B"]), fl.xy(s + 3, AV["B"])]).buffer(4).intersects(metro)

    return {
        "line": fl, "c": AV["c"], "fw": AV["fw"], "median": AV["median"],
        "zr": AV["levels"]["road"], "zt": AV["levels"]["footpath"], "seed": AV_SEED,
        "mouths": [(m["side"], m["fs"] - m["w"] / 2 - AV["R"], m["fs"] + m["w"] / 2 + AV["R"]) for m in AV["mouths"]],
        "junction_zones": [(j["z1"], j["z2"]) for j in info["junctions"]],
        "crossings": [(z - 2.0, z + 2.0) for j in info["junctions"] for z in (j["z1"], j["z2"])],
        "offices": [(o["side"], o["s0"], o["s1"]) for o in AV["offices"]],
        "stops": [(e["s"], e["side"]) for e in info["bus_stop_spots"]],
        "trees": [(e["s"], e["side"]) for e in AV.get("trees", info["tree_pits"])],
        "poles": [{"x": e["x"], "y": e["y"], "s": e["s"], "side": e["side"]} for e in AV.get("poles", info["pole_spots"])],
        "drives": [(1 if d["side"] == "left" else -1, fl.from_raw(d["s"]) - d["width"] / 2, fl.from_raw(d["s"]) + d["width"] / 2)
                   for d in AV["driveways"]],
        "frontage": [{"s": p["s"], "side": p["side"], "w": p["w"], "style": p.get("style"), "id": p["id"]}
                     for p in AV["frontage"]],
        "road_works": info.get("road_works", []), "dug": info.get("dug", []),
        "gantry_s": [L * 0.62, L * 0.28], "metro_blocked": metro_blocked, "fob": AV.get("fob"),
        "fob_blocked": fob_blocked,
    }


# ---- web-only baked leaf dapple: three.js shadow maps are too coarse for sun flecks, so every avenue
# crown gets a draped multiply-style decal (black, alpha = broken leaf shadow) on the footpath and road.
DAPPLE_PX = 512  # per variant; 2 x 2 variants in one texture
DAPPLE_ALPHA = 0.5  # darkness of the painted shade (the lit flecks stay clear)
DAPPLE_GRID = 10  # quads per side of each draped decal (follows kerb / median steps)


def _dapple_image(work):
    """2 x 2 atlas of round crown-shade patches broken by sun flecks (~45 % lit inside the crown)."""
    name = "avenue_dapple"
    if name in bpy.data.images:
        return bpy.data.images[name]
    n = DAPPLE_PX
    grng = np.random.default_rng(71)
    out = np.zeros((2 * n, 2 * n, 4), np.float32)
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n * 2 - 1
    for v in range(4):
        field = np.zeros((n, n), np.float32)
        for cells, amp in ((6, 1.0), (14, 0.6), (34, 0.35)):  # leaf clumps, sprays, leaflet gaps
            g = grng.random((cells + 1, cells + 1)).astype(np.float32)
            t = np.linspace(0, cells, n, endpoint=False)
            i = t.astype(int)
            f = t - i
            f = f * f * (3 - 2 * f)
            a = g[i][:, i] * (1 - f[None, :]) + g[i][:, i + 1] * f[None, :]
            b = g[i + 1][:, i] * (1 - f[None, :]) + g[i + 1][:, i + 1] * f[None, :]
            field += amp * (a * (1 - f[:, None]) + b * f[:, None])
        field /= 1.95
        ang = np.arctan2(yy, xx)
        rim = 0.82 + 0.1 * np.sin(3 * ang + v) + 0.06 * np.sin(5 * ang + 2 * v)  # ragged crown edge
        r = np.hypot(xx, yy) / rim
        foot = np.clip((1.0 - r) / 0.25, 0, 1)
        thr = np.quantile(field[r < 0.8], 0.45)
        shade = np.clip((field - thr) / 0.03, 0, 1)  # soft-edged flecks (sun-disc penumbra)
        alpha = DAPPLE_ALPHA * shade * foot
        rr, cc = divmod(v, 2)
        out[rr * n:(rr + 1) * n, cc * n:(cc + 1) * n, 3] = alpha
    img = bpy.data.images.new(name, 2 * n, 2 * n, alpha=True)
    img.pixels.foreach_set(out.ravel())
    img.filepath_raw = str(Path(work) / f"{name}.png")
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img


def _dapple_material(work):
    name = "avenue_dapple_shade"
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _dapple_image(work)
    tex.extension = "CLIP"
    bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])  # unclipped alpha -> glTF alphaMode BLEND
    mat.surface_render_method = "BLENDED"
    kit.MATS[name] = mat
    return mat


def web_dapple(work):
    """Draped dapple decals under every avenue tree crown (web export only; hidden from Cycles)."""
    if not AV or "levels" not in AV:
        return
    lv, c = AV["levels"], AV["c"]
    half_median = (AV.get("median") or 0.0) / 2

    def ground_z(x, y):
        _, t = av_st(x, y)
        if abs(t) > c:
            return lv["footpath"]
        return lv["median"] if abs(t) < half_median else lv["road"]

    crowns = [o for o in bpy.data.objects if o.type == "MESH" and o.get("layer") == "avenue" and o.data
              and o.data.name.startswith("avenue_") and "_leaf" in o.data.name and "palm" not in o.data.name
              and "sapling" not in o.data.name]
    mat = _dapple_material(work)
    rng_d = random.Random(515)
    verts, faces, uvs = [], [], []
    for o in crowns:
        pts = [o.matrix_world @ Vector(b) for b in o.bound_box]
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
        cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2 * 1.05
        v = rng_d.randrange(4)
        u0, v0 = (v % 2) * 0.5, (v // 2) * 0.5
        rot = rng_d.uniform(0, math.tau)
        cr, sr = math.cos(rot), math.sin(rot)
        base = len(verts)
        g = DAPPLE_GRID
        for j in range(g + 1):
            for i in range(g + 1):
                lx, ly = (i / g * 2 - 1) * half, (j / g * 2 - 1) * half
                x, y = cx + lx * cr - ly * sr, cy + lx * sr + ly * cr
                verts.append((x, y, ground_z(x, y) + 0.03))
        for j in range(g):
            for i in range(g):
                a = base + j * (g + 1) + i
                faces.append((a, a + 1, a + g + 2, a + g + 1))
                for ii, jj in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                    uvs.append((u0 + 0.5 * ii / g, v0 + 0.5 * jj / g))
    if not faces:
        return
    with kit.layer("avenue"):
        obj = kit.mesh_object("avenue_dapple", verts, faces, mat, uvs=[uvs[k:k + 4] for k in range(0, len(uvs), 4)])
    obj.hide_render = True
    log(f"web dapple: {len(crowns)} crowns, {len(faces) * 2} tris")


def build_avenue_extras(world):
    """Foot-over-bridge, extra cables, barricades, stalls, valets and A-frames (props/avenue_extras.py)."""
    if not AV or "info" not in AV:
        return
    ax = module("props.avenue_extras")
    if ax is None:
        return
    with kit.layer("avenue"):
        try:
            counts = ax.build_extras(kit, avenue_extras_ctx())
        except Exception:
            log(f"avenue extras failed:\n{traceback.format_exc()}")
            return
    log(f"avenue extras {counts}; fob {AV.get('fob')}")


def signal_points():
    """Centres of the major crossings, shifted so both signals (s -/+ 10 m) stand clear of mouths."""
    L = AV["fl"].L
    by_id = defaultdict(dict)
    for m in AV["mouths"]:
        if m["cls"] & MAJOR:
            for rid in m["ids"]:
                by_id[rid][m["side"]] = m["fs"]
    out = []
    for sides in by_id.values():
        if len(sides) < 2:
            continue
        base = sum(sides.values()) / len(sides)
        for k in sorted(range(-12, 13), key=abs):
            js = base + k
            spots = [(side, js - side * AV_SIGNAL_OFFSET) for side in (1, -1)]
            if all(0 < ss < L and not in_mouth(side, ss, AV["R"] + 1.5) and not office_block(side, ss, 0)
                   for side, ss in spots) and all(abs(js - q) > 20 for q in out):
                out.append(js)
                break
    return out


def dressing_info(world):
    """Adapter: props/avenue.py's build_avenue() result -> avenue_dressing.dress_avenue()'s avenue_info.

    Keeps a clear sightline zone in front of every hero office and away from signals / metro legs."""
    info, fl, c = AV["info"], AV["fl"], AV["c"]
    sig = signal_points()
    sig_spots = [(side, js - side * AV_SIGNAL_OFFSET) for js in sig for side in (1, -1)]
    legs = world.station_legs

    def near_sig(side, s, r):
        return any(sd == side and abs(s - ss) < r for sd, ss in sig_spots)

    def near_leg(e, r):
        return any(math.dist((e["x"], e["y"]), q) < r for q in legs)

    ax = module("props.avenue_extras")
    if ax is not None and "fob" not in AV:
        try:
            AV["fob"] = ax.plan_fob(avenue_extras_ctx())
        except Exception:
            log(f"fob plan failed:\n{traceback.format_exc()}")
            AV["fob"] = None
    trees = [e for e in info["tree_pits"] if not office_block(e["side"], e["s"], OFFICE_TREE_PAD)
             and not blocked_hotspot_tree(e["side"], e["s"])
             and not near_sig(e["side"], e["s"], 3.0) and not near_leg(e, 2.5) and not fob_blocked(e["side"], e["s"])]
    poles = [e for e in info["pole_spots"] if not office_block(e["side"], e["s"], OFFICE_CLEAR_PAD)
             and not near_sig(e["side"], e["s"], 2.0) and not near_leg(e, 1.5) and not fob_blocked(e["side"], e["s"])]
    stops = [e for e in info["bus_stop_spots"] if not office_block(e["side"], e["s"], OFFICE_CLEAR_PAD + 4.0)]
    parking = [e for e in info["parking_slots"] if not office_block(e["side"], e["s"], 1.0)]
    AV.update(trees=trees, poles=poles, stops=stops, parking=parking, signals=sig, sig_spots=sig_spots)
    lv = info["levels"]
    return {
        "polyline": [tuple(p) for p in fl.v],
        "widths": {"carriageway": AV["road"]["width"] - AV["median"], "median": AV["median"], "footpath": AV["fw"]},
        "tree_pits": [{"x": e["x"], "y": e["y"]} for e in trees],
        "pole_spots": [{"x": e["x"], "y": e["y"]} for e in poles],
        "parking_slots": [{"x": e["x"], "y": e["y"]} for e in parking],
        "bus_stop_spots": [{"x": e["x"], "y": e["y"]} for e in stops],
        "junctions": [fl.xy(js) for js in sig] or [tuple(fl.v[0])],
        "footpath_z": lv["footpath"], "road_z": lv["road"],
    }


def _groups(objs):
    """Linked-duplicate placements: parts of one put() share the same matrix."""
    out = defaultdict(list)
    for o in objs:
        out[tuple(round(v, 3) for row in o.matrix_basis for v in row)].append(o)
    return list(out.values())


def dress_avenue_life(world):
    if not AV or "info" not in AV:
        return
    dr = module("props.avenue_dressing")
    if dr is None:
        return
    AV["legs"] = world.station_legs
    AV["metro"] = None if world.metro_zone.is_empty else world.metro_zone.buffer(12.0)
    info_d = dressing_info(world)
    before = set(bpy.data.objects)
    with kit.layer("avenue"):
        try:
            counts = dr.dress_avenue(kit, info_d, seed=AV_SEED)
        except Exception:
            log(f"dress_avenue failed:\n{traceback.format_exc()}")
            return
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and o.get("layer") == "avenue"]
    fl, L = AV["fl"], AV["fl"].L
    gaps = [(j["z1"] - 4.0, j["z2"] + 4.0) for j in AV["info"]["junctions"]]
    removed = moved = peds = 0
    trunks = [(e["x"], e["y"]) for e in AV["trees"]] + [(e["x"], e["y"]) for e in AV["poles"]]
    AV["gantries"], AV["peds"] = [], []
    for group in _groups(new):
        names = " ".join(o.data.name for o in group)
        x, y = group[0].matrix_basis.translation[:2]
        s, t = av_st(x, y)
        side = 1 if t > 0 else -1
        if "dr_ped_" in names and ((abs(t) > AV["c"] + 0.2 and in_mouth(side, s, 0.4))
                                   or any(math.dist((x, y), q) < 0.9 for q in trunks)):
            for o in group:  # walking in a side-road mouth (no footpath there) or through a trunk
                bpy.data.objects.remove(o)
            peds += 1
        elif "dr_light2__" in names and any(a < s < b for a, b in gaps):
            for o in group:  # median light that landed in a median gap at a junction
                bpy.data.objects.remove(o)
            removed += 1
        elif "gantry" in names and (office_block(side, s, 4.0) or in_mouth(side, s, 8.0)
                                    or any(a < s < b for a, b in gaps)):
            for ds in sorted(range(-120, 121, 2), key=abs):
                s2 = s + ds
                if 20 < s2 < L - 20 and not (office_block(side, s2, 4.0) or in_mouth(side, s2, 8.0)
                                             or any(a < s2 < b for a, b in gaps)
                                             or any(e["side"] == side and abs(e["s"] - s2) < 3.0 for e in AV["trees"])
                                             or any(e["side"] == side and abs(e["s"] - s2) < 2.5 for e in AV["poles"])):
                    x2, y2 = fl.xy(s2, t)
                    for o in group:
                        m = o.matrix_basis.copy()
                        m.translation.x += x2 - x
                        m.translation.y += y2 - y
                        o.matrix_basis = m
                    moved += 1
                    s = s2
                    break
            AV["gantries"].append((s, side))
        elif "gantry" in names:
            AV["gantries"].append((s, side))
        elif "dr_ped_" in names:
            AV["peds"].append((x, y))
    # instancing: every shared mesh under one empty per mesh, like district's own sources
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and o.get("layer") == "avenue"]
    by_mesh = defaultdict(list)
    for o in new:
        if o.parent is None and o.data.users > 2:  # the hidden source + at least two placements
            by_mesh[o.data.name].append(o)
    for name, objs in by_mesh.items():
        empty = bpy.data.objects.new(f"inst.avenue.{name}", None)
        bpy.context.scene.collection.objects.link(empty)
        empty["layer"] = "avenue"
        for o in objs:
            mw = o.matrix_basis.copy()
            o.parent = empty
            o.matrix_parent_inverse.identity()
            o.matrix_basis = mw
    log(f"avenue dressing {counts}; removed {removed} median lights in junction gaps, {peds} pedestrians in "
        f"side-road mouths / trunks; moved {moved} gantries; "
        f"{len(AV['trees'])} trees, {len(AV['poles'])} poles, {len(AV['stops'])} shelters, {len(AV['signals'])} signal junctions")


def avenue_spawns():
    """Explore spawn per office: on the parking shoulder (the near lane, kept clear of parked cars in
    front of offices) facing the office's front, clear of trunks, poles and shelters."""
    fl, c = AV["fl"], AV["c"]
    obst = [(e["x"], e["y"], 1.6) for e in AV["trees"]] + [(e["x"], e["y"], 1.0) for e in AV["poles"]]
    obst += [(e["x"], e["y"], 5.0) for e in AV["stops"]] + [(x, y, 1.8) for x, y in AV.get("legs", [])]
    out = {}
    for o in AV["offices"]:
        for k in sorted(range(-24, 25), key=abs):
            s = o["s"] + 0.5 * k
            x, y = fl.xy(s, o["side"] * (c - 1.3))
            if all(math.dist((x, y), (ox, oy)) > r for ox, oy, r in obst):
                break
        dx, dz = o["ex"] - x, -(o["ey"] - y)  # three.js: z = -north
        dist = math.hypot(dx, dz)
        out[o["id"]] = {"x": round(x, 2), "y": round(y, 2), "yaw": round(math.atan2(-dx, -dz), 4),
                        "pitch": round(min(0.38, math.atan2(9.0 - 1.7, dist)), 4), "s": round(s, 1),
                        "t": round(o["side"] * (c - 1.3), 2)}
    return out


def avenue_colliders(world):
    """Walk colliders for the viewer (export_colliders.py merges them): metres, world x/y (north)."""
    info, fl, c, fw = AV["info"], AV["fl"], AV["c"], AV["fw"]
    frontages = []
    for p in AV["frontage"]:
        if p["id"] not in world.frontage_ids:
            continue
        sb = min(FRONTAGE_SETBACK.get(p.get("style"), 2.4), p["d"] - 1.0)
        poly = oriented_rect(p["cx"], p["cy"], p["rot"], p["w"], p["d"] - sb)
        t = math.radians(p["rot"])  # shift back by sb / 2 along local +y (away from the road)
        poly = affinity.translate(poly, -math.sin(t) * sb / 2, math.cos(t) * sb / 2)
        frontages.append([round(p.get("height", 10.0), 2), [[round(x, 2), round(y, 2)] for x, y in list(poly.exterior.coords)[:-1]]])
    shelters = []
    for e in AV["stops"]:
        s, side = av_s(e["x"], e["y"]), (1 if av_st(e["x"], e["y"])[1] > 0 else -1)
        t0 = side * (c + fw * 0.55)
        ring = [fl.xy(s + a, t0 + b) for a, b in ((-SHELTER_HALF[0], -SHELTER_HALF[1]), (SHELTER_HALF[0], -SHELTER_HALF[1]),
                                                  (SHELTER_HALF[0], SHELTER_HALF[1]), (-SHELTER_HALF[0], SHELTER_HALF[1]))]
        shelters.append([2.8, [[round(x, 2), round(y, 2)] for x, y in ring]])
    medians = [[round(AV["levels"]["median"], 2), [[round(x, 2), round(y, 2)] for x, y in ring]]
               for ring in info["footprints"]["median"]]
    pillars = [[round(x, 2), round(y, 2), 1.0] for x, y in world.pillars]
    pillars += [[x, y, 0.7] for x, y in world.station_legs]
    return {
        "frontage_ids": sorted(world.frontage_ids),
        "frontages": frontages,  # [height, ring]
        "shelters": shelters,  # [height, ring]
        "medians": medians,  # [height, ring]: blocks walking (0.3 m kerb)
        "trunks": [[round(e["x"], 2), round(e["y"], 2), TRUNK_R] for e in AV["trees"]],
        "poles": [[round(e["x"], 2), round(e["y"], 2), POLE_R] for e in AV["poles"]],
        "pillars": pillars,  # metro line pillars + station legs as built (legs over the carriageway dropped)
        "stairs": [[6.5, [[r[i], r[i + 1]] for i in range(0, len(r), 2)]] for r in world.station_stairs],
        "spawns": AV["spawns"],
    }


# ============================================================ buildings ===
def inset_ring(ring, d):
    n = len(ring)
    out = []
    for i in range(n):
        p0, p1, p2 = ring[i - 1], ring[i], ring[(i + 1) % n]
        e1 = (p1[0] - p0[0], p1[1] - p0[1])
        e2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*e1) or 1, math.hypot(*e2) or 1
        n1 = (-e1[1] / l1, e1[0] / l1)
        n2 = (-e2[1] / l2, e2[0] / l2)
        dot = n1[0] * n2[0] + n1[1] * n2[1]
        k = d / max(1 + dot, 0.35)
        out.append((p1[0] + (n1[0] + n2[0]) * k, p1[1] + (n1[1] + n2[1]) * k))
    return out


def ring_area(ring):
    return sum(ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1] for i in range(len(ring))) / 2


def facade_band(mat, a, b, z0, z1, u0, bays, tile_h):
    u1 = u0 + bays / FACADE_TILE_BAYS
    ACC.face(mat, [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)],
             uvs=[(u0, z0 / tile_h), (u1, z0 / tile_h), (u1, z1 / tile_h), (u0, z1 / tile_h)])


def pitched_roof(poly, z, wall_mat, hip, tile_mat="terracotta"):
    """Tiled roof over the footprint's bounding rectangle: hipped or gabled, 0.45 m eaves."""
    mrr = poly.minimum_rotated_rectangle.buffer(0.45, join_style="mitre")
    c = list(orient(mrr, 1.0).exterior.coords)[:4]
    if math.dist(c[0], c[1]) < math.dist(c[1], c[2]):
        c = c[1:] + c[:1]
    p0, p1, p2, p3 = c  # p0-p1 and p2-p3 are the long sides
    short = math.dist(p1, p2)
    long_ = math.dist(p0, p1)
    rise = max(1.2, min(3.0, 0.42 * short))
    m03 = ((p3[0] + p0[0]) / 2, (p3[1] + p0[1]) / 2)
    m12 = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
    if hip:
        k = min(0.45, (short / 2) / max(long_, 1e-3))  # ridge inset = half the short side
        r0 = (m03[0] + (m12[0] - m03[0]) * k, m03[1] + (m12[1] - m03[1]) * k, z + rise)
        r1 = (m12[0] + (m03[0] - m12[0]) * k, m12[1] + (m03[1] - m12[1]) * k, z + rise)
    else:
        r0, r1 = (*m03, z + rise), (*m12, z + rise)
    P = [(p[0], p[1], z) for p in (p0, p1, p2, p3)]
    ACC.face(tile_mat, [P[0], P[1], r1, r0])
    ACC.face(tile_mat, [P[2], P[3], r0, r1])
    if hip:
        ACC.face(tile_mat, [P[1], P[2], r1])
        ACC.face(tile_mat, [P[3], P[0], r0])
    else:
        ACC.face(wall_mat, [P[1], P[2], r1], uvs=[(0, 0), (0.25, 0), (0.125, 0.3)])
        ACC.face(wall_mat, [P[3], P[0], r0], uvs=[(0, 0), (0.25, 0), (0.125, 0.3)])
    # eave soffit so the overhang doesn't show a see-through gap from below
    ACC.face(tile_mat, [P[3], P[2], P[1], P[0]])


def build_building(b, world, stats):
    brng = random.Random(b["id"])
    try:
        poly = orient(Polygon(b["ring"]).simplify(0.15), 1.0)
    except (ValueError, TypeError):
        return
    if poly.geom_type != "Polygon" or not poly.is_valid or poly.area < 6:
        return
    ring = list(poly.exterior.coords)[:-1]
    n = len(ring)
    levels = int(round(max(1, min(b["levels"], 30))))
    btype = b.get("type") or "yes"
    if btype in ("roof", "carport", "shed", "garage", "garages", "hut", "kiosk"):
        levels = 1
    H = levels * FLOOR_H
    names, tints, weights = zip(*PALETTE)
    tone = brng.choices(names, weights=weights)[0]
    style = brng.choices(FACADE_STYLES, weights=(5, 3, 2))[0]
    mat = f"facade_{tone}_{style}"
    plain = f"plain_{tone}"
    roof_mat = brng.choices([r[0] for r in ROOFS], weights=[r[1] for r in ROOFS])[0]
    mrr = poly.minimum_rotated_rectangle
    rectangular = poly.area / max(mrr.area, 1e-3) > 0.86
    gable = poly.area < 300 and levels <= 3 and rectangular and brng.random() < GABLE_RATE
    shop = b.get("main_road") and levels >= 2 and btype not in ("house", "apartments", "residential")
    shop = shop or (b.get("main_road") and brng.random() < 0.6)
    inner = inset_ring(ring, 0.22) if not gable else None
    parapet = inner is not None and ring_area(inner) > 0.35 * poly.area and Polygon(inner).is_valid
    top = H + (PARAPET_H if parapet else 0.0)
    u_off = brng.randrange(4) / FACADE_TILE_BAYS

    for i in range(n):
        a, c = ring[i], ring[(i + 1) % n]
        L = math.dist(a, c)
        if L < 0.05:
            continue
        bays = max(1, round(L / BAY_W))
        if shop:
            facade_band("facade_shop", a, c, 0.0, FLOOR_H, u_off, bays, FLOOR_H)
            facade_band(mat, a, c, FLOOR_H, top, u_off, bays, FACADE_TILE_H)
        else:
            facade_band(mat, a, c, 0.0, top, u_off, bays, FACADE_TILE_H)

    if gable:
        ACC.face(roof_mat, [(p[0], p[1], H) for p in ring])
        tile_mat = brng.choices([t[0] for t in PITCHED], weights=[t[1] for t in PITCHED])[0]
        pitched_roof(poly, H, plain, hip=brng.random() < 0.6, tile_mat=tile_mat)
        stats["gable"] += 1
    elif parapet:
        for i in range(n):
            a, c = ring[i], ring[(i + 1) % n]
            ia, ic = inner[i], inner[(i + 1) % n]
            ACC.face(roof_mat, [(a[0], a[1], top), (c[0], c[1], top), (ic[0], ic[1], top), (ia[0], ia[1], top)])
            ACC.face(roof_mat, [(ic[0], ic[1], H), (ia[0], ia[1], H), (ia[0], ia[1], top), (ic[0], ic[1], top)])
        ACC.face(roof_mat, [(p[0], p[1], H) for p in inner])
    else:
        ACC.face(roof_mat, [(p[0], p[1], H) for p in ring])

    # facing edge (towards the nearest road): chajjas and balconies
    d, road = world.nearest_road(poly.centroid, max_distance=60)
    if road is not None:
        best, fi = float("inf"), 0
        for i in range(n):
            a, c = ring[i], ring[(i + 1) % n]
            dd = road["line"].distance(Point((a[0] + c[0]) / 2, (a[1] + c[1]) / 2))
            if dd < best and math.dist(a, c) > 3.0:
                best, fi = dd, i
        a, c = ring[fi], ring[(fi + 1) % n]
        L = math.dist(a, c)
        if L > 3.0:
            ex, ey = (c[0] - a[0]) / L, (c[1] - a[1]) / L
            ox, oy = ey, -ex  # outward
            ang = math.atan2(ey, ex)
            mx, my = (a[0] + c[0]) / 2, (a[1] + c[1]) / 2
            balcony = levels >= 2 and brng.random() < 0.45
            for f in range(levels):
                z = f * FLOOR_H
                start = 1 if shop else 0
                if f >= start:
                    acc_box("concrete", mx + ox * 0.22, my + oy * 0.22, ang, L - 0.3, 0.45, z + 2.4, z + 2.5, bottom=False,
                            back=False)
                if balcony and f >= 1:
                    bw = min(L * 0.55, 6.0)
                    acc_box("concrete", mx + ox * 0.55, my + oy * 0.55, ang, bw, 1.1, z - 0.15, z + 0.02, back=False)
                    acc_box(plain, mx + ox * 1.05, my + oy * 1.05, ang, bw, 0.1, z + 0.02, z + 0.95, top_mat="concrete", bottom=False)

    if gable or levels < 1:
        return
    # rooftop: stair headroom, Sintex tanks, solar, laundry, potted plants
    roof = Polygon(inner if parapet else ring)
    if not roof.is_valid or roof.area < 10:
        return
    axis = math.atan2(mrr.exterior.coords[1][1] - mrr.exterior.coords[0][1],
                      mrr.exterior.coords[1][0] - mrr.exterior.coords[0][0])
    ca, sa = math.cos(axis), math.sin(axis)
    spots = roof.buffer(-1.7)
    head = None
    if roof.area > 35 and brng.random() < 0.75 and not spots.is_empty:
        cand = [p for g in get_parts(spots) if g.geom_type == "Polygon" for p in g.exterior.coords]
        if cand:
            head = brng.choice(cand)
            hw, hd, hh = 2.8, 3.2, 2.5
            hr = [(head[0] + ca * u - sa * v, head[1] + sa * u + ca * v)
                  for u, v in ((-hw / 2, -hd / 2), (hw / 2, -hd / 2), (hw / 2, hd / 2), (-hw / 2, hd / 2))]
            for i in range(4):
                a, c = hr[i], hr[(i + 1) % 4]
                ACC.face(plain, [(a[0], a[1], H), (c[0], c[1], H), (c[0], c[1], H + hh), (a[0], a[1], H + hh)])
            acc_box("concrete", head[0], head[1], axis, hw + 0.3, hd + 0.3, H + hh, H + hh + 0.15)
            dx, dy = head[0] - sa * (hd / 2 + 0.02), head[1] + ca * (hd / 2 + 0.02)  # door on one side
            acc_box("dist_door", dx, dy, axis, 0.9, 0.06, H, H + 2.1, bottom=False)
            stats["headroom"] += 1
    tank_spots = roof.buffer(-0.9)
    if brng.random() < 0.95 and not tank_spots.is_empty:
        n_tanks = 1 + (roof.area > 110 and brng.random() < 0.45)
        if head is not None and brng.random() < 0.55:
            put("sintex", head[0] + ca * 0.5, head[1] + sa * 0.5, brng.uniform(0, 360), H + 2.65)
            if n_tanks > 1:
                put("sintex", head[0] - ca * 0.8, head[1] - sa * 0.8, brng.uniform(0, 360), H + 2.65)
        else:
            cand = [p for g in get_parts(tank_spots) if g.geom_type == "Polygon" for p in g.exterior.coords[:-1]]
            cand = [p for p in cand if head is None or math.dist(p, head) > 2.6]
            for p in brng.sample(cand, min(len(cand), n_tanks)):
                put("sintex" if brng.random() < 0.92 else "old_tank", p[0], p[1], brng.uniform(0, 360), H)
        stats["tanks"] += 1
    free = roof.buffer(-1.6)
    if head is not None:
        free = free.difference(Point(head).buffer(3.2))
    if free.is_empty:
        return
    c = free.representative_point() if not free.contains(roof.centroid) else roof.centroid
    roll = brng.random()
    if roll < 0.32:
        n = 2 if roof.area < 90 else brng.choice((3, 4))
        put(f"solar_{n}", c.x, c.y, math.degrees(axis) + brng.choice((0, 180)), H)
        stats["solar"] += 1
    elif roll < 0.47:
        put("laundry", c.x, c.y, math.degrees(axis) + brng.choice((0, 90)), H)
    if brng.random() < 0.14:  # potted plants / terrace garden along the parapet
        cand = [p for g in get_parts(roof.buffer(-0.7)) if g.geom_type == "Polygon" for p in g.exterior.coords[:-1]]
        for p in brng.sample(cand, min(len(cand), 3)):
            if head is None or math.dist(p, head) > 2.5:
                put(f"tree_shrub_{brng.randrange(3)}", p[0], p[1], brng.uniform(0, 360), H, scale=0.11)


def build_buildings(world):
    t0 = time.time()
    stats = defaultdict(int)
    with kit.layer("district"):
        for b in world.buildings:
            if b["id"] in world.removed or b["id"] in world.frontage_ids:
                continue
            build_building(b, world, stats)
            stats["built"] += 1
    log(f"buildings {dict(stats)} in {time.time() - t0:.1f}s")


def pick_half_built(world):
    """A few generic plots become construction sites."""
    cands = [b for b in world.buildings if b.get("type") == "construction" and b["id"] not in world.removed]
    local = random.Random(77)
    others = [b for b in world.buildings if 90 < b["area"] < 320 and not b.get("tagged_levels") and b["id"] not in world.removed
              and b.get("type") != "commercial_frontage"]
    local.shuffle(others)
    chosen = (cands + others)[:max(1, min(8, len(world.buildings) // 250))]
    con = module("props.construction")
    with kit.layer("props"):
        for b in chosen:
            poly = Polygon(b["ring"])
            mrr = orient(poly.minimum_rotated_rectangle, 1.0)
            c = list(mrr.exterior.coords)
            w, d = math.dist(c[0], c[1]), math.dist(c[1], c[2])
            rot = math.degrees(math.atan2(c[1][1] - c[0][1], c[1][0] - c[0][0]))
            floors = local.randint(2, 4)
            with kit.at(mrr.centroid.x, mrr.centroid.y, rot):
                done = False
                if con is not None and hasattr(con, "half_built"):
                    try:
                        con.half_built(kit, w=w, d=d, floors=floors, progress=local.uniform(0.3, 0.8))
                        done = True
                    except Exception:
                        log(f"half_built failed:\n{traceback.format_exc()}")
                if not done:
                    sb_half_built(kit, w=w, d=d, floors=floors)
            world.removed.add(b["id"])
    log(f"half-built plots {len(chosen)}")


# ================================================================ parks ===
def build_parks(world):
    polys = []
    for p in world.parks:
        poly = orient(Polygon(p["ring"]).buffer(0), 1.0)
        if poly.geom_type == "Polygon" and poly.area > 60:
            polys.append((p, poly))
    polys.sort(key=lambda t: -t[1].area)
    with kit.layer("district"):
        for i, (p, poly) in enumerate(polys):
            children = [q for _, q in polys[i + 1:] if q.intersection(poly).area > 0.6 * q.area]
            parent = next((q for _, q in polys[:i] if poly.intersection(q).area > 0.6 * poly.area), None)
            d, road = world.nearest_road(poly.centroid, max_distance=200)
            gate_toward = None
            if road is not None:
                q = road["line"].interpolate(road["line"].project(poly.centroid))
                gate_toward = (q.x, q.y)
            ring = list(poly.exterior.coords)[:-1]
            try:
                park_mod.build(kit, ring=ring, name=p.get("name"), kind=p["kind"], gate_toward=gate_toward,
                               walled=parent is None, tree=lambda x, y, h, kind="tree": tree(x, y, h, kind, z=PARK_Z),
                               seed=p["id"], exclude=unary_union(children) if children else None)
            except Exception:
                log(f"park {p['id']} failed:\n{traceback.format_exc()}")
    log(f"parks {len(polys)}")


# ================================================================ metro ===
def train_car(k, lead=False):
    """20 m Namma Metro car centred at the origin, length along local x."""
    L, W, H = 20.0, 2.88, 3.6
    k.box("steel", -L / 2, -W / 2, 0.5, L / 2, W / 2, H)
    k.box("purple", -L / 2, -W / 2 - 0.02, 1.0, L / 2, W / 2 + 0.02, 1.35)
    k.box("purple", -L / 2, -W / 2 - 0.02, 3.2, L / 2, W / 2 + 0.02, 3.35)
    k.box("glass", -L / 2 + 0.6, -W / 2 - 0.03, 1.6, L / 2 - 0.6, W / 2 + 0.03, 2.6)
    for i in range(4):
        x = -L / 2 + 2.5 + i * 5.0
        k.box("aluminium", x, -W / 2 - 0.04, 0.6, x + 1.3, W / 2 + 0.04, 3.0)
    k.box("rubber", -L / 2 + 1.0, -W / 2 + 0.2, 0.0, L / 2 - 1.0, W / 2 - 0.2, 0.55)
    if lead:
        k.box("glass", L / 2, -W / 2 + 0.2, 1.7, L / 2 + 0.05, W / 2 - 0.2, 2.9)
        k.box("purple", L / 2, -W / 2, 0.6, L / 2 + 0.06, W / 2, 1.4)


def station(k, length=130.0, legs=None, stairs=None):
    """Elevated station: concourse below, side platforms, purple/white roof. Local x along track.

    Legs that would stand in 100 Feet Road's carriageway are left out (the deck spans the road);
    the rest are appended to `legs` as world (x, y) for the walk colliders."""
    hl = length / 2
    for x in np.arange(-hl + 5, hl, 15.0):
        for y in (-9.0, 9.0):
            wx, wy = (k.xf() @ Vector((x, y, 0.0)))[:2]
            if on_carriageway(wx, wy, 1.0):
                continue
            k.cyl("viaduct", x, y, 0, 0.7, 19.0, segs=12)
            if legs is not None:
                legs.append((round(wx, 2), round(wy, 2)))
    cl = min(48.0, hl - 10.0)  # concourse half-length scales with the station
    k.box("concrete", -cl, -11.5, 5.6, cl, 11.5, 6.2)  # concourse slab
    k.box("glass", -cl + 2, -11.0, 6.2, cl - 2, 11.0, 9.4)
    k.box("paint_white", -cl, -11.6, 9.4, cl, 11.6, 10.2)
    k.box("purple", -cl, -11.7, 9.5, cl, 11.7, 9.8)
    for side in (-1, 1):
        y0, y1 = sorted((side * 3.9, side * 8.8))
        k.box("concrete", -hl, y0, 12.6, hl, y1, 13.6)
        k.box("marking_yellow", -hl, (y0 if side > 0 else y1 - 0.3), 13.6, hl, (y0 + 0.3 if side > 0 else y1), 13.62)
        yo = side * 9.6
        k.box("paint_white", -hl, min(yo, yo + side * 0.3), 13.6, hl, max(yo, yo + side * 0.3), 15.2)
        k.box("purple", -hl, min(yo, yo + side * 0.35), 15.2, hl, max(yo, yo + side * 0.35), 15.8)
        k.box("glass", -hl, min(yo, yo + side * 0.2), 15.8, hl, max(yo, yo + side * 0.2), 18.6)
    # shallow barrel roof from tilted panels, purple fascia
    segs = 6
    for i in range(segs):
        a0, a1 = -1 + 2 * i / segs, -1 + 2 * (i + 1) / segs
        y0, y1 = a0 * 12.0, a1 * 12.0
        z0, z1 = 19.0 + 1.6 * (1 - a0 * a0), 19.0 + 1.6 * (1 - a1 * a1)
        mid = Vector((0, (y0 + y1) / 2, (z0 + z1) / 2))
        tilt = math.atan2(z1 - z0, y1 - y0)
        k.obox("roof_white", Matrix.Translation(mid) @ Matrix.Rotation(tilt, 4, "X"), length + 4, math.hypot(y1 - y0, z1 - z0) + 0.05, 0.25)
    for side in (-1, 1):
        k.box("purple", -hl - 2, side * 12.0 - 0.3, 18.4, hl + 2, side * 12.0 + 0.3, 19.3)
    # stair/escalator blocks down to the street at both ends
    for x in (-52.0, 52.0):
        for side in (-1, 1):
            ring = [tuple((k.xf() @ Vector((x + u, side * 14.0 + v, 0.0)))[:2])
                    for u, v in ((-7.7, -1.4), (7.7, -1.4), (7.7, 1.4), (-7.7, 1.4))]
            if any(on_avenue(px, py, 0.5) for px, py in ring):
                continue  # would land across 100 Feet Road
            if stairs is not None:
                stairs.append([round(v, 2) for q in ring for v in q])
            m = Matrix.Translation((x, side * 14.0, 3.1)) @ Matrix.Rotation(math.atan2(6.2, 14.0), 4, "Y")
            k.obox("concrete", m, 15.3, 2.4, 0.4)
            k.box("roof_white", x - 7.5, side * 14.0 - 1.4, 6.2, x + 7.5, side * 14.0 + 1.4, 6.5)


def build_metro(world):
    lines = [LineString(p) for p in DATA["metro"]["lines"] if in_crop(p)]
    stations = [s for s in DATA["metro"]["stations"] if in_crop([s["xy"]])]
    world.metro_zone = unary_union([ln.buffer(4.5) for ln in lines]) if lines else Polygon()
    pillars = []
    with kit.layer("district"):
        for ln in lines:
            deck = ln.buffer(3.8, cap_style="flat", join_style="mitre")
            girder = ln.buffer(2.2, cap_style="flat", join_style="mitre")
            flat_fill("viaduct", deck, DECK_Z1)
            flat_fill("viaduct", deck.difference(girder), DECK_Z0)
            flat_fill("viaduct", girder, DECK_Z0 - 1.4)
            prism_sides("viaduct", deck, DECK_Z0, DECK_Z1)
            prism_sides("viaduct", girder, DECK_Z0 - 1.4, DECK_Z0)
            prism_sides("purple", ln.buffer(3.84, cap_style="flat", join_style="mitre"), DECK_Z0 + 0.55, DECK_Z0 + 1.05)
            for off in (-3.65, 3.4):
                edge = ln.offset_curve(off, join_style="mitre")
                for part in get_parts(edge):
                    kit.band("viaduct", list(part.coords), 0.25, DECK_Z1, DECK_Z1 + 1.1)
            for off in (-2.67, -1.23, 1.23, 2.67):
                for part in get_parts(ln.offset_curve(off, join_style="mitre")):
                    kit.band("steel", list(part.coords), 0.08, DECK_Z1 + 0.15, DECK_Z1 + 0.33)
            for off in (-1.95, 1.95):
                bed = ln.offset_curve(off, join_style="mitre").buffer(1.3, cap_style="flat")
                flat_fill("concrete", bed, DECK_Z1 + 0.15)
                prism_sides("concrete", bed, DECK_Z1, DECK_Z1 + 0.15)
            s = PILLAR_STEP / 2
            while s < ln.length:
                p = ln.interpolate(s)
                if all(math.dist((p.x, p.y), st["xy"]) > 75 for st in stations) and not on_carriageway(p.x, p.y, 1.2):
                    q = ln.interpolate(min(ln.length, s + 1))
                    r = ln.interpolate(max(0, s - 1))
                    heading = math.degrees(math.atan2(q.y - r.y, q.x - r.x))
                    with kit.at(p.x, p.y, heading):
                        kit.cyl("viaduct", 0, 0, 0, 1.0, DECK_Z0 - 2.9, segs=16)
                        kit.box("viaduct", -1.1, -3.4, DECK_Z0 - 1.9, 1.1, 3.4, DECK_Z0 - 1.4)
                        kit.box("viaduct", -1.0, -2.2, DECK_Z0 - 2.9, 1.0, 2.2, DECK_Z0 - 1.9)
                    pillars.append((p.x, p.y))
                s += PILLAR_STEP
        for st in stations:
            with kit.at(st["xy"][0], st["xy"][1], st["heading"]):
                station(kit, st.get("plate_length", 130.0), legs=world.station_legs, stairs=world.station_stairs)
        # two three-car trains, one at Indiranagar station
        if lines:
            longest = max(lines, key=lambda g: g.length)
            spots = [0.35, 0.8]
            if stations:
                s0 = longest.project(Point(stations[0]["xy"]))
                spots[0] = s0 / longest.length
            for t, (off, sgn) in zip(spots, ((1.95, 1), (-1.95, -1))):
                base = t * longest.length
                for car in range(3):
                    s = base + sgn * (car - 1) * 20.6
                    if not 1 < s < longest.length - 1:
                        continue
                    p = longest.interpolate(s)
                    q = longest.interpolate(min(longest.length, s + 1))
                    r = longest.interpolate(max(0, s - 1))
                    heading = math.degrees(math.atan2(q.y - r.y, q.x - r.x)) + (0 if sgn > 0 else 180)
                    nx, ny = -(q.y - r.y), q.x - r.x
                    n = math.hypot(nx, ny) or 1
                    with kit.at(p.x + nx / n * off, p.y + ny / n * off, heading, z=DECK_Z1 + 0.35):
                        train_car(kit, lead=car == 2)
    world.pillars = pillars
    log(f"metro lines {len(lines)} pillars {len(pillars)} stations {len(stations)}")


# ====================================================== temples/landmarks ===
def oriented_rect(cx, cy, rot, w, d, pad=0.0):
    t = math.radians(rot)
    ca, sa = math.cos(t), math.sin(t)
    hw, hd = w / 2 + pad, d / 2 + pad
    return Polygon([(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))])


def building_index(world):
    polys = [Polygon(b["ring"]) for b in world.buildings]
    return STRtree(polys), polys


def remove_under(world, tree_idx, polys, footprint):
    for i in tree_idx.query(footprint, predicate="intersects"):
        b = world.buildings[i]
        # clear anything substantially on the plot so landmarks aren't boxed in by overlapping neighbours
        if footprint.contains(polys[i].centroid) or polys[i].intersection(footprint).area > 0.2 * polys[i].area:
            world.removed.add(b["id"])


def view_direction(rot_deg, skew=-0.35):
    """Viewing direction (three.js x, z) from a landmark whose front faces local −y towards its camera:
    front-left 3/4 by default; skew 0 looks square on (100 Feet Road offices: the camera stands on
    the road in front, so Explore mode spawns on the footpath / median facing the storefront)."""
    r = math.radians(rot_deg)
    dx, dy = skew, -1.0  # local: towards the viewer, slightly left, like the reference images
    wx, wy = dx * math.cos(r) - dy * math.sin(r), dx * math.sin(r) + dy * math.cos(r)
    n = math.hypot(wx, wy)
    return [round(wx / n, 4), round(-wy / n, 4)]


def place_landmarks(world, bidx):
    tree_idx, polys = bidx
    out = []
    for lm in DATA["landmarks"]:
        if not in_crop([lm["xy"]]):
            continue
        mod = module(f"landmarks.{lm['id']}")
        fp = getattr(mod, "FOOTPRINT", None) if mod else None
        fp = tuple(fp) if fp else tuple(lm.get("plot") or (16.0, 16.0))
        scale = float(lm.get("scale", LANDMARK_SCALE))
        fp = (fp[0] * scale, fp[1] * scale)  # world-space plot from here on
        x, y = lm["xy"]
        for bid in lm["remove_buildings"]:
            world.removed.add(bid)
        remove_under(world, tree_idx, polys, oriented_rect(x, y, lm["rot"], fp[0], fp[1], pad=2.5))
        r = math.radians(lm["rot"])
        fx, fy = math.sin(r), -math.cos(r)  # local −y (the street front) in world
        front_depth = 16.0 + 2.0 * scale
        front = oriented_rect(x + fx * (fp[1] / 2 + front_depth / 2), y + fy * (fp[1] / 2 + front_depth / 2),
                              lm["rot"], fp[0] + 6.0, front_depth)
        zone = oriented_rect(x, y, lm["rot"], fp[0], fp[1], pad=3.0).union(front)
        shapely.prepare(zone)
        LANDMARK_CLEAR.append(zone)
        layer_name = f"landmark-{lm['id']}"
        with kit.layer(layer_name), kit.at(x, y, lm["rot"], scale=scale):
            ok = False
            if mod is not None and hasattr(mod, "build"):
                try:
                    mod.build(kit)
                    ok = True
                except Exception:
                    log(f"landmark {lm['id']} failed:\n{traceback.format_exc()}")
            if not ok:
                kit.box("standin_magenta", -fp[0] / scale / 2, -fp[1] / scale / 2, 0, fp[0] / scale / 2, fp[1] / scale / 2, 14.0)
        name, tagline = LANDMARK_INFO.get(lm["id"], (lm["id"].title(), ""))
        out.append({"id": lm["id"], "name": getattr(mod, "NAME", name) if mod else name,
                    "tagline": getattr(mod, "TAGLINE", tagline) if mod else tagline,
                    "x": x, "y": y, "rot": lm["rot"], "footprint": list(fp), "scale": scale, "standin": not ok,
                    "hotspot": lm["id"] in HOTSPOTS,
                    "on_avenue": lm.get("road") == (DATA.get("avenue") or {}).get("name")})
        log(f"landmark {lm['id']} at ({x:.0f},{y:.0f}) rot {lm['rot']} fp {fp} {'module' if ok else 'STAND-IN'}")
    return out


def temple_source(mod, variant):
    key = f"temple.{variant}"
    if key in SOURCES:
        return key

    def run(k):
        if mod is not None and hasattr(mod, "build"):
            try:
                mod.build(k, variant=variant)
                return
            except TypeError:
                try:
                    mod.build(k)
                    return
                except Exception:
                    log(f"temple failed:\n{traceback.format_exc()}")
            except Exception:
                log(f"temple failed:\n{traceback.format_exc()}")
        sb_temple(k, variant=variant)

    SOURCES[key] = run
    return key


def place_temples(world, bidx):
    tree_idx, polys = bidx
    mod = module("props.temple")
    placed = 0
    with kit.layer("props"):
        for t in DATA["temples"]:
            if not in_crop([t["xy"]]):
                continue
            x, y = t["xy"]
            rot = t.get("rot", 0.0)
            variant = "small"
            if "ring" in t:
                ring_poly = Polygon(t["ring"])
                variant = "large" if t.get("area", 0) > 60 else "small"
                if t.get("is_building"):
                    world.removed.add(t["id"])
                remove_under(world, tree_idx, polys, ring_poly)
            elif t.get("inside_building"):
                if t.get("host_area", 1e9) > 140:
                    continue
                world.removed.add(t["inside_building"])
            else:
                fp = getattr(mod, "FOOTPRINT", (3.0, 3.0)) if mod else (3.0, 3.0)
                foot = oriented_rect(x, y, rot, fp[0], fp[1])
                if len(tree_idx.query(foot, predicate="intersects")) or contains_xy(world.asphalt_geom, x, y):
                    continue
            put(temple_source(mod, variant), x, y, rot)
            placed += 1
    log(f"temples placed {placed}")


# ========================================================== street life ===
def free_spot(world, bidx, x, y, r=0.8):
    tree_idx, _ = bidx
    return not len(tree_idx.query(Point(x, y).buffer(r), predicate="intersects"))


def build_street_life(world, bidx):
    t0 = time.time()
    sl = module("props.street_life")
    counts = defaultdict(int)
    avoid = world.metro_zone.buffer(1.0) if not world.metro_zone.is_empty else Polygon()
    shapely.prepare(avoid)
    jset = world.junctions
    jgrid = defaultdict(list)
    for j in jset:
        jgrid[(int(j[0] // 30), int(j[1] // 30))].append(j)

    def near_j(x, y, r):
        gx, gy = int(x // 30), int(y // 30)
        return any((j[0] - x) ** 2 + (j[1] - y) ** 2 < r * r for i in (-1, 0, 1) for k in (-1, 0, 1)
                   for j in jgrid.get((gx + i, gy + k), ()))

    with kit.layer("props"):
        # ---- vehicles along lanes (left-hand traffic)
        for r in world.asphalt:
            cls = r["cls"]
            if r.get("avenue"):
                continue  # traffic, parking and potholes on 100 Feet Road come from avenue_dressing / avenue
            if cls in ("primary", "trunk"):
                step = 16
            elif cls == "secondary":
                step = 22
            elif cls in ("tertiary", "tertiary_link", "primary_link", "secondary_link"):
                step = 35
            else:
                step = None
            if step:
                for x, y, dx, dy in walk(r["line"], step, offset=rng.uniform(2, step), jitter=0.5):
                    if near_j(x, y, 9.0):
                        continue
                    side = 1 if r["oneway"] else rng.choice((-1, 1))
                    lat_min = max(1.4, (r.get("median_w") or 0.0) / 2 + 1.3)
                    lat = rng.uniform(lat_min, max(lat_min + 0.1, r["w"] / 2 - 1.2))
                    if r["oneway"]:
                        lat = rng.uniform(-r["w"] / 2 + 1.3, r["w"] / 2 - 1.3)
                    nx, ny = -dy, dx
                    px, py = x + nx * lat * side, y + ny * lat * side
                    if contains_xy(avoid, px, py) or not contains_xy(world.asphalt_geom, px, py):
                        continue
                    hx, hy = (dx, dy) if side > 0 or r["oneway"] else (-dx, -dy)
                    kinds = ["auto_rickshaw", "scooter", "car", "bike"] + (["bmtc_bus"] if cls in BIG else [])
                    weights = [30, 30, 24, 8] + ([8] if cls in BIG else [])
                    kind = rng.choices(kinds, weights=weights)[0]
                    variant = rng.choice(("white", "silver", "red", "blue", "black", "white")) if kind == "car" else None
                    if not STATIC_LANE_VEHICLES:
                        continue
                    put(street_source(kind, variant), px, py, facing(hx, hy), ROAD_Z)
                    counts[kind] += 1
            elif cls in SIDE_STREETS and r["w"] >= 4.5:
                # parked two-wheelers / cars at the kerb, potholes
                for x, y, dx, dy in walk(r["line"], 30, offset=rng.uniform(3, 30), jitter=0.6):
                    side = rng.choice((-1, 1))
                    px, py = x - dy * (r["w"] / 2 - 0.7) * side, y + dx * (r["w"] / 2 - 0.7) * side
                    if rng.random() < 0.45 and contains_xy(world.asphalt_geom, px, py):
                        kind = rng.choices(["scooter", "car", "auto_rickshaw", "bike"], weights=[45, 25, 20, 10])[0]
                        variant = rng.choice(("white", "silver", "red", "blue")) if kind == "car" else None
                        put(street_source(kind, variant), px, py, facing(dx, dy) + rng.uniform(-8, 8), ROAD_Z)
                        counts[kind] += 1
            if cls in SIDE_STREETS or cls in ("tertiary",):
                rate = 0.5 if cls in SIDE_STREETS else 0.2
                for x, y, dx, dy in walk(r["line"], 40, offset=rng.uniform(5, 40), jitter=0.7):
                    if rng.random() > rate:
                        continue
                    o = rng.uniform(-r["w"] / 2 + 0.8, r["w"] / 2 - 0.8)
                    px, py = x - dy * o, y + dx * o
                    if contains_xy(world.asphalt_geom, px, py):
                        put(street_source("pothole", rng.choice("sml")), px, py, rng.uniform(0, 360), ROAD_Z)
                        counts["pothole"] += 1

        # ---- vendors: junctions of big roads, bus stops, 100 Feet Rd and 12th Main
        spots = []
        for j in jset:
            p = Point(j)
            if sum(r["line"].distance(p) < 1 for r in world.big) >= 2:
                spots.append(j)
        spots += [tuple(b["xy"]) for b in DATA["hints"]["bus_stops"] if in_crop([b["xy"]])]
        for r in world.big:
            name = (r.get("name") or "").lower()
            if ("100 feet" in name and not r.get("avenue")) or "12th main" in name:
                spots += [(x, y) for x, y, _, _ in walk(r["line"], 55, offset=20)]
        taken = []
        for sx, sy in spots:
            if any(math.dist((sx, sy), t) < 25 for t in taken):
                continue
            d, road = world.nearest_road(Point(sx, sy), accept=lambda rr: rr["cls"] in FOOT_W, max_distance=40)
            if road is None:
                continue
            line = road["line"]
            s = line.project(Point(sx, sy)) + rng.uniform(-8, 8)
            s = max(0.5, min(line.length - 0.5, s))
            p = line.interpolate(s)
            q = line.interpolate(min(line.length, s + 0.5))
            rr = line.interpolate(max(0, s - 0.5))
            dx, dy = q.x - rr.x, q.y - rr.y
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n, dx / n
            first = rng.choice((-1, 1))
            for side in (first, -first):
                off = road["w"] / 2 + foot_w(road) * 0.55
                px, py = p.x + nx * off * side, p.y + ny * off * side
                if free_spot(world, bidx, px, py, 0.9) and contains_xy(world.footpath, px, py):
                    kind = rng.choice(("tea_stall", "coconut_cart", "dosa_stall", "flower_seller"))
                    put(street_source(kind), px, py, facing(-nx * side, -ny * side), FOOT_Z)
                    counts[kind] += 1
                    taken.append((sx, sy))
                    break

        # ---- trash: open drains, lake shores (lake_trash), plot corners
        for ww in world.waterways:
            if ww["tunnel"]:
                continue
            ln = LineString(ww["pts"])
            for x, y, dx, dy in walk(ln, 28, offset=5, jitter=0.4):
                if rng.random() < 0.5:
                    side = rng.choice((-1, 1))
                    px, py = x - dy * 2.8 * side, y + dx * 2.8 * side
                    if free_spot(world, bidx, px, py, 1.0) and not contains_xy(world.asphalt_geom, px, py):
                        put(street_source("trash_pile", rng.choice("sml")), px, py, rng.uniform(0, 360), 0.0)
                        counts["trash_pile"] += 1
        for lake in get_parts(world.lakes):
            if lake.geom_type != "Polygon":
                continue
            ring = orient(lake, 1.0).exterior
            for x, y, dx, dy in walk(ring, 6.0, offset=1.0, jitter=0.3):
                if rng.random() < 0.6:
                    put("reeds", x + dy * 0.6, y - dx * 0.6, rng.uniform(0, 360), LAKE_Z, scale=rng.uniform(0.8, 1.3))
            for x, y, dx, dy in walk(ring, 22.0, offset=4.0, jitter=0.3):
                if rng.random() > 0.45:
                    continue
                ox, oy = x - dy * 2.2, y + dx * 2.2  # on the shore, outside the water
                done = False
                if sl is not None and hasattr(sl, "lake_trash"):
                    try:
                        with kit.at(ox, oy, facing(dy, -dx)):
                            sl.lake_trash(kit, rng.uniform(6, 12))
                        done = True
                    except Exception:
                        log(f"lake_trash failed:\n{traceback.format_exc()}")
                if not done:
                    put(street_source("trash_pile", "l"), ox, oy, rng.uniform(0, 360), 0.0)
                counts["lake_trash"] += 1
            inner = lake.buffer(-1.5)
            minx, miny, maxx, maxy = lake.bounds
            target, tries = int(ring.length / 14), 0
            near_edge = inner.difference(lake.buffer(-9))
            while target > 0 and tries < 400:
                tries += 1
                x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
                if contains_xy(near_edge, x, y):
                    put("debris", x, y, rng.uniform(0, 360), LAKE_Z + 0.01, scale=rng.uniform(0.7, 1.5))
                    target -= 1
                    counts["debris"] += 1
            # water hyacinth: irregular green mats hugging the banks
            n_blobs = int(lake.area / 900) + 2
            blobs = []
            for _ in range(n_blobs):
                cx, cy = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
                spread = rng.uniform(3, 9)
                for _ in range(rng.randint(8, 18)):  # lumpy clump, not a disc
                    blobs.append(Point(cx + rng.gauss(0, spread * 0.6), cy + rng.gauss(0, spread * 0.6))
                                 .buffer(rng.uniform(0.8, 2.6), quad_segs=4))
            mats = unary_union(blobs).intersection(lake.buffer(-0.5).difference(lake.buffer(-14)))
            if not mats.is_empty:
                flat_fill("hyacinth", mats, LAKE_Z + 0.02, tiled=True)
                counts["hyacinth_m2"] = counts.get("hyacinth_m2", 0) + int(mats.area)
        corners = 0
        order = list(range(len(world.buildings)))
        rng.shuffle(order)
        for i in order:
            if corners >= 70:
                break
            b = world.buildings[i]
            if b["id"] in world.removed:
                continue
            p = b["ring"][rng.randrange(len(b["ring"]))]
            d, road = world.nearest_road(Point(p), max_distance=8)
            if road is None or d > road["w"] / 2 + 3.5 or d < road["w"] / 2 + 0.3:
                continue
            put(street_source("trash_pile", rng.choice("sm")), p[0], p[1], rng.uniform(0, 360), 0.0)
            corners += 1
        counts["corner_trash"] = corners

        # ---- trees: OSM trees, side-street trees, a handful of pink trees on avenues
        shapely.prepare(world.asphalt_geom)
        for x, y in DATA["hints"]["trees"]:
            if not in_crop([(x, y)]) or not free_spot(world, bidx, x, y, 0.4):
                continue
            if contains_xy(world.lakes, x, y) or contains_xy(world.park_union, x, y):
                continue
            tree(x, y, rng.uniform(9.0, 13.0), "tree", z=FOOT_Z if contains_xy(world.footpath, x, y) else 0.0)
            counts["osm_tree"] += 1
        for r in world.asphalt:
            if r["cls"] not in SIDE_STREETS and r["cls"] not in ("tertiary",):
                continue
            for x, y, dx, dy in walk(r["line"], 13, offset=rng.uniform(2, 13), jitter=0.5):
                if rng.random() > 0.55:
                    continue
                side = rng.choice((-1, 1))
                off = r["w"] / 2 + 0.9
                px, py = x - dy * off * side, y + dx * off * side
                if contains_xy(world.asphalt_geom, px, py) or contains_xy(world.lakes, px, py):
                    continue
                if not free_spot(world, bidx, px, py, 0.5) or contains_xy(avoid, px, py):
                    continue
                tree(px, py, rng.uniform(8.0, 12.0), "tree", z=SIDEWALK_Z)
                counts["street_tree"] += 1
        # yard / campus trees on open ground between plots
        g = world.ground
        minx, miny, maxx, maxy = g.bounds
        target, tries = min(9000, int(g.area / YARD_TREE_AREA)), 0
        shapely.prepare(g)
        while target > 0 and tries < target * 8:
            tries += 1
            x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
            if contains_xy(g, x, y) and free_spot(world, bidx, x, y, 1.6) and not contains_xy(avoid, x, y):
                tree(x, y, rng.uniform(7.0, 12.0), "tree")
                target -= 1
                counts["yard_tree"] += 1
                for _ in range(rng.choice((0, 0, 1, 2))):  # grow in groves, not a regular scatter
                    ang, dist = rng.uniform(0, math.tau), rng.uniform(4.0, 7.0)
                    qx, qy = x + math.cos(ang) * dist, y + math.sin(ang) * dist
                    if contains_xy(g, qx, qy) and free_spot(world, bidx, qx, qy, 1.4):
                        tree(qx, qy, rng.uniform(6.0, 11.0), "tree")
                        target -= 1
                        counts["yard_tree"] += 1
        # bougainvillea spilling over compound walls at house corners
        for b in world.buildings:
            if b["id"] in world.removed or rng.random() > BOUGAIN_RATE:
                continue
            ring = b["ring"]
            cx, cy = centroid_of(ring)
            p = ring[rng.randrange(len(ring))]
            dx, dy = p[0] - cx, p[1] - cy
            n = math.hypot(dx, dy) or 1.0
            px, py = p[0] + dx / n * 1.0, p[1] + dy / n * 1.0
            if contains_xy(world.asphalt_geom, px, py) or not free_spot(world, bidx, px, py, 0.4):
                continue
            tree(px, py, rng.uniform(3.2, 4.8), "bougain")
            counts["bougainvillea"] += 1
        avenue = [r for r in world.big if any(k in (r.get("name") or "").lower() for k in ("100 feet", "12th main", "chinmaya", "cmh", "80 feet"))]
        pinks = 0
        for r in avenue:
            for x, y, dx, dy in walk(r["line"], 90, offset=rng.uniform(10, 60)):
                if pinks >= 14:
                    break
                side = rng.choice((-1, 1))
                off = r["w"] / 2 + foot_w(r) * 0.6
                px, py = x - dy * off * side, y + dx * off * side
                if free_spot(world, bidx, px, py, 0.5) and not contains_xy(avoid, px, py):
                    tree(px, py, rng.uniform(7.5, 9.5), "pink", z=FOOT_Z)
                    pinks += 1
        counts["pink_tree"] = pinks
        outskirts_street_life(world, bidx, avoid, counts)  # [outskirts/canopy] seam cleanup + denser tree rows/groves

        # ---- metro pillars under construction on one road away from the Purple Line
        con = module("props.construction")
        cands = [r for r in world.big if r["line"].length > 150 and (world.metro_zone.is_empty or r["line"].distance(world.metro_zone) > 150)]
        if cands:
            r = max(cands, key=lambda rr: (rr["cls"] == "primary", rr["line"].length))
            ln = r["line"]
            start = ln.length / 2 - 60
            for k in range(5):
                s = start + k * 30
                if not 0 < s < ln.length:
                    continue
                p = ln.interpolate(s)
                q = ln.interpolate(min(ln.length, s + 1))
                heading = math.degrees(math.atan2(q.y - p.y, q.x - p.x))
                with kit.at(p.x, p.y, heading, z=ROAD_Z):
                    done = False
                    if con is not None and hasattr(con, "metro_pillar_site"):
                        try:
                            con.metro_pillar_site(kit)
                            done = True
                        except Exception:
                            log(f"metro_pillar_site failed:\n{traceback.format_exc()}")
                    if not done:
                        sb_metro_site(kit)
            log(f"metro construction on {r.get('name')} ({r['cls']})")
    log(f"street life {dict(counts)} in {time.time() - t0:.1f}s")


# ========================================================= export/render ===
def view_layer_objs(layers):
    names = set(bpy.context.view_layer.objects.keys())
    return [o for o in bpy.context.scene.objects if o.get("layer") in layers and o.name in names]


def export_layers(path, layers):
    objs = view_layer_objs(layers)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
        export_image_format="WEBP", export_image_quality=70,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=12, export_draco_normal_quantization=8,
        export_draco_texcoord_quantization=11, export_draco_color_quantization=8, export_draco_generic_quantization=10,
        export_gpu_instances=True,
    )
    meshes = [o for o in objs if o.type == "MESH"]
    unique = {}
    inst_tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in meshes:
        key = o.data.name if not o.modifiers else o.name
        if key not in unique:
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            unique[key] = len(me.loop_triangles)
            ev.to_mesh_clear()
        inst_tris += unique[key]
    size = Path(path).stat().st_size / 1e6
    info = {"file": str(path), "mb": round(size, 2), "objects": len(meshes),
            "unique_tris": sum(unique.values()), "instanced_tris": inst_tris}
    log(f"export {Path(path).name}: {info}")
    return info


def layer_height(layer_name):
    objs = [o for o in view_layer_objs([layer_name]) if o.type == "MESH"]
    if not objs:
        return 0.0
    lo, hi = kit.bounds(objs)
    return round(hi.z, 2)


PROPS_TEX_MAX = 512
AVENUE_TEX_MAX = 1024  # shop sign/interior atlases stay legible at eye level


def slim_materials(layers, max_px=PROPS_TEX_MAX):
    """Web slimming: drop normal/roughness maps and downscale textures of the given layers' materials."""
    mats = set()
    for o in view_layer_objs(layers):
        if o.type == "MESH":
            mats.update(m for m in o.data.materials if m and m.use_nodes)
    images = set()
    for mat in mats:
        nt = mat.node_tree
        for link in list(nt.links):
            sock = link.to_socket.name
            if link.to_node.type == "BSDF_PRINCIPLED" and sock in ("Normal", "Roughness", "Metallic"):
                if link.from_node.type in ("NORMAL_MAP", "TEX_IMAGE", "BUMP"):
                    nt.links.remove(link)
        for node in nt.nodes:
            if node.type == "TEX_IMAGE" and node.image and any(l.to_node.type != "NORMAL_MAP" for l in node.outputs[0].links):
                images.add(node.image)
    for img in images:
        w, h = img.size
        if max(w, h) > max_px:
            k = max_px / max(w, h)
            img.scale(max(1, int(w * k)), max(1, int(h * k)))
    log(f"slimmed {len(mats)} materials, {len(images)} images <= {max_px}px")


DISTRICT_TEX_MAX = 768
DISTRICT_TEX_KEEP = {"avenue_tex_road"}  # the 100 Feet Road carriageway: 1024 x 2048 keeps lane joints crisp


def cap_images(layers, max_px, keep=()):
    """Downscale the layers' material images to max_px (all maps kept); names in `keep` are left alone."""
    images = set()
    for o in view_layer_objs(layers):
        if o.type != "MESH":
            continue
        for m in o.data.materials:
            if m and m.use_nodes:
                images.update(n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    n = 0
    for img in images:
        w, h = img.size
        names = {img.name, img.name.rsplit(".", 1)[0], Path(img.filepath_raw or img.name).stem}
        if names & set(keep) or max(w, h) <= max_px:
            continue
        k = max_px / max(w, h)
        img.scale(max(1, int(w * k)), max(1, int(h * k)))
        n += 1
    log(f"capped {n} images <= {max_px}px on {layers}")


def strip_bevels(layers):
    for o in view_layer_objs(layers):
        for m in list(o.modifiers):
            if m.type == "BEVEL":
                o.modifiers.remove(m)


SUN_ELEVATION = 52.0  # late-morning Bengaluru sun
SUN_AZIMUTH = -60.0  # Blender Z rotation: sun in the west-south-west, shadows fall east
SUN_ENERGY = 4.4
SUN_COLOR = (1.0, 0.87, 0.7)  # warm, golden
SKY_HORIZON = "#F6EBDC"  # painted sky: warm haze at the horizon, clear blue overhead
SKY_ZENITH = "#8FC0EC"
SKY_STRENGTH = 1.05
VIEW_LOOK = ("Standard", "None")  # saturated, painterly; AgX greys the pastels
VIEW_EXPOSURE = -0.45


def setup_light():
    """Warm sun under a painted gradient sky (no HDRI: the blue fill tints shadows like cel paint)."""
    kit.setup_world(strength=SKY_STRENGTH)
    sun = bpy.data.objects["sun"]
    sun.rotation_euler = (math.radians(90 - SUN_ELEVATION), 0, math.radians(SUN_AZIMUTH))
    sun.data.energy = SUN_ENERGY
    sun.data.color = SUN_COLOR
    sun.data.angle = math.radians(3.0)
    nt = bpy.context.scene.world.node_tree
    for node in [n for n in nt.nodes if n.type in ("TEX_ENVIRONMENT", "MAPPING")]:
        nt.nodes.remove(node)
    coords = next(n for n in nt.nodes if n.type == "TEX_COORD")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = kit.srgb(SKY_HORIZON)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = kit.srgb(SKY_ZENITH)
    nt.links.new(coords.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], nt.nodes["Background"].inputs["Color"])


def render_still(path, width, height, samples, exposure=VIEW_EXPOSURE):
    scene = bpy.context.scene
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.film_transparent = False
    scene.view_settings.view_transform, scene.view_settings.look = VIEW_LOOK
    scene.view_settings.exposure = exposure
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 64  # stacked alpha leaf cards: at 8 a crown's core renders black
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    scene.cycles.device = "GPU"
    scene.render.filepath = str(path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)


def render_views(world, out_dir):
    setup_light()
    minx, miny, maxx, maxy = world.rect.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    w, h = maxx - minx, maxy - miny
    views = set(ARGS.render.split(","))
    if "all" in views:
        views |= {"top", "hero", "close", "street"}
    results = []
    if "top" in views:
        kit.camera((cx, cy, 0), (0, 0, 1), 4000, ortho_scale=max(w, h))
        H = ARGS.size
        W = int(round(H * w / h)) if h >= w else H
        H2 = H if h >= w else int(round(H * h / w))
        path = out_dir / "district_top.png"
        render_still(path, W, H2, max(16, ARGS.samples // 4))
        results.append(path)
    if "hero" in views:
        span = max(w, h)
        kit.camera((cx + 0.05 * w, cy + 0.08 * h, 0), (0.42, -1.0, 0.78), span * 1.18, lens=50)
        bpy.context.scene.camera.data.clip_start = 5
        path = out_dir / "district_hero.png"
        render_still(path, ARGS.size, int(ARGS.size * 0.66), ARGS.samples)
        results.append(path)
    if "close" in views:
        if CROP:  # plate-B framing: ~53 deg down, looking diagonally across the crop
            span = max(w, h)
            pitch = math.radians(58)
            d = Vector((0.45, -1.0, 0)).normalized()
            d.z = math.tan(pitch)
            kit.camera((cx, cy, 0), d, span * 0.78, lens=40)
        else:
            st = next((s for s in DATA["metro"]["stations"] if s["id"] == "indiranagar"), None)
            tx, ty = st["xy"] if st else (cx, cy)
            kit.camera((tx + 120, ty - 60, 0), (0.55, -1.0, 0.62), 520, lens=40)
        bpy.context.scene.camera.data.clip_start = 2
        path = out_dir / "district_close.png"
        render_still(path, ARGS.size, int(ARGS.size * 0.66), ARGS.samples)
        results.append(path)
    if "street" in views and DATA.get("avenue"):
        results += render_avenue(out_dir)
    if "avdebug" in views and AV and "info" in AV:  # inspection: junction joins, aprons, frontage line
        fl = AV["fl"]
        spots = [("mouth_" + str(round(m["fs"])), m["fs"], m["side"]) for m in AV["mouths"]][::3]
        spots += [("office_" + o["id"], o["s"], o["side"]) for o in AV["offices"][:3]]
        for name, s, side in spots:
            x, y = fl.xy(s, side * 10.0)
            kit.camera((x, y, 0.0), (0.0, 0.0, 1.0), 300.0, ortho_scale=64.0)
            path = out_dir / "avdebug" / f"top_{name}.png"
            render_still(path, 1000, 1000, 24)
            results.append(path)
            a = fl.angle(s)
            ox, oy = math.cos(a) * 0.6 - math.sin(a) * side * 0.8, math.sin(a) * 0.6 + math.cos(a) * side * 0.8
            kit.camera((x, y, 0.5), (-ox, -oy, 0.55), 38.0, lens=28)
            bpy.context.scene.camera.data.clip_start = 0.2
            path = out_dir / "avdebug" / f"obl_{name}.png"
            render_still(path, 1200, 800, 24)
            results.append(path)
    if "critic" in views and AV and "info" in AV:
        results += render_critic(Path(ARGS.critic_out).expanduser() if ARGS.critic_out else out_dir / "critic")
    return results


def avenue_frame(line, s, side, offset):
    """Point `offset` m to `side` (+1 east) of the avenue centreline at s, and the unit direction of travel (s up)."""
    p = line.interpolate(s)
    a, b = line.interpolate(max(0.0, s - 2.0)), line.interpolate(min(line.length, s + 2.0))
    n = math.hypot(b.x - a.x, b.y - a.y) or 1.0
    tx, ty = (b.x - a.x) / n, (b.y - a.y) / n
    return p.x - ty * side * offset, p.y + tx * side * offset, tx, ty


def render_avenue(out_dir):
    """Eye-level shots from 100 Feet Road's footpaths (1.7 m, 35 mm) and a 3/4 aerial along it."""
    av = DATA["avenue"]
    line = LineString(av["polyline"])
    foot_eye = av["width"] / 2 + av["foot_w"] * 0.4
    props = [(m.translation.x, m.translation.y) for items in PLACED.values() for _, m in items]
    if AV:  # the avenue's own trees, poles and shelters
        props += [(e["x"], e["y"]) for key in ("trees", "poles", "stops") for e in AV.get(key, [])]
    props = np.array(props)
    results = []

    def clear_s(s0, side, heading):
        """Nearest s to s0 whose footpath view is not blocked by a prop within 30 m ahead."""
        for ds in sorted(range(-40, 41, 2), key=abs):
            x, y, tx, ty = avenue_frame(line, s0 + ds, side, foot_eye)
            fx, fy = tx * heading, ty * heading
            rel = props - (x, y)
            ahead = rel @ (fx, fy)
            lateral = np.abs(rel @ (-fy, fx))
            if not np.any((ahead > -1.0) & (ahead < 30.0) & (lateral < 2.2)):
                return s0 + ds
        return s0

    # (name, s, side, heading +1 = south / -1 = north): west footpath looking south past postman, kinara,
    # devfolio; east footpath looking north past pixxel and chumbak
    for name, s, side, heading in (("street_s", 440.0, -1, 1), ("street_n", 262.0, 1, -1)):
        s = clear_s(s, side, heading)
        x, y, tx, ty = avenue_frame(line, s, side, foot_eye)
        log(f"{name}: eye on the {'east' if side > 0 else 'west'} footpath at s {s:.0f}")
        dx, dy = tx * heading - (-ty * side) * 0.08, ty * heading - (tx * side) * 0.08  # a touch towards the road
        n = math.hypot(dx, dy)
        eye = (x, y, FOOT_Z + 1.7)
        target = (x + dx / n * 60.0, y + dy / n * 60.0, FOOT_Z + 3.0)
        d = Vector(eye) - Vector(target)
        kit.camera(target, d.normalized(), d.length, lens=35)
        bpy.context.scene.camera.data.clip_start = 0.1
        path = out_dir / f"district_{name}.png"
        render_still(path, ARGS.size, int(ARGS.size * 0.625), ARGS.samples)
        results.append(path)
    # mid-height 3/4 aerial: from the south, a little east, looking up the avenue
    mx, my, tx, ty = avenue_frame(line, line.length * 0.5, 1, 0.0)
    kit.camera((mx, my, 0.0), (tx - ty * 0.18, ty + tx * 0.18, 0.5), 560.0, lens=35)
    bpy.context.scene.camera.data.clip_start = 1.0
    path = out_dir / "district_avenue.png"
    render_still(path, ARGS.size, int(ARGS.size * 0.625), ARGS.samples)
    results.append(path)
    return results


# --------------------------------------------------------- critic set ---
# Eye-level stills of the built avenue matching the blind critic's reference photos
# (scratchpad 100ft/refs/ref_NN.jpg): name, ref aspect (w, h), lens mm (36 mm sensor, long side),
# eye height above the ground the camera stands on, lighting.
CRITIC = (
    ("crit_02", (1024, 768), "midday"),  # footpath, looking along the road
    ("crit_26", (1024, 768), "cumulus"),  # parking shoulder, looking along the road at the foot-over-bridge
    ("crit_09", (408, 545), "hazy"),  # shopfronts from the opposite footpath, tilted up ~5 deg
    ("crit_03", (1024, 683), "golden"),  # tree tunnel from a junction crossing
    ("crit_14", (1280, 960), "night"),  # night footpath, along the road, lit shops on the right
)
CRITIC_W = 1400
# Pinned critic cameras: world metres (plate_b frame, x = east, y = north, z = up), chosen against the
# reference photos and the brief's camera notes. Fixed constants so the views never drift when props move.
# eye / look: camera position and look-at point; lens: mm on a 36 mm sensor (long side);
# clear: hide moving traffic in the eye -> look corridor (critic stills only; the web export keeps it).
CRITIC_PINS = {
    # ref_02: east footpath 0.45 m in from the kerb (s 327), road on the right, kerb tree ~9 m ahead, 1.5 deg down
    "crit_02": dict(eye=(-21.49, 79.51, 1.70), look=(-17.13, 39.62, 0.65), lens=26.0),
    # ref_26: east parking shoulder (s 414), looking along the southbound lanes; the hoarding-wrapped
    # foot-over-bridge (s 467) sits ~73 m ahead
    # (eye 20 m back along the shoulder, s 394 t 8.6, so the bridge and signals sit at the ref's distance)
    "crit_26": dict(eye=(-14.05, 12.78, 1.62), look=(-3.35, -66.38, 2.60), lens=28.0),
    # ref_09: west footpath (s 365.6) square-on to the east G+3 ACP showroom with its kerb tree, ~6.5 deg up
    "crit_09": dict(eye=(-38.10, 37.78, 1.70), look=(-6.88, 42.68, 5.30), lens=35.0, clear=True),
    # ref_03: a pedestrian on the zebra near the west kerb of a junction (s 283, t -8), a 50 mm view
    # yawed ~4 deg right so the road recedes diagonally into the densest rain-tree run (s 216-270)
    "crit_03": dict(eye=(-48.31, 119.58, 1.62), look=(-53.08, 179.56, 2.30), lens=50.0, clear=True),
    # ref_14: west footpath at night (s 524), along the road ~7 deg towards the lit west shops on the
    # right, northbound traffic on the left
    "crit_14": dict(eye=(-11.90, -118.02, 1.80), look=(-11.33, -159.53, 3.40), lens=28.0),
}
CLEAR_HALF_W = 3.0  # corridor half-width (m) for `clear`


def _critic_obstacles():
    """(x, y, radius) of the avenue's fixed furniture and parked vehicles, for the pin sanity log."""
    out = [(e["x"], e["y"], 1.0) for e in AV["trees"]] + [(e["x"], e["y"], 0.5) for e in AV["poles"]]
    out += [(e["x"], e["y"], 4.5) for e in AV["stops"]]
    out += [(e["x"], e["y"], 2.4 if e["kind"] == "car" else 1.3) for e in AV["parking"]]
    return out


def critic_views():
    """{name: (eye xyz, look-at xyz, lens)} from CRITIC_PINS; logs anything standing in front of a pin."""
    obst = _critic_obstacles()
    views = {}
    for name, pin in CRITIC_PINS.items():
        eye, look = pin["eye"], pin["look"]
        dx, dy = look[0] - eye[0], look[1] - eye[1]
        n = math.hypot(dx, dy) or 1.0
        dx, dy = dx / n, dy / n
        for ox, oy, r in obst:
            rx, ry = ox - eye[0], oy - eye[1]
            a = rx * dx + ry * dy
            if math.hypot(rx, ry) < r or (0 < a < 5.0 and abs(-rx * dy + ry * dx) < r * 0.6):
                log(f"{name}: pin has an obstacle {math.hypot(rx, ry):.1f} m away at ({ox:.1f}, {oy:.1f})")
        views[name] = (tuple(eye), tuple(look), pin["lens"])
    return views


def clear_corridor(eye, look):
    """Hide moving vehicles (in the lanes, not parked) whose centre lies in the eye -> look corridor.
    Returns the hidden objects so the caller can restore them."""
    ex, ey = eye[:2]
    dx, dy = look[0] - ex, look[1] - ey
    n = math.hypot(dx, dy) or 1.0
    dx, dy = dx / n, dy / n
    hidden, spots = [], set()
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.get("layer") != "avenue" or not o.data.name.startswith("dr_") or o.hide_render:
            continue
        if not o.data.name[3:].split("__")[0].startswith(VEHICLE_KEYS):
            continue
        p = o.matrix_world.translation
        a = (p.x - ex) * dx + (p.y - ey) * dy
        if not 0 < a < n + 2.0 or abs(-(p.x - ex) * dy + (p.y - ey) * dx) > CLEAR_HALF_W:
            continue
        if abs(av_st(p.x, p.y)[1]) > AV["c"] - 2.0:
            continue  # parked on the shoulder: part of the scene, not traffic
        spots.add(tuple(round(v, 2) for v in p))
    # every part of those placements (plates, riders, lamps share the placement's matrix), not just the body
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.get("layer") == "avenue" and not o.hide_render \
                and tuple(round(v, 2) for v in o.matrix_world.translation) in spots:
            o.hide_render = True
            hidden.append(o)
    log(f"cleared {len(spots)} moving vehicles ({len(hidden)} parts) from the camera corridor")
    return hidden


def eye_camera(eye, look, lens):
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("critic_cam")
    cam_data.lens = lens
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "AUTO"
    cam_data.clip_start = 0.05
    cam_data.clip_end = 4000.0
    cam = bpy.data.objects.new("critic_cam", cam_data)
    scene.collection.objects.link(cam)
    d = Vector(look) - Vector(eye)
    cam.location = Vector(eye)
    cam.rotation_euler = d.normalized().to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    return cam


def _lin(hex_col, k=1.0):
    r, g, b, _ = kit.srgb(hex_col)
    return (r * k, g * k, b * k, 1.0)


def _critic_world(cfg, to_sun):
    """World for the critic stills. Lighting rays see a physical multiple-scattering sky (overcast: the
    cloud deck; night: a faint navy dome); camera rays see a graded sky: a warm haze band at the
    horizon (the same radiance the compositor fog converges to) blending into the scattering sky,
    a procedural cloud deck for overcast, or navy with sodium light pollution at night."""
    world = bpy.context.scene.world
    nt = world.node_tree
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new
    out, bg = new("ShaderNodeOutputWorld"), new("ShaderNodeBackground")
    link(bg.outputs[0], out.inputs["Surface"])
    tc, norm, sep = new("ShaderNodeTexCoord"), new("ShaderNodeVectorMath"), new("ShaderNodeSeparateXYZ")
    norm.operation = "NORMALIZE"
    link(tc.outputs["Generated"], norm.inputs[0])
    link(norm.outputs[0], sep.inputs[0])
    band = new("ShaderNodeMapRange")  # 0 at the horizon -> 1 at the top of the haze band
    band.interpolation_type = "SMOOTHSTEP"
    band.inputs["From Min"].default_value = -0.02
    band.inputs["From Max"].default_value = cfg["band"]
    link(sep.outputs["Z"], band.inputs["Value"])
    mode = cfg["sky_mode"]
    hz_col, hz_k = cfg["haze"]
    sky = new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False
    sky.altitude = 920.0  # Bengaluru plateau
    sky.aerosol_density = cfg.get("aerosol", 2.0)
    sky.sun_elevation = max(math.radians(2.0), math.asin(max(-1.0, min(1.0, to_sun[2]))))
    sky.sun_rotation = math.atan2(to_sun[0], to_sun[1]) % (2 * math.pi)  # 0 = sun towards +Y, 90 deg = +X

    def scaled(sock, k):
        m = new("ShaderNodeMix")
        m.data_type, m.blend_type = "RGBA", "MULTIPLY"
        m.inputs["Factor"].default_value = 1.0
        link(sock, m.inputs["A"])
        m.inputs["B"].default_value = (k, k, k, 1.0)
        return m.outputs["Result"]

    def blend(fac, a, b):
        m = new("ShaderNodeMix")
        m.data_type = "RGBA"
        if isinstance(fac, (int, float)):
            m.inputs["Factor"].default_value = fac
        else:
            link(fac, m.inputs["Factor"])
        for key, v in (("A", a), ("B", b)):
            if isinstance(v, tuple):
                m.inputs[key].default_value = v
            else:
                link(v, m.inputs[key])
        return m.outputs["Result"]

    def deck(scale, seed, detail, rough, distort):
        """fBm noise on a cloud plane overhead: the view ray projected to z = 1 (+ a lift so the deck
        meets the horizon at a finite distance), so cells shrink and crowd towards the horizon."""
        dz = new("ShaderNodeMath")
        dz.operation = "ADD"
        link(sep.outputs["Z"], dz.inputs[0])
        dz.inputs[1].default_value = 0.08
        proj = new("ShaderNodeVectorMath")
        proj.operation = "DIVIDE"
        link(norm.outputs[0], proj.inputs[0])
        cz = new("ShaderNodeCombineXYZ")
        link(dz.outputs[0], cz.inputs["X"])
        link(dz.outputs[0], cz.inputs["Y"])
        cz.inputs["Z"].default_value = 1.0
        link(cz.outputs[0], proj.inputs[1])
        noise = new("ShaderNodeTexNoise")
        noise.noise_dimensions = "4D"
        noise.inputs["W"].default_value = seed
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = detail
        noise.inputs["Roughness"].default_value = rough
        noise.inputs["Distortion"].default_value = distort
        link(proj.outputs[0], noise.inputs["Vector"])
        return noise.outputs["Fac"]

    def ramp_of(fac, stops):
        r = new("ShaderNodeValToRGB")
        els = r.color_ramp.elements
        for _ in range(len(stops) - 2):
            els.new(0.5)
        for el, (pos, col) in zip(els, stops):
            el.position, el.color = pos, col
        link(fac, r.inputs["Factor"])
        return r.outputs["Color"]

    def blue_dome(k):
        """Painted day sky for camera rays: pale at the horizon -> saturated blue overhead."""
        lo, hi = cfg["blue"]
        g = new("ShaderNodeMapRange")
        g.interpolation_type = "SMOOTHSTEP"
        g.inputs["From Min"].default_value, g.inputs["From Max"].default_value = 0.0, 0.75
        link(sep.outputs["Z"], g.inputs["Value"])
        return blend(g.outputs["Result"], _lin(lo, k), _lin(hi, k))

    if mode == "cloud":
        # cloud deck: fBm noise on the plane overhead -> grey bases / bright gaps
        lo, hi = cfg["cloud"]
        fac = deck(cfg.get("cloud_scale", 0.9), cfg.get("cloud_seed", 3.7), 12.0, 0.62, 0.35)
        ramp = ramp_of(fac, ((0.36, _lin(lo)), (0.66, _lin(hi))))
        deck_col = scaled(ramp, cfg["cam_k"])
        cam = blend(band.outputs["Result"], _lin(hz_col, hz_k), deck_col)
        light = scaled(ramp, cfg["light_k"])
    elif mode == "cumulus":
        # broken fair-weather cumulus over a blue dome: a low-frequency coverage mask (cloud / gap),
        # hard-edged, with a second finer fBm shading the puffs (sunlit crowns, grey flat bases)
        base, top = cfg["cloud"]
        c0, c1 = cfg["cover"]
        cover = deck(cfg.get("cloud_scale", 1.2), cfg.get("cloud_seed", 5.3), 5.0, 0.55, 0.6)
        mask = new("ShaderNodeMapRange")
        mask.interpolation_type = "SMOOTHSTEP"
        mask.inputs["From Min"].default_value, mask.inputs["From Max"].default_value = c0, c1
        link(cover, mask.inputs["Value"])
        puff = deck(cfg.get("cloud_scale", 1.2) * 3.1, cfg.get("cloud_seed", 5.3) + 11.0, 8.0, 0.6, 0.2)
        k = cfg["cam_k"] * cfg.get("cloud_k", 1.0)
        shade = ramp_of(puff, ((0.35, _lin(base, k)), (0.62, _lin(top, k))))
        sky_cam = blend(mask.outputs["Result"], blue_dome(cfg["cam_k"]), shade)
        cam = blend(band.outputs["Result"], _lin(hz_col, hz_k), sky_cam)
        # lighting: the scattering sky's blue fill, greyed towards the cloud deck by the cover fraction
        light = blend(cfg.get("fill_grey", 0.0), scaled(sky.outputs["Color"], cfg["light_k"]),
                      _lin(top, cfg.get("grey_k", 0.5)))
    elif mode == "night":
        cam = blend(band.outputs["Result"], _lin(hz_col, hz_k), _lin(cfg["zenith"], cfg["cam_k"]))
        light = _lin(cfg["zenith"], cfg["light_k"])
    else:
        dome = blue_dome(cfg["cam_k"]) if cfg.get("blue") else scaled(sky.outputs["Color"], cfg["cam_k"])
        cam = blend(band.outputs["Result"], _lin(hz_col, hz_k), dome)
        light = scaled(sky.outputs["Color"], cfg["light_k"])
    lp = new("ShaderNodeLightPath")
    link(blend(lp.outputs["Is Camera Ray"], light, cam), bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0


def _sun_from(to_sun, energy, color, angle=3.0):
    sun = bpy.data.objects["sun"]
    sun.rotation_euler = (-Vector(to_sun)).normalized().to_track_quat("-Z", "Y").to_euler()
    sun.data.energy = energy
    sun.data.color = color
    sun.data.angle = math.radians(angle)


def _emission_scale(k, names=None):
    """Multiply every (or the named) material's emission strength by k; returns the originals to restore."""
    saved = []
    for mat in bpy.data.materials:
        if not mat.use_nodes or (names and mat.name not in names):
            continue
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                sock = node.inputs["Emission Strength"]
                if sock.default_value > 0 and (node.inputs["Emission Color"].is_linked
                                               or max(node.inputs["Emission Color"].default_value[:3]) > 0):
                    saved.append((sock, sock.default_value))
                    sock.default_value *= k
    return saved


def _recolour_emission(names, rgb):
    """Set the emission colour of the named materials (street-light heads -> sodium); returns restore list."""
    saved = []
    for name in names:
        mat = bpy.data.materials.get(name)
        if not mat or not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        for sock_name, val in (("Emission Color", (*rgb, 1.0)), ("Base Color", (*rgb, 1.0))):
            sock = bsdf.inputs[sock_name]
            if not sock.is_linked:
                saved.append((sock, tuple(sock.default_value)))
                sock.default_value = val
    return saved


# Time-of-day presets for the critic stills, graded against the reference photos (100ft/refs):
# sun: elevation (deg), bearing relative to the view (deg, 0 = behind the camera, +90 = camera right),
#   energy, colour, disc angle;
# sky: sky_mode (clear = multiple-scattering sky, cloud = procedural cloud deck, night = navy dome),
#   aerosol (scattering sky haziness), band (sin of the haze band's top), haze (horizon colour, linear
#   radiance: shared by the camera sky's horizon and the fog), cam_k / light_k (sky radiance seen by
#   the camera / used for lighting), cloud (deck base / gap colours), zenith (night);
# fog: height-falloff fog (rho0 = extinction per m at the ground, H = scale height m, rho1 = height-
#   independent aerial perspective per m, fmax = cap, sun_glow = forward-scatter tint towards the sun);
# grade: AgX look, exposure, wb (linear RGB gain), black (linear offset, crushes shadows), sat;
# lens: bloom / fog glow (strength, threshold), vignette, grain, ca (Lens Distortion dispersion).
SODIUM = (1.0, 0.5, 0.14)  # ~2000 K high-pressure sodium
LED_WHITE = (0.86, 0.92, 1.0)  # ~5000 K LED street heads
WARM_LED = (1.0, 0.78, 0.52)  # ~3000 K warm LED retrofits (Bengaluru's newer heads)
# fog start (m): fog distance begins here, so aerial perspective hazes the distance, not the foreground;
# ao: contact-shadow strength from the AO pass (0 = off); split: (shadow gain, highlight gain) split-tone
#   in scene linear around SPLIT_PIVOT (cool shadows / warm highlights by day, per the critic).
LIGHTING = {
    # hard Bengaluru noon: a near-point sun (0.55 deg disc -> small crisp leaf dapples), key:fill ~6:1,
    # a pale-blue painted dome instead of the white scattering haze
    "midday": dict(elev=64.0, bearing=-110.0, energy=21.0, color=(1.0, 0.94, 0.82), angle=0.5,
                   sky_mode="clear", aerosol=2.5, band=0.16, haze=("#EEF1F2", 2.2), cam_k=2.6, light_k=0.05,
                   blue=("#D4E3EE", "#8DB6E0"),
                   fog=dict(rho0=0.0005, H=12.0, rho1=0.00011, fmax=0.7, sun_glow=0.5, k=1.5, start=28.0),
                   look="AgX - High Contrast", exposure=-0.1, wb=(1.04, 1.0, 0.95), black=0.018, sat=0.95,
                   split=((0.88, 0.95, 1.08), (1.08, 1.0, 0.9)), ao=0.4, lift=0.004,
                   bloom=(0.2, 1.4), glow=None, vignette=0.22, grain=0.035, ca=0.005),
    # sunny with broken fair-weather cumulus (ref_26): a real directional sun so buildings get a lit and
    # a shade side, blue gaps (#8FB5DA) between bright puffs
    "cumulus": dict(elev=50.0, bearing=35.0, energy=11.0, color=(1.0, 0.96, 0.9), angle=1.2,
                    sky_mode="cumulus", aerosol=2.5, band=0.1, haze=("#E2E6E8", 2.6), cam_k=3.0, light_k=0.14,
                    blue=("#CFDDE8", "#86B0DA"), cloud=("#A4ABB4", "#FAFAF8"), cover=(0.30, 0.46), cloud_k=1.25,
                    cloud_scale=1.1, cloud_seed=5.3, fill_grey=0.35, grey_k=0.55,
                    fog=dict(rho0=0.0005, H=14.0, rho1=0.00028, fmax=0.65, sun_glow=0.3, k=1.9, start=28.0),
                    look="AgX - High Contrast", exposure=0.0, wb=(1.01, 1.0, 0.98), black=0.012, sat=0.95,
                    split=((0.92, 0.97, 1.08), (1.04, 1.0, 0.95)), ao=0.4, lift=0.005,
                    bloom=(0.12, 1.8), glow=None, vignette=0.2, grain=0.035, ca=0.005),
    # monsoon-bright overcast (ref_09): a mostly closed, textured deck with thin gaps and a soft,
    # still directional sun through it (lit vs shaded facades, soft cast shadows)
    "hazy": dict(elev=58.0, bearing=50.0, energy=3.6, color=(1.0, 0.98, 0.95), angle=9.0,
                 sky_mode="cumulus", aerosol=3.0, band=0.14, haze=("#DADDDF", 2.4), cam_k=2.8, light_k=0.16,
                 blue=("#C9D2DA", "#9DB4C8"), cloud=("#8E959C", "#ECEDED"), cover=(0.18, 0.36), cloud_k=1.0,
                 cloud_scale=0.8, cloud_seed=2.1, fill_grey=0.7, grey_k=0.9,
                 fog=dict(rho0=0.0008, H=14.0, rho1=0.0008, fmax=0.75, sun_glow=0.0, k=2.0, start=22.0),
                 look="AgX - Medium High Contrast", exposure=0.2, wb=(0.99, 1.0, 1.01), black=0.012, sat=0.88,
                 split=((0.95, 0.98, 1.05), (1.02, 1.0, 0.98)), ao=0.5, lift=0.006,
                 bloom=(0.08, 2.5), glow=None, vignette=0.2, grain=0.035, ca=0.005),
    "overcast": dict(elev=55.0, bearing=40.0, energy=1.8, color=(0.96, 0.97, 1.0), angle=14.0,
                     sky_mode="cloud", band=0.22, haze=("#E6E8E8", 15.0), cam_k=18.0, light_k=2.3,
                     cloud=("#9AA0A6", "#FFFFFF"), cloud_scale=0.9,
                     fog=dict(rho0=0.0007, H=14.0, rho1=0.0009, fmax=0.8, sun_glow=0.0, k=2.2, start=22.0),
                     look="AgX - Medium High Contrast", exposure=0.35, wb=(0.98, 1.0, 1.02), black=0.012, sat=0.8,
                     split=((0.95, 0.98, 1.06), (1.02, 1.0, 0.98)), ao=0.5, lift=0.006,
                     bloom=(0.08, 2.5), glow=None, vignette=0.2, grain=0.035, ca=0.005),
    # golden hour ~3800 K, sun 14 deg up raking in from camera-left across the junction: long sun
    # stripes and dapples on the road, backlit translucent crowns, warm dusty air
    "golden": dict(elev=19.0, bearing=-75.0, energy=22.0, color=(1.0, 0.72, 0.46), angle=0.8,
                   sky_mode="clear", aerosol=4.0, band=0.3, haze=("#E8C9A0", 3.0), cam_k=0.7, light_k=0.2,
                   fog=dict(rho0=0.00045, H=12.0, rho1=0.00022, fmax=0.65, sun_glow=1.8, k=1.3, start=34.0),
                   look="AgX - High Contrast", exposure=0.2, wb=(1.08, 1.0, 0.88), black=0.014, sat=1.0,
                   split=((0.97, 1.0, 1.02), (1.1, 1.0, 0.86)), ao=0.3, lift=0.004,
                   bloom=(0.22, 1.2), glow=None, vignette=0.25, grain=0.035, ca=0.005),
    # sodium / warm-LED night (2000-3000 K): hot pools under the lamps falling off to near-black
    # between them, blooming signs, compact-camera grain
    "night": dict(elev=40.0, bearing=0.0, energy=0.0, color=(0.6, 0.7, 1.0), angle=3.0,
                  sky_mode="night", band=0.18, haze=("#3A2414", 0.05), zenith="#06070B", cam_k=0.01, light_k=0.0015,
                  fog=dict(rho0=0.0018, H=10.0, rho1=0.0002, fmax=0.85, sun_glow=0.0, k=0.035, start=15.0),
                  look="AgX - High Contrast", exposure=-0.8, wb=(1.14, 1.0, 0.78), black=0.006, sat=1.1,
                  split=((1.0, 0.97, 0.94), (1.04, 0.99, 0.9)), ao=0.0, lift=0.0014,
                  bloom=(1.1, 0.45, 0.95), glow=(2.6, 0.35), vignette=0.34, grain=0.07, ca=0.007),
}
SPLIT_PIVOT = 0.12  # scene-linear luminance between the shadow and highlight tints
# camera auto-exposure: the median display luminance of each reference photo (100ft/refs), which the
# stills meter to (the refs were auto-exposed too), within +-METER_RANGE stops of the preset exposure
METER = {"crit_02": 0.33, "crit_26": 0.5, "crit_09": 0.46, "crit_03": 0.25, "crit_14": 0.08}
METER_RANGE = 1.5
AGX_MID_SLOPE = 0.08  # display units per stop around the AgX midtones


def _meter(tmp, width, height, exposure, target, reach=METER_RANGE):
    """Two quarter-res preview renders, secant-solved for the exposure that puts the median at target."""
    def median_at(e):
        render_still(tmp, width // 4, height // 4, 16, exposure=e)
        img = bpy.data.images.load(str(tmp))
        px = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        rgb = px.reshape(-1, 4)[:, :3]
        return float(np.median(rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)))

    lo, hi = exposure - reach, exposure + reach
    e0, m0 = exposure, median_at(exposure)
    e1 = min(hi, max(lo, e0 + (target - m0) / AGX_MID_SLOPE))
    if abs(e1 - e0) < 0.05:
        Path(tmp).unlink(missing_ok=True)
        return e0
    m1 = median_at(e1)
    slope = max(0.02, (m1 - m0) / (e1 - e0))
    Path(tmp).unlink(missing_ok=True)
    return min(hi, max(lo, e1 + (target - m1) / slope))


FOG_REACH = 1500.0  # fog ray length cap (m); sky pixels integrate the fog out to here


def _compositor(cfg, cam):
    """Scene-linear post for the critic stills: height-falloff fog integrated along each pixel's ray
    (distance from the depth pass, ray elevation from the camera intrinsics, so the sky's horizon hazes
    too; the mist pass speckles on alpha decals), grade (white balance, black crush, saturation),
    bloom / fog glow, then lens: vignette, chromatic aberration, grain."""
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    scene.view_layers[0].use_pass_z = True
    scene.view_layers[0].use_pass_ambient_occlusion = bool(cfg.get("ao"))
    scene.world.light_settings.distance = 1.2
    ng =bpy.data.node_groups.get("critic_comp") or bpy.data.node_groups.new("critic_comp", "CompositorNodeTree")
    ng.nodes.clear()
    if not ng.interface.items_tree:
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    new, link = ng.nodes.new, ng.links.new

    def feed(sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v if len(v) == len(sock.default_value) else (*v, 1.0)[:len(sock.default_value)]
        else:
            link(v, sock)

    def m(op, a, b=0.0, c=0.0):
        n = new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b, c)):
            feed(n.inputs[i], v)
        return n.outputs[0]

    def mix(blend, a, b, fac=1.0):
        n = new("ShaderNodeMix")
        n.data_type, n.blend_type, n.clamp_result = "RGBA", blend, False
        feed(n.inputs["Factor"], fac)
        feed(n.inputs["A"], a)
        feed(n.inputs["B"], b)
        return n.outputs["Result"]

    rl = new("CompositorNodeRLayers")
    img = rl.outputs["Image"]
    ic = new("CompositorNodeImageCoordinates")
    link(img, ic.inputs["Image"])
    uv = new("ShaderNodeSeparateXYZ")
    link(ic.outputs["Uniform"], uv.inputs[0])
    ux, uy = uv.outputs["X"], uv.outputs["Y"]
    # camera-space ray (T*ux, T*uy, -1): the 36 mm sensor fits the longer side, which Uniform spans +-1
    T = 18.0 / cam.data.lens
    R = cam.matrix_world.to_3x3()
    rlen = m("SQRT", m("ADD", m("MULTIPLY", m("ADD", m("MULTIPLY", ux, ux), m("MULTIPLY", uy, uy)), T * T), 1.0))

    def world_comp(v):  # component of the unit world ray along v
        cx, cy, cz = (R @ Vector((1, 0, 0))).dot(v), (R @ Vector((0, 1, 0))).dot(v), (R @ Vector((0, 0, 1))).dot(v)
        return m("DIVIDE", m("MULTIPLY_ADD", ux, cx * T, m("MULTIPLY_ADD", uy, cy * T, -cz)), rlen)

    sin_e = world_comp(Vector((0, 0, 1)))
    f = cfg["fog"]
    # z depth -> ray length, less the fog-free foreground (aerial perspective only in the distance)
    dist = m("MAXIMUM", m("SUBTRACT", m("MINIMUM", m("MULTIPLY", rl.outputs["Depth"], rlen), FOG_REACH),
                          f.get("start", 0.0)), 0.0)
    # exponential height fog: tau = d * (rho0 * e^-a * (1 - e^-D) / D + rho1), a = h0 / H, D = d sin(e) / H
    zg = AV["levels"]["road"] if AV else 0.0
    a = max(0.1, cam.matrix_world.translation.z - zg) / f["H"]
    D = m("MAXIMUM", m("MULTIPLY", m("MULTIPLY", dist, sin_e), 1.0 / f["H"]), 1e-3)
    frac = m("DIVIDE", m("SUBTRACT", 1.0, m("EXPONENT", m("MULTIPLY", D, -1.0))), D)
    tau = m("MULTIPLY", dist, m("MULTIPLY_ADD", frac, f["rho0"] * math.exp(-a), f["rho1"]))
    fog = m("MULTIPLY", m("SUBTRACT", 1.0, m("EXPONENT", m("MULTIPLY", tau, -1.0))), f["fmax"])
    hz_col, _ = cfg["haze"]
    hz_k = f["k"]  # in-scattered radiance the fog converges to (below the sky's: the street is in shade)
    fog_col = _lin(hz_col, hz_k)
    if f.get("sun_glow"):
        sun = LIGHTING_CUR["to_sun"]
        g = m("MULTIPLY", m("POWER", m("MAXIMUM", world_comp(Vector(sun)), 0.0), 6.0), f["sun_glow"])
        fog_col = mix("ADD", fog_col, tuple(c * hz_k for c in cfg["color"]), g)
    if cfg.get("ao"):  # contact shadows where kerbs, props and walls meet the ground (AO pass, 1.2 m reach)
        img = mix("MULTIPLY", img, mix("MIX", (1.0, 1.0, 1.0, 1.0), rl.outputs["Ambient Occlusion"], cfg["ao"]))
    last = mix("MIX", img, fog_col, fog)
    # grade
    last = mix("MULTIPLY", last, cfg["wb"])
    if cfg.get("split"):  # split-tone: tint the shadows and the highlights separately
        lum = new("ShaderNodeVectorMath")
        lum.operation = "DOT_PRODUCT"
        link(last, lum.inputs[0])
        lum.inputs[1].default_value = (0.2126, 0.7152, 0.0722)
        ramp = new("ShaderNodeMapRange")
        ramp.interpolation_type = "SMOOTHSTEP"
        link(lum.outputs["Value"], ramp.inputs["Value"])
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.0, SPLIT_PIVOT * 2.0
        shadow_gain, high_gain = cfg["split"]
        last = mix("MULTIPLY", last, shadow_gain, m("SUBTRACT", 1.0, ramp.outputs["Result"]))
        hi = new("ShaderNodeMapRange")
        hi.interpolation_type = "SMOOTHSTEP"
        link(lum.outputs["Value"], hi.inputs["Value"])
        hi.inputs["From Min"].default_value, hi.inputs["From Max"].default_value = SPLIT_PIVOT, SPLIT_PIVOT * 8.0
        last = mix("MULTIPLY", last, high_gain, hi.outputs["Result"])
    if cfg["black"] > 0:
        sub = new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        link(last, sub.inputs[0])
        sub.inputs[1].default_value = (cfg["black"],) * 3
        mx = new("ShaderNodeVectorMath")
        mx.operation = "MAXIMUM"
        link(sub.outputs[0], mx.inputs[0])
        mx.inputs[1].default_value = (0.0, 0.0, 0.0)
        last = mx.outputs[0]
    if cfg.get("lift"):  # a floor under the blacks: photos never crush to 0 (flare, sensor noise, JPEG)
        last = mix("ADD", last, (cfg["lift"],) * 3)
    if cfg["sat"] != 1.0:
        hs = new("CompositorNodeHueSat")
        link(last, hs.inputs["Image"])
        hs.inputs["Saturation"].default_value = cfg["sat"]
        last = hs.outputs["Image"]
    for kind, spec in (("Fog Glow", cfg["glow"]), ("Bloom", cfg["bloom"])):
        if spec:
            gl = new("CompositorNodeGlare")
            gl.inputs["Type"].default_value = kind
            gl.inputs["Quality"].default_value = "High"
            gl.inputs["Strength"].default_value, gl.inputs["Threshold"].default_value = spec[:2]
            gl.inputs["Size"].default_value = spec[2] if len(spec) > 2 else (0.7 if kind == "Bloom" else 0.55)
            link(last, gl.inputs["Image"])
            last = gl.outputs["Image"]
    # lens: vignette (smooth radial falloff), a hair of lateral CA, luminance grain
    vl = new("ShaderNodeVectorMath")
    vl.operation = "LENGTH"
    link(ic.outputs["Uniform"], vl.inputs[0])
    vr = new("ShaderNodeMapRange")
    vr.interpolation_type = "SMOOTHSTEP"
    link(vl.outputs["Value"], vr.inputs["Value"])
    vr.inputs["From Min"].default_value, vr.inputs["From Max"].default_value = 0.35, 1.35
    vr.inputs["To Min"].default_value, vr.inputs["To Max"].default_value = 1.0, 1.0 - cfg["vignette"]
    last = mix("MULTIPLY", last, vr.outputs["Result"])
    if cfg["ca"] > 0:
        ld = new("CompositorNodeLensdist")
        ld.inputs["Distortion"].default_value = 0.0
        ld.inputs["Dispersion"].default_value = cfg["ca"]
        link(last, ld.inputs["Image"])
        last = ld.outputs["Image"]
    if cfg["grain"] > 0:
        wn = new("ShaderNodeTexWhiteNoise")
        wn.noise_dimensions = "4D"
        wn.inputs["W"].default_value = 7.3
        link(ic.outputs["Pixel"], wn.inputs["Vector"])
        n = m("SUBTRACT", wn.outputs["Value"], 0.5)
        last = mix("MULTIPLY", last, m("MULTIPLY_ADD", n, cfg["grain"] * 2.0, 1.0))
        last = mix("ADD", last, m("MULTIPLY", n, cfg["grain"] * 0.02))
    link(last, new("NodeGroupOutput").inputs[0])
    scene.compositing_node_group = ng


LIGHTING_CUR = {}


def _light_obj(name, kind, loc, energy, color, size=0.1, rot=None, spot=None):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = color
    if kind == "AREA":
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = size if isinstance(size, tuple) else (size, size)
    else:
        ld.shadow_soft_size = size
    if spot:
        ld.spot_size, ld.spot_blend = spot
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    if rot is not None:
        lo.rotation_euler = Vector(rot).normalized().to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(lo)
    return lo


_SIGN_PIX = {}


def _sign_colour(mat, uv):
    """Mean colour of a sign texture around uv (for coloured light spill)."""
    node = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    if node is None:
        return (1.0, 0.85, 0.7)
    img = node.image
    if img.name not in _SIGN_PIX:
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        _SIGN_PIX[img.name] = (arr.reshape(h, w, 4), w, h)
    arr, w, h = _SIGN_PIX[img.name]
    x, y = int(min(w - 1, max(0, uv[0] * w))), int(min(h - 1, max(0, uv[1] * h)))
    patch = arr[max(0, y - 20):y + 20, max(0, x - 60):x + 60, :3].reshape(-1, 3)
    c = patch.mean(axis=0)
    c = c / max(1e-3, c.max())
    return tuple(0.15 + 0.85 * float(v) for v in c)  # keep some white: the box lights are white LEDs


VEHICLE_KEYS = ("car_", "auto", "scooter_r", "bike_r", "bus", "truck", "tempo")
NEON = ((1.0, 0.06, 0.52), (0.58, 0.12, 1.0), (1.0, 0.1, 0.85), (0.1, 0.8, 1.0))  # pink, violet, magenta, cyan
WARM_INTERIOR = (1.0, 0.72, 0.44)  # ~3000 K tungsten/LED retail interiors


def _emit_mat(name, rgb, strength):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat


def _tube(name, pts, radius, mat, cyclic=False, radii=None):
    """A bevelled poly curve through pts (neon tubes, light streaks)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = radius, 2, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, (pt, q) in enumerate(zip(sp.points, pts)):
        pt.co = (q[0], q[1], q[2], 1.0)
        if radii:
            pt.radius = radii[i]
    sp.use_cyclic_u = cyclic
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _warm_interiors(strength):
    """Tint the shopfront interiors (atlas cards, back walls, ceiling LEDs) tungsten-warm and scale their
    emission; returns undo callables."""
    undo = []
    mat = bpy.data.materials.get("fr_atlas_interior")
    bsdf = mat and next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    for sock_name, tint in (("Emission Color", WARM_INTERIOR), ("Base Color", (1.0, 0.86, 0.72))):
        if not (bsdf and bsdf.inputs[sock_name].is_linked):
            continue
        nt = mat.node_tree
        src = bsdf.inputs[sock_name].links[0].from_socket
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        mul.inputs["B"].default_value = (*tint, 1.0)
        nt.links.new(src, mul.inputs["A"])
        nt.links.new(mul.outputs["Result"], bsdf.inputs[sock_name])

        def _undo(nt=nt, src=src, mul=mul, dst=bsdf.inputs[sock_name]):
            nt.links.new(src, dst)
            nt.nodes.remove(mul)
        undo.append(_undo)
    for name, rgb in (("fr_int_wall", (1.0, 0.7, 0.42)), ("fr_led_warm", (1.0, 0.8, 0.55))):
        mat = bpy.data.materials.get(name)
        bsdf = mat and next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and not bsdf.inputs["Emission Color"].is_linked:
            sock = bsdf.inputs["Emission Color"]
            old = tuple(sock.default_value)
            sock.default_value = (*rgb, 1.0)
            undo.append(lambda sock=sock, old=old: setattr(sock, "default_value", old))
    for sock, v in _emission_scale(strength, ("fr_atlas_interior", "fr_int_wall", "fr_led_warm")):
        undo.append(lambda sock=sock, v=v: setattr(sock, "default_value", v))
    return undo


def night_rig(eye, look):
    """Night: sodium lamps on every pole head, coloured spill from big lit signs, warm shop spill,
    tree uplights from the shopfronts, headlights and tail-lights on the moving traffic."""
    made = []
    ex, ey = eye[0], eye[1]
    zt = AV["levels"]["footpath"]
    bpy.context.view_layer.update()
    heads = []
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.get("layer") != "avenue":
            continue
        if (o.data.name.startswith("dr_light") and o.data.name.endswith("__dr_led")) \
                or (o.data.materials and o.data.materials[0] and o.data.materials[0].name == "ax_lamp_led"):
            for poly in o.data.polygons:
                w = o.matrix_world @ poly.center
                if math.hypot(w.x - ex, w.y - ey) < 190:
                    heads.append(w)
    seen = []
    for w in heads:
        if any((w - q).length < 0.5 for q in seen):
            continue
        seen.append(w)
        # a lantern: a tight downward pool (dark gaps between poles) + a dimmer omni at the head that
        # rim-lights the canopy around it. ~1 in 8 heads is a warm-white LED retrofit, the rest sodium.
        # (the pool light sits under the canopy: rain-tree foliage swallows lamps at their true 10 m;
        # a 76 deg cone leaves near-black gaps between the pools, as in the ref)
        led = random.Random(int(w.x * 7.1 + w.y * 13.3)).random() < 0.12
        col = WARM_LED if led else SODIUM
        made.append(_light_obj("night_na", "SPOT", Vector((w.x, w.y, zt + 5.2)), 2400.0 if led else 3400.0, col,
                               size=0.25, rot=(0, 0, -1), spot=(math.radians(76), 0.45)))
        made.append(_light_obj("night_na_glow", "POINT", w - Vector((0, 0, 0.6)), 300.0, col, size=0.3))
        if led:  # white diffuser under the (sodium-tinted, shared-material) head
            made.append(_tube("night_led_lens", [w - Vector((0, 0, 0.05)), w - Vector((0, 0, 0.09))], 0.16,
                              _emit_mat("night_led_lens", WARM_LED, 60.0)))
    n_sodium = len(seen)
    # shop spill (warm, out of the glass) and tree uplights from the shopfronts
    for p in AV["frontage"]:
        if math.hypot(p["cx"] - ex, p["cy"] - ey) > 150:
            continue
        t = math.radians(p["rot"])
        fx, fy = math.sin(t), -math.cos(t)
        cx, cy = p["cx"] + fx * (p["d"] / 2 - 2.6), p["cy"] + fy * (p["d"] / 2 - 2.6)
        made.append(_light_obj("night_shop", "AREA", (cx, cy, zt + 3.4), 2.5 * p["w"], (1.0, 0.76, 0.5),
                               size=(max(2.0, p["w"] - 2.0), 1.2), rot=(fx, fy, -1.3)))
        # warm facade wash from grazing uplights at the building line (every other plot)
        # (hot 2700 K pools that graze the plaster: the ref's LOFT 38 / SALT walls, not an even fill)
        if math.hypot(p["cx"] - ex, p["cy"] - ey) < 90 and random.Random(int(p["s"] * 10) + 7).random() < 0.8:
            ux, uy = p["cx"] + fx * (p["d"] / 2 + 0.4), p["cy"] + fy * (p["d"] / 2 + 0.4)
            for k in (-0.3, 0.3):
                made.append(_light_obj("night_facade", "SPOT", (ux + fy * k * p["w"], uy - fx * k * p["w"], zt + 0.3),
                                       4500.0, (1.0, 0.62, 0.3), size=0.05, rot=(-fx * 0.12, -fy * 0.12, 1.0),
                                       spot=(math.radians(28), 0.25)))
    for e in AV["trees"]:
        if math.hypot(e["x"] - ex, e["y"] - ey) > 70 or random.Random(int(e["s"] * 10)).random() < 0.35:
            continue
        made.append(_light_obj("night_uplight", "SPOT", (e["x"], e["y"], e["z"] + 0.4), 300.0, (1.0, 0.72, 0.42),
                               size=0.2, rot=(0, 0, 1), spot=(math.radians(70), 0.8)))
        # lamp / shop glow on the canopy's underside (camera side, aimed up and away), so crowns read at night
        nx, ny = e["x"] - ex, e["y"] - ey
        n = math.hypot(nx, ny) or 1.0
        made.append(_light_obj("night_canopy", "SPOT", (e["x"] - nx / n * 3.0, e["y"] - ny / n * 3.0, e["z"] + 4.0),
                               200.0, (1.0, 0.6, 0.3), size=0.5, rot=(nx / n, ny / n, 1.4),
                               spot=(math.radians(80), 0.6)))
    # coloured spill in front of the big lit signs
    n_sign = 0
    cands = []
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or not o.data.materials or o.data.materials[0] is None:
            continue
        mat = o.data.materials[0]
        if mat.name not in ("fr_atlas_signs", "fr_atlas_art") and not mat.name.startswith("img_ax_"):
            continue
        mw = o.matrix_world
        uvl = o.data.uv_layers.active
        for poly in o.data.polygons:
            if poly.area < 0.9:
                continue
            c = mw @ poly.center
            d = math.hypot(c.x - ex, c.y - ey)
            if d > 110:
                continue
            nrm = (mw.to_3x3() @ poly.normal).normalized()
            uv = (0.5, 0.5)
            if uvl:
                us = [uvl.data[li].uv for li in poly.loop_indices]
                uv = (sum(u.x for u in us) / len(us), sum(u.y for u in us) / len(us))
            cands.append((d, c, nrm, poly.area, mat, uv, [mw @ o.data.vertices[v].co for v in poly.vertices]))
    n_neon = 0
    for d, c, nrm, area, mat, uv, verts in sorted(cands, key=lambda q: q[0])[:28]:
        col = _sign_colour(mat, uv)
        side = math.sqrt(area)
        made.append(_light_obj("night_sign", "AREA", c + nrm * 0.5, 8.0 * area, col,
                               size=(side * 1.4, side * 0.6), rot=(nrm.x, nrm.y, nrm.z - 0.6)))
        n_sign += 1
        # neon tube outlines round every other nearby sign board (pink / violet / cyan practicals)
        if d < 80 and n_sign % 2 == 0 and n_neon < 7 and abs(nrm.z) < 0.3:
            ncol = NEON[n_neon % len(NEON)]
            pts = [v + nrm * 0.07 + (c - v).normalized() * -0.06 for v in verts]
            made.append(_tube("night_neon", pts, 0.022, _emit_mat(f"night_neon{n_neon % len(NEON)}", ncol, 14.0),
                              cyclic=True))
            made.append(_light_obj("night_neon_spill", "AREA", c + nrm * 0.4, 6.0 * area, ncol,
                                   size=(side * 1.6, side * 0.8), rot=(nrm.x, nrm.y, nrm.z - 0.3)))
            n_neon += 1
    # traffic: headlights (a spot + a visible bulb) and red tail-lights on vehicles in the lanes
    groups = defaultdict(list)
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.get("layer") != "avenue" or not o.data.name.startswith("dr_"):
            continue
        key = o.data.name[3:].split("__")[0]
        if not key.startswith(VEHICLE_KEYS):
            continue
        m = o.matrix_world
        if math.hypot(m.translation.x - ex, m.translation.y - ey) > 170:
            continue
        s_, t_ = av_st(m.translation.x, m.translation.y)
        if abs(t_) > AV["c"] - 2.0:
            continue  # parked
        groups[tuple(round(v, 2) for v in m.translation)].append(o)
    n_veh = 0
    streak_w = _emit_mat("night_streak_w", (1.0, 0.93, 0.8), 14.0)
    streak_r = _emit_mat("night_streak_r", (1.0, 0.05, 0.02), 12.0)
    for parts in groups.values():
        m = parts[0].matrix_world
        ys = [v.co.y for o in parts for v in o.data.vertices]
        zs = [v.co.z for o in parts for v in o.data.vertices]
        xs = [v.co.x for o in parts for v in o.data.vertices]
        if not ys:
            continue
        y0, y1 = min(ys), max(ys)
        zl = min(zs) + (max(zs) - min(zs)) * 0.42
        half = (max(xs) - min(xs)) / 2
        fwd = (m.to_3x3() @ Vector((0, -1, 0))).normalized()
        two = half > 0.5
        for lx in ((-half * 0.7, half * 0.7) if two else (0.0,)):
            p = m @ Vector((lx, y0 - 0.05, zl))
            made.append(_light_obj("night_head", "SPOT", p, 70.0, (1.0, 0.93, 0.8), size=0.06,
                                   rot=(fwd.x, fwd.y, fwd.z - 0.12), spot=(math.radians(55), 0.5)))
            made.append(_light_obj("night_bulb", "POINT", p - fwd * 0.02, 12.0, (1.0, 0.95, 0.85), size=0.05))
            q = m @ Vector((lx, y1 + 0.03, zl))
            made.append(_light_obj("night_tail", "POINT", q, 2.5, (1.0, 0.04, 0.02), size=0.06))
            # a short exposure's light trails: headlamps smear ahead, tail-lamps behind, tapering out
            ln = 3.0 + 5.0 * random.Random(int(p.x * 31 + p.y * 17)).random()
            made.append(_tube("night_streak", [p + fwd * (0.08 + ln * k / 4) for k in range(5)], 0.03, streak_w,
                              radii=[1.0, 0.8, 0.55, 0.35, 0.15]))
            made.append(_tube("night_streak", [q - fwd * (0.05 + ln * 0.7 * k / 4) for k in range(5)], 0.028, streak_r,
                              radii=[1.0, 0.8, 0.55, 0.35, 0.15]))
        n_veh += 1
    log(f"night rig: {n_sodium} street lamps, {n_sign} sign spills, {n_neon} neon, {n_veh} vehicles lit, {len(made)} objects")
    return made


def render_critic(out_dir):
    global VIEW_LOOK
    out_dir.mkdir(parents=True, exist_ok=True)
    views = critic_views()
    results = []
    only = [v for v in os.environ.get("CRITIC_ONLY", "").split(",") if v]  # iterate on a subset
    for name, (aw, ah), light in CRITIC:
        if only and name not in only or name not in views:
            continue
        eye, target, lens = views[name]
        look = (target[0] - eye[0], target[1] - eye[1])
        s, t = av_st(eye[0], eye[1])
        pitch = math.degrees(math.atan2(target[2] - eye[2], math.hypot(*look)))
        log(f"{name}: eye ({eye[0]:.1f}, {eye[1]:.1f}, {eye[2]:.2f}) = s {s:.1f} t {t:.2f}, lens {lens} mm, "
            f"pitch {pitch:.1f}, {light}")
        eye_camera(eye, target, lens)
        hidden = clear_corridor(eye, target) if CRITIC_PINS[name].get("clear") else []
        cfg = LIGHTING[light]
        LIGHTING_CUR.clear()
        LIGHTING_CUR.update(cfg)
        n = math.hypot(*look) or 1.0
        bx, by = -look[0] / n, -look[1] / n  # behind the camera
        b = math.radians(cfg["bearing"])  # rotate towards camera-left
        hx, hy = bx * math.cos(b) - by * math.sin(b), bx * math.sin(b) + by * math.cos(b)
        e = math.radians(cfg["elev"])
        to_sun = (hx * math.cos(e), hy * math.cos(e), math.sin(e))
        LIGHTING_CUR["to_sun"] = to_sun
        _sun_from(to_sun, cfg["energy"], cfg["color"], angle=cfg["angle"])
        _critic_world(cfg, to_sun)
        saved, rig = [], []
        undo = _warm_interiors(2.8 if light == "night" else 1.15)  # night: glowing glass shopfronts
        if light == "night":
            saved = _recolour_emission(("dr_led", "ax_led", "ax_lamp_led"), SODIUM)
            saved += _emission_scale(0.45, ("fr_atlas_office",))
            saved += _emission_scale(4.0, ("dr_sig_red",))  # signal heads bloom
            saved += _emission_scale(2.6, ("fr_atlas_signs",))  # lit fascias read hot against the black night
            rig = night_rig(eye, look)
        _compositor(cfg, bpy.context.scene.camera)
        if os.environ.get("CRITIC_NOCOMP"):
            bpy.context.scene.compositing_node_group = None
        H = int(round(CRITIC_W * ah / aw))
        path = out_dir / f"{name}.png"
        prev = VIEW_LOOK
        VIEW_LOOK = ("AgX", cfg["look"])
        try:
            exposure = _meter(out_dir / f"_meter_{name}.png", CRITIC_W, H, cfg["exposure"], METER[name],
                              0.6 if light == "night" else METER_RANGE)
            log(f"{name}: exposure {cfg['exposure']:+.2f} -> {exposure:+.2f}")
            render_still(path, CRITIC_W, H, ARGS.critic_samples, exposure=exposure)
        finally:
            VIEW_LOOK = prev
        for sock, v in saved:
            sock.default_value = v
        for fn in reversed(undo):
            fn()
        for lo in rig:
            bpy.data.objects.remove(lo)
        for o in hidden:
            o.hide_render = False
        results.append(path)
    bpy.context.scene.compositing_node_group = None
    return results


# =============================================== outskirts + canopy ===
# [outskirts] Owned by the outskirts work (props/outskirts.py, props/canopy.py). Everything here is
# flag-guarded by environment variables so the rest of the build is untouched when they are off:
#   OUTSKIRTS=0|1|auto   city ring beyond the plate edge -> outskirts.glb (eager layer). auto (default):
#                        on for full builds, off for --crop builds (set OUTSKIRTS=1 to force it on a crop).
#   OUTSKIRTS_CROP=x0,y0,x1,y1   build only this part of the ring (fast iteration), no apron unless
#                        OUTSKIRTS_APRON=1.
#   CANOPY_DENSE=0|1     extra street rows / groves of the plate's own trees (default 1).
# Hooks: build_ground (earth block floor, lake bands), build_street_life (densify_canopy), main
# (build_outskirts, export_outskirts, outskirts_manifest).
CANOPY_DENSE = os.environ.get("CANOPY_DENSE", "1") != "0"
CANOPY_MAX_EXTRA = 1600  # cap on trees added to the plate (props layer; each <= 2.9k tris, LODs in lods.glb)
CANOPY_GAP = 5.5  # no new tree this close to another tree


def outskirts_on():
    flag = os.environ.get("OUTSKIRTS", "auto")
    return flag == "1" or (flag == "auto" and CROP is None)


def outskirts_earth_floor(default):
    """The earth block under the plate was a diorama plinth; with the ring around it, keep it a thin
    under-floor below the sunken lakes and drains (its sides sit under the ring's ground)."""
    return DRAIN_Z - 0.7 if outskirts_on() else default


def outskirts_lake_bands(lake_geom):
    """Depth bands from the unclipped lakes (props/outskirts.extend_lakes), so deep water carries on
    across the plate edge instead of a shallow stripe along the seam."""
    if not outskirts_on() or lake_geom.is_empty:
        return lake_geom.buffer(-14.0), lake_geom.buffer(-5.0)
    from props import outskirts as osk

    full = unary_union(osk.extend_lakes(DATA, outskirts_extent()))
    return full.buffer(-14.0).intersection(lake_geom), full.buffer(-5.0).intersection(lake_geom)


def outskirts_lake_banks(lake_geom):
    """Sandy lake banks; with the ring on, no bank wall along the plate edge where the lake carries on."""
    if not outskirts_on():
        prism_sides("sand_shore", lake_geom, LAKE_Z - 0.1, 0.0, inward=True)
        return
    edge = outskirts_extent().exterior.buffer(0.05)
    for ring in rings_of(lake_geom):
        for a, b in zip(ring, ring[1:]):
            if math.dist(a, b) < 1e-3 or contains_xy(edge, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2):
                continue
            ACC.face("sand_shore", [(b[0], b[1], LAKE_Z - 0.1), (a[0], a[1], LAKE_Z - 0.1), (a[0], a[1], 0.0), (b[0], b[1], 0.0)])


def outskirts_extent():
    ext = DATA["extent"]
    return sbox(ext["xmin"], ext["ymin"], ext["xmax"], ext["ymax"])


def build_outskirts(world, work):
    """props/outskirts.py: the city ring beyond the plate edge, layer "outskirts"."""
    if not outskirts_on():
        return
    from types import SimpleNamespace

    from props import canopy
    from props import outskirts as osk

    t0 = time.time()
    canopy.materials(kit, work)
    canopy.register(SOURCES)
    clip = None
    if os.environ.get("OUTSKIRTS_CROP"):
        clip = sbox(*(float(v) for v in os.environ["OUTSKIRTS_CROP"].split(",")))
    ctx = SimpleNamespace(
        data=DATA, extent=outskirts_extent(), clip=clip, clip_apron=os.environ.get("OUTSKIRTS_APRON") == "1",
        face=lambda mat, pts, uvs=None: ACC.face(mat, pts, uvs), fill=flat_fill, walls=prism_sides, box=acc_box,
        facade=facade_band, put=put, log=log, work=work,
        palette=[(n, w) for n, _, w in PALETTE], styles=FACADE_STYLES, roofs=ROOFS,
        foot_w=lambda cls: FOOT_W.get(cls, 0.0), path_classes=PATH_CLASSES, big=BIG, marked=MARKED,
        z={"road": ROAD_Z, "sidewalk": SIDEWALK_Z, "foot": FOOT_Z, "mark": MARK_Z, "lake": LAKE_Z, "park": PARK_Z},
        floor_h=FLOOR_H, parapet_h=PARAPET_H, bay_w=BAY_W, tile_bays=FACADE_TILE_BAYS, tile_h=FACADE_TILE_H,
        deck=(DECK_Z0, DECK_Z1), pillar_step=PILLAR_STEP,
    )
    with kit.layer("outskirts"):
        try:
            stats = osk.build(kit, ctx)
        except Exception:  # the ring is dressing: never let it stop the district
            log(f"outskirts failed:\n{traceback.format_exc()}")
            return
    log(f"outskirts {stats} in {time.time() - t0:.1f}s")


OUTSKIRTS_TEX_MAX = 512


def export_outskirts(out_dir, infos):
    """Write outskirts.glb (after every other layer: textures are capped in place). Returns eager ids."""
    if not outskirts_on() or not view_layer_objs(["outskirts"]):
        return []
    strip_bevels(["outskirts"])
    slim_materials(["outskirts"], max_px=OUTSKIRTS_TEX_MAX)
    infos["outskirts"] = export_layers(out_dir / "outskirts.glb", ["outskirts"])
    return ["outskirts"]


def outskirts_manifest(manifest):
    """Ring extent for the map camera / fog (three.js frame), next to the plate bounds."""
    if "outskirts" not in [layer["id"] for layer in manifest["layers"]]:
        return
    from props import outskirts as osk

    minx, miny, maxx, maxy = outskirts_extent().buffer(osk.RING_W, join_style="mitre").bounds
    manifest["outskirts"] = {"minX": round(minx, 1), "maxX": round(maxx, 1), "minZ": round(-maxy, 1),
                             "maxZ": round(-miny, 1), "apron": osk.APRON_W}
    for layer in manifest["layers"]:
        if layer["id"] == "outskirts":
            layer["clip"] = False  # lies outside the plate bounds: the viewer must not clip it


SEAM_CLEAR = 6.0  # lake dressing (reeds, debris, hyacinth) this close to the plate edge would line the seam


def outskirts_street_life(world, bidx, avoid, counts):
    outskirts_seam_cleanup(world)
    densify_canopy(world, bidx, avoid, counts)


def outskirts_seam_cleanup(world):
    """With the ring on, the lake carries on past the plate edge: drop the reeds, debris and hyacinth
    mats that build_street_life strung along that edge (it is not a shore any more)."""
    if not outskirts_on() or world.lakes.is_empty:
        return
    edge = outskirts_extent().exterior.buffer(SEAM_CLEAR)
    zone = edge.intersection(world.lakes.buffer(3.0))
    if zone.is_empty:
        return
    shapely.prepare(zone)
    dropped = 0
    for key in ("reeds", "debris"):
        keep = [(lay, m) for lay, m in PLACED.get(key, ()) if not contains_xy(zone, m.translation.x, m.translation.y)]
        dropped += len(PLACED.get(key, ())) - len(keep)
        if key in PLACED:
            PLACED[key] = keep
    for (lay, mat), (verts, faces, loops) in list(ACC.data.items()):
        if mat != "hyacinth":
            continue
        nv, nf, nl, pos = [], [], [], 0
        for f in faces:
            uv = loops[pos:pos + len(f)]
            pos += len(f)
            cx = sum(verts[i][0] for i in f) / len(f)
            cy = sum(verts[i][1] for i in f) / len(f)
            if contains_xy(zone, cx, cy):
                dropped += 1
                continue
            base = len(nv)
            nv += [verts[i] for i in f]
            nf.append(tuple(range(base, base + len(f))))
            nl += uv
        ACC.data[(lay, mat)] = (nv, nf, nl)
    log(f"outskirts seam cleanup: dropped {dropped} reeds/debris/hyacinth pieces along the plate edge")


def densify_canopy(world, bidx, avoid, counts):
    """Lusher plate: tree rows on the major roads (which had none), the missing side of side streets,
    and extra groves in yards and parks, through the existing tree() instancing (props layer, LODs)."""
    if not CANOPY_DENSE:
        return
    from props import canopy

    t0 = time.time()
    crng = random.Random(2611)
    have = defaultdict(list)
    for key, placed in PLACED.items():
        if key.startswith("tree_") and not key.startswith("tree_shrub") and not key.startswith("tree_bougain"):
            for _, m in placed:
                x, y = m.translation.x, m.translation.y
                have[(int(x // 10), int(y // 10))].append((x, y))

    def roomy(x, y, gap=CANOPY_GAP):
        gx, gy = int(x // 10), int(y // 10)
        return not any((px - x) ** 2 + (py - y) ** 2 < gap * gap for i in (-1, 0, 1) for k in (-1, 0, 1)
                       for px, py in have.get((gx + i, gy + k), ()))

    added = defaultdict(int)

    def plant(x, y, species, z, label, gap=CANOPY_GAP):
        if sum(added.values()) >= CANOPY_MAX_EXTRA or not roomy(x, y, gap):
            return
        if contains_xy(world.asphalt_geom, x, y) or contains_xy(world.lakes, x, y) or contains_xy(avoid, x, y):
            return
        if not free_spot(world, bidx, x, y, 0.6) or on_avenue(x, y):
            return
        if any(contains_xy(zone, x, y) for zone in LANDMARK_CLEAR):
            return  # tree() would refuse it too: landmark plots and their sightlines stay clear
        tree(x, y, canopy.height(species, crng), canopy.PLATE_KIND[species], z=z)
        have[(int(x // 10), int(y // 10))].append((x, y))
        added[label] += 1

    # 1. major roads: a rain-tree / gulmohar / tabebuia run on both footpaths
    walkable = unary_union([world.footpath, world.ground]) if not world.footpath.is_empty else world.ground
    shapely.prepare(walkable)
    for r in world.big:
        if r.get("avenue"):
            continue
        run = canopy.road_species(crng)
        off = r["w"] / 2 + foot_w(r) * 0.55
        for x, y, _ in canopy.row_points(r["line"], off, 11.0, crng):
            if contains_xy(world.footpath, x, y):
                plant(x, y, canopy.street_pick(run, crng), FOOT_Z, "major_row")
    # 2. side streets: both kerbs, ~12 m
    for r in world.asphalt:
        if r["cls"] not in SIDE_STREETS or r.get("avenue"):
            continue
        run = canopy.road_species(crng)
        for x, y, _ in canopy.row_points(r["line"], r["w"] / 2 + 0.9, 12.0, crng):
            if contains_xy(walkable, x, y):
                plant(x, y, canopy.street_pick(run, crng), SIDEWALK_Z, "side_row")
    # 3. park groves, off the park paths
    paths = []
    for mat in ("park_path", "sand"):
        bm = kit.BMS.get(("district", mat))
        if bm is not None:
            paths += [Polygon([(v.co.x, v.co.y) for v in f.verts]).buffer(0) for f in bm.faces if len(f.verts) >= 3]
    path_geom = unary_union(paths).buffer(1.6) if paths else Polygon()
    for poly in get_parts(world.park_union):
        if poly.geom_type != "Polygon" or poly.area < 400:
            continue
        lawn = poly.buffer(-4.0).difference(path_geom)
        minx, miny, maxx, maxy = lawn.bounds if not lawn.is_empty else (0, 0, 0, 0)
        target, tries = int(lawn.area / 120), 0
        while target > 0 and tries < target * 10:
            tries += 1
            x, y = crng.uniform(minx, maxx), crng.uniform(miny, maxy)
            if contains_xy(lawn, x, y):
                before = added["park_grove"]
                plant(x, y, canopy.pick(crng, canopy.YARD_MIX), PARK_Z, "park_grove", gap=4.8)
                target -= added["park_grove"] - before or 0.25
    # 4. yard groves in the open ground left between plots
    g = world.ground
    minx, miny, maxx, maxy = g.bounds
    target, tries = int(g.area / 520), 0
    while target > 0 and tries < target * 8 and sum(added.values()) < CANOPY_MAX_EXTRA:
        tries += 1
        x, y = crng.uniform(minx, maxx), crng.uniform(miny, maxy)
        if contains_xy(g, x, y) and free_spot(world, bidx, x, y, 1.6):
            before = added["yard_grove"]
            plant(x, y, canopy.pick(crng, canopy.YARD_MIX), 0.0, "yard_grove")
            target -= added["yard_grove"] - before
    for k, v in added.items():
        counts[f"canopy_{k}"] = v
    log(f"densify_canopy {dict(added)} in {time.time() - t0:.1f}s")


# ================================================================= main ===
def landmark_entry(lm, spawns):
    return {
        "id": lm["id"], "name": lm["name"], "tagline": lm["tagline"],
        "x": round(lm["x"], 2), "z": round(-lm["y"], 2),
        "height": layer_height(f"landmark-{lm['id']}"),
        "view": view_direction(lm["rot"], 0.0 if lm["on_avenue"] else -0.35),
        "url": f"/indiranagar/landmark-{lm['id']}.glb", "render": f"/indiranagar/render-{lm['id']}.webp",
        **({"spawn": {"x": spawns[lm["id"]]["x"], "z": round(-spawns[lm["id"]]["y"], 2),
                      "yaw": spawns[lm["id"]]["yaw"], "pitch": spawns[lm["id"]]["pitch"]}}
           if lm["id"] in spawns else {}),
    }


def hotspot_entry(lm):
    """Manifest hotspot: the module's local gate point carried through the placement (scale, rotation)."""
    meta = HOTSPOTS[lm["id"]]
    # The module's gate sits inside its footprint (forecourt in front), and the walk collider is the whole
    # footprint, so the player can only reach the plot's front edge: keep the gate's lateral offset, but
    # put the marker on that edge, 0.3 m out, like the offices' plot entrances.
    ex = meta["entrance"][0]
    ey = -lm["footprint"][1] / lm["scale"] / 2 - 0.3
    r = math.radians(lm["rot"])
    wx = lm["x"] + lm["scale"] * (ex * math.cos(r) - ey * math.sin(r))
    wy = lm["y"] + lm["scale"] * (ex * math.sin(r) + ey * math.cos(r))
    return {
        "id": meta["id"], "kind": "hotspot", "name": lm["name"], "tagline": lm["tagline"],
        "category": meta["category"],
        "x": round(lm["x"], 2), "z": round(-lm["y"], 2),
        "height": layer_height(f"landmark-{lm['id']}"),
        "entrance": [round(wx, 2), round(-wy, 2)], "radius": meta["radius"],
        "view": view_direction(lm["rot"], 0.0),
        "url": f"/indiranagar/landmark-{lm['id']}.glb",
    }


def main():
    global ARGS, DATA, CROP, LANDMARK_SCALE
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--osm", default="~/indiranagar/osm/district.json")
    parser.add_argument("--out", default="~/indiranagar/out")
    parser.add_argument("--work", default="~/indiranagar/work/district")
    parser.add_argument("--web", action="store_true", help="web LOD; export GLBs + manifest")
    parser.add_argument("--render", default="none",
                        help="comma list of none|top|hero|close|street|critic|all (all = top,hero,close,street)")
    parser.add_argument("--critic-out", default=None, help="folder for --render critic (default <work>/critic)")
    parser.add_argument("--critic-samples", type=int, default=160)
    parser.add_argument("--crop", default=None, help="x0,y0,x1,y1 in metres")
    parser.add_argument("--landmark-scale", type=float, default=None, help="override LANDMARK_SCALE (default 3)")
    parser.add_argument("--samples", type=int, default=192)
    parser.add_argument("--size", type=int, default=2000)
    parser.add_argument("--save-blend", action="store_true")
    ARGS = parser.parse_args(argv)
    if ARGS.landmark_scale is not None:
        LANDMARK_SCALE = ARGS.landmark_scale
    out_dir = Path(ARGS.out).expanduser()
    work = Path(ARGS.work).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    if ARGS.crop:
        CROP = tuple(float(v) for v in ARGS.crop.split(","))
    DATA = json.loads(Path(ARGS.osm).expanduser().read_text())
    t0 = time.time()

    kit.reset()
    kit.WEB = ARGS.web
    build_materials(work)
    init_sources()
    world = World(DATA)
    bidx = building_index(world)
    log(f"loaded: {len(world.roads)} roads, {len(world.buildings)} buildings, {len(world.parks)} parks")

    plan_avenue(world)
    build_ground(world)
    build_avenue_road(world)
    build_markings(world)
    build_metro(world)
    landmarks = place_landmarks(world, bidx)
    build_frontages(world)
    place_temples(world, bidx)
    pick_half_built(world)
    build_buildings(world)
    build_parks(world)
    build_street_life(world, bidx)
    dress_avenue_life(world)
    build_avenue_extras(world)
    build_outskirts(world, work)  # [outskirts] city ring beyond the plate edge (OUTSKIRTS)
    if ARGS.web:
        web_dapple(work)  # baked sun flecks under the avenue crowns (web shadow maps are too coarse)
    if AV and "info" in AV:
        AV["spawns"] = avenue_spawns()

    build_sources()
    acc_objs = ACC.build()
    made = kit.finalize()
    instantiate(made)
    log(f"scene built in {time.time() - t0:.0f}s ({len(acc_objs) + len(made)} merged objects)")

    if ARGS.web:
        has_avenue = bool(view_layer_objs(["avenue"]))
        strip_bevels(["district", "props", "avenue"])
        cap_images(["district"], DISTRICT_TEX_MAX, DISTRICT_TEX_KEEP)
        infos = {"district": export_layers(out_dir / "district.glb", ["district"])}
        for lm in landmarks:
            infos[f"landmark-{lm['id']}"] = export_layers(out_dir / f"landmark-{lm['id']}.glb", [f"landmark-{lm['id']}"])
        if has_avenue:
            slim_materials(["avenue"], max_px=AVENUE_TEX_MAX)
            infos["avenue"] = export_layers(out_dir / "avenue.glb", ["avenue"])
        slim_materials(["props"])  # last: shared materials/images are modified in place
        infos["props"] = export_layers(out_dir / "props.glb", ["props"])
        eager = ["district", "props"] + (["avenue"] if has_avenue else [])
        eager += export_outskirts(out_dir, infos)  # [outskirts] outskirts.glb, after the shared textures are done
        sizes = {k: infos[k]["mb"] for k in eager}
        log(f"eager GLBs {sum(sizes.values()):.2f} MB {sizes}")
        minx, miny, maxx, maxy = world.rect.bounds
        spawns = AV.get("spawns", {})
        manifest = {
            "version": 1,
            "coords": "three.js: x = east, y = up, z = -north; metres; origin lat 12.9770 lon 77.6415",
            "origin": DATA["origin"],
            "bounds": {"minX": round(minx, 1), "maxX": round(maxx, 1), "minZ": round(-maxy, 1), "maxZ": round(-miny, 1)},
            "layers": [{"id": k, "url": f"/indiranagar/{k}.glb", "eager": True} for k in eager],
            "landmarks": [landmark_entry(lm, spawns) for lm in landmarks if not lm["hotspot"]],
            "hotspots": [hotspot_entry(lm) for lm in landmarks if lm["hotspot"]],
            "stations": [{"id": s["id"], "name": s["name"], "x": s["xy"][0], "z": -s["xy"][1]} for s in DATA["metro"]["stations"]],
        }
        if AV and "info" in AV:  # the showpiece street as built, for a "walk 100 Feet Road" spawn
            line = AV["centre"].simplify(0.2)
            c, fw, lv = AV["c"], AV["fw"], AV["levels"]
            kerb_w = AV["mod"].KERB_W
            manifest["avenue"] = {
                "name": DATA["avenue"]["name"],
                "polyline": [[round(x, 2), round(-y, 2)] for x, y in line.coords],  # built (filleted) centreline
                "length": AV["info"]["length"],
                "width": AV["road"]["width"], "median_w": AV["median"], "foot_w": fw,
                # lateral offsets from the centreline (metres, both sides)
                "offsets": {"median": round(AV["median"] / 2, 3), "kerb": round(c, 3),
                            "footpath_inner": round(c + kerb_w, 3), "footpath_centre": round(c + (kerb_w + fw) / 2, 3),
                            "footpath_outer": round(c + fw, 3), "building_line": round(c + fw, 3)},
                "footpath_offsets": [round(c + kerb_w, 3), round(c + fw, 3)],
                "levels": {"road": round(lv["road"], 3), "footpath": round(lv["footpath"], 3), "median": round(lv["median"], 3)},
                "offices": [{"id": o["id"], "side": "east" if o["side"] > 0 else "west", "s": round(o["s"], 1)}
                            for o in AV["offices"] if not o["hotspot"]],
            }
            (out_dir / "avenue_colliders.json").write_text(json.dumps(avenue_colliders(world), separators=(",", ":")))
        outskirts_manifest(manifest)  # [outskirts] ring bounds; its layer is not clipped to the plate
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
        (work / "export_stats.json").write_text(json.dumps(infos, indent=2))
        log(f"wrote manifest + {len(infos)} GLBs")
    if ARGS.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(work / ("district_web.blend" if ARGS.web else "district.blend")))
    if ARGS.render != "none":
        for p in render_views(world, work):
            log(f"rendered {p}")
    (work / "district_log.txt").write_text("\n".join(LOG))
    log(f"DONE in {time.time() - t0:.0f}s")


main()
