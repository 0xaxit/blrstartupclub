"""Cheap tree crowns for the outskirts ring, and the street-canopy planner that densifies the plate's trees.

Outskirts crowns (instanced by district.py through SOURCES / put, layer "outskirts"):
    from props import canopy
    canopy.materials(kit, work)               # once
    canopy.register(SOURCES)                  # adds "canopy_<species>_<tier>_<v>" builders
    canopy.key("rain", "near", rng)           # pick a source key; place it with put(key, x, y, rot, z, scale)

  Each crown is REF_H (10 m) tall at scale 1, with its base at z = 0. Lumps are subdivided icosahedra
  (80 triangles each, neighbouring faces < 35 degrees apart so district.instantiate's auto-smooth keeps
  them round) carrying the painted light in vertex colour (glTF COLOR_0: light top, cool shaded
  underside) multiplied by a near-white leaf-dab texture. Material names contain "canopy", so the web
  toon shader gives them the wrapped foliage light.
    tier "near": 2 lumps + a 6-sided trunk (~172 triangles); edge of the plate to NEAR metres out
    tier "far":  1 lump, no trunk (80 triangles); the rest of the ring

Street canopy planner (pure geometry, used by district.densify_canopy on the plate):
    canopy.road_species(rng)                  # the species run a street is planted with
    canopy.row_points(line, half_w, spacing, rng)  # (x, y, side) kerb points on both sides
    canopy.STREET_MIX / YARD_MIX              # weights for plate street rows and yard groves

Frame: metres, x east, y north, z up; crowns sit on z = 0 at the local origin.
"""

import math
import random

import bpy
import numpy as np

REF_H = 10.0
VARIANTS = 1  # rotation + scale vary them; each variant is one more draw call
TIERS = ("near", "far")
MAT = "canopy_crown"  # "canopy" -> foliage shading in components/indiranagar/toon-materials.ts
BARK = "canopy_bark"
COLOR_ATTR = "Col"
DAB_PX = 128
DAB_TILE = 3.0  # metres per leaf-dab repeat

# crown silhouettes, all for a REF_H tree: (crown radius, crown base height, squash, lumps spread)
SHAPES = {
    "rain": (0.46, 0.42, 0.62, 0.42),  # wide low umbrella
    "gulmohar": (0.42, 0.45, 0.6, 0.4),  # flat flame umbrella
    "tabebuia": (0.3, 0.42, 0.85, 0.3),  # rounded pink ball
    "neem": (0.32, 0.38, 0.95, 0.28),  # upright oval
    "mango": (0.36, 0.25, 0.8, 0.3),  # dense dark dome, low fork
}
# (light top, mid, shaded underside) sRGB; a second green mixes in for gulmohar / tabebuia
TONES = {  # olive, like the plate's leaf-card trees (props/trees.py *_TONES_D) seen from the map camera
    "rain": (("#A9B868", "#6E8E4C", "#3E5A3E"), ("#B2BE6E", "#779551", "#435E40")),
    "neem": (("#B5C470", "#7A9A50", "#46623F"), ("#ADBF6A", "#72944D", "#42603E")),
    "mango": (("#8FA45C", "#56763F", "#2F4A34"), ("#97A962", "#5D7C43", "#334E36")),
    "gulmohar": (("#F6A268", "#D9643F", "#9A3F38"), ("#F8AE70", "#DE6E45", "#A2463C")),
    "tabebuia": (("#F7CFE0", "#E39DBE", "#A97497"), ("#F9D8E6", "#E8A9C7", "#AF7D9E")),
}
GREEN_MIX = {"gulmohar": 0.5, "tabebuia": 0.3}  # share of a flowering crown that is still green leaf (flowers sit on top)
TRUNK = "#6E5A4A"

# plate street rows: the reference reads as rain-tree avenues with flame and pink accents
STREET_MIX = (("rain", 56), ("gulmohar", 14), ("tabebuia", 12), ("neem", 18))
YARD_MIX = (("rain", 34), ("neem", 26), ("mango", 18), ("gulmohar", 12), ("tabebuia", 10))
RUN_SHARE = 0.78  # share of a street's trees that belong to its species run
# canopy species -> props/trees.py species (district.tree kinds)
PLATE_KIND = {"rain": "rain", "gulmohar": "gulmohar", "tabebuia": "pink", "neem": "neem", "mango": "mango"}


def _lin(hex_str):
    h = hex_str.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


# ------------------------------------------------------------ materials ---
def _dab_image(work):
    """Near-white leaf dabs (vertex colour carries the hue): soft clumps with darker gaps."""
    name = "canopy_dabs"
    if name in bpy.data.images:
        return bpy.data.images[name]
    from props import ghibli

    rng = np.random.default_rng(31)
    n = DAB_PX
    img = np.full((n, n), 0.9, dtype=np.float32)
    yy, xx = np.mgrid[0:n, 0:n]
    for _ in range(260):
        cx, cy = rng.uniform(0, n, 2)
        r = rng.uniform(3.0, 8.0)
        dx = np.minimum(np.abs(xx - cx), n - np.abs(xx - cx))  # tileable
        dy = np.minimum(np.abs(yy - cy), n - np.abs(yy - cy))
        d = np.sqrt(dx * dx + dy * dy) / r
        blob = np.clip(1.0 - d, 0, 1) ** 0.7
        img = np.maximum(img, 0.9 + 0.1 * blob * rng.uniform(0.6, 1.0))
        img -= 0.05 * np.clip(1.0 - np.abs(d - 1.05) * 6, 0, 1)  # dark rim between dabs
    img += 0.03 * (ghibli.value_noise(n, 32, 5) - 0.5)
    return ghibli.save_image(name, np.clip(img, 0.6, 1.0), work)


def materials(kit, work):
    """canopy_crown (dab texture x COLOR_0) and canopy_bark. Idempotent."""
    if MAT not in kit.MATS:
        mat = bpy.data.materials.new(MAT)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = _dab_image(work)
        vcol = nt.nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = COLOR_ATTR
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs["A"])
        nt.links.new(vcol.outputs["Color"], mix.inputs["B"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.95
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Specular IOR Level"].default_value = 0.2
        kit.MATS[MAT] = mat
        kit.TILE[MAT] = DAB_TILE
    if BARK not in kit.MATS:
        kit.flat(BARK, TRUNK, rough=0.9)
    return kit.MATS[MAT]


# ------------------------------------------------------------- geometry ---
def _icosphere():
    """Unit icosphere, one subdivision: 42 vertices, 80 triangles (outward CCW)."""
    t = (1 + math.sqrt(5)) / 2
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
             (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    verts = [tuple(c / math.sqrt(1 + t * t) for c in v) for v in verts]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
             (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    cache = {}

    def mid(a, b):
        k = (min(a, b), max(a, b))
        if k not in cache:
            p = [(verts[a][i] + verts[b][i]) / 2 for i in range(3)]
            n = math.sqrt(sum(c * c for c in p))
            verts.append(tuple(c / n for c in p))
            cache[k] = len(verts) - 1
        return cache[k]

    out = []
    for a, b, c in faces:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return verts, out


ICO = _icosphere()


def _shade(tones, z_rel, side, rng):
    """Painted light on a crown vertex: z_rel in [-1, 1] within its lump, side = outwardness 0..1."""
    top, midc, low = (np.array(_lin(c)) for c in tones)
    if z_rel > 0.25:
        c = midc + (top - midc) * min(1.0, (z_rel - 0.25) / 0.6)
    else:
        c = low + (midc - low) * max(0.0, (z_rel + 0.7) / 0.95)
    c = c * (0.82 + 0.18 * side)  # crevices between lumps sit darker
    return [float(v) * rng.uniform(0.93, 1.07) for v in c]


def build(kit, species, tier="far", variant=0):
    """One crown at the local origin, REF_H tall (see module docstring)."""
    rng = random.Random(f"{species}/{tier}/{variant}")  # str seeds are stable across runs (hash() is not)
    radius, base, squash, spread = SHAPES[species]
    tone_sets = TONES[species]
    green = GREEN_MIX.get(species, 0.0)
    n_lumps = 2 if tier == "near" else 1
    top_z = REF_H
    verts, faces, cols = [], [], []
    iv, ifaces = ICO
    lumps = []
    for k in range(n_lumps):
        if n_lumps == 1:
            r = radius * REF_H
            cx = cy = 0.0
        else:
            ang = rng.uniform(0, math.tau) + k * math.pi
            off = spread * REF_H * 0.42
            cx, cy = math.cos(ang) * off, math.sin(ang) * off
            r = radius * REF_H * rng.uniform(0.78, 0.9)
        rz = r * squash
        cz = top_z - rz
        lumps.append((cx, cy, cz, r, rz))
    crown_c = (sum(lm[0] for lm in lumps) / len(lumps), sum(lm[1] for lm in lumps) / len(lumps))
    for k, (cx, cy, cz, r, rz) in enumerate(lumps):
        i0 = len(verts)
        tones = tone_sets[rng.randrange(len(tone_sets))]
        for x, y, z in iv:
            j = 1.0 + rng.uniform(-0.07, 0.07)
            px, py, pz = cx + x * r * j, cy + y * r * j, cz + z * rz * j
            verts.append((px, py, max(pz, base * REF_H * 0.85)))
            side = min(1.0, math.hypot(px - crown_c[0], py - crown_c[1]) / (r * 1.1) + 0.25 + max(z, 0) * 0.5)
            t = tones
            if green:  # flower clusters cap the crown in soft patches; leaf below and between them
                patch = 0.32 * math.sin(3.1 * x + 1.7 * y + k) + 0.22 * math.sin(4.3 * y - 2.2 * x + 2 * k)
                if z + patch < (green - 0.5) * 1.6:
                    t = TONES["rain"][1]
            cols.append(_shade(t, z, side, rng))
        faces += [(a + i0, b + i0, c + i0) for a, b, c in ifaces]
    mat_ids = [0] * len(faces)
    if tier == "near":  # short 6-sided trunk up into the crown (no caps: never seen)
        i0 = len(verts)
        tr = 0.032 * REF_H
        th = base * REF_H + 0.6
        for zz in (0.0, th):
            for s in range(6):
                a = s / 6 * math.tau
                k = 1.0 if zz == 0.0 else 0.75
                verts.append((math.cos(a) * tr * k, math.sin(a) * tr * k, zz))
                cols.append(_lin(TRUNK))
        for s in range(6):
            a, b = i0 + s, i0 + (s + 1) % 6
            faces += [(a, b, b + 6), (a, b + 6, a + 6)]
            mat_ids += [1, 1]
    mesh = bpy.data.meshes.new(f"canopy_{species}_{tier}_{variant}")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(kit.MATS[MAT])
    mesh.materials.append(kit.MATS[BARK])
    mesh.polygons.foreach_set("material_index", mat_ids)
    attr = mesh.color_attributes.new(COLOR_ATTR, "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", [c for rgb in cols for c in (*rgb, 1.0)])
    uv = mesh.uv_layers.new(name="UVMap")
    loops = []
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            x, y, z = mesh.vertices[mesh.loops[li].vertex_index].co
            loops += [(x + 0.37 * z) / DAB_TILE, (y + 0.61 * z) / DAB_TILE]
    uv.data.foreach_set("uv", loops)
    mesh.validate()
    m = kit.xf()
    mesh.transform(m)
    return kit.link(bpy.data.objects.new(mesh.name, mesh))


def key(species, tier, rng):
    return f"canopy_{species}_{tier}_{rng.randrange(VARIANTS)}"


def register(sources):
    for sp in SHAPES:
        for tier in TIERS:
            for v in range(VARIANTS):
                sources[f"canopy_{sp}_{tier}_{v}"] = lambda k, sp=sp, tier=tier, v=v: build(k, sp, tier, v)


def pick(rng, mix):
    return rng.choices([m[0] for m in mix], weights=[m[1] for m in mix])[0]


# --------------------------------------------------------- street rows ---
def road_species(rng):
    """The species run a street is planted with (most of its trees; the rest come from STREET_MIX)."""
    return pick(rng, STREET_MIX)


def street_pick(run, rng):
    return run if rng.random() < RUN_SHARE else pick(rng, STREET_MIX)


def height(species, rng, far=False):
    lo, hi = {"rain": (9.5, 14.0), "gulmohar": (7.5, 10.5), "tabebuia": (7.0, 9.5), "neem": (8.0, 12.0),
              "mango": (6.5, 9.5)}[species]
    h = rng.uniform(lo, hi)
    return h * (1.08 if far else 1.0)


def row_points(line, offset, spacing, rng, both=True, start=None):
    """Kerb points `offset` metres either side of a road centreline, every ~spacing metres, staggered."""
    length = line.length
    s = start if start is not None else rng.uniform(1.0, spacing)
    out = []
    flip = 1
    while s < length:
        p = line.interpolate(s)
        q = line.interpolate(min(length, s + 0.5))
        r = line.interpolate(max(0.0, s - 0.5))
        dx, dy = q.x - r.x, q.y - r.y
        n = math.hypot(dx, dy) or 1.0
        dx, dy = dx / n, dy / n
        sides = (-1, 1) if both else (flip,)
        for side in sides:
            stagger = 0.0 if not both or side < 0 else spacing * 0.5
            if stagger:
                pp = line.interpolate(min(length, s + stagger))
                out.append((pp.x - dy * offset * side, pp.y + dx * offset * side, side))
            else:
                out.append((p.x - dy * offset * side, p.y + dx * offset * side, side))
        flip = -flip
        s += spacing * rng.uniform(0.88, 1.12)
    return out
