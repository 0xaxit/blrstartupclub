"""Bengaluru trees for the district (web friendly, instanced), in the avenue trees' leaf-card style.

Every tree is a bark skeleton (props/avenue_dressing.py _Wood / _grow_skeleton) dressed with
alpha-cut leaf-spray cards whose vertex colour (glTF COLOR_0) carries the painted light, so the
district's yard, street, park and lake-edge trees match 100 Feet Road's rain trees. <= 2.9k
triangles per tree (bushes <= 0.7k); district.py instances every source.

    from props import trees
    trees.materials(kit, work_dir)          # once, before building sources
    trees.SPECIES                           # name -> builder(kit, variant)
    trees.build(kit, "rain", variant=1)     # one tree at the local origin, REF_H tall

Species (builder heights are normalised to REF_H metres; scale when placing):
  rain       - rain tree / Samanea, district size: low wide umbrella of bipinnate sprays
  neem       - rounded-oval crown of drooping fine pinnate leaves
  mango      - low fork, dense dark dome of lanceolate leaf fans (some bronze flush)
  honge      - pongamia: dense glossy spreading dome, broad ovate leaflets
  gulmohar   - flat umbrella, flame clusters over feathery green
  tabebuia   - pink trumpet tree
  coconut    - curved coconut palm (avenue palm builder)
  areca      - clump of two areca (supari) palms
  bougain    - magenta bougainvillea mound (compound walls, ~3-5 m)
  shrub      - low garden / hedge bush

Materials: avenue_rain_leaf / avenue_gulmohar_leaf / avenue_tabebuia_leaf / avenue_palm_leaf
(avenue atlas) and tree_leaf_cards (DIST_ATLAS: neem, mango, honge, bougainvillea, bush cells).
All are alpha clip (glTF MASK), so Cycles and three.js cast leaf-shaped, dappled shadows.
The old puff Canopy below stays only for avenue_dressing.Crown.
"""

import math
import random
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise

REF_H = 10.0  # builders make a REF_H-metre tree; district scales per instance
LEAF_TEX_TILE = 2.5  # metres per leaf texture repeat (box UVs in kit.finalize)
CANOPY_TRIS = 1360  # canopy budget; trunk adds ~60-100
# tone sets: (light top, mid body, cool shadow) in sRGB hex
TONES = {
    "rain": ("#8DC05A", "#468A43", "#1F4F45"),
    "neem": ("#A3CF62", "#5A9F47", "#265E48"),
    "olive": ("#B3CC6E", "#779D46", "#3A6044"),
    "deep": ("#7BB455", "#367C43", "#1A4744"),
    "gulmohar": ("#FFB072", "#EC764C", "#AF4848"),
    "tabebuia": ("#FFD6E6", "#F09EC2", "#B56FA2"),
    "bougain": ("#F8A2CE", "#DC5C9D", "#933D80"),
}
ALT = {"rain": "deep", "neem": "olive", "olive": "neem", "deep": "rain"}  # neighbouring green per clump
ALT_RATE = 0.35
BARK = ("tree_bark", "#80593F")
LEAF_MAT = "tree_leaf"
COLOR_ATTR = "Col"
LIGHT_T, SHADE_T = 0.5, -0.1  # puff-normal z thresholds between the three tones
BURIED = 0.86  # a face is culled only when well inside another puff (noise/facets leave no holes)
CREVICE = 1.18  # a vertex this close (in radii) to another puff sits in a crevice


def lin(hex_str):
    h = hex_str.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return Vector(out)


# ------------------------------------------------------------- materials ---
def _value_noise(size, cell, seed):
    g = np.random.default_rng(seed).random((size // cell + 1, size // cell + 1))
    g = np.pad(g, ((0, 1), (0, 1)), mode="wrap")  # tileable
    t = np.linspace(0, size / cell, size, endpoint=False)
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    a = g[i][:, i] * (1 - f[None, :]) + g[i][:, i + 1] * f[None, :]
    b = g[i + 1][:, i] * (1 - f[None, :]) + g[i + 1][:, i + 1] * f[None, :]
    return a * (1 - f[:, None]) + b * f[:, None]


def leaf_image(work, size=256):
    """Tileable, low-contrast painted leaf dabs (near white so COLOR_0 carries the colour)."""
    name = "tree_leafdabs"
    if name in bpy.data.images:
        return bpy.data.images[name]
    rng = np.random.default_rng(11)
    img = 0.93 + 0.05 * (_value_noise(size, 32, 1) - 0.5)
    yy, xx = np.mgrid[0:size, 0:size]
    for _ in range(420):  # soft rounded dabs, lit on the upper side
        cx, cy = rng.random(2) * size
        r = rng.uniform(4.0, 9.0)
        ang = rng.uniform(-0.6, 0.6)
        dx = (xx - cx + size / 2) % size - size / 2
        dy = (yy - cy + size / 2) % size - size / 2
        u = dx * math.cos(ang) + dy * math.sin(ang)
        v = -dx * math.sin(ang) + dy * math.cos(ang)
        d = (u / r) ** 2 + (v / (r * 0.65)) ** 2
        m = d < 1
        shade = rng.uniform(0.9, 1.02) + 0.05 * np.clip(-v / r, -1, 1)
        img[m] = img[m] * 0.35 + shade[m] * 0.65
        rim = (d >= 1) & (d < 1.25)
        img[rim] *= 0.95  # faint outline between dabs
    img = np.clip(img, 0, 1).astype(np.float32)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = img
    image = bpy.data.images.new(name, size, size, alpha=False)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(Path(work) / f"{name}.png")
    image.file_format = "PNG"
    image.save()
    return image


def _leaf_mat(kit, name, image):
    """Leaf dabs multiplied by the per-vertex foliage colour (glTF COLOR_0)."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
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
    kit.MATS[name] = mat
    kit.TILE[name] = LEAF_TEX_TILE
    return mat


def materials(kit, work):
    _leaf_mat(kit, LEAF_MAT, leaf_image(work))
    if BARK[0] not in kit.MATS:
        kit.flat(BARK[0], BARK[1], rough=0.95)


# -------------------------------------------------------------- geometry ---
class Canopy:
    """A crown of overlapping ellipsoid puffs, each shaded in three painted tones.

    blob(tones, centre, r, squash, shade=0) adds a puff; `shade` pushes the whole
    puff towards darker tones (0 = normal, 1 = one step darker: lower / inner puffs).
    emit() meshes every puff as a smooth icosphere (subdivision 2, refined to 3
    for the sunny top puffs while the budget allows), culls faces buried in other
    puffs and writes the tone of each vertex into the COLOR_0 attribute.
    """

    def __init__(self, kit, seed):
        self.kit = kit
        self.blobs = []  # (tone set, centre, radii, shade)
        self.seed = seed

    def blob(self, tones, c, r, squash=0.8, shade=0):
        self.blobs.append((TONES[tones], Vector(c), Vector((r, r, r * squash)), shade))

    def _inside(self, p, skip, margin=1.0):
        best = float("inf")
        for j, (_, c, rad, _) in enumerate(self.blobs):
            if j == skip:
                continue
            q = Vector(((p.x - c.x) / rad.x, (p.y - c.y) / rad.y, (p.z - c.z) / rad.z))
            best = min(best, q.length)
        return best < margin, best

    def _puff(self, i, subdiv, amp, freq):
        tones, c, rad, shade = self.blobs[i]
        off = Vector((self.seed * 13.7 + i * 5.1, self.seed * 7.1, self.seed * 3.3 + i))
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=subdiv, radius=1.0)
        cols = [lin(t) for t in tones]
        verts = {}
        for v in tmp.verts:
            n = v.co.normalized()
            p = c + Vector((n.x * rad.x, n.y * rad.y, n.z * rad.z))
            bump = 1.0 + amp * (noise.noise(p * freq + off) + 0.6 * noise.noise(p * freq * 2.7 + off))
            p = c + Vector((n.x * rad.x, n.y * rad.y, n.z * rad.z)) * bump
            # painted light: tone band from the puff's own up-facing normal
            en = Vector((n.x / rad.x, n.y / rad.y, n.z / rad.z)).normalized()
            step = 0 if en.z > LIGHT_T else (1 if en.z > SHADE_T else 2)
            _, near = self._inside(p, i)
            if near < CREVICE and step == 1:  # crevices under a neighbour: mid -> shadow, tops stay lit
                step = 2
            step = min(2, step + shade)
            if shade and en.z > LIGHT_T:  # an inner puff peeking through a gap reads mid, never black
                step = 1
            verts[v] = (p, cols[step])
        faces = []
        for f in tmp.faces:
            cen = sum((verts[v][0] for v in f.verts), Vector()) / len(f.verts)
            if not self._inside(cen, i, BURIED)[0]:
                faces.append(list(f.verts))
        return tmp, verts, faces

    def emit(self, amp=0.06, freq=0.55, budget=CANOPY_TRIS):
        """Mesh all puffs at subdivision 2, then refine the top ones to 3 while the budget allows."""
        kit = self.kit
        order = sorted(range(len(self.blobs)), key=lambda j: (self.blobs[j][3], -self.blobs[j][1].z))  # sunny tops first
        parts = [self._puff(i, 2, amp, freq) for i in range(len(self.blobs))]
        tris = sum(len(p[2]) for p in parts)
        for j in order:
            fine = self._puff(j, 3, amp, freq)
            extra = len(fine[2]) - len(parts[j][2])
            if tris + extra > budget:
                fine[0].free()
                continue
            parts[j][0].free()
            parts[j] = fine
            tris += extra
        m = kit.xf()
        target = kit.bm_for(LEAF_MAT)
        layer = target.verts.layers.float_color.get(COLOR_ATTR) or target.verts.layers.float_color.new(COLOR_ATTR)
        for tmp, verts, faces in parts:
            vmap = {}
            for f in faces:
                for v in f:
                    if v not in vmap:
                        p, col = verts[v]
                        nv = target.verts.new(m @ p)
                        nv[layer] = (col.x, col.y, col.z, 1.0)
                        vmap[v] = nv
                target.faces.new([vmap[v] for v in f])
            tmp.free()
        return tris


# ============================================ district tree family (leaf cards) ===
# The district's trees share the avenue trees' construction (props/avenue_dressing.py): a
# pipe-model bark skeleton with cylindrical UVs, dressed with alpha-cut leaf-spray cards
# (glTF alphaMode MASK, double sided, translucent in Cycles) whose vertex colour carries the
# painted light. Rain tree, gulmohar and tabebuia cards come from the avenue atlas; neem, mango,
# honge, bougainvillea and hedge sprays from DIST_ATLAS below. Every source is <= TREE_TRIS.
TREE_TRIS = 2900  # web budget per district tree (bark + cards)
SHRUB_TRIS = 700  # bushes are placed by the hundred (roof pots, park beds)
DIST_ATLAS = "district_tree_cards_v3.png"  # blender/signs/trees/, painted when missing
DIST_GRID = (4, 2)
DIST_CELLS = ("neem_a", "neem_b", "mango_a", "mango_b", "honge_a", "honge_b", "bougain_a", "bush_a")
DIST_PX = 512
DIST_MAT = "tree_leaf_cards"  # contains "leaf": the web toon shader treats it as foliage
# canopy tones per species (sunlit top, mid body, underside), sRGB; same value range as the avenue's
NEEM_TONES = (("#C4D57C", "#88A95B", "#5A7D51"), ("#BBCF73", "#7FA154", "#53774C"))
MANGO_TONES = (("#A3B46A", "#62824A", "#3F5E3F"), ("#ABB86F", "#6A874D", "#456242"))
HONGE_TONES = (("#C2D878", "#83AB57", "#527C4A"), ("#B6D06E", "#78A150", "#4B7446"))
RAIN_TONES_D = (("#CBD37F", "#95AD63", "#62815A"), ("#C1CC74", "#8AA55D", "#5A7B56"), ("#D1D588", "#9CB067", "#69855D"))
BOUGAIN_TONES = (("#FFFFFF", "#E2DEE0", "#B2AAAE"),)  # the bougainvillea cell is painted in colour
BUSH_TONES = (("#B4C870", "#779A52", "#4C6E46"), ("#A9BF68", "#6C8F4C", "#466842"))


def _ad():
    from props import avenue_dressing as ad  # noqa: PLC0415 (avenue_dressing imports this module)

    return ad


# ---- the district card atlas ----
def _pinnate(cv, rng, o, ang, length, pairs, lsize, tint, curve=0.2, dark=1.0, aspect=0.3, fwd=0.9,
             terminal=True, droop=0.0):
    """Once-pinnate leaf: a rachis with `pairs` leaflet pairs (neem, honge), leaflets angled forward."""
    stem = tuple(c * 0.5 * dark for c in tint)
    steps = 8
    pts, angs = [o], [ang]
    for i in range(steps):
        a = ang + curve * (i + 1) / steps
        p = pts[-1]
        pts.append((p[0] + math.cos(a) * length / steps, p[1] + math.sin(a) * length / steps))
        angs.append(a)
    for p, q in zip(pts, pts[1:]):
        cv.line(p, q, max(1.0, lsize * 0.07), stem)
    for j in range(pairs):
        t = 0.18 + 0.78 * j / max(1, pairs - 1)
        i = min(steps, round(t * steps))
        base, ra = pts[i], angs[i]
        size = lsize * (0.75 + 0.35 * math.sin(math.pi * min(1.0, t * 1.1))) * rng.uniform(0.9, 1.1)
        for side in (-1, 1):
            la = ra + side * rng.uniform(fwd - 0.2, fwd + 0.2) - droop * side
            c = (base[0] + math.cos(la) * size * 0.95, base[1] + math.sin(la) * size * 0.95)
            col = tuple(k * dark for k in _jit(tint, rng))
            cv.ellipse(c[0], c[1], size, size * aspect, la + side * 0.12, col)
    if terminal:
        tip, ta = pts[-1], angs[-1]
        size = lsize * 1.05
        cv.ellipse(tip[0] + math.cos(ta) * size * 0.9, tip[1] + math.sin(ta) * size * 0.9, size, size * aspect, ta,
                   tuple(k * dark for k in _jit(tint, rng)))


def _jit(col, rng, amt=0.05):
    j = rng.uniform(-amt, amt)
    return tuple(max(0.0, min(1.0, c + j)) for c in col)


def _twig(cv, rng, n, segs=6, rise=0.13):
    twig = [(n * 0.5, n * 0.03)]
    for _ in range(segs):
        p = twig[-1]
        twig.append((p[0] + rng.uniform(-0.03, 0.03) * n, p[1] + n * rise))
    for p, q in zip(twig, twig[1:]):
        cv.line(p, q, n * 0.006, (0.4, 0.36, 0.3))
    return twig


def _paint_district_cell(cv, rng, kind):
    tints = ((1.0, 1.0, 0.8), (0.9, 0.95, 0.86), (0.78, 0.87, 0.88))  # = avenue CARD_TINTS
    n = cv.n
    c = (n * 0.5, n * 0.5)
    if kind == "neem_a":  # neem: whorls of drooping pinnate leaves, narrow sickle leaflets
        for i in range(11):
            a = i / 11 * math.tau + rng.uniform(-0.25, 0.25)
            o = (c[0] + math.cos(a) * n * 0.03, c[1] + math.sin(a) * n * 0.03)
            _pinnate(cv, rng, o, a, n * rng.uniform(0.3, 0.42), rng.choice((6, 7, 8)), n * 0.034, rng.choice(tints),
                     curve=rng.uniform(-0.45, 0.45), dark=0.8 + 0.02 * i, aspect=0.26, fwd=1.0, droop=0.15)
    elif kind == "neem_b":  # branchlet for drooping rim cards (attached at the bottom edge)
        twig = _twig(cv, rng, n)
        for i, p in enumerate(twig[1:]):
            for side in (-1, 1):
                a = math.pi / 2 + side * rng.uniform(0.5, 1.1)
                _pinnate(cv, rng, p, a, n * rng.uniform(0.22, 0.3), 6, n * 0.03, rng.choice(tints),
                         curve=-side * 0.3, dark=0.8 + 0.03 * i, aspect=0.26, fwd=1.0)
    elif kind in ("mango_a", "mango_b"):  # mango: rosettes of long lanceolate leaves with a pale midrib
        flush = kind == "mango_b"
        for _r in range(20):  # lopsided fans that droop to one side, not radial stars
            rr, ra = n * 0.36 * math.sqrt(rng.random()), rng.uniform(0, math.tau)
            rc = (c[0] + math.cos(ra) * rr, c[1] + math.sin(ra) * rr)
            m = rng.randint(5, 8)
            fan, spread = rng.uniform(0, math.tau), rng.uniform(2.2, 3.6)
            for k in range(m):
                a = fan + (k / max(1, m - 1) - 0.5) * spread + rng.uniform(-0.15, 0.15)
                ln = n * rng.uniform(0.04, 0.075)
                bronze = flush and rng.random() < 0.25
                tint = (0.96, 0.8, 0.68) if bronze else rng.choice(tints)
                mid = (rc[0] + math.cos(a) * ln, rc[1] + math.sin(a) * ln)
                cv.ellipse(mid[0], mid[1], ln, ln * 0.21, a, _jit(tint, rng), rim=0.84)
                cv.line(rc, (rc[0] + math.cos(a) * ln * 1.8, rc[1] + math.sin(a) * ln * 1.8), 1.0,
                        tuple(min(1.0, v * 1.08) for v in tint))
    elif kind == "honge_a":  # honge / pongamia: glossy compound leaves, 2-3 pairs of broad ovate leaflets
        for i in range(10):
            a = i / 10 * math.tau + rng.uniform(-0.3, 0.3)
            o = (c[0] + math.cos(a) * n * 0.05, c[1] + math.sin(a) * n * 0.05)
            _pinnate(cv, rng, o, a, n * rng.uniform(0.24, 0.32), rng.choice((2, 3)), n * 0.065, rng.choice(tints),
                     curve=rng.uniform(-0.3, 0.3), dark=0.82 + 0.02 * i, aspect=0.55, fwd=0.95)
    elif kind == "honge_b":
        twig = _twig(cv, rng, n)
        for i, p in enumerate(twig[1:]):
            for side in (-1, 1):
                a = math.pi / 2 + side * rng.uniform(0.5, 1.1)
                _pinnate(cv, rng, p, a, n * 0.2, 2, n * 0.055, rng.choice(tints), curve=-side * 0.3,
                         dark=0.82 + 0.03 * i, aspect=0.55, fwd=0.95)
    elif kind == "bougain_a":  # painted in colour: magenta bract trios over dark heart-shaped leaves
        for _ in range(26):
            r = n * 0.42 * math.sqrt(rng.random())
            a = rng.uniform(0, math.tau)
            p = (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r)
            sz = n * rng.uniform(0.035, 0.05)
            cv.ellipse(p[0], p[1], sz, sz * 0.6, rng.uniform(0, math.tau), _jit((0.2, 0.36, 0.16), rng, 0.04), rim=0.85)
        for _ in range(44):
            r = n * 0.4 * math.sqrt(rng.random())
            a = rng.uniform(0, math.tau)
            p = (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r)
            sz = n * rng.uniform(0.028, 0.04)
            rot = rng.uniform(0, math.tau)
            hue = rng.choice(((0.86, 0.12, 0.48), (0.93, 0.25, 0.6), (0.78, 0.1, 0.42), (0.95, 0.45, 0.7)))
            for k in range(3):
                pa = rot + k / 3 * math.tau
                cv.ellipse(p[0] + math.cos(pa) * sz * 0.6, p[1] + math.sin(pa) * sz * 0.6, sz * 0.75, sz * 0.58, pa,
                           _jit(hue, rng, 0.05), rim=0.82)
            cv.ellipse(p[0], p[1], sz * 0.16, sz * 0.16, 0, (1.0, 0.95, 0.8), rim=1.0, grad=0)
    elif kind == "bush_a":  # hedge / croton / ixora bush: many small ovate leaves
        for _ in range(170):
            r = n * 0.44 * math.sqrt(rng.random())
            a = rng.uniform(0, math.tau)
            p = (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r)
            sz = n * rng.uniform(0.028, 0.042)
            cv.ellipse(p[0], p[1], sz, sz * 0.5, a + rng.uniform(-0.6, 0.6), _jit(rng.choice(tints), rng), rim=0.82)


def _paint_district_atlas(path, ss=2):
    ad = _ad()
    cols, rows = DIST_GRID
    n = DIST_PX
    atlas = np.zeros((rows * n, cols * n, 4), np.float32)
    for idx, kind in enumerate(DIST_CELLS):
        cv = ad._Canvas(n * ss)
        _paint_district_cell(cv, random.Random(2701 + idx), kind)
        a = cv.a.reshape(n, ss, n, ss).mean(axis=(1, 3))
        rgb = (cv.rgb * cv.a[..., None]).reshape(n, ss, n, ss, 3).sum(axis=(1, 3)) / ss / ss
        rgb = rgb / np.maximum(a[..., None], 1e-4)
        mean = rgb[a > 0.5].mean(axis=0) if (a > 0.5).any() else np.ones(3)
        rgb[a < 0.02] = mean  # bleed under the cut-out so mips stay leaf-coloured
        r, cc = divmod(idx, cols)
        atlas[r * n:(r + 1) * n, cc * n:(cc + 1) * n, :3] = rgb
        atlas[r * n:(r + 1) * n, cc * n:(cc + 1) * n, 3] = a
    image = bpy.data.images.new("district_tree_cards", cols * n, rows * n, alpha=True)
    image.pixels.foreach_set(atlas.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    return image


def _district_material(kit):
    """The avenue card material (alpha clip, translucency, COLOR_0) with the district atlas."""
    if DIST_MAT in kit.MATS:
        return kit.MATS[DIST_MAT]
    ad = _ad()
    path = kit.sign(DIST_ATLAS, "trees")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _paint_district_atlas(path)
    mat = ad._card_material(kit, DIST_MAT)
    tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    return mat


def _dist_uv(kind):
    cols, rows = DIST_GRID
    r, c = divmod(DIST_CELLS.index(kind), cols)
    e = 0.004
    return (c + e) / cols, (r + e) / rows, (c + 1 - e) / cols, (r + 1 - e) / rows


def _cards():
    """ad._Cards that also takes DIST_CELLS kinds (UVs remapped into the district atlas)."""
    ad = _ad()

    class DistrictCards(ad._Cards):
        def _remap(self, kind):
            if kind not in DIST_CELLS:
                return
            a, b = ad._cell_uv("rain_a"), _dist_uv(kind)
            prio, verts, faces, uvs, col = self.cards[-1]
            uvs = [[(b[0] + (u - a[0]) / (a[2] - a[0]) * (b[2] - b[0]), b[1] + (v - a[1]) / (a[3] - a[1]) * (b[3] - b[1]))
                    for u, v in f] for f in uvs]
            self.cards[-1] = (prio, verts, faces, uvs, col)

        def flat(self, c, normal, spin, size, kind, col, prio=1.0, aspect=1.0):
            super().flat(c, normal, spin, size, "rain_a" if kind in DIST_CELLS else kind, col, prio, aspect)
            self._remap(kind)

        def bent(self, root, out, size, drop, kind, col, prio=1.0):
            super().bent(root, out, size, drop, "rain_a" if kind in DIST_CELLS else kind, col, prio)
            self._remap(kind)

    return DistrictCards()


# ---- one generic crown grower, parametrised per species ----
def _grow(kit, name, seed, p):
    """Trunk + limbs + card crown from a species parameter dict `p` (all lengths for a REF_H tree)."""
    ad = _ad()
    rng = random.Random(seed)
    h = REF_H * rng.uniform(0.95, 1.05)
    wood = ad._Wood(rng.choice(p["bark"]), seed=seed, lichen_amt=rng.uniform(0.25, 0.6))
    h_top = rng.uniform(*p["bole"])
    r0 = rng.uniform(*p["girth"]) / 2
    pos, radius = ad._trunk(wood, rng, h_top, r0, rng.uniform(0, p.get("lean", 8)), rng.uniform(0, math.tau),
                            flare=p.get("flare", 0.45), buttress=(2, 4), flute=0.04, whitewash=rng.random() < p.get("wash", 0),
                            sides=p.get("sides", 9), step=1.2)
    top = pos(h_top)
    if p["form"] == "umbrella":
        R = rng.uniform(*p["R"])
        cc = Vector((top.x * 0.6 + rng.uniform(-0.5, 0.5), top.y * 0.6 + rng.uniform(-0.5, 0.5), 0))
        shell = ad._Shell(rng, cc, R, h * rng.uniform(0.95, 1.0), h * rng.uniform(*p["drop"]), power=p.get("power", 2.4),
                          rim_droop=p.get("rim_droop", 0.8), rag=rng.uniform(0.12, 0.2))
        clusters = ad._sample_clusters(rng, shell, rng.randint(*p["n"]), seed, holes=p.get("holes", 0.0),
                                       hole_freq=1.6 / R, low_tier=0.18, depth=(0.15, p["depth"]), low=p["low"])
        clusters = [c for c in clusters if c[0].z > h_top + 0.8]
    else:  # "dome": clusters in the outer layer of an upright ellipsoid
        R = rng.uniform(*p["R"])
        rz = rng.uniform(*p["rz"])
        cz = h - rz
        cen = (top.x + rng.uniform(-0.3, 0.3), top.y + rng.uniform(-0.3, 0.3), cz)
        clusters = ad._ellipsoid_clusters(rng, cen, R, rz, rng.randint(*p["n"]), p["spacing"], seed,
                                          holes=p.get("holes", 0.0), hole_freq=p.get("hole_freq", 0.35),
                                          lower=p.get("lower", -0.5))
        shell = ad._Shell(rng, (cen[0], cen[1], 0), R, h, rz * 1.5, power=2.0)
    pts = [c[0] for c in clusters]
    n_limbs = rng.choice(p["limbs"])
    zs = sorted(rng.uniform(h_top * p.get("fork", 0.75), h_top) for _ in range(n_limbs - 1)) + [h_top]
    limbs = ad._limbs_on_trunk(rng, pts, pos, radius, zs, [rng.uniform(0.6, 1.4) for _ in range(n_limbs)], r0, top)
    _, ends = ad._grow_skeleton(wood, rng, clusters, shell, limbs, twig_r=0.03, elev=p["elev"], reach=p["reach"],
                                wobble=p.get("wobble", 0.12))
    if p["form"] == "umbrella":
        ad._seat_clusters(clusters, ends, lift=0.45)
    tones = p["tones"]
    k = rng.randrange(len(tones))
    spec = {"tones": tones[k:] + tones[:k], "per_cluster": p["per"], "cluster_r": p["cr"], "cluster_h": p["ch"],
            "card": p["card"], "droop": p.get("droop", 1), "droop_kind": p["droop_kind"], "twig_leaves": 0.5,
            "pick": p["pick"], "colour": p.get("colour", ad._green)}
    cards = _cards()
    ad._dress_clusters(cards, rng, shell, clusters, ends, spec)
    if p.get("fringe"):
        centre = Vector((shell.cc.x, shell.cc.y, 0))
        ad._fringe(cards, rng, clusters, centre, spec, z_min=h * 0.55, per=p["fringe"], kind=p.get("fringe_kind"))
    cards.clear_below(h_top * 0.9)
    wood.emit(kit, f"{name}_bark")
    mat = ad._card_material(kit, p["mat"]) if p["mat"] != DIST_MAT else _district_material(kit)
    cards.emit(kit, f"{name}_leaf", mat, p.get("budget", TREE_TRIS) - wood.tris())


def _one(kind):
    return lambda _rng, _u, _is_low, _h: kind


def _mix(a, b, share_b):
    return lambda rng, _u, _is_low, _h: b if rng.random() < share_b else a


def _rain_pick_d(rng, u, is_low, _h):
    if is_low or u > 0.8:
        return "rain_c" if rng.random() < 0.5 else "rain_a"
    return "rain_a" if rng.random() < 0.7 else "rain_c"


def _gul_pick_d(rng, u, is_low, h):
    return _ad()._gul_pick(rng, u, is_low, h)  # flowers in scattered clumps, as on the avenue


def _gul_colour_d(kind, step, cols):
    return lin(_ad().GUL_FLOWER_TONES[step]) if kind == "gul_flower" else cols[step]


RAIN_BARK_D = ("#7A6D60", "#6E6257", "#85776A")
GREY_BARK_D = ("#8C867D", "#7F7970", "#948D82")
DARK_BARK_D = ("#5E5046", "#66584C", "#574A40")

PARAMS = {
    # rain tree, district size: short bole, low wide umbrella, lacy bipinnate sprays
    "rain": dict(form="umbrella", bark=RAIN_BARK_D, bole=(2.2, 3.2), girth=(0.45, 0.8), R=(5.8, 7.2), drop=(0.34, 0.42),
                 rim_droop=1.0, n=(30, 36), depth=1.3, low=(1.6, 2.6), limbs=(2, 3, 3, 4), elev=(0.35, 0.7),
                 reach=(0.45, 0.7), per=12, cr=1.2, ch=1.1, card=1.9, droop=2, droop_kind="rain_b", pick=_rain_pick_d,
                 tones=RAIN_TONES_D, mat="avenue_rain_leaf", wash=0.3, fringe=2, fringe_kind="rain_c"),
    # neem: straight bole, rounded-oval crown of drooping fine pinnate leaves
    "neem": dict(form="dome", bark=DARK_BARK_D, bole=(2.8, 3.6), girth=(0.35, 0.6), R=(3.7, 4.4), rz=(3.0, 3.6),
                 n=(30, 36), spacing=1.25, holes=0.08, lower=-0.45, limbs=(3, 4), elev=(0.85, 1.15), reach=(0.35, 0.5),
                 per=12, cr=1.05, ch=1.1, card=1.75, droop=1, droop_kind="neem_b", pick=_one("neem_a"),
                 tones=NEEM_TONES, mat=DIST_MAT, wash=0.25, fringe=2, fringe_kind="neem_a"),
    # mango: low forking dark trunk, dense dark dome almost to the ground
    "mango": dict(form="dome", bark=DARK_BARK_D, bole=(1.6, 2.3), girth=(0.45, 0.7), R=(4.3, 5.0), rz=(3.4, 4.0),
                  n=(34, 40), spacing=1.2, holes=0.0, lower=-0.6, limbs=(3, 4, 5), fork=0.6, elev=(0.6, 0.95),
                  reach=(0.4, 0.55), per=11, cr=1.05, ch=1.0, card=1.6, droop=0, droop_kind="mango_a",
                  pick=_mix("mango_a", "mango_b", 0.25), tones=MANGO_TONES, mat=DIST_MAT),
    # honge / pongamia: short trunk, dense glossy spreading dome with drooping outer shoots
    "honge": dict(form="dome", bark=GREY_BARK_D, bole=(2.0, 2.8), girth=(0.35, 0.55), R=(4.4, 5.2), rz=(2.9, 3.4),
                  n=(32, 38), spacing=1.25, holes=0.04, lower=-0.5, limbs=(3, 4), fork=0.7, elev=(0.55, 0.9),
                  reach=(0.45, 0.6), per=11, cr=1.05, ch=1.0, card=1.65, droop=1, droop_kind="honge_b",
                  pick=_one("honge_a"), tones=HONGE_TONES, mat=DIST_MAT, fringe=1, fringe_kind="honge_a"),
    # gulmohar: flat umbrella, flame clusters on top of feathery green
    "gulmohar": dict(form="umbrella", bark=GREY_BARK_D, bole=(1.8, 2.6), girth=(0.35, 0.55), R=(5.2, 6.4),
                     drop=(0.2, 0.28), rim_droop=0.7, n=(26, 30), holes=0.42, depth=0.9, low=(1.2, 2.0), limbs=(3, 4, 5),
                     elev=(0.4, 0.75), reach=(0.55, 0.75), per=12, cr=1.1, ch=0.8, card=1.8, droop=1,
                     droop_kind="gul_leaf", pick=_gul_pick_d, colour=_gul_colour_d,
                     tones=(("#B4C274", "#7F9756", "#5A6E4B"),), mat="avenue_gulmohar_leaf", fringe=2,
                     fringe_kind="gul_leaf"),
}


def _species(name):
    def build_one(kit, variant=0):
        _grow(kit, f"tree_{name}_{variant}", 7919 * (variant + 1) + sum(map(ord, name)), PARAMS[name])
    return build_one


def tabebuia(kit, variant=0):
    """Pink trumpet tree: the avenue builder at district size (<= 2.8k tris)."""
    _ad().tabebuia_pink(kit, height=REF_H * 0.95, seed=10 + variant)


def coconut(kit, variant=0):
    _ad().palm(kit, seed=2 + 3 * (variant + 3), height=REF_H)


def areca(kit, variant=0):
    """Areca (supari) palms grow in yard clumps: two stems of different heights."""
    ad = _ad()
    ad.palm(kit, seed=1 + 3 * (variant + 3), height=REF_H)
    with kit.at(1.1, 0.5, 40, 0, 1.0):
        ad.palm(kit, seed=1 + 3 * (variant + 6), height=REF_H * 0.78)


def _bush(kit, name, seed, tones, kind, rx, rz, n, per, card, budget, stems=3):
    """Multi-stem bush: thin stems, a mound of leaf cards (bougainvillea, hedge shrubs)."""
    ad = _ad()
    rng = random.Random(seed)
    wood = ad._Wood(rng.choice(DARK_BARK_D), seed=seed, lichen_amt=0.1)
    for _ in range(stems):
        a = rng.uniform(0, math.tau)
        tip = (math.cos(a) * rx * 0.5, math.sin(a) * rx * 0.5, rz * 1.1)
        wood.tube([(0, 0, -0.1), (tip[0] * 0.3, tip[1] * 0.3, rz * 0.5), tip], [0.12 * REF_H / 10, 0.08, 0.04], 4)
    cz = rz
    cards = _cards()
    cols_all = [[lin(t) for t in tone] for tone in tones]
    for i in range(n):
        a = rng.uniform(0, math.tau)
        el = math.asin(rng.uniform(-0.35, 1.0))
        dep = rng.uniform(0.05, 0.3)
        p = Vector((math.cos(a) * math.cos(el) * rx * (1 - dep), math.sin(a) * math.cos(el) * rx * (1 - dep),
                    cz + math.sin(el) * rz * (1 - dep)))
        out = Vector((p.x, p.y, (p.z - cz) * rx / rz)).normalized()
        cols = cols_all[i % len(cols_all)]
        for j in range(per):
            c = p + Vector((rng.gauss(0, 0.25), rng.gauss(0, 0.25), rng.gauss(0, 0.2))) * rx
            nrm = (out + Vector((0, 0, 0.5)) + Vector((rng.gauss(0, 0.5), rng.gauss(0, 0.5), 0))).normalized()
            step = 0 if out.z > 0.4 else (1 if out.z > -0.2 else 2)
            cards.flat(c, nrm, rng.uniform(0, math.tau), card * rng.uniform(0.8, 1.2), kind, cols[step], prio=2.0 - j / per)
    wood.emit(kit, f"{name}_bark")
    cards.emit(kit, f"{name}_leaf", _district_material(kit), budget - wood.tris())


def bougain(kit, variant=0):
    """Bougainvillea: a sprawling magenta mound spilling sideways (placed 3-5 m tall)."""
    _bush(kit, f"tree_bougain_{variant}", 5100 + variant, BOUGAIN_TONES, "bougain_a", REF_H * 0.5, REF_H * 0.42,
          26, 7, REF_H * 0.3, 1400, stems=4)


def shrub(kit, variant=0):
    """Low garden / hedge bush (placed ~1-1.8 m tall; roof pots at 1.1 m)."""
    _bush(kit, f"tree_shrub_{variant}", 5200 + variant, BUSH_TONES[variant % 2:] + BUSH_TONES[:variant % 2], "bush_a",
          REF_H * 0.55, REF_H * 0.45, 16, 6, REF_H * 0.4, SHRUB_TRIS, stems=3)


SPECIES = {"rain": _species("rain"), "neem": _species("neem"), "mango": _species("mango"), "honge": _species("honge"),
           "gulmohar": _species("gulmohar"), "tabebuia": tabebuia, "coconut": coconut, "areca": areca,
           "bougain": bougain, "shrub": shrub}
VARIANTS = 3


def build(kit, species, variant=0):
    SPECIES[species](kit, variant)
