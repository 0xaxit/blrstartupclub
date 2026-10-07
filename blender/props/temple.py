"""South Indian (Dravidian) temple prop — roadside shrine, neighbourhood temple, walled temple.

    build(kit, variant="small" | "medium" | "large")   # optional seed: "medium:7" or seed=7

Local frame: plot centre at origin, ground z = 0, entrance facing −y.

  small   ≈ 3×3 m roadside shrine, 2-tier vimana, ~6 m
  medium  ≈ 6×8 m shrine as in the reference: plinth, plastered sanctum with arched door,
          steps, garland, teal cornice, 3-tier vimana of miniature shrines and painted
          figures, barrel (sala) roof with gable kirtimukhas and 5 kalasams, rangoli; ~11 m
  large   ≈ 12×16 m walled temple: striped compound wall, 5-tier entrance gopuram,
          medium sanctum, flag-post, bali peetham, two corner shrines; ~18 m

Ornament is procedural and repeated (kuta / sala / panjara miniature shrines, extruded
horseshoe kudu arches, low-poly figures); fine sculpture is baked into a painted-relief
atlas (blender/signs/temple/temple_atlas.png + normal map, see temple.html). Seeded
randomness varies palette roles, figure colours/poses and niche art per instance.
"""

import math
import random

import bpy
from mathutils import Vector

FOOTPRINTS = {"small": (3.0, 3.0), "medium": (6.0, 8.0), "large": (12.0, 16.0)}
FOOTPRINT = FOOTPRINTS["medium"]

# Atlas regions in pixels (x, y from top-left, w, h) — keep in sync with temple.html.
ATLAS_PX = 2048
REGIONS = {
    "frieze": (0, 0, 2048, 256, 8),
    "lotus": (0, 256, 2048, 128, 16),
    "kuduband": (0, 384, 2048, 128, 16),
    "scales": (0, 512, 1024, 1024, 1),
    "niches": (1024, 512, 1024, 512, 4),
    "gable": (1024, 1024, 512, 512, 1),
    "stripes": (1536, 1024, 512, 256, 4),
    "pilaster": (1536, 1280, 512, 256, 4),
    "stone": (1024, 1536, 512, 512, 1),
    "sanctum": (1536, 1536, 512, 512, 1),
    "granite": (0, 1536, 1024, 512, 4),
}

SHRINE = {
    "small": {
        "bw": 2.0, "bd": 2.0, "cy": 0.35, "plinth": 0.4, "wall_top": 2.35, "door_w": 0.8,
        "spring": 1.55, "bay_w": 1.25, "alcove": 0.9, "cornice": 0.4, "steps": 3, "tread": 0.18,
        "tiers": [(2.05, 2.05, 0.95), (1.45, 1.2, 0.85)], "ud": 0.3,
        "roof": (1.4, 0.95, 0.85), "kalasam": (3, 0.45), "slot": 0.5,
        "rangoli": (1.05, -1.25, 0.55),
    },
    "medium": {
        "bw": 4.4, "bd": 4.4, "cy": 0.8, "plinth": 0.6, "wall_top": 3.7, "door_w": 1.3,
        "spring": 2.35, "bay_w": 2.3, "alcove": 1.9, "cornice": 0.55, "steps": 4, "tread": 0.28,
        "tiers": [(4.45, 4.45, 1.35), (3.6, 3.3, 1.25), (2.8, 2.3, 1.15)], "ud": 0.4,
        "roof": (2.7, 1.75, 1.55), "kalasam": (5, 0.75), "slot": 0.62,
        "rangoli": (1.5, -3.2, 1.6),
    },
}

GOPURAM = {
    "w": 5.6, "d": 3.0, "cy": -5.95, "plinth": 0.5, "wall_top": 5.0, "pass_w": 2.0, "pass_h": 3.7,
    "cornice": 0.5,
    "tiers": [(5.3, 2.9, 1.9), (4.7, 2.6, 1.85), (4.1, 2.3, 1.8), (3.5, 2.0, 1.75), (2.95, 1.7, 1.7)],
    "ud": 0.4, "proj": 0.14, "roof": (2.9, 1.35, 2.2), "kalasam": (7, 1.0), "slot": 0.7,
}

PALETTES = (
    {"body": "temple_cream", "roof": "temple_pink", "trim": "temple_teal", "core": "temple_sky"},
    {"body": "temple_sky", "roof": "temple_pink", "trim": "temple_teal", "core": "temple_cream"},
    {"body": "temple_pinkpale", "roof": "temple_teal", "trim": "temple_sky", "core": "temple_cream"},
    {"body": "temple_cream", "roof": "temple_ochre", "trim": "temple_teal", "core": "temple_pinkpale"},
)
PILASTERS = ("temple_pink", "temple_teal", "temple_ochre", "temple_sky")
SKINS = ("temple_skin_peach", "temple_skin_blue", "temple_skin_green", "temple_skin_white", "temple_skin_peach")
CLOTHS = ("temple_pink", "temple_ochre", "temple_red", "temple_teal", "temple_purple")

KALASAM = [(0.30, 0.0), (0.34, 0.05), (0.2, 0.12), (0.42, 0.3), (0.36, 0.44), (0.14, 0.52),
           (0.24, 0.58), (0.08, 0.66), (0.15, 0.72), (0.05, 0.8), (0.0, 1.0)]


# ------------------------------------------------------------------ materials ---
def _materials(kit):
    kit.textured("temple_plaster", "plastered_wall_02", 2.0, tint="#EEE7DA", normal_strength=0.7)
    kit.textured("temple_plinth", "plastered_wall_02", 2.0, tint="#DCD5C9", normal_strength=0.8)
    kit.textured("temple_cornice", "plastered_wall_02", 2.0, tint="#A6D0CF", normal_strength=0.6)
    kit.textured("temple_granite", "brushed_concrete", 1.5, tint="#E4DED4", normal_strength=0.9)
    kit.textured("temple_wallstone", "plastered_wall_02", 2.0, tint="#F2ECE0", normal_strength=0.6)
    for name, col, rough in (
        ("temple_pink", "#D9766A", 0.75), ("temple_pinkpale", "#E8A398", 0.75),
        ("temple_red", "#B24A40", 0.7), ("temple_teal", "#5AAEB6", 0.7), ("temple_sky", "#8CCBD0", 0.75),
        ("temple_cream", "#EFE2C4", 0.8), ("temple_ochre", "#D6A043", 0.7), ("temple_purple", "#8C6BB0", 0.7),
        ("temple_skin_peach", "#E5AE8A", 0.6), ("temple_skin_blue", "#6A9CD2", 0.6),
        ("temple_skin_green", "#84BA90", 0.6), ("temple_skin_white", "#F1E9DA", 0.6),
        ("temple_dark", "#34241F", 0.9), ("temple_wood", "#5B3920", 0.6),
        ("temple_marigold", "#F29A0E", 0.8), ("temple_marigold2", "#F7C21C", 0.8),
        ("temple_leaf", "#4F7A2C", 0.7),
    ):
        kit.flat(name, col, rough=rough)
    kit.flat("temple_gold", "#D9A640", rough=0.28, metal=0.9)
    atlas = bpy.data.materials.get("temple_atlas")
    if atlas is None:
        atlas = bpy.data.materials.new("temple_atlas")
        atlas.use_nodes = True
        nt = atlas.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        col = nt.nodes.new("ShaderNodeTexImage")
        col.image = bpy.data.images.load(str(kit.sign("temple_atlas.png", "temple")), check_existing=True)
        nt.links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
        nor = nt.nodes.new("ShaderNodeTexImage")
        nor.image = bpy.data.images.load(str(kit.sign("temple_atlas_nrm.png", "temple")), check_existing=True)
        nor.image.colorspace_settings.name = "Non-Color"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 1.0
        nt.links.new(nor.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        bsdf.inputs["Roughness"].default_value = 0.72
    rangoli = kit.sign("temple_rangoli.png", "temple")
    kit.image_material(rangoli, rough=0.85, coat=0.0, name="temple_rangoli")
    return atlas


# ------------------------------------------------------------ geometry helpers ---
def _ccw(pts):
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    return pts if area > 0 else list(reversed(pts))


def _prism(kit, mat, pts, y0, y1):
    """Prism from a 2D profile in the local x–z plane, extruded along y from y0 to y1."""
    pts = _ccw(pts)
    bm = kit.bm_for(mat)
    m = kit.xf()
    front = [bm.verts.new(m @ Vector((u, y0, v))) for u, v in pts]
    back = [bm.verts.new(m @ Vector((u, y1, v))) for u, v in pts]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], back[i], back[j], front[j]))


def _prism_x(kit, mat, pts_yz, x0, x1):
    """Prism from a profile in the local y–z plane, extruded along x from x0 to x1."""
    with kit.at(rot_deg=90):
        _prism(kit, mat, pts_yz, -x1, -x0)


def _lathe(kit, mat, cx, cy, z0, prof, segs=8, rot=0.0):
    """Surface of revolution from [(r, z), ...] (bottom to top); zero radii become poles."""
    bm = kit.bm_for(mat)
    m = kit.xf()
    angles = [rot + 2 * math.pi * k / segs for k in range(segs)]
    rings = []
    for r, z in prof:
        if r < 1e-5:
            rings.append([bm.verts.new(m @ Vector((cx, cy, z0 + z)))] * segs)
        else:
            rings.append([bm.verts.new(m @ Vector((cx + r * math.cos(a), cy + r * math.sin(a), z0 + z)))
                          for a in angles])
    for lo, hi in zip(rings, rings[1:]):
        for k in range(segs):
            q = (k + 1) % segs
            face = []
            for v in (lo[k], lo[q], hi[q], hi[k]):
                if v not in face:
                    face.append(v)
            if len(face) >= 3:
                bm.faces.new(face)
    if prof[0][0] > 1e-5:
        bm.faces.new(list(reversed(rings[0])))
    if prof[-1][0] > 1e-5:
        bm.faces.new(rings[-1])


def _kudu_pts(cx, cz, radius, thick=0.32, spike=0.45, n=11):
    """Horseshoe (kudu) arch outline with a flame spike at the crown, in the x–z plane."""
    inner = radius * (1 - thick)
    a0, a1 = math.radians(-38), math.radians(218)
    outer = []
    for i in range(n):
        a = a0 + (a1 - a0) * i / (n - 1)
        rad = radius * (1 + spike) if i == n // 2 else radius
        outer.append((cx + rad * math.cos(a), cz + rad * math.sin(a)))
    ring = [(cx + inner * math.cos(a1 + (a0 - a1) * i / (n - 1)), cz + inner * math.sin(a1 + (a0 - a1) * i / (n - 1)))
            for i in range(n)]
    return outer + ring


class Atlas:
    """Accumulates textured quads/polygons (UVs into temple_atlas regions) into one object."""

    def __init__(self, kit, material):
        self.kit = kit
        self.material = material
        self.verts, self.faces, self.uvs = [], [], []

    @staticmethod
    def uv(region, u, v):
        x, y, w, h, _ = REGIONS[region]
        pad = 1.5
        px = x + pad + u * (w - 2 * pad)
        py = y + pad + (1 - v) * (h - 2 * pad)
        return (px / ATLAS_PX, 1 - py / ATLAS_PX)

    def poly(self, pts, region, uvs):
        m = self.kit.xf()
        base = len(self.verts)
        self.verts.extend(m @ Vector(p) for p in pts)
        self.faces.append(tuple(range(base, base + len(pts))))
        self.uvs.append([self.uv(region, u, v) for u, v in uvs])

    def quad(self, a, b, z0, z1, region, u0=0.0, u1=1.0, v0=0.0, v1=1.0, offset=0.006):
        """Upright quad from a to b (local x, y) facing (b − a) × z, like kit.decal."""
        a, b = Vector((*a, 0)), Vector((*b, 0))
        n = (b - a).cross(Vector((0, 0, 1))).normalized() * offset
        pts = [(a + n).to_tuple()[:2] + (z0,), (b + n).to_tuple()[:2] + (z0,),
               (b + n).to_tuple()[:2] + (z1,), (a + n).to_tuple()[:2] + (z1,)]
        self.poly(pts, region, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def band(self, a, b, z0, z1, region, rng, cell_len=None, offset=0.006, sequential=False):
        """Split a wall run into cells of a tiled region (one cell per quad)."""
        cells = REGIONS[region][4]
        length = math.dist(a, b)
        if length < 0.05:
            return
        cell_len = cell_len or (z1 - z0)
        k = max(1, round(length / cell_len))
        start = rng.randrange(cells)
        for i in range(k):
            t0, t1 = i / k, (i + 1) / k
            pa = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            pb = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            c = (start + i) % cells if sequential else rng.randrange(cells)
            self.quad(pa, pb, z0, z1, region, c / cells, (c + 1) / cells, offset=offset)

    def flush(self, name):
        if not self.faces:
            return None
        inv = self.kit.xf().inverted()
        verts = [(inv @ v).to_tuple() for v in self.verts]
        obj = self.kit.mesh_object(name, verts, self.faces, self.material, uvs=self.uvs)
        self.verts, self.faces, self.uvs = [], [], []
        return obj


def _rect_sides(x0, y0, x1, y1):
    """CCW sides (a, b) of an axis-aligned rectangle; outward normal = (b − a) × z."""
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]


class Ctx:
    def __init__(self, kit, atlas, rng):
        self.kit = kit
        self.A = atlas
        self.rng = rng
        self.pal = rng.choice(PALETTES)

    def skin(self):
        return self.rng.choice(SKINS)

    def cloth(self):
        return self.rng.choice(CLOTHS)

    def pil(self):
        return self.rng.choice(PILASTERS)


# ------------------------------------------------------------------- figures ---
def _figure(c, x, y, z, height, sit=None):
    """Low-poly painted deity facing −y: pedestal, garment, torso, arms, head, crown."""
    kit, rng = c.kit, c.rng
    h = height
    skin, cloth = c.skin(), c.cloth()
    sit = rng.random() < 0.25 if sit is None else sit
    four = rng.random() < 0.55
    kit.box(rng.choice(("temple_pink", "temple_gold", "temple_red")), x - 0.16 * h, y - 0.1 * h, z,
            x + 0.16 * h, y + 0.1 * h, z + 0.05 * h)
    base = z + 0.05 * h
    if sit:
        kit.sphere(cloth, x, y, base + 0.08 * h, 0.2 * h, segs=8, rings=4, scale=(1.0, 0.55, 0.45))
        waist = base + 0.12 * h
    else:
        m = _mt(x, y, base + 0.22 * h, sy=0.75)
        kit.cone(cloth, m, 0.14 * h, 0.085 * h, 0.44 * h, segs=6)
        waist = base + 0.44 * h
    kit.cone(skin, _mt(x, y, waist + 0.13 * h, sy=0.7), 0.075 * h, 0.115 * h, 0.26 * h, segs=6)
    kit.box("temple_gold", x - 0.085 * h, y - 0.07 * h, waist - 0.01 * h, x + 0.085 * h, y + 0.05 * h, waist + 0.03 * h)
    sh = waist + 0.24 * h
    arm_w = 0.05 * h
    for s in (-1, 1):
        elbow = (x + s * 0.17 * h, y - 0.02 * h, sh - 0.15 * h)
        kit.segment(skin, (x + s * 0.1 * h, y, sh), elbow, arm_w, arm_w)
        hand = (x + s * 0.13 * h, y - 0.1 * h, sh - 0.2 * h) if s < 0 else (x + s * 0.2 * h, y - 0.05 * h, sh - 0.02 * h)
        kit.segment(skin, elbow, hand, arm_w, arm_w)
        if four:
            up = (x + s * 0.22 * h, y + 0.02 * h, sh + 0.14 * h)
            kit.segment(skin, (x + s * 0.09 * h, y + 0.02 * h, sh - 0.02 * h), up, arm_w * 0.9, arm_w * 0.9)
            if s < 0:
                kit.cyl("temple_gold", up[0], up[1] - 0.02 * h, up[2] + 0.05 * h, 0.05 * h, 0.02 * h, segs=8, axis="Y")
            else:
                kit.sphere("temple_skin_white", up[0], up[1], up[2] + 0.04 * h, 0.035 * h, segs=5, rings=3)
    kit.sphere(skin, x, y - 0.01 * h, sh + 0.08 * h, 0.07 * h, segs=6, rings=4, scale=(1, 0.95, 1.1))
    kit.cone("temple_gold", _mt(x, y, sh + 0.2 * h), 0.058 * h, 0.012 * h, 0.14 * h, segs=5)


def _nandi(c, x, y, z, s, rot=0.0):
    """Recumbent bull / lion guardian (cream), facing −y then rotated."""
    kit = c.kit
    mat = c.rng.choice(("temple_skin_white", "temple_cream"))
    with kit.at(x, y, rot, z=z):
        kit.box("temple_pink", -0.2 * s, -0.36 * s, 0, 0.2 * s, 0.36 * s, 0.06 * s)
        kit.sphere(mat, 0, 0.04 * s, 0.2 * s, 0.3 * s, segs=8, rings=5, scale=(0.55, 1.0, 0.55))
        kit.sphere(mat, 0, 0.06 * s, 0.34 * s, 0.1 * s, segs=6, rings=4)
        kit.sphere(mat, 0, -0.26 * s, 0.38 * s, 0.11 * s, segs=6, rings=4, scale=(0.9, 1.2, 1.0))
        for side in (-1, 1):
            kit.segment("temple_skin_white", (side * 0.05 * s, -0.25 * s, 0.46 * s), (side * 0.12 * s, -0.25 * s, 0.56 * s),
                        0.03 * s, 0.03 * s)
        kit.cyl("temple_red", 0, -0.2 * s, 0.26 * s, 0.07 * s, 0.03 * s, segs=6, axis="Y")


def _mt(x, y, z, sy=1.0):
    from mathutils import Matrix

    return Matrix.Translation((x, y, z)) @ Matrix.Diagonal((1.0, sy, 1.0, 1.0))


# ---------------------------------------------------------- miniature shrines ---
def _kudu(c, cx, y0, cz, radius, mat, depth=0.08, face=True):
    kit = c.kit
    _prism(kit, mat, _kudu_pts(cx, cz, radius), y0, y0 + depth)
    if face:
        kit.cyl("temple_pink", cx, y0 + depth, cz, radius * 0.7, 0.03, segs=8, axis="Y")
        kit.sphere("temple_gold", cx, y0 + depth * 0.6, cz - radius * 0.05, radius * 0.24, segs=6, rings=4,
                   scale=(1, 0.6, 1.2))


def _unit_body(c, x0, x1, y0, y1, z0, h):
    kit, A = c.kit, c.A
    w = x1 - x0
    pw = 0.14 * w
    kit.box("temple_pink", x0 - 0.02, y0 - 0.03, z0, x1 + 0.02, y1, z0 + 0.07 * h)
    kit.box(c.pal["body"], x0 + 0.02, y0 + 0.05, z0 + 0.07 * h, x1 - 0.02, y1, z0 + 0.62 * h)
    pil = c.pil()
    kit.box(pil, x0, y0, z0 + 0.07 * h, x0 + pw, y0 + 0.08, z0 + 0.62 * h)
    kit.box(pil, x1 - pw, y0, z0 + 0.07 * h, x1, y0 + 0.08, z0 + 0.62 * h)
    cell = c.rng.randrange(4)
    A.quad((x0 + pw, y0 + 0.05), (x1 - pw, y0 + 0.05), z0 + 0.08 * h, z0 + 0.6 * h, "niches", cell / 4, (cell + 1) / 4)
    kit.box(c.pal["trim"], x0 - 0.04, y0 - 0.07, z0 + 0.62 * h, x1 + 0.04, y1, z0 + 0.7 * h)


def _kuta(c, x0, x1, y0, y1, z0, h):
    kit = c.kit
    _unit_body(c, x0, x1, y0, y1, z0, h)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    s = min(x1 - x0, y1 - y0 + 0.1)
    zr = z0 + 0.7 * h
    kit.box(c.pal["body"], cx - 0.36 * s, cy - 0.36 * s, zr, cx + 0.36 * s, cy + 0.36 * s, zr + 0.06 * h)
    prof = [(0.5 * s, 0.0), (0.52 * s, 0.03 * h), (0.36 * s, 0.07 * h), (0.47 * s, 0.14 * h),
            (0.42 * s, 0.22 * h), (0.24 * s, 0.29 * h), (0.0, 0.32 * h)]
    _lathe(kit, c.rng.choice((c.pal["roof"], c.pal["trim"], "temple_pink")), cx, cy, zr + 0.06 * h, prof, segs=8, rot=math.pi / 8)
    _lathe(kit, "temple_gold", cx, cy, zr + 0.36 * h, [(0.07 * s, 0), (0.1 * s, 0.03 * h), (0.0, 0.12 * h)], segs=6)
    _kudu(c, cx, y0 - 0.02 + (y1 - y0) * 0.5 - 0.5 * s, zr + 0.14 * h, 0.2 * s, c.pal["trim"], face=False)


def _sala(c, x0, x1, y0, y1, z0, h):
    kit = c.kit
    _unit_body(c, x0, x1, y0, y1, z0, h)
    w = x1 - x0
    cy = (y0 + y1) / 2
    d = min(y1 - y0, 0.6)
    zr = z0 + 0.7 * h
    kit.box(c.pal["body"], x0 + 0.05, cy - d * 0.4, zr, x1 - 0.05, cy + d * 0.4, zr + 0.06 * h)
    zb = zr + 0.06 * h
    hr = 0.24 * h
    prof = [(cy + d / 2 * math.cos(math.pi * i / 8), zb + hr * math.sin(math.pi * i / 8) ** 0.8) for i in range(9)]
    _prism_x(kit, c.pal["roof"], prof, x0 + 0.03, x1 - 0.03)
    kit.box(c.pal["trim"], x0 + 0.02, cy - 0.04, zb + hr - 0.02, x1 - 0.02, cy + 0.04, zb + hr + 0.03)
    for i in range(3):
        fx = x0 + w * (0.25 + 0.25 * i)
        _lathe(kit, "temple_gold", fx, cy, zb + hr + 0.03, [(0.035, 0), (0.05, 0.03), (0.0, 0.12 * h * 0.6)], segs=6)
    _kudu(c, (x0 + x1) / 2, cy - d / 2 - 0.05, zb + 0.35 * hr, min(0.2 * w, 0.2 * h), c.pal["trim"], depth=0.1)


def _panjara(c, x0, x1, y0, y1, z0, h):
    _unit_body(c, x0, x1, y0, y1, z0, h)
    w = x1 - x0
    r = min(0.42 * w, 0.2 * h)
    _kudu(c, (x0 + x1) / 2, y0 - 0.02, z0 + 0.7 * h + r * 0.75, r, c.pal["roof"], depth=0.12)
    c.kit.box(c.pal["body"], x0 + 0.08, y0 + 0.1, z0 + 0.7 * h, x1 - 0.08, y1, z0 + 0.8 * h)


def _gap(c, x0, x1, y0, y1, z0, h):
    kit = c.kit
    cx = (x0 + x1) / 2
    kit.box("temple_pink", x0, y0, z0, x1, y1, z0 + 0.05 * h)
    _figure(c, cx, y0 + 0.12, z0 + 0.05 * h, min(0.8 * h, 2.2 * (x1 - x0)))
    kit.box(c.pal["trim"], x0 - 0.02, y0 + 0.06, z0 + 0.64 * h, x1 + 0.02, y1, z0 + 0.7 * h)


UNITS = {"kuta": (_kuta, 1.0), "sala": (_sala, 1.8), "panjara": (_panjara, 0.85), "gap": (_gap, 0.75)}


def _side(c, length, depth, prev_depth, next_depth, z0, h, slot, proj):
    """One tier face in a local frame: edge along x at y = 0, tier interior towards +y."""
    y0, y1 = -proj, depth
    a = -length / 2 + prev_depth
    b = length / 2 - next_depth
    _kuta(c, -length / 2 - proj, a, y0, y1, z0, h)
    inner = b - a
    if inner < 0.3:
        return
    m = max(1, round(inner / slot))
    if m % 2 == 0:
        m -= 1
    centre = "sala" if inner > 1.3 else "panjara"
    outward = ["gap", "panjara", "gap", "kuta", "gap", "panjara", "gap", "sala"]
    half = outward[: (m - 1) // 2]
    kinds = [*reversed(half), centre, *half]
    weights = [UNITS[k][1] for k in kinds]
    scale = inner / sum(weights)
    x = a
    for kind, wgt in zip(kinds, weights):
        w = wgt * scale
        UNITS[kind][0](c, x + 0.015, x + w - 0.015, y0, y1, z0, h)
        x += w
        if x < b - 0.05 and c.rng.random() < 0.7:
            _figure(c, x, y0 - 0.1, z0 + 0.07 * h, 0.7 * h)


def _vimana(c, tiers, z0, ud, slot, proj=0.0, base_mat="temple_cornice"):
    """Stepped pyramid of tiers [(w, d, h)], centred on the local origin. Returns (w, d, z_top)."""
    kit, A, rng = c.kit, c.A, c.rng
    z = z0
    for i, (w, d, h) in enumerate(tiers):
        if i + 1 < len(tiers):
            cw, cd = tiers[i + 1][0], tiers[i + 1][1]
        else:
            cw, cd = w - 2 * ud, d - 2 * ud
        dx, dy = (w - cw) / 2, (d - cd) / 2
        band = 0.13
        kit.box(base_mat, -w / 2 - 0.06, -d / 2 - 0.06, z, w / 2 + 0.06, d / 2 + 0.06, z + band)
        for a, b in _rect_sides(-w / 2 - 0.06, -d / 2 - 0.06, w / 2 + 0.06, d / 2 + 0.06):
            A.band(a, b, z, z + band, "lotus", rng, cell_len=2 * band, sequential=True)
        zt = z + band
        th = h - band
        kit.box(c.pal["core"], -cw / 2, -cd / 2, zt, cw / 2, cd / 2, z + h)
        for a, b in _rect_sides(-cw / 2, -cd / 2, cw / 2, cd / 2):
            A.band(a, b, zt, zt + 0.62 * th, "frieze", rng)
            A.band(a, b, zt + 0.62 * th, z + h, "kuduband", rng, sequential=True)
        kit.box(c.pal["trim"], -cw / 2 - 0.05, -cd / 2 - 0.05, z + h - 0.07, cw / 2 + 0.05, cd / 2 + 0.05, z + h)
        sides = ((0, -d / 2, 0, w, dy, dx), (w / 2, 0, 90, d, dx, dy), (0, d / 2, 180, w, dy, dx), (-w / 2, 0, 270, d, dx, dy))
        for ox, oy, rot, length, depth, other in sides:
            with kit.at(ox, oy, rot):
                _side(c, length, depth, other, other, zt, th, slot, proj)
        z += h
    return tiers[-1][0] - 2 * 0.0, tiers[-1][1], z


def _wagon_roof(c, length, depth, height, z0, kalasams, kal_h):
    """Barrel (sala) shikhara along x with scale tiles, gable kirtimukhas, crests and kalasams."""
    kit, A = c.kit, c.A
    L, D, H = length, depth, height
    kit.box(c.pal["trim"], -L / 2 + 0.1, -D / 2 + 0.05, z0, L / 2 - 0.1, D / 2 - 0.05, z0 + 0.06)
    zb = z0 + 0.06
    griva = 0.18 * H
    kit.box(c.pal["core"], -L / 2 + 0.2, -D / 2 + 0.12, zb, L / 2 - 0.2, D / 2 - 0.12, zb + griva)
    for a, b in _rect_sides(-L / 2 + 0.2, -D / 2 + 0.12, L / 2 - 0.2, D / 2 - 0.12):
        A.band(a, b, zb, zb + griva, "kuduband", c.rng, sequential=True)
    zr = zb + griva
    kit.box(c.pal["trim"], -L / 2, -D / 2 - 0.04, zr, L / 2, D / 2 + 0.04, zr + 0.07)
    zr += 0.07
    Hb = H - griva - 0.13
    n = 14
    prof = [(-D / 2, 0.0)]
    for i in range(n + 1):
        phi = math.pi * i / n
        prof.append((-D / 2 * math.cos(phi), 0.12 * Hb + 0.88 * Hb * math.sin(phi) ** 0.85))
    prof.append((D / 2, 0.0))
    # barrel skin (scale tiles), UV by arc length
    arc = [0.0]
    for p, q in zip(prof, prof[1:]):
        arc.append(arc[-1] + math.dist(p, q))
    tile = max(L, arc[-1]) * 1.02
    x0, x1 = -L / 2, L / 2
    for i in range(len(prof) - 1):
        (ya, za), (yb, zb2) = prof[i], prof[i + 1]
        pts = [(x0, ya, zr + za), (x1, ya, zr + za), (x1, yb, zr + zb2), (x0, yb, zr + zb2)]
        A.poly(pts, "scales", [(0, arc[i] / tile), (L / tile, arc[i] / tile), (L / tile, arc[i + 1] / tile),
                               (0, arc[i + 1] / tile)])
    # gable ends: painted kirtimukha arch
    for side in (-1, 1):
        ring = prof if side < 0 else list(reversed(prof))
        pts = [(side * L / 2, y, zr + z) for y, z in ring]
        uvs = [((D / 2 - y) / D if side < 0 else (y + D / 2) / D, z / Hb) for y, z in ring]
        A.poly(pts, "gable", uvs)
        # horseshoe gable frame (mahanasi) with flame crest
        outer = [(y * 1.16, z * 1.1) for y, z in prof[1:-1]]
        mid = len(outer) // 2
        outer[mid] = (0.0, Hb * 1.1 + 0.28 * Hb)
        outer = [(-D / 2 * 1.16, 0.0), *outer, (D / 2 * 1.16, 0.0)]
        frame = [(y, zr + z) for y, z in outer] + [(y, zr + z) for y, z in reversed(prof)]
        xa = side * L / 2
        _prism_x(kit, c.pal["trim"], frame, min(xa - side * 0.03, xa + side * 0.12), max(xa - side * 0.03, xa + side * 0.12))
        # curling makara crests at the ridge ends
        ztop = zr + Hb
        s = Hb
        chain = [(0.0, 0.0), (0.06, 0.18), (0.2, 0.3), (0.34, 0.26), (0.38, 0.14), (0.3, 0.08)]
        for (u0, v0), (u1, v1) in zip(chain, chain[1:]):
            kit.segment(c.pal["trim"], (xa + side * u0 * s, 0, ztop + v0 * s), (xa + side * u1 * s, 0, ztop + v1 * s),
                        0.08 * s, 0.14 * s)
    # central kudu arches on the long faces
    for rot in (0, 180):
        with kit.at(rot_deg=rot):
            r = 0.3 * Hb
            _kudu(c, 0, -D / 2 - 0.1, zr + 0.36 * Hb, r, c.pal["trim"], depth=0.14)
            for sx in (-1, 1):
                _kudu(c, sx * L * 0.3, -D / 2 - 0.04, zr + 0.2 * Hb, r * 0.55, c.pal["trim"], depth=0.1, face=False)
    # ridge + kalasams
    ztop = zr + Hb
    kit.box(c.pal["trim"], -L / 2, -0.12, ztop - 0.04, L / 2, 0.12, ztop + 0.08)
    kit.box("temple_gold", -L / 2 + 0.05, -0.1, ztop + 0.08, L / 2 - 0.05, 0.1, ztop + 0.11)
    for k in range(kalasams):
        kx = (k - (kalasams - 1) / 2) * (L * 0.8 / max(kalasams - 1, 1))
        prof_k = [(r * kal_h * 0.36, z * kal_h) for r, z in KALASAM]
        _lathe(kit, "temple_gold", kx, 0, ztop + 0.11, prof_k, segs=10)
    return ztop + 0.11 + kal_h


# ------------------------------------------------------------------ sanctum ---
def _garland(c, pts, spacing, radius):
    kit = c.kit
    mats = ("temple_marigold", "temple_marigold2")
    acc = 0.0
    k = 0
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        while acc < seg:
            t = acc / seg
            p = [a[i] + (b[i] - a[i]) * t for i in range(3)]
            kit.sphere(mats[k % 2], *p, radius, segs=6, rings=4)
            k += 1
            acc += spacing
        acc -= seg


def _swag(p0, p1, sag, n=10):
    return [(p0[0] + (p1[0] - p0[0]) * i / n, p0[1] + (p1[1] - p0[1]) * i / n,
             p0[2] + (p1[2] - p0[2]) * i / n - sag * 4 * (i / n) * (1 - i / n)) for i in range(n + 1)]


def _sanctum(c, S):
    """Plinth, plastered cella with arched door + alcove, steps, cornice, garland. Returns vimana base z."""
    kit, A, rng = c.kit, c.A, c.rng
    bw, bd, cy = S["bw"], S["bd"], S["cy"]
    x0, x1, y0, y1 = -bw / 2, bw / 2, cy - bd / 2, cy + bd / 2
    P, top = S["plinth"], S["wall_top"]
    bay = S["bay_w"] / 2
    bayf = y0 - 0.15 * P / 0.6
    dw = S["door_w"] / 2
    spring = S["spring"]
    arch_top = spring + dw
    # moulded plinth (adhishthana)
    mould = [(0.0, 0.14, 0.32), (0.14, 0.3, 0.24), (0.3, 0.4, 0.3), (0.4, 0.52, 0.16), (0.52, 0.6, 0.22), (0.6, 0.66, 0.1)]
    for z_a, z_b, o in mould:
        za, zb = z_a * P / 0.6, min(z_b * P / 0.6, P + 0.04)
        o *= P / 0.6
        kit.box("temple_plinth", x0 - o, y0 - o, za, x1 + o, y1 + o, zb)
        kit.box("temple_plinth", -bay - o, bayf - o, za, bay + o, y0, zb)
    # walls around the door alcove
    ab = y0 + S["alcove"]
    kit.box("temple_plaster", x0, y0, P, -dw, y1, top)
    kit.box("temple_plaster", dw, y0, P, x1, y1, top)
    kit.box("temple_plaster", -dw, ab, P, dw, y1, top)
    kit.box("temple_plaster", -dw, y0 + 0.4, arch_top, dw, ab, top)
    # projecting door bay with pilasters and the arched lintel
    kit.box("temple_plaster", -bay, bayf, P, -dw, y0, top)
    kit.box("temple_plaster", dw, bayf, P, bay, y0, top)
    arch = [(dw, spring), (dw, top), (-dw, top), (-dw, spring)]
    arch += [(-dw * math.cos(math.pi * i / 12), spring + dw * math.sin(math.pi * i / 12)) for i in range(1, 12)]
    _prism(kit, "temple_plaster", arch, bayf, y0 + 0.4)
    for px, yy in ((-bay, bayf), (bay - 0.22, bayf), (x0, y0), (x1 - 0.22, y0)):
        kit.box("temple_plaster", px - 0.02, yy - 0.04, P, px + 0.24, yy + 0.02, top - 0.05)
        kit.box("temple_plaster", px - 0.05, yy - 0.07, top - 0.3, px + 0.27, yy + 0.02, top - 0.18)
    # alcove: stone floor, sanctum wall with idol + lamps
    A.poly([(-dw, bayf, P + 0.005), (dw, bayf, P + 0.005), (dw, ab, P + 0.005), (-dw, ab, P + 0.005)], "stone",
           [(0, 0), (min(1, 2 * dw / 2.4), 0), (min(1, 2 * dw / 2.4), min(1, (ab - bayf) / 2.4)), (0, min(1, (ab - bayf) / 2.4))])
    side = min(2 * dw, arch_top - P)
    A.quad((-dw, ab), (dw, ab), P, P + side, "sanctum", offset=-0.006)
    kit.box("temple_dark", -dw, ab - 0.01, P + side, dw, ab, arch_top)
    kit.box("temple_granite", -dw - 0.05, bayf - 0.06, P, dw + 0.05, y0 + 0.4, P + 0.05)
    # door-frame moulding
    kit.box("temple_granite", -dw - 0.1, bayf - 0.03, P, -dw, bayf + 0.1, spring)
    kit.box("temple_granite", dw, bayf - 0.03, P, dw + 0.1, bayf + 0.1, spring)
    # teal cornice (kapota) following the bay
    Cn = S["cornice"]
    layers = [(0.0, 0.1, 0.08), (0.1, 0.34, 0.3), (0.34, 0.45, 0.2), (0.45, 1.0, 0.1)]
    for fa, fb, o in layers:
        za, zb = top + fa * Cn, top + fb * Cn
        o *= Cn / 0.55
        kit.box("temple_cornice", x0 - o, y0 - o, za, x1 + o, y1 + o, zb)
        kit.box("temple_cornice", -bay - 0.1 - o, bayf - o, za, bay + 0.1 + o, y0, zb)
    # steps with sloped side walls
    n, tr = S["steps"], S["tread"]
    pf = bayf - 0.32 * P / 0.6
    sw = dw + 0.12
    rise = P / n
    for i in range(n):
        kit.box("temple_granite", -sw, pf - (n - i) * tr, 0, sw, pf + 0.02, rise * (i + 1))
    ya = pf - n * tr - 0.08
    for sx in (-1, 1):
        prof = [(ya, 0.0), (pf + 0.05, 0.0), (pf + 0.05, P + 0.25 * P), (ya + 0.3 * tr, P * 0.45), (ya, P * 0.45)]
        xa = sx * sw
        _prism_x(kit, "temple_granite", prof, min(xa, xa + sx * 0.18), max(xa, xa + sx * 0.18))
    # marigold garland over the door
    if rng.random() < 0.9:
        gy = bayf - 0.08
        zg = top - 0.12
        gx = bay - 0.1
        r = 0.045 * (S["door_w"] / 1.3) ** 0.5
        drop = 0.3 * (top - P)
        _garland(c, [(-gx, gy, zg - drop), (-gx, gy, zg)] + _swag((-gx, gy, zg), (0, gy, zg - 0.05), 0.4 * dw), 2.1 * r, r)
        _garland(c, _swag((0, gy, zg - 0.05), (gx, gy, zg), 0.4 * dw) + [(gx, gy, zg - drop)], 2.1 * r, r)
    return top + Cn, (x0, y0, x1, y1)


def _shrine(c, S):
    """Full shrine: sanctum + vimana + wagon roof (+ rangoli)."""
    kit = c.kit
    zc, (x0, y0, x1, y1) = _sanctum(c, S)
    cxv, cyv = (x0 + x1) / 2, (y0 + y1) / 2
    with kit.at(cxv, cyv):
        w, d, zt = _vimana(c, S["tiers"], zc, S["ud"], S["slot"])
        L, D, H = S["roof"]
        _wagon_roof(c, L, D, H, zt, *S["kalasam"])
    if "rangoli" in S:
        rx, ry, rs = S["rangoli"]
        kit.flat_decal(kit.sign("temple_rangoli.png", "temple"), rx, ry, rs, rs, z=0.012,
                       rot_deg=c.rng.uniform(0, 45), rough=0.85)


# ------------------------------------------------------------------- large ---
def _gopuram(c, G):
    """Entrance tower: granite-faced base with a through passage, cornice, 5 tiers, wagon roof."""
    kit, A = c.kit, c.A
    w, d, cy = G["w"], G["d"], G["cy"]
    x0, x1, y0, y1 = -w / 2, w / 2, cy - d / 2, cy + d / 2
    P, top = G["plinth"], G["wall_top"]
    pw, ph = G["pass_w"] / 2, G["pass_h"]
    for za, zb, o in ((0, 0.18, 0.3), (0.18, 0.32, 0.2), (0.32, 0.5, 0.26)):
        kit.box("temple_granite", x0 - o, y0 - o, za * P / 0.5, -pw, y1 + o, zb * P / 0.5)
        kit.box("temple_granite", pw, y0 - o, za * P / 0.5, x1 + o, y1 + o, zb * P / 0.5)
    kit.box("temple_granite", -pw, y0 - 0.3, 0, pw, y1 + 0.3, 0.12)
    for sx in (-1, 1):
        kit.box("temple_plaster", min(sx * pw, sx * w / 2), y0, P, max(sx * pw, sx * w / 2), y1, top)
    kit.box("temple_plaster", -pw, y0, P + ph, pw, y1, top)
    kit.box("temple_granite", -pw - 0.12, y0 - 0.06, P + ph - 0.25, pw + 0.12, y0 + 0.05, P + ph + 0.1)
    kit.box("temple_granite", -pw - 0.12, y1 - 0.05, P + ph - 0.25, pw + 0.12, y1 + 0.06, P + ph + 0.1)
    # carved granite niches on the base faces, painted pilaster band above
    for face_y, sgn in ((y0, -1), (y1, 1)):
        for xa, xb in ((x0, -pw - 0.12), (pw + 0.12, x1)):
            a, b = ((xa, face_y), (xb, face_y)) if sgn < 0 else ((xb, face_y), (xa, face_y))
            A.band(a, b, P + 0.1, P + ph - 0.3, "granite", c.rng, cell_len=(ph - 0.4) * 0.5)
        a, b = ((x0, face_y), (x1, face_y)) if sgn < 0 else ((x1, face_y), (x0, face_y))
        A.band(a, b, P + ph + 0.15, top - 0.05, "pilaster", c.rng, cell_len=(top - P - ph - 0.2) * 0.5)
    for xa in (x0, x1):
        a, b = ((xa, y1), (xa, y0)) if xa < 0 else ((xa, y0), (xa, y1))
        A.band(a, b, P + 0.1, P + ph - 0.3, "granite", c.rng, cell_len=(ph - 0.4) * 0.5)
    # open timber doors
    for sx in (-1, 1):
        kit.box("temple_wood", sx * pw - sx * 0.12 - 0.04, y0 + 0.2, P, sx * pw - sx * 0.12 + 0.04, y0 + 0.2 + pw, P + ph - 0.3)
    A.poly([(-pw, y0, 0.125), (pw, y0, 0.125), (pw, y1, 0.125), (-pw, y1, 0.125)], "stone",
           [(0, 0), (min(1, 2 * pw / 2.4), 0), (min(1, 2 * pw / 2.4), min(1, d / 2.4)), (0, min(1, d / 2.4))])
    Cn = G["cornice"]
    for fa, fb, o in ((0, 0.2, 0.08), (0.2, 0.6, 0.28), (0.6, 1.0, 0.14)):
        kit.box("temple_cornice", x0 - o, y0 - o, top + fa * Cn, x1 + o, y1 + o, top + fb * Cn)
    with kit.at(0, cy):
        _, _, zt = _vimana(c, G["tiers"], top + Cn, G["ud"], G["slot"], proj=G["proj"])
        L, D, H = G["roof"]
        return _wagon_roof(c, L, D, H, zt, *G["kalasam"])


def _compound(c, W, D, gate_w, wall_y):
    """Kaavi-striped compound wall with teal coping; gap for the gopuram at the front."""
    kit, A, rng = c.kit, c.A, c.rng
    t, h = 0.3, 2.3
    x0, x1, y0, y1 = -W / 2, W / 2, wall_y, D / 2
    runs = [((-gate_w / 2, y0), (x0, y0)), ((x0, y0), (x0, y1)), ((x0, y1), (x1, y1)), ((x1, y1), (x1, y0)),
            ((x1, y0), (gate_w / 2, y0))]
    for (ax, ay), (bx, by) in runs:
        lo_x, hi_x = sorted((ax, bx))
        lo_y, hi_y = sorted((ay, by))
        kit.box("temple_wallstone", lo_x - t / 2, lo_y - t / 2, 0, hi_x + t / 2, hi_y + t / 2, h)
        kit.box("temple_cornice", lo_x - t / 2 - 0.06, lo_y - t / 2 - 0.06, h, hi_x + t / 2 + 0.06, hi_y + t / 2 + 0.06, h + 0.12)
        kit.box("temple_plinth", lo_x - t / 2 - 0.05, lo_y - t / 2 - 0.05, 0, hi_x + t / 2 + 0.05, hi_y + t / 2 + 0.05, 0.3)
        # outward normal is (b − a) × z for a CCW (seen from above) run; stripes on both faces
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        nx, ny = dy / ln * t / 2, -dx / ln * t / 2
        # runs go clockwise seen from above, so (b − a) × z points into the courtyard
        outer = ((bx - nx, by - ny), (ax - nx, ay - ny))
        inner = ((ax + nx, ay + ny), (bx + nx, by + ny))
        for a, b in (outer, inner):
            A.band(a, b, 0.3, h - 0.02, "stripes", rng, cell_len=0.5, sequential=True)
    # courtyard paving (granite tiles)
    tile = 2.4
    xs = [x0 + t / 2 + i * tile for i in range(int((W - t) / tile) + 1)] + [x1 - t / 2]
    ys = [y0 + t / 2 + i * tile for i in range(int((y1 - y0 - t) / tile) + 1)] + [y1 - t / 2]
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            if xb - xa < 0.01 or yb - ya < 0.01:
                continue
            A.poly([(xa, ya, 0.008), (xb, ya, 0.008), (xb, yb, 0.008), (xa, yb, 0.008)], "stone",
                   [(0, 0), ((xb - xa) / tile, 0), ((xb - xa) / tile, (yb - ya) / tile), (0, (yb - ya) / tile)])


def _flagpost(c, x, y):
    kit = c.kit
    kit.box("temple_granite", x - 0.6, y - 0.6, 0, x + 0.6, y + 0.6, 0.35)
    kit.box("temple_granite", x - 0.45, y - 0.45, 0.35, x + 0.45, y + 0.45, 0.8)
    kit.cyl("temple_gold", x, y, 0.8, 0.14, 6.2, segs=10, r_top=0.09)
    for k in range(9):
        kit.cyl("temple_gold", x, y, 1.2 + k * 0.62, 0.17 - k * 0.007, 0.07, segs=10)
    kit.box("temple_gold", x - 0.5, y - 0.06, 6.7, x + 0.5, y + 0.06, 6.8)
    for sx in (-0.4, 0.0, 0.4):
        _lathe(kit, "temple_gold", x + sx, y, 6.8, [(0.05, 0), (0.08, 0.06), (0.0, 0.25)], segs=6)
    _lathe(kit, "temple_gold", x, y, 7.0, [(r * 0.35, z * 0.55) for r, z in KALASAM], segs=8)


def _bali_peetham(c, x, y):
    kit = c.kit
    kit.box("temple_granite", x - 0.5, y - 0.5, 0, x + 0.5, y + 0.5, 0.3)
    _lathe(kit, "temple_pink", x, y, 0.3, [(0.4, 0), (0.45, 0.1), (0.25, 0.25), (0.35, 0.4), (0.2, 0.55), (0.0, 0.6)],
           segs=12)
    _lathe(kit, "temple_gold", x, y, 0.88, [(0.05, 0), (0.08, 0.05), (0.0, 0.15)], segs=6)


def _large(c):
    kit = c.kit
    _compound(c, 11.8, 15.8, GOPURAM["w"] - 0.2, -5.9)
    _gopuram(c, GOPURAM)
    with kit.at(0, 2.9):
        _shrine(c, {**SHRINE["medium"], "rangoli": (0.0, -2.9, 1.2)})
    _flagpost(c, 0, -2.05)
    _bali_peetham(c, 0, -0.9)
    for sx in (-1, 1):
        with kit.at(sx * 4.25, 5.55):
            _shrine(c, {k: v for k, v in SHRINE["small"].items() if k != "rangoli"})
    kit.flat_decal(kit.sign("temple_rangoli.png", "temple"), 0.0, -7.75, 0.9, 0.9, z=0.012, rot_deg=c.rng.uniform(0, 45),
                   rough=0.85)


# -------------------------------------------------------------------- entry ---
def build(kit, variant="medium", seed=None):
    """Build the temple. variant: 'small' | 'medium' | 'large', optionally suffixed ':<seed>'."""
    variant = variant or "medium"
    name, _, tail = str(variant).partition(":")
    name = name.strip().lower() or "medium"
    if name not in FOOTPRINTS:
        raise ValueError(f"temple variant must be one of {sorted(FOOTPRINTS)}, got {variant!r}")
    if seed is None:
        seed = int(tail) if tail.strip().lstrip("-").isdigit() else kit.rng.randrange(1 << 30)
    rng = random.Random(seed)
    atlas_mat = _materials(kit)
    c = Ctx(kit, Atlas(kit, atlas_mat), rng)
    if name == "large":
        _large(c)
    else:
        _shrine(c, SHRINE[name])
    c.A.flush("temple_atlas_mesh")
