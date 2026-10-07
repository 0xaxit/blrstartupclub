"""Studio-Ghibli look for the district: painted textures, pastel palette, stylised materials.

    from props import ghibli
    ghibli.materials(kit, work)   # BEFORE kit.build_base_materials(): same-name materials win

Materials are idempotent by name in kit, so registering a stylised "concrete",
"asphalt", "grass", ... first replaces the photographic Poly Haven sets for
everything built afterwards (district, parks, temples, street life) without
touching the modules. Landmark brand materials (prefixed names) are untouched.

Every material here exports cleanly to glTF: a base colour (optionally a
low-contrast painted texture multiplied by a tint -> baseColorTexture +
baseColorFactor), roughness 0.8-1, metallic 0, no normal maps.
"""

import math
from pathlib import Path

import bpy
import numpy as np

TEX = 512  # px, every generated texture tiles


# --------------------------------------------------------------- noise ---
def value_noise(size, cell, seed):
    """Tileable smooth value noise in [0, 1]."""
    n = max(1, size // cell)
    g = np.random.default_rng(seed).random((n, n))
    g = np.pad(g, ((0, 1), (0, 1)), mode="wrap")
    t = np.linspace(0, n, size, endpoint=False)
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    a = g[i][:, i] * (1 - f[None, :]) + g[i][:, i + 1] * f[None, :]
    b = g[i + 1][:, i] * (1 - f[None, :]) + g[i + 1][:, i + 1] * f[None, :]
    return a * (1 - f[:, None]) + b * f[:, None]


def strokes(img, rng, count, length, width, delta, angle=0.0, spread=0.5):
    """Stamp soft elongated brush dabs (wrapping) onto a 2-D or 3-D float array in place.

    `delta` is a scalar (value shift) or an RGB offset; each dab gets a random sign/scale.
    """
    size_y, size_x = img.shape[:2]
    for _ in range(count):
        cx, cy = rng.random() * size_x, rng.random() * size_y
        ln = rng.uniform(*length)
        wd = rng.uniform(*width)
        a = angle + rng.uniform(-spread, spread)
        reach = int(ln) + 2
        xs = np.arange(int(cx) - reach, int(cx) + reach)
        ys = np.arange(int(cy) - reach, int(cy) + reach)
        dx = xs[None, :] - cx
        dy = ys[:, None] - cy
        u = dx * math.cos(a) + dy * math.sin(a)
        v = -dx * math.sin(a) + dy * math.cos(a)
        d = (u / ln) ** 2 + (v / wd) ** 2
        w = np.clip(1 - d, 0, 1) ** 2
        amt = rng.uniform(-1, 1) if np.ndim(delta) == 0 else rng.uniform(0.3, 1.0)
        idx = np.ix_(ys % size_y, xs % size_x)
        if img.ndim == 3:
            img[idx] += w[..., None] * np.asarray(delta, dtype=np.float32) * amt
        else:
            img[idx] += w * delta * amt


def hex_rgb(hex_str):
    """sRGB-encoded floats (what byte images store)."""
    h = hex_str.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)


def save_image(name, arr, work):
    """Byte PNG image from an HxWx3 (or HxW) sRGB array; reused if already made."""
    if name in bpy.data.images:
        return bpy.data.images[name]
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, axis=2)
    h, w, _ = arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(arr, 0, 1)
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.pixels.foreach_set(rgba[::-1].ravel())  # numpy row 0 = top of the picture
    img.filepath_raw = str(Path(work) / f"{name}.png")
    img.file_format = "PNG"
    img.save()
    return img


# ------------------------------------------------------------ textures ---
def paint_grain(work):
    """Near-white, low-contrast painted plaster: broad wash + soft brush strokes + paper grain."""
    rng = np.random.default_rng(7)
    img = 0.955 + 0.03 * (value_noise(TEX, 128, 1) - 0.5) + 0.02 * (value_noise(TEX, 32, 2) - 0.5)
    img = img.astype(np.float32)
    strokes(img, rng, 520, (18, 46), (4, 9), 0.022, angle=0.15, spread=0.35)
    img += 0.012 * (value_noise(TEX, 4, 3) - 0.5)
    return save_image("ghibli_paint", np.clip(img, 0, 1), work)


def ground_grain(work):
    """Paving / asphalt wash: blotchy watercolour patches, no joints or grime."""
    rng = np.random.default_rng(17)
    img = 0.95 + 0.05 * (value_noise(TEX, 96, 11) - 0.5) + 0.03 * (value_noise(TEX, 24, 12) - 0.5)
    img = img.astype(np.float32)
    strokes(img, rng, 380, (14, 40), (6, 14), 0.02, angle=0.0, spread=math.pi)
    img += 0.015 * (value_noise(TEX, 3, 13) - 0.5)
    return save_image("ghibli_ground", np.clip(img, 0, 1), work)


def slab_grain(work, slabs=4):
    """Pale stone flags for footpaths: large soft slabs with faint joints (512 px = 2-3 m)."""
    rng = np.random.default_rng(23)
    img = np.full((TEX, TEX), 0.95, dtype=np.float32)
    step = TEX // slabs
    for i in range(slabs):
        for j in range(slabs):
            off = step // 2 if i % 2 else 0
            xs = (np.arange(j * step, (j + 1) * step) + off) % TEX
            img[np.ix_(np.arange(i * step, (i + 1) * step), xs)] *= rng.uniform(0.965, 1.02)
    for k in range(slabs):
        img[k * step:k * step + 3, :] *= 0.9
    for i in range(slabs):
        off = step // 2 if i % 2 else 0
        for j in range(slabs):
            x = (j * step + off) % TEX
            img[i * step:(i + 1) * step, x:x + 3] *= 0.9
    img += 0.03 * (value_noise(TEX, 64, 24) - 0.5)
    strokes(img, rng, 200, (12, 30), (5, 10), 0.015, spread=math.pi)
    return save_image("ghibli_slab", np.clip(img, 0, 1), work)


def grass_texture(work):
    """Fresh painted lawn in colour: vivid mid green with sunny and shady dabs."""
    rng = np.random.default_rng(31)
    base = hex_rgb("#7DBD55")
    img = np.broadcast_to(base, (TEX, TEX, 3)).astype(np.float32).copy()
    wash = value_noise(TEX, 128, 32)[..., None]
    img += (wash - 0.5) * (hex_rgb("#B4DA6A") - hex_rgb("#5FA548")) * 0.55
    strokes(img, rng, 420, (10, 26), (3, 7), hex_rgb("#AED46E") - base, angle=1.2, spread=0.5)
    strokes(img, rng, 380, (10, 26), (3, 7), hex_rgb("#528F45") - base, angle=1.2, spread=0.5)
    img += (value_noise(TEX, 4, 33)[..., None] - 0.5) * 0.03
    return save_image("ghibli_grass", np.clip(img, 0, 1), work)


def tile_texture(work):
    """Mangalore tile roof, painterly: warm rows with a soft lap shadow, near-white so tints show."""
    rng = np.random.default_rng(41)
    img = np.zeros((TEX, TEX), dtype=np.float32)
    rows, cols = 10, 8
    rh, cw = TEX // rows, TEX // cols
    for i in range(rows):
        for j in range(cols):
            x0 = j * cw + (cw // 2 if i % 2 else 0)
            v = rng.uniform(0.92, 1.0)
            for x in range(x0, x0 + cw):
                u = (x - x0) / cw
                img[i * rh:(i + 1) * rh, x % TEX] = v * (0.9 + 0.1 * math.sin(u * math.pi))
        img[(i + 1) * rh - 5:(i + 1) * rh, :] *= 0.8
    img += 0.03 * (value_noise(TEX, 64, 42) - 0.5)
    return save_image("ghibli_tiles", np.clip(img, 0, 1), work)


# ----------------------------------------------------------- materials ---
def paint(kit, name, color, image=None, tile=3.0, rough=0.9, bevel=False):
    """Stylised material: `color` alone, or `image` (grey painted texture) x `color`.

    glTF: baseColorTexture (optional) + baseColorFactor, roughness, metallic 0.
    """
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    if image is None:
        bsdf.inputs["Base Color"].default_value = kit.srgb(color)
    else:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        if color:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            nt.links.new(tex.outputs["Color"], mix.inputs["A"])
            mix.inputs["B"].default_value = kit.srgb(color)
            nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        else:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    kit.MATS[name] = mat
    kit.TILE[name] = tile
    if bevel:
        kit.BEVEL.add(name)
    return mat


TEXTURES = {}

# walls (district PALETTE handles houses); these replace kit's Poly Haven plasters
PLASTERS = {
    "ochre_plaster": "#E6B866", "white_plaster": "#F8F1E4", "cream_plaster": "#F4E3C0",
    "pink_plaster": "#F2C6C2", "temple_plaster": "#F6EEE0", "temple_plinth": "#E6DCCB",
    "temple_cornice": "#9ED3CC", "temple_wallstone": "#F4ECDD",
}
GROUNDS = {  # name: (colour, texture key, tile m)
    "concrete": ("#E4DDD0", "paint", 3.0),
    "viaduct": ("#E9E3D8", "paint", 4.0),
    "asphalt": ("#ADA296", "ground", 6.0),
    "street_road": ("#ADA296", "ground", 6.0),
    "street_pit_asphalt": ("#8E857D", "ground", 3.0),
    "pavers": ("#E3D8C6", "slab", 2.5),
    "temple_granite": ("#E6DDCC", "slab", 1.5),
    "deck": ("#D9A878", "paint", 2.5),
    "street_plank": ("#C98E5E", "paint", 1.5),
    "street_tin": ("#B9CDC8", "paint", 1.2),
    "street_mud": ("#B39473", "ground", 1.2),
    "mud": ("#B79A70", "ground", 4.0),
    "dirt_path": ("#D9C29A", "ground", 3.0),
    "roof_tiles": ("#D9734E", "tiles", 2.5),
}
FLATS = {  # name: (colour, roughness, bevel)
    "glass": ("#436E80", 0.35, False),
    "window_glass": ("#5B8DA2", 0.4, False),
    "black_metal": ("#3D3836", 0.7, False),
    "steel": ("#CBD1D2", 0.6, False),
    "aluminium": ("#C3C8C8", 0.6, False),
    "ac_grey": ("#ECE9E2", 0.8, True),
    "tank_grey": ("#9FB0AA", 0.8, True),
    "sintex_yellow": ("#FFD136", 0.75, True),
    "solar": ("#43679F", 0.6, False),
    "marking": ("#F6EDD3", 0.9, False),
    "kerb": ("#DCD2C0", 0.9, True),
    "rubber": ("#3E3836", 0.95, False),
    "bark": ("#7A5642", 0.95, False),
    "soil": ("#7E5E42", 0.95, False),
    "earth": ("#A07C58", 0.95, False),
    "sand": ("#EEDDB3", 0.95, False),
}


def materials(kit, work):
    """Register the stylised base set (call before kit.build_base_materials())."""
    Path(work).mkdir(parents=True, exist_ok=True)
    TEXTURES.update(paint=paint_grain(work), ground=ground_grain(work), slab=slab_grain(work),
                    grass=grass_texture(work), tiles=tile_texture(work))
    for name, col in PLASTERS.items():
        paint(kit, name, col, TEXTURES["paint"], tile=3.0, bevel=not name.startswith("temple"))
    for name, (col, key, tile) in GROUNDS.items():
        paint(kit, name, col, TEXTURES[key], tile=tile)
    for name, (col, rough, bevel) in FLATS.items():
        paint(kit, name, col, rough=rough, bevel=bevel)
    # lawns: one colour texture, darker variants by tint
    paint(kit, "grass", "#F2F7EA", TEXTURES["grass"], tile=4.0)
    paint(kit, "lawn_bright", None, TEXTURES["grass"], tile=4.0)
    paint(kit, "garden", "#E4EEDA", TEXTURES["grass"], tile=4.0)
    paint(kit, "lawn", None, TEXTURES["grass"], tile=4.0)
    paint(kit, "hyacinth", "#9FC98A", TEXTURES["grass"], tile=2.5)
