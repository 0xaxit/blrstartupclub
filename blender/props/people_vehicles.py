"""People and vehicles for 100 Feet Road, Indiranagar (stylised, anatomically plausible, web-light).

Every builder works at the local origin, ground at z = 0, front toward −y:

    person(kit, seed, pose="walk")                 procedural Bengaluru pedestrian (≤ 1.9k tris; 1.49–1.88 m adults,
                                                   slim→heavyset; weight shift, head turns, pocket hands, phone calls,
                                                   carried bags; walking school kids hold a parent's hand)
        pose: walk | stand | talk | phone | phone_walk | sit
        outfits by seed: saree (pallu), salwar kameez (dupatta), kurta (m/w), jeans + tee/shirt,
        office wear, school uniforms, delivery-rider jacket, khaki (auto driver)
    scooter(kit, seed, rider=True, pillion=False)  Activa-class, 1.83 × 0.70 × 1.15 m (≤ 3k tris with rider)
    motorcycle(kit, seed, rider=True, pillion=False)  commuter 100–125 cc, 2.0 × 0.72 × 1.05 m
    auto_rickshaw(kit, seed, driver=True)          Bajaj RE-class, 2.63 × 1.30 × 1.71 m, black canvas hood
    car(kit, seed, body="hatch"|"sedan"|"suv", paint=None)
    bus(kit, seed)                                 BMTC city bus, 11.9 × 2.6 × 3.2 m
    build(kit, variant="showcase" | "people" | "vehicles" | "closeup")

`pillion` may be True (astride) or "side" (side-saddle on the left, the usual saree pillion).

Geometry is accumulated in a small `Geo` buffer (local verts, faces with a per-face colour and
material) and committed into the kit's per-material bmeshes with a face-corner colour layer
"Col" (glTF COLOR_0). Shared materials read that colour: pv_matte (people, cloth, tyres, canvas),
pv_paint (clear-coated paint; web rough 0.3 / metallic 0.3), pv_glass (tinted, alpha-blended so cabins
show), pv_gloss (lamp lenses, visors) and pv_metal (chrome, rims). Number plates are UV-mapped quads on
pv_plate, a fictional KA-registration atlas (blender/signs/people_vehicles/plates.png, make_plates.py). Dirt is vertex-colour
grime: lower bodies and tyres are pulled toward a dusty brown with a little mottling.

No brand badges or logos anywhere except the BMTC bus livery decals (official artwork in
blender/signs/street/, shared with props/street_life.py).
"""

import math
import random
from contextlib import contextmanager

import bpy
from mathutils import Matrix, Quaternion, Vector, noise

FOOTPRINT = (30.0, 22.0)
COL = "Col"
MATTE, PAINT, GLASS = "pv_matte", "pv_paint", "pv_glass"
TAU = math.tau
UP = Vector((0.0, 0.0, 1.0))
X = Vector((1.0, 0.0, 0.0))
FWD = Vector((0.0, -1.0, 0.0))

# ------------------------------------------------------------------ palette (sRGB hex) ---
SKIN = ("#D6A27A", "#C99169", "#B98058", "#A86F4A", "#96603F", "#845234", "#71452B", "#5E3923")
HAIR = ("#141011", "#1B1512", "#231A15", "#2C2019")
GREY_HAIR = ("#8E8B87", "#A7A39D", "#6F6B67")
SAREE = ("#B0164E", "#D2471B", "#5B2C83", "#0E7C6B", "#E0A31B", "#1F4E9C", "#2E7D32", "#8E1B2B", "#E26A8D",
         "#C2185B", "#00897B", "#F57C00")
BORDER = ("#D4A537", "#E8C35A", "#B71C1C", "#1B5E20", "#F2E6C8")
# street wardrobes are mid-tone and saturated (maroon, rust, mustard, bottle green, indigo, white chikan),
# not the pastel set a CG crowd defaults to (the round-4 critic read "pastel doll" figures)
KURTA_W = ("#8E1B2B", "#C2601E", "#1F4E6B", "#D9A21E", "#2E5E4E", "#B85C6E", "#F2EFE6", "#6A4C93", "#C0392B",
           "#3B3F6B", "#7FB77E", "#E6B0C8", "#1E1E22", "#9C2F5A")
KURTA_M = ("#F4F0E6", "#E8DCC0", "#CFE0EA", "#F2D8A7", "#E9E4D8", "#D9C7E8", "#BFD8C2")
SHIRT_M = ("#F4F4F0", "#DCE7F3", "#9DB9D8", "#E8DCC4", "#5C6F8F", "#8A3B3B", "#6E86A8", "#B9A38A", "#3E4F3A",
           "#F4F4F0", "#2F3A56", "#7A6A58")
TEE = ("#2F3A56", "#1E1E22", "#C9483B", "#E0B040", "#6A8F3A", "#8C8C8C", "#F2F2EE", "#3E6FB0", "#7A2E4A",
       "#1E1E22", "#B3261E", "#4F7F6F", "#5A5D63", "#23407A", "#6B2A2A")
JEANS = ("#3E5A80", "#2B3A55", "#4A5F7A", "#56708F", "#25324A")
FORMAL = ("#2B2E36", "#46484D", "#5A4E3E", "#6B6255", "#3B4250", "#B8A47E")
SHOES = ("#1B1B1B", "#E8E6E0", "#6B4A2E", "#3A3A3E", "#9A9690")
SANDAL = ("#3A2A20", "#6B4A2E", "#1F1A17", "#8C6A48")
DELIVERY = ("#E8702A", "#C9302C", "#3B8F3E", "#E58A1F")
RIDER_JACKET = ("#23252A", "#34383F", "#1F2A3D", "#4A4A3E", "#5A2E2E", "#5F6368", "#2E3B2E", "#3D3A36", "#1B1B1D")
# helmets on Bengaluru roads: mostly black and white, then greys, reds and blues; the odd yellow
HELMETS = ("#161618", "#161618", "#1D1D1F", "#2A2B2E", "#E6E6E2", "#D9D9D4", "#6F7479", "#8C9095", "#9E1E22",
           "#243F73", "#3A3F46", "#C9B27A", "#E0B21E")
BAGS = ("#1F1F22", "#2F4F7F", "#7A2E2E", "#3C5A3C", "#5A5A5E", "#6B3E26")

DARK = "#1C1D1F"
TYRE = "#1F1F1F"
RIM = "#A9ADB0"
RIM_DARK = "#4A4D50"
CHROME = "#C9CDD1"
PLASTIC = "#2A2C2E"
LAMP_RED = "#B3161B"
LENS = "#DDE4E8"
AMBER = "#E48A1C"
PLATE_W = "#ECECE4"
PLATE_Y = "#E6C229"
TINT = "#34495A"
SEAT = "#1E1B1A"

TWO_WHEELER = ("#1B1D20", "#E9E9E6", "#A51D1D", "#6F7479", "#1F3F7A", "#8A1E3A", "#C9C9C4", "#3E4A3A",
               "#5C4B3B", "#B8BCBF")
CAR_PAINT = (("#E9E9E4", 34), ("#A7ABAE", 16), ("#6B6F73", 9), ("#B3202A", 20), ("#23407A", 6), ("#17181A", 8),
             ("#6E5646", 4), ("#6D1A22", 4), ("#D9D3C4", 5), ("#2F5E4E", 2), ("#C46A1E", 2))

_LIN = {}


def lin(c):
    """sRGB hex (or an rgb tuple, passed through) -> linear rgb tuple."""
    if not isinstance(c, str):
        return tuple(c)
    got = _LIN.get(c)
    if got is None:
        h = c.lstrip("#")
        out = []
        for i in (0, 2, 4):
            v = int(h[i:i + 2], 16) / 255
            out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        got = _LIN[c] = tuple(out)
    return got


def mute(c, k):
    """sRGB hex pulled toward its own luminance by k (0 = unchanged) and a touch darker/warmer, as hex."""
    h = c.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    y = 0.3 * r + 0.59 * g + 0.11 * b
    r, g, b = (v + (y - v) * k for v in (r, g, b))
    dim = 1.0 - 0.12 * k
    r, g, b = r * dim + 4 * k, g * dim + 2 * k, b * dim
    return "#{:02X}{:02X}{:02X}".format(*(int(clamp(v, 0, 255)) for v in (r, g, b)))


def shade(c, k):
    r, g, b = lin(c)
    return (r * k, g * k, b * k)


def blend(a, b, t):
    a, b = lin(a), lin(b)
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


# ================================================================ materials ===
GLOSS, METAL, PLATE_MAT = "pv_gloss", "pv_metal", "pv_plate"
LAMP = "pv_lamp"  # emissive lamp lenses: brake lights and headlamps glow at night (vertex colour = emission)
LAMP_STRENGTH = 2.2
PV_MATS = (MATTE, PAINT, GLASS, GLOSS, METAL, LAMP)
# (name, roughness, specular, coat, coat roughness, metallic, alpha)
MAT_SPECS = (
    (MATTE, 0.8, 0.35, 0.0, 0.0, 0.0, 1.0),   # skin, cloth, tyres, canvas, plastics
    (PAINT, 0.36, 0.5, 0.55, 0.08, 0.3, 1.0),  # vehicle paint: dusty clear coat (web: rough 0.36, metallic 0.3)
    (GLASS, 0.04, 0.5, 0.0, 0.0, 0.0, 0.42),  # tinted window glass, alpha-blended (interiors show through)
    (GLOSS, 0.12, 0.6, 0.6, 0.05, 0.0, 1.0),  # lamp lenses, visors, mirrors, dash plastics
    (METAL, 0.22, 0.5, 0.0, 0.0, 1.0, 1.0),   # chrome, alloy rims, spokes, exhausts
    (LAMP, 0.15, 0.5, 0.0, 0.0, 0.0, 1.0),    # emissive lamp lenses
)
PLATE_TEX = "plates.png"


def materials(kit):
    """Vertex-colour materials shared by every person and vehicle (idempotent), plus the plate atlas."""
    for name, rough, spec, coat, coat_rough, metal, alpha in MAT_SPECS:
        if name in kit.MATS:
            continue
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        vcol = nt.nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = COL
        nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Specular IOR Level"].default_value = spec
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
        bsdf.inputs["Metallic"].default_value = metal
        if name == LAMP:
            nt.links.new(vcol.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = LAMP_STRENGTH
        if alpha < 1.0:
            bsdf.inputs["Alpha"].default_value = alpha
            for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
                try:
                    setattr(mat, attr, val)
                except (AttributeError, TypeError):
                    pass
            mat.use_backface_culling = False
        kit.MATS[name] = mat
        kit.TILE[name] = 1.0
    if PLATE_MAT not in kit.MATS:
        mat = kit.image_material(kit.sign(PLATE_TEX, "people_vehicles"), rough=0.35, coat=0.2, name=PLATE_MAT)
        kit.MATS[PLATE_MAT] = mat


# number-plate atlas cells (see blender/signs/people_vehicles/make_plates.py): (u0, v0, u1, v1), v up
def plate_cell(idx, yellow=False, two_line=False):
    if two_line:
        cols, rows, y0 = 8, (6, 7) if yellow else range(6), 0.5
        rows = list(rows)
        k = idx % (cols * len(rows))
        col, row = k % cols, rows[k // cols]
        u0, top = col / 8, y0 + row / 16
    else:
        rows = [6, 7] if yellow else list(range(6))
        k = idx % (4 * len(rows))
        col, row = k % 4, rows[k // 4]
        u0, top = col / 4, row / 16
    w = 1 / 8 if two_line else 1 / 4
    return (u0 + 0.004, 1 - top - 1 / 16 + 0.006, u0 + w - 0.004, 1 - top - 0.006)


# ================================================================ geometry ===
def newell(pts):
    n = Vector((0.0, 0.0, 0.0))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n.x += (a.y - b.y) * (a.z + b.z)
        n.y += (a.z - b.z) * (a.x + b.x)
        n.z += (a.x - b.x) * (a.y + b.y)
    return n


def perp(t, ref):
    u = ref - t * ref.dot(t)
    if u.length < 1e-6:
        u = t.orthogonal()
    return u.normalized()


def ring(c, u, v, a, b, n, p=2.0, start=0.0):
    """Superellipse ring (p = 2 ellipse, larger = boxier) around c in the (u, v) plane."""
    e = 2.0 / p
    out = []
    for k in range(n):
        t = start + k / n * TAU
        ct, st = math.cos(t), math.sin(t)
        out.append(c + u * (a * math.copysign(abs(ct) ** e, ct)) + v * (b * math.copysign(abs(st) ** e, st)))
    return out


def centroid(pts):
    s = Vector((0.0, 0.0, 0.0))
    for p in pts:
        s += p
    return s / max(1, len(pts))


class Geo:
    """Local geometry buffer: verts + faces with per-face (colour, material, grime weight)."""

    def __init__(self):
        self.verts = []
        self.faces = []
        self._xf = [Matrix.Identity(4)]
        self.grime = 1.0
        self.plates = []  # [(4 corner points, (u0, v0, u1, v1))] -> one UV-mapped pv_plate object on commit
        self.reg = 0  # registration index into the plate atlas (same number front and rear)

    @contextmanager
    def at(self, matrix):
        self._xf.append(self._xf[-1] @ matrix)
        try:
            yield
        finally:
            self._xf.pop()

    def tris(self):
        return sum(len(f[0]) - 2 for f in self.faces)

    def add(self, verts, faces, col=None, mat=MATTE, cols=None, orient=None):
        """verts in the current frame; cols: per-face (col, mat) or None to skip the face.

        orient: interior point (Vector) or callable(face centre) -> interior point; faces whose
        normal points toward it are flipped.
        """
        verts = [Vector(v) for v in verts]
        m = self._xf[-1]
        base = len(self.verts)
        self.verts.extend(m @ v for v in verts)
        for i, f in enumerate(faces):
            cm = cols[i] if cols is not None else (col, mat)
            if cm is None or cm[0] is None:
                continue
            f = tuple(f)
            if orient is not None:
                pts = [verts[j] for j in f]
                c = centroid(pts)
                ref = orient(c) if callable(orient) else Vector(orient)
                if newell(pts).dot(c - ref) < 0:
                    f = tuple(reversed(f))
            self.faces.append((tuple(base + j for j in f), lin(cm[0]), cm[1], self.grime))

    def merge(self, other, matrix=None, grime=None):
        m = self._xf[-1] @ (matrix or Matrix.Identity(4))
        base = len(self.verts)
        self.verts.extend(m @ v for v in other.verts)
        for f, c, mat, g in other.faces:
            self.faces.append((tuple(base + j for j in f), c, mat, g if grime is None else grime))
        self.plates.extend(([m @ q for q in pts], uv) for pts, uv in other.plates)

    # ------------------------------------------------------------ primitives ---
    def loft(self, rings, col=None, mat=MATTE, colfn=None, cap0=None, cap1=None, tip0=None, tip1=None,
             round0=0.0, round1=0.0, closed=True, flip=None):
        """Bridge rings (lists of points, same count). colfn(i, k, centre) -> (col, mat) | None.

        cap0/cap1: (col, mat) to close the ends (fan to the centroid, pushed out by round*, or to tip*).
        Winding is chosen by majority vote so faces point away from the ring centroids.
        """
        rings = [[Vector(p) for p in r] for r in rings]
        n, m = len(rings[0]), len(rings)
        verts = [p for r in rings for p in r]
        cents = [centroid(r) for r in rings]
        faces, cols = [], []
        kmax = n if closed else n - 1
        score = 0.0
        for i in range(m - 1):
            ref = (cents[i] + cents[i + 1]) / 2
            for k in range(kmax):
                k2 = (k + 1) % n
                f = (i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k)
                pts = [verts[j] for j in f]
                c = centroid(pts)
                nn = newell(pts)
                if nn.length > 1e-12:
                    score += 1.0 if nn.dot(c - ref) > 0 else -1.0
                faces.append(f)
                cols.append(colfn(i, k, c) if colfn else (col, mat))
        do_flip = (score < 0) if flip is None else flip
        if do_flip:
            faces = [tuple(reversed(f)) for f in faces]
        for cap, idx, tip, rnd, other in ((cap0, 0, tip0, round0, 1), (cap1, m - 1, tip1, round1, m - 2)):
            if not cap:
                continue
            c = cents[idx]
            if tip is None:
                axis = c - cents[other] if m > 1 else Vector((0, 0, 1))
                tip = c + (axis.normalized() * rnd if axis.length > 1e-9 else Vector())
            ti = len(verts)
            verts.append(Vector(tip))
            inner = cents[other] if m > 1 else c - Vector((0, 0, 1))
            for k in range(n if closed else n - 1):
                k2 = (k + 1) % n
                f = (ti, idx * n + k, idx * n + k2)
                pts = [verts[j] for j in f]
                if newell(pts).dot(centroid(pts) - inner) < 0:
                    f = (ti, idx * n + k2, idx * n + k)
                faces.append(f)
                cols.append(cap)
        self.add(verts, faces, cols=cols)

    def tube(self, pts, radii, side=X, n=6, col=None, mat=MATTE, colfn=None, p=2.0, cap0=True, cap1=True,
             round0=0.35, round1=0.35, start=0.0):
        """Tube through pts; radii scalar or (a, b) along (side-ish, other). Rounded caps by default."""
        pts = [Vector(q) for q in pts]
        rings, rr = [], []
        for i, q in enumerate(pts):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            t = t.normalized() if t.length > 1e-9 else UP
            u = perp(t, Vector(side))
            v = t.cross(u)
            r = radii[i]
            a, b = (r, r) if isinstance(r, (int, float)) else r
            rr.append(max(a, b))
            rings.append(ring(q, u, v, a, b, n, p, start))
        c0 = colfn(0, 0, pts[0]) if colfn else (col, mat)
        c1 = colfn(len(pts) - 2, 0, pts[-1]) if colfn else (col, mat)
        self.loft(rings, col, mat, colfn, cap0=c0 if cap0 else None, cap1=c1 if cap1 else None,
                  round0=rr[0] * round0, round1=rr[-1] * round1)

    def ellipsoid(self, c, r, segs=8, rings=6, col=None, mat=MATTE, deform=None, colfn=None):
        """Ellipsoid (poles on local z). deform(unit_dir) -> local point overrides the radii."""
        c = Vector(c)

        def pt(d):
            return deform(d) if deform else c + Vector((d.x * r[0], d.y * r[1], d.z * r[2]))

        verts = [pt(Vector((0, 0, -1)))]
        for i in range(1, rings):
            th = -math.pi / 2 + math.pi * i / rings
            for k in range(segs):
                a = k / segs * TAU
                verts.append(pt(Vector((math.cos(th) * math.cos(a), math.cos(th) * math.sin(a), math.sin(th)))))
        verts.append(pt(Vector((0, 0, 1))))
        top = len(verts) - 1

        def rg(i, k):
            return 1 + (i - 1) * segs + k % segs

        faces = [(0, rg(1, k + 1), rg(1, k)) for k in range(segs)]
        for i in range(1, rings - 1):
            faces += [(rg(i, k), rg(i, k + 1), rg(i + 1, k + 1), rg(i + 1, k)) for k in range(segs)]
        faces += [(rg(rings - 1, k), rg(rings - 1, k + 1), top) for k in range(segs)]
        cols = None
        if colfn:
            cols = [colfn(centroid([verts[j] for j in f])) for f in faces]
        centre = c if not deform else centroid(verts)
        self.add(verts, faces, col, mat, cols=cols, orient=centre)

    def box(self, matrix, sx, sy, sz, col, mat=MATTE, skip=()):
        verts = []
        for z in (-0.5, 0.5):
            for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
                verts.append(matrix @ Vector((x * sx, y * sy, z * sz)))
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        names = ("bottom", "top", "front", "right", "back", "left")
        faces = [f for f, nm in zip(faces, names) if nm not in skip]
        self.add(verts, faces, col, mat, orient=matrix @ Vector((0, 0, 0)))

    def cube(self, c, size, col, mat=MATTE, rot=None):
        m = Matrix.Translation(Vector(c)) @ (rot.to_4x4() if rot is not None else Matrix.Identity(4))
        self.box(m, *size, col, mat)

    def bar(self, a, b, w, h, col, mat=MATTE, up=UP, ends=True):
        a, b = Vector(a), Vector(b)
        d = b - a
        if d.length < 1e-6:
            return
        x = d.normalized()
        y = perp(x, Vector(up)).cross(x)
        z = x.cross(y)
        rot = Matrix((x, y, z)).transposed().to_4x4()
        self.box(Matrix.Translation((a + b) / 2) @ rot, d.length, w, h, col, mat, skip=() if ends else ("left", "right"))

    def disc(self, c, normal, r, n, col, mat=MATTE, a=None, b=None, up=UP):
        """Flat polygon disc (fan) facing `normal`."""
        c, normal = Vector(c), Vector(normal).normalized()
        u = perp(normal, Vector(up)).cross(normal)
        v = normal.cross(u)
        pts = ring(c, u, v, a or r, b or r, n)
        verts = [c] + pts
        faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
        self.add(verts, faces, col, mat, orient=c - normal)


def commit(kit, geo, grime=0.0, grime_top=0.7, dust="#6E5E4B", mottle=0.0, seed=0, occlusion=0.22, ramp=0.0,
           ramp_h=1.7, crease=0.0):
    """Write a Geo into the kit's bmeshes (current kit frame) with face-corner colours + grime.

    ramp darkens toward the ground (0 at ramp_h, `ramp` at z = 0: the self-shadowed legs and hems of a real
    figure); crease is a fine noise of cloth folds and wear, so garments stop reading as flat mannequin paint."""
    materials(kit)
    m = kit.xf()
    d = Vector(lin(dust))
    off = Vector((seed * 1.37, seed * 0.71, seed * 2.13))
    groups = {}
    for fi, face in enumerate(geo.faces):
        groups.setdefault(face[2], []).append(fi)
    vnz = {}
    if occlusion:  # smooth (area-weighted) vertex normal z for the painted AO term
        acc = {}
        for idx, _, mat, _ in geo.faces:
            nn = newell([geo.verts[i] for i in idx])
            for i in idx:
                acc[i] = acc.get(i, Vector((0.0, 0.0, 0.0))) + nn
        vnz = {i: (v.normalized().z if v.length > 1e-12 else 0.0) for i, v in acc.items()}
    for mat, fis in groups.items():
        bm = kit.bm_for(mat)
        layer = bm.loops.layers.float_color.get(COL) or bm.loops.layers.float_color.new(COL)
        vmap = {}
        for fi in fis:
            idx, col, _, gw = geo.faces[fi]
            vs = []
            for i in idx:
                v = vmap.get(i)
                if v is None:
                    v = bm.verts.new(m @ geo.verts[i])
                    vmap[i] = v
                vs.append(v)
            if len(set(vs)) < 3:
                continue
            try:
                f = bm.faces.new(vs)
            except ValueError:
                continue
            c0 = Vector(col)
            for loop, i in zip(f.loops, idx):
                c = c0
                if occlusion and mat != GLASS:  # painted AO: surfaces turned toward the ground read darker
                    c = c0 * (1.0 - occlusion * max(0.0, -vnz.get(i, 0.0)) ** 1.3)
                if ramp or crease:
                    p = geo.verts[i]
                    k_ = 1.0 - ramp * (1.0 - clamp(p.z / ramp_h)) ** 1.6
                    if crease:
                        k_ *= 1.0 - crease * clamp(noise.noise(p * 11.0 + off) * 1.6 + 0.2)
                    c = c * k_
                cc = c
                if grime > 0 and gw > 0:
                    p = geo.verts[i]
                    w = clamp((grime_top - p.z) / grime_top) ** 1.6
                    nz = noise.noise(p * 2.3 + off) * 0.5 + 0.5 if mottle else 0.0
                    k = clamp(grime * gw * (w + mottle * nz), 0.0, 0.8)
                    dirty = Vector((c.x * 0.55 + d.x * 0.3, c.y * 0.55 + d.y * 0.3, c.z * 0.55 + d.z * 0.3))
                    cc = c.lerp(dirty, k)
                loop[layer] = (cc.x, cc.y, cc.z, 1.0)
    if geo.plates:
        verts, faces, uvs = [], [], []
        for pts, (u0, v0, u1, v1) in geo.plates:
            faces.append(tuple(range(len(verts), len(verts) + 4)))
            verts.extend(pts)
            uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        kit.mesh_object("pv_plates", verts, faces, kit.MATS[PLATE_MAT], uvs=uvs)


def bake(kit, layers=None, sharp_deg=80.0):
    """Turn this module's pending bmeshes into smooth-shaded objects (so a later kit.finalize()
    doesn't facet them at 35°). Returns the objects."""
    made = []
    for key in [k for k in kit.BMS if k[1] in PV_MATS and (layers is None or k[0] in layers)]:
        bm = kit.BMS.pop(key)
        if not bm.faces:
            bm.free()
            continue
        mesh = bpy.data.meshes.new(f"{key[0]}__{key[1]}")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(kit.MATS[key[1]])
        obj = bpy.data.objects.new(mesh.name, mesh)
        with kit.layer(key[0]):
            kit.link(obj)
        mesh.shade_smooth()
        try:
            mesh.set_sharp_from_angle(angle=math.radians(sharp_deg))
        except (AttributeError, TypeError):
            pass
        made.append(obj)
    return made


# ================================================================ people ===
OUTFITS_F = ("saree", "salwar", "kurta_w", "jeans_w", "office_w", "school_g")
CYCLE = ("saree", "jeans_m", "salwar", "jeans_m", "kurta_w", "shirt_m", "jeans_w", "kurta_m", "office_w",
         "school_b", "delivery", "saree", "school_g", "jeans_m", "salwar", "shirt_m")
POSES = ("walk", "stand", "talk", "phone", "phone_walk", "sit")


class Spec:
    """Everything about one character that doesn't depend on the pose."""

    def __init__(self, seed, outfit=None, helmet=False, rider_role=None):
        rng = random.Random(seed * 7919 + 101)
        self.seed = seed
        o = outfit or CYCLE[seed % len(CYCLE)]
        self.outfit = o
        self.female = o in OUTFITS_F
        self.child = o.startswith("school")
        self.elder = (not self.child) and o in ("saree", "kurta_m", "shirt_m", "salwar") and rng.random() < 0.3
        if self.child:
            h = rng.uniform(1.18, 1.48)
        elif self.female:
            h = clamp(rng.gauss(1.65, 0.075), 1.52, 1.82)
        else:
            h = clamp(rng.gauss(1.77, 0.08), 1.6, 1.95)
        self.h = h
        r = rng.random()  # build: slim / average / stocky / heavyset
        self.build = (rng.uniform(0.84, 0.94) if r < 0.25 else rng.uniform(0.95, 1.06) if r < 0.65
                      else rng.uniform(1.07, 1.16) if r < 0.87 else rng.uniform(1.17, 1.3))
        self.build += (0.06 if self.elder else 0.0) - (0.1 if self.child else 0.0)
        self.head_yaw = rng.uniform(-0.35, 0.35) if rng.random() < 0.55 else 0.0
        self.helmet_open = None
        self.skin = rng.choice(SKIN)
        self.hair_col = rng.choice(GREY_HAIR) if self.elder and rng.random() < 0.7 else rng.choice(HAIR)
        self.helmet = helmet
        self.helmet_col = rng.choice(("#1D1D1D", "#1D1D1D", "#E9E9E6", "#B3261E", "#2F5DA8", "#6F7479", "#F2C200"))
        self.headk = 1.12 if self.child else 1.0
        # ----- clothes -----
        c = self.c = {}
        c["shoe"] = rng.choice(SHOES)
        c["sole"] = None
        self.sleeve = "short"  # short | long | three_q
        self.legs = "trousers"  # trousers | jeans | baggy | skin | shorts
        self.tucked = False
        self.skirt = None  # None | saree | kurta | pinafore
        self.hem = 0.0
        self.extras = set()
        if o == "saree":
            c["saree"] = rng.choice(SAREE)
            c["border"] = rng.choice(BORDER)
            c["top"] = rng.choice((c["saree"], c["border"], rng.choice(SAREE)))
            c["bottom"] = c["saree"]
            c["shoe"] = rng.choice(SANDAL)
            c["sole"] = c["shoe"]
            self.skirt, self.legs = "saree", "skin"
            self.extras |= {"pallu"}
            if rng.random() < 0.75:
                self.extras.add("bindi")
            if rng.random() < 0.3:
                self.extras.add("handbag")
        elif o == "salwar":
            c["top"] = rng.choice(KURTA_W + SAREE)
            c["bottom"] = rng.choice(("#F4F0E6", "#E8D9B0", c["top"], "#1E1E22", rng.choice(KURTA_W)))
            c["dupatta"] = rng.choice(SAREE + KURTA_W)
            c["shoe"] = rng.choice(SANDAL)
            c["sole"] = c["shoe"]
            self.skirt, self.hem, self.legs, self.sleeve = "kurta", 0.92, "baggy", "three_q"
            self.extras.add("dupatta")
            if rng.random() < 0.6:
                self.extras.add("bindi")
        elif o == "kurta_w":
            c["top"] = rng.choice(KURTA_W)
            c["bottom"] = rng.choice(("#F4F0E6", "#1E1E22", rng.choice(JEANS), "#E8D9B0"))
            c["shoe"] = rng.choice(SANDAL + ("#E8E6E0",))
            self.skirt, self.hem, self.legs, self.sleeve = "kurta", 0.75, "jeans", "three_q"
            if rng.random() < 0.6:
                self.extras.add("slingbag")
        elif o == "jeans_w":
            c["top"] = rng.choice(TEE + KURTA_W)
            c["bottom"] = rng.choice(JEANS)
            self.legs = "jeans"
            if rng.random() < 0.6:
                self.extras.add("slingbag")
        elif o == "office_w":
            c["top"] = rng.choice(("#DCE8F5", "#F4F4F0", "#E9D8E4", "#CFDCCF", "#F3E3C3", "#2F3A56"))
            c["bottom"] = rng.choice(FORMAL)
            c["shoe"] = "#1B1B1B"
            self.sleeve = rng.choice(("long", "three_q"))
            self.tucked = rng.random() < 0.5
            self.extras |= {"lanyard"} | ({"slingbag"} if rng.random() < 0.5 else set())
        elif o == "jeans_m":
            c["top"] = rng.choice(TEE)
            c["bottom"] = rng.choice(JEANS)
            self.legs = "jeans"
            if rng.random() < 0.45:
                self.extras.add("backpack")
        elif o == "shirt_m":
            c["top"] = rng.choice(SHIRT_M)
            c["bottom"] = rng.choice(FORMAL + JEANS[:2])
            c["shoe"] = rng.choice(SANDAL + ("#1B1B1B",))
            self.sleeve = rng.choice(("long", "short"))
            self.tucked = rng.random() < 0.5
            self.extras.add("collar")
            if rng.random() < 0.3:
                self.extras.add("backpack")
        elif o == "office_m":
            c["top"] = rng.choice(("#F4F4F0", "#DCE7F3", "#C9D9EA", "#E8E1EF", "#F1ECE1"))
            c["bottom"] = rng.choice(FORMAL[:5])
            c["shoe"] = "#1B1B1B"
            self.sleeve, self.tucked = "long", True
            self.extras |= {"collar", "belt"}
            if rng.random() < 0.6:
                self.extras.add("lanyard")
            if rng.random() < 0.55:
                self.extras.add("backpack")
        elif o == "kurta_m":
            c["top"] = rng.choice(KURTA_M)
            c["bottom"] = rng.choice(("#F4F0E6", "#EDE7DA", c["top"]))
            c["shoe"] = rng.choice(SANDAL)
            c["sole"] = c["shoe"]
            self.skirt, self.hem, self.legs, self.sleeve = "kurta", 0.85, "baggy", "long"
        elif o == "school_b":
            c["top"] = "#F4F4F0"
            c["bottom"] = rng.choice(("#1F2F5A", "#6B1E2B", "#2F4F3F", "#4A4F57"))
            c["shoe"] = "#141414"
            c["sock"] = "#F2F2EE"
            self.legs = rng.choice(("shorts", "trousers"))
            self.tucked = True
            self.extras |= {"backpack", "collar"}
        elif o == "school_g":
            c["top"] = "#F4F4F0"
            c["bottom"] = rng.choice(("#1F2F5A", "#6B1E2B", "#2F4F3F", "#4A4F57"))
            c["shoe"] = "#141414"
            c["sock"] = "#F2F2EE"
            self.skirt, self.hem, self.legs = "pinafore", 0.9, "skin"
            self.extras.add("backpack")
        elif o == "delivery":
            c["top"] = rng.choice(DELIVERY)
            c["bottom"] = rng.choice(JEANS + ("#2B2E36",))
            c["shoe"] = rng.choice(SHOES)
            self.sleeve, self.legs = "long", "jeans"
            self.extras |= {"jacket", "delivery_bag"}
            if not rider_role:  # on foot between drops: helmet on (open face) or carried
                if rng.random() < 0.5:
                    self.helmet, self.helmet_open = True, True
                else:
                    self.extras.add("helmet_hand")
        else:  # khaki (auto driver uniform)
            c["top"] = rng.choice(("#B59A6A", "#A88E5E", "#C2A876"))
            c["bottom"] = rng.choice(("#2B2E36", "#46484D", "#5A4E3E"))
            c["shoe"] = rng.choice(SANDAL)
            c["sole"] = c["shoe"]
            self.sleeve = rng.choice(("short", "long"))
            self.extras.add("collar")
        # ----- hair -----
        if self.female:
            if o == "saree":
                self.hair = rng.choice(("bun", "bun", "plait"))
            elif o == "school_g":
                self.hair = "plait"
            elif o == "salwar":
                self.hair = rng.choice(("plait", "bun", "ponytail", "loose"))
            else:
                self.hair = rng.choice(("ponytail", "loose", "bun", "loose"))
            if self.hair in ("bun", "plait") and rng.random() < 0.45 and o in ("saree", "salwar"):
                self.extras.add("jasmine")
        else:
            self.hair = "receding" if self.elder and rng.random() < 0.6 else rng.choice(("short", "side", "short"))
            if not self.child and rng.random() < (0.65 if self.elder else 0.4):
                self.extras.add("moustache")
            if not self.child and rng.random() < 0.15:
                self.extras.add("beard")
        if not self.child and rng.random() < 0.18:
            self.extras.add("glasses")
        if rider_role:
            self.extras -= {"handbag", "helmet_hand", "slingbag"} | ({"delivery_bag"} if rider_role == "pillion" else set())
        # carried things: cloth shopping bag, office bag, tiffin/grocery bag (walk poses hang it from one hand)
        self.carry = None
        if not rider_role and not self.child and "helmet_hand" not in self.extras and "handbag" not in self.extras:
            rc = rng.random()
            if o in ("saree", "salwar", "kurta_m") and rc < 0.4:
                self.carry = "cloth_bag"
            elif o in ("office_m", "shirt_m") and rc < 0.3:
                self.carry = "office_bag"
            elif rc < 0.12:
                self.carry = "grocery"
        self.stride = 0.72 if self.skirt == "saree" else (0.85 if self.elder else 1.0)
        self.arm_out = 0.1 if self.skirt == "saree" or self.build > 1.08 else 0.0
        # ----- street realism (own stream so the wardrobe above keeps its seeds) -----
        rv = random.Random(seed * 104729 + 17)
        self.helmet_half = False
        if rider_role == "rider" and o not in ("delivery",) and not self.child:
            if not self.female and rv.random() < 0.4:  # windcheater / zip jacket over the shirt, the commuter default
                c["top"] = rv.choice(RIDER_JACKET)
                self.sleeve, self.tucked = "long", False
                self.extras.add("collar")
            self.helmet_half = rv.random() < 0.22  # cheap half-shell "cap" helmets
        self.helmet_col = rv.choice(HELMETS)
        if self.female and not self.child and rider_role and rv.random() < (0.55 if rider_role == "rider" else 0.3):
            self.extras.add("scarf")  # dupatta / scarf wrapped over nose and mouth against dust and sun
            c["scarf"] = rv.choice(("#E9E4D8", "#8E1B2B", "#2F3A56", "#D9C7E8", "#6A4C93", "#B0164E", "#F2E6C8"))
        # posture personality: slouch, head carriage, relaxed elbows (keeps a crowd from reading as clones)
        self.slouch = rv.uniform(-0.02, 0.1) + (0.05 if self.elder else 0.0)
        self.head_tilt = rv.uniform(-0.05, 0.18)
        self.elbow = rv.uniform(0.26, 0.55)
        self.arm_abd = rv.uniform(0.02, 0.1)
        # real street clothing is dusty and sun-faded: pull every garment ~15-35 % toward its own grey
        fade = rv.uniform(0.1, 0.26) if o != "delivery" else rv.uniform(0.06, 0.16)
        for k_, v_ in list(c.items()):
            if isinstance(v_, str) and k_ not in ("sole",):
                c[k_] = mute(v_, fade * (0.75 if k_ in ("saree", "border") else 1.0))
        if c.get("sole"):
            c["sole"] = c["shoe"]


# ------------------------------------------------------------------ skeleton ---
def ik2(a, t, l1, l2, pole):
    """Two-bone IK: joint and end positions reaching from a toward t, bending toward pole."""
    d = t - a
    L = clamp(d.length, abs(l1 - l2) + 1e-3, (l1 + l2) * 0.999)
    dn = d.normalized() if d.length > 1e-9 else Vector((0, 0, -1))
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    hh = math.sqrt(max(l1 * l1 - x * x, 0.0))
    p = perp(dn, pole)
    return a + dn * x + p * hh, a + dn * L


def rz(a):
    return Matrix.Rotation(a, 3, "Z")


def rx(a):
    return Matrix.Rotation(a, 3, "X")


def ry(a):
    return Matrix.Rotation(a, 3, "Y")


def solve(sp, pose, rig=None, phase=None, variant=None, hold=None):
    """Joint positions for a pose (person frame: front −y, ground z = 0).

    hold: {side: target} overrides that hand with an IK reach (hand-in-hand walking)."""
    h = sp.h
    rng = random.Random(sp.seed * 31 + 7)
    var = rng.randrange(4) if variant is None else variant
    J = {"h": h, "pocket": set(), "call": None, "carry": None}
    hw = (0.056 if sp.female else 0.05) * h * (0.96 + 0.05 * sp.build)
    sw = (0.086 if sp.female else 0.096) * h * (0.96 + 0.06 * sp.build)
    l_ua, l_fa = 0.178 * h, 0.155 * h
    l_th, l_sh = 0.245 * h, 0.243 * h
    ank = 0.04 * h
    J.update(l_ua=l_ua, l_fa=l_fa, ank=ank)
    yaw, pitch, lean, twist, hp, hy, roll = 0.0, 0.0, 0.05, 0.0, 0.04, 0.0, 0.0
    if rig is None:
        hy = sp.head_yaw
    P = Vector((0.0, 0.0, l_th + l_sh + ank))
    legs, arms = {}, {}
    hand_dir = {}
    walking = pose in ("walk", "phone_walk")
    carry_side = None
    if sp.carry and pose in ("walk", "stand", "talk"):
        carry_side = 1 if sp.seed % 2 else -1
    if walking:
        ph = phase if phase is not None else (sp.seed * 0.618 + 0.13) % 1.0
        th = ph * TAU
        st = sp.stride
        for s in (1, -1):
            ts = th if s == 1 else th + math.pi
            f = 0.05 + 0.36 * st * math.sin(ts)
            k = 0.1 + 0.95 * st * max(0.0, math.cos(ts + 0.55)) ** 2
            legs[s] = ("fk", f, k, 0.025)
            sf = -0.34 * st * math.sin(ts) + 0.05
            if s == carry_side:  # the bag arm hangs nearly straight and swings little
                arms[s] = ("fk", sf * 0.3 + 0.02, 0.08, 0.1)
            else:
                arms[s] = ("fk", sf, sp.elbow * 0.6 + 0.45 * max(0.0, sf), 0.07 + sp.arm_out + sp.arm_abd * 0.5)
        lean, twist, hp = 0.07, 0.07 * math.sin(th), 0.05
        roll = 0.035 * math.sin(th)
        if sp.elder:
            lean += 0.08
    elif pose in ("stand", "talk", "phone"):
        s0 = 1 if var % 2 else -1
        legs[s0] = ("fk", 0.0, 0.03, 0.05)  # weight-bearing leg
        legs[-s0] = ("fk", 0.1 + 0.05 * (var // 2), 0.28, 0.15)  # relaxed leg, knee forward and out
        roll = -0.09 * s0  # hip drops on the free side
        for s in (1, -1):
            arms[s] = ("fk", 0.07 + 0.04 * s * s0, sp.elbow + 0.1 * (s == s0), 0.1 + sp.arm_out + sp.arm_abd)
        twist = 0.06 * s0
        pocket_ok = sp.legs in ("jeans", "trousers") and not sp.skirt
        if pose == "stand" and var == 2:  # hands clasped behind the back
            for s in (1, -1):
                arms[s] = ("ik", Vector((s * 0.035 * h, 0.1 * h, 0.5 * h)), Vector((s * 1.0, 0.6, -0.3)))
        elif pose in ("stand", "phone") and var in (1, 3) and pocket_ok:  # hand in the front trouser pocket
            ps = -s0 if pose == "phone" else s0
            arms[ps] = ("ik", Vector((ps * 0.098 * h, -0.045 * h, 0.505 * h)), Vector((ps * 1.0, 0.7, 0.1)))
            J["pocket"].add(ps)
            hand_dir[ps] = Vector((ps * 0.15, -0.35, -1.0)).normalized()
        elif pose == "stand" and var == 3:  # hand on hip
            arms[s0] = ("ik", Vector((s0 * 0.12 * h, -0.01 * h, 0.56 * h)), Vector((s0 * 1.0, 0.4, 0.0)))
    elif pose == "sit":
        seat = (rig or {}).get("seat", 0.45)
        P = Vector((0.0, 0.03 * h, seat + 0.045 * h))
        pitch, lean, hp = -0.08, 0.14, 0.12
        crossed = var == 1
        for s in (1, -1):
            legs[s] = ("ik", Vector((s * (0.07 * h + 0.02) - (0.05 * h * s if crossed and s == 1 else 0), -0.26 * h,
                                     ank + (0.05 * h if crossed and s == 1 else 0))), Vector((s * 0.25, -1.0, 0.4)))
            arms[s] = ("ik", Vector((s * 0.085 * h, -0.2 * h, seat + 0.1 * h)), Vector((s * 0.8, 0.5, -0.3)))
        if var == 0:  # slumped back, knees wide, forearms on the thighs
            pitch, lean, hp = -0.2, 0.02, 0.2
            for s in (1, -1):
                legs[s] = ("ik", Vector((s * 0.15 * h, -0.3 * h, ank)), Vector((s * 0.7, -1.0, 0.3)))
                arms[s] = ("ik", Vector((s * 0.12 * h, -0.2 * h, seat + 0.085 * h)), Vector((s * 1.0, 0.3, -0.4)))
        elif var in (2, 3):  # hunched forward, elbows on knees; var 3 thumbs a phone, var 2 hands loosely clasped
            pitch, lean, hp = 0.02, 0.5, 0.35 if var == 3 else 0.05
            for s in (1, -1):
                legs[s] = ("ik", Vector((s * 0.11 * h, -0.24 * h, ank)), Vector((s * 0.5, -1.0, 0.4)))
                arms[s] = ("ik", Vector((s * 0.02 * h, -0.27 * h, seat + 0.08 * h)), Vector((s * 1.0, 0.2, -1.0)))
                hand_dir[s] = Vector((-s * 0.6, -0.6, 0.3)).normalized()
    elif rig is not None:  # ride / pillion / drive
        P = Vector(rig["pelvis"])
        yaw = math.radians(rig.get("yaw", 0.0))
        pitch = rig.get("pitch", -0.05)
        lean = rig.get("lean", 0.2)
        twist = rig.get("twist", 0.0)
        hp, hy = rig.get("head_pitch", -0.05), rig.get("head_yaw", 0.0)
        for s in (1, -1):
            legs[s] = ("ik", Vector(rig["feet"][s]), Vector(rig.get("knee_pole", (0, -1, 0.3))) + Vector((s * 0.3, 0, 0)))
            tgt = rig.get("hands", {}).get(s)
            if tgt is None:
                arms[s] = ("fk", 0.25, 0.9, 0.12)
            else:
                arms[s] = ("ik", Vector(tgt),
                           Vector(rig.get("elbow_pole", (0, 0.4, -1))) + Vector((s * rig.get("elbow_out", 0.9), 0, 0)))
                if rig.get("hand_dirs"):
                    hand_dir[s] = Vector(rig["hand_dirs"][s]).normalized()
    if rig is None or pose == "sit":  # personal posture: slouch and head carriage
        lean += sp.slouch * (0.6 if pose == "sit" else 1.0)
        hp += sp.head_tilt * 0.6
    Rp = rz(yaw) @ rx(pitch) @ ry(roll)
    # ---- legs first (standing poses are grounded by the lowest ankle) ----
    out_legs = {}
    for s in (1, -1):
        spec = legs[s]
        H0 = Rp @ Vector((s * hw, 0, 0))
        if spec[0] == "fk":
            _, f, k, abd = spec
            Rl = rz(yaw) @ rx(pitch)  # legs hang plumb, not with the hip roll
            d1 = Rl @ Vector((s * math.sin(abd), -math.sin(f) * math.cos(abd), -math.cos(f) * math.cos(abd)))
            K0 = H0 + d1 * l_th
            d2 = Rl @ Vector((s * math.sin(abd) * 0.4, -math.sin(f - k), -math.cos(f - k)))
            A0 = K0 + d2 * l_sh
            out_legs[s] = ["fk", H0, K0, A0, f, k]
        else:
            out_legs[s] = ["ik", H0, spec[1], spec[2]]
    if all(v[0] == "fk" for v in out_legs.values()):
        low = min(v[3].z for v in out_legs.values())
        P = Vector((P.x, P.y, ank - low))
    for s in (1, -1):
        v = out_legs[s]
        H = P + v[1]
        if v[0] == "fk":
            K, A = P + v[2], P + v[3]
            if not walking and A.z > ank + 1e-4:  # free leg: bend the knee so the foot still reaches the ground
                K, A = ik2(H, Vector((A.x, A.y - 0.01 * h, ank)), l_th, l_sh, Rp @ Vector((0, -1, 0.1)))
        else:
            K, A = ik2(H, v[2], l_th, l_sh, Rp @ v[3] if rig is None else v[3])
        J[("H", s)], J[("K", s)], J[("A", s)] = H, K, A
    # foot direction and pitch
    for s in (1, -1):
        fd = (Rp @ Vector((s * 0.13, -1.0, 0.0)))
        fd.z = 0.0
        fd.normalize()
        pitch_f = 0.0
        if walking:
            f, k = out_legs[s][4], out_legs[s][5]
            if f < 0.02:
                pitch_f = clamp((0.02 - f) * 1.6, 0.0, 0.55)  # heel lifts behind
            elif k < 0.25:
                pitch_f = -0.18  # heel strike
        elif rig is not None and pose not in ("sit",):
            pitch_f = rig.get("foot_pitch", 0.0)
        if pitch_f > 0:
            A_ = J[("A", s)]
            pitch_f = min(pitch_f, math.asin(clamp((A_.z - 0.036 * h) / (0.105 * h), 0.0, 0.95)))
        side = fd.cross(UP).normalized()
        J[("fd", s)] = (Matrix.Rotation(-pitch_f, 3, side) @ fd).normalized()
    # ---- torso (shoulders counter-roll against the hips) ----
    Rc = rz(yaw) @ rx(pitch) @ ry(-roll * 0.6) @ rz(twist) @ rx(lean)
    Rw = Rp.to_quaternion().slerp(Rc.to_quaternion(), 0.5).to_matrix()
    W = P + Rp @ Vector((0, 0, 0.09 * h))
    N = W + Rc @ Vector((0, 0.012 * h, 0.222 * h))
    if sp.elder:
        N = N + Rc @ Vector((0, -0.012 * h, -0.004 * h))
    Rh = Rc @ rz(hy) @ ry(roll * 0.5) @ rx(hp - lean * 0.6)
    Np = N + Rc @ Vector((0, -0.004 * h, 0.023 * h))
    Hc = Np + Rh @ Vector((0, -0.01 * h, 0.056 * h * sp.headk))
    J.update(P=P, Rp=Rp, Rc=Rc, Rw=Rw, W=W, N=N, Np=Np, Hc=Hc, Rh=Rh, sw=sw)
    # ---- arms ----
    for s in (1, -1):
        S = W + Rc @ Vector((s * sw * 0.97, 0.01 * h, 0.174 * h))
        spec = arms[s]
        if spec[0] == "fk":
            _, sf, ef, abd = spec
            d1 = Rc @ Vector((s * math.sin(abd), -math.sin(sf) * math.cos(abd), -math.cos(sf) * math.cos(abd)))
            E = S + d1 * l_ua
            d2 = Rc @ Vector((s * math.sin(abd * 0.5), -math.sin(sf + ef), -math.cos(sf + ef)))
            Wr = E + d2 * l_fa
            hd = (d2 + Rc @ Vector((-s * 0.08, -0.12, 0))).normalized()
        else:
            pole = Rc @ spec[2] if rig is None else spec[2]
            E, Wr = ik2(S, spec[1], l_ua, l_fa, pole)
            hd = hand_dir.get(s) or (Wr - E).normalized()
        J[("S", s)], J[("E", s)], J[("Wr", s)], J[("hd", s)] = S, E, Wr, hd
    if carry_side is not None:
        J["carry"] = carry_side
    # pose-specific hands
    if pose in ("phone", "phone_walk"):
        s = -1 if sp.seed % 3 else 1
        call = sp.seed % 4 == 1
        if call:  # phone held to the ear, head level and turned a little
            J["call"] = s
            Rh = Rc @ rz(sp.head_yaw * 0.5) @ rx(0.06) @ ry(s * 0.12)
            Hc = Np + Rh @ Vector((0, -0.01 * h, 0.056 * h * sp.headk))
            J.update(Rh=Rh, Hc=Hc)
            tgt = Hc + Rh @ Vector((s * 0.072 * h, 0.004 * h, -0.08 * h))
            S = J[("S", s)]
            E, Wr = ik2(S, tgt, l_ua, l_fa, Rc @ Vector((s * 0.35, -0.9, -1.0)))
            J[("E", s)], J[("Wr", s)] = E, Wr
            J[("hd", s)] = (Rh @ Vector((-s * 0.12, -0.3, 1.0))).normalized()
            J["phone"] = (Wr + J[("hd", s)] * 0.05 * h + Rh @ Vector((-s * 0.013 * h, -0.004 * h, 0)), Rh @ rx(0.7))
        else:  # texting: head down, one or both hands in front of the chest
            Rh = Rc @ rz(sp.head_yaw * 0.3) @ rx(0.55)
            Hc = Np + Rh @ Vector((0, -0.01 * h, 0.056 * h * sp.headk))
            J.update(Rh=Rh, Hc=Hc)
            both = sp.seed % 2 == 0 and pose == "phone"
            for side_ in ((s, -s) if both else (s,)):
                S = J[("S", side_)]
                tgt = W + Rc @ Vector((side_ * (0.025 if both else 0.04) * h, -0.13 * h, 0.07 * h))
                E, Wr = ik2(S, tgt, l_ua, l_fa, Rc @ Vector((side_ * 0.6, 0.6, -1.0)))
                J[("S", side_)], J[("E", side_)], J[("Wr", side_)] = S, E, Wr
                J[("hd", side_)] = (Rc @ Vector((-side_ * 0.25, -0.35, 1.0))).normalized()
            J["phone"] = (J[("Wr", s)] + J[("hd", s)] * 0.045 * h + Rc @ Vector((-s * 0.012 * h, 0, 0)), Rc)
        J["pocket"].discard(s)
    if pose == "talk":
        s = 1 if sp.seed % 2 else -1
        if s == carry_side:
            s = -s
        S = J[("S", s)]
        tgt = W + Rc @ Vector((s * 0.1 * h, -0.17 * h, 0.03 * h))
        E, Wr = ik2(S, tgt, l_ua, l_fa, Rc @ Vector((s * 0.8, 0.4, -1.0)))
        J[("E", s)], J[("Wr", s)] = E, Wr
        J[("hd", s)] = (Rc @ Vector((s * 0.35, -1.0, 0.35))).normalized()
        Rh = Rc @ rz(-0.12 * s) @ rx(0.02)
        J.update(Rh=Rh, Hc=Np + Rh @ Vector((0, -0.01 * h, 0.056 * h * sp.headk)))
    for s, tgt in (hold or {}).items():
        E, Wr = ik2(J[("S", s)], Vector(tgt), l_ua, l_fa, Rc @ Vector((s * 1.0, 0.3, -0.6)))
        J[("E", s)], J[("Wr", s)] = E, Wr
        J[("hd", s)] = (Wr - E).normalized()
        if J["carry"] == s:
            J["carry"] = None
    return J


# ------------------------------------------------------------------ skinning ---
NT = 14  # torso ring points
NL = 8  # limb ring points


def _torso(g, sp, J):
    h = sp.h
    c = sp.c
    F = sp.female
    b = sp.build
    hipk = (1.08 if F else 1.0) * (0.9 + 0.12 * b)
    waistk = (0.86 if F else 0.97) * (0.74 + 0.3 * b)
    chk = (0.93 if F else 1.0) * (0.9 + 0.12 * b)
    shk = (0.93 if F else 1.0) * (0.96 + 0.05 * b)
    belly = max(0.0, b - 1.02) * (1.0 if F else 1.8)
    bust = 0.011 if F and not sp.child else 0.0
    P, W, Rp, Rc, Rw = J["P"], J["W"], J["Rp"], J["Rc"], J["Rw"]
    swr = J["sw"] / h
    spec = [  # (frame, z, y, a, b, p)
        ("p", -0.064, 0.006, 0.05 * hipk, 0.042, 2.0),
        ("p", -0.034, 0.011, 0.084 * hipk, 0.063, 2.2),
        ("p", 0.006, 0.009, 0.094 * hipk, 0.066, 2.3),
        ("p", 0.05, 0.004, 0.088 * hipk, 0.06 + belly * 0.02, 2.3),
        ("w", 0.0, -0.004 - belly * 0.03, 0.078 * waistk + belly * 0.012, 0.055 * waistk + belly * 0.05, 2.2),
        ("c", 0.055, -0.003 - belly * 0.024 - bust * 0.2, 0.082 * chk + belly * 0.008, 0.058 + belly * 0.03 + bust * 0.3, 2.3),
        ("c", 0.108, -bust * 0.9, 0.088 * chk, 0.062 + bust, 2.4),
        ("c", 0.15, -bust * 0.3, 0.091 * chk * shk, 0.058 + bust * 0.4, 2.3),
        ("c", 0.172, 0.006, (swr - 0.008) * shk, 0.048, 2.3),
        ("c", 0.198, 0.01, 0.056 * shk, 0.042, 2.0),
        ("c", 0.222, 0.012, 0.034, 0.031, 2.0),
    ]
    rings = []
    for fr, z, y, a, bb, pp in spec:
        if fr == "p":
            o, R = P, Rp
        elif fr == "w":
            o, R = W, Rw
        else:
            o, R = W, Rc
        rings.append(ring(o + R @ Vector((0, y * h, z * h)), R @ X, R @ Vector((0, 1, 0)), a * h, bb * h, NT, pp))
    top, bot, skin = c["top"], c["bottom"], sp.skin
    neck_band = top if ("collar" in sp.extras or "jacket" in sp.extras) else skin
    if sp.skirt == "saree":
        bands = [bot, bot, bot, bot, skin, top, top, top, top, skin]
    elif sp.tucked:
        bands = [bot, bot, bot, "#2A2420" if "belt" in sp.extras else bot, top, top, top, top, top, neck_band]
    else:
        bands = [bot, bot, top, top, top, top, top, top, top, neck_band]
    cols = [(x, MATTE) for x in bands]
    g.loft(rings, colfn=lambda i, k, cc: cols[i], cap0=(bot, MATTE), cap1=(skin, MATTE), round0=0.015 * h)
    if "jacket" in sp.extras:  # reflective band around the chest
        rr = [ring(W + Rc @ Vector((0, 0, z * h)), Rc @ X, Rc @ Vector((0, 1, 0)), 0.09 * h * chk + 0.003, 0.064 * h + 0.003, NT, 2.4)
              for z in (0.1, 0.113)]
        g.loft(rr, "#D8DCDD", MATTE)
    return hipk


def _neck(g, sp, J):
    h = sp.h
    r = (0.026 if sp.female else 0.033) * h * (0.88 + 0.14 * sp.build)
    a = J["N"] - J["Rc"] @ Vector((0, 0, 0.012 * h))
    b = J["Np"] + J["Rh"] @ Vector((0, 0.006 * h, 0.014 * h))
    g.tube([a, a.lerp(b, 0.5), b], [r * 1.08, r, r * 0.96], side=J["Rc"] @ X, n=NL, col=sp.skin, cap0=False, cap1=False)
    if "collar" in sp.extras or "jacket" in sp.extras:
        N, Rc = J["N"], J["Rc"]
        rings = [ring(N + Rc @ Vector((0, 0.002 * h, z * h)), Rc @ X, Rc @ Vector((0, 1, 0)), rr * h, rr * 0.95 * h, 10)
                 for z, rr in ((-0.008, 0.036), (0.008, 0.035))]
        g.loft(rings, colfn=lambda i, k, cc: None if k in (7, 8) else (sp.c["top"], MATTE))  # open at the throat


LEG_RADII = {
    "skin": [0.047, 0.058, 0.05, 0.034, 0.037, 0.024, 0.021],
    "jeans": [0.049, 0.06, 0.051, 0.036, 0.036, 0.029, 0.028],
    "trousers": [0.05, 0.061, 0.053, 0.039, 0.038, 0.034, 0.033],
    "shorts": [0.052, 0.063, 0.056, 0.034, 0.037, 0.024, 0.021],
    "baggy": [0.052, 0.064, 0.059, 0.05, 0.048, 0.036, 0.022],
}


def _legs(g, sp, J):
    h = sp.h
    c = sp.c
    kind = sp.legs
    radii = LEG_RADII[kind]
    k = (1.05 if sp.female else 1.0) * (0.86 + 0.16 * sp.build)
    for s in (1, -1):
        H, K, A = J[("H", s)], J[("K", s)], J[("A", s)]
        up = J["Rp"] @ Vector((0, 0, 1))
        dn = (A - K).normalized()
        knee_f = (K - (H + A) / 2)
        pts = [H + up * 0.035 * h, H, H.lerp(K, 0.45), K + knee_f.normalized() * 0.004 * h if knee_f.length > 1e-6 else K,
               K.lerp(A, 0.3), K.lerp(A, 0.8), A + dn * 0.004 * h]
        rr = [r * h * (k if i < 4 else 0.94 + 0.06 * k) for i, r in enumerate(radii)]
        if sp.skirt == "saree":
            rr = [r * 0.62 for r in rr[:6]] + [rr[6]]
        elif sp.skirt in ("kurta", "pinafore"):  # thighs stay inside the hem
            rr = [r * 0.72 for r in rr[:4]] + rr[4:]
        if kind == "skin":
            bands = [sp.skin] * 6
        elif kind == "shorts":
            bands = [c["bottom"], c["bottom"], sp.skin, sp.skin, c.get("sock", sp.skin), c.get("sock", sp.skin)]
        else:
            bands = [c["bottom"]] * 6
        if sp.skirt == "pinafore":
            bands = [sp.skin] * 4 + [c.get("sock", sp.skin)] * 2
        cols = [(b_, MATTE) for b_ in bands]
        g.tube(pts, rr, side=J["Rp"] @ X, n=NL, colfn=lambda i, kk, cc, cols=cols: cols[min(i, 5)], cap0=False, cap1=False)
        _foot(g, sp, J, s)


def _foot(g, sp, J, s):
    h = sp.h
    A, fd = J[("A", s)], J[("fd", s)]
    side = fd.cross(UP).normalized()
    up = side.cross(fd).normalized() * -1.0
    if up.z < 0:
        up = -up
    sandal = sp.c.get("sole") is not None
    col = sp.skin if sandal else sp.c["shoe"]
    sole = sp.c["sole"] or "#2A2A2A"
    spec = [(-0.032, -0.016, 0.019, 0.022), (0.02, -0.018, 0.026, 0.021), (0.075, -0.029, 0.027, 0.012),
            (0.105, -0.033, 0.021, 0.008)]
    rings = [ring(A + fd * fwd * h + up * dz * h, side, up, a * h, b * h, 7, 2.6) for fwd, dz, a, b in spec]
    lowz = A.z - 0.04 * h

    def colfn(i, k, cc):
        if cc.z < lowz + 0.011 * h:
            return (sole if sandal else "#2B2B2B", MATTE)
        if sandal and i == 1 and k in (2, 3, 4):
            return (sole, MATTE)  # strap across the instep
        return (col, MATTE)

    g.loft(rings, colfn=colfn, cap0=(col, MATTE), cap1=(col, MATTE), round1=0.01 * h, round0=0.006 * h)


def _arms(g, sp, J):
    h = sp.h
    c = sp.c
    k = (0.9 if sp.female else 1.0) * (0.86 + 0.16 * sp.build)
    for s in (1, -1):
        S, E, Wr = J[("S", s)], J[("E", s)], J[("Wr", s)]
        up = J["Rc"] @ Vector((0, 0, 1))
        inward = J["Rc"] @ Vector((-s, 0, 0))
        pts = [S + up * 0.002 * h + inward * 0.04 * h, S, S.lerp(E, 0.38), S.lerp(E, 0.45), E, E.lerp(Wr, 0.32), Wr]
        rr = [0.024, 0.028, 0.026, 0.024, 0.019, 0.021, 0.0152]
        sleeve = sp.sleeve
        if sleeve == "short":
            bands = [c["top"], c["top"], c["top"], sp.skin, sp.skin, sp.skin]
            rr[2] *= 1.07
        elif sleeve == "three_q":
            bands = [c["top"]] * 5 + [sp.skin]
            rr[5] *= 1.12
        else:
            bands = [c["top"]] * 6
            rr[6] *= 1.12
        rr = [r * h * k for r in rr]
        cols = [(b_, MATTE) for b_ in bands]
        fwd = J["Rc"] @ FWD
        g.tube(pts, rr, side=fwd, n=NL, colfn=lambda i, kk, cc, cols=cols: cols[min(i, 5)], cap0=False, cap1=False)
        if s not in J["pocket"]:
            _hand(g, sp, J, s)


def _hand(g, sp, J, s):
    h = sp.h * (0.95 + 0.05 * sp.build)
    Wr, d = J[("Wr", s)], J[("hd", s)]
    fwd = J["Rc"] @ FWD
    w = perp(d, fwd)  # palm width axis; the thumb sits on +w
    th = d.cross(w) * s  # palm normal (toward the body midline for a hanging arm)
    curl = 0.35 if J.get("call") != s else 0.15
    rings = []
    for f, a, b, cz in ((0.0, 0.013, 0.009, 0.0), (0.035, 0.0195, 0.0095, 0.0), (0.066, 0.019, 0.0085, 0.002 * curl),
                        (0.092, 0.017, 0.0075, 0.012 * curl)):
        rings.append(ring(Wr + d * f * h - th * cz * h, w, th, a * h, b * h, 6, 2.5))
    g.loft(rings, sp.skin, MATTE, cap1=(sp.skin, MATTE), round1=0.012 * h, cap0=(sp.skin, MATTE))
    g.tube([Wr + d * 0.012 * h + w * 0.012 * h, Wr + d * 0.04 * h + w * 0.024 * h - th * 0.004 * h,
            Wr + d * 0.062 * h + w * 0.02 * h - th * 0.01 * h], [0.0065 * h, 0.0055 * h, 0.0045 * h], side=d, n=5,
           col=sp.skin, cap0=False)


def _head_shape(ra, rb, rc, jaw=1.0):
    def f(d):
        x, y, z = d.x, d.y, d.z
        if z < 0:
            k = -z
            x *= 1 - 0.3 * jaw * k ** 1.3  # jaw and chin taper
            if y > 0:
                y *= 1 - 0.45 * k
            else:
                y *= 1 - 0.06 * k
        if y < 0:
            y *= 0.9 - 0.05 * max(0.0, z)
            if -0.45 < z < 0.1:  # cheekbones
                x *= 1.03
        else:
            y *= 1.05 if z > -0.2 else 1.0  # occiput
        return Vector((x * ra, y * rb, z * rc))

    return f


def _head(g, sp, J):
    h = sp.h * sp.headk
    ra, rb, rc = 0.046 * h, 0.056 * h, 0.067 * h
    if sp.female:
        ra, rb, rc = ra * 0.96, rb * 0.97, rc * 0.97
    ra *= 0.97 + 0.04 * sp.build
    hs = _head_shape(ra, rb, rc, jaw=0.85 if sp.female else 0.5 + 0.2 * (sp.build < 1.0))

    def sp_(x, y, z, k=1.0):
        return hs(Vector((x, y, z)).normalized()) * k

    M = Matrix.Translation(J["Hc"]) @ J["Rh"].to_4x4()
    skin = sp.skin
    dark = "#140E0B"
    with g.at(M):
        beard = blend(skin, sp.hair_col, 0.75) if "beard" in sp.extras else None

        scarf = sp.c.get("scarf") if "scarf" in sp.extras else None

        def head_col(cc):
            if scarf and cc.z < -0.1 * rc and cc.y < 0.6 * rb:
                return (scarf, MATTE)
            if beard and cc.z < -0.2 * rc and cc.y < 0.35 * rb and not (cc.z > -0.62 * rc and abs(cc.x) < 0.28 * ra and cc.y < -0.5 * rb):
                return (beard, MATTE)
            return (skin, MATTE)

        g.ellipsoid((0, 0, 0), (ra, rb, rc), 14, 9, skin, deform=hs, colfn=head_col)
        if sp.helmet:
            _helmet(g, sp, hs, ra, rb, rc)
            if not _open_face(sp):
                return
        sclera = blend("#EDE6DC", skin, 0.3)
        for s in (1, -1):
            cdir = Vector((s * 0.36, -0.93, 0.06)).normalized()
            tx, tz = Vector((1, 0, 0)), Vector((0, 0, 1))
            for rx_, rz_, lift, col in ((0.0088, 0.0038, 1.004, sclera), (0.0042, 0.0036, 1.009, dark)):
                rim = []
                for k in range(6):
                    a = k / 6 * TAU
                    dd = (cdir + tx * (rx_ * h / ra) * math.cos(a) + tz * (rz_ * h / rc) * math.sin(a)).normalized()
                    rim.append(hs(dd) * lift)
                ctr = hs(cdir) * (lift + 0.006)
                g.add([ctr] + rim, [(0, 1 + k, 1 + (k + 1) % 6) for k in range(6)], col, MATTE, orient=Vector())
            b0 = sp_(s * 0.18, -0.92, 0.31, 1.014)
            b1 = sp_(s * 0.58, -0.78, 0.27, 1.014)
            g.bar(b0, b1, (0.004 if sp.female else 0.0055) * h, 0.004 * h, sp.hair_col if not sp.elder else "#4A4540")
            g.ellipsoid(sp_(s * 0.97, 0.08, -0.02, 0.955), (0.005 * h, 0.009 * h, 0.015 * h), 5, 3, blend(skin, "#000000", 0.08))
        if scarf:  # wrapped cloth over nose and mouth: a soft bulge, knot tails at the back of the neck
            g.ellipsoid(sp_(0, -1, -0.45, 1.0), (0.62 * ra, 0.25 * rb, 0.42 * rc), 8, 4, scarf)
            if not sp.helmet or sp.helmet_half:
                _hair(g, sp, hs, ra, rb, rc, h)
            return
        # nose: bridge, tip and nostril wings
        B = sp_(0, -1, 0.1)
        T = sp_(0, -1, -0.26) + Vector((0, -0.0095 * h, 0.003 * h))
        L = sp_(0.17, -1, -0.33)
        R = sp_(-0.17, -1, -0.33)
        U = sp_(0, -1, -0.37)
        g.add([B, L, T, R, U], [(0, 1, 2), (0, 2, 3), (1, 4, 2), (2, 4, 3)], skin, MATTE, orient=Vector())
        lip = blend(skin, "#6E2A28", 0.45 if sp.female else 0.3)
        g.bar(sp_(0.2, -1, -0.53, 1.006), sp_(-0.2, -1, -0.53, 1.006), 0.0035 * h, 0.003 * h, blend(lip, "#000000", 0.2))
        g.bar(sp_(0.16, -1, -0.585, 1.004), sp_(-0.16, -1, -0.585, 1.004), 0.004 * h, 0.0035 * h, lip)
        if "moustache" in sp.extras:
            g.bar(sp_(0.3, -1, -0.45, 1.012), sp_(-0.3, -1, -0.45, 1.012), 0.009 * h, 0.006 * h, sp.hair_col)
        if "bindi" in sp.extras:
            c0 = sp_(0, -1, 0.25, 1.012)
            g.disc(c0, sp_(0, -1, 0.25), 0.0032 * h, 5, "#9E1426")
        if "glasses" in sp.extras:
            fr = "#1C1D20"
            for s in (1, -1):
                cdir = Vector((s * 0.36, -0.93, 0.07)).normalized()
                cc = hs(cdir) * 1.07
                g.box(Matrix.Translation(cc + Vector((0, 0, 0.0065 * h))), 0.025 * h, 0.0025 * h, 0.003 * h, fr)
                g.box(Matrix.Translation(cc - Vector((0, 0, 0.0065 * h))), 0.021 * h, 0.0025 * h, 0.0018 * h, "#5A5A5E")
                g.bar(sp_(s * 0.62, -0.75, 0.1, 1.06), sp_(s * 0.95, 0.2, 0.12, 1.04), 0.002 * h, 0.002 * h, fr)
            g.bar(hs(Vector((0.12, -1, 0.14)).normalized()) * 1.07, hs(Vector((-0.12, -1, 0.14)).normalized()) * 1.07,
                  0.002 * h, 0.002 * h, fr)
        if not sp.helmet or sp.helmet_half:
            _hair(g, sp, hs, ra, rb, rc, h)


def _open_face(sp):
    if getattr(sp, "helmet_half", False):
        return True
    return sp.helmet_open if sp.helmet_open is not None else sp.seed % 3 == 0


def _dome(hs, rim, scale, n=14, rings=5, top=1.07):
    """Rings of a cap over the head from a rim elevation (function of azimuth) up to the crown."""
    out = []
    for j in range(rings):
        t = j / rings
        rr = []
        for a in range(n):
            phi = a / n * TAU
            el0 = rim(phi)
            el = el0 + (math.pi / 2 - el0) * (t ** 0.85) * 0.93
            d = Vector((math.sin(phi) * math.cos(el), -math.cos(phi) * math.cos(el), math.sin(el)))
            rr.append(hs(d) * scale(j, phi))
        out.append(rr)
    return out, hs(Vector((0, 0, 1))) * top


def _hair(g, sp, hs, ra, rb, rc, h):
    col = sp.hair_col
    style = sp.hair
    hi = blend(col, "#FFFFFF", 0.06)
    if sp.female:
        def rim(phi):
            cf = math.cos(phi)
            return -0.34 + 0.86 * max(0.0, cf) ** 2 - 0.42 * max(0.0, -cf)

        def sc(j, phi):
            side = abs(math.sin(phi))
            return (1.045 + 0.04 * side, 1.08 + 0.04 * side, 1.105 + 0.02 * side, 1.115, 1.115)[j]
    else:
        recede = 0.25 if style == "receding" else 0.0

        def rim(phi):
            cf = math.cos(phi)
            return 0.1 + (0.46 + recede) * max(0.0, cf) ** 1.5 - 0.66 * max(0.0, -cf) ** 1.2

        def sc(j, phi):
            front = max(0.0, math.cos(phi))
            puff = (0.03 * front if style == "side" else 0.012 * front) if j >= 2 else 0.0
            return (1.038, 1.055, 1.07 + puff, 1.08 + puff, 1.08 + puff)[j]

    rings, tip = _dome(hs, rim, sc, n=14, rings=5, top=1.1 if sp.female else 1.08)
    if style == "receding":  # fringe round the sides and back only
        g.loft(rings[:3], colfn=lambda i, k, cc: None if cc.y < -0.25 * rb else (col, MATTE))
    else:
        g.loft(rings, colfn=lambda i, k, cc: ((hi if i == 3 else col), MATTE), cap1=(col, MATTE), tip1=tip)
    if style == "bun":
        bc = Vector((0, 1.02 * rb, -0.12 * rc))
        g.ellipsoid(bc, (0.038 * h, 0.03 * h, 0.034 * h), 9, 6, col)
        if "jasmine" in sp.extras:
            pts = [bc + Vector((0.04 * h * math.cos(a), 0.014 * h + 0.012 * h * math.sin(a) * 0.3, -0.03 * h * math.sin(a) * 0.6 - 0.008 * h))
                   for a in (0.2, 1.2, 2.2, 2.95)]
            g.tube(pts, [0.007 * h] * 4, side=Vector((0, 1, 0)), n=5, col="#F4F2E6")
    elif style == "ponytail":
        pts = [Vector((0, 0.95 * rb, 0.25 * rc)), Vector((0, 1.16 * rb, 0.02 * rc)), Vector((0, 1.2 * rb, -0.7 * rc)),
               Vector((0, 1.12 * rb, -1.45 * rc))]
        g.tube(pts, [0.02 * h, 0.022 * h, 0.017 * h, 0.006 * h], side=X, n=6, col=col)
        g.tube([Vector((0, 1.05 * rb, 0.16 * rc)), Vector((0, 1.13 * rb, 0.06 * rc))], [0.016 * h, 0.016 * h], side=X, n=6,
               col=random.Random(sp.seed).choice(("#B3261E", "#1F1F22", "#2F5DA8", "#E0A31B")))
    elif style == "plait":
        n_ = 7
        pts = [Vector((0, 0.98 * rb + 0.03 * rb * t * 6, -0.3 * rc - 3.1 * rc * t)) for t in (i / (n_ - 1) for i in range(n_))]
        rr = [(0.021 if i % 2 == 0 else 0.017) * h * (1 - 0.45 * i / n_) for i in range(n_)]
        g.tube(pts, rr, side=X, n=6, col=col)
        if "jasmine" in sp.extras:
            g.tube([Vector((0.022 * h, 1.1 * rb, -0.5 * rc)), Vector((0, 1.25 * rb, -0.9 * rc)),
                    Vector((-0.012 * h, 1.27 * rb, -1.5 * rc))], [0.008 * h] * 3, side=X, n=5, col="#F4F2E6")
    elif style == "loose":
        rr = []
        for y, z, a, b in ((0.72, 0.1, 1.04, 0.62), (0.86, -0.7, 1.1, 0.56), (0.95, -1.5, 1.04, 0.42), (0.96, -2.0, 0.9, 0.3)):
            rr.append(ring(Vector((0, y * rb, z * rc)), Vector((1, 0, 0)), Vector((0, 1, 0)), a * ra * 1.05, b * rb, 10))
        g.loft(rr, col, MATTE, cap0=(col, MATTE), cap1=(col, MATTE), round1=0.01 * h)


def _helmet(g, sp, hs, ra, rb, rc):
    col = sp.helmet_col
    open_face = _open_face(sp)

    half = getattr(sp, "helmet_half", False)

    def rim(phi):
        f = max(0.0, math.cos(phi))
        if half:  # shallow shell: brow at the front, just over the ears at the sides
            return -0.3 + 0.52 * f ** 2
        return -0.75 - (0.0 if open_face else 0.22) * f ** 2

    def sc(j, phi):
        back = 1.0 + 0.06 * max(0.0, -math.cos(phi))
        if half:
            return (1.1, 1.16, 1.19, 1.2, 1.2, 1.2)[j] * back
        return (1.2, 1.28, 1.32, 1.34, 1.34, 1.33)[j] * back

    rings, tip = _dome(hs, rim, sc, n=14, rings=6, top=1.22 if half else 1.36)

    def colfn(i, k, cc):
        if half:
            return ("#1A1A1C", MATTE) if i == 0 else (col, PAINT)
        d = cc.normalized()
        front = d.y < -0.4 and abs(d.x) < 0.8
        if front and -0.3 < d.z < 0.42:
            if open_face and d.z < 0.25:
                return None
            return ("#1E2429", GLOSS)
        if open_face and front and d.z <= -0.3:
            return None
        if i == 0:
            return ("#1A1A1C", MATTE)  # rubber rim
        return (col, PAINT)

    g.loft(rings, colfn=colfn, cap1=(col, PAINT), tip1=tip)


def _skirts(g, sp, J, hipk):
    """Saree drape with front pleats, kurta/kameez hem flare, pinafore skirt."""
    if not sp.skirt:
        return
    h = sp.h
    c = sp.c
    P, W, Rp = J["P"], J["W"], J["Rp"]
    Km = (J[("K", 1)] + J[("K", -1)]) / 2
    Am = (J[("A", 1)] + J[("A", -1)]) / 2
    dK = J[("K", 1)] - J[("K", -1)]
    dA = J[("A", 1)] - J[("A", -1)]
    side = Rp @ X
    fw = Rp @ FWD
    col = c["bottom"] if sp.skirt == "saree" else (c["top"] if sp.skirt == "kurta" else c["bottom"])
    hk = hipk * (0.9 + 0.1 * sp.build)
    if sp.skirt == "saree":
        hem = Am + Vector((0, 0, -0.03 * h))
        pts = [W + Rp @ Vector((0, 0.002 * h, 0.0)), P + Rp @ Vector((0, 0.008 * h, -0.005 * h)), Km,
               Am.lerp(Km, 0.12) + Vector((0, 0, -0.02 * h)), hem]
        sK, dK_ = abs(dK.dot(side)) / 2, abs(dK.dot(fw)) / 2
        sA, dA_ = abs(dA.dot(side)) / 2, abs(dA.dot(fw)) / 2
        rr = [(0.083 * hk * h, 0.061 * h), (0.101 * hk * h, 0.07 * h),
              (max(0.09 * h, 0.042 * h + sK), max(0.068 * h, 0.052 * h + dK_)),
              (max(0.094 * h, 0.046 * h + sA * 0.95), max(0.076 * h, 0.058 * h + dA_ * 0.95)),
              (max(0.099 * h, 0.049 * h + sA), max(0.08 * h, 0.06 * h + dA_))]
        border = c["border"]

        def colfn(i, k, cc):
            return (border if i == 3 else col, MATTE)

        _skirt_tube(g, pts, rr, side, colfn, pleats=True, h=h, fwd=fw, n=18)
        _pallu(g, sp, J)
        return
    frac = sp.hem
    end = P.lerp(Km, frac)
    if sp.skirt == "pinafore":
        end = P.lerp(Km, 0.88)
    endspread = abs((dK * frac).dot(side)) / 2
    enddepth = abs((dK * frac).dot(fw)) / 2
    pts = [P + Rp @ Vector((0, 0.006 * h, 0.05 * h)), P + Rp @ Vector((0, 0.009 * h, -0.01 * h)), P.lerp(end, 0.55), end]
    flare = 1.14 if sp.skirt == "kurta" else 1.16
    ea = max(0.104 * hk * h, 0.05 * h + endspread) * flare
    eb = max(0.076 * h, 0.056 * h + enddepth) * flare
    rr = [(0.093 * hk * h, 0.065 * h), (0.104 * hk * h, 0.073 * h), ((0.104 * hk * h + ea) / 2 * 1.02, (0.073 * h + eb) / 2 * 1.04),
          (ea, eb)]
    hemcol = blend(col, "#000000", 0.12) if sp.skirt == "kurta" and sp.female else col
    _skirt_tube(g, pts, rr, side, lambda i, k, cc: ((hemcol if i == 2 else col), MATTE), pleats=False, h=h, fwd=fw, n=14,
                wave=0.035)
    if "dupatta" in sp.extras:
        _dupatta(g, sp, J)


def _skirt_tube(g, pts, rr, side, colfn, pleats, h, fwd, n=14, wave=0.0):
    rings = []
    for i, q in enumerate(pts):
        t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        t = t.normalized() if t.length > 1e-9 else Vector((0, 0, -1))
        u = perp(t, side)
        v = t.cross(u)
        if v.dot(fwd) < 0:
            v = -v
        a, b = rr[i]
        pts_r = []
        for k in range(n):
            ang = k / n * TAU
            ca, sa = math.cos(ang), math.sin(ang)
            r_mul = 1.0
            if pleats and i >= 2 and sa > 0.35:  # front pleats: alternating folds fanning toward the hem
                r_mul = 1.0 + (0.075 if k % 2 else 0.0) * (0.6 + 0.4 * (i - 2))
            elif wave and i == len(pts) - 1:  # soft hem ripple
                r_mul = 1.0 + wave * (1 if k % 2 else -1)
            pts_r.append(q + u * (a * ca * r_mul) + v * (b * sa * r_mul))
        rings.append(pts_r)
    g.loft(rings, colfn=colfn, cap0=None, cap1=None)


def _ribbon(g, pts, normals, widths, thick, col, border=None, bw=0.0):
    """Thin cloth strip along pts; normals point away from the body."""
    pts = [Vector(p) for p in pts]
    rings = []
    for i, p in enumerate(pts):
        t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        t.normalize()
        nn = perp(t, Vector(normals[i]))
        u = t.cross(nn).normalized()
        w = widths[i] / 2
        o, ii = nn * thick / 2, -nn * thick / 2
        if border:
            rings.append([p - u * w + o, p + u * (w - bw) + o, p + u * w + o, p + u * w + ii, p + u * (w - bw) + ii,
                          p - u * w + ii])
        else:
            rings.append([p - u * w + o, p + u * w + o, p + u * w + ii, p - u * w + ii])
    if border:
        def colfn(i, k, cc):
            return (border if k in (1, 2, 3) else col, MATTE)
    else:
        def colfn(i, k, cc):
            return (col, MATTE)
    g.loft(rings, colfn=colfn, cap0=(col, MATTE), cap1=(col, MATTE))


def _pallu(g, sp, J):
    """Pallu: from the right hip across the chest, over the left shoulder, falling down the back to the thigh."""
    h = sp.h
    W, Rc = J["W"], J["Rc"]
    table = [  # chest-frame point (x, y, z) in h, normal
        ((-0.09, -0.052, -0.035), (-0.6, -0.8, 0)),
        ((-0.02, -0.074, 0.07), (-0.1, -1, 0.05)),
        ((0.055, -0.064, 0.162), (0.4, -0.85, 0.4)),
        ((0.076, -0.01, 0.208), (0.3, -0.1, 1)),
        ((0.08, 0.047, 0.18), (0.3, 0.8, 0.5)),
        ((0.083, 0.07, 0.05), (0.25, 1, 0)),
        ((0.086, 0.078, -0.12), (0.2, 1, 0)),
        ((0.09, 0.09, -0.27), (0.2, 1, -0.05)),
    ]
    pts = [W + Rc @ Vector(p) * h for p, _ in table]
    # normals point radially away from the spine (up over the shoulder) so the strip never twists
    nrm = [Rc @ Vector((p[0] * 0.6, p[1], max(0.0, p[2] - 0.17) * 4.0)) for p, _ in table]
    widths = [w * h for w in (0.09, 0.1, 0.08, 0.06, 0.08, 0.11, 0.125, 0.13)]
    _ribbon(g, pts, nrm, widths, 0.0035 * h, sp.c["saree"], border=sp.c["border"], bw=0.016 * h)


def _dupatta(g, sp, J):
    h = sp.h
    W, Rc = J["W"], J["Rc"]
    table = [
        ((0.07, 0.06, -0.02), (0.3, 1, 0)), ((0.078, 0.045, 0.17), (0.4, 0.9, 0.3)), ((0.068, -0.012, 0.208), (0.2, 0, 1)),
        ((0.05, -0.066, 0.14), (0.3, -1, 0.2)), ((0.0, -0.076, 0.09), (0, -1, 0)), ((-0.05, -0.066, 0.14), (-0.3, -1, 0.2)),
        ((-0.068, -0.012, 0.208), (-0.2, 0, 1)), ((-0.078, 0.045, 0.17), (-0.4, 0.9, 0.3)), ((-0.07, 0.06, -0.02), (-0.3, 1, 0)),
    ]
    pts = [W + Rc @ Vector(p) * h for p, _ in table]
    nrm = [Rc @ Vector(n) for _, n in table]
    widths = [w * h for w in (0.06, 0.05, 0.04, 0.055, 0.065, 0.055, 0.04, 0.05, 0.06)]
    _ribbon(g, pts, nrm, widths, 0.003 * h, sp.c["dupatta"])


def _soft_box(g, c, R, sx, sy, sz, col, top=None, n=10, p=5.0):
    """Rounded box (superellipse section) centred at c in frame R (x width, y depth, z height)."""
    rings = []
    for z, k in ((-0.5, 0.94), (-0.46, 1.0), (0.46, 1.0), (0.5, 0.93)):
        rings.append(ring(c + R @ Vector((0, 0, z * sz)), R @ X, R @ Vector((0, 1, 0)), sx / 2 * k, sy / 2 * k, n, p,
                          start=math.pi / n))
    g.loft(rings, col, MATTE, cap0=(col, MATTE), cap1=(top or col, MATTE))


def _accessories(g, sp, J, pose):
    h = sp.h
    W, Rc = J["W"], J["Rc"]
    ex = sp.extras
    strap = "#1E1E20"
    if "delivery_bag" in ex:  # insulated delivery box: ~0.42 x 0.26 x 0.44 m, lid band, reflective strip, straps
        col = sp.c["top"]
        sx, sy, sz = 0.42, 0.26, 0.44
        back = 0.064 * h + sy / 2 + 0.01
        c0 = W + Rc @ Vector((0, back, 0.2 * h - sz / 2 + 0.04))
        _soft_box(g, c0, Rc, sx, sy, sz, col, top=blend(col, "#FFFFFF", 0.15), n=12, p=7.0)
        for z, cc_ in ((sz * 0.5 - 0.035, blend(col, "#000000", 0.35)), (-sz * 0.18, "#CFD3D4")):
            rr = [ring(c0 + Rc @ Vector((0, 0, z + dz)), Rc @ X, Rc @ Vector((0, 1, 0)), sx / 2 + 0.004, sy / 2 + 0.004, 12, 7.0,
                       start=math.pi / 12) for dz in (-0.012, 0.012)]
            g.loft(rr, cc_, MATTE)
        for s in (1, -1):
            a = W + Rc @ Vector((s * 0.052 * h, 0.064 * h, 0.17 * h))
            b = W + Rc @ Vector((s * 0.06 * h, 0.0, 0.212 * h))
            cpt = W + Rc @ Vector((s * 0.072 * h, -0.06 * h, 0.13 * h))
            d_ = W + Rc @ Vector((s * 0.08 * h, -0.02 * h, 0.02 * h))
            g.bar(a, b, 0.04, 0.006, strap, up=Rc @ Vector((s * 0.2, 0, 1)), ends=False)
            g.bar(b, cpt, 0.04, 0.006, strap, up=Rc @ Vector((s * 0.3, -1, 0.3)), ends=False)
            g.bar(cpt, d_, 0.035, 0.006, strap, up=Rc @ Vector((s * 0.4, -1, 0)), ends=False)
        g.bar(W + Rc @ Vector((0.07 * h, -0.066 * h, 0.13 * h)), W + Rc @ Vector((-0.07 * h, -0.066 * h, 0.13 * h)), 0.018, 0.006,
              strap, up=Rc @ FWD)
    elif "backpack" in ex:
        col = random.Random(sp.seed).choice(BAGS)
        sx, sy, sz = 0.17 * h, 0.085 * h, 0.21 * h
        c0 = W + Rc @ Vector((0, 0.066 * h + sy / 2, 0.1 * h))
        _soft_box(g, c0, Rc, sx, sy, sz, col, n=10, p=3.2)
        g.ellipsoid(c0 + Rc @ Vector((0, sy * 0.5, -sz * 0.18)), (sx * 0.36, sy * 0.25, sz * 0.22), 6, 3, blend(col, "#000000", 0.2))
        for s in (1, -1):
            a = W + Rc @ Vector((s * 0.05 * h, 0.064 * h, 0.17 * h))
            b = W + Rc @ Vector((s * 0.058 * h, 0.0, 0.211 * h))
            cpt = W + Rc @ Vector((s * 0.07 * h, -0.058 * h, 0.14 * h))
            g.bar(a, b, 0.016 * h, 0.004 * h, strap, up=Rc @ Vector((s * 0.2, 0, 1)), ends=False)
            g.bar(b, cpt, 0.016 * h, 0.004 * h, strap, up=Rc @ Vector((s * 0.3, -1, 0.3)), ends=False)
    if "lanyard" in ex:
        card = W + Rc @ Vector((0, -0.074 * h, 0.1 * h))
        for s in (1, -1):
            g.bar(W + Rc @ Vector((s * 0.03 * h, -0.02 * h, 0.216 * h)), card + Rc @ Vector((0, 0, 0.022 * h)), 0.004 * h,
                  0.002 * h, random.Random(sp.seed).choice(("#C62828", "#1565C0", "#2E7D32", "#212121")))
        g.box(Matrix.Translation(card) @ Rc.to_4x4(), 0.034 * h, 0.003 * h, 0.046 * h, "#F4F4F0")
    if "slingbag" in ex or "handbag" in ex:
        rngb = random.Random(sp.seed + 11)
        col = rngb.choice(("#6B3E26", "#1F1F22", "#B5835A", "#8E2447", "#D8C7A8"))
        s = 1 if sp.seed % 2 else -1
        if "slingbag" in ex:
            bc = W + Rc @ Vector((s * 0.112 * h, 0.0, -0.045 * h))
            _soft_box(g, bc, Rc @ rz(math.pi / 2), 0.13 * h, 0.035 * h, 0.1 * h, col, n=8, p=4.0)
            g.bar(bc + Rc @ Vector((0, 0, 0.05 * h)), W + Rc @ Vector((-s * 0.05 * h, -0.068 * h, 0.2 * h)), 0.008 * h, 0.003 * h,
                  "#2A211C")
            g.bar(W + Rc @ Vector((-s * 0.05 * h, -0.068 * h, 0.2 * h)), W + Rc @ Vector((-s * 0.06 * h, 0.05 * h, 0.21 * h)),
                  0.008 * h, 0.003 * h, "#2A211C")
        else:  # handbag on the forearm crook
            E = J[("E", s)]
            bc = E + Vector((0, 0, -0.07 * h)) + J["Rc"] @ Vector((s * 0.03 * h, 0, 0))
            _soft_box(g, bc, J["Rp"] @ rz(math.pi / 2), 0.16 * h, 0.05 * h, 0.1 * h, col, n=8, p=3.5)
            g.bar(E + Vector((0, 0, 0.012 * h)), bc + Vector((0, 0.03 * h, 0.05 * h)), 0.006 * h, 0.006 * h, "#2A211C")
            g.bar(E + Vector((0, 0, 0.012 * h)), bc + Vector((0, -0.03 * h, 0.05 * h)), 0.006 * h, 0.006 * h, "#2A211C")
    s = J.get("carry")
    if s is not None and sp.carry:
        Wr = J[("Wr", s)]
        R = J["Rp"] @ rz(math.pi / 2)
        rngc = random.Random(sp.seed + 23)
        if sp.carry == "cloth_bag":
            col = rngc.choice(("#D9C9A3", "#3E6FB0", "#B3261E", "#6A8F3A", "#E2D8C4"))
            sx, sy, sz = 0.3, 0.07, 0.34
        elif sp.carry == "office_bag":
            col = rngc.choice(("#1F1F22", "#2B2E36", "#4A3426"))
            sx, sy, sz = 0.38, 0.1, 0.28
        else:
            col = rngc.choice(("#F2F0EA", "#E6DCC0", "#D0D8DA"))
            sx, sy, sz = 0.26, 0.14, 0.3
        top = Wr + Vector((0, 0, -0.06 * h))
        _soft_box(g, top + Vector((0, 0, -sz / 2)), R, sx, sy, sz, col, n=8, p=3.0 if sp.carry != "office_bag" else 5.0)
        for dx in (-0.06, 0.06):
            g.bar(top + R @ Vector((dx, 0, 0)), Wr + Vector((0, 0, -0.005)), 0.012, 0.006, col if sp.carry != "office_bag" else "#141414",
                  up=R @ Vector((0, 1, 0)))
    if "helmet_hand" in ex:
        s = -1 if sp.seed % 2 else 1
        Wr = J[("Wr", s)]
        hc = Wr + Vector((0, 0, -0.1))
        g.ellipsoid(hc, (0.13, 0.15, 0.13), 10, 6, sp.helmet_col, PAINT,
                    colfn=lambda cc: (("#1E2429", GLOSS) if cc.y < -0.05 and cc.z > -0.04 else (sp.helmet_col, PAINT)))
    if "phone" in J:
        pc, R = J["phone"]
        g.box(Matrix.Translation(pc) @ R.to_4x4() @ Matrix.Rotation(-0.9, 4, "X"), 0.04 * h, 0.005 * h, 0.085 * h, "#141516",
              GLOSS)


def person_geo(sp, pose="walk", rig=None, phase=None, variant=None, hold=None):
    """Build one character into a fresh Geo (person frame). Returns (geo, joints)."""
    g = Geo()
    J = solve(sp, pose, rig=rig, phase=phase, variant=variant, hold=hold)
    hipk = _torso(g, sp, J)
    _neck(g, sp, J)
    _legs(g, sp, J)
    _arms(g, sp, J)
    _skirts(g, sp, J, hipk)
    _head(g, sp, J)
    _accessories(g, sp, J, pose)
    return g, J


GUARDIANS = ("saree", "salwar", "shirt_m", "kurta_w", "office_m", "saree")


def person(kit, seed, pose="walk", outfit=None, phase=None, variant=None, seat=0.45):
    """Bengaluru pedestrian at the origin facing −y. One vertex-coloured material, ≤ 1.8k tris.

    Walking school children (every other seed) come with a parent holding their hand, 0.42 m to their right.
    `seat` is the seat height for pose="sit" (the seat's front edge is at y ≈ −0.1)."""
    sp = Spec(seed, outfit)
    rig = {"seat": seat} if pose == "sit" else None
    if pose == "walk" and sp.child and seed % 2 == 0:
        ph = phase if phase is not None else (seed * 0.618 + 0.13) % 1.0
        ad = Spec(seed * 11 + 5, GUARDIANS[seed % len(GUARDIANS)])
        ad.carry = None
        ad.extras -= {"handbag", "helmet_hand"}
        off = Vector((-0.42, 0.0, 0.0))  # parent walks on the child's right (−x)
        grip = Vector((-0.21, -0.06, min(0.8, 0.8 * sp.h - 0.2)))
        g, _ = person_geo(sp, pose, phase=ph, variant=variant, hold={-1: grip})
        ga, _ = person_geo(ad, pose, phase=ph + 0.03, hold={1: grip - off})
        g.merge(ga, Matrix.Translation(off))
        commit(kit, g, grime=0.25, grime_top=0.25, seed=seed, ramp=0.3, crease=0.16)
        return g.tris()
    g, _ = person_geo(sp, pose, rig=rig, phase=phase, variant=variant)
    commit(kit, g, grime=0.25, grime_top=0.25, seed=seed, ramp=0.3, ramp_h=max(sp.h, 1.0), crease=0.16)
    return g.tris()


# ================================================================ vehicle parts ===
def wheel(g, c, r, w, rim_r=None, n=14, tyre=TYRE, rim=RIM, style="disc", spokes=0, hub=None, lite=False,
          outboard=None, rim_mat=None, pattern=None):
    """Tyre + rim with the axle along x. style: disc | alloy | spoke | hubcap. lite: fewer tyre bands, one-band rims.

    outboard: +1/-1 = only that side gets the detailed rim face (the hidden inboard side is a dark disc).
    rim_mat: material for the rim face (default METAL). pattern: spokes for style="alloy" when not lite
    (int = number of spokes; holes are open and show a brake disc behind)."""
    c = Vector(c)
    rim_r = rim_r or r * 0.62
    rim_mat = rim_mat or METAL
    th = r - rim_r
    if lite:
        prof = [(rim_r, -w * 0.42), (r - th * 0.3, -w * 0.5), (r, -w * 0.22), (r, w * 0.22), (r - th * 0.3, w * 0.5),
                (rim_r, w * 0.42)]
    else:  # bead, bulging sidewall, rounded shoulder, flat tread
        prof = [(rim_r * 1.01, -w * 0.43), (rim_r + th * 0.45, -w * 0.5), (r - th * 0.12, -w * 0.45),
                (r, -w * 0.28), (r, w * 0.28), (r - th * 0.12, w * 0.45), (rim_r + th * 0.45, w * 0.5),
                (rim_r * 1.01, w * 0.43)]
    angs = [k / n * TAU for k in range(n)]
    rings = [[c + Vector((x, rad * math.cos(a), rad * math.sin(a))) for a in angs] for rad, x in prof]
    rc = (r + rim_r) / 2
    verts = [p for rr in rings for p in rr]
    faces, cols = [], []
    side_col = blend(tyre, "#3A3836", 0.18)
    for i in range(len(rings) - 1):
        tread = abs(prof[i][1]) < w * 0.3 and abs(prof[i + 1][1]) < w * 0.3
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
            cols.append((tyre if tread or lite else side_col, MATTE))

    def inside(p):
        q = p - c
        yz = Vector((0, q.y, q.z))
        return c + (yz.normalized() * rc if yz.length > 1e-9 else yz)

    g.add(verts, faces, cols=cols, orient=inside)
    for s in (-1, 1):
        x0 = c + Vector((s * w * 0.4, 0, 0))
        if outboard is not None and s != outboard:
            g.disc(c + Vector((s * w * 0.3, 0, 0)), Vector((s, 0, 0)), rim_r * 1.02, n, "#141414", up=UP)
            continue
        if style == "spoke":
            r_in = rim_r * 0.86
            outer = [x0 + Vector((0, rim_r * math.cos(a), rim_r * math.sin(a))) for a in angs]
            inner = [x0 + Vector((-s * w * 0.1, r_in * math.cos(a), r_in * math.sin(a))) for a in angs]
            vv = outer + inner
            ff = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
            g.add(vv, ff, rim, rim_mat, orient=c)
            continue
        x1 = c + Vector((s * w * 0.3, 0, 0))
        if lite:  # rim lip straight to a flat hub fan
            outer = [x0 + Vector((0, rim_r * math.cos(a), rim_r * math.sin(a))) for a in angs]
            centre = x1 + Vector((s * w * 0.05, 0, 0))
            ff = [(k, (k + 1) % n, n) for k in range(n)]
            cc = [(("#2A2B2D", MATTE) if style == "alloy" and k % 3 == 1 else (rim, rim_mat)) for k in range(n)]
            g.add(outer + [centre], ff, cols=cc, orient=c)
            continue
        if style == "alloy" and pattern:
            _car_alloy_face(g, c, s, w, rim_r, n, rim, rim_mat, pattern, hub)
            continue
        r2 = rim_r * 0.9
        outer = [x0 + Vector((0, rim_r * math.cos(a), rim_r * math.sin(a))) for a in angs]
        mid = [x1 + Vector((0, r2 * math.cos(a), r2 * math.sin(a))) for a in angs]
        hubr = rim_r * 0.35
        inner = [x1 + Vector((s * w * 0.03, hubr * math.cos(a), hubr * math.sin(a))) for a in angs]
        centre = x1 + Vector((s * w * 0.06, 0, 0))
        vv = outer + mid + inner + [centre]
        ff, cc = [], []
        for k in range(n):
            k2 = (k + 1) % n
            ff.append((k, k2, n + k2, n + k))
            cc.append((shade(rim, 0.55), rim_mat))
            ff.append((n + k, n + k2, 2 * n + k2, 2 * n + k))
            if style == "alloy":
                cc.append(("#2A2B2D", MATTE) if k % 3 == 1 else (rim, rim_mat))
            elif style == "hubcap":
                cc.append(("#2A2B2D", MATTE) if k % 4 == 2 else (rim, PAINT))
            else:
                cc.append((rim, rim_mat))
            ff.append((2 * n + k, 2 * n + k2, 3 * n))
            cc.append((hub or rim, rim_mat))
        g.add(vv, ff, cols=cc, orient=c)
    if style == "spoke":
        hub_r = hub or 0.06
        g.tube([c + Vector((-w * 0.6, 0, 0)), c + Vector((w * 0.6, 0, 0))], [hub_r, hub_r], side=UP, n=8, col=RIM_DARK,
               mat=rim_mat, round0=0.1, round1=0.1)
        for k in range(spokes):
            a = k / spokes * TAU
            s = 1 if k % 2 else -1
            p0 = c + Vector((s * w * 0.45, hub_r * 0.8 * math.cos(a + 0.3), hub_r * 0.8 * math.sin(a + 0.3)))
            p1 = c + Vector((0, rim_r * 0.86 * math.cos(a), rim_r * 0.86 * math.sin(a)))
            g.bar(p0, p1, 0.006, 0.006, "#B9BDC0", rim_mat, up=X, ends=False)


def _car_alloy_face(g, c, s, w, rim_r, n, rim, rim_mat, spokes, hub):
    """Multi-spoke alloy: lip, dished spokes to a centre cap, open windows onto a brake disc + caliper."""
    xo = s * w * 0.42
    xs = s * w * 0.3
    xh = s * w * 0.36
    hubr = rim_r * 0.3
    ang = [k / n * TAU for k in range(n)]
    lip = [c + Vector((xo, rim_r * math.cos(a), rim_r * math.sin(a))) for a in ang]
    lip2 = [c + Vector((xo - s * 0.012, rim_r * 0.9 * math.cos(a), rim_r * 0.9 * math.sin(a))) for a in ang]
    hubring = [c + Vector((xh, hubr * math.cos(a), hubr * math.sin(a))) for a in ang]
    ctr = c + Vector((xh + s * 0.01, 0, 0))
    vv = lip + lip2 + hubring + [ctr]
    ff, cc = [], []
    per = n // spokes if spokes and n % spokes == 0 else 2
    for k in range(n):
        k2 = (k + 1) % n
        ff.append((k, k2, n + k2, n + k))
        cc.append((rim, rim_mat))
        if k % per < max(1, per // 2):
            ff.append((n + k, n + k2, 2 * n + k2, 2 * n + k))
            cc.append((rim, rim_mat))
        ff.append((2 * n + k, 2 * n + k2, 3 * n))
        cc.append((hub or shade(rim, 0.7), rim_mat))
    g.add(vv, ff, cols=cc, orient=c)
    # barrel (dark) + brake disc and caliper seen through the windows
    g.disc(c + Vector((xs * 0.2, 0, 0)), Vector((s, 0, 0)), rim_r * 0.92, n, "#1A1A1B", up=UP)
    g.disc(c + Vector((xs * 0.45, 0, 0)), Vector((s, 0, 0)), rim_r * 0.72, 12, "#5E6164", METAL, up=UP)
    g.cube(c + Vector((xs * 0.55, rim_r * 0.35, rim_r * 0.45)), (0.03, 0.07, 0.09), "#3C3E41", MATTE)


def z_loft_rings(secs, n=12, p=2.4, cx=0.0):
    """Rings in horizontal planes: secs [(z, cy, a (x half), b (y half))]."""
    return [ring(Vector((cx, cy, z)), X, Vector((0, 1, 0)), a, b, n, p) for z, cy, a, b in secs]


def y_loft_rings(secs, n=12, p=2.4):
    """Rings in x-z planes: secs [(y, cx, cz, a (x half), b (z half)[, p])]."""
    out = []
    for s in secs:
        y, cx, cz, a, b = s[:5]
        pp = s[5] if len(s) > 5 else p
        out.append(ring(Vector((cx, y, cz)), X, UP, a, b, n, pp))
    return out


def plate(g, c, w, hgt, col, normal=FWD, chars=True, two_line=None):
    """Number plate: a thin backing box plus a UV-mapped face from the registration atlas (g.reg picks the number;
    yellow = commercial). Two-line layout is used automatically for near-square plates."""
    c, normal = Vector(c), Vector(normal).normalized()
    u = perp(normal, UP).cross(normal) if abs(normal.z) < 0.9 else X
    m = Matrix((u, normal, u.cross(normal))).transposed()
    g.box(Matrix.Translation(c) @ m.to_4x4(), w + 0.01, 0.01, hgt + 0.01, "#1A1A1A")
    if not chars:
        return
    up_ = normal.cross(u).normalized()
    if up_.z < 0:
        up_ = -up_
    right = up_.cross(normal).normalized()  # image x runs left→right as seen from the front
    two = (w / hgt < 3.0) if two_line is None else two_line
    uv = plate_cell(g.reg, yellow=(col == PLATE_Y), two_line=two)
    p = c + normal * 0.0062
    corners = [p - right * w / 2 - up_ * hgt / 2, p + right * w / 2 - up_ * hgt / 2, p + right * w / 2 + up_ * hgt / 2,
               p - right * w / 2 + up_ * hgt / 2]
    mm = g._xf[-1]
    g.plates.append(([mm @ q for q in corners], uv))


# ================================================================ two-wheelers ===
# about one rider in eight is on a delivery run (red/orange box); the rest are commuters
RIDER_OUTFITS = ("jeans_m", "shirt_m", "office_w", "jeans_m", "kurta_w", "office_m", "shirt_m", "delivery", "jeans_w",
                 "khaki", "shirt_m", "salwar", "jeans_m", "office_m", "shirt_m", "kurta_w", "jeans_m")


def _rider_spec(seed, role="rider", outfit=None):
    rng = random.Random(seed * 13 + 5)
    if outfit is None:
        if role == "rider":  # stride through a shuffled wardrobe so neighbouring seeds never share an outfit
            outfit = RIDER_OUTFITS[(seed * 3 + 3) % len(RIDER_OUTFITS)]
        else:
            outfit = rng.choice(("saree", "salwar", "jeans_w", "school_b", "jeans_m", "salwar", "kurta_w", "saree"))
    helmet = role == "rider" or rng.random() < 0.3
    return Spec(seed * 7 + (1 if role == "rider" else 2), outfit, helmet=helmet, rider_role=role)


def _add_rider(g, sp, rig):
    pg, _ = person_geo(sp, "ride", rig=rig)
    g.grime = 0.15
    g.merge(pg, grime=0.15)
    g.grime = 1.0
    return pg.tris()


def _tw_tyre(g, c, r, w, rim_r, n=16):
    """Two-wheeler tyre (axle along x): rounded tread + bulged sidewalls, tread a shade darker."""
    c = Vector(c)
    th = r - rim_r
    prof = [(rim_r, -w * 0.36), (rim_r + th * 0.62, -w * 0.5), (r, 0.0), (rim_r + th * 0.62, w * 0.5), (rim_r, w * 0.36)]
    rings = [[c + Vector((x, rad * math.cos(k / n * TAU), rad * math.sin(k / n * TAU))) for k in range(n)]
             for rad, x in prof]
    wall, tread = "#2A2A2B", "#1A1A1B"
    g.loft(rings, colfn=lambda i, k, cc: ((tread if i in (1, 2) else wall), MATTE), closed=True)


def _tw_alloy(g, c, r, w, rim_r, rim_col, rim_mat, sides=(-1, 1), n=12, spokes=5):
    """Scooter alloy wheel: tyre, rim lip, dark well, `spokes` flat spokes and a hub cap on each visible side."""
    c = Vector(c)
    _tw_tyre(g, c, r, w, rim_r, 16)
    angs = [k / n * TAU for k in range(n)]
    for s in sides:
        xo, xi = s * w * 0.36, s * w * 0.26
        lip = [c + Vector((xo, rim_r * math.cos(a), rim_r * math.sin(a))) for a in angs]
        inner = [c + Vector((xi, rim_r * 0.84 * math.cos(a), rim_r * 0.84 * math.sin(a))) for a in angs]
        g.loft([lip, inner], rim_col, rim_mat, closed=True)
        g.disc(c + Vector((s * w * 0.06, 0, 0)), Vector((s, 0, 0)), rim_r * 0.86, n, "#161718", MATTE)
        hub = c + Vector((s * w * 0.3, 0, 0))
        for k in range(spokes):
            a = k / spokes * TAU + 0.3
            d = Vector((0, math.cos(a), math.sin(a)))
            t = Vector((0, -math.sin(a), math.cos(a)))
            p0 = hub + d * rim_r * 0.2
            p1 = c + Vector((xi, 0, 0)) + d * rim_r * 0.84
            wd0, wd1 = rim_r * 0.2, rim_r * 0.12
            g.add([p0 - t * wd0, p1 - t * wd1, p1 + t * wd1, p0 + t * wd0], [(0, 1, 2, 3)], rim_col, rim_mat,
                  orient=c - Vector((s, 0, 0)))
        g.disc(hub + Vector((s * 0.004, 0, 0)), Vector((s, 0, 0)), rim_r * 0.24, 7, rim_col, rim_mat)


def _tw_spoked(g, c, r, w, rim_r, n=12, spokes=18, rim_col="#C9CDD1", hub_col="#9A9EA2", drum=0.075):
    """Motorcycle spoked wheel: tyre, chrome channel rim, drum-brake hub and thin 3-sided laced spokes."""
    c = Vector(c)
    _tw_tyre(g, c, r, w, rim_r, 14)
    angs = [k / n * TAU for k in range(n)]
    rim = [[c + Vector((x, rad * math.cos(a), rad * math.sin(a))) for a in angs]
           for rad, x in ((rim_r * 1.01, -w * 0.4), (rim_r * 0.92, 0.0), (rim_r * 1.01, w * 0.4))]
    g.loft(rim, rim_col, METAL, closed=True)
    g.tube([c + Vector((-w * 0.6, 0, 0)), c + Vector((w * 0.6, 0, 0))], [drum, drum * 0.8], side=UP, n=8,
           col=hub_col, mat=METAL, round0=0.15, round1=0.15)
    sw = 0.005
    for k in range(spokes):  # laced spokes: flat ribbons facing sideways (read as thin wires from any side)
        a = k / spokes * TAU
        s = 1 if k % 2 else -1
        p0 = c + Vector((s * w * 0.3, drum * 0.75 * math.cos(a + 0.45 * s), drum * 0.75 * math.sin(a + 0.45 * s)))
        p1 = c + Vector((s * w * 0.08, rim_r * 0.92 * math.cos(a), rim_r * 0.92 * math.sin(a)))
        d = (p1 - p0).normalized()
        t = X.cross(d).normalized() * sw
        g.add([p0 - t, p1 - t, p1 + t, p0 + t], [(0, 1, 2, 3)], "#C4C8CB", METAL, orient=c - Vector((s, 0, 0)))


def _tw_mirror(g, base, head, r=(0.05, 0.013, 0.037), stalk="#151515", stalk_mat=MATTE):
    """Mirror on a stalk: stalk tube, black oval head, glass facing the rider (+y)."""
    base, head = Vector(base), Vector(head)
    g.tube([base, head], [0.008, 0.006], side=Vector((0, 1, 0)), n=4, col=stalk, mat=stalk_mat, round0=0.0)
    g.ellipsoid(head + Vector((0, 0.004, 0.02)), r, 8, 3, "#151515", PAINT)
    g.disc(head + Vector((0, 0.004 + r[1] * 0.9, 0.02)), Vector((0, 1, 0)), r[0] * 0.85, 8, "#8FA0AE", GLOSS,
           a=r[0] * 0.85, b=r[2] * 0.82)


def _tw_indicator(g, mount, tip, col=AMBER):
    """Stalk indicator: short black stalk and an amber lens."""
    mount, tip = Vector(mount), Vector(tip)
    g.tube([mount, tip], [0.007, 0.007], side=UP, n=3, col="#151515", cap0=False, cap1=False)
    d = (tip - mount).normalized()
    g.ellipsoid(tip + d * 0.02, (0.018 + abs(d.x) * 0.012, 0.018 + abs(d.y) * 0.012, 0.016), 6, 3, col, GLOSS)


def _tw_spring(g, a, b, r, n_coils=7, spring="#B3261E", body="#1B1B1B"):
    """Shock absorber: dark body with a coloured coil spring faked by alternating bands."""
    a, b = Vector(a), Vector(b)
    pts = [a.lerp(b, t / (2 * n_coils)) for t in range(2 * n_coils + 1)]
    rr = [r * (1.0 if i % 2 else 0.8) for i in range(len(pts))]
    g.tube(pts, rr, side=X, n=4, colfn=lambda i, k, cc: ((spring if i % 2 == 0 else body), PAINT), round0=0.2, round1=0.2)


def _scooter_body(g, rng, paint):
    """Activa-class scooter (1.83 × 0.70 × 1.16 m, wb 1.26, 12"/10" alloys). Returns anchor points for riders."""
    fa, ra = -0.63, 0.63
    rf, rr_ = 0.234, 0.217
    body_trim = rng.choice(("#26282A", "#3B3D40", "#26282A"))
    inner = rng.choice(("#2B2D30", "#3E4043", "#4A4C4F"))
    alloy_dark = rng.random() < 0.55
    rim_col, rim_mat = ("#2E3033", PAINT) if alloy_dark else ("#B9BDC1", METAL)
    _tw_alloy(g, (0, fa, rf), rf, 0.09, 0.152, rim_col, rim_mat)
    _tw_alloy(g, (0, ra, rr_), rr_, 0.1, 0.127, rim_col, rim_mat, sides=(-1,))
    # front telescopic fork: silver sliders, dark upper tubes
    for s in (-1, 1):
        g.tube([(s * 0.062, fa, rf), (s * 0.06, fa + 0.05, 0.4), (s * 0.057, fa + 0.09, 0.62)], [0.022, 0.02, 0.018], n=6,
               colfn=lambda i, k, cc: (("#A9ADB1", METAL) if i == 0 else ("#2A2C2E", PAINT)), side=X)
    # front mudguard: C-section shell hugging the tyre
    arc = []
    for k in range(7):
        t = math.radians(-40 + k * 20)
        arc.append(Vector((0, fa - math.sin(t) * (rf + 0.03), rf + math.cos(t) * (rf + 0.03))))
    g.tube(arc, [(0.07, 0.014)] * 7, side=X, n=5, col=paint, mat=PAINT, p=5.0, round0=0.3, round1=0.3)
    # apron / front leg shield: each level is a closed ring, bulged front arc + flat inner panel
    levels = [  # z, edge y, half width, front bulge, thickness
        (0.33, -0.745, 0.08, 0.03, 0.06), (0.43, -0.77, 0.15, 0.05, 0.06), (0.58, -0.785, 0.215, 0.065, 0.062),
        (0.74, -0.77, 0.255, 0.074, 0.07), (0.86, -0.735, 0.26, 0.072, 0.085), (0.945, -0.69, 0.225, 0.06, 0.095),
        (0.99, -0.65, 0.13, 0.04, 0.09),
    ]
    nf, nb = 10, 4

    def lvl(z):
        z = clamp(z, levels[0][0], levels[-1][0])
        for a, b in zip(levels, levels[1:]):
            if a[0] <= z <= b[0]:
                t = (z - a[0]) / (b[0] - a[0])
                return tuple(a[i] + (b[i] - a[i]) * t for i in range(5))
        return levels[-1]

    def front_y(x, z):
        _, yc, a, df, _ = lvl(z)
        return yc - df * max(0.0, 1 - (x / a) ** 2) ** 0.45

    ap = []
    for z, yc, a, df, th in levels:
        pts = []
        for k in range(nf + 1):
            t = math.pi * k / nf
            pts.append(Vector((a * math.cos(t), yc - df * math.sin(t) ** 0.9, z)))
        for k in range(1, nb):
            t = math.pi + math.pi * k / nb
            pts.append(Vector((a * 0.94 * math.cos(t), yc + th + 0.012 * abs(math.sin(t)), z)))
        ap.append(pts)

    def ap_col(i, k, cc):
        if k > nf:
            return (inner, MATTE)
        return (paint, PAINT)

    g.loft(ap, colfn=ap_col, cap0=(paint, PAINT), cap1=(paint, PAINT))
    # V garnish (chrome) converging into the dark centre nose strip
    vx = [(0.17, 0.9), (0.085, 0.76), (0.0, 0.64)]
    for s in (-1, 1):
        pts = [Vector((s * x, front_y(x, z) + 0.001, z)) for x, z in vx]
        for a, b in zip(pts, pts[1:]):
            g.bar(a, b, 0.024, 0.012, "#D2D5D8", METAL, up=Vector((0, -1, 0)))
    nose = [Vector((0, front_y(0, z) - 0.005, z)) for z in (0.64, 0.56, 0.47, 0.4)]
    g.tube(nose, [(0.028, 0.01), (0.024, 0.01), (0.02, 0.01), (0.014, 0.008)], side=X, n=4, col="#1E1F21", mat=GLOSS,
           round0=0.0, round1=0.3)
    # front indicators on the apron shoulders
    for s in (-1, 1):
        x = 0.19
        g.ellipsoid((s * x, front_y(x, 0.87) + 0.004, 0.87), (0.045, 0.02, 0.016), 6, 3, AMBER, GLOSS)
    plate(g, (0, front_y(0, 0.53) - 0.004, 0.53), 0.16, 0.08, PLATE_W, normal=Vector((0, -1, -0.12)))
    # floorboard with ribbed rubber mat
    fb = y_loft_rings([(-0.66, 0, 0.3, 0.16, 0.045), (-0.58, 0, 0.3, 0.19, 0.05), (-0.05, 0, 0.3, 0.19, 0.05),
                       (0.05, 0, 0.31, 0.17, 0.05)], n=12, p=4.0)

    def fb_col(i, k, cc):
        if cc.z > 0.335:
            return ("#1B1B1C", MATTE)
        return (body_trim, PAINT)

    g.loft(fb, colfn=fb_col, cap0=(body_trim, PAINT), cap1=(body_trim, PAINT))
    # rear body: rises from the floorboard, full at the side panels, tapering to the tail lamp
    rb = [(-0.04, 0, 0.47, 0.12, 0.13), (0.07, 0, 0.505, 0.17, 0.17), (0.28, 0, 0.52, 0.2, 0.19),
          (0.58, 0, 0.535, 0.197, 0.18), (0.76, 0, 0.57, 0.168, 0.145), (0.87, 0, 0.605, 0.125, 0.105),
          (0.915, 0, 0.625, 0.085, 0.075)]

    def rb_col(i, k, cc):
        s0 = rb[min(i + 1, len(rb) - 1)]
        if cc.z < s0[2] - s0[4] * 0.45:
            return (body_trim, PAINT)
        return (paint, PAINT)

    g.loft(y_loft_rings(rb, n=12, p=2.4), colfn=rb_col, cap0=(paint, PAINT), cap1=(paint, PAINT), round1=0.02)
    # engine / CVT casing on the left (+x); single shock above it
    g.loft(y_loft_rings([(0.02, 0.11, 0.27, 0.05, 0.08), (0.12, 0.125, 0.26, 0.075, 0.11), (0.5, 0.125, 0.235, 0.07, 0.1),
                         (0.66, 0.12, 0.225, 0.06, 0.085), (0.72, 0.1, 0.22, 0.04, 0.06)], n=10, p=2.8),
           "#34373A", MATTE, cap0=("#34373A", MATTE), cap1=("#34373A", MATTE), round1=0.02, round0=0.02)
    g.disc((0.19, 0.63, 0.22), X, 0.05, 8, "#9A9EA2", METAL)
    _tw_spring(g, (0.14, 0.66, 0.3), (0.13, 0.56, 0.52), 0.026, 3, spring=rng.choice(("#B3261E", "#1B1B1B", "#8C9094")))
    # silencer (right, −x): black can with a chrome heat guard
    g.tube([(-0.04, 0.05, 0.18), (-0.11, 0.25, 0.2), (-0.15, 0.45, 0.27), (-0.16, 0.62, 0.32), (-0.16, 0.84, 0.36)],
           [0.022, 0.03, 0.052, 0.056, 0.05], side=UP, n=8, col="#202123", mat=PAINT, round1=0.3)
    guard = [Vector((-0.2, y, z)) for y, z in ((0.44, 0.31), (0.58, 0.35), (0.72, 0.38))]
    g.tube(guard, [(0.012, 0.04)] * 3, side=UP, n=6, col="#C9CDD1", mat=METAL)
    g.disc((-0.16, 0.894, 0.37), Vector((0, 1, 0.2)), 0.02, 6, "#0E0E0E")
    # seat: long dual seat, stitched edge band
    seat_col = rng.choice((SEAT, SEAT, "#3A2A20", "#2B2B30"))
    seat = y_loft_rings([(-0.05, 0, 0.7, 0.1, 0.03), (0.0, 0, 0.72, 0.15, 0.045), (0.3, 0, 0.733, 0.172, 0.05),
                         (0.65, 0, 0.752, 0.152, 0.05), (0.77, 0, 0.758, 0.118, 0.04), (0.81, 0, 0.752, 0.06, 0.02)],
                        n=10, p=3.0)

    def seat_col_fn(i, k, cc):
        return (shade(seat_col, 0.7) if k in (2, 3, 7, 8) else seat_col, MATTE)

    g.loft(seat, colfn=seat_col_fn, cap0=(seat_col, MATTE), cap1=(seat_col, MATTE))
    # grab rail looping round the seat tail, tail lamp, indicators, number-plate holder
    rail_col = rng.choice(("#C9CDD1", "#2A2C2E", "#C9CDD1"))
    rail = [(0.18, 0.46, 0.66), (0.19, 0.66, 0.69), (0.17, 0.82, 0.71), (0.09, 0.9, 0.72), (-0.09, 0.9, 0.72),
            (-0.17, 0.82, 0.71), (-0.19, 0.66, 0.69), (-0.18, 0.46, 0.66)]
    g.tube(rail, [0.014] * 8, side=UP, n=5, col=rail_col, mat=METAL if rail_col != "#2A2C2E" else PAINT)
    g.ellipsoid((0, 0.918, 0.615), (0.1, 0.03, 0.04), 10, 3, LAMP_RED, LAMP)
    for s in (-1, 1):
        g.ellipsoid((s * 0.115, 0.895, 0.59), (0.03, 0.022, 0.016), 6, 3, AMBER, GLOSS)
    g.loft(y_loft_rings([(0.8, 0, 0.47, 0.09, 0.05), (0.9, 0, 0.45, 0.1, 0.045), (0.97, 0, 0.42, 0.11, 0.035)], n=8,
                        p=3.0), body_trim, PAINT, cap0=(body_trim, PAINT), cap1=(body_trim, PAINT))
    plate(g, (0, 0.99, 0.43), 0.2, 0.1, PLATE_W, normal=Vector((0, 1, 0.15)))
    # handlebar cover with the headlamp across its face, speedo on top, integrated grips
    hb = z_loft_rings([(0.92, -0.56, 0.085, 0.07), (0.97, -0.572, 0.19, 0.1), (1.02, -0.58, 0.235, 0.11),
                       (1.08, -0.575, 0.2, 0.095), (1.12, -0.558, 0.09, 0.05)],
                      n=12, p=2.6)

    def hb_col(i, k, cc):
        if cc.z > 1.08 and cc.y > -0.6:
            return (PLASTIC, PAINT)
        return (paint, PAINT)

    g.loft(hb, colfn=hb_col, cap0=(paint, PAINT), cap1=(PLASTIC, PAINT))
    g.ellipsoid((0, -0.672, 1.015), (0.12, 0.03, 0.042), 12, 3, LENS, LAMP)
    g.disc((0, -0.52, 1.118), Vector((0, 0.45, 1)), 0.055, 10, "#101112", GLOSS)
    g.disc((0, -0.519, 1.121), Vector((0, 0.45, 1)), 0.035, 8, "#C9D0D6", GLOSS)
    # steering column cover between the apron and the handlebar cover
    g.tube([(0, -0.62, 0.9), (0, -0.585, 0.96)], [(0.06, 0.05)] * 2, side=X, n=8, col=paint, mat=PAINT, cap0=False)
    for s in (-1, 1):
        g.tube([(s * 0.22, -0.54, 1.01), (s * 0.36, -0.52, 1.0)], [0.019, 0.019], side=UP, n=6, col="#151515",
               round0=0.0, round1=0.5)
        g.bar((s * 0.22, -0.6, 1.025), (s * 0.35, -0.595, 1.01), 0.014, 0.008, "#A6AAAE", METAL)
        _tw_mirror(g, (s * 0.2, -0.56, 1.09), (s * 0.28, -0.585, 1.2))
    # pillion footrests + saree guard (left) + side stand
    for s in (-1, 1):
        g.bar((s * 0.17, 0.3, 0.3), (s * 0.24, 0.3, 0.3), 0.04, 0.018, "#151515")
    g.tube([(0.12, 0.3, 0.33), (0.165, 0.5, 0.45), (0.16, 0.72, 0.42), (0.13, 0.86, 0.33)], [0.008] * 4, side=Vector((0, 1, 0)),
           n=5, col="#1E1E1E")
    return {"seat": (0, 0.1, 0.745), "pillion": (0, 0.5, 0.77), "grips": 0.33, "grip_y": -0.53, "grip_z": 1.0,
            "floor": (-0.3, 0.355), "pegs": (0.215, 0.3, 0.32), "side_foot": (0.3, 0.42, 0.24)}


def _moto_body(g, rng, paint):
    """Commuter motorcycle, Splendor-class (2.0 × 0.72 × 1.05 m, wb 1.24, 18-inch spoked wheels), nose toward −y."""
    fa, ra = -0.62, 0.62
    r = 0.29
    black_rims = rng.random() < 0.3
    rim_c = "#26282A" if black_rims else "#C9CDD1"
    _tw_spoked(g, (0, fa, r), r, 0.075, 0.228, spokes=16, rim_col=rim_c, drum=0.07)
    _tw_spoked(g, (0, ra, r), r, 0.085, 0.228, spokes=16, rim_col=rim_c, drum=0.09)
    trim = rng.choice(("#C7CBCE", "#B3261E", "#2F5DA8", "#D9A21B", "#1B1B1B"))
    if trim == paint:
        trim = "#C7CBCE"
    # front fork: chrome stanchions under black covers, silver sliders
    fork_cols = (("#B8BCC0", METAL), ("#DADDE0", METAL), ("#1B1B1B", PAINT), ("#1B1B1B", PAINT))
    for s in (-1, 1):
        g.tube([(s * 0.07, fa, r), (s * 0.066, -0.535, 0.6), (s * 0.064, -0.49, 0.83)], [0.022, 0.018, 0.027], n=6,
               colfn=lambda i, k, cc: fork_cols[min(i, 3)], side=X)
    g.bar((-0.09, -0.48, 0.86), (0.09, -0.48, 0.86), 0.06, 0.03, "#2A2B2D", PAINT)
    # headlamp in its trapezoid cowl with a painted visor
    cowl = y_loft_rings([(-0.54, 0, 0.87, 0.1, 0.085, 2.6), (-0.61, 0, 0.87, 0.125, 0.1, 2.8), (-0.67, 0, 0.865, 0.12, 0.095, 2.8),
                         (-0.685, 0, 0.865, 0.108, 0.085, 2.8)], n=12)
    g.loft(cowl, colfn=lambda i, k, cc: ((paint if cc.z > 0.87 else "#1B1B1B"), PAINT), cap0=("#1B1B1B", PAINT),
           cap1=("#121314", MATTE))
    g.tube([(0, -0.684, 0.862), (0, -0.692, 0.862)], [(0.09, 0.07), (0.084, 0.064)], side=X, n=16, col="#C9CDD1",
           mat=METAL, cap0=False, cap1=False)  # chrome bezel
    g.tube([(0, -0.688, 0.862), (0, -0.696, 0.862)], [(0.082, 0.062), (0.07, 0.052)], side=X, n=16, col=LENS, mat=LAMP,
           cap0=False, cap1=True, round1=0.2)  # domed lens
    g.ellipsoid((0, -0.605, 0.975), (0.1, 0.075, 0.018), 8, 3, "#2B3238", GLOSS)  # visor screen
    for s in (-1, 1):
        _tw_indicator(g, (s * 0.11, -0.6, 0.84), (s * 0.18, -0.62, 0.84))
    # twin analogue meters, chrome handlebar, grips, levers, mirrors
    for s in (-1, 1):
        base = Vector((s * 0.055, -0.52, 0.985))
        axis = Vector((0, 0.45, 1)).normalized()
        g.tube([base - axis * 0.02, base + axis * 0.02], [0.045, 0.045], side=X, n=8, col="#141414", mat=PAINT,
               round0=0.3, round1=0.0, cap1=False)
        g.disc(base + axis * 0.02, axis, 0.045, 8, "#E7E6E0", GLOSS)
    bar = [(-0.35, -0.4, 1.0), (-0.2, -0.44, 1.01), (0, -0.47, 0.975), (0.2, -0.44, 1.01), (0.35, -0.4, 1.0)]
    g.tube(bar, [0.011] * 5, side=UP, n=5, col="#D5D8DB", mat=METAL)
    for s in (-1, 1):
        g.tube([(s * 0.23, -0.43, 1.01), (s * 0.36, -0.4, 1.0)], [0.018, 0.018], side=UP, n=6, col="#111111", round0=0.0,
               round1=0.5)
        g.bar((s * 0.19, -0.49, 1.02), (s * 0.33, -0.47, 1.005), 0.013, 0.007, "#A6AAAE", METAL)
        _tw_mirror(g, (s * 0.18, -0.46, 1.02), (s * 0.25, -0.5, 1.19), r=(0.042, 0.012, 0.036), stalk="#C9CDD1",
                   stalk_mat=METAL)
    # front mudguard
    arc = [Vector((0, fa - math.sin(math.radians(t)) * (r + 0.03), r + math.cos(math.radians(t)) * (r + 0.03)))
           for t in range(-30, 91, 20)]
    g.tube(arc, [(0.045, 0.012)] * len(arc), side=X, n=6, p=3.0, col=rng.choice((paint, paint, "#C7CBCE")), mat=PAINT)
    # frame backbone, fuel tank with knee recesses + graphics, side panel, seat, tail cowl
    g.tube([(0, -0.46, 0.86), (0, -0.2, 0.72), (0, 0.2, 0.62), (0, 0.55, 0.68)], [0.03, 0.03, 0.028, 0.024], side=X, n=6,
           col="#1B1B1B")
    tank = y_loft_rings([(-0.47, 0, 0.84, 0.06, 0.05), (-0.43, 0, 0.845, 0.12, 0.08), (-0.33, 0, 0.835, 0.158, 0.105),
                         (-0.2, 0, 0.825, 0.162, 0.108), (-0.08, 0, 0.8, 0.14, 0.095), (0.02, 0, 0.775, 0.1, 0.07),
                         (0.07, 0, 0.77, 0.05, 0.04)], n=12, p=2.3)

    def tank_col(i, k, cc):
        if abs(cc.x) > 0.1 and 0.79 < cc.z < 0.835 and -0.4 < cc.y < -0.02:
            return (trim, PAINT)
        if abs(cc.x) > 0.1 and 0.765 < cc.z < 0.782 and -0.36 < cc.y < 0.0:
            return ("#E9E9E6", PAINT)
        if abs(cc.x) > 0.13 and 0.74 < cc.z < 0.77 and -0.16 < cc.y < -0.04:
            return ("#1A1A1A", MATTE)  # rubber knee pads
        return (paint, PAINT)

    g.loft(tank, colfn=tank_col, cap0=(paint, PAINT), cap1=(paint, PAINT), round0=0.02)
    g.disc((0, -0.3, 0.942), UP, 0.035, 8, "#C9CDD1", METAL)
    side = y_loft_rings([(0.0, 0, 0.63, 0.1, 0.08), (0.08, 0, 0.645, 0.135, 0.1), (0.3, 0, 0.66, 0.135, 0.09),
                         (0.4, 0, 0.675, 0.1, 0.06)], n=10, p=3.0)
    g.loft(side, colfn=lambda i, k, cc: ((trim if 0.64 < cc.z < 0.66 and abs(cc.x) > 0.1 else paint), PAINT),
           cap0=(paint, PAINT), cap1=(paint, PAINT))
    seat = y_loft_rings([(-0.04, 0, 0.77, 0.08, 0.03), (0.02, 0, 0.78, 0.13, 0.045), (0.3, 0, 0.79, 0.142, 0.05),
                         (0.55, 0, 0.8, 0.128, 0.045), (0.66, 0, 0.8, 0.07, 0.03)], n=12, p=3.0)
    g.loft(seat, colfn=lambda i, k, cc: ((shade(SEAT, 0.6) if k in (2, 10) else SEAT), MATTE), cap0=(SEAT, MATTE),
           cap1=(SEAT, MATTE))
    g.loft(y_loft_rings([(0.5, 0, 0.7, 0.1, 0.06), (0.7, 0, 0.72, 0.09, 0.055), (0.86, 0, 0.73, 0.06, 0.04)], n=10),
           colfn=lambda i, k, cc: ((trim if abs(cc.x) > 0.07 and 0.7 < cc.z < 0.72 else paint), PAINT),
           cap0=(paint, PAINT), cap1=(paint, PAINT), round1=0.02)
    g.ellipsoid((0, 0.875, 0.72), (0.065, 0.028, 0.035), 8, 3, LAMP_RED, LAMP)
    for s in (-1, 1):
        _tw_indicator(g, (s * 0.05, 0.86, 0.68), (s * 0.14, 0.87, 0.68))
    # chrome carrier / grab rail
    for s in (-1, 1):
        g.tube([(s * 0.13, 0.32, 0.74), (s * 0.14, 0.6, 0.77), (s * 0.12, 0.8, 0.78)], [0.011] * 3, side=UP, n=5,
               col="#D5D8DB", mat=METAL)
        g.bar((s * 0.13, 0.4, 0.74), (s * 0.1, 0.44, 0.62), 0.012, 0.012, "#D5D8DB", METAL)
    g.tube([(-0.12, 0.8, 0.78), (0, 0.84, 0.785), (0.12, 0.8, 0.78)], [0.011] * 3, side=UP, n=5, col="#D5D8DB", mat=METAL)
    for k in range(2):
        y = 0.55 + k * 0.12
        g.bar((-0.13, y, 0.775), (0.13, y, 0.775), 0.01, 0.01, "#D5D8DB", METAL, ends=False)
    # rear mudguard + plate
    rarc = [Vector((0, ra + math.sin(math.radians(t)) * (r + 0.035), r + math.cos(math.radians(t)) * (r + 0.035)))
            for t in range(-20, 91, 22)]
    g.tube(rarc, [(0.065, 0.01)] * len(rarc), side=X, n=5, p=5.0, col="#1B1B1B", mat=PAINT)
    plate(g, (0, 0.935, 0.52), 0.2, 0.1, PLATE_W, normal=Vector((0, 1, 0.25)))
    g.disc((0, 0.925, 0.588), Vector((0, 1, 0.5)), 0.018, 6, "#E8E6DC", GLOSS)
    # rear shocks, swingarm, chain cover (left, +x)
    spring = rng.choice(("#B3261E", "#1B1B1B", "#C9CDD1", "#1B1B1B"))
    for s in (-1, 1):
        g.tube([(s * 0.1, ra - 0.02, r + 0.03), (s * 0.11, 0.44, 0.7)], [0.026, 0.024], side=X, n=6, col=spring, mat=PAINT)
        g.tube([(s * 0.1, 0.12, 0.36), (s * 0.08, ra, r)], [(0.02, 0.012)] * 2, side=UP, n=4, col="#1B1B1B")
    g.tube([(0.11, 0.02, 0.37), (0.12, 0.35, 0.33), (0.115, 0.62, 0.3)], [(0.012, 0.045), (0.012, 0.04), (0.012, 0.035)],
           side=UP, n=6, col="#151515", mat=PAINT)
    # engine: silver crankcase, forward-slanted finned cylinder
    eng = "#9EA2A6"
    g.loft(y_loft_rings([(-0.3, 0, 0.37, 0.09, 0.09), (-0.2, 0, 0.35, 0.125, 0.12), (0.0, 0, 0.34, 0.135, 0.13),
                         (0.14, 0, 0.34, 0.12, 0.11), (0.2, 0, 0.36, 0.08, 0.07)], n=10, p=2.8), eng, METAL,
           cap0=(eng, METAL), cap1=(eng, METAL))
    g.disc((0.137, -0.12, 0.34), X, 0.09, 10, "#B8BCC0", METAL)  # clutch cover boss (left)
    cyl = Matrix.Translation((0, -0.27, 0.53)) @ Matrix.Rotation(math.radians(-22), 4, "X")
    for k in range(4):
        wk = 0.17 - abs(k - 1.5) * 0.012
        g.box(cyl @ Matrix.Translation((0, 0, -0.06 + k * 0.04)), wk, 0.13, 0.012, "#7E8285", METAL)
    g.box(cyl @ Matrix.Translation((0, 0, 0.0)), 0.11, 0.1, 0.16, "#5E6265", METAL)
    # exhaust: chrome header, chrome silencer with a black heat shield and end cap (right, −x)
    g.tube([(-0.03, -0.35, 0.46), (-0.06, -0.42, 0.32), (-0.1, -0.25, 0.2), (-0.13, 0.1, 0.22), (-0.16, 0.3, 0.28)],
           [0.02, 0.021, 0.022, 0.024, 0.03], side=UP, n=6, col="#C9CDD1", mat=METAL, round0=0.0, round1=0.0)
    g.tube([(-0.16, 0.28, 0.275), (-0.17, 0.4, 0.31), (-0.175, 0.7, 0.38), (-0.175, 0.9, 0.42)],
           [0.03, 0.05, 0.052, 0.046], side=UP, n=8, col="#D5D8DB", mat=METAL, round1=0.15)
    shield = [Vector((-0.2, y, z)) for y, z in ((0.34, 0.33), (0.46, 0.36), (0.58, 0.39))]
    g.tube(shield, [(0.012, 0.045), (0.012, 0.05), (0.012, 0.045)], side=UP, n=6, col="#1B1B1B", mat=PAINT)
    g.disc((-0.175, 0.925, 0.425), Vector((0, 1, 0.2)), 0.03, 8, "#141414")
    # crash guard, footrests, gear/brake pedals
    for s in (-1, 1):
        g.tube([(s * 0.1, -0.38, 0.72), (s * 0.21, -0.43, 0.58), (s * 0.22, -0.4, 0.4), (s * 0.12, -0.3, 0.3)],
               [0.011] * 4, side=Vector((0, 1, 0)), n=4, col="#D5D8DB", mat=METAL)
        g.bar((s * 0.1, -0.02, 0.3), (s * 0.22, -0.02, 0.3), 0.03, 0.03, "#1B1B1B", ends=False)
        g.bar((s * 0.1, 0.36, 0.36), (s * 0.2, 0.38, 0.36), 0.025, 0.025, "#1B1B1B", ends=False)
    return {"seat": (0, 0.14, 0.8), "pillion": (0, 0.5, 0.81), "grips": 0.33, "grip_y": -0.42, "grip_z": 1.02,
            "floor": None, "pegs": (0.2, 0.37, 0.36), "rider_pegs": (0.2, -0.02, 0.3), "side_foot": (0.3, 0.4, 0.3)}


def _two_wheeler(kit, seed, rider, pillion, body_fn, lean):
    rng = random.Random(seed * 17 + 3)
    g = Geo()
    g.reg = seed * 7 + 1
    paint = mute(rng.choice(TWO_WHEELER), random.Random(seed * 41 + 5).uniform(0.1, 0.3))
    a = body_fn(g, rng, paint)
    vt = g.tris()
    tris = {"vehicle": vt}
    if rider:
        sp = _rider_spec(seed, "rider")
        h = sp.h
        seat = Vector(a["seat"])
        gz, gy, gx = a["grip_z"], a["grip_y"], a["grips"]
        if a.get("floor"):
            fy, fz = a["floor"]
            feet = {s: Vector((s * 0.11, fy, fz + 0.04 * h)) for s in (1, -1)}
        else:
            px, py, pz = a["rider_pegs"]
            feet = {s: Vector((s * (px - 0.02), py + 0.02, pz + 0.035 * h)) for s in (1, -1)}
        # riding personality: sits forward or back on the seat, hunched or upright, knees in or splayed,
        # head turned to check traffic, and (at a signal) one foot put down on the road
        rp = random.Random(seed * 29 + 11)
        dy = rp.uniform(-0.16, -0.05) if a.get("floor") else rp.uniform(-0.1, -0.02)  # sit toward the tank / apron
        ln = clamp(lean + rp.uniform(-0.05, 0.14) + sp.slouch * 0.5, 0.08, 0.5)
        splay = rp.uniform(0.0, 0.07)
        feet = {s: f + Vector((s * splay, dy * 0.5, 0)) for s, f in feet.items()}
        foot_down = rp.random() < 0.3
        if foot_down:  # left foot on the tarmac beside the footboard / peg
            feet[1] = Vector((0.34 + splay, seat.y + dy - 0.22, 0.04 * h))
        hands = {s: Vector((s * (gx - 0.04), gy + 0.07, gz + 0.01)) for s in (1, -1)}
        hdirs = {s: Vector((s * 0.35, -1.0, -0.1)) for s in (1, -1)}
        rig = {"pelvis": seat + Vector((0, dy, 0.045 * h)), "lean": ln, "feet": feet, "hands": hands, "hand_dirs": hdirs,
               # elbows drop and tuck (real commuters, ref_02 / ref_26), not the wide "chicken wing" of a pole
               # pushed far out; the head stays level or dips a touch toward the road rather than tipping back
               "knee_pole": (0, -1, 0.6), "elbow_pole": (rp.uniform(0.0, 0.15), 0.25, -1),
               "elbow_out": rp.uniform(0.3, 0.5),
               "head_pitch": -ln * 0.4 + rp.uniform(0.0, 0.14),
               "head_yaw": rp.choice((0.0, 0.0, rp.uniform(-0.45, 0.45))), "twist": rp.uniform(-0.06, 0.06),
               "pitch": rp.uniform(-0.08, 0.0)}
        if foot_down:
            rig["knee_pole"] = (0.4, -1, 0.5)
        tris["rider"] = _add_rider(g, sp, rig)
        if sp.outfit == "delivery":
            pillion = False
    if pillion:
        side = pillion == "side"
        role_outfit = "saree" if side and rng.random() < 0.7 else None
        sp = _rider_spec(seed, "pillion", outfit=role_outfit if side else None)
        if side and sp.outfit not in ("saree", "salwar", "kurta_w"):
            sp = Spec(sp.seed, "saree", helmet=sp.helmet, rider_role="pillion")
        h = sp.h
        pil = Vector(a["pillion"])
        if side:
            fx, fy, fz = a["side_foot"]
            feet = {1: Vector((fx + 0.06, fy + 0.12, fz + 0.04 * h)), -1: Vector((fx + 0.02, fy - 0.1, fz + 0.04 * h))}
            rig = {"pelvis": pil + Vector((0.07, 0.0, 0.045 * h)), "yaw": 90.0, "lean": 0.05, "twist": -0.45, "pitch": -0.05,
                   "feet": feet, "knee_pole": (1, 0, 0.4), "head_yaw": -0.35, "head_pitch": 0.0,
                   "hands": {1: pil + Vector((0.17, 0.12, 0.08 * h + 0.05)),
                             -1: Vector((0.1, a["seat"][1] + 0.12, pil.z + 0.3 * h))},
                   "elbow_pole": (0.5, 0.3, -1)}
        else:
            px, py, pz = a["pegs"]
            feet = {s: Vector((s * px, py, pz + 0.04 * h)) for s in (1, -1)}
            rig = {"pelvis": pil + Vector((0, 0, 0.045 * h)), "lean": 0.1, "feet": feet, "knee_pole": (0, -1, 0.5),
                   "hands": {s: pil + Vector((s * 0.1 * h, -0.2 * h, 0.1 * h)) for s in (1, -1)}, "head_yaw": 0.25,
                   "elbow_pole": (0, 0.3, -1)}
            if rng.random() < 0.5:  # holding the rider's waist
                rig["hands"] = {s: Vector((s * 0.12, a["seat"][1] + 0.1, a["seat"][2] + 0.24 * h)) for s in (1, -1)}
        tris["pillion"] = _add_rider(g, sp, rig)
    commit(kit, g, grime=0.55, grime_top=0.55, mottle=0.25, seed=seed, crease=0.08)
    return tris


def scooter(kit, seed, rider=True, pillion=False):
    """Activa-class scooter (1.83 × 0.70 × 1.15 m), nose toward −y; optional rider/pillion ('side' = side-saddle)."""
    return _two_wheeler(kit, seed, rider, pillion, _scooter_body, lean=0.2)


def motorcycle(kit, seed, rider=True, pillion=False):
    """Commuter motorcycle (2.0 × 0.72 × 1.05 m, 18-inch spoked wheels), nose toward −y."""
    return _two_wheeler(kit, seed, rider, pillion, _moto_body, lean=0.28)


# ================================================================ auto-rickshaw ===
AUTO_COWL = [  # (z, centre y, half width, half depth): the RE's tall narrow nose, flaring to the cabin
    (0.39, -1.09, 0.19, 0.11), (0.48, -1.115, 0.26, 0.15), (0.62, -1.12, 0.35, 0.18), (0.78, -1.105, 0.44, 0.19),
    (0.92, -1.075, 0.51, 0.19), (1.01, -1.035, 0.55, 0.17), (1.055, -1.015, 0.545, 0.145), (1.07, -1.01, 0.5, 0.12),
]
AUTO_HOOD = [  # (y, crown z, half width, side-wall bottom z[, shoulder radius])
    (-1.17, 1.635, 0.625, 1.56, 0.07), (-1.15, 1.69, 0.64, 1.45, 0.2), (-1.1, 1.7, 0.645, 1.33), (-0.7, 1.705, 0.65, 1.3),
    (0.2, 1.705, 0.65, 1.3), (0.735, 1.7, 0.652, 1.3), (0.75, 1.7, 0.655, 0.84), (1.12, 1.695, 0.655, 0.84),
    (1.24, 1.67, 0.648, 0.84), (1.305, 1.615, 0.635, 0.84), (1.335, 1.53, 0.615, 0.84),
]
AUTO_ROOF_R = 0.34
AUTO_FORCE_BLACK = False  # look-dev switch  # vertical radius of the hood's shoulder/crown curve


def _auto_cowl_front(z):
    """y of the nose surface on the centreline at height z."""
    for a, b in zip(AUTO_COWL, AUTO_COWL[1:]):
        if a[0] <= z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return (a[1] - a[3]) + ((b[1] - b[3]) - (a[1] - a[3])) * t
    return AUTO_COWL[0][1] - AUTO_COWL[0][3]


def _auto_hood_pts(y, top, w, side_z, rad=AUTO_ROOF_R, k=12, inset=0.0):
    """Canvas cross-section: straight side walls from side_z, rounded shoulders and a gently domed crown."""
    zs = top - rad
    w -= inset
    top -= inset
    pts = [Vector((w, y, min(side_z, zs - 0.01)))]
    for j in range(k + 1):
        t = j / k * math.pi
        c, s = math.cos(t), math.sin(t)
        x = w * math.copysign(abs(c) ** 0.55, c)
        z = zs + (top - zs) * abs(s) ** 0.45
        pts.append(Vector((x, y, z)))
    pts.append(Vector((-w, y, min(side_z, zs - 0.01))))
    return pts


def auto_rickshaw(kit, seed, driver=True):
    """Bajaj RE-class auto (2.63 × 1.30 × 1.70 m), nose toward −y. Bengaluru liveries by seed: black body under a
    yellow canvas hood, green body with yellow panels under a black hood, or green under yellow; yellow plates."""
    rng = random.Random(seed * 23 + 9)
    g = Geo()
    g.reg = seed * 5 + 2
    # liveries by seed: classic black body under an all-yellow hood (the old petrol fleet, still everywhere),
    # green LPG body with yellow panels under a black hood, or green body with a yellow hood
    # livery from a seed hash (not seed % 3: the street's traffic seeds 400/403/406 all landed on one livery and
    # read as clones): ~50 % green LPG body + yellow hood, ~32 % old black + yellow, ~18 % green under a black hood
    lv = random.Random(seed * 131 + 14).random()
    livery = "black_yellow" if AUTO_FORCE_BLACK else ("green_yellow" if lv < 0.5 else "black_yellow" if lv < 0.82
                                                      else "green_black")
    black = livery == "black_yellow"
    lower = "#1B1C1D" if black else rng.choice(("#2E7A38", "#2A7034", "#35803C", "#3F7A3A", "#1F6B3A", "#4A8A3C"))
    # Bengaluru auto yellow is a lemon-chrome (ref_26 roofs ~#E8C21E), not ochre
    yellow = rng.choice(("#F2C81A", "#F5CE24", "#EDBE10", "#F7D22E", "#F0C41C", "#E9B912"))
    yellow_hood = livery != "green_black"
    hood = (mute(yellow, rng.uniform(0.0, 0.1)) if yellow_hood else rng.choice(("#1A1A1C", "#202022", "#1D1E1F")))
    rd = random.Random(seed * 977 + 5)  # per-auto kit (own stream so the livery/driver seeds above stay put)
    if yellow_hood and rd.random() < 0.45:  # sun-bleached canvas, or a newer replacement hood
        hood = rd.choice((blend(hood, "#E9DCA4", 0.3), blend(hood, "#F0B800", 0.25), blend(hood, "#E6B400", 0.35)))
    tube_col = "#161718"
    fa, ra, track, r = -1.05, 0.95, 1.15, 0.2
    # ---- wheels, front fork + mudguard, rear mudguards ----
    wheel(g, (0, fa, r), r, 0.1, 0.12, n=14, rim="#9A9EA2", lite=True)
    for s in (-1, 1):
        wheel(g, (s * track / 2, ra, r), r, 0.11, 0.12, n=14, rim="#9A9EA2", lite=True)
        g.tube([(s * 0.065, fa, r), (s * 0.06, fa + 0.05, 0.47)], [0.022, 0.024], side=Vector((0, 1, 0)), n=6,
               col="#2A2B2D", mat=PAINT)
    arc = [Vector((0, fa - math.sin(math.radians(t)) * 0.235, r + math.cos(math.radians(t)) * 0.235))
           for t in range(-40, 101, 20)]
    g.tube(arc, [(0.078, 0.012)] * len(arc), side=X, n=4, p=6.0, start=math.pi / 4, col=lower, mat=PAINT,
           round0=0.2, round1=0.2)
    # ---- front cowl (nose): yellow upper, body-colour lower ----
    cowl = z_loft_rings([(z, cy, a, b) for z, cy, a, b in AUTO_COWL], n=16, p=2.6)

    def cowl_col(i, k, cc):
        return (yellow if cc.z > 0.84 else lower, PAINT)

    g.loft(cowl, colfn=cowl_col, cap0=(lower, PAINT), cap1=("#1B1B1C", MATTE))
    # grille / intake panel with the round headlamp, indicators, plate
    yg = _auto_cowl_front(0.62)
    g.disc((0, yg - 0.004, 0.6), FWD, 0.0, 16, "#111213", a=0.2, b=0.085)
    for k in range(3):
        g.bar((-0.15, yg - 0.008, 0.55 + k * 0.022), (0.15, yg - 0.008, 0.55 + k * 0.022), 0.006, 0.008, "#2C2D2F")
    yh = _auto_cowl_front(0.72)
    g.tube([(0, yh + 0.02, 0.72), (0, yh - 0.03, 0.72)], [0.088, 0.084], side=UP, n=14, col=CHROME, mat=METAL,
           cap0=False, round1=0.0)
    g.disc((0, yh - 0.032, 0.72), FWD, 0.074, 14, LENS, LAMP)
    g.disc((0, yh - 0.036, 0.72), FWD, 0.022, 8, "#F4F1E4", GLOSS)
    for s in (-1, 1):
        zi = 0.95
        yi = _auto_cowl_front(zi) + 0.04
        g.ellipsoid((s * 0.33, yi, zi), (0.04, 0.03, 0.025), 6, 3, AMBER, GLOSS)
    plate(g, (0, _auto_cowl_front(0.88) - 0.012, 0.865), 0.24, 0.1, PLATE_Y, two_line=False)
    # ---- windscreen: yellow frame, tinted glass, single wiper, mirrors ----
    wb, wt = Vector((0, -1.0, 1.05)), Vector((0, -1.1, 1.6))
    g.bar(wb, wt, 1.04, 0.01, TINT, GLASS, up=Vector((0, -1, 0)))
    for s in (-1, 1):
        g.tube([(s * 0.545, -0.995, 1.03), (s * 0.555, -1.105, 1.61)], [0.025, 0.025], side=Vector((0, 1, 0)), n=6,
               col=yellow, mat=PAINT)
        g.bar((s * 0.55, -1.06, 1.3), (s * 0.74, -1.12, 1.34), 0.012, 0.012, tube_col)
        g.ellipsoid((s * 0.77, -1.12, 1.36), (0.05, 0.015, 0.035), 6, 3, "#18191A", GLOSS)
    g.tube([(-0.56, -1.105, 1.605), (0.56, -1.105, 1.605)], [0.028, 0.028], side=UP, n=6, col=yellow, mat=PAINT)
    g.tube([(-0.54, -0.995, 1.05), (0.54, -0.995, 1.05)], [0.022, 0.022], side=UP, n=6, col=yellow, mat=PAINT)
    g.bar((0.08, -1.017, 1.09), (-0.34, -1.058, 1.43), 0.012, 0.008, "#101010")
    g.bar((0.09, -1.012, 1.075), (0.09, -1.022, 1.12), 0.02, 0.02, "#101010")
    # ---- floor pan, footwell sills sweeping back from the nose ----
    floor = y_loft_rings([(-0.98, 0, 0.39, 0.4, 0.06), (-0.6, 0, 0.39, 0.54, 0.06), (-0.2, 0, 0.39, 0.62, 0.065),
                          (0.42, 0, 0.39, 0.645, 0.065)], n=12, p=4.0)
    g.loft(floor, colfn=lambda i, k, cc: (("#262626", MATTE) if cc.z > 0.42 else (lower, PAINT)),
           cap0=(lower, PAINT), cap1=(lower, PAINT))
    for s in (-1, 1):
        sill = y_loft_rings([(-1.0, s * 0.3, 0.63, 0.035, 0.2), (-0.84, s * 0.51, 0.6, 0.035, 0.17),
                             (-0.58, s * 0.595, 0.55, 0.033, 0.12), (-0.28, s * 0.625, 0.52, 0.03, 0.09),
                             (0.38, s * 0.64, 0.52, 0.03, 0.085)], n=8, p=4.0)
        g.loft(sill, lower, PAINT, cap0=(lower, PAINT), cap1=(lower, PAINT))
    # ---- rear body (engine tub under the bench), yellow belt line ----
    rb = y_loft_rings([(0.3, 0, 0.59, 0.625, 0.21), (0.36, 0, 0.59, 0.655, 0.235), (0.62, 0, 0.59, 0.662, 0.24),
                       (1.2, 0, 0.59, 0.662, 0.24), (1.3, 0, 0.59, 0.65, 0.232), (1.335, 0, 0.59, 0.62, 0.21)],
                      n=16, p=5.0)

    def rb_col(i, k, cc):
        return (lower, PAINT)

    g.loft(rb, colfn=rb_col, cap0=(lower, PAINT), cap1=(lower, PAINT))
    for s in (-1, 1):  # yellow belt stripe along the rear body
        g.bar((s * 0.665, 0.4, 0.735), (s * 0.665, 1.24, 0.735), 0.006, 0.05, yellow, PAINT, up=UP)
        g.bar((s * 0.666, 0.4, 0.67), (s * 0.666, 1.24, 0.67), 0.006, 0.012, yellow, PAINT, up=UP)
    g.bar((-0.5, 1.337, 0.785), (0.5, 1.337, 0.785), 0.006, 0.03, yellow, PAINT, up=UP)
    for s in (-1, 1):  # tail lamps + indicators on the rear face, black rear bumper
        g.ellipsoid((s * 0.43, 1.33, 0.66), (0.075, 0.025, 0.045), 6, 3, LAMP_RED, LAMP)
        g.ellipsoid((s * 0.43, 1.325, 0.575), (0.04, 0.02, 0.025), 6, 3, AMBER, GLOSS)
    plate(g, (0, 1.332, 0.52), 0.22, 0.11, PLATE_Y, normal=Vector((0, 1, 0)))
    g.tube([(-0.55, 1.3, 0.42), (-0.5, 1.37, 0.42), (0.5, 1.37, 0.42), (0.55, 1.3, 0.42)], [0.018] * 4, side=UP, n=6,
           col="#1A1A1A", mat=PAINT)
    # ---- seats: driver cushion + backrest pad, passenger bench + backrest ----
    g.loft(z_loft_rings([(0.62, -0.42, 0.14, 0.1), (0.72, -0.42, 0.24, 0.16), (0.8, -0.42, 0.24, 0.16),
                         (0.82, -0.42, 0.2, 0.13)], n=12, p=3.5), SEAT, MATTE, cap0=(SEAT, MATTE), cap1=(SEAT, MATTE))
    g.tube([(0, -0.24, 0.86), (0, -0.23, 1.08)], [(0.2, 0.035)] * 2, side=X, n=10, p=4.0, col=SEAT)
    g.loft(z_loft_rings([(0.8, 0.6, 0.6, 0.22), (0.88, 0.6, 0.605, 0.235), (0.915, 0.6, 0.58, 0.215)], n=16, p=4.5),
           SEAT, MATTE, cap1=(SEAT, MATTE))
    g.tube([(0, 0.86, 0.9), (0, 0.93, 1.32)], [(0.59, 0.05), (0.58, 0.05)], side=X, n=14, p=4.5, col=SEAT)
    # ---- dash, steering column, handlebar with grips, fare meter on the driver's right ----
    g.cube((0, -0.9, 1.0), (0.9, 0.08, 0.1), "#1B1C1D")
    g.tube([(0, -0.93, 0.96), (0, -0.84, 1.065)], [0.026, 0.024], side=X, n=6, col=tube_col)
    g.tube([(-0.31, -0.79, 1.07), (-0.14, -0.84, 1.07), (0.14, -0.84, 1.07), (0.31, -0.79, 1.07)], [0.014] * 4,
           side=UP, n=6, col=tube_col, mat=PAINT)
    for s in (-1, 1):
        g.tube([(s * 0.22, -0.815, 1.07), (s * 0.34, -0.785, 1.07)], [0.02, 0.02], side=UP, n=6, col="#101010",
               round1=0.5)
    g.bar((-0.4, -0.93, 1.02), (-0.4, -0.93, 1.12), 0.02, 0.02, tube_col)
    mt = Matrix.Translation((-0.4, -0.93, 1.18)) @ Matrix.Rotation(math.radians(-12), 4, "X")
    g.box(mt, 0.15, 0.08, 0.12, "#17181A")
    g.box(mt @ Matrix.Translation((0, 0.041, 0.015)), 0.1, 0.004, 0.035, "#E53935", GLOSS)
    g.box(mt @ Matrix.Translation((0, 0, 0.075)), 0.04, 0.02, 0.03, "#C62828")  # hire flag
    # ---- canvas hood on a tubular frame ----
    rings = [_auto_hood_pts(*sec) for sec in AUTO_HOOD]
    quarter = hood if yellow_hood else yellow  # the rear-quarter panels are yellow on every livery

    def hood_col(i, k, cc):
        return ((quarter if cc.y > 0.745 and cc.z < 1.28 else hood), MATTE)

    g.loft(rings, colfn=hood_col, closed=False, flip=None)
    for s in (-1, 1):  # small oval quarter window in the rear side panel
        g.disc((s * 0.661, 1.0, 1.08), Vector((s, 0, 0)), 0.0, 12, "#23292E", GLOSS, a=0.12, b=0.06)
    rear = rings[-1]
    y_r = AUTO_HOOD[-1][0]
    cen = Vector((0, y_r + 0.004, (rear[0].z + AUTO_HOOD[-1][1]) / 2))
    faces = [(0, 1 + k, 1 + (k + 1) % len(rear)) for k in range(len(rear))]
    g.add([cen] + rear, faces, hood, MATTE, orient=cen - Vector((0, 1, 0)))
    g.box(Matrix.Translation((0, y_r + 0.006, 1.24)), 0.56, 0.01, 0.2, "#23292E", GLOSS)  # rear window
    g.box(Matrix.Translation((0, y_r + 0.004, 1.24)), 0.62, 0.008, 0.26, "#111111")
    # rolled-up side curtains and straps along the passenger opening
    for s in (-1, 1):
        g.tube([(s * 0.665, -0.24, 1.315), (s * 0.668, 0.72, 1.315)], [0.036, 0.036], side=UP, n=8, col="#26272A",
               round0=0.6, round1=0.6)
        for yy in (0.0, 0.5):
            g.bar((s * 0.668, yy, 1.35), (s * 0.668, yy, 1.27), 0.03, 0.076, "#141414", ends=False)
    # roll bars: bows over the openings following the canvas, B/C posts and grab rails
    for yb, zlow in ((-0.25, 0.6), (0.742, 0.8), (0.25, 1.3)):
        prof = _auto_hood_pts(yb, 1.705, 0.65, 1.3, k=6, inset=0.025)
        pts = [Vector((prof[0].x, yb, zlow))] + prof[1:-1] + [Vector((prof[-1].x, yb, zlow))]
        g.tube(pts, [0.016] * len(pts), side=Vector((0, 1, 0)), n=4, col=tube_col, mat=PAINT, cap0=False, cap1=False)
    for s in (-1, 1):
        g.tube([(s * 0.625, -0.25, 1.24), (s * 0.625, 0.74, 1.24)], [0.013, 0.013], side=UP, n=5, col=tube_col,
               mat=PAINT)
    g.tube([(-0.6, -0.26, 1.13), (0.6, -0.26, 1.13)], [0.014, 0.014], side=UP, n=5, col=tube_col, mat=PAINT)
    # ---- per-auto character: rear flex ad on the canvas, reflective tape, mud flaps, crash guard, wear ----
    if rd.random() < 0.6:  # printed flex ad / slogan strip across the rear canvas above the window
        ad_bg = rd.choice(("#F2F0E8", "#1F4E9C", "#C62828", "#F2F0E8", "#1B5E20", "#E8702A"))
        ad_band = rd.choice(("#C62828", "#1F2F5A", "#E0B040", "#2E7D32", "#141414"))
        g.box(Matrix.Translation((0, y_r + 0.008, 1.47)), 0.9, 0.006, 0.12, mute(ad_bg, 0.18), MATTE)
        g.box(Matrix.Translation((0, y_r + 0.011, 1.445)), 0.9, 0.004, 0.035, mute(ad_band, 0.15), MATTE)
        for k in range(rd.randrange(2, 5)):  # blocky "lettering" marks (no real brand)
            x0 = -0.36 + k * 0.2 + rd.uniform(-0.02, 0.02)
            g.box(Matrix.Translation((x0, y_r + 0.011, 1.5)), rd.uniform(0.08, 0.15), 0.004, 0.035,
                  "#1A1A1A" if ad_bg.startswith("#F") else "#F2F0E8", MATTE)
    for s in (-1, 1):  # red/white reflective tape on the rear corners (RTO rule, often half peeled)
        for k in range(3 if rd.random() < 0.7 else 1):
            g.box(Matrix.Translation((s * (0.58 - k * 0.07), 1.338, 0.43)), 0.055, 0.004, 0.03,
                  "#D32F2F" if k % 2 == 0 else "#ECECE4", GLOSS)
    if rd.random() < 0.7:  # rubber mud flaps behind the rear wheels
        for s in (-1, 1):
            g.box(Matrix.Translation((s * track / 2, ra + 0.27, 0.2)) @ Matrix.Rotation(rd.uniform(-0.08, 0.08), 4, "X"),
                  0.13, 0.008, 0.22, "#161616")
    if rd.random() < 0.45:  # chrome/black tube crash guard around the nose
        gc = rd.choice((CHROME, "#1A1A1A"))
        yb_ = _auto_cowl_front(0.5) - 0.06
        g.tube([(-0.3, yb_ + 0.12, 0.42), (-0.28, yb_, 0.48), (0.28, yb_, 0.48), (0.3, yb_ + 0.12, 0.42)], [0.014] * 4,
               side=UP, n=6, col=gc, mat=METAL if gc == CHROME else PAINT)
    if rd.random() < 0.5:  # a dent-patch of repaint or primer on the lower body
        s = rd.choice((-1, 1))
        g.box(Matrix.Translation((s * 0.664, rd.uniform(0.5, 1.1), 0.64)), 0.004, rd.uniform(0.15, 0.3), 0.08,
              rd.choice((shade(lower, 0.75), mute(lower, 0.4), "#7A7266")), MATTE)
    tris = {"vehicle": g.tris()}
    if driver:
        sp = Spec(seed * 5 + 3, "khaki" if rng.random() < 0.65 else rng.choice(("shirt_m", "jeans_m", "kurta_m")))
        h = sp.h
        rig = {"pelvis": Vector((0, -0.4, 0.8 + 0.045 * h)), "lean": 0.12 + sp.slouch,
               "head_yaw": rng.choice((0.0, rng.uniform(-0.5, 0.5))),
               "feet": {s: Vector((s * 0.12, -0.8, 0.45 + 0.04 * h)) for s in (1, -1)},
               "hands": {s: Vector((s * 0.27, -0.8, 1.075)) for s in (1, -1)},
               "hand_dirs": {s: Vector((s * 0.4, -1, 0)) for s in (1, -1)},
               "knee_pole": (0, -1, 0.5), "elbow_pole": (0, 0.3, -1), "head_pitch": 0.0}
        tris["driver"] = _add_rider(g, sp, rig)
    commit(kit, g, grime=rd.uniform(0.4, 0.8), grime_top=rd.uniform(0.4, 0.7), mottle=0.4, seed=seed, dust="#8A7758")
    return tris


# ================================================================ cars ===
CAR = {
    # L, W, wheelbase, front overhang, wheel r, track, underbody z, tyre width, profile [(y, belt z, top z)],
    # cowl (bonnet rear), roof front/rear, rear-glass end, B-pillar, extra black pillars, door cuts,
    # side-glass edges: front edge y at belt/top (aB, aT), rear edge y at belt/top (cB, cT), black C-pillar width
    "hatch": dict(L=3.85, W=1.735, wb=2.45, fo=0.74, r=0.3, track=1.52, zb=0.17, tw=0.185, clad=False,
                  prof=[(-1.925, 0.58, 0.66), (-1.91, 0.7, 0.76), (-1.86, 0.77, 0.815), (-1.72, 0.81, 0.85),
                        (-1.45, 0.85, 0.89), (-1.15, 0.885, 0.93), (-0.92, 0.905, 0.96), (-0.52, 0.915, 1.25),
                        (-0.12, 0.925, 1.49), (0.3, 0.94, 1.525), (0.9, 0.97, 1.5), (1.3, 0.995, 1.45),
                        (1.6, 1.01, 1.33), (1.79, 1.0, 1.15), (1.87, 0.97, 1.06), (1.925, 0.86, 0.92)],
                  cowl=-0.92, roof0=-0.12, roof1=1.3, rglass=1.79, bpil=(0.02, 0.1), pillars=(),
                  doors=(-0.86, 0.06, 1.08), aB=-0.84, aT=-0.08, cB=1.2, cT=1.0, cblack=0.3),
    "sedan": dict(L=4.3, W=1.70, wb=2.6, fo=0.84, r=0.3, track=1.49, zb=0.17, tw=0.185, clad=False,
                  prof=[(-2.15, 0.58, 0.66), (-2.135, 0.7, 0.76), (-2.08, 0.77, 0.815), (-1.95, 0.81, 0.85),
                        (-1.6, 0.85, 0.89), (-1.28, 0.88, 0.925), (-1.02, 0.895, 0.95), (-0.6, 0.905, 1.22),
                        (-0.2, 0.915, 1.44), (0.3, 0.93, 1.475), (0.78, 0.945, 1.455), (1.15, 0.965, 1.3),
                        (1.5, 0.985, 1.07), (1.75, 0.995, 1.04), (2.02, 0.995, 1.03), (2.11, 0.95, 0.98),
                        (2.15, 0.84, 0.87)],
                  cowl=-1.02, roof0=-0.2, roof1=0.78, rglass=1.5, bpil=(0.08, 0.17), pillars=(),
                  doors=(-0.98, 0.12, 1.05), aB=-0.92, aT=-0.15, cB=1.12, cT=0.82, cblack=0.0),
    "suv": dict(L=4.3, W=1.79, wb=2.61, fo=0.86, r=0.345, track=1.56, zb=0.21, tw=0.215, clad=True,
                prof=[(-2.15, 0.7, 0.8), (-2.13, 0.85, 0.93), (-2.07, 0.94, 1.0), (-1.92, 0.99, 1.04),
                      (-1.6, 1.0, 1.06), (-1.3, 1.03, 1.09), (-1.05, 1.045, 1.11), (-0.68, 1.055, 1.37),
                      (-0.3, 1.065, 1.6), (0.3, 1.075, 1.64), (1.2, 1.095, 1.63), (1.66, 1.115, 1.6),
                      (1.93, 1.12, 1.46), (2.07, 1.1, 1.25), (2.12, 1.05, 1.12), (2.15, 0.94, 1.0)],
                cowl=-1.05, roof0=-0.3, roof1=1.66, rglass=2.07, bpil=(0.06, 0.16), pillars=((1.2, 1.29),),
                doors=(-1.0, 0.11, 1.2), aB=-0.96, aT=-0.25, cB=1.82, cT=1.6, cblack=0.0),
}
INTERIOR = ("#2B2A2C", "#2B2A2C", "#8C8274", "#6E6358", "#3A3A40")


def _interp(prof, y, idx):
    if y <= prof[0][0]:
        return prof[0][idx]
    for a, b in zip(prof, prof[1:]):
        if a[0] <= y <= b[0]:
            t = (y - a[0]) / max(b[0] - a[0], 1e-9)
            return a[idx] + (b[idx] - a[idx]) * t
    return prof[-1][idx]


def _car_frame(C):
    """Shared dimension helpers for one body: returns a namespace dict."""
    L, W = C["L"], C["W"]
    y0, y1 = -L / 2, L / 2
    fa = y0 + C["fo"]
    ra = fa + C["wb"]
    r = C["r"]
    arch_r = r + 0.07
    hw0 = W / 2

    def arch(y):
        z = C["zb"] + 0.08 + (0.06 if C["clad"] else 0.0)
        for ya in (fa, ra):
            dy = y - ya
            if abs(dy) < arch_r:
                z = max(z, r + 0.02 + math.sqrt(arch_r * arch_r - dy * dy) * 0.97)
        return z

    def plan(y):  # plan-view taper: rounded nose and tail corners
        tf = clamp((y - y0) / 0.6)
        tr_ = clamp((y1 - y) / 0.5)
        return min(0.86 + 0.14 * math.sin(tf * math.pi / 2) ** 0.8, 0.88 + 0.12 * math.sin(tr_ * math.pi / 2) ** 0.8)

    def flare(y):  # wheel-arch lips stand proud of the body side
        d = min(abs(y - fa), abs(y - ra))
        return 0.018 * smooth(1 - (d - arch_r * 0.6) / 0.35) if d < arch_r + 0.35 else 0.0

    return dict(L=L, W=W, y0=y0, y1=y1, fa=fa, ra=ra, r=r, arch_r=arch_r, hw0=hw0, arch=arch, plan=plan, flare=flare)


def _car_section(C, F, y):
    """Right half of the body section at y, bottom centre → roof centre: [(x, z)], 16 points."""
    belt = _interp(C["prof"], y, 1)
    top = _interp(C["prof"], y, 2)
    hw = F["hw0"] * F["plan"](y)
    y0, y1 = F["y0"], F["y1"]
    zb = C["zb"] + 0.1 * (1 - clamp((y - y0) / 0.3)) + 0.12 * (1 - clamp((y1 - y) / 0.3))
    zs = max(F["arch"](y), zb + 0.04)
    gg = max(top - belt, 0.02)
    zmid = max(zs + 0.08, belt - 0.26)
    belt = max(belt, zmid + 0.06)
    top = max(top, belt + 0.02)
    gg = top - belt
    tuck = 0.08 + 0.12 * clamp((gg - 0.1) / 0.4)  # tumblehome: glasshouse leans in
    hwt = hw - tuck
    hu = min(hw - 0.2, F["hw0"] - 0.25)
    fl = F["flare"](y)
    zsh = belt - min(0.07, (belt - zmid) * 0.5)
    xb = hw - 0.025
    g_lo = belt + min(0.025, gg * 0.2)
    g_hi = top - min(0.075, gg * 0.35)
    s_hi = top - min(0.035, gg * 0.15)
    pts = [(0.0, zb), (hu, zb), (hu, zs), (hw - 0.04 + fl, zs), (hw - 0.02 + fl, zs + 0.05),
           (hw - 0.006 + fl * 0.7, zs + (zmid - zs) * 0.45), (hw, zmid), (hw - 0.002, zsh), (xb, belt)]
    x_lo = xb - 0.012
    x_hi = hwt + 0.01
    pts.append((x_lo, g_lo))
    for t in (1 / 3, 2 / 3, 1.0):
        x = x_lo + (x_hi - x_lo) * t ** 1.15 + 0.008 * math.sin(math.pi * t)
        pts.append((x, g_lo + (g_hi - g_lo) * t))
    pts += [(hwt - 0.012, s_hi), (hwt - 0.1, top + 0.004), (0.0, top + 0.02 + 0.015 * clamp(gg / 0.3))]
    return pts, belt, top


def _car_xmax(pts, z):
    """Outer half-width of a right-half section at height z (None above the roof / below the floor)."""
    best = None
    for (xa, za), (xb, zb_) in zip(pts[3:], pts[4:]):
        lo, hi = min(za, zb_), max(za, zb_)
        if lo <= z <= hi and hi - lo > 1e-6:
            x = xa + (xb - xa) * (z - za) / (zb_ - za)
            best = x if best is None else max(best, x)
    return best


def _car_surf(C, F, x, z, rear=False):
    """y of the body surface at (x, z) marching in from the nose (or the tail)."""
    y0, y1 = F["y0"], F["y1"]
    for k in range(160):
        y = (y1 - k * 0.005) if rear else (y0 + k * 0.005)
        pts, _, _ = _car_section(C, F, y)
        xm = _car_xmax(pts, z)
        if xm is not None and abs(x) <= xm:
            return y
    return (y1 - 0.4) if rear else (y0 + 0.4)


def _car_body(g, C, F, paint, rng):
    y0, y1, fa, ra, arch_r = F["y0"], F["y1"], F["fa"], F["ra"], F["arch_r"]
    ys = set()
    k = 0
    step = 0.2
    while y0 + k * step < y1:
        ys.add(round(y0 + k * step, 4))
        k += 1
    ys.update(round(p[0], 4) for p in C["prof"])
    for ya in (fa, ra):
        for kk in range(9):
            ys.add(round(ya - arch_r * math.cos(kk / 8 * math.pi), 4))
    extra = [C["cowl"] + 0.06, C["bpil"][0], C["bpil"][1], C["roof0"], C["roof1"], C["rglass"], y0 + 0.015, y0 + 0.05,
             y1 - 0.015, y1 - 0.05, C["aB"], C["aT"], C["cB"], C["cT"]]
    for p0, p1 in C["pillars"]:
        extra += [p0, p1]
    for v in extra:
        ys.add(round(v, 4))
    keep = {round(d + e, 4) for d in C["doors"] for e in (-0.008, 0.008)} | {round(y0, 4), round(y1, 4)}
    clean = sorted(keep)
    for y in sorted(y for y in ys if y0 <= y <= y1):
        if all(abs(y - q) > 0.045 for q in clean):
            clean.append(y)
            clean.sort()
    rings, info = [], []
    for y in clean:
        pts, belt, top = _car_section(C, F, y)
        right = [Vector((x, y, z)) for x, z in pts]
        left = [Vector((-x, y, z)) for x, z in reversed(pts[1:-1])]
        rings.append(right + left)
        info.append((belt, top))
    R = 16
    roof_top = max(p[2] for p in C["prof"])
    clad = "#1F2022" if C["clad"] else None
    black = "#0E0F10"
    sill = clad or ("#1F2022" if rng.random() < 0.5 else paint)
    doors = C["doors"]
    bp0, bp1 = C["bpil"]

    def a_edge(z):
        belt0 = _interp(C["prof"], C["aB"], 1)
        t = clamp((z - belt0) / max(roof_top - belt0, 0.1))
        return C["aB"] + (C["aT"] - C["aB"]) * t

    def c_edge(z):
        belt0 = _interp(C["prof"], C["cB"], 1)
        t = clamp((z - belt0) / max(roof_top - belt0, 0.1))
        return C["cB"] + (C["cT"] - C["cB"]) * t

    def colfn(i, k, cc):
        b = k if k <= R - 2 else 2 * R - 3 - k
        y, z = cc.y, cc.z
        belt, top = info[min(i + 1, len(info) - 1)]
        cabin = top - belt > 0.12
        if b == 0:
            return ("#141414", MATTE)
        if b in (1, 2):
            return ("#0F0F10", MATTE)  # wheel-well liners
        gap = any(abs(y - d) < 0.0085 for d in doors) and z > C["zb"] + 0.2 and b <= 11
        if gap:
            return ("#0B0B0B", MATTE)
        near_arch = min(abs(y - fa), abs(y - ra)) < arch_r + 0.06
        if b == 3:
            return (sill, MATTE if sill != paint else PAINT)
        if b == 4:
            if clad and (near_arch or z < C["zb"] + 0.2):
                return (clad, MATTE)
            return (paint, PAINT)
        if b in (5, 6, 7):
            return (paint, PAINT)
        if not cabin:
            return (paint, PAINT)
        if b == 8:  # lower window surround
            if y < C["aB"] - 0.02 or y > max(C["cB"] + C["cblack"], C["cB"]) + 0.02:
                return (paint, PAINT)
            return (CHROME, METAL) if C.get("chrome") else (black, GLOSS)
        if b in (9, 10, 11):
            ya, yc = a_edge(z), c_edge(z)
            if y < ya:
                return (black, GLOSS) if y > C["cowl"] + 0.05 else (paint, PAINT)  # A-pillar
            if y > yc:
                if y < yc + C["cblack"]:
                    return (black, GLOSS)  # blacked-out C-pillar
                return (paint, PAINT)
            if bp0 <= y <= bp1 or any(p0 <= y <= p1 for p0, p1 in C["pillars"]):
                return (black, GLOSS)
            if y < ya + 0.035 or y > yc - 0.035:
                return (black, GLOSS)
            return (TINT, GLASS)
        if b == 12:
            if C["cowl"] + 0.03 < y < C["roof0"] - 0.03 or C["roof1"] + 0.03 < y < C["rglass"] - 0.03:
                return (black, GLOSS)  # frit band round the screens
            ya, yc = a_edge(z), c_edge(z)
            if ya < y < yc + C["cblack"]:
                return (black, GLOSS)
            return (paint, PAINT)
        if C["cowl"] + 0.03 < y < C["roof0"] - 0.03 or C["roof1"] + 0.03 < y < C["rglass"] - 0.03:
            return (TINT, GLASS)
        return (paint, PAINT)

    g.loft(rings, colfn=colfn, cap0=(paint, PAINT), cap1=(paint, PAINT))
    return clean, info


def _car_interior(g, C, F, rng):
    """Dark cabin tub, door cards, headliner, dashboard with steering wheel (RHD), front seats, rear bench."""
    y0c, y1c = C["cowl"] + 0.05, min(C["rglass"], C["cB"] + 0.12)
    trim = rng.choice(INTERIOR)
    dash = "#1E1F21"
    liner = "#8E8A84" if trim in ("#8C8274", "#6E6358") else "#4A4A4E"
    ys = [y0c + (y1c - y0c) * t / 7 for t in range(8)]
    rings = []
    for y in ys:
        pts, belt, top = _car_section(C, F, y)
        x_in = pts[6][0] - 0.07
        zf = C["zb"] + 0.2
        hl = pts[12][0] - 0.05
        right = [(0.0, zf), (x_in, zf), (x_in, belt - 0.02), (x_in - 0.02, belt), (hl, top - 0.06), (0.0, top - 0.035)]
        rr = [Vector((x, y, z)) for x, z in right] + [Vector((-x, y, z)) for x, z in reversed(right[1:-1])]
        rings.append(rr)

    def colfn(i, k, cc):
        b = k if k <= 4 else 9 - k
        if b == 3:
            return None  # the glass band stays open
        if b == 0:
            return ("#1A1A1B", MATTE)
        if b == 4:
            return (liner, MATTE)
        return (dash if cc.z < C["zb"] + 0.45 else trim, MATTE)

    g.loft(rings, colfn=colfn)
    # dashboard: rounded slab across the cabin under the windscreen
    bz = _interp(C["prof"], C["cowl"] + 0.3, 1)
    hwd = F["hw0"] * 0.84
    secs = [(C["cowl"] + 0.02, 0, bz - 0.02, hwd, 0.06), (C["cowl"] + 0.2, 0, bz - 0.01, hwd, 0.1),
            (C["cowl"] + 0.42, 0, bz - 0.1, hwd, 0.12), (C["cowl"] + 0.5, 0, bz - 0.2, hwd * 0.97, 0.08)]
    g.loft(y_loft_rings(secs, n=8, p=5.0), colfn=lambda i, k, cc: ((dash, MATTE) if cc.z < bz - 0.04 else ("#141516", MATTE)),
           cap0=(dash, MATTE), cap1=(dash, MATTE))
    # steering wheel (right-hand drive: driver on −x)
    sx = -F["hw0"] * 0.42
    sc = Vector((sx, C["cowl"] + 0.62, bz - 0.02))
    tilt = Matrix.Rotation(math.radians(-62), 3, "X")
    ring_pts = [sc + tilt @ Vector((0.19 * math.cos(a), 0.0, 0.19 * math.sin(a))) for a in (k / 12 * TAU for k in range(12))]
    ring_pts.append(ring_pts[0])
    g.tube(ring_pts, [0.018] * 13, side=tilt @ Vector((0, 1, 0)), n=4, col="#111111", cap0=False, cap1=False)
    g.bar(sc, sc + Vector((0, 0.26, -0.12)), 0.05, 0.05, "#141414")
    g.cube(sc, (0.1, 0.03, 0.08), "#1A1A1A", MATTE, rot=tilt)
    # seats
    fy = C["cowl"] + 1.12
    for s in (-1, 1):
        _car_seat(g, Vector((s * F["hw0"] * 0.42, fy, C["zb"] + 0.3)), 0.5, trim)
    rb = fy + (0.82 if C["L"] > 3.9 else 0.74)
    hwr = F["hw0"] * 0.72
    g.loft(y_loft_rings([(rb - 0.48, 0, C["zb"] + 0.36, hwr, 0.06, 4.0), (rb - 0.05, 0, C["zb"] + 0.38, hwr, 0.07, 4.0)], n=8),
           trim, MATTE, cap0=(trim, MATTE), cap1=(trim, MATTE))
    back = [(0, rb, C["zb"] + 0.45), (0, rb + 0.14, C["zb"] + 0.95)]
    g.tube(back, [(hwr, 0.07), (hwr * 0.95, 0.06)], side=X, n=8, p=4.0, col=trim, round0=0.1, round1=0.2)
    for s in (-1, 1):  # rear headrests
        g.cube((s * hwr * 0.6, rb + 0.17, C["zb"] + 1.02), (0.22, 0.07, 0.13), trim)
    g.cube((0, C["roof0"] + 0.08, _interp(C["prof"], C["roof0"] + 0.08, 2) - 0.07), (0.2, 0.03, 0.06), "#161616")  # IRVM


def _car_seat(g, base, w, col):
    """Front bucket seat at base (hip point), facing −y."""
    x, y, z = base
    g.loft(y_loft_rings([(y - 0.48, x, z + 0.06, w * 0.46, 0.05, 3.5), (y - 0.25, x, z + 0.09, w * 0.5, 0.07, 3.5),
                         (y + 0.02, x, z + 0.07, w * 0.48, 0.06, 3.5)], n=8), col, MATTE, cap0=(col, MATTE), cap1=(col, MATTE))
    sb = [Vector((x, y + 0.02, z + 0.12)), Vector((x, y + 0.1, z + 0.45)), Vector((x, y + 0.17, z + 0.68))]
    g.tube(sb, [(w * 0.48, 0.07), (w * 0.47, 0.07), (w * 0.4, 0.06)], side=X, n=8, p=3.5, col=col, round0=0.1, round1=0.25)
    g.tube([Vector((x, y + 0.19, z + 0.74)), Vector((x, y + 0.21, z + 0.86))], [(0.12, 0.045), (0.12, 0.045)], side=X, n=6,
           p=3.0, col=col, round0=0.4, round1=0.5)
    for s in (-1, 1):
        g.bar((x + s * 0.05, y + 0.18, z + 0.68), (x + s * 0.05, y + 0.2, z + 0.75), 0.01, 0.01, CHROME, METAL)


def _car_lamp(g, C, F, x, z, r, lens, housing, inner=None, rear=False, emb=0.35, n=12, p=2.6):
    """Lamp cluster conformed to the body skin: a superellipse patch (outline radii r[0] × r[2]) sampled onto the
    surface, a dark housing rim round a glossy lens with a slight dome, and an optional chrome projector."""
    rx, _, rz = r
    sgn = -1.0 if rear else 1.0
    lift = 0.004 + 0.01 * (1 - emb)

    def on(px, pz, extra=0.0):
        return Vector((px, _car_surf(C, F, px, pz, rear) - sgn * (lift + extra), pz))

    rings_uv = []
    for t, extra in ((1.0, 0.0), (0.82, 0.003), (0.45, 0.007)):
        rr = []
        for k in range(n):
            a = k / n * TAU
            ca, sa = math.cos(a), math.sin(a)
            px = x + rx * t * math.copysign(abs(ca) ** (2 / p), ca)
            pz = z + rz * t * math.copysign(abs(sa) ** (2 / p), sa)
            rr.append(on(px, pz, extra))
        rings_uv.append(rr)
    tip = on(x, z, 0.01)
    verts = [q for rr in rings_uv for q in rr] + [tip]
    faces, cols = [], []
    for i in range(2):
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
            cols.append((housing, GLOSS) if i == 0 else (lens, LAMP))
    for k in range(n):
        faces.append((2 * n + k, 2 * n + (k + 1) % n, 3 * n))
        cols.append((lens, LAMP))
    out_pt = Vector((x, tip.y - sgn * 1.0, z))
    g.add(verts, faces, cols=cols, orient=Vector((x, tip.y + sgn * 1.0, z)))
    _ = out_pt
    if inner:
        c = on(x + rx * 0.35 * (1 if x > 0 else -1), z, 0.012)
        g.ellipsoid(c, (rz * 0.5, 0.01, rz * 0.5), 6, 3, inner, METAL)
    return tip.y


def _car_panel(g, C, F, x, z, w, h, col, mat, rear=False, depth=0.04, out=0.012):
    """Flat panel (grille, intake, garnish) sitting on the skin at (x, z), tilted with the surface. Returns its matrix."""
    sgn = -1.0 if rear else 1.0
    ys = _car_surf(C, F, x, z, rear)
    yu, yd = _car_surf(C, F, x, z + h * 0.4, rear), _car_surf(C, F, x, z - h * 0.4, rear)
    tilt = -math.atan2(yu - yd, h * 0.8)
    M = Matrix.Translation((x, ys + sgn * (depth / 2 - out), z)) @ Matrix.Rotation(tilt, 4, "X")
    g.box(M, w, depth, h, col, mat)
    return M, ys


def _car_front(g, C, F, body, paint, rng):
    y0, hw0 = F["y0"], F["hw0"]
    zb = C["zb"]
    black = "#121314"
    suv = body == "suv"
    lz = _interp(C["prof"], y0 + 0.14, 1) - (0.03 if not suv else 0.05)
    lx = hw0 * (0.64 if body == "hatch" else 0.66)
    for s in (-1, 1):
        _car_lamp(g, C, F, s * lx, lz, (0.2 if body != "hatch" else 0.18, 0.04, 0.065 if not suv else 0.055), "#7F8B93",
                  "#101214", inner="#DDE1E4", emb=0.55)
        _car_lamp(g, C, F, s * (lx + 0.02), lz - 0.075, (0.13, 0.03, 0.01), "#F4F4F0", "#F4F4F0", emb=0.2)  # DRL strip
    # grille between the lamps: dark gloss with slats (chrome bar on sedans)
    gw = (0.6 if body == "hatch" else 0.66) if not suv else 0.84
    gh = 0.14 if not suv else 0.24
    gz = lz - (0.05 if not suv else 0.08)
    M, _ = _car_panel(g, C, F, 0.0, gz, gw, gh, black, GLOSS)
    with g.at(M):
        nsl = 3 if not suv else 5
        for k in range(nsl):
            zz = -gh / 2 + gh * (k + 0.5) / nsl
            g.box(Matrix.Translation((0, -0.022, zz)), gw * 0.94, 0.008, 0.01, CHROME if body == "sedan" else "#303235",
                  METAL if body == "sedan" else GLOSS)
        for k in range(6):
            g.box(Matrix.Translation((-gw / 2 + gw * (k + 0.5) / 6, -0.02, 0)), 0.008, 0.008, gh * 0.9, "#303235", GLOSS)
    if body == "sedan":  # thick chrome wing across the top of the grille
        _car_panel(g, C, F, 0.0, gz + gh / 2 + 0.025, gw * 1.3, 0.035, CHROME, METAL, depth=0.02, out=0.01)
    # bumper: lower intake, fog lamps, skid plate, plate
    iz = zb + (0.2 if not suv else 0.24)
    _car_panel(g, C, F, 0.0, iz, 0.86 if not suv else 1.0, 0.12, black, MATTE, out=0.008)
    for s in (-1, 1):
        fx = s * hw0 * 0.74
        _car_panel(g, C, F, fx, iz + 0.03, 0.17, 0.09, black, MATTE, out=0.006)
        _car_lamp(g, C, F, fx, iz + 0.03, (0.045, 0.02, 0.035), "#E8EDF0", "#1A1A1A", emb=0.0)
    if suv:
        _car_panel(g, C, F, 0.0, zb + 0.1, 0.9, 0.07, "#A5A9AD", METAL, out=0.02)
    pz = zb + (0.33 if not suv else 0.4)
    py = _car_surf(C, F, 0.0, pz)
    plate(g, (0, py - 0.012, pz), 0.5, 0.11, PLATE_W)
    # wipers
    wy = C["cowl"] + 0.07
    wz = _interp(C["prof"], wy, 2) + 0.012
    for x0 in (-0.6, 0.05):
        g.bar((x0, wy, wz), (x0 + 0.52, wy + 0.04, wz + 0.02), 0.014, 0.01, "#0E0E0E")


def _car_rear(g, C, F, body, paint):
    y1, hw0 = F["y1"], F["hw0"]
    zb = C["zb"]
    black = "#121314"
    tl = _interp(C["prof"], y1 - 0.1, 1)
    for s in (-1, 1):
        if body == "hatch":  # tall squared-off clusters up the tailgate shoulders, clear reverse-lamp segment
            _car_lamp(g, C, F, s * hw0 * 0.8, tl + 0.02, (0.095, 0.04, 0.15), LAMP_RED, "#6E1216", rear=True, emb=0.55,
                      p=4.5)
            _car_lamp(g, C, F, s * hw0 * 0.8, tl - 0.075, (0.07, 0.03, 0.03), "#D8D6D0", "#D8D6D0", rear=True, emb=0.1,
                      p=4.0)
        else:
            wide = body == "suv"
            _car_lamp(g, C, F, s * hw0 * (0.7 if wide else 0.66), tl - 0.06, (0.2, 0.04, 0.075 if wide else 0.06),
                      LAMP_RED, "#6E1216", inner="#D9DDE0", rear=True, emb=0.55, p=2.6 if wide else 3.6)
        _car_lamp(g, C, F, s * hw0 * 0.74, zb + 0.24, (0.05, 0.015, 0.018), "#8A1216", "#8A1216", rear=True, emb=0.0)
    if body == "sedan":
        _car_panel(g, C, F, 0.0, tl - 0.06, 0.5, 0.035, CHROME, METAL, rear=True, depth=0.02, out=0.008)
    if body == "suv":  # gloss-black tailgate garnish between the lamps + chunky lower bumper
        _car_panel(g, C, F, 0.0, tl - 0.06, hw0 * 0.9, 0.05, "#0E0F10", GLOSS, rear=True, depth=0.02, out=0.006)
        _car_panel(g, C, F, 0.0, zb + 0.2, hw0 * 1.25, 0.2, "#1F2022", MATTE, rear=True, depth=0.04, out=0.008)
    pz = zb + (0.5 if body == "hatch" else 0.44)
    py = _car_surf(C, F, 0.0, pz, rear=True)
    plate(g, (0, py + 0.012, pz), 0.5, 0.11, PLATE_W, normal=Vector((0, 1, 0)))
    # panel shut lines: tailgate / boot lid outline and the bumper split, so the tail reads as pressed panels
    gap = "#0A0A0B"
    tz0 = zb + (0.38 if body == "hatch" else 0.52)
    tz1 = _interp(C["prof"], C["rglass"] + 0.02, 2) - 0.02 if body != "sedan" else tl + 0.03
    for sx_ in (-1, 1):
        xg = sx_ * hw0 * (0.62 if body == "hatch" else 0.56)
        for k in range(4):
            za, zb_ = tz0 + (tz1 - tz0) * k / 4, tz0 + (tz1 - tz0) * (k + 1) / 4
            _car_panel(g, C, F, xg, (za + zb_) / 2, 0.007, zb_ - za + 0.004, gap, MATTE, rear=True, depth=0.01, out=0.002)
    _car_panel(g, C, F, 0.0, tz0, hw0 * (1.24 if body == "hatch" else 1.12), 0.007, gap, MATTE, rear=True, depth=0.01,
               out=0.002)
    _car_panel(g, C, F, 0.0, zb + 0.27, hw0 * 1.7, 0.006, gap, MATTE, rear=True, depth=0.01, out=0.002)
    _car_panel(g, C, F, 0.0, pz, 0.56, 0.15, shade(paint, 0.72), PAINT, rear=True, depth=0.02, out=0.001)  # plate recess
    _car_panel(g, C, F, 0.0, zb + 0.14, hw0 * 1.5, 0.08, black, MATTE, rear=True, out=0.01)
    ey = _car_surf(C, F, -hw0 * 0.55, zb + 0.1, rear=True)
    g.tube([(-hw0 * 0.55, ey - 0.15, zb + 0.08), (-hw0 * 0.55, ey + 0.015, zb + 0.08)], [0.03, 0.03], side=UP, n=8,
           col="#3A3A3A", mat=METAL, round1=0.0)  # exhaust tip
    if body != "sedan":  # rear wiper + high stop lamp
        rz = _interp(C["prof"], C["rglass"] - 0.1, 2)
        g.bar((0, C["rglass"] - 0.12, rz + 0.01), (-0.35, C["rglass"] - 0.3, rz + 0.12), 0.012, 0.01, "#0E0E0E")
        g.box(Matrix.Translation((0, C["roof1"] + 0.06, _interp(C["prof"], C["roof1"], 2) - 0.01)), 0.3, 0.05, 0.03, LAMP_RED,
              GLOSS)


def _car_sides(g, C, F, body, paint, rng):
    hw0, plan = F["hw0"], F["plan"]
    trim = "#141516"
    for s in (-1, 1):
        # mirrors: body-coloured cap on a black base, glass face toward the rear
        my = C["cowl"] + 0.2
        mz = _interp(C["prof"], my, 1) + 0.07
        mx = hw0 * plan(my) - 0.04
        g.box(Matrix.Translation((s * (mx + 0.02), my + 0.02, mz - 0.03)), 0.06, 0.1, 0.04, trim)
        M = Matrix.Translation((s * (mx + 0.13), my, mz)) @ Matrix.Rotation(math.radians(s * 10), 4, "Z")
        with g.at(M):
            g.ellipsoid((0, 0, 0), (0.1, 0.05, 0.062), 8, 5, paint, PAINT,
                        deform=lambda d: Vector((d.x * 0.1, d.y * 0.05 * (1.0 if d.y < 0 else 0.25), d.z * 0.062)))
            g.box(Matrix.Translation((0, 0.014, 0)), 0.17, 0.008, 0.1, "#1A1A1A", GLOSS)
            g.box(Matrix.Translation((0, 0.02, 0)), 0.15, 0.006, 0.085, "#9FB0BC", METAL)
            g.box(Matrix.Translation((s * 0.06, -0.02, -0.01)), 0.05, 0.03, 0.012, AMBER, GLOSS)
        # door handles (body colour or chrome)
        for d0, d1 in zip(C["doors"], C["doors"][1:]):
            hy = d1 - 0.2
            hz = _interp(C["prof"], hy, 1) - 0.07
            g.box(Matrix.Translation((s * (hw0 * plan(hy) + 0.003), hy, hz)), 0.022, 0.14, 0.028,
                  CHROME if body == "sedan" else shade(paint, 0.8), METAL if body == "sedan" else PAINT)
        # fender indicator repeater
        g.box(Matrix.Translation((s * (hw0 * plan(F["fa"] + 0.5) + 0.002), F["fa"] + 0.5, C["zb"] + 0.62)), 0.012, 0.05, 0.02,
              AMBER, GLOSS)
        # wheels (outboard detail only)
        roll = rng.random()
        if body == "suv" or roll < 0.55:
            style, rim, pat = "alloy", rng.choice(("#B9BDC1", "#9DA1A6", "#6C7075")), rng.choice((6, 6, 8, 4))
        else:
            style, rim, pat = "hubcap", rng.choice(("#AEB2B6", "#9A9EA2")), None
        n = 18 if pat in (6, 9) else 16
        for ya in (F["fa"], F["ra"]):
            wheel(g, (s * (C["track"] / 2), ya, F["r"]), F["r"], C["tw"], F["r"] * 0.64, n=n, rim=rim, style=style,
                  outboard=s, pattern=pat)
        rng.seed(rng.random())
    if body == "suv":
        for s in (-1, 1):
            z0 = _interp(C["prof"], C["roof0"] + 0.1, 2) + 0.035
            z1 = _interp(C["prof"], C["roof1"] - 0.05, 2) + 0.035
            g.bar((s * 0.6, C["roof0"] + 0.1, z0), (s * 0.6, C["roof1"] - 0.05, z1), 0.035, 0.03, "#1B1B1C", GLOSS)
    # shark-fin antenna
    ay = C["roof1"] - 0.15
    az = _interp(C["prof"], ay, 2) + 0.02
    g.ellipsoid((0, ay, az + 0.02), (0.03, 0.08, 0.035), 6, 3, "#151515", GLOSS)


def car(kit, seed, body="hatch", paint=None):
    """Indian city car at the origin, nose toward −y. body hatch (Swift-class 3.85 m) | sedan (City/Dzire-class 4.3 m)
    | suv (Creta-class 4.3 m). Clear-coated paint, transparent tinted glass over a modelled cabin, plates front + rear."""
    rng = random.Random(seed * 29 + 1)
    C = CAR[body]
    if paint is None:
        cols, weights = zip(*CAR_PAINT)
        paint = rng.choices(cols, weights=weights)[0]
    paint = mute(paint, random.Random(seed * 71 + 3).uniform(0.12, 0.34))  # sun-faded, dusty clear-coat
    g = Geo()
    g.reg = seed * 3 + 1
    F = _car_frame(C)
    _car_body(g, C, F, paint, rng)
    _car_interior(g, C, F, rng)
    _car_front(g, C, F, body, paint, rng)
    _car_rear(g, C, F, body, paint)
    _car_sides(g, C, F, body, paint, rng)
    # city cars run from showroom-washed to a week of Bengaluru dust (sills, lower doors, bumpers)
    dirt = random.Random(seed * 53 + 7).uniform(0.5, 0.9)
    commit(kit, g, grime=dirt, grime_top=0.45 + dirt * 0.3, mottle=0.22 + dirt * 0.15, seed=seed)
    return {"vehicle": g.tris()}


# ================================================================ bus ===
BUS_LIVERY = {
    "blue": ("#2A5DAA", "#EDEDE8", "#EDEDE8"),
    "classic": ("#B3261E", "#EAD9B0", "#EAD9B0"),
    "green": ("#2E7D3A", "#E6E6DA", "#E6E6DA"),
}


def bus(kit, seed):
    """BMTC city bus (11.9 × 2.6 × 3.2 m), doors on the kerb (+x) side, nose toward −y."""
    rng = random.Random(seed * 31 + 4)
    livery = ("blue", "blue", "classic", "green")[seed % 4]
    lo, hi, roof = BUS_LIVERY[livery]
    g = Geo()
    g.reg = seed
    L, hw = 11.9, 1.3
    y0, y1 = -L / 2, L / 2
    fa, ra, r = -3.55, 2.85, 0.5
    arch_r = 0.6
    doors = ((-5.55, -4.6), (0.95, 1.95))
    bays = [y0 + 2.05 + k * 1.2 for k in range(9)]

    def arch(y):
        z = 0.45
        for ya in (fa, ra):
            dy = y - ya
            if abs(dy) < arch_r:
                z = max(z, r + 0.02 + math.sqrt(arch_r * arch_r - dy * dy))
        return z

    ys = {y0, y0 + 0.06, y0 + 0.2, y1 - 0.2, y1 - 0.06, y1}
    for ya in (fa, ra):
        for k in range(9):
            ys.add(round(ya - arch_r * math.cos(k / 8 * math.pi), 4))
    for d0, d1 in doors:
        ys.update((d0, d1))
    for b in bays:
        ys.update((round(b - 0.06, 4), round(b + 0.06, 4)))
    ys = sorted(ys)

    def section(y):
        f = min(1.0, 0.95 + 0.05 * clamp((y - y0) / 0.2)) * min(1.0, 0.96 + 0.04 * clamp((y1 - y) / 0.2))
        w = hw * f
        zs = arch(y)
        right = [(0, 0.42), (0.98, 0.42), (0.98, zs), (w - 0.03, zs), (w, zs + 0.04), (w, max(1.02, zs + 0.06)),
                 (w, max(1.4, zs + 0.1)), (w - 0.01, 1.44), (w - 0.03, 2.38), (w - 0.04, 2.44), (w - 0.08, 2.95),
                 (w - 0.2, 3.1), (w * 0.45, 3.16), (0, 3.17)]
        pts = [Vector((x, y, z)) for x, z in right]
        return pts + [Vector((-x, y, z)) for x, z in reversed(right[1:-1])]

    rings = [section(y) for y in ys]

    def colfn(i, k, cc):
        b = k if k <= 12 else 25 - k
        y, x = cc.y, cc.x
        if b <= 2:
            return (DARK, MATTE)
        if x > 0 and 3 <= b <= 8 and any(d0 < y < d1 for d0, d1 in doors):
            return ((TINT, GLOSS) if b in (6, 7) or b == 5 else ("#3A3D40", PAINT))
        if b == 3:
            return ("#2A2B2D", MATTE)
        if b in (4, 5):
            return (lo, PAINT)
        if b == 6:
            return ("#D8D8D2", PAINT)
        if b == 7:
            if y0 + 0.3 < y < y1 - 0.25 and not any(abs(y - bb) < 0.06 for bb in bays):
                return (TINT, GLOSS)
            return ("#26292C", PAINT)
        if b in (8, 9):
            return (hi, PAINT)
        return (roof, PAINT)

    g.loft(rings, colfn=colfn, cap0=(lo, PAINT), cap1=(lo, PAINT))
    # front: windscreen, destination board housing, bumper, lamps, grille, mirrors
    g.box(Matrix.Translation((0, y0 - 0.02, 1.88)) @ Matrix.Rotation(math.radians(-4), 4, "X"), 2.36, 0.03, 1.26, TINT, GLOSS)
    g.box(Matrix.Translation((0, y0 - 0.025, 1.88)), 0.05, 0.035, 1.26, "#1B1B1B")
    g.box(Matrix.Translation((0, y0 - 0.02, 2.72)), 2.3, 0.03, 0.34, "#111214")
    g.box(Matrix.Translation((0, y0 - 0.06, 0.5)), 2.56, 0.14, 0.24, "#2A2B2D")
    g.box(Matrix.Translation((0, y0 - 0.02, 0.95)), 1.2, 0.03, 0.26, "#2A2B2D")
    plate(g, (0, y0 - 0.14, 0.52), 0.5, 0.12, PLATE_Y)
    for s in (-1, 1):
        for kk in range(2):
            g.box(Matrix.Translation((s * (0.98 - kk * 0.22), y0 - 0.025, 0.86)), 0.17, 0.02, 0.13, LENS, LAMP)
        g.bar((s * 1.2, y0 + 0.25, 2.45), (s * 1.5, y0 - 0.18, 2.5), 0.04, 0.04, "#151515")
        g.box(Matrix.Translation((s * 1.5, y0 - 0.2, 2.2)), 0.07, 0.12, 0.42, "#151515")
        g.box(Matrix.Translation((s * 1.02, y1 + 0.02, 0.9)), 0.2, 0.03, 0.34, LAMP_RED, LAMP)
    g.box(Matrix.Translation((0, y1 + 0.02, 1.95)), 2.0, 0.03, 0.8, TINT, GLOSS)
    g.box(Matrix.Translation((0, y1 + 0.02, 0.8)), 1.8, 0.03, 0.46, "#2A2B2D")
    plate(g, (0, y1 + 0.04, 0.52), 0.5, 0.12, PLATE_Y, normal=Vector((0, 1, 0)))
    for x0 in (-1.05, 0.05):
        g.bar((x0, y0 - 0.04, 1.3), (x0 + 0.95, y0 - 0.04, 1.36), 0.02, 0.015, "#121212")
    for s in (-1, 1):
        wheel(g, (s * 1.02, fa, r), r, 0.28, 0.3, n=16, rim="#9A9EA2", hub="#6B6F73")
        wheel(g, (s * 1.02, ra, r), r, 0.28, 0.3, n=16, rim="#9A9EA2", hub="#6B6F73")
        wheel(g, (s * 0.74, ra, r), r, 0.26, 0.3, n=12, rim="#6B6F73")
    commit(kit, g, grime=0.5, grime_top=1.1, mottle=0.3, seed=seed)
    # official BMTC livery decals (shared with props/street_life.py)
    side = kit.sign("bmtc_side.png", "street")
    kit.decal(side, (-hw - 0.012, 1.55, 1.1), (-hw - 0.012, -1.95, 1.1), 0.28 * 1.1)
    kit.decal(side, (hw + 0.012, -1.6, 1.1), (hw + 0.012, 0.6, 1.1), 0.24)
    dest = kit.sign("bmtc_dest.png", "street")
    kit.decal(dest, (-1.05, y0 - 0.04, 2.58), (1.05, y0 - 0.04, 2.58), 0.28, emission=1.2)
    kit.decal(dest, (0.85, y1 + 0.04, 2.45), (-0.85, y1 + 0.04, 2.45), 0.24, emission=1.2)
    _ = rng
    return {"vehicle": g.tris()}


# ================================================================ preview ===
def build(kit, variant="showcase"):
    """showcase: people grid + vehicle lineup; people: 32 characters; vehicles; closeup: riders + scale set."""
    variant = variant or "showcase"
    materials(kit)
    stats = {}

    def rec(key, val):
        stats[key] = val
        print(f"PVTRIS {key} {val}")

    if variant in ("showcase", "people"):
        poses = ("walk", "walk", "stand", "talk", "phone", "walk", "phone_walk", "stand")
        oy = 3.0 if variant == "showcase" else 0.0
        for i in range(32):
            row, col = divmod(i, 8)
            with kit.at((col - 3.5) * 1.0, oy + row * 1.3, 0):
                t = person(kit, i, pose=poses[(i + row) % len(poses)])
            rec(f"person_{i}", t)
        if variant == "people":
            bake(kit)
            return stats
    if variant == "poses":  # eye-level line-up of the pose/outfit features
        lineup = ((12, "walk", None), (5, "phone", 1), (13, "stand", 1), (10, "walk", None), (0, "walk", None),
                  (21, "phone_walk", None), (2, "stand", 0), (3, "talk", None), (26, "walk", None), (8, "stand", 3),
                  (17, "phone", 0), (28, "walk", None))
        for i, (seed, pose, var) in enumerate(lineup):
            with kit.at((i - 5.5) * 0.95, (i % 2) * 0.6, 0):
                rec(f"pose_{seed}_{pose}", person(kit, seed, pose=pose, variant=var))
        bake(kit)
        return stats
    if variant in ("showcase", "vehicles"):
        items = [
            ("scooter", lambda: scooter(kit, 1, rider=True, pillion="side"), 1.6),
            ("scooter_empty", lambda: scooter(kit, 4, rider=False), 1.2),
            ("motorcycle", lambda: motorcycle(kit, 2, rider=True, pillion=True), 1.6),
            ("auto", lambda: auto_rickshaw(kit, 3), 2.2),
            ("hatch", lambda: car(kit, 4, "hatch", "#E9E9E4"), 2.6),
            ("sedan", lambda: car(kit, 5, "sedan", "#A7ABAE"), 2.6),
            ("suv", lambda: car(kit, 6, "suv", "#A31E23"), 2.8),
            ("bus", lambda: bus(kit, 0), 3.6),
        ]
        x = -12.0
        oy = -4.0 if variant == "showcase" else 0.0
        for name, fn, w in items:
            with kit.at(x + w / 2, oy, 0):
                rec(name, fn())
            with kit.at(x + w / 2 + w / 2 + 0.2, oy - 1.0, 0):
                person(kit, 40 + int(x), pose="stand")
            x += w + 1.2
        bake(kit)
        return stats
    if variant == "traffic":  # the exact seeds props/avenue_dressing.py instances as street traffic, riding away (−y)
        pil = (False, True, "side", False, False, "side", False, False)
        for i in range(8):
            with kit.at(-5.6 + (i % 4) * 1.5, -4.0 + (i // 4) * 3.2 + (i % 2) * 0.7, 0):
                rec(f"scooter_r{i}", scooter(kit, 500 + i, rider=True, pillion=pil[i]))
        for i, p in enumerate((False, True, False, False, False)):
            with kit.at(0.8 + (i % 3) * 1.6, -3.4 + (i // 3) * 3.4 + (i % 2) * 0.8, 0):
                rec(f"bike_r{i}", motorcycle(kit, 600 + i, rider=True, pillion=p))
        for i in range(3):
            with kit.at(6.4 + i * 1.8, -3.0 + i * 2.2, 0):
                rec(f"auto_{i}", auto_rickshaw(kit, 400 + i))
        with kit.at(11.8, 0.0, 0):
            rec("auto_parked", auto_rickshaw(kit, 410, driver=False))
        for i, (body, paint) in enumerate((("hatch", "#A31E23"), ("sedan", "#A7ABAE"), ("suv", "#E9E9E4"), ("hatch", "#23407A"))):
            with kit.at(15.0 + i * 2.3, (i % 2) * 1.5, 0):
                rec(f"car_{i}", car(kit, 300 + i, body, paint))
        for i in range(8):  # parked two-wheelers
            with kit.at(-6.0 + i * 1.08, 6.2, 32):
                (scooter if i < 5 else motorcycle)(kit, 800 + i, rider=False)
        for i in range(10):  # a kerb of pedestrians: walkers, standers, delivery staff
            with kit.at(-6.0 + i * 1.1, 8.4 + (i % 2) * 0.5, 180 if i % 3 else 20):
                if i < 5:
                    person(kit, i * 3, pose="walk")
                elif i < 8:
                    person(kit, 40 + i, pose="phone" if i % 2 else "stand")
                else:
                    person(kit, 700 + i - 8, pose="phone" if i % 2 else "stand", outfit="delivery")
        bake(kit)
        return stats
    if variant == "closeup":
        with kit.at(-2.6, 0.0, 0):
            rec("scooter_side", scooter(kit, 1, rider=True, pillion="side"))
        with kit.at(-1.4, 0.4, 0):
            rec("motorcycle", motorcycle(kit, 2, rider=True, pillion=True))
        with kit.at(0.4, 0.8, 0):
            rec("scooter_astride", scooter(kit, 7, rider=True, pillion=True))
        with kit.at(2.4, 1.2, 0):
            rec("auto", auto_rickshaw(kit, 3))
        with kit.at(5.2, 1.8, 0):
            rec("hatch", car(kit, 4, "hatch", "#A31E23"))
        for i, (px, py, rot, pose) in enumerate(((-3.6, -1.8, 20, "walk"), (-1.2, -2.0, 90, "talk"), (-0.4, -2.0, -90, "talk"),
                                                 (1.0, -1.6, 0, "phone"), (3.6, -1.4, 160, "walk"), (6.6, -0.8, -30, "stand"),
                                                 (-5.0, -0.6, 0, "sit"), (-4.3, -0.6, 0, "sit"), (-2.6, -2.6, 200, "phone_walk"))):
            with kit.at(px, py, rot):
                rec(f"ped_{i}", person(kit, 60 + i, pose=pose))
        bench = Geo()
        bench.cube((-4.65, -0.4, 0.425), (1.8, 0.45, 0.05), "#1F5AA6", PAINT)
        for bx in (-5.4, -3.9):
            bench.cube((bx, -0.4, 0.2), (0.06, 0.06, 0.4), "#9A9EA2", PAINT)
        commit(kit, bench)
        bake(kit)
        return stats
    single = {
        "scooter": lambda: scooter(kit, 1, rider=True, pillion="side"),
        "scooter_astride": lambda: scooter(kit, 7, rider=True, pillion=True),
        "motorcycle": lambda: motorcycle(kit, 2, rider=True, pillion=False),
        "auto": lambda: auto_rickshaw(kit, 3),
        "hatch": lambda: car(kit, 4, "hatch", "#E9E9E4"),
        "sedan": lambda: car(kit, 5, "sedan", "#A7ABAE"),
        "suv": lambda: car(kit, 6, "suv", "#A31E23"),
        "bus": lambda: bus(kit, 0),
    }
    if variant in single:
        rec(variant, single[variant]())
        with kit.at(1.4 if variant not in ("bus", "suv", "sedan", "hatch") else 2.2, 0.3, 0):
            person(kit, 3, pose="stand", variant=0)
        bake(kit)
        return stats
    raise ValueError(f"unknown variant {variant}")
