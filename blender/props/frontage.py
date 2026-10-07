"""100 Feet Road commercial frontage: the street wall of shops between the hero offices.

    from props import frontage
    info = frontage.build_frontage(kit, w=13, d=20, floors=4, style=None, seed=7)

One plot's building, authored in local metres: origin at plot centre, street front
toward −y, ground at z = 0. Styles (picked from `seed` when `style` is None):

- ``glass_box``           3–4 storey curtain wall, black mullions, ACP bands, big backlit fascia
- ``acp_showroom``        G+2, double-height glass shopfront, ACP panel grid, vertical pylon sign
- ``converted_bungalow``  1970s white/cream bungalow turned café: garden, compound wall, gate, sit-out
- ``mixed_commercial``    G+3 shops below, offices/balconies above, split ACs, hoardings
- ``rooftop_billboard``   one of the above with a steel lattice billboard on the roof

Shared details from the references: raised ground floor on 3–5 granite steps with
brushed-steel handrails, rolling shutters, lit interior cards behind shop glass,
awnings, split-AC outdoor units, cable clutter at first-floor level.

Signs: every shop has a bilingual (Kannada above/before English) backlit fascia.
All sign faces, pylon panels, interiors, billboards and flex posters come from two
2048² atlases rendered by signs/frontage/atlas.mjs (HTML in headless Chrome) from
the fictional shop list in signs/frontage/shops.json; atlas-mapped quads are
gathered per building into one mesh per atlas material.

`build(kit, variant="showcase")` lays out a 120 m street wall of ten frontages.
"""

import json
import math
import random
from collections import deque
from pathlib import Path

from mathutils import Matrix, Vector

FOOTPRINT = (120.0, 20.0)
STYLES = ("glass_box", "acp_showroom", "converted_bungalow", "mixed_commercial", "rooftop_billboard")
STYLE_WEIGHTS = (0.27, 0.23, 0.05, 0.25, 0.2)  # bungalows are rare now: 100 Feet Road is a continuous street wall

SIGN_DIR = Path(__file__).resolve().parents[1] / "signs" / "frontage"
_DATA = json.loads((SIGN_DIR / "shops.json").read_text())
SHOPS = _DATA["shops"]
PYLON_SHOPS = _DATA["pylon"]
INTERIOR_KINDS = _DATA["interiors"]
RETAIL = [i for i, s in enumerate(SHOPS) if s["cat"] != "office"]
OFFICES = [i for i, s in enumerate(SHOPS) if s["cat"] == "office"]
CAFES = [i for i, s in enumerate(SHOPS) if s["cat"] in ("cafe", "bakery")]

ATLAS = 2048
SIGN_ASPECT = 682 / 136
PYLON_ASPECT = 256 / 138
INTERIOR_M = (6.0, 3.0)  # an interior card shows a 6 m x 3 m slice of shop
SHUTTER_M = (3.0, 1.5)

# 100 Feet Road palette, ~30% below the old pastels: dusty off-whites, chalky buff, greyed pink and sage
# (ref_09 / ref_26 walls read grey-beige under the haze, never candy).
PLASTERS = ("#DCD6CA", "#D6CBB4", "#CDB9B2", "#C2C8BE", "#BDC4C6", "#D2C9A2", "#CDBDA8", "#CBC7C6")
ACP_BRAND = {"red": "#A63A3A", "teal": "#3E6B67", "navy": "#2B3A50", "mustard": "#BE9A3E",
             "gold": "#A09580", "white": "#D9DAD6", "silver": "#AEB2B4"}
OLD_PLASTERS = ("#BDB6A6", "#B7A098", "#A3AA95", "#9EA7AB", "#B5A886", "#AFAAA2")
AWNINGS = (("#A24A38", "#DCD2C0"), ("#3C6457", "#DCD2C0"), ("#3C4E6A", "#D8D5CC"), ("#B8913A", "#E4E0D6"))
# ref_09: heavy dark / charcoal-grey ACP is the commonest showroom skin, then silver
ACP_WEIGHTS = {"red": 0.1, "teal": 0.05, "navy": 0.08, "white": 0.09, "gold": 0.08, "silver": 0.3, "dark": 0.3}

TANK_Z = 1.2
STEP_RISE = 0.16
TREAD = 0.32


# ============================================================== atlas UVs ===
def _px_rect(x, y, w, h, pad):
    """(u0, v0, u1, v1) of a pixel rect (top-left origin) in a 2048² atlas."""
    return ((x + pad) / ATLAS, 1 - (y + h - pad) / ATLAS, (x + w - pad) / ATLAS, 1 - (y + pad) / ATLAS)


def fascia_uv(i):
    return _px_rect((i % 3) * 682, (i // 3) * 136, 682, 136, 4)


def pylon_uv(i):
    return _px_rect((i % 8) * 256, 1632 + (i // 8) * 138, 256, 138, 5)


def interior_uv(kind):
    k = INTERIOR_KINDS.index(kind)
    return _px_rect((k % 4) * 512, (k // 4) * 256, 512, 256, 2)


def billboard_uv(j):
    return _px_rect((j % 2) * 1024, 512 + (j // 2) * 384, 1024, 384, 2)


def poster_uv(p):
    return _px_rect(p * 512, 1280, 512, 768, 2)


def _sub(rect, a0, a1, b0, b1):
    """Sub-rectangle of a UV rect by fractions (a along u, b along v)."""
    u0, v0, u1, v1 = rect
    return (u0 + (u1 - u0) * a0, v0 + (v1 - v0) * b0, u0 + (u1 - u0) * a1, v0 + (v1 - v0) * b1)


INTERIOR_OF = {"cafe": "cafe", "bakery": "bakery", "boutique": "boutique", "electronics": "electronics",
               "optics": "optics", "pub": "pub", "office": "office"}

# second interior atlas (signs/frontage/fr_interiors.png, 4 x 8 cells of 512 x 256): rows 0-3 are the painted
# back walls of 16 shop kinds (shops.json "interiors2"), rows 4-7 the matching alpha foreground cards
# (counters, tables, racks, people) hung ~0.4 m in front for parallax.
INTERIORS2 = _DATA.get("interiors2", [])
HAS_INT2 = bool(INTERIORS2) and (SIGN_DIR / "fr_interiors.png").exists()
UPSTAIRS = ("salon", "office", "books", "pharmacy", "boutique", "office")


def _kind(shop):
    """Interior kind for a shop: its painted "int" card when the second atlas exists, else the category card."""
    s = SHOPS[shop]
    if HAS_INT2 and s.get("int") in INTERIORS2:
        return s["int"]
    return INTERIOR_OF[s["cat"]]


def interior2_uv(kind, fg=False):
    k = INTERIORS2.index(kind) + (16 if fg else 0)
    return _px_rect((k % 4) * 512, (k // 4) * 256, 512, 256, 2)


# ============================================================== materials ===
def _textures():
    import bpy  # noqa: PLC0415

    from props import ghibli  # noqa: PLC0415 (needs bpy/numpy, only inside Blender)

    try:
        stale = "paint" not in ghibli.TEXTURES or ghibli.TEXTURES["paint"].name not in bpy.data.images
    except ReferenceError:  # kit.reset() freed the cached images
        stale = True
    if stale:
        work = Path.home() / "indiranagar" / "work" / "ghibli_tex"
        work.mkdir(parents=True, exist_ok=True)
        ghibli.TEXTURES.update(paint=ghibli.paint_grain(work), ground=ghibli.ground_grain(work),
                               slab=ghibli.slab_grain(work), grass=ghibli.grass_texture(work),
                               tiles=ghibli.tile_texture(work))
    return ghibli


def _atlas_material(kit, name, image, emission, rough=0.8, alpha=False):
    import bpy  # noqa: PLC0415

    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(SIGN_DIR / image), check_existing=True)
    tex.extension = "EXTEND"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    if emission:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


# grime atlas (generated, signs/frontage/fr_grime.png): four alpha cards, (u0, v0, u1, v1)
GR_STREAK = (0.0, 0.5, 0.5, 1.0)  # rain / algae streaks hanging from the top edge
GR_DUST = (0.5, 0.5, 1.0, 1.0)  # road dust and splash-back, strongest at the bottom
GR_DRIP = (0.0, 0.0, 0.5, 0.5)  # single AC / pipe drip trail from the top
GR_PATCH = (0.5, 0.0, 1.0, 0.5)  # damp blotch, faded patch


GRIME_GAIN = 1.45  # round 4: facades read too clean against the photos, so every grime card is stronger


def _grime_pixels(n=1024):
    """RGBA float array (row 0 = top) of the four grime cards."""
    import numpy as np  # noqa: PLC0415

    from props import ghibli  # noqa: PLC0415

    h = n // 2
    out = np.zeros((n, n, 4), dtype=np.float32)
    rng = np.random.default_rng(907)
    yy = (np.arange(h) + 0.5)[:, None] / h  # 0 top .. 1 bottom
    xx = np.arange(h)[None, :].astype(np.float32)

    def region(r0, c0, rgb, alpha):
        col = np.broadcast_to(ghibli.hex_rgb(rgb), (h, h, 3)) * (1 + 0.12 * (ghibli.value_noise(h, 32, int(r0 + c0) + 5)[..., None] - 0.5))
        out[r0:r0 + h, c0:c0 + h, :3] = col
        out[r0:r0 + h, c0:c0 + h, 3] = np.clip(alpha * GRIME_GAIN, 0, 0.95)

    # streaks: many soft vertical runs of different lengths from the top edge, plus a dirty top band
    a = np.zeros((h, h), dtype=np.float32)
    wob = ghibli.value_noise(h, 64, 11) - 0.5
    for _ in range(46):
        cx = rng.uniform(0, h)
        wd = rng.uniform(2.5, 16)
        ln = rng.uniform(0.25, 1.0)
        strength = rng.uniform(0.15, 0.5)
        col = np.exp(-(((xx - cx + wob * 20) % h - 0) ** 2) / (2 * wd * wd))
        col = np.maximum(col, np.exp(-(((xx - cx + wob * 20) - h) ** 2) / (2 * wd * wd)))
        prof = np.clip(1 - yy / ln, 0, 1) ** 1.4
        a = np.maximum(a, strength * col * prof)
    a += 0.28 * np.clip(1 - yy / 0.08, 0, 1)
    a *= 0.75 + 0.5 * ghibli.value_noise(h, 16, 12)
    region(0, 0, "#34332C", np.clip(a * 1.2, 0, 0.92))
    # dust: splash-back band at the bottom with a ragged top
    edge = 0.55 + 0.25 * (ghibli.value_noise(h, 64, 13)[0:1, :] - 0.5)
    d = np.clip((yy - edge) / (1 - edge + 1e-3), 0, 1) ** 1.3
    d = d * (0.6 + 0.6 * ghibli.value_noise(h, 12, 14)) + 0.15 * np.clip((yy - 0.3) / 0.7, 0, 1) * ghibli.value_noise(h, 40, 15)
    region(0, h, "#6E5842", d * 0.9)
    # drip: one trail from the top, blotch where it lands
    trail = np.exp(-((xx - h / 2 + 18 * (ghibli.value_noise(h, 128, 16) - 0.5)) ** 2) / (2 * 14.0 ** 2))
    t = trail * np.clip(1 - yy / 0.95, 0, 1) ** 0.8 * 0.55 + 0.35 * np.exp(-(((xx - h / 2) / 60) ** 2 + ((yy - 0.04) / 0.06) ** 2))
    region(h, 0, "#363A31", t * (0.8 + 0.4 * ghibli.value_noise(h, 16, 17)))
    # damp patch: mottled blotch fading to the edges
    rad = np.sqrt(((xx - h / 2) / (h / 2)) ** 2 + (yy - 0.5) ** 2 * 4)
    m = np.clip(1 - rad, 0, 1) * (0.4 + 0.8 * ghibli.value_noise(h, 48, 18)) * (0.6 + 0.6 * ghibli.value_noise(h, 10, 19))
    region(h, h, "#403C35", m * 0.85)
    return out


def _grime_image():
    import os  # noqa: PLC0415

    import bpy  # noqa: PLC0415

    path = SIGN_DIR / "fr_grime.png"
    if os.environ.get("FRONTAGE_GRIME_REGEN") == "1" or not path.exists():
        arr = _grime_pixels()
        n = arr.shape[0]
        img = bpy.data.images.new("fr_grime_gen", n, n, alpha=True)
        img.pixels.foreach_set(arr[::-1].ravel())
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
        os.environ["FRONTAGE_GRIME_REGEN"] = "0"
    return "fr_grime.png"


def _weather_signs(rgba):
    """Weather the clean sign atlas (float RGBA, row 0 = top) into the flex / ACP boards the road actually
    has: sun-faded and greyed (~18% less chroma, lifted blacks), road dust settling on each board's top
    edge and splashed up its bottom, vertical flex-sheet seams, soft sag wrinkles and fine speckle."""
    import numpy as np  # noqa: PLC0415

    from props import ghibli  # noqa: PLC0415

    n = rgba.shape[0]
    rgb = rgba[..., :3]
    lum = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])[..., None]
    rgb = lum + (rgb - lum) * 0.7  # sun-faded print
    rgb = 0.035 + rgb * 0.93  # blacks never quite black on a dusty board
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    # cell-local coordinates: fascia cells 682 x 136 above y 1632, pylon cells 256 x 138 below
    fas = ys < 1632
    cw = np.where(fas, 682.0, 256.0)
    ch = np.where(fas, 136.0, 138.0)
    cy0 = np.where(fas, 0.0, 1632.0)
    u = (xs % cw) / cw
    v = ((ys - cy0) % ch) / ch  # 0 top .. 1 bottom of the board
    cell = np.floor(xs / cw) * 31 + np.floor((ys - cy0) / ch) * 7
    rnd = np.sin(cell * 12.9898) * 43758.5453 % 1.0  # per-board variation
    big = ghibli.value_noise(n, 48, 71)
    fine = ghibli.value_noise(n, 3, 72)
    top = np.clip(1 - v / 0.25, 0, 1) ** 1.5 * (0.35 + 0.65 * big) * (0.5 + 0.5 * rnd)
    bot = np.clip((v - 0.72) / 0.28, 0, 1) ** 1.8 * (0.3 + 0.7 * big) * 0.7
    # rain run-off: thin vertical streaks from the top edge, different lengths per column
    cols = ghibli.value_noise(n, 5, 73)[0:1, :] * ghibli.value_noise(n, 23, 74)[0:1, :]
    ln = 0.35 + 0.6 * ghibli.value_noise(n, 11, 75)[0:1, :]
    runs = np.clip(cols * 2.2 - 0.45, 0, 1) * np.clip(1 - v / ln, 0, 1) ** 1.2
    dust = np.clip(0.55 * top + 0.35 * bot + 0.3 * runs + 0.08 * big * rnd + 0.08 * (fine - 0.5), 0, 0.72)[..., None]
    rgb = rgb * (1 - dust) + np.array((0.47, 0.43, 0.37), dtype=np.float32) * dust
    # flex seams (a faint darker line every ~1.2 m of board), broad sag shading, creases by the top / bottom rails
    seams = 2 + np.floor(rnd * 2)
    su = (u * seams) % 1.0
    seam = np.exp(-((np.minimum(su, 1 - su)) * cw / seams / 1.6) ** 2) * 0.12 * fas
    sag = (big - 0.5) * 0.12 * fas
    wob = (ghibli.value_noise(n, 40, 76) - 0.5) * 0.03
    crease = (np.exp(-(((v - 0.1 - wob) * ch) / 1.4) ** 2) + np.exp(-(((v - 0.9 + wob) * ch) / 1.4) ** 2)) * 0.1 * fas
    shade = 1 - seam - crease + sag
    rgb = rgb * shade[..., None]
    # edge rust / grime frame round every board
    edge = np.clip(1 - np.minimum(np.minimum(u, 1 - u) * cw, np.minimum(v, 1 - v) * ch) / 7.0, 0, 1) * 0.35
    rgb = rgb * (1 - edge[..., None])
    out = rgba.copy()
    out[..., :3] = np.clip(rgb, 0, 1)
    return out


def _signs_image():
    """fr_signs_w.png: the weathered copy of the atlas.mjs sign atlas (regenerated when the source is newer)."""
    import os  # noqa: PLC0415

    import bpy  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    src, dst = SIGN_DIR / "fr_signs.png", SIGN_DIR / "fr_signs_w.png"
    if not src.exists():
        return "fr_signs.png"
    if os.environ.get("FRONTAGE_SIGNS_REGEN") == "1" or not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
        img = bpy.data.images.load(str(src), check_existing=False)
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        bpy.data.images.remove(img)
        arr = arr.reshape(h, w, 4)[::-1]
        out = _weather_signs(arr)
        gen = bpy.data.images.new("fr_signs_w_gen", w, h, alpha=True)
        gen.pixels.foreach_set(np.ascontiguousarray(out[::-1]).ravel())
        gen.filepath_raw = str(dst)
        gen.file_format = "PNG"
        gen.save()
        bpy.data.images.remove(gen)
        os.environ["FRONTAGE_SIGNS_REGEN"] = "0"
    return dst.name


def _grime_material(kit):
    mat = _atlas_material(kit, "fr_atlas_grime", _grime_image(), emission=0.0, rough=0.95, alpha=True)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    return mat


def _clip_material(kit, name, image, emission):
    """Atlas material with alpha-clipped cut-outs (glTF alphaMode MASK: alpha > 0.5 via a Greater Than node)."""
    mat = _atlas_material(kit, name, image, emission=emission, rough=0.85)
    nt = mat.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    bsdf = nt.nodes["Principled BSDF"]
    if not bsdf.inputs["Alpha"].is_linked:
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.5
        nt.links.new(tex.outputs["Alpha"], gt.inputs[0])
        nt.links.new(gt.outputs[0], bsdf.inputs["Alpha"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    return mat


def _glass_overlay(kit):
    name = "fr_shopglass"
    if name in kit.MATS:
        return kit.MATS[name]
    mat = kit.flat(name, "#B8CCD6", rough=0.05, coat=1.0, alpha=0.2)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Specular IOR Level"].default_value = 0.8
    return mat


def materials(kit):
    """fr_* materials (idempotent): painted Ghibli plasters, ACP, glass, granite, atlases."""
    if "fr_mullion" in kit.MATS:
        return
    g = _textures()
    tex = g.TEXTURES
    for i, col in enumerate(PLASTERS):
        g.paint(kit, f"fr_plaster{i}", col, tex["paint"], tile=3.0, rough=0.9)
    g.paint(kit, "fr_trim", "#E2DED4", tex["paint"], tile=3.0, rough=0.85)
    g.paint(kit, "fr_band", "#D2CBBE", tex["paint"], tile=3.0, rough=0.85)
    g.paint(kit, "fr_acp_dark", "#2E3034", rough=0.72)
    g.paint(kit, "fr_acp_grey", "#8E949A", rough=0.75)
    for name, col in ACP_BRAND.items():
        g.paint(kit, f"fr_acp_{name}", col, rough=0.72)
    g.paint(kit, "fr_acp_joint", "#1B1C1E", rough=0.9)
    g.paint(kit, "fr_mullion", "#1E2022", rough=0.7)
    g.paint(kit, "fr_granite", "#B3ABA2", tex["slab"], tile=1.2, rough=0.75)
    g.paint(kit, "fr_granite_dark", "#5F5955", tex["slab"], tile=1.2, rough=0.75)
    g.paint(kit, "fr_forecourt", "#B9B0A2", tex["slab"], tile=2.4, rough=0.9)
    g.paint(kit, "fr_red_oxide", "#B0503C", tex["ground"], tile=2.0, rough=0.8)
    g.paint(kit, "fr_lawn", "#E8F2DC", tex["grass"], tile=4.0, rough=0.95)
    g.paint(kit, "fr_roof_tiles", "#D9734E", tex["tiles"], tile=2.2, rough=0.9)
    g.paint(kit, "fr_roof_ridge", "#A9523A", rough=0.9)
    g.paint(kit, "fr_roof_slab", "#DCD3C4", tex["paint"], tile=5.0, rough=0.95)
    g.paint(kit, "fr_wood", "#7A4A2C", rough=0.8)
    g.paint(kit, "fr_teak", "#9A6238", rough=0.8)
    g.paint(kit, "fr_ms_black", "#26282A", rough=0.75)
    g.paint(kit, "fr_ac", "#EEEBE4", rough=0.8)
    g.paint(kit, "fr_ac_fan", "#3A3C3E", rough=0.9)
    g.paint(kit, "fr_cable", "#1C1C1C", rough=0.9)
    g.paint(kit, "fr_tank", "#2C2D2F", rough=0.8)
    g.paint(kit, "fr_bush", "#5E9A45", rough=0.95)
    g.paint(kit, "fr_bush_dark", "#3F7A3A", rough=0.95)
    g.paint(kit, "fr_bougainvillea", "#D2398A", rough=0.95)
    g.paint(kit, "fr_soil", "#7E5E42", rough=0.95)
    g.paint(kit, "fr_shop_floor", "#EDE6DA", rough=0.7)
    g.paint(kit, "fr_soffit", "#E6E1D8", rough=0.9)
    g.paint(kit, "fr_steel_grey", "#6D7378", rough=0.7)
    g.paint(kit, "fr_win_dark", "#3E5260", rough=0.35)
    for i, (a, b) in enumerate(AWNINGS):
        g.paint(kit, f"fr_awn{i}a", a, rough=0.9)
        g.paint(kit, f"fr_awn{i}b", b, rough=0.9)
    kit.flat("fr_glass", "#7C9DB2", rough=0.06, metal=0.4, coat=1.0)
    kit.flat("fr_glass_teal", "#5F928E", rough=0.12, metal=0.25, coat=1.0)
    kit.flat("fr_glass_bronze", "#7E7466", rough=0.12, metal=0.25, coat=1.0)
    kit.flat("fr_steel", "#C8CDD0", rough=0.32, metal=1.0)
    kit.flat("fr_led_warm", "#FFF2DC", rough=0.8, emission=("#FFE3B8", 6.0))
    kit.flat("fr_led_cool", "#F2F6FF", rough=0.8, emission=("#E8F0FF", 8.0))
    kit.flat("fr_int_wall", "#F1E4CC", rough=0.9, emission=("#FFE6C0", 0.55))
    _glass_overlay(kit)
    # weathered flex / ACP faces: matte, a little less self-lit by day (the night rig scales them up)
    sg = _atlas_material(kit, "fr_atlas_signs", _signs_image(), emission=1.3, rough=0.86)
    sg.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.15
    _atlas_material(kit, "fr_atlas_interior", "fr_art.png", emission=0.9, rough=0.85)
    _atlas_material(kit, "fr_atlas_office", "fr_art.png", emission=0.3, rough=0.85)
    _atlas_material(kit, "fr_atlas_art", "fr_art.png", emission=0.25, rough=0.8)
    _atlas_material(kit, "fr_atlas_shutter", "fr_art.png", emission=0.0, rough=0.75)
    _grime_material(kit)
    if HAS_INT2:
        _atlas_material(kit, "fr_atlas_int2", "fr_interiors.png", emission=0.9, rough=0.85)
        _atlas_material(kit, "fr_atlas_int2off", "fr_interiors.png", emission=0.45, rough=0.85)
        _clip_material(kit, "fr_atlas_int2fg", "fr_interiors.png", emission=0.9)
    for i, col in enumerate(OLD_PLASTERS):  # weathered 1980s RCC paint: chalky, greyed, sun-faded
        g.paint(kit, f"fr_old{i}", col, tex["paint"], tile=3.0, rough=0.95)
    g.paint(kit, "fr_bush_dust", "#7A8551", rough=0.95)
    g.paint(kit, "fr_bush_olive", "#56693A", rough=0.95)
    g.paint(kit, "fr_snake_plant", "#4E6B3A", rough=0.9)


def _shop_mat(kit, shop):
    from props import ghibli  # noqa: PLC0415

    col = SHOPS[shop]["bg"]
    return ghibli.paint(kit, f"fr_sign_{col.lstrip('#').lower()}", col, rough=0.75).name


# ================================================================ cards ===
CARD_MATS = {"signs": "fr_atlas_signs", "interior": "fr_atlas_interior", "office": "fr_atlas_office",
             "int2": "fr_atlas_int2", "int2off": "fr_atlas_int2off", "int2fg": "fr_atlas_int2fg",
             "art": "fr_atlas_art", "shutter": "fr_atlas_shutter", "glass": "fr_shopglass", "grime": "fr_atlas_grime"}


class Cards:
    """UV-mapped quads gathered per atlas material, emitted as one mesh each."""

    def __init__(self, kit):
        self.k = kit
        self.parts = {}

    def quad(self, key, corners, rect):
        verts, faces, uvs = self.parts.setdefault(key, ([], [], []))
        n = len(verts)
        m = self.k.xf()
        verts.extend(m @ Vector(c) for c in corners)
        faces.append((n, n + 1, n + 2, n + 3))
        u0, v0, u1, v1 = rect
        uvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def front(self, key, x0, x1, z0, z1, y, rect=(0, 0, 1, 1)):
        """Upright quad facing −y."""
        self.quad(key, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], rect)

    def flush(self, kit, prefix):
        inv = kit.xf().inverted()
        for key, (verts, faces, uvs) in self.parts.items():
            verts = [tuple(inv @ v) for v in verts]
            kit.mesh_object(f"{prefix}_{key}", verts, faces, kit.MATS[CARD_MATS[key]], uvs=uvs)
        self.parts.clear()


# ============================================================== context ===
_RECENT = deque(maxlen=20)  # shop names used by the plots built most recently (build order is deterministic)


def _lum(hex_):
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# crown / upper-floor boards want what the road actually has up there: loud red, yellow, white or orange
# boxes readable from across 30 m, not dark-on-dark
LOUD = [i for i, s in enumerate(SHOPS) if s["cat"] != "office" and (_lum(s["bg"]) > 0.55 or s["bg"].upper() in
        ("#D6202B", "#E4002B", "#F28C28", "#E86A33", "#0E4C92", "#0B8A4B", "#9E2A1A", "#1F6B3A"))]
# the ref_09 look for upper-floor boards: red / maroon / saffron grounds with yellow or white letters
HOARD = [i for i, s in enumerate(SHOPS) if s["cat"] != "office" and s["bg"].upper() in
         ("#D6202B", "#E4002B", "#9E2A1A", "#6B0F1A", "#7A1230", "#F28C28", "#FFD400", "#F6C21C", "#E86A33")]


class Plot:
    def __init__(self, kit, w, d, floors, style, seed):
        self.k = kit
        self.r = random.Random(f"frontage-{seed}-{style}")
        self.seed = seed
        self.w, self.d = w, d
        self.floors = floors
        self.style = style
        self.cards = Cards(kit)
        self.shops = []
        self.front = -d / 2
        self.height = 0.0

    def box(self, mat, x0, y0, z0, x1, y1, z1):
        self.k.box(mat, min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1))

    def shop(self, j, pool=None):
        """Tenant j of this plot: seeded, but never a name used on the last few plots built (no two
        RANGOLI THREADS fascias in one view)."""
        pool = pool or RETAIL
        start = (self.seed * 13 + 5 + j * 5) % len(pool)
        for k in range(len(pool)):
            idx = pool[(start + k * 7) % len(pool)]
            if idx in self.shops or idx not in _RECENT:
                break
        if idx not in self.shops:
            self.shops.append(idx)
            _RECENT.append(idx)
        return idx


# ============================================================== helpers ===
def _tube(p, mat, a, b, r=0.024, segs=6):
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    p.k.cone(mat, Matrix.Translation((a + b) / 2) @ rot, r, r, d.length, segs=segs, caps=False)


def _handrail(p, x, y_low, y_high, z_low, z_high, h=0.92, landing=0.35):
    """Brushed-steel handrail up a flight rising toward +y (posts + sloped rail + mid rail)."""
    a = (x, y_low + 0.12, z_low + h)
    b = (x, y_high, z_high + h)
    c = (x, y_high + landing, z_high + h)
    _tube(p, "fr_steel", a, b, 0.026, segs=5)
    _tube(p, "fr_steel", b, c, 0.026, segs=5)
    _tube(p, "fr_steel", (x, y_low + 0.12, z_low + h * 0.5), (x, y_high, z_high + h * 0.5), 0.014, segs=4)
    for yy, zz in ((y_low + 0.12, z_low), (y_high, z_high), (y_high + landing, z_high)):
        _tube(p, "fr_steel", (x, yy, zz), (x, yy, zz + h), 0.028, segs=5)


def _flight(p, x0, x1, y_top, z_top, n, rails=True):
    """Granite flight from the ground rising toward +y, top edge at y_top."""
    rise = z_top / n
    for i in range(n):
        y = y_top - (n - i) * TREAD
        p.box("fr_granite", x0, y, 0.0, x1, y_top, rise * (i + 1))
        p.box("fr_granite_dark", x0 + 0.02, y - 0.012, rise * (i + 1) - 0.03, x1 - 0.02, y + 0.02, rise * (i + 1) - 0.005)
    if rails:
        y_low = y_top - n * TREAD
        for x in (x0 + 0.12, x1 - 0.12):
            _handrail(p, x, y_low, y_top, rise, z_top)
        if x1 - x0 > 3.2:
            _handrail(p, (x0 + x1) / 2, y_low, y_top, rise, z_top)


def _podium(p, x0, x1, y_front, y_back, hp, stairs, edge="glass"):
    """Raised ground-floor plinth with granite cladding, flights at `stairs` [(sx0, sx1)] and an edge."""
    n = max(3, min(5, round(hp / STEP_RISE)))
    p.box("fr_granite_dark", x0, y_front, 0.0, x1, y_back, hp - 0.04)
    p.box("fr_granite", x0 - 0.03, y_front - 0.03, hp - 0.04, x1 + 0.03, y_back, hp)
    for sx0, sx1 in stairs:
        _flight(p, sx0, sx1, y_front, hp, n)
    # front edge between flights
    gaps = []
    cur = x0
    for sx0, sx1 in sorted(stairs):
        gaps.append((cur, sx0))
        cur = sx1
    gaps.append((cur, x1))
    for g0, g1 in gaps:
        if g1 - g0 < 0.4:
            continue
        if edge == "glass":
            p.cards.front("glass", g0 + 0.05, g1 - 0.05, hp, hp + 1.0, y_front + 0.08)
            _tube(p, "fr_steel", (g0 + 0.05, y_front + 0.08, hp + 1.02), (g1 - 0.05, y_front + 0.08, hp + 1.02), 0.025)
            for gx in (g0 + 0.08, g1 - 0.08):
                p.box("fr_steel", gx - 0.04, y_front + 0.04, hp, gx + 0.04, y_front + 0.12, hp + 0.12)
        else:
            _planter(p, g0 + 0.05, g1 - 0.05, y_front + 0.05, hp)


def _bush(p, x, y, z, r, mat="fr_bush"):
    """A clump of 2-3 small squashed mounds in two greens (reads as a shrub, not a ball)."""
    r_ = p.r
    alt = {"fr_bush": "fr_bush_dust", "fr_bush_dark": "fr_bush_olive"}.get(mat, mat)
    for k in range(r_.randint(2, 3)):
        rr = r * r_.uniform(0.5, 0.78)
        a = r_.uniform(0, math.tau)
        d = r * r_.uniform(0.2, 0.55) if k else 0.0
        _blob(p, mat if r_.random() < 0.6 else alt, x + d * math.cos(a), y + d * math.sin(a) * 0.8,
              z + rr * r_.uniform(0.55, 0.9) + (0.12 * r if k == 0 else 0.0), rr,
              (r_.uniform(0.9, 1.25), r_.uniform(0.8, 1.1), r_.uniform(0.7, 1.0)))


def _blob(p, mat, x, y, z, r, scale):
    """Lumpy icosphere (80 tris, smooth-shades under the 35 deg auto-smooth) for foliage mounds."""
    import bmesh  # noqa: PLC0415

    bm = p.k.bm_for(mat)
    m = p.k.xf() @ Matrix.Translation((x, y, z)) @ Matrix.Diagonal((*scale, 1.0))
    res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r, matrix=Matrix.Identity(4))
    for v in res["verts"]:
        v.co = m @ (v.co * (1 + p.r.uniform(-0.12, 0.12)))


def _snake_plant(p, x, y, z, h=0.7):
    """Spiky potted plant: a fan of tall thin leaves (sansevieria / areca stand-in)."""
    for k in range(5):
        a = p.r.uniform(0, math.tau)
        lean = p.r.uniform(0.05, 0.22)
        top = Vector((x + math.cos(a) * lean * h, y + math.sin(a) * lean * h, z + h * p.r.uniform(0.75, 1.1)))
        _tube(p, "fr_snake_plant", (x, y, z), top, 0.035, segs=4)


def _grime(p, x0, x1, z0, z1, y, rect=GR_STREAK, tile=2.8, prob=1.0):
    """Alpha grime card(s) facing -y just in front of a wall face at y, tiled along x with random windows."""
    if z1 - z0 < 0.05 or x1 - x0 < 0.05 or p.r.random() > prob:
        return
    n = max(1, round((x1 - x0) / tile))
    sw = (x1 - x0) / n
    for i in range(n):
        f = p.r.uniform(0.55, 1.0)
        a0 = p.r.uniform(0.0, 1.0 - f)
        b1 = 1.0 if rect in (GR_STREAK, GR_DRIP) else p.r.uniform(0.9, 1.0)
        b0 = 0.0 if rect is GR_DUST else p.r.uniform(0.0, 0.35)
        p.cards.front("grime", x0 + i * sw, x0 + (i + 1) * sw, z0, z1, y - 0.012, _sub(rect, a0, a0 + f, b0, b1))


def _ac_drip(p, x, y, z_unit):
    """Drip trail under a wall-hung AC unit (unit bottom at z_unit)."""
    ln = p.r.uniform(1.2, 2.6)
    _grime(p, x - 0.3, x + 0.3, max(0.1, z_unit - ln), z_unit, y, GR_DRIP, tile=9.0)


def _planter(p, x0, x1, y, z, depth=0.5, h=0.45):
    p.box("fr_granite_dark", x0, y, z, x1, y + depth, z + h)
    p.box("fr_soil", x0 + 0.05, y + 0.05, z + h - 0.04, x1 - 0.05, y + depth - 0.05, z + h - 0.01)
    n = max(1, int((x1 - x0) / 0.8))
    for i in range(n):
        xx = x0 + (i + 0.5) * (x1 - x0) / n + p.r.uniform(-0.12, 0.12)
        if p.r.random() < 0.3:
            _snake_plant(p, xx, y + depth / 2, z + h - 0.05, p.r.uniform(0.5, 0.9))
        elif p.r.random() < 0.85:  # the odd gap where the plant died
            _bush(p, xx, y + depth / 2, z + h - 0.1, p.r.uniform(0.24, 0.36), p.r.choice(("fr_bush", "fr_bush_dark")))
    _grime(p, x0, x1, z, z + h, y, GR_DUST, prob=0.8)


def _interior(p, x0, x1, z0, z1, y, kind, inset=0.8, card_h=3.1, key="interior"):
    """Lit interior box behind shop glass: floor, ceiling + LED strips, back card, side reveals."""
    yb = y + inset
    p.box("fr_shop_floor", x0, y, z0 - 0.03, x1, yb, z0)
    p.box("fr_soffit", x0, y, z1, x1, yb, z1 + 0.04)
    for yy in (y + inset * 0.3, y + inset * 0.7):
        p.box("fr_led_warm", x0 + 0.25, yy - 0.03, z1 - 0.025, x1 - 0.25, yy + 0.03, z1)
    two = HAS_INT2 and kind in INTERIORS2
    rect = interior2_uv(kind) if two else interior_uv(kind)
    w = x1 - x0
    h = min(z1 - z0, card_h)
    segs = max(1, math.ceil(w / (INTERIOR_M[0] * 0.95)))
    seg_w = w / segs
    bkey = ("int2off" if key == "office" else "int2") if two else key
    for s in range(segs):
        du = min(1.0, seg_w / INTERIOR_M[0])
        a0 = p.r.uniform(0.0, 1.0 - du)
        dv = min(1.0, h / INTERIOR_M[1])
        p.cards.front(bkey, x0 + s * seg_w, x0 + (s + 1) * seg_w, z0, z0 + h, yb, _sub(rect, a0, a0 + du, 0.0, dv))
        if two and inset > 0.3 and key != "office":  # parallax: counters / tables / people nearer the glass
            fg = interior2_uv(kind, fg=True)
            a1 = p.r.uniform(0.0, 1.0 - du)
            p.cards.front("int2fg", x0 + s * seg_w, x0 + (s + 1) * seg_w, z0, z0 + h, y + inset * 0.45,
                          _sub(fg, a1, a1 + du, 0.0, dv))
    if z1 - z0 > h + 0.01:
        p.box("fr_int_wall", x0, yb, z0 + h, x1, yb + 0.02, z1)


def _storefront(p, x0, x1, z0, z1, y, kind, door=True, mull=1.9, inset=0.8, transom=None):
    """Glass shopfront at y (facing −y) with black mullions and a lit interior behind."""
    _interior(p, x0, x1, z0, z1, y, kind, inset)
    w = x1 - x0
    n = max(1, round(w / mull))
    for i in range(n + 1):
        xm = x0 + w * i / n
        p.box("fr_mullion", xm - 0.04, y - 0.06, z0, xm + 0.04, y + 0.04, z1)
    p.box("fr_mullion", x0, y - 0.06, z1 - 0.1, x1, y + 0.04, z1)
    p.box("fr_mullion", x0, y - 0.06, z0, x1, y + 0.04, z0 + 0.14)
    if transom or (transom is None and z1 - z0 > 3.4):
        zt = transom or z0 + 2.75
        p.box("fr_mullion", x0, y - 0.06, zt - 0.05, x1, y + 0.04, zt + 0.05)
    if door:
        i = n // 2
        dx0, dx1 = x0 + w * i / n, x0 + w * (i + 1) / n
        cx = (dx0 + dx1) / 2
        p.box("fr_mullion", cx - 0.03, y - 0.07, z0, cx + 0.03, y + 0.04, z0 + 2.5)
        p.box("fr_mullion", dx0, y - 0.07, z0 + 2.45, dx1, y + 0.04, z0 + 2.55)
        for hx in (cx - 0.12, cx + 0.12):
            _tube(p, "fr_steel", (hx, y - 0.12, z0 + 0.8), (hx, y - 0.12, z0 + 1.8), 0.018, segs=6)
    p.cards.front("glass", x0, x1, z0, z1, y - 0.01)


def _shutter(p, x0, x1, z0, z1, y, open_frac=0.0):
    """Rolling shutter (ribbed card) at y with a shutter box on top; `open_frac` rolls it up."""
    zb = z0 + (z1 - z0) * open_frac
    p.box("fr_steel_grey", x0 - 0.05, y - 0.32, z1 - 0.02, x1 + 0.05, y, z1 + 0.28)
    for gx in (x0, x1):
        p.box("fr_steel_grey", gx - 0.05, y - 0.08, z0, gx + 0.05, y + 0.02, z1)
    if z1 - zb < 0.05:
        return
    rect = interior_uv("shutter")
    h = z1 - zb
    n = max(1, round(h / SHUTTER_M[1]))
    du = min(1.0, (x1 - x0) / SHUTTER_M[0])
    for k in range(n):
        za = zb + h * k / n
        zc = zb + h * (k + 1) / n
        # bottom slice keeps the bottom bar only on the lowest tile
        b0 = 0.0 if k == 0 else 0.1
        p.cards.front("shutter", x0, x1, za, zc, y - 0.1, _sub(rect, 0.0, du, b0, 1.0))


def _fascia(p, x0, x1, z0, z1, y, shop, depth=0.3, align=0.5, mat=None):
    """Backlit fascia box with the shop's bilingual sign face (atlas) on its front."""
    p.box(mat or _shop_mat(p.k, shop), x0, y - depth, z0, x1, y, z1)
    hs = (z1 - z0) * 0.88
    ws = hs * SIGN_ASPECT
    avail = x1 - x0 - 0.16
    if ws > avail:
        ws = avail
        hs = ws / SIGN_ASPECT
    cx = x0 + 0.08 + ws / 2 + (avail - ws) * align
    zc = (z0 + z1) / 2
    p.cards.front("signs", cx - ws / 2, cx + ws / 2, zc - hs / 2, zc + hs / 2, y - depth - 0.006, fascia_uv(shop))
    # LED lip under the box (lights the shop front at night)
    p.box("fr_led_warm", x0 + 0.1, y - depth + 0.02, z0 - 0.02, x1 - 0.1, y - depth + 0.08, z0)


def _crown_sign(p, x0, x1, z_roof, z_sign, y, shop):
    """Big backlit brand box standing on the roof edge on a steel frame (the building's name from the road).

    Returns the top height."""
    w_av = (x1 - x0) * 0.86
    h = min(2.6, max(1.3, w_av / SIGN_ASPECT))
    w = min(w_av, h * SIGN_ASPECT * 1.05)
    cx = (x0 + x1) / 2 + p.r.uniform(-0.1, 0.1) * (x1 - x0 - w)
    _fascia(p, cx - w / 2, cx + w / 2, z_sign, z_sign + h, y, shop, depth=0.35)
    for lx in (cx - w * 0.4, cx, cx + w * 0.4):
        p.box("fr_ms_black", lx - 0.05, y - 0.05, z_roof, lx + 0.05, y + 0.05, z_sign)
        p.k.segment("fr_ms_black", (lx, y + 1.4, z_roof), (lx, y + 0.02, z_sign + h * 0.7), 0.06, 0.06)
    p.box("fr_ms_black", cx - w / 2, y - 0.05, z_sign - 0.06, cx + w / 2, y + 0.05, z_sign)
    return z_sign + h


def _blade_sign(p, x, y, z0, z1, rot):
    """Projecting vertical blade sign on a pier: 3-5 stacked tenant panels, both faces lit."""
    w = 1.2
    pw = w - 0.14
    ph = pw / PYLON_ASPECT
    with p.k.at(x, y, rot):
        p.box("fr_acp_dark", -w / 2, -0.18, z0, w / 2, 0.18, z1)
        for zz in (z0 + 0.4, z1 - 0.4):
            p.box("fr_ms_black", w / 2, -0.03, zz - 0.03, w / 2 + 0.6, 0.03, zz + 0.03)
        z = z1 - 0.2 - ph
        i = 0
        while z > z0 + 0.15 and i < 5:
            rect = pylon_uv(PYLON_SHOPS.index(PYLON_SHOPS[(p.seed * 5 + i * 7) % len(PYLON_SHOPS)]))
            p.cards.front("signs", -pw / 2, pw / 2, z, z + ph, -0.185, rect)
            p.cards.quad("signs", [(pw / 2, 0.185, z), (-pw / 2, 0.185, z), (-pw / 2, 0.185, z + ph), (pw / 2, 0.185, z + ph)], rect)
            z -= ph + 0.08
            i += 1


def _sign_panel(p, cx, z0, y, shop, h=0.9, depth=0.12, frame="fr_ms_black"):
    """Free-standing sign face on a thin frame (compound walls, office floors)."""
    w = h * SIGN_ASPECT
    p.box(frame, cx - w / 2 - 0.05, y - depth, z0 - 0.05, cx + w / 2 + 0.05, y, z0 + h + 0.05)
    p.cards.front("signs", cx - w / 2, cx + w / 2, z0, z0 + h, y - depth - 0.006, fascia_uv(shop))
    if shop not in p.shops:
        p.shops.append(shop)


def _upper_board(p, x0, x1, z0, y, shop, h=2.3, proud=0.9):
    """Big flex / ACP name board bolted proud of an upper floor on an MS frame (ref_09's red-and-yellow
    Kannada board, 'Wooden Street'): the loudest thing on most 100 Feet Road facades, ~0.8 m lettering."""
    yb = y - proud
    _fascia(p, x0, x1, z0, z0 + h, yb, shop, depth=0.18)
    # frame: a top rail and raking struts back to the wall; weathered run-off under the board
    p.box("fr_ms_black", x0 - 0.04, yb - 0.2, z0 + h, x1 + 0.04, yb + 0.02, z0 + h + 0.06)
    n = max(2, round((x1 - x0) / 3.5) + 1)
    for i in range(n):
        bx = x0 + 0.15 + i * (x1 - x0 - 0.3) / (n - 1)
        p.k.segment("fr_ms_black", (bx, yb, z0 + h * 0.85), (bx, y + 0.02, z0 + h + 0.3), 0.05, 0.05)
        p.box("fr_ms_black", bx - 0.025, yb, z0 + 0.1, bx + 0.025, y + 0.02, z0 + 0.16)
    for lx in (x0 + (x1 - x0) * 0.25, x0 + (x1 - x0) * 0.75):  # goose-neck lamps over the board
        p.k.segment("fr_ms_black", (lx, yb - 0.18, z0 + h + 0.05), (lx, yb - 0.75, z0 + h + 0.35), 0.04, 0.04)
        p.box("fr_led_cool", lx - 0.16, yb - 0.9, z0 + h + 0.25, lx + 0.16, yb - 0.66, z0 + h + 0.36)
    _grime(p, x0, x1, z0 - 1.2, z0, y - 0.02, GR_STREAK, tile=3.0, prob=0.8)
    if shop not in p.shops:
        p.shops.append(shop)


def _fashion_flex(p, x0, x1, z0, z1, y):
    """Fashion-brand flex across a facade (ref_26's 'Fashion for your world', ref_02's Columbia Asia faces):
    a row of full-height model posters side by side, cropped to the board, slightly different each panel."""
    h = z1 - z0
    pw = h / 1.5
    n = max(2, round((x1 - x0) / pw))
    w = (x1 - x0) / n
    du = min(1.0, w / pw)
    start = p.r.randrange(4)
    for i in range(n):
        a0 = (1.0 - du) * p.r.uniform(0.3, 0.7)
        p.cards.front("art", x0 + i * w, x0 + (i + 1) * w, z0, z1, y, _sub(poster_uv((start + i) % 4), a0, a0 + du, 0.0, 1.0))


def _awning(p, x0, x1, y, z, depth=1.1, drop=0.45, colour=0):
    """Striped fabric awning over a shopfront (front at y, sloping down toward −y)."""
    length = math.hypot(depth, drop)
    ang = math.atan2(drop, depth)
    n = max(2, round((x1 - x0) / 0.42))
    sw = (x1 - x0) / n
    for i in range(n):
        mat = f"fr_awn{colour}{'a' if i % 2 == 0 else 'b'}"
        xa = x0 + i * sw
        m = Matrix.Translation((xa + sw / 2, y - depth / 2, z - drop / 2)) @ Matrix.Rotation(ang, 4, "X")
        p.k.obox(mat, m, sw, length, 0.025)
        p.box(mat, xa, y - depth - 0.02, z - drop - 0.28, xa + sw, y - depth, z - drop)
    for sx in (x0 + 0.05, x1 - 0.05):
        _tube(p, "fr_ms_black", (sx, y, z - 0.9), (sx, y - depth, z - drop), 0.012, segs=5)


def ac_unit(p, x, y, z, rot=0.0):
    """Split-AC outdoor unit on wall brackets; local front faces −y, back against the wall at y."""
    with p.k.at(x, y, rot, z=z):
        p.box("fr_ac", -0.4, -0.3, 0.0, 0.4, -0.02, 0.56)
        p.k.cyl("fr_ac_fan", 0.1, -0.3, 0.28, 0.2, 0.012, segs=8, axis="Y")
        p.box("fr_ac_fan", -0.36, -0.305, 0.08, -0.14, -0.3, 0.48)
        for bx in (-0.3, 0.3):
            p.box("fr_ms_black", bx - 0.02, -0.34, -0.05, bx + 0.02, 0.0, -0.01)
        _tube(p, "fr_ac", (0.42, -0.12, 0.2), (0.55, -0.02, 0.2), 0.02, segs=5)
        _tube(p, "fr_ac", (0.55, -0.03, 0.2), (0.55, -0.03, -0.9), 0.018, segs=5)


def _catenary(p, a, b, sag, n=5, r=0.014, mat="fr_cable"):
    a, b = Vector(a), Vector(b)
    pts = []
    for i in range(n + 1):
        t = i / n
        q = a.lerp(b, t)
        q.z -= sag * 4 * t * (1 - t)
        pts.append(q)
    for q0, q1 in zip(pts, pts[1:]):
        p.k.segment(mat, q0, q1, r * 2, r * 2)


def _cables(p, x0, x1, y_face, z_ff):
    """Cable clutter at first-floor level: street bundles along the plot line + drops to the facade."""
    yl = p.front - 0.6
    # plot-edge heights are fixed so strands join the neighbouring plots
    n_seg = max(3, min(5, round(p.w / 2.8)))
    for k, z in enumerate((5.7, 6.0, 6.45)):
        _catenary(p, (-p.w / 2, yl - k * 0.12, z), (p.w / 2, yl - k * 0.12, z), p.r.uniform(0.25, 0.55), n=n_seg)
    for _ in range(p.r.randint(1, 2)):
        xa = p.r.uniform(-p.w / 2 + 1, p.w / 2 - 1)
        xb = min(max(xa + p.r.uniform(-2, 2), x0 + 0.5), x1 - 0.5)
        zb = z_ff + p.r.uniform(-0.2, 0.4)
        _catenary(p, (xa, yl, 6.0), (xb, y_face - 0.35, zb), p.r.uniform(0.3, 0.7), n=4)
    # a clamped bundle along the facade under the first floor, with a junction box
    zc = z_ff + 0.12
    p.k.segment("fr_cable", (x0 + 0.3, y_face - 0.2, zc), (x1 - 0.3, y_face - 0.2, zc), 0.05, 0.05)
    jx = p.r.choice((x0 + 0.6, x1 - 0.6))
    p.box("fr_steel_grey", jx - 0.2, y_face - 0.3, zc - 0.05, jx + 0.2, y_face - 0.1, zc + 0.45)
    _catenary(p, (jx, y_face - 0.25, zc), (jx + p.r.uniform(-1.5, 1.5), y_face - 0.25, zc - 0.1), 0.6, n=4)


def _tank(p, x, y, z, r=0.55, h=1.0):
    k = p.k
    k.cyl("fr_tank", x, y, z, r, h, segs=8)
    k.cyl("fr_tank", x, y, z + h, r, 0.22, segs=8, r_top=r * 0.35)
    k.cyl("fr_tank", x, y, z + h * 0.45, r + 0.02, 0.05, segs=8)  # moulded hoop


def _roof(p, x0, x1, y0, y1, z, parapet=0.9, mat="fr_plaster0", front_parapet=True):
    """Roof slab edge, parapet, then either a set-back penthouse floor or a stair head (mumty), with tanks
    on a stand and the usual rooftop clutter (antennas, dish, tin shed, clothes line)."""
    r = p.r
    t = 0.15
    p.box("fr_roof_slab", x0 + t, y0 + t, z - 0.05, x1 - t, y1 - t, z + 0.02)
    if front_parapet:
        p.box(mat, x0, y0, z, x1, y0 + t, z + parapet)
    p.box(mat, x0, y1 - t, z, x1, y1, z + parapet)
    p.box(mat, x0, y0 + t, z, x0 + t, y1 - t, z + parapet)
    p.box(mat, x1 - t, y0 + t, z, x1, y1 - t, z + parapet)
    p.box("fr_band", x0 - 0.03, y0 - 0.03, z + parapet, x1 + 0.03, y0 + t + 0.03, z + parapet + 0.06)
    p.roof_top = max(getattr(p, "roof_top", 0.0), z + parapet)
    w = x1 - x0
    left = r.random() < 0.5
    if r.random() < 0.38 and w > 7 and y1 - y0 > 7:  # a later, set-back penthouse storey
        pw = w * r.uniform(0.45, 0.75)
        px0 = x0 + 0.3 if left else x1 - 0.3 - pw
        px1 = px0 + pw
        py0 = y0 + r.uniform(2.0, 3.6)
        py1 = y1 - 0.3
        ph = r.uniform(2.9, 3.2)
        pmat = r.choice((mat, mat, "fr_plaster0", "fr_acp_grey", "fr_plaster4"))
        p.box(pmat, px0, py0, z, px1, py1, z + ph)
        p.box("fr_band", px0 - 0.25, py0 - 0.6, z + ph, px1 + 0.25, py1 + 0.1, z + ph + 0.12)  # slab + sunshade
        n = max(1, int(pw / 2.2))
        for i in range(n):
            wx = px0 + (i + 0.5) * pw / n
            p.box("fr_win_dark" if r.random() < 0.6 else "fr_glass", wx - 0.6, py0 - 0.03, z + 0.9, wx + 0.6, py0, z + 2.2)
            p.box("fr_trim", wx - 0.68, py0 - 0.25, z + 2.25, wx + 0.68, py0, z + 2.32)
        if r.random() < 0.6:  # terrace railing in front of it
            _ms_railing(p, px0, px1, py0 - 1.6, z, h=0.9, step=0.25)
        tx, ty, tz = (px0 + px1) / 2 - 0.6, (py0 + py1) / 2, z + ph + 0.12
        for i in range(r.randint(1, 3)):
            _tank(p, tx + i * 1.2, ty + r.uniform(-0.8, 0.8), tz)
        p.roof_top = max(p.roof_top, tz + 1.3)
        other_x = (x1 - 1.8) if left else (x0 + 1.8)
    else:
        # stair head at the back
        sw = min(3.2, w * 0.35)
        sx = x1 - sw - 0.4 if left else x0 + 0.4
        sd = min(4.0, (y1 - y0) * 0.45)
        p.box(mat, sx, y1 - 0.2 - sd, z, sx + sw, y1 - 0.2, z + 2.7)
        p.box("fr_roof_slab", sx - 0.1, y1 - 0.3 - sd, z + 2.7, sx + sw + 0.1, y1 - 0.1, z + 2.82)
        p.box("fr_wood", sx + 0.5, y1 - 0.23 - sd, z, sx + 1.4, y1 - 0.19 - sd, z + 2.1)
        if r.random() < 0.5:  # a tank on the stair head too
            _tank(p, sx + sw / 2, y1 - 0.2 - sd / 2, z + 2.82, r=0.5, h=0.9)
        # tanks on a steel stand
        tx = x0 + 1.4 if sx > (x0 + x1) / 2 else x1 - 2.6
        # half the roofs keep their black Sintex tanks up by the street parapet, where the road sees them
        ty = max(y0 + 1.2, y1 - 2.5) if r.random() < 0.5 else min(y0 + 1.7, y1 - 1.2)
        p.box("fr_ms_black", tx - 0.8, ty - 0.8, z + TANK_Z - 0.08, tx + 2.0, ty + 0.8, z + TANK_Z)
        for lx in (tx - 0.7, tx + 1.9):
            for ly in (ty - 0.7, ty + 0.7):
                p.box("fr_ms_black", lx - 0.04, ly - 0.04, z, lx + 0.04, ly + 0.04, z + TANK_Z)
        for i in range(r.randint(1, 3)):
            _tank(p, tx + i * 1.0, ty, z + TANK_Z, r=r.choice((0.5, 0.55, 0.45)))
        p.roof_top = max(p.roof_top, z + 2.9)
        other_x = (x0 + x1) / 2
    _roof_clutter(p, x0, x1, y0, y1, z, other_x)


def _roof_clutter(p, x0, x1, y0, y1, z, cx):
    """TV antenna masts, a dish, a tin lean-to shed, a clothes line: the jumble on every Bengaluru roof."""
    r = p.r
    if r.random() < 0.6:
        dx = r.uniform(x0 + 1, x1 - 1)
        _tube(p, "fr_steel_grey", (dx, y0 + 1.5, z), (dx, y0 + 1.5, z + 1.2), 0.03, segs=6)
        m = Matrix.Translation((dx, y0 + 1.4, z + 1.3)) @ Matrix.Rotation(math.radians(65), 4, "X")
        p.k.cone("fr_ac", m, 0.35, 0.06, 0.12, segs=10)
    for _ in range(r.choice((0, 1, 1, 2))):  # old TV antenna on a bamboo / GI mast
        ax, ay = r.uniform(x0 + 0.8, x1 - 0.8), r.uniform(y0 + 1.0, y1 - 1.0)
        h = r.uniform(2.5, 4.5)
        _tube(p, "fr_steel_grey", (ax, ay, z), (ax, ay, z + h), 0.025, segs=5)
        for k in range(r.randint(3, 5)):
            zz = z + h - 0.15 - k * 0.28
            ln = 0.9 - k * 0.12
            _tube(p, "fr_steel_grey", (ax - ln / 2, ay, zz), (ax + ln / 2, ay, zz), 0.012, segs=4)
        _catenary(p, (ax, ay, z + h * 0.7), (ax + r.uniform(-2, 2), ay + r.uniform(1, 2), z + 0.2), 0.3, n=4, r=0.008)
    if r.random() < 0.35 and x1 - x0 > 6:  # tin lean-to shed
        sw_, sd_ = r.uniform(2.2, 3.4), r.uniform(1.8, 2.6)
        sx = min(max(cx - sw_ / 2, x0 + 0.3), x1 - 0.3 - sw_)
        sy = y1 - 0.3 - sd_
        for lx in (sx, sx + sw_):
            for ly in (sy, sy + sd_):
                p.box("fr_ms_black", lx - 0.03, ly - 0.03, z, lx + 0.03, ly + 0.03, z + (2.0 if ly > sy else 2.4))
        m = Matrix.Translation((sx + sw_ / 2, sy + sd_ / 2, z + 2.25)) @ Matrix.Rotation(math.radians(-10), 4, "X")
        p.k.obox(r.choice(("fr_steel_grey", "fr_acp_teal", "fr_red_oxide")), m, sw_ + 0.3, sd_ + 0.3, 0.04)
        p.box("fr_steel_grey", sx, sy + sd_ - 0.02, z, sx + sw_, sy + sd_, z + 1.9)
    if r.random() < 0.3:  # washing line
        ya = r.uniform(y0 + 1.5, y1 - 1.5)
        xa, xb = x0 + 0.5, x0 + 0.5 + min(4.0, x1 - x0 - 1.0)
        for xx in (xa, xb):
            _tube(p, "fr_steel_grey", (xx, ya, z), (xx, ya, z + 1.7), 0.02, segs=4)
        _catenary(p, (xa, ya, z + 1.7), (xb, ya, z + 1.7), 0.12, n=4, r=0.006)
        for k in range(r.randint(3, 6)):
            cx_ = xa + (k + 0.5) * (xb - xa) / 6
            col = r.choice(("fr_awn0a", "fr_awn1a", "fr_awn2a", "fr_awn3a", "fr_trim", "fr_bougainvillea"))
            p.box(col, cx_ - 0.22, ya - 0.01, z + 1.05, cx_ + 0.22, ya + 0.01, z + 1.62)


def _side_ad(p, x_wall, y0, y1, z0, z1, facing):
    """Painted / flex ad on a side wall (seen through the gaps between plots); facing -1 = toward -x."""
    if z1 - z0 < 3.0 or y1 - y0 < 4.0:
        return
    h = min(z1 - z0 - 0.6, p.r.uniform(3.5, 6.5))
    w = min(y1 - y0 - 1.0, h * 2.67)
    h = w / 2.67
    ya = y0 + 0.4
    za = z1 - h - p.r.uniform(0.3, 1.0)
    x = x_wall + facing * 0.02
    j = (p.seed + (1 if facing > 0 else 2)) % 4
    rect = billboard_uv(j)
    if facing < 0:  # quad seen from -x: left edge at the street end (y small)
        corners = [(x, ya + w, za), (x, ya, za), (x, ya, za + h), (x, ya + w, za + h)]
    else:
        corners = [(x, ya, za), (x, ya + w, za), (x, ya + w, za + h), (x, ya, za + h)]
    p.cards.quad("art", corners, rect)
    lamp_z = za + h + 0.3
    for k in range(3):
        yy = ya + (k + 0.5) * w / 3
        p.box("fr_ms_black", min(x, x + facing * 0.9), yy - 0.02, lamp_z - 0.02, max(x, x + facing * 0.9), yy + 0.02, lamp_z + 0.02)
        p.box("fr_led_cool", x + facing * 0.9 - 0.12, yy - 0.2, lamp_z - 0.1, x + facing * 0.9 + 0.12, yy + 0.2, lamp_z + 0.02)


def _maybe_side_ad(p, x0, x1, y0, y1, z0, z1, prob=0.4):
    if p.r.random() < prob:
        left = p.r.random() < 0.5
        _side_ad(p, x0 if left else x1, y0, y1, z0, z1, -1 if left else 1)


def _forecourt(p, y1):
    """Paved forecourt from the plot line back to y1 (flush with the district ground)."""
    if y1 - p.front > 0.1:
        p.box("fr_forecourt", -p.w / 2, p.front, 0.0, p.w / 2, y1, 0.025)


def _side_details(p, x0, x1, y0, y1, z0, z1):
    """Small windows + AC units on the side walls (seen through the gaps between plots)."""
    # the exposed party walls are the dirtiest surfaces on the road: parapet run-off, damp blotches, a dusty
    # plinth (they face the footpath wherever the next plot sits further back)
    ym, hl = (y0 + y1) / 2, (y1 - y0) / 2
    for side, x in ((-1, x0), (1, x1)):
        with p.k.at(x, ym, -90 if side < 0 else 90):
            _grime(p, -hl, hl, max(z0, z1 - 3.2), z1, 0.0, GR_STREAK, tile=3.0, prob=0.9)
            _grime(p, -hl, hl, z0 + 1.0, z1 - 1.5, 0.0, GR_PATCH, tile=4.5, prob=0.6)
            _grime(p, -hl, hl, z0, z0 + 1.4, 0.0, GR_DUST, tile=3.0, prob=0.8)
    zf = z0 + 1.2
    while zf + 1.4 < z1:
        for side, x in ((-1, x0), (1, x1)):
            if p.r.random() < 0.55:
                yy = p.r.uniform(y0 + 2, y1 - 2)
                with p.k.at(x, yy, -90 if side < 0 else 90):
                    p.box("fr_win_dark", -0.5, -0.03, zf, 0.5, 0.0, zf + 1.1)
                    p.box("fr_band", -0.7, -0.4, zf + 1.18, 0.7, 0.0, zf + 1.26)
            if p.r.random() < 0.3:
                yy = p.r.uniform(y0 + 2, y1 - 2)
                ac_unit(p, x, yy, zf - 0.6, -90 if side < 0 else 90)
        zf += 3.3


# ============================================================= balusters ===
def _balustrade(p, x0, x1, y, z, h=0.9, step=0.22, mat="fr_trim"):
    """White vase-baluster balustrade along x at y (bungalow balconies and roofs)."""
    p.box(mat, x0, y - 0.12, z, x1, y + 0.12, z + 0.14)
    p.box(mat, x0 - 0.03, y - 0.14, z + h - 0.12, x1 + 0.03, y + 0.14, z + h)
    n = max(2, int((x1 - x0) / step))
    for i in range(n):
        x = x0 + (i + 0.5) * (x1 - x0) / n
        p.k.cone(mat, Matrix.Translation((x, y, z + 0.14 + 0.2)), 0.045, 0.075, 0.4, segs=6, caps=False)
        p.k.cone(mat, Matrix.Translation((x, y, z + 0.14 + 0.52)), 0.075, 0.04, 0.24, segs=6, caps=False)
    for x in (x0 + 0.1, x1 - 0.1):
        p.box(mat, x - 0.13, y - 0.13, z, x + 0.13, y + 0.13, z + h)


def _ms_railing(p, x0, x1, y, z, h=1.0, step=0.2):
    p.box("fr_ms_black", x0, y - 0.025, z + h - 0.05, x1, y + 0.025, z + h)
    p.box("fr_ms_black", x0, y - 0.02, z + 0.1, x1, y + 0.02, z + 0.14)
    n = max(2, int((x1 - x0) / step))
    for i in range(n + 1):
        x = x0 + i * (x1 - x0) / n
        p.box("fr_ms_black", x - 0.012, y - 0.012, z, x + 0.012, y + 0.012, z + h)


# ================================================================ styles ===
def _frame(p, setback_extra=(0.3, 1.4), depth=(11.0, 15.0)):
    """Common plot framing: side gaps, podium, building face line and depth."""
    r = p.r
    n_steps = r.randint(3, 5)
    hp = n_steps * STEP_RISE
    pd = r.uniform(1.3, 2.2)
    setback = pd + n_steps * TREAD + r.uniform(*setback_extra)
    if r.random() < 0.3:  # the odd plot sits well back behind a deeper forecourt
        setback += r.uniform(1.5, 4.5)
    x0 = -p.w / 2 + r.uniform(0.2, 0.8)
    x1 = p.w / 2 - r.uniform(0.2, 0.8)
    y_face = p.front + setback
    y_back = min(p.d / 2 - 0.5, y_face + r.uniform(*depth))
    return x0, x1, y_face, y_back, hp, pd


def _glass_box(p):
    r, k = p.r, p.k
    floors = max(3, min(6, p.floors or r.choice((3, 4, 4))))
    x0, x1, yf, yb, hp, pd = _frame(p)
    g = r.uniform(4.5, 5.0)
    fh = r.uniform(2.0, 2.5)
    uh = 4.0  # commercial floor-to-floor (slab + false ceiling + services + deep beams), not a flat's 3.0
    z_gf1 = hp + g
    z_up0 = z_gf1 + fh
    zr = z_up0 + (floors - 1) * uh - 0.6
    frame_mat = r.choice(("fr_acp_dark", "fr_acp_dark", "fr_acp_grey"))
    side_mat = r.choice(("fr_acp_grey", "fr_plaster0", "fr_plaster1"))
    core_y = yf + 0.9
    p.box(side_mat, x0, core_y, hp, x1, yb, zr)
    _forecourt(p, yf - pd)
    # podium + stairs at the entrance
    door_x = r.uniform(x0 + 3.0, x1 - 3.0)
    sw = r.uniform(2.6, 4.2)
    _podium(p, x0, x1, yf - pd, core_y, hp, [(door_x - sw / 2, door_x + sw / 2)], edge=r.choice(("glass", "planter")))
    # glass entrance canopy on steel tie rods over the flight
    cz = hp + 3.4
    p.box("fr_steel", door_x - sw / 2 - 0.2, yf - pd - 0.3, cz, door_x + sw / 2 + 0.2, yf - pd - 0.24, cz + 0.08)
    p.k.box("fr_shopglass", door_x - sw / 2 - 0.2, yf - pd - 0.3, cz + 0.08, door_x + sw / 2 + 0.2, yf, cz + 0.1)
    for tx in (door_x - sw / 2, door_x + sw / 2):
        _tube(p, "fr_steel", (tx, yf - pd - 0.25, cz + 0.1), (tx, yf - 0.46, cz + 1.2), 0.016, segs=6)
    # pilasters framing the whole facade
    pil = 0.45
    p.box(frame_mat, x0, yf - 0.25, hp, x0 + pil, core_y, zr + 1.1)
    p.box(frame_mat, x1 - pil, yf - 0.25, hp, x1, core_y, zr + 1.1)
    # ground-floor shop(s)
    wide = x1 - x0 > 11.5
    s0 = p.shop(0)
    kind0 = _kind(s0)
    if wide:
        s1 = p.shop(1)
        xm = x0 + (x1 - x0) * r.uniform(0.5, 0.62)
        _storefront(p, x0 + pil, xm - 0.2, hp, z_gf1, yf, kind0, door=door_x < xm)
        _storefront(p, xm + 0.2, x1 - pil, hp, z_gf1, yf, _kind(s1), door=door_x >= xm)
        p.box(frame_mat, xm - 0.2, yf - 0.1, hp, xm + 0.2, core_y, z_gf1)
    else:
        _storefront(p, x0 + pil, x1 - pil, hp, z_gf1, yf, kind0)
    # the dominant backlit fascia band
    p.box(frame_mat, x0, yf - 0.45, z_gf1, x1, core_y, z_up0)
    if wide:
        _fascia(p, x0 + pil, xm - 0.1, z_gf1 + 0.15, z_up0 - 0.15, yf - 0.45, s0, depth=0.12, align=0.3,
                mat=frame_mat)
        _fascia(p, xm + 0.1, x1 - pil, z_gf1 + 0.15, z_up0 - 0.15, yf - 0.45, s1, depth=0.12, align=0.5,
                mat=frame_mat)
    else:
        _fascia(p, x0 + pil, x1 - pil, z_gf1 + 0.12, z_up0 - 0.12, yf - 0.45, s0, depth=0.12, mat=frame_mat)
    # curtain wall floors
    vision = r.random() < 0.65
    gx0, gx1 = x0 + pil, x1 - pil
    if vision:
        for f in range(floors - 1):
            za = z_up0 + f * uh
            if HAS_INT2 and r.random() < 0.4:  # a salon / clinic / showroom floor, lit like the shops
                _interior(p, gx0, gx1, za, za + uh - 0.55, yf, r.choice(UPSTAIRS), inset=0.6)
            else:
                _interior(p, gx0, gx1, za, za + uh - 0.55, yf, "office", inset=0.5, key="office")
            p.cards.front("glass", gx0, gx1, za, za + uh - 0.55, yf - 0.01)
    else:
        p.box(r.choice(("fr_glass", "fr_glass", "fr_glass_teal", "fr_glass_bronze")), gx0, yf - 0.02, z_up0, gx1,
              core_y, zr)
    mw = r.uniform(1.25, 1.6)
    n = max(2, round((gx1 - gx0) / mw))
    for i in range(1, n):
        xm = gx0 + (gx1 - gx0) * i / n
        p.box("fr_mullion", xm - 0.035, yf - 0.12, z_up0, xm + 0.035, yf, zr)
    cove = r.random() < 0.5  # warm LED cove under each spandrel: the light bands of the night street
    for f in range(floors):
        za = z_up0 + f * uh - 0.55
        if f == 0:
            continue
        p.box(frame_mat, gx0, yf - 0.16, za, gx1, core_y, min(za + 0.55, zr + 0.6))
        if cove:
            p.box("fr_led_warm", gx0 + 0.05, yf - 0.2, za - 0.02, gx1 - 0.05, yf - 0.15, za + 0.03)
        if f < floors - 1 and r.random() < 0.6:  # a split AC squatting on the spandrel ledge, with its drip
            ax = r.uniform(gx0 + 0.6, gx1 - 0.6)
            ac_unit(p, ax, yf - 0.16, za + 0.56, 0)
            _ac_drip(p, ax, yf - 0.17, za + 0.5)
    if floors >= 3 and r.random() < 0.55:  # a tenant's board hung over the first office floor
        bw_ = (x1 - x0) * r.uniform(0.7, 1.0)
        bx0 = r.uniform(x0, x1 - bw_)
        _upper_board(p, bx0, bx0 + bw_, z_up0 + 0.5, yf - 0.12, p.shop(3, LOUD), h=r.uniform(1.9, 2.4), proud=0.5)
    # glass balustrade on top
    p.box(frame_mat, x0, yf - 0.25, zr, x1, core_y, zr + 0.35)
    p.cards.front("glass", x0 + 0.1, x1 - 0.1, zr + 0.35, zr + 1.35, yf - 0.1)
    _tube(p, "fr_steel", (x0 + 0.1, yf - 0.1, zr + 1.37), (x1 - 0.1, yf - 0.1, zr + 1.37), 0.025)
    if r.random() < 0.5:
        sx, rot = (x0, -90) if r.random() < 0.5 else (x1, 90)
        ph = min(zr - z_gf1, 9.0)
        pw = ph / 1.5
        with p.k.at(sx, core_y + 0.6 + pw / 2, rot):
            p.box("fr_ms_black", -pw / 2 - 0.08, -0.12, z_gf1 - 0.08, pw / 2 + 0.08, 0.0, z_gf1 + ph + 0.08)
            p.cards.front("art", -pw / 2, pw / 2, z_gf1, z_gf1 + ph, -0.125, poster_uv((p.seed + 2) % 4))
            for lx in (-pw / 3, pw / 3):
                _tube(p, "fr_ms_black", (lx, -0.12, z_gf1 + ph + 0.08), (lx, -0.9, z_gf1 + ph + 0.4), 0.02, segs=5)
                p.box("fr_led_cool", lx - 0.2, -1.05, z_gf1 + ph + 0.3, lx + 0.2, -0.8, z_gf1 + ph + 0.42)
    _roof(p, x0, x1, core_y, yb, zr + 0.35, mat=side_mat, front_parapet=False)
    _side_details(p, x0, x1, core_y, yb, hp, zr)
    _maybe_side_ad(p, x0, x1, core_y, yb, hp, zr, prob=0.35)
    _cables(p, x0, x1, yf - 0.45, z_gf1 + 0.2)
    for _ in range(r.randint(1, 3)):
        ac_unit(p, r.choice((x0, x1)), r.uniform(core_y + 1, yb - 1), r.uniform(z_up0, zr - 1),
                -90 if r.random() < 0.5 else 90)
    # weathering: run-off down the pilasters and spandrels, splash-back on the podium
    for px0 in (x0, x1 - pil):
        _grime(p, px0, px0 + pil, hp, zr + 1.1, yf - 0.25, GR_STREAK, tile=5.0)
    if vision:  # dusty, water-stained curtain glass: patches over every office floor
        for f in range(floors - 1):
            za = z_up0 + f * uh
            _grime(p, gx0, gx1, za, za + uh - 0.55, yf - 0.03, GR_PATCH, tile=3.2, prob=0.85)
            _grime(p, gx0, gx1, za, za + 1.4, yf - 0.035, GR_DUST, tile=3.6, prob=0.7)
    _grime(p, x0, x1, z_gf1, z_up0, yf - 0.46, GR_STREAK, tile=3.0, prob=0.9)  # fascia band run-off
    for f in range(1, floors):
        _grime(p, gx0, gx1, z_up0 + f * uh - 1.5, z_up0 + f * uh - 0.55, yf - 0.02, GR_STREAK, prob=0.8)
        _grime(p, gx0, gx1, z_up0 + f * uh - 0.55, z_up0 + f * uh, yf - 0.17, GR_STREAK, tile=2.4, prob=0.8)
    _grime(p, x0, x1, 0.0, hp, yf - pd, GR_DUST)
    top = zr + 1.4
    if r.random() < 0.7:  # big backlit brand crown on the roof edge
        top = max(top, _crown_sign(p, x0, x1, zr + 0.35, zr + 1.5, core_y - 0.2, p.shop(2, LOUD)))
    return top, (x0, x1, core_y, yb)


def _panel_grid(p, x0, x1, z0, z1, y, mat, pw=1.2, ph=0.9, gap=0.025):
    p.box("fr_acp_joint", x0, y, z0, x1, y + 0.05, z1)
    nx = max(1, round((x1 - x0) / pw))
    nz = max(1, round((z1 - z0) / ph))
    w = (x1 - x0) / nx
    h = (z1 - z0) / nz
    for i in range(nx):
        for j in range(nz):
            p.box(mat, x0 + i * w + gap / 2, y - 0.04, z0 + j * h + gap / 2, x0 + (i + 1) * w - gap / 2, y,
                  z0 + (j + 1) * h - gap / 2)


def _pylon(p, x, y, h, rot, n_panels=5):
    """Vertical tenant pylon: stacked backlit panels on both faces, cap and base."""
    w = 1.35
    pw = w - 0.16
    ph = pw / PYLON_ASPECT
    with p.k.at(x, y, rot):
        p.box("fr_acp_dark", -w / 2, -0.22, 0.0, w / 2, 0.22, h)
        p.box("fr_granite_dark", -w / 2 - 0.1, -0.32, 0.0, w / 2 + 0.1, 0.32, 0.35)
        p.box("fr_acp_silver", -w / 2 - 0.04, -0.26, h, w / 2 + 0.04, 0.26, h + 0.18)
        z = h - 0.35 - ph
        picks = [PYLON_SHOPS[(p.seed * 7 + i * 3) % len(PYLON_SHOPS)] for i in range(n_panels)]
        for i, shop in enumerate(picks):
            rect = pylon_uv(PYLON_SHOPS.index(shop))
            za = z - i * (ph + 0.06)
            if za < 0.5:
                break
            p.cards.front("signs", -pw / 2, pw / 2, za, za + ph, -0.225, rect)
            p.cards.quad("signs", [(pw / 2, 0.225, za), (-pw / 2, 0.225, za), (-pw / 2, 0.225, za + ph),
                                   (pw / 2, 0.225, za + ph)], rect)


def _acp_showroom(p):
    r = p.r
    floors = 3 if not p.floors else max(3, min(6, p.floors))
    x0, x1, yf, yb, hp, pd = _frame(p, setback_extra=(1.0, 2.4))
    double = r.uniform(6.8, 7.6)
    top = r.uniform(3.9, 4.2) * (floors - 2) + 1.8
    zg = hp + double
    zr = zg + top
    brand = r.choices(list(ACP_WEIGHTS), list(ACP_WEIGHTS.values()))[0]
    clad = f"fr_acp_{brand}"
    core_y = yf + 0.9
    p.box("fr_acp_grey", x0, core_y, hp, x1, yb, zr)
    _forecourt(p, yf - pd)
    door_x = r.uniform(x0 + 2.8, x1 - 2.8)
    sw = r.uniform(2.4, 3.6)
    _podium(p, x0, x1, yf - pd, core_y, hp, [(door_x - sw / 2, door_x + sw / 2)], edge="glass")
    s0 = p.shop(0)
    kind = _kind(s0)
    # side piers in cladding
    pier = r.uniform(0.6, 1.4)
    left_pier = r.random() < 0.5
    ax0 = x0 + (pier if left_pier else 0.35)
    ax1 = x1 - (0.35 if left_pier else pier)
    p.box(clad, x0, yf - 0.2, hp, ax0, core_y, zr)
    p.box(clad, ax1, yf - 0.2, hp, x1, core_y, zr)
    # double-height glass: ground floor + mezzanine, mezzanine slab edge behind glass
    z_mz = hp + r.uniform(3.6, 4.0)
    _storefront(p, ax0, ax1, hp, z_mz - 0.25, yf, kind, mull=2.2)
    _interior(p, ax0, ax1, z_mz + 0.1, zg - 0.1, yf, kind, inset=0.85)
    p.box("fr_acp_dark", ax0, yf + 0.02, z_mz - 0.25, ax1, yf + 0.88, z_mz + 0.1)
    w = ax1 - ax0
    n = max(1, round(w / 2.2))
    for i in range(n + 1):
        xm = ax0 + w * i / n
        p.box("fr_mullion", xm - 0.035, yf - 0.06, z_mz - 0.25, xm + 0.035, yf + 0.04, zg)
    p.box("fr_mullion", ax0, yf - 0.06, zg - 0.1, ax1, yf + 0.04, zg)
    p.cards.front("glass", ax0, ax1, z_mz - 0.25, zg, yf - 0.01)
    # entrance canopy over the door
    p.box("fr_acp_silver", door_x - 1.7, yf - 1.3, hp + 3.05, door_x + 1.7, yf, hp + 3.25)
    p.box("fr_led_warm", door_x - 1.5, yf - 1.2, hp + 3.03, door_x + 1.5, yf - 1.1, hp + 3.05)
    # cladding field above with the sign and a strip window
    _panel_grid(p, x0, x1, zg, zr, yf - 0.2, clad)
    sign_h = min(2.2, (zr - zg) * 0.42)
    _fascia(p, ax0 + 0.2, ax1 - 0.2, zg + 0.25, zg + 0.25 + sign_h, yf - 0.24, s0, depth=0.1,
            align=0.5)
    if zr - zg > 3.0:
        zw = zg + 0.25 + sign_h + 0.4
        p.box("fr_glass", ax0 + 0.3, yf - 0.26, zw, ax1 - 0.3, yf - 0.2, min(zw + 1.3, zr - 0.3))
        for i in range(1, max(2, round(w / 1.5))):
            xm = ax0 + 0.3 + (w - 0.6) * i / max(2, round(w / 1.5))
            p.box("fr_mullion", xm - 0.03, yf - 0.3, zw, xm + 0.03, yf - 0.24, min(zw + 1.3, zr - 0.3))
    # accent fin
    fx = ax0 - 0.1 if left_pier else ax1 + 0.1
    p.box("fr_acp_dark", fx - 0.12, yf - 0.9, hp + 0.3, fx + 0.12, yf - 0.2, zr + 0.8)
    # pylon sign in the forecourt corner
    px = x1 - 1.2 if door_x < 0 else x0 + 1.2
    _pylon(p, px, p.front + 0.9, r.uniform(5.5, 7.0), r.uniform(-12, 12))
    _roof(p, x0, x1, yf - 0.2, yb, zr, mat="fr_acp_grey")
    _side_details(p, x0, x1, core_y, yb, hp, zr)
    _maybe_side_ad(p, x0, x1, core_y, yb, hp, zr)
    _cables(p, x0, x1, yf - 0.25, hp + 3.6)
    # weathering: parapet run-off over the cladding, dirty piers, splash-back on the podium
    _grime(p, x0, x1, max(zg, zr - 2.6), zr + 0.9, yf - 0.24, GR_STREAK)
    _grime(p, x0, ax0, hp, zr, yf - 0.2, GR_STREAK, tile=4.0)
    _grime(p, x0, x1, zg, max(zg + 0.5, zr - 2.6), yf - 0.245, GR_STREAK, tile=3.0, prob=0.75)
    _grime(p, x0, x1, zg, zr, yf - 0.246, GR_PATCH, tile=4.0, prob=0.5)
    _grime(p, ax1, x1, hp, zr, yf - 0.2, GR_STREAK, tile=4.0)
    _grime(p, x0, x1, 0.0, hp, yf - pd, GR_DUST)
    _grime(p, x0, x1, hp, hp + 0.9, yf - 0.2, GR_DUST, prob=0.6)
    top = zr + 1.0
    if floors >= 4 and r.random() < 0.6:
        top = max(top, _crown_sign(p, x0, x1, zr, zr + 1.2, yf - 0.05, s0 if s0 in LOUD else p.shop(2, LOUD)))
    return top, (x0, x1, core_y, yb)


def _mixed_commercial(p):
    r = p.r
    floors = 4 if not p.floors else max(3, min(6, p.floors))
    x0, x1, yf, yb, hp, pd = _frame(p, setback_extra=(0.3, 1.0))
    old = r.random() < 0.6  # a 1980s RCC block: faded paint, deep balconies, shutters, heavy staining
    hp = min(hp, (1 if old else 3) * STEP_RISE + 0.01)
    g = r.uniform(4.7, 5.0) if not old else r.uniform(4.2, 4.6)
    fh = 3.9 if not old else r.uniform(3.65, 3.8)  # ~3.9 m commercial floors: ref_09's G+3 fills the frame
    zr = hp + g + (floors - 1) * fh
    wall = f"fr_plaster{r.randrange(len(PLASTERS))}" if not old else f"fr_old{r.randrange(len(OLD_PLASTERS))}"
    band = r.choice(("fr_trim", "fr_band"))
    core_y = yf + 0.9
    p.box(wall, x0, core_y, hp, x1, yb, zr)
    _forecourt(p, yf - pd)
    # ground floor: 2–3 shop units between piers, continuous low podium with a long flight
    units = 2 if x1 - x0 < 11 else 3
    uw = (x1 - x0) / units
    pier = 0.35
    stair_spans = []
    for u in range(units):
        ux0 = x0 + u * uw + (pier if u == 0 else pier / 2)
        ux1 = x0 + (u + 1) * uw - (pier if u == units - 1 else pier / 2)
        c = (ux0 + ux1) / 2
        stair_spans.append((c - min(1.6, (ux1 - ux0) / 2 - 0.2), c + min(1.6, (ux1 - ux0) / 2 - 0.2)))
    _podium(p, x0, x1, yf - pd, core_y, hp, stair_spans, edge="planter")
    for u in range(units + 1):
        px = x0 + u * uw
        p.box(wall, px - pier / 2 if 0 < u < units else (px if u == 0 else px - pier), yf - 0.05, hp,
              px + pier / 2 if 0 < u < units else (px + pier if u == 0 else px), core_y, hp + g)
    shop_top = hp + min(3.05, g - 1.55)  # leaves a 1.3-1.6 m fascia: ~0.5 m letters, as on the road
    for u in range(units):
        ux0 = x0 + u * uw + (pier if u == 0 else pier / 2)
        ux1 = x0 + (u + 1) * uw - (pier if u == units - 1 else pier / 2)
        s = p.shop(u)
        kind = _kind(s)
        mode = r.choices(("open", "half", "closed"), (0.6, 0.25, 0.15) if not old else (0.45, 0.35, 0.2))[0]
        if mode == "closed":
            _interior(p, ux0, ux1, hp, shop_top, yf, kind)
            _shutter(p, ux0, ux1, hp, shop_top, yf - 0.02, open_frac=0.0)
        else:
            _storefront(p, ux0, ux1, hp, shop_top, yf, kind, mull=r.uniform(1.4, 2.2))
            _shutter(p, ux0, ux1, hp, shop_top, yf - 0.02, open_frac=0.72 if mode == "half" else 1.0)
        _fascia(p, ux0 - 0.05, ux1 + 0.05, shop_top + 0.32, max(shop_top + 0.75, hp + g - 0.12), yf, s, depth=0.32)
        if SHOPS[s]["cat"] in ("cafe", "bakery") or r.random() < 0.25:
            _awning(p, ux0 + 0.1, ux1 - 0.1, yf - 0.34, shop_top + 0.28, colour=r.randrange(len(AWNINGS)))
    p.box(wall, x0, yf - 0.05, shop_top, x1, core_y, hp + g)
    for u in range(units + 1):  # warm up-lighters on the piers: the 2700 K wash the road has at night
        if r.random() < 0.6:
            sx = min(max(x0 + u * uw, x0 + 0.18), x1 - 0.18)
            p.box("fr_led_warm", sx - 0.08, yf - 0.2, hp + 2.3, sx + 0.08, yf - 0.05, hp + 2.42)
    # upper floors: bays of windows / balconies with chajjas and slab bands
    bays = max(2, round((x1 - x0) / r.uniform(3.2, 4.2)))
    bw = (x1 - x0) / bays
    poster_bay = r.randrange(bays) if r.random() < 0.45 and floors >= 3 else None
    office_floor = 1 if r.random() < 0.8 else None
    tinted = r.random() < 0.6
    for f in range(1, floors):
        zf = hp + g + (f - 1) * fh
        p.box(band, x0 - 0.05, yf - 0.12, zf - 0.18, x1 + 0.05, core_y, zf + 0.05)
        p.box(wall, x0, yf, zf + 2.55, x1, core_y, zf + fh - 0.18)
        for bi in range(bays):
            bx0 = x0 + bi * bw
            bx1 = bx0 + bw
            ox0, ox1 = bx0 + 0.45, bx1 - 0.45
            p.box(wall, bx0, yf, zf, ox0, core_y, zf + 2.55)
            p.box(wall, ox1, yf, zf, bx1, core_y, zf + 2.55)
            kind = "office" if (f == office_floor or r.random() < 0.5) else (r.choice(UPSTAIRS) if HAS_INT2 else "boutique")
            balcony = r.random() < (0.3 if not old else 0.65) and bi != poster_bay
            if balcony:
                if kind == "office":
                    _interior(p, ox0, ox1, zf, zf + 2.5, yf + 0.15, "office", inset=0.4, key="office")
                else:  # a salon / clinic / shop upstairs: lit like the shops below (the night street's upper glow)
                    _interior(p, ox0, ox1, zf, zf + 2.5, yf + 0.15, kind, inset=0.5)
                p.box(band, bx0 + 0.15, yf - 1.0, zf - 0.15, bx1 - 0.15, yf, zf)
                if not old and r.random() < 0.55:  # newer blocks: frameless glass balustrade on a steel shoe
                    p.box("fr_steel_grey", bx0 + 0.15, yf - 1.0, zf, bx1 - 0.15, yf - 0.9, zf + 0.1)
                    p.cards.front("glass", bx0 + 0.18, bx1 - 0.18, zf + 0.1, zf + 1.05, yf - 0.97)
                    _tube(p, "fr_steel", (bx0 + 0.18, yf - 0.95, zf + 1.07), (bx1 - 0.18, yf - 0.95, zf + 1.07), 0.022)
                elif r.random() < 0.5:
                    _ms_railing(p, bx0 + 0.15, bx1 - 0.15, yf - 0.97, zf)
                    for sx in (bx0 + 0.17, bx1 - 0.17):
                        p.box("fr_ms_black", sx - 0.012, yf - 0.97, zf + 0.96, sx + 0.012, yf, zf + 1.0)
                else:
                    p.box(wall, bx0 + 0.15, yf - 1.0, zf, bx1 - 0.15, yf - 0.88, zf + 1.0)
                    p.box(wall, bx0 + 0.15, yf - 1.0, zf, bx0 + 0.27, yf, zf + 1.0)
                    p.box(wall, bx1 - 0.27, yf - 1.0, zf, bx1 - 0.15, yf, zf + 1.0)
                if r.random() < 0.5:
                    ac_unit(p, bx0 + 0.75, yf - 0.9 + 0.3, zf + 0.02, 0)
                _grime(p, bx0 + 0.15, bx1 - 0.15, zf - 1.1, zf - 0.15, yf, GR_STREAK, prob=0.6)
            else:
                p.box(wall, ox0, yf, zf, ox1, core_y, zf + 0.9)
                if kind == "office" or not tinted:
                    _interior(p, ox0, ox1, zf + 0.9, zf + 2.5, yf + 0.15, "office", inset=0.35, key="office")
                    p.cards.front("glass", ox0, ox1, zf + 0.9, zf + 2.5, yf + 0.14)
                elif r.random() < 0.6:  # upstairs tenant with its lights on
                    _interior(p, ox0, ox1, zf + 0.9, zf + 2.5, yf + 0.15, kind, inset=0.45)
                    p.cards.front("glass", ox0, ox1, zf + 0.9, zf + 2.5, yf + 0.14)
                else:
                    p.box("fr_win_dark", ox0, yf + 0.14, zf + 0.9, ox1, yf + 0.2, zf + 2.5)
                p.box("fr_teak" if r.random() < 0.4 else "fr_trim", (ox0 + ox1) / 2 - 0.03, yf + 0.1, zf + 0.9,
                      (ox0 + ox1) / 2 + 0.03, yf + 0.16, zf + 2.5)
                p.box(band, ox0 - 0.1, yf - 0.1, zf + 0.84, ox1 + 0.1, yf + 0.05, zf + 0.92)
                if r.random() < 0.3:
                    for gi in range(1, int((ox1 - ox0) / 0.22)):
                        gx = ox0 + gi * 0.22
                        p.box("fr_ms_black", gx - 0.01, yf + 0.02, zf + 0.92, gx + 0.01, yf + 0.05, zf + 2.5)
                if r.random() < 0.85:
                    ax = r.choice((ox0 + 0.5, ox1 - 0.5))
                    ac_unit(p, ax, yf, zf + 0.15, 0)
                    _ac_drip(p, ax, yf, zf + 0.1)
                _grime(p, ox0 - 0.1, ox1 + 0.1, zf - 0.6, zf + 0.84, yf, GR_STREAK, prob=0.7)
            # chajja sunshade over the opening
            p.box(band, ox0 - 0.25, yf - 0.55, zf + 2.58, ox1 + 0.25, yf, zf + 2.66)
    if office_floor and floors > 1:
        zf = hp + g + 0.05
        o = OFFICES[(p.seed * 5) % len(OFFICES)]
        _sign_panel(p, r.uniform(x0 + 2.4, x1 - 2.4), zf + 2.72, yf - 0.56, o, h=0.52, depth=0.08)
    # more tenants upstairs: a clinic / tuition / salon board over a chajja on most floors
    for f in range(2, floors):
        if r.random() < 0.65:
            zf = hp + g + (f - 1) * fh
            pool = OFFICES if r.random() < 0.5 else RETAIL
            t = pool[(p.seed * 11 + f * 17) % len(pool)]
            hh = r.uniform(0.42, 0.5)
            ww = hh * SIGN_ASPECT
            if x1 - x0 > ww + 0.6:
                _sign_panel(p, r.uniform(x0 + ww / 2 + 0.2, x1 - ww / 2 - 0.2), zf + 2.7, yf - 0.02, t, h=hh, depth=0.06)
    boarded = floors >= 3 and poster_bay is None and r.random() < 0.85
    if boarded:  # a big name board over one upper floor's windows (ref_09: red-and-yellow, the whole top floor)
        f = r.choice((1, floors - 1, floors - 1)) if floors >= 4 else r.choice((1, floors - 1))
        zf = hp + g + (f - 1) * fh
        bw_ = (x1 - x0) * r.uniform(0.85, 1.0)
        bx0 = r.uniform(x0, x1 - bw_)
        pool = HOARD if r.random() < 0.6 else LOUD
        _upper_board(p, bx0, bx0 + bw_, zf + 0.2, yf - 0.12, p.shop(4, pool), h=min(fh - 0.25, r.uniform(2.9, 3.6)),
                     proud=1.12)
    if floors >= 3 and not boarded and r.random() < 0.55:  # projecting blade sign on an end pier
        bx, rot = (x0 + 0.15, 90) if r.random() < 0.5 else (x1 - 0.15, 90)
        _blade_sign(p, bx, yf - 0.8, hp + g + 0.2, min(zr - 0.3, hp + g + 0.2 + r.uniform(3.2, 5.5)), rot)
    if poster_bay is not None:
        bx0 = x0 + poster_bay * bw + 0.1
        bx1 = bx0 + bw - 0.2
        za = hp + g + 0.2
        ph = min((bx1 - bx0) * 1.5, (floors - 1) * fh - 0.6)
        pw = ph / 1.5
        cx = (bx0 + bx1) / 2
        p.box("fr_ms_black", cx - pw / 2 - 0.08, yf - 0.75, za - 0.08, cx + pw / 2 + 0.08, yf - 0.65, za + ph + 0.08)
        p.cards.front("art", cx - pw / 2, cx + pw / 2, za, za + ph, yf - 0.76, poster_uv(p.seed % 4))
    elif not boarded and r.random() < 0.6 and floors >= 3:
        # horizontal lit hoarding across the top floor: a product ad, or a fashion flex with faces
        zf = hp + g + (floors - 2) * fh
        hw = min(x1 - x0 - 0.8, 3.3 * 2.67)
        hh = hw / 2.67
        cx = (x0 + x1) / 2
        faces = r.random() < 0.45
        if faces:
            hh = min(fh + 0.4, hw / 1.8)
        p.box("fr_ms_black", cx - hw / 2 - 0.1, yf - 0.8, zf - 0.1, cx + hw / 2 + 0.1, yf - 0.7, zf + hh + 0.1)
        if faces:
            _fashion_flex(p, cx - hw / 2, cx + hw / 2, zf, zf + hh, yf - 0.81)
        else:
            p.cards.front("art", cx - hw / 2, cx + hw / 2, zf, zf + hh, yf - 0.81, billboard_uv(p.seed % 4))
        for lx in (cx - hw / 3, cx, cx + hw / 3):
            _tube(p, "fr_ms_black", (lx, yf - 0.8, zf + hh + 0.1), (lx, yf - 1.6, zf + hh + 0.4), 0.02, segs=5)
            p.box("fr_led_cool", lx - 0.2, yf - 1.75, zf + hh + 0.3, lx + 0.2, yf - 1.5, zf + hh + 0.42)
    for dx in (x0 + 0.12, x1 - 0.12):
        if r.random() < 0.7:
            _tube(p, "fr_band", (dx, yf - 0.14, hp + g), (dx, yf - 0.14, zr + 0.3), 0.055, segs=6)
            _tube(p, "fr_band", (dx, yf - 0.14, hp + g), (dx, yf - 0.5, hp + g - 0.3), 0.055, segs=6)
    _roof(p, x0, x1, yf - 0.12, yb, zr, mat=wall)
    _side_details(p, x0, x1, core_y, yb, hp, zr)
    _maybe_side_ad(p, x0, x1, core_y, yb, hp, zr, prob=0.45)
    _cables(p, x0, x1, yf - 0.12, hp + g + 0.25)
    # weathering: parapet run-off, stained ground-floor piers, splash-back on the podium
    _grime(p, x0, x1, zr, zr + 0.9, yf - 0.12, GR_STREAK)
    _grime(p, x0, x1, zr - 1.6, zr - 0.2, yf, GR_STREAK, prob=0.8)
    _grime(p, x0, x1, 0.0, hp, yf - pd, GR_DUST)
    _grime(p, x0, x1, hp, hp + 1.1, yf - 0.05, GR_DUST, prob=0.8)
    _grime(p, x0, x1, shop_top, hp + g, yf - 0.05, GR_PATCH, prob=0.35)
    if not old:  # even the newer blocks carry a monsoon or two of run-off under each slab band
        for f in range(1, floors):
            zf = hp + g + (f - 1) * fh
            _grime(p, x0, x1, zf - 1.0, zf - 0.1, yf - 0.13, GR_STREAK, tile=3.0, prob=0.6)
    if old:  # decades of monsoon: run-off down every floor, damp patches, a dark plinth
        for f in range(1, floors):
            zf = hp + g + (f - 1) * fh
            _grime(p, x0, x1, zf - 1.4, zf + 0.1, yf - 0.13, GR_STREAK, tile=2.2)
            _grime(p, x0, x1, zf + 0.2, zf + 2.0, yf - 0.01, GR_PATCH, tile=3.5, prob=0.7)
        _grime(p, x0, x1, hp, hp + 1.6, yf - 0.06, GR_DUST, tile=2.0)
    return zr + 1.0, (x0, x1, core_y, yb)


def _hip_roof(p, x0, x1, y0, y1, z, pitch=24.0, over=0.65, mat="fr_roof_tiles"):
    k = p.k
    x0, x1, y0, y1 = x0 - over, x1 + over, y0 - over, y1 + over
    w, d = x1 - x0, y1 - y0
    run = min(w, d) / 2
    rise = run * math.tan(math.radians(pitch))
    m = k.xf()
    bm = k.bm_for(mat)
    yc = (y0 + y1) / 2
    xc = (x0 + x1) / 2
    if w >= d:
        r0 = (x0 + run, yc, z + rise)
        r1 = (x1 - run, yc, z + rise)
    else:
        r0 = (xc, y0 + run, z + rise)
        r1 = (xc, y1 - run, z + rise)
    e = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    v = [bm.verts.new(m @ Vector(c)) for c in (*e, r0, r1)]
    if w >= d:
        faces = [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)]
    else:
        faces = [(0, 1, 4), (2, 3, 5), (1, 2, 5, 4), (3, 0, 4, 5)]
    for f in faces:
        bm.faces.new([v[i] for i in f])
    bm.faces.new([v[3], v[2], v[1], v[0]])
    k.segment("fr_roof_ridge", Vector(r0) + Vector((0, 0, 0.03)), Vector(r1) + Vector((0, 0, 0.03)), 0.16, 0.12)
    for ci, ri in ((0, r0), (1, r1), (2, r1), (3, r0)):
        k.segment("fr_roof_ridge", Vector(e[ci]) + Vector((0, 0, 0.03)), Vector(ri) + Vector((0, 0, 0.03)), 0.14, 0.1)
    # eave fascia board
    t = 0.05
    p.box("fr_teak", x0, y0 - t, z - 0.22, x1, y0, z)
    p.box("fr_teak", x0, y1, z - 0.22, x1, y1 + t, z)
    p.box("fr_teak", x0 - t, y0, z - 0.22, x0, y1, z)
    p.box("fr_teak", x1, y0, z - 0.22, x1 + t, y1, z)
    return rise


def _arched_window(p, x0, x1, z0, z1, y, frame="fr_teak", lit=False):
    """Tall window with a semicircular head, wooden frame, sill and hood."""
    k = p.k
    w = x1 - x0
    rr = w / 2
    zs = z1 - rr
    pts = [(x0, z0), (x1, z0), (x1, zs)]
    for i in range(1, 8):
        a = i * math.pi / 8
        pts.append(((x0 + x1) / 2 + rr * math.cos(a), zs + rr * math.sin(a)))
    pts.append((x0, zs))
    m = k.xf()
    bm = k.bm_for("fr_win_dark" if not lit else "fr_int_wall")
    bm.faces.new([bm.verts.new(m @ Vector((px, y - 0.02, pz))) for px, pz in pts])
    p.box(frame, x0 - 0.08, y - 0.08, z0 - 0.08, x0, y, zs)
    p.box(frame, x1, y - 0.08, z0 - 0.08, x1 + 0.08, y, zs)
    p.box(frame, (x0 + x1) / 2 - 0.03, y - 0.06, z0, (x0 + x1) / 2 + 0.03, y, zs + rr * 0.9)
    p.box(frame, x0, y - 0.06, zs - 0.03, x1, y, zs + 0.03)
    for i in range(8):
        a0, a1 = i * math.pi / 8, (i + 1) * math.pi / 8
        c = Vector(((x0 + x1) / 2, y - 0.04, zs))
        k.segment(frame, c + Vector((rr * math.cos(a0), 0, rr * math.sin(a0))) * 1.0,
                  c + Vector((rr * math.cos(a1), 0, rr * math.sin(a1))), 0.08, 0.08)
    p.box("fr_trim", x0 - 0.15, y - 0.16, z0 - 0.14, x1 + 0.15, y, z0 - 0.06)


def _converted_bungalow(p):
    r, k = p.r, p.k
    floors = 2 if not p.floors else max(1, min(2, p.floors))
    wall = r.choice(("fr_plaster0", "fr_plaster0", "fr_plaster1", "fr_trim"))
    frame = r.choice(("fr_teak", "fr_wood", "fr_acp_teal"))
    y_wall = p.front + 0.12
    side = r.uniform(1.0, 1.8)
    x0, x1 = -p.w / 2 + side, p.w / 2 - side
    setback = r.uniform(6.2, 7.6)
    yf = p.front + setback
    yb = min(p.d / 2 - 1.0, yf + r.uniform(10.0, 12.5))
    plinth = 4 * STEP_RISE
    g, ff = 3.3, 3.1
    z1 = plinth + g
    zr = z1 + (ff if floors == 2 else 0)
    # forecourt behind the compound wall: paved for valet parking (the lawns went long ago), a hedge strip along
    # the wall and a scrap of grass by the house
    p.box("fr_forecourt", -p.w / 2, y_wall + 0.12, 0.0, p.w / 2, yf, 0.03)
    p.box("fr_soil", -p.w / 2 + 0.25, y_wall + 0.12, 0.0, p.w / 2 - 0.25, y_wall + 0.9, 0.06)
    p.box("fr_lawn", x0, yf - 3.4, 0.0, x1, yf - 2.6, 0.035)
    gate_w = 3.2
    gx = r.uniform(-p.w / 2 + 2.5, p.w / 2 - 2.5 - gate_w)
    cw = 1.25
    for a, b in ((-p.w / 2, gx), (gx + gate_w, p.w / 2)):
        if b - a > 0.2:
            p.box(wall, a, y_wall - 0.12, 0.0, b, y_wall + 0.12, cw)
            p.box("fr_band", a - 0.02, y_wall - 0.16, cw, b + 0.02, y_wall + 0.16, cw + 0.08)
    for sx in (-p.w / 2 + 0.12, p.w / 2 - 0.12):
        p.box(wall, sx - 0.12, y_wall, 0.0, sx + 0.12, yf - 0.4, cw)
    for px in (gx - 0.25, gx + gate_w + 0.25):
        p.box(wall, px - 0.25, y_wall - 0.25, 0.0, px + 0.25, y_wall + 0.25, 1.75)
        p.box("fr_band", px - 0.31, y_wall - 0.31, 1.75, px + 0.31, y_wall + 0.31, 1.87)
        p.k.sphere("fr_band", px, y_wall, 1.97, 0.12, segs=8, rings=4)
    # black MS gate, one leaf ajar
    p.box("fr_ms_black", gx, y_wall - 0.03, 0.08, gx + gate_w * 0.5, y_wall + 0.03, 0.14)
    p.box("fr_ms_black", gx, y_wall - 0.03, 1.35, gx + gate_w * 0.5, y_wall + 0.03, 1.42)
    for i in range(int(gate_w * 0.5 / 0.13) + 1):
        bx = gx + 0.03 + i * 0.13
        p.box("fr_ms_black", bx - 0.012, y_wall - 0.012, 0.05, bx + 0.012, y_wall + 0.012, 1.55)
    with k.at(gx + gate_w, y_wall, 125):
        p.box("fr_ms_black", 0.0, -0.03, 0.08, gate_w * 0.5, 0.03, 0.14)
        p.box("fr_ms_black", 0.0, -0.03, 1.35, gate_w * 0.5, 0.03, 1.42)
        for i in range(int(gate_w * 0.5 / 0.13) + 1):
            bx = 0.03 + i * 0.13
            p.box("fr_ms_black", bx - 0.012, -0.012, 0.05, bx + 0.012, 0.012, 1.55)
    p.box("fr_forecourt", gx, p.front, 0.0, gx + gate_w, yf - 2.2, 0.04)
    # compound-wall sign by the gate
    s0 = p.shop(0, CAFES)
    wx = gx - 1.6 if gx - 1.6 > -p.w / 2 + 1.2 else gx + gate_w + 1.6
    _sign_panel(p, wx, cw + 0.12, y_wall - 0.12, s0, h=0.62, depth=0.06, frame=wall)
    # plinth and sit-out verandah
    p.box("fr_granite_dark", x0 - 0.1, yf - 2.6, 0.0, x1 + 0.1, yb, plinth - 0.03)
    p.box("fr_red_oxide", x0, yf - 2.6, plinth - 0.03, x1, yf, plinth)
    so0 = x0 + r.uniform(0.0, 0.5)
    so1 = so0 + (x1 - x0) * r.uniform(0.5, 0.62)
    stx = (so0 + so1) / 2
    _flight(p, stx - 1.1, stx + 1.1, yf - 2.6, plinth, 4)
    p.box("fr_granite", stx - 1.1, yf - 2.2 - 4 * TREAD, 0.0, stx + 1.1, yf - 2.2, 0.03)
    p.box("fr_forecourt", stx - 0.7, yf - 2.6 - 4 * TREAD, 0.0, stx + 0.7, yf - 2.6 - 4 * TREAD + 0.01, 0.04)
    col_n = 3 if so1 - so0 > 5 else 2
    for i in range(col_n):
        cx = so0 + 0.2 + i * (so1 - so0 - 0.4) / (col_n - 1)
        k.cyl(wall, cx, yf - 2.35, plinth, 0.16, g - 0.3, segs=10)
        p.box(wall, cx - 0.22, yf - 2.57, plinth, cx + 0.22, yf - 2.13, plinth + 0.2)
    # house body (set back behind the café glazing so its interior reads)
    cafe_x0, cafe_x1 = x0 + 0.5, min(x1 - 1.6, so1 + 1.5)
    inset = 1.4
    p.box(wall, x0, yf + inset + 0.05, plinth, x1, yb, zr)
    p.box(wall, x0, yf, plinth, cafe_x0, yf + inset + 0.05, z1)
    p.box(wall, cafe_x1, yf, plinth, x1, yf + inset + 0.05, z1)
    p.box(wall, x0, yf, z1 - 0.45, x1, yf + inset + 0.05, zr)
    p.box("fr_trim", x0 - 0.06, yf - 0.06, z1 - 0.12, x1 + 0.06, yb + 0.06, z1 + 0.06)
    # café glazing on the ground floor (big warm windows, ref_13)
    kind = _kind(s0)
    _storefront(p, cafe_x0, cafe_x1, plinth + 0.35, z1 - 0.45, yf, kind, door=True, mull=1.5, inset=inset)
    p.box(wall, cafe_x0, yf - 0.02, plinth, cafe_x1, yf + 0.1, plinth + 0.35)
    if x1 - cafe_x1 > 1.4:
        _arched_window(p, cafe_x1 + 0.5, x1 - 0.5, plinth + 0.8, z1 - 0.4, yf, frame)
    ac_unit(p, x1 - 0.7, yf, z1 - 1.0, 0)
    # sit-out roof: sloping tiles or a flat slab with a balustraded balcony above
    tiled = r.random() < 0.55
    if tiled:
        run = 2.6
        drop = 0.7
        ang = math.atan2(drop, run)
        m = Matrix.Translation(((so0 + so1) / 2, yf - run / 2 - 0.1, z1 - 0.15 - drop / 2)) @ Matrix.Rotation(ang, 4, "X")
        k.obox("fr_roof_tiles", m, so1 - so0 + 0.8, math.hypot(run, drop) + 0.3, 0.08)
        p.box("fr_teak", so0 - 0.4, yf - 2.85, z1 - 1.0, so1 + 0.4, yf - 2.75, z1 - 0.8)
        fascia_z0, fascia_z1 = z1 - 1.45, z1 - 1.0
        p.box("fr_teak", so0, yf - 2.55, fascia_z0 - 0.08, so1, yf - 2.15, fascia_z0)
        _fascia(p, so0 + 0.3, so1 - 0.3, fascia_z0, fascia_z1 + 0.05, yf - 2.35, s0, depth=0.12, align=0.5)
    else:
        p.box("fr_trim", so0 - 0.1, yf - 2.75, z1 - 0.25, so1 + 0.1, yf, z1 + 0.05)
        _fascia(p, so0 + 0.2, so1 - 0.2, z1 - 0.95, z1 - 0.3, yf - 2.55, s0, depth=0.14, align=0.5)
        if floors == 2:
            _balustrade(p, so0 - 0.05, so1 + 0.05, yf - 2.62, z1 + 0.05)
    # awning over the café glass not under the sit-out
    if cafe_x1 > so1 + 0.3:
        _awning(p, so1 + 0.1, cafe_x1, yf, z1 - 0.3, depth=1.0, colour=r.randrange(len(AWNINGS)))
    # first floor windows and balcony
    if floors == 2:
        nw = max(2, int((x1 - x0) / 2.6))
        for i in range(nw):
            wx0 = x0 + (i + 0.5) * (x1 - x0) / nw - 0.55
            _arched_window(p, wx0, wx0 + 1.1, z1 + 0.75, zr - 0.35, yf, frame)
            p.box("fr_trim", wx0 - 0.3, yf - 0.45, zr - 0.3, wx0 + 1.4, yf, zr - 0.22)
        p.box("fr_trim", x0 - 0.05, yf - 0.1, zr - 0.15, x1 + 0.05, yb + 0.1, zr)
    top = zr
    if tiled or r.random() < 0.5:
        top = zr + _hip_roof(p, x0, x1, yf, yb, zr)
    else:
        _balustrade(p, x0 + 0.1, x1 - 0.1, yf + 0.12, zr)
        p.box("fr_roof_slab", x0, yf, zr - 0.02, x1, yb, zr + 0.02)
        _tank(p, x1 - 1.4, yb - 1.8, zr + 0.02)
        top = zr + 1.2
    # garden: bushes, bougainvillea on the wall, café tables with umbrellas
    for _ in range(r.randint(5, 8)):
        bx = r.uniform(-p.w / 2 + 0.7, p.w / 2 - 0.7)
        if gx - 0.3 < bx < gx + gate_w + 0.3:
            continue
        _bush(p, bx, y_wall + r.uniform(0.5, 1.0), 0.0, r.uniform(0.4, 0.65),
              r.choice(("fr_bush", "fr_bush_dark", "fr_bougainvillea")))
    for _ in range(r.randint(2, 3)):
        bx = r.uniform(-p.w / 2 + 0.8, p.w / 2 - 0.8)
        if gx - 0.6 < bx < gx + gate_w + 0.6:
            continue
        for j in range(3):
            _bush(p, bx + (j - 1) * 0.55, y_wall + 0.45 + 0.1 * j, 0.55 + 0.25 * (j % 2), r.uniform(0.45, 0.6),
                  "fr_bougainvillea" if j != 1 else "fr_bush_dark")
    for i in range(r.randint(1, 2)):
        tx = r.uniform(-p.w / 2 + 1.8, p.w / 2 - 1.8)
        if abs(tx - (gx + gate_w / 2)) < 2.2:
            tx = -tx if abs(-tx - (gx + gate_w / 2)) >= 2.2 else tx + 2.4
        ty = r.uniform(y_wall + 2.2, yf - 3.2)
        col = r.randrange(len(AWNINGS))
        k.cyl("fr_ms_black", tx, ty, 0.0, 0.03, 2.3, segs=6)
        k.cone(f"fr_awn{col}a", Matrix.Translation((tx, ty, 2.3)), 1.3, 0.05, 0.4, segs=8)
        k.cyl("fr_teak", tx, ty, 0.72, 0.45, 0.04, segs=10)
        for a in range(3):
            ang = a * math.tau / 3 + i
            cx, cy = tx + 0.8 * math.cos(ang), ty + 0.8 * math.sin(ang)
            p.box("fr_ms_black", cx - 0.2, cy - 0.2, 0.0, cx + 0.2, cy + 0.2, 0.45)
    _side_details(p, x0, x1, yf + 1, yb, plinth, zr)
    _cables(p, x0, x1, yf - 0.1, z1 + 0.4)
    # weathering: splash-back and algae streaks on the compound wall, run-off down the old house
    for a, b in ((-p.w / 2, gx), (gx + gate_w, p.w / 2)):
        _grime(p, a, b, 0.0, 0.8, y_wall - 0.12, GR_DUST, tile=2.0)
        _grime(p, a, b, 0.2, cw, y_wall - 0.12, GR_STREAK, tile=2.0, prob=0.8)
    _grime(p, x0, x1, zr - 1.8, zr, yf, GR_STREAK)
    _grime(p, x0, x1, plinth, plinth + 1.0, yf - 0.02, GR_DUST, prob=0.7)
    _grime(p, x0, x1, z1 - 0.2, z1 + 1.2, yf, GR_PATCH, prob=0.5)
    return top, (x0, x1, yf, yb)


def _billboard(p, fp):
    """Steel lattice billboard on the roof, facing the street, floodlit."""
    r = p.r
    x0, x1, y_face, _yb = fp
    zr = p.roof_z
    bw = min(x1 - x0 - 0.6, r.uniform(9.0, 12.0))
    bh = bw / 2.67
    cx = (x0 + x1) / 2 + r.uniform(-0.3, 0.3)
    yb = y_face + r.uniform(1.0, 2.5)
    base = zr + r.uniform(2.2, 3.2)
    cols = 3
    for i in range(cols):
        x = cx - bw / 2 + 0.6 + i * (bw - 1.2) / (cols - 1)
        p.box("fr_steel_grey", x - 0.12, yb - 0.12, zr, x + 0.12, yb + 0.12, base + bh + 0.2)
        # back strut + brace
        p.k.segment("fr_steel_grey", (x, yb + 2.6, zr), (x, yb + 0.1, base + bh * 0.6), 0.12, 0.12)
        p.k.segment("fr_steel_grey", (x, yb + 1.3, zr), (x, yb + 0.1, zr + 1.6), 0.08, 0.08)
        p.box("fr_steel_grey", x - 0.2, yb - 0.2, zr, x + 0.2, yb + 2.8, zr + 0.25)
    for i in range(cols - 1):
        xa = cx - bw / 2 + 0.6 + i * (bw - 1.2) / (cols - 1)
        xb = cx - bw / 2 + 0.6 + (i + 1) * (bw - 1.2) / (cols - 1)
        p.k.segment("fr_steel_grey", (xa, yb + 0.14, zr + 0.3), (xb, yb + 0.14, base - 0.2), 0.07, 0.07)
        p.k.segment("fr_steel_grey", (xb, yb + 0.14, zr + 0.3), (xa, yb + 0.14, base - 0.2), 0.07, 0.07)
    # panel frame + face
    p.box("fr_steel_grey", cx - bw / 2 - 0.15, yb - 0.25, base - 0.15, cx + bw / 2 + 0.15, yb - 0.12, base + bh + 0.15)
    for j in range(4):
        zz = base + j * bh / 3
        p.box("fr_steel_grey", cx - bw / 2, yb - 0.12, zz - 0.05, cx + bw / 2, yb + 0.1, zz + 0.05)
    p.cards.front("art", cx - bw / 2, cx + bw / 2, base, base + bh, yb - 0.26, billboard_uv((p.seed + 1) % 4))
    # catwalk + lamps
    p.box("fr_ms_black", cx - bw / 2, yb - 1.0, base - 0.35, cx + bw / 2, yb - 0.25, base - 0.3)
    p.box("fr_ms_black", cx - bw / 2, yb - 1.02, base + 0.55, cx + bw / 2, yb - 0.98, base + 0.6)
    for i in range(4):
        lx = cx - bw / 2 + (i + 0.5) * bw / 4
        _tube(p, "fr_ms_black", (lx, yb - 0.6, base - 0.3), (lx, yb - 1.4, base + 0.2), 0.025, segs=5)
        p.box("fr_led_cool", lx - 0.22, yb - 1.55, base + 0.12, lx + 0.22, yb - 1.3, base + 0.28)
    return base + bh + 0.2


# ================================================================== API ===
SPLIT_MIN_W = 12.5  # plots at least this wide become two narrow buildings (100 Feet Road plots run 6-10 m)
PART_MIN_W = 6.0


def _split(w, style, seed):
    """[(x offset, width, style, seed)] of the buildings standing on one plot: wide plots are split into
    two narrow ones of different styles (and so heights, setbacks and materials)."""
    rs = random.Random(f"frontage-split-{seed}")
    if w < SPLIT_MIN_W or (style == "converted_bungalow" and w < 2 * 11.0) or rs.random() > 0.85:
        return [(0.0, w, style, seed)]
    frac = rs.uniform(max(0.38, PART_MIN_W / w), min(0.62, 1 - PART_MIN_W / w))
    w0 = w * frac
    w1 = w - w0
    base = "glass_box" if style == "rooftop_billboard" else style
    others = [s for s in STYLES if s not in (style, base) and (s != "converted_bungalow" or w1 >= 11.0)]
    weights = [STYLE_WEIGHTS[STYLES.index(s)] for s in others]
    style1 = rs.choices(others, weights)[0]
    parts = [(-w / 2 + w0 / 2, w0, style, seed), (w / 2 - w1 / 2, w1, style1, (seed * 31 + 17) % 100000)]
    if rs.random() < 0.5:  # which side the original style stands on
        parts = [(-x, pw, st, sd) for x, pw, st, sd in parts]
    return parts


def _build_one(kit, w, d, floors, style, seed, prefix):
    base = style
    if style == "rooftop_billboard":
        base = random.Random(f"frontage-bb-{seed}").choice(("mixed_commercial", "glass_box", "acp_showroom"))
    rr = random.Random(f"frontage-floors-{seed}")
    if base != "converted_bungalow" and rr.random() < 0.85:
        # a jumble of 3-6 storeys, not a 4-storey grid (100 Feet Road is G+2..G+5 commercial; ref_09 / ref_14
        # blocks fill the frame to the top, a squat G+1 reads as a toy street)
        floors = max(3, rr.choices((3, 4, 5, 6), (0.1, 0.3, 0.36, 0.24))[0])
    p = Plot(kit, w, d, floors, style, seed)
    builder = {"glass_box": _glass_box, "acp_showroom": _acp_showroom,
               "converted_bungalow": _converted_bungalow, "mixed_commercial": _mixed_commercial}[base]
    height, fp = builder(p)
    height = max(height, getattr(p, "roof_top", 0.0))
    if style == "rooftop_billboard":
        p.roof_z = height - 1.0
        height = max(height, _billboard(p, fp))
    p.cards.flush(kit, prefix)
    return base, [SHOPS[i]["en"] for i in p.shops], height


def build_frontage(kit, w, d, floors, style=None, seed=0):
    """Build one plot's frontage building(s). Returns {'style', 'shops', 'height', 'base'}.

    `floors` counts storeys including the ground floor (None → style default). Plots wider than
    SPLIT_MIN_W usually carry two narrow buildings (the second of another style); 'style'/'base' describe
    the first. Deterministic for a given (w, d, floors, style, seed) and build order (shop names avoid
    the ones used by the last few plots).
    """
    materials(kit)
    if style is None:
        style = random.Random(f"frontage-style-{seed}").choices(STYLES, STYLE_WEIGHTS)[0]
    if style not in STYLES:
        raise ValueError(f"unknown frontage style {style!r}; expected one of {STYLES}")
    parts = _split(w, style, seed)
    first_base, shops, height = None, [], 0.0
    for k, (x, pw, st, sd) in enumerate(parts):
        with kit.at(x, 0.0):
            b, sh, h = _build_one(kit, pw, d, floors, st, sd, f"frontage_{seed}" + (f"_{k}" if k else ""))
        first_base = first_base or b
        shops += sh
        height = max(height, h)
    return {"style": style, "base": first_base, "shops": shops, "height": round(height, 2)}


SHOWCASE = (  # (width, style, floors, seed)
    (13.0, "glass_box", 4, 1),
    (14.0, "converted_bungalow", 2, 2),
    (10.0, "mixed_commercial", 4, 3),
    (12.0, "acp_showroom", 3, 4),
    (12.0, "rooftop_billboard", 3, 5),
    (12.0, "glass_box", 3, 6),
    (10.0, "mixed_commercial", 5, 7),
    (13.0, "converted_bungalow", 2, 8),
    (12.0, "acp_showroom", 3, 9),
    (12.0, "rooftop_billboard", 4, 10),
)


def build(kit, variant="showcase"):  # noqa: ARG001 (one layout; harness passes variant)
    """Preview: a 120 m street wall of ten varied frontages, fronts on y = −FOOTPRINT[1]/2."""
    d = FOOTPRINT[1]
    x = -sum(s[0] for s in SHOWCASE) / 2
    out = []
    for w, style, floors, seed in SHOWCASE:
        with kit.at(x + w / 2, 0.0):
            out.append(build_frontage(kit, w, d, floors, style=style, seed=seed))
        x += w
    return out
