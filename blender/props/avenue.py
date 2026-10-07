"""100 Feet Road (Dr S.K. Karim Khan Road), Indiranagar: the whole road cross-section along a polyline.

    from props import avenue
    info = avenue.build_avenue(
        kit, [(x, y), ...], carriage_w=21.0, median_w=1.8, foot_w=4.0, seed=0,
        junctions=[{"s": 120.0, "width": 10.0, "side": "both"}],
        driveways=[35.0, (80.0, "left"), {"s": 140.0, "side": "right", "width": 4.0}],
    )

Frame: the current kit frame. `polyline` is the centreline in local metres (y = north). Offsets
`t` are measured from the centreline, positive to the LEFT of travel along the polyline. India
drives on the left, so traffic running with the polyline uses the t > 0 carriageway.

Cross-section (defaults: 21 m kerb to kerb including the median, 30 m building line to building line):

    | footpath 4.0 | shoulder 2.6 | lane 3.5 | lane 3.5 | median 1.8 | lane | lane | shoulder | footpath |

- Carriageway: dark bituminous asphalt laid lane by lane: resurfacing runs of different age, ragged
  tar-sealed seams at the lane edges, tyre-polished wheel paths, ravelled aggregate, dust drifted at
  the median and a gravelly red-earth verge at the kerb. Faded thermoplastic markings (dashed white
  lane line, solid white at the shoulder, solid yellow by the median), black tar patches, potholes
  and manholes. Markings are thin geometry 8 mm above the road.
- Median: raised 0.25 m. Kerb stones are painted in faded alternating 1 m black/yellow blocks (some
  stretches black/white), with amber and red reflector studs on top. Dusty lawn, scraggly mixed
  shrubs and bougainvillea (loose leaf-triangle sprays), the odd guarded sapling and railings.
  Rounded noses at junction gaps.
- Footpaths: a granite kerb 0.18 m high, grey interlocking or red/grey rectangular pavers (chosen
  per stretch), a discontinuous yellow tactile strip, and covered drain slabs at the building line
  with cast-iron covers every ~10 m. Also tree pits (bare earth, masonry katte or concrete rim),
  a dug-up section with loose slabs, patches of missing pavers, and heaved pavers.
- Junctions ({"s", "width", "side": "both"|"left"|"right", optional "stub"}):
  - the median gets a gap
  - the footpaths return round a kerbed corner (radius 2.5 m) into a short side-road stub
  - kerb ramps with tactile pads at every crossing
  - zebra crossings across the avenue on both sides of the junction and across each side-road mouth
  - stop lines on every approach
  - kerbs painted black/white around the junction
- Driveways: `driveways` entries are a number (both sides), (s, "left"|"right"|"both") or
  {"s", "side", "width"}; each makes a dropped-kerb concrete cut.

All `s` values (junctions, driveways) are distances along the given polyline. Bends are filleted
(radius ~30 m, clamped to the segment lengths) and every band is mitred at the vertices; returned
`s` values refer to the filleted line.

Returns a dict. Positions are local (x, y, z); `heading` is the rot_deg to pass to kit.at:
  tree_pits       [{x, y, z, s, side, kind: earth|katte|rim, r}]   z = where the trunk base sits
  parking_slots   [{x, y, z, heading, kind: scooter|car, s, side}] local +y = vehicle nose
  pole_spots      [{x, y, z, heading, s, side}]                     local -y faces the road
  bus_stop_spots  [{x, y, z, heading, s, side, length}]             shelter centre; -y faces road
  crossings       [{a: (x, y), b: (x, y), width}]                   zebra centre lines
  footprints      {carriageway: [poly], median: [poly], footpaths: [poly]}  CCW local (x, y) rings
  levels          {road, footpath, median}
  length, junctions (resolved: s on the filleted line)

Materials are this module's painted textures (blender/signs/avenue/*.png, generated on first use,
set AVENUE_TEX_REGEN=1 to rebuild), roughness 0.8-1, metallic 0. Everything is deterministic from
`seed`. Web budget: ~15-20k triangles per 200 m.
"""

import math
import os
import random
from bisect import bisect_right
from pathlib import Path

import bpy
import numpy as np

from props import ghibli

FOOTPRINT = (34.0, 164.0)
TEX_DIR = Path(__file__).resolve().parents[1] / "signs" / "avenue"

# ------------------------------------------------------------ dimensions (m) ---
KERB_H = 0.18  # footpath kerb above the road
KERB_W = 0.20
KERB_CHAMFER = 0.025
MEDIAN_H = 0.25
MEDIAN_KERB_W = 0.22
LANE_W = 3.5
DRAIN_W = 0.6  # covered drain slabs along the building line
RAMP_L = 1.2  # kerb-ramp depth into the footpath
CORNER_R = 2.5  # junction corner radius = side-road footpath width
STUB_LEN = 5.0  # side-road stub beyond the avenue building line
FILLET_R = 30.0
PAVER_TILE = 1.6
TACTILE = (1.55, 1.85)  # tactile strip band, metres from the kerb face
MARK_Z = 0.008
PATCH_Z = 0.004
PANEL_TILE = 36.0  # road texture length (8 panels x 4.5 m)
ROAD_REF = (10.5, 0.9)  # road texture layout: half width, median half width


# =========================================================== textures ===
def _noise(h, w, cell, seed):
    """Tileable smooth value noise in [0, 1], h x w."""
    ny, nx = max(1, h // cell), max(1, w // cell)
    g = np.random.default_rng(seed).random((ny + 1, nx + 1))
    g[-1, :] = g[0, :]
    g[:, -1] = g[:, 0]

    def axis(n, size):
        t = np.linspace(0, n, size, endpoint=False)
        i = t.astype(int)
        f = t - i
        return i, f * f * (3 - 2 * f)

    iy, fy = axis(ny, h)
    ix, fx = axis(nx, w)
    a = g[iy][:, ix] * (1 - fx) + g[iy][:, ix + 1] * fx
    b = g[iy + 1][:, ix] * (1 - fx) + g[iy + 1][:, ix + 1] * fx
    return (a * (1 - fy[:, None]) + b * fy[:, None]).astype(np.float32)


def _smooth(x, e0, e1):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _mix(img, col, amt):
    """Blend img (HxWx3) towards colour hex by amt (HxW or scalar)."""
    c = ghibli.hex_rgb(col)
    a = np.asarray(amt, dtype=np.float32)
    if a.ndim == 2:
        a = a[..., None]
    return img * (1 - a) + c * a


def _canvas(h, w, col):
    return np.broadcast_to(ghibli.hex_rgb(col), (h, w, 3)).astype(np.float32).copy()


def tex_road():
    """Half carriageway, bituminous asphalt: u = |t| / half width (median edge .. kerb), v = 36 m.

    Each lane was laid (and re-laid) separately: lane-wide resurfacing runs of a different age, a
    ragged longitudinal seam at the lane edges, tyre-polished wheel paths, ravelled pale aggregate,
    dust drifted against the median and a sandy, red-earth shoulder at the kerb.
    """
    h, w = 2048, 1024
    c_ref, m_ref = ROAD_REF
    rng = np.random.default_rng(101)
    u = (np.arange(w) + 0.5) / w * c_ref
    v = (np.arange(h) + 0.5) / h * PANEL_TILE
    img = _canvas(h, w, "#827B71")  # sun-bleached, dust-filmed bitumen: warm grey, never blue-grey
    edges = np.array([m_ref, m_ref + LANE_W, m_ref + 2 * LANE_W])
    col = np.searchsorted(edges, u, side="right")  # 0 median lip, 1-2 lanes, 3 shoulder
    # resurfacing runs: lane-wide rectangles of newer (darker) or older (greyer) asphalt, ragged ends
    ragged = _noise(h, w, 10, 3) - 0.5
    for _ in range(9):
        lane = int(rng.integers(1, 4))
        v0 = rng.uniform(0, PANEL_TILE)
        ln = rng.uniform(4.0, 16.0)
        dv = ((v[:, None] - v0) % PANEL_TILE) + 0.35 * ragged
        inside = (dv > 0) & (dv < ln) & (col == lane)[None, :]
        tone = rng.choice((-0.24, -0.16, 0.1, 0.14))
        img[inside] *= 1 + tone
    img *= (1 + rng.uniform(-0.04, 0.04, 4)[col].astype(np.float32))[None, :, None]
    broad = _noise(h, w, 256, 1) - 0.5
    mid = _noise(h, w, 48, 2) - 0.5
    img *= (1 + 0.07 * broad + 0.04 * mid)[..., None]
    # tyre-polished (darker) wheel paths and a faint oil line down each lane
    streak = 0.75 + 0.5 * _noise(h, w, 96, 4)
    lanes = [m_ref + LANE_W * (k + 0.5) for k in range(2)]
    dark = np.zeros((h, w), dtype=np.float32)
    for lc in lanes:
        for off in (-0.85, 0.85):
            dark += 0.3 * np.exp(-(((u - lc - off) / 0.4) ** 2))[None, :]
        dark += 0.09 * np.exp(-(((u - lc) / 0.18) ** 2))[None, :]
    img *= (1 - dark * streak)[..., None]
    # ravelling between the wheel paths: pale aggregate showing through the worn binder
    ravel = _smooth(_noise(h, w, 40, 43), 0.62, 0.85) * (1 - np.clip(dark * 4, 0, 1))
    img = _mix(img, "#9C9A95", 0.35 * ravel)
    # dust: pale by the median, grey-sand on the shoulder, dull red earth at the kerb
    dust = _noise(h, w, 64, 5)
    img = _mix(img, "#A89F90", 0.55 * (1 - _smooth(u, m_ref + 0.05, m_ref + 0.9))[None, :] * (0.4 + 0.8 * dust))
    shoulder = _smooth(u, m_ref + 2 * LANE_W - 0.4, m_ref + 2 * LANE_W + 0.9)[None, :]
    img = _mix(img, "#978D7E", 0.55 * shoulder * (0.5 + 0.7 * dust))
    # the untrafficked strip between the wheel paths collects a pale film of dust
    between = sum(np.exp(-(((u - lc) / 0.5) ** 2)) for lc in (m_ref + LANE_W * 0.5, m_ref + LANE_W * 1.5))
    img = _mix(img, "#A0978A", (0.22 * between)[None, :] * (0.3 + 0.9 * _noise(h, w, 30, 46)))
    kerb = _smooth(u, c_ref - 1.2, c_ref - 0.05)[None, :]
    img = _mix(img, "#86705C", np.clip(0.8 * kerb * (0.35 + 0.9 * _noise(h, w, 24, 6)), 0, 0.7))
    ghibli.strokes(img, rng, 420, (14, 34), (10, 24), 0.03, spread=math.pi)
    ghibli.strokes(img, rng, 260, (40, 90), (8, 16), 0.02, angle=math.pi / 2, spread=0.25)
    # longitudinal paving seams at the lane edges: ragged, partly tar-sealed, partly open and dusty
    seam = ghibli.hex_rgb("#3E3C39")
    wob = (_noise(h, 1, 30, 44)[:, 0] - 0.5) * 0.08
    on = _smooth(_noise(h, 1, 60, 45)[:, 0], 0.35, 0.5)
    for x in edges[1:]:
        d = np.abs(u[None, :] - x - wob[:, None])
        a = np.clip(1 - d / 0.016, 0, 1) * on[:, None] * 0.32
        img = img * (1 - a[..., None]) + seam * a[..., None]
    _road_grime(img, u, v, lanes, rng, h, w, c_ref)
    return np.clip(img, 0, 1)


def _stamp(img, cx, cy, ln, wd, ang, rgb, amt=1.0, power=2.0):
    """Soft elliptical dab (wrapping in v) blending img towards `rgb` by up to `amt`."""
    h, w = img.shape[:2]
    reach = int(max(ln, wd)) + 2
    xs = np.arange(int(cx) - reach, int(cx) + reach)
    ys = np.arange(int(cy) - reach, int(cy) + reach)
    xs = xs[(xs >= 0) & (xs < w)]
    if not len(xs):
        return
    dx = xs[None, :] - cx
    dy = ys[:, None] - cy
    ca, sa = math.cos(ang), math.sin(ang)
    q = ((dx * ca + dy * sa) / ln) ** 2 + ((-dx * sa + dy * ca) / wd) ** 2
    a = (np.clip(1 - q, 0, 1) ** power * amt)[..., None]
    idx = np.ix_(ys % h, xs)
    img[idx] = img[idx] * (1 - a) + np.asarray(rgb, dtype=np.float32) * a


def _road_grime(img, u, v, lanes, rng, h, w, c_ref):
    """Aggregate grain, oil drips down the lane centres, tyre smudges, tar crack-sealing, sealed joints."""
    px_m = w / c_ref  # pixels per metre across
    # exposed aggregate: speckles of dark and pale stone, low contrast
    grain = rng.random((h, w)).astype(np.float32)
    img *= (1 + 0.1 * (grain - 0.5))[..., None]
    img[grain > 0.97] *= 0.72
    img[grain < 0.02] = img[grain < 0.02] * 0.72 + 0.28 * ghibli.hex_rgb("#B4B1AA")  # exposed stone chips
    img *= (1 + 0.05 * (_noise(h, w, 6, 41) - 0.5))[..., None]
    # oil drips: dark spots strung down each lane centre, denser in clumps
    oil = ghibli.hex_rgb("#3A3835")
    for lc in lanes:
        x0 = lc / c_ref * w
        for _ in range(260):
            cy = rng.uniform(0, h)
            cx = x0 + rng.normal(0, 0.28 * px_m)
            r = rng.uniform(2.5, 9.0)
            _stamp(img, cx, cy, r * rng.uniform(1.0, 2.2), r, math.pi / 2 + rng.normal(0, 0.3), oil,
                   amt=rng.uniform(0.18, 0.45))
        for _ in range(9):  # big old stains where vehicles idle
            cy, cx = rng.uniform(0, h), x0 + rng.normal(0, 0.2 * px_m)
            _stamp(img, cx, cy, rng.uniform(22, 45), rng.uniform(14, 26), math.pi / 2 + rng.normal(0, 0.4), oil,
                   amt=rng.uniform(0.15, 0.28), power=1.2)
    # tyre smudges along the wheel paths
    tyre = ghibli.hex_rgb("#565450")
    for lc in lanes:
        for off in (-0.85, 0.85):
            x0 = (lc + off) / c_ref * w
            for _ in range(70):
                _stamp(img, x0 + rng.normal(0, 0.12 * px_m), rng.uniform(0, h), rng.uniform(40, 140),
                       rng.uniform(4, 9), math.pi / 2 + rng.normal(0, 0.05), tyre, amt=rng.uniform(0.1, 0.22), power=1.5)
    # tar crack-sealing: meandering black bands, some across the whole lane
    tar = ghibli.hex_rgb("#2A2826")
    for _ in range(8):
        y, x = rng.uniform(0, h), rng.uniform(0.1, 0.95) * w
        ang = rng.uniform(0, math.tau)
        wd = rng.uniform(1.6, 2.8)
        for step in range(int(rng.uniform(40, 150))):
            ang += rng.normal(0, 0.12)
            y, x = y + math.sin(ang) * 2.5, x + math.cos(ang) * 2.5
            if 2 <= x < w - 2 and (step // 12) % 3 != 2:  # sealed in runs, open crack between
                _stamp(img, x, y, wd, wd * rng.uniform(0.7, 1.0), 0.0, tar, amt=0.11, power=1.4)
    # faded patchiness: large pale bleached areas and damp dark areas
    wash = _noise(h, w, 180, 42)
    img[:] = _mix(img, "#A39B8F", 0.24 * _smooth(wash, 0.55, 0.9))
    img[:] = _mix(img, "#5E5A54", 0.2 * _smooth(1 - wash, 0.65, 0.95))
    # ravelled, pock-marked areas: dark pits where the chippings have plucked out
    pits = rng.random((h, w)).astype(np.float32) < 0.02 * _smooth(_noise(h, w, 90, 47), 0.55, 0.8)
    img[pits] *= 0.5


def tex_median_kerb(second):
    """Painted kerb stones: u across the profile (face 0-0.6, top 0.6-0.92, inner lip), v = 1 m (2 blocks)."""
    h, w = 256, 128
    rng = np.random.default_rng(111 if second == "#EDEAE0" else 113)
    # v = 1 m holds two blocks; the median sweeps it over 2 m (one painted 1 m stone per block)
    v = (np.arange(h) + 0.5) / h
    u = (np.arange(w) + 0.5) / w
    block = (v >= 0.5)[:, None] & np.ones((1, w), dtype=bool)
    edge = _noise(h, w, 8, 9) * 0.012
    block = ((v[:, None] + edge) % 1.0) >= 0.5
    img = np.where(block[..., None], ghibli.hex_rgb(second), ghibli.hex_rgb("#33312E")).astype(np.float32)
    wear = _noise(h, w, 24, 10)
    # faded paint: the white/yellow is chalky and dusty, the black weathered to charcoal, bare concrete
    # showing through where the paint has flaked
    white = block[..., None]
    fade = 0.5 if second == "#EDEAE0" else 0.3  # white chalks badly; the yellow stays punchy
    img = img * (1 - fade * white) + ghibli.hex_rgb("#B3AC9E") * fade * white
    img = img * (1 - 0.3 * ~white) + ghibli.hex_rgb("#5A5650") * 0.3 * ~white
    flake = _smooth(_noise(h, w, 3, 12), 0.58, 0.72) * (0.4 + 0.9 * wear)
    img = _mix(img, "#8F8A80", np.clip(flake, 0, 0.6))  # small chips of bare concrete
    img = _mix(img, "#7E705E", 0.3 * _noise(h, w, 64, 13))  # an even film of monsoon grime
    img *= (1 + 0.05 * (_noise(h, w, 32, 11) - 0.5) + 0.05 * (_noise(h, w, 3, 14) - 0.5))[..., None]
    # dust along the bottom of the face and grime on the top
    img = _mix(img, "#7F6D58", 0.8 * (1 - _smooth(u, 0.0, 0.35))[None, :] * (0.6 + 0.6 * wear))
    img = _mix(img, "#8F8A80", 0.35 * _smooth(u, 0.58, 0.75)[None, :] * (0.5 + wear))
    gap = np.abs(((v + 0.004) % 0.5) - 0.004) < 0.006
    img[gap] = img[gap] * 0.55 + ghibli.hex_rgb("#6E6A63") * 0.45
    ghibli.strokes(img, rng, 40, (10, 24), (4, 8), 0.025, angle=0.0, spread=0.3)
    return np.clip(img, 0, 1)


def tex_kerb():
    """Granite kerb: u across the profile (face 0-0.45, top 0.45-1), v = 2 m (two 1 m stones)."""
    h, w = 512, 128
    rng = np.random.default_rng(121)
    v = (np.arange(h) + 0.5) / h
    u = (np.arange(w) + 0.5) / w
    img = _canvas(h, w, "#8E8A82")
    stone = (v * 2).astype(int)
    img *= (1 + rng.uniform(-0.05, 0.05, 2)[stone].astype(np.float32))[:, None, None]
    img *= (1 + 0.06 * (_noise(h, w, 2, 12) - 0.5) + 0.05 * (_noise(h, w, 24, 13) - 0.5))[..., None]
    img = _mix(img, "#857865", 0.5 * (1 - _smooth(u, 0.0, 0.25))[None, :] * _noise(h, w, 16, 14))
    # road dust splashed up the face, black tyre scuffs, chipped arrises showing pale stone
    img = _mix(img, "#7C6A55", 0.45 * (1 - _smooth(u, 0.0, 0.4))[None, :] * _smooth(_noise(h, w, 20, 15), 0.3, 0.8))
    img = _mix(img, "#3B3834", 0.4 * _smooth(_noise(h, w, 12, 16), 0.72, 0.9) * (u < 0.42)[None, :])
    img = _mix(img, "#C9C3B6", 0.5 * _smooth(_noise(h, w, 5, 17), 0.8, 0.9) * (np.abs(u - 0.45) < 0.08)[None, :])
    joint = np.abs(((v + 0.25) % 0.5) - 0.25) < 0.004
    img[joint] *= 0.6
    return np.clip(img, 0, 1)


def tex_kerb_broken():
    """Sunken / chipped kerb stones: rough broken concrete with earth packed into the breaks."""
    h, w = 256, 128
    rng = np.random.default_rng(123)
    img = _canvas(h, w, "#8F8A80")
    img *= (1 + 0.1 * (_noise(h, w, 3, 18) - 0.5) + 0.08 * (_noise(h, w, 16, 19) - 0.5))[..., None]
    img = _mix(img, "#8A6546", 0.6 * _smooth(_noise(h, w, 14, 20), 0.45, 0.75))
    ghibli.strokes(img, rng, 60, (4, 10), (2, 5), ghibli.hex_rgb("#4A4038") - ghibli.hex_rgb("#8F8A80"), spread=math.pi)
    return np.clip(img, 0, 1)


def _paver_field(n, tile, rows, cols, zig, seed):
    """Stretcher-bond paver layout: (row id, col id, joint mask, bevel shade) over an n x n tile."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    vm, um = (y + 0.5) / n * tile, (x + 0.5) / n * tile
    ph, pw = tile / rows, tile / cols
    tri = np.abs((um / (ph if zig else 1.0)) % 1.0 - 0.5) * 2 - 0.5
    rpos = (vm - (zig * tri if zig else 0.0)) / ph
    r = np.floor(rpos).astype(int)
    fr = rpos - r
    cpos = (um + (r % 2) * pw / 2) / pw
    c = np.floor(cpos).astype(int)
    fc = cpos - c
    jw = 0.007
    dr = np.minimum(fr, 1 - fr) * ph
    dc = np.minimum(fc, 1 - fc) * pw
    joint = (dr < jw / 2) | (dc < jw / 2)
    bevel = np.clip(1 - np.minimum(dr, dc) / 0.016, 0, 1)
    shade = np.where(fr < 0.5, -0.05, 0.035) * bevel
    return r % rows, c % cols, joint, shade


def tex_pavers_grey():
    """Older grey interlocking (zig-zag) pavers, 1.6 m tile."""
    n = 1024
    rng = np.random.default_rng(131)
    r, c, joint, shade = _paver_field(n, PAVER_TILE, 16, 8, 0.02, 131)
    img = _canvas(n, n, "#9C978E")
    tone = rng.uniform(-0.16, 0.1, (16, 8)).astype(np.float32)
    warm = rng.uniform(-0.015, 0.02, (16, 8)).astype(np.float32)
    img *= (1 + tone[r, c] + shade)[..., None]
    img[..., 0] += warm[r, c]
    img[..., 2] -= warm[r, c] * 0.7
    img *= (1 + 0.05 * (_noise(n, n, 128, 15) - 0.5) + 0.02 * (_noise(n, n, 4, 16) - 0.5))[..., None]
    img[joint] = img[joint] * 0.62 + ghibli.hex_rgb("#6F6A62") * 0.2
    ghibli.strokes(img, rng, 220, (14, 40), (5, 12), 0.03, spread=math.pi)
    _paver_grime(img, rng, joint)
    return np.clip(img, 0, 1)


def tex_pavers_red():
    """Newer terracotta pavers with a grey band every 1.6 m (walking direction = v)."""
    n = 1024
    rng = np.random.default_rng(141)
    r, c, joint, shade = _paver_field(n, PAVER_TILE, 16, 8, 0.0, 141)
    red, grey = ghibli.hex_rgb("#A26C5A"), ghibli.hex_rgb("#A09B92")
    img = np.where((r >= 14)[..., None], grey, red).astype(np.float32)
    tone = rng.uniform(-0.12, 0.08, (16, 8)).astype(np.float32)
    img *= (1 + tone[r, c] + shade)[..., None]
    img *= (1 + 0.05 * (_noise(n, n, 128, 17) - 0.5) + 0.02 * (_noise(n, n, 4, 18) - 0.5))[..., None]
    img = _mix(img, "#A99A88", 0.25 * _noise(n, n, 96, 19))
    img[joint] = img[joint] * 0.6 + ghibli.hex_rgb("#6F6259") * 0.2
    ghibli.strokes(img, rng, 220, (14, 40), (5, 12), 0.03, spread=math.pi)
    _paver_grime(img, rng, joint)
    return np.clip(img, 0, 1)


def tex_pavers_height(zig, seed):
    """Paver height map (render-only bump), same layout as the colour tile: every unit settled or
    proud by a few mm and tilted, rounded arrises, sand-filled joints below the faces, and the bed
    sagging in broad hollows. 0.5 = nominal."""
    n = 1024
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    vm, um = (y + 0.5) / n * PAVER_TILE, (x + 0.5) / n * PAVER_TILE
    r, c, joint, shade = _paver_field(n, PAVER_TILE, 16, 8, zig, seed)
    ph, pw = PAVER_TILE / 16, PAVER_TILE / 8
    off = rng.normal(0, 0.18, (16, 8)).astype(np.float32)
    tr, tc = rng.normal(0, 0.12, (2, 16, 8)).astype(np.float32)
    ly = (vm % ph) / ph - 0.5
    lx = ((um + (r % 2) * pw / 2) % pw) / pw - 0.5
    hgt = 0.5 + off[r, c] + tr[r, c] * ly + tc[r, c] * lx
    hgt += 0.35 * (_noise(n, n, 200, seed + 1) - 0.5)  # bed sagging over metres
    hgt -= 0.35 * np.clip(shade, 0, None) / 0.035 * 0.3  # rounded arrises
    hgt -= 0.18 * np.abs(np.clip(shade, None, 0)) / 0.05
    hgt[joint] -= 0.45
    hgt += 0.04 * (_noise(n, n, 3, seed + 2) - 0.5)
    return np.repeat(np.clip(hgt, 0, 1)[..., None], 3, axis=2)


def _paver_grime(img, rng, joint):
    """Foot-traffic dirt: dusty wash, grime packed into the joints, gum spots, paan and tea stains."""
    n = img.shape[0]
    img[:] = _mix(img, "#8C8173", 0.5 * _smooth(_noise(n, n, 160, 61), 0.25, 0.85))
    img[:] = _mix(img, "#A0907A", 0.3 * _noise(n, n, 40, 62))
    img[:] = _mix(img, "#62594E", 0.35 * _smooth(_noise(n, n, 24, 63), 0.5, 0.85))  # trodden-in grime
    img[:] = _mix(img, "#4F463D", 0.25 * _smooth(_noise(n, n, 70, 64), 0.62, 0.9))  # old damp / oil shadows
    img[joint] = img[joint] * 0.55 + ghibli.hex_rgb("#6A5A48") * 0.45  # sand and soil packed in the joints
    for _ in range(7):  # repair patches: a run of replacement pavers of a different tone, oil/dust pooled beside
        cx, cy = rng.uniform(0, n), rng.uniform(0, n)
        wd, ht = rng.uniform(40, 120), rng.uniform(30, 90)
        tint = ghibli.hex_rgb(rng.choice(("#7C7770", "#B0A08C", "#8A6E5C", "#6C6963")))
        for yy in range(int(cy), int(cy + ht)):
            for xx in range(int(cx), int(cx + wd), 1):
                if not joint[yy % n, xx % n]:
                    img[yy % n, xx % n] = img[yy % n, xx % n] * 0.4 + tint * 0.6
    for _ in range(40):  # cracked units: dark hairline across a block
        y, x = rng.uniform(0, n), rng.uniform(0, n)
        ang = rng.uniform(0, math.tau)
        for _ in range(int(rng.uniform(10, 30))):
            ang += rng.normal(0, 0.3)
            y, x = y + math.sin(ang) * 1.2, x + math.cos(ang) * 1.2
            img[int(y) % n, int(x) % n] *= 0.55
    for _ in range(90):  # chewing-gum spots
        _stamp(img, rng.uniform(0, n), rng.uniform(0, n), rng.uniform(2, 4), rng.uniform(2, 4), 0.0,
               ghibli.hex_rgb("#4C4640"), amt=0.55)
    for _ in range(10):  # paan splashes
        cx, cy = rng.uniform(0, n), rng.uniform(0, n)
        for _ in range(6):
            _stamp(img, cx + rng.normal(0, 8), cy + rng.normal(0, 8), rng.uniform(3, 10), rng.uniform(2, 6),
                   rng.uniform(0, math.pi), ghibli.hex_rgb("#8E3B2E"), amt=rng.uniform(0.3, 0.6))
    for _ in range(12):  # tea / oil stains
        _stamp(img, rng.uniform(0, n), rng.uniform(0, n), rng.uniform(14, 40), rng.uniform(10, 26),
               rng.uniform(0, math.pi), ghibli.hex_rgb("#6E6456"), amt=rng.uniform(0.12, 0.25), power=1.3)


def tex_tactile():
    """Yellow guiding tiles: 0.3 m wide (u) x 0.6 m (v, 2 tiles), four raised bars each."""
    h, w = 256, 128
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    vm, um = (y + 0.5) / h * 0.6, (x + 0.5) / w * 0.3
    img = _canvas(h, w, "#E3B72A")
    img *= (1 + 0.06 * (_noise(h, w, 32, 20) - 0.5))[..., None]
    fv = vm % 0.3
    for k in range(4):
        cu = 0.0375 + k * 0.075
        du = um - cu
        inside = (np.abs(du) < 0.017) & (fv > 0.025) & (fv < 0.275)
        img[inside] *= 1.1
        img[inside & (du > 0.009)] *= 0.8
    grout = (np.abs(fv - 0.0) < 0.004) | (fv > 0.296) | (um < 0.003) | (um > 0.297)
    img[grout] *= 0.6
    img = _mix(img, "#9E9486", 0.25 * _noise(h, w, 24, 21))
    img = _mix(img, "#8A7F6E", 0.45 * _smooth(_noise(h, w, 48, 22), 0.3, 0.8))  # trodden grime, faded yellow
    img = _mix(img, "#8F8670", 0.58)  # sun-bleached, dusty ochre rather than fresh safety yellow
    img = _mix(img, "#6F6555", 0.3 * _smooth(_noise(h, w, 16, 23), 0.5, 0.85))
    return np.clip(img, 0, 1)


def tex_drain():
    """Concrete drain slabs: u = 0.6 m across, v = 1.8 m (two 0.9 m slabs), lifting holes."""
    h, w = 768, 256
    rng = np.random.default_rng(151)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    vm, um = (y + 0.5) / h * 1.8, (x + 0.5) / w * 0.6
    img = _canvas(h, w, "#BEB8AC")
    slab = (vm // 0.9).astype(int)
    img *= (1 + rng.uniform(-0.05, 0.04, 2)[slab].astype(np.float32))[..., None]
    img *= (1 + 0.06 * (_noise(h, w, 64, 22) - 0.5) + 0.03 * (_noise(h, w, 4, 23) - 0.5))[..., None]
    fv = vm % 0.9
    edge = np.minimum(np.minimum(fv, 0.9 - fv), np.minimum(um, 0.6 - um))
    img *= (1 - 0.1 * np.clip(1 - edge / 0.03, 0, 1))[..., None]
    img[(fv < 0.006) | (fv > 0.894)] *= 0.55
    for cu in (0.2, 0.4):
        hole = (um - cu) ** 2 + (fv - 0.45) ** 2 < 0.012**2
        img[hole] *= 0.45
    img = _mix(img, "#8D7A62", 0.3 * _noise(h, w, 32, 24) * np.clip(1 - edge / 0.08, 0, 1))
    return np.clip(img, 0, 1)


def tex_grate():
    """Cast-iron drain cover in its frame, one cover per image."""
    n = 128
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    u, v = (x + 0.5) / n, (y + 0.5) / n
    img = _canvas(n, n, "#5A5753")
    img *= (1 + 0.08 * (_noise(n, n, 16, 25) - 0.5))[..., None]
    frame = (np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v)) < 0.07)
    img[frame] = ghibli.hex_rgb("#A39D92")
    inner = ~frame
    slots = inner & (np.abs((u * 8) % 1 - 0.5) < 0.18) & (v > 0.16) & (v < 0.84)
    img[slots] = ghibli.hex_rgb("#2B2826")
    img = _mix(img, "#7A5A43", 0.25 * _noise(n, n, 8, 26) * inner)
    return np.clip(img, 0, 1)


def tex_earth():
    """Red laterite earth with dust and leaf litter, 2.5 m tile."""
    n = 512
    rng = np.random.default_rng(161)
    img = _canvas(n, n, "#9C6D4C")
    img = _mix(img, "#B58C5A", 0.6 * _noise(n, n, 96, 27))
    img = _mix(img, "#7C5641", 0.35 * _smooth(_noise(n, n, 48, 28), 0.55, 0.85))
    for col, count in (("#6B4A2E", 500), ("#B98B45", 450), ("#8A6A3A", 350), ("#C9B79A", 180)):
        ghibli.strokes(img, rng, count, (3, 8), (1.5, 3.5), ghibli.hex_rgb(col) - ghibli.hex_rgb("#9C6D4C"),
                       spread=math.pi)
    img *= (1 + 0.04 * (_noise(n, n, 3, 29) - 0.5))[..., None]
    return np.clip(img, 0, 1)


def tex_grass():
    """Median lawn: dusty mid green with bare soil patches, 2 m tile."""
    n = 512
    rng = np.random.default_rng(171)
    # dusty, trampled median verge: olive tufts, straw-dry patches and a lot of bare red earth
    img = _canvas(n, n, "#747A4A")
    img = _mix(img, "#9A9460", 0.55 * _noise(n, n, 64, 30))
    img = _mix(img, "#56603A", 0.35 * _noise(n, n, 24, 31))
    img = _mix(img, "#977052", 0.92 * _smooth(_noise(n, n, 80, 32), 0.42, 0.62))
    img = _mix(img, "#A88F6A", 0.5 * _smooth(_noise(n, n, 20, 33), 0.6, 0.8))
    ghibli.strokes(img, rng, 700, (6, 16), (1.5, 3), ghibli.hex_rgb("#A69E68") - ghibli.hex_rgb("#747A4A"),
                   angle=1.3, spread=0.6)
    ghibli.strokes(img, rng, 500, (6, 16), (1.5, 3), ghibli.hex_rgb("#4E5634") - ghibli.hex_rgb("#747A4A"),
                   angle=1.3, spread=0.6)
    for col, count in (("#6B4A2E", 250), ("#C9B79A", 160), ("#E8E4DA", 40)):  # litter, pebbles, paper
        ghibli.strokes(img, rng, count, (2, 5), (1.2, 2.5), ghibli.hex_rgb(col) - ghibli.hex_rgb("#747A4A"),
                       spread=math.pi)
    return np.clip(img, 0, 1)


def tex_verge():
    """Kerbside verge: grey-brown road dust over red laterite, gravel and stone chips, flattened litter
    and dry leaves, 3 m tile."""
    n = 1024
    rng = np.random.default_rng(191)
    base = "#8A7663"
    img = _canvas(n, n, base)
    img = _mix(img, "#A08C74", 0.5 * _noise(n, n, 180, 34))
    img = _mix(img, "#8E5F44", 0.4 * _smooth(_noise(n, n, 80, 35), 0.5, 0.85))  # red earth showing through
    img = _mix(img, "#8F8B84", 0.5 * _smooth(_noise(n, n, 60, 36), 0.45, 0.8))  # grey road dust / grit
    img = _mix(img, "#5E4E40", 0.3 * _smooth(_noise(n, n, 30, 38), 0.6, 0.85))  # damp, trodden
    grain = rng.random((n, n)).astype(np.float32)
    img[grain > 0.965] = img[grain > 0.965] * 0.45 + 0.55 * ghibli.hex_rgb("#BDB7AC")
    img[grain < 0.03] *= 0.62
    for col, count, size in (("#A7A298", 380, (3, 7)), ("#6F6A62", 300, (3, 6)), ("#C4BEB2", 160, (2, 5)),
                             ("#8C4E36", 50, (4, 8)), ("#3F3A35", 120, (2, 4))):
        for _ in range(count):  # gravel, stone chips and brick bits (~1-3 cm)
            r = rng.uniform(*size)
            _stamp(img, rng.uniform(0, n), rng.uniform(0, n), r, r * rng.uniform(0.6, 1.0), rng.uniform(0, math.pi),
                   ghibli.hex_rgb(col), amt=rng.uniform(0.6, 0.95), power=0.6)
    for col, count in (("#6B4A2E", 700), ("#A7803F", 600), ("#8A6A3A", 400), ("#556B34", 60)):
        ghibli.strokes(img, rng, count, (5, 12), (2.5, 5), ghibli.hex_rgb(col) - ghibli.hex_rgb(base), spread=math.pi)
    for col, count in (("#EDEBE4", 16), ("#3C6FB0", 4), ("#D9467A", 3), ("#E0A12A", 4), ("#C0C4C8", 6),
                       ("#2E2B28", 6)):
        for _ in range(count):  # flattened paper, plastic, foil and cigarette packets
            _stamp(img, rng.uniform(0, n), rng.uniform(0, n), rng.uniform(5, 14), rng.uniform(3, 8),
                   rng.uniform(0, math.pi), ghibli.hex_rgb(col), amt=0.9, power=0.4)
    img *= (1 + 0.05 * (_noise(n, n, 3, 37) - 0.5))[..., None]
    return np.clip(img, 0, 1)


def tex_mark(col):
    """Worn road paint, 2 m tile: chalky, dusty, flaked away in patches down to the concrete."""
    n = 512
    img = _canvas(n, n, col)
    wear = _noise(n, n, 40, 51)
    img = _mix(img, "#B3AEA4", np.clip(_smooth(wear, 0.5, 0.75) * 0.95, 0, 0.95))
    img = _mix(img, "#A6A196", 0.8 * _smooth(_noise(n, n, 8, 52), 0.62, 0.75))
    img = _mix(img, "#8E8980", 0.25 * _noise(n, n, 60, 53))
    img *= (1 + 0.06 * (_noise(n, n, 2, 54) - 0.5))[..., None]
    return np.clip(img, 0, 1)


def tex_asphalt():
    """Older asphalt (patches and side roads), 3 m tile."""
    n = 512
    rng = np.random.default_rng(181)
    img = _canvas(n, n, "#72706B")
    img *= (1 + 0.07 * (_noise(n, n, 96, 33) - 0.5) + 0.04 * (_noise(n, n, 16, 34) - 0.5))[..., None]
    speck = rng.random((n, n)) < 0.035
    img[speck] *= 1.12
    ghibli.strokes(img, rng, 300, (16, 50), (5, 12), 0.03, spread=math.pi)
    return np.clip(img, 0, 1)


# ------------------------------------------------ RGBA ground decals ---
# Alpha-blended overlays laid a few mm over the pavers / road: they break the tiling of the base
# textures with large-scale, hand-placed grime (kerb dirt, oil and dust stains, worn paint).
def tex_kerbdirt():
    """Red-brown dirt packed against the kerb: u 0 = kerb face .. 1 = 1 m inwards, v = 4 m along. RGBA."""
    h, w = 1024, 256
    rng = np.random.default_rng(201)
    u = ((np.arange(w) + 0.5) / w)[None, :]
    img = _canvas(h, w, "#86705C")
    img = _mix(img, "#9A8266", 0.55 * _noise(h, w, 48, 202))
    img = _mix(img, "#5E4130", 0.4 * _smooth(_noise(h, w, 20, 203), 0.55, 0.85))
    img = _mix(img, "#9D958A", 0.35 * _smooth(_noise(h, w, 32, 204), 0.5, 0.8) * u)  # grey road dust further in
    for col, count in (("#4E3626", 900), ("#B98B45", 500), ("#6B4A2E", 500), ("#C9B79A", 200), ("#556B34", 60)):
        ghibli.strokes(img, rng, count, (2, 7), (1.2, 3.0), ghibli.hex_rgb(col) - ghibli.hex_rgb("#86705C"), spread=math.pi)
    # ragged inner edge that wanders along the kerb, with blotches spilling past it
    edge = 0.18 + 0.5 * _noise(h, 1, 40, 205)[:, :1] ** 1.3 + 0.12 * (_noise(h, 1, 8, 206)[:, :1] - 0.5)
    a = 1 - _smooth(u, edge * 0.3, edge + 0.2)
    spill = _smooth(_noise(h, w, 14, 207), 0.58, 0.78) * (1 - _smooth(u, edge, edge + 0.35))
    a = np.maximum(a, 0.8 * spill)
    a *= 0.72 + 0.28 * _noise(h, w, 6, 208)
    a = np.clip(a * 0.8, 0, 1)
    return np.concatenate([np.clip(img, 0, 1), a[..., None]], axis=2)


def tex_verge_rgba():
    """Kerbside dirt verge as a decal: u 0 = kerb face .. 1 = the band's full width, v = 4 m along. RGBA.

    Reddish-brown compacted laterite and road dust packed against the kerb, loose gravel, stone chips
    and brick bits, flattened plastic, tyre tracks where scooters pull in, and a ragged, wandering
    outer edge that spills in blotches onto the asphalt."""
    h, w = 1024, 256
    rng = np.random.default_rng(241)
    u = ((np.arange(w) + 0.5) / w)[None, :]
    base = "#8A6F55"
    img = _canvas(h, w, base)
    img = _mix(img, "#A08469", 0.5 * _noise(h, w, 90, 242))
    img = _mix(img, "#8B5A3E", 0.45 * _smooth(_noise(h, w, 50, 243), 0.5, 0.85))  # red earth
    img = _mix(img, "#8E8980", (0.25 + 0.45 * u) * _smooth(_noise(h, w, 36, 244), 0.4, 0.8))  # grey road grit
    img = _mix(img, "#5A4A3C", 0.3 * _smooth(_noise(h, w, 22, 245), 0.6, 0.85))  # damp, trodden
    img = _mix(img, "#5F4A38", 0.35 * (1 - _smooth(u, 0.0, 0.12)))  # dark silt line against the kerb
    # tyre tracks: long darker, compacted bands (scooters pulling onto the verge)
    for _ in range(5):
        u0 = rng.uniform(0.3, 0.85)
        bend = (_noise(h, 1, 200, int(rng.integers(1_000_000)))[:, :1] - 0.5) * 0.25
        tr = np.exp(-(((u - u0 - bend) / rng.uniform(0.02, 0.04)) ** 2))
        on = _smooth(_noise(h, 1, 120, int(rng.integers(1_000_000)))[:, :1], 0.35, 0.6)
        img = _mix(img, "#5C5044", 0.35 * tr * on)
    grain = rng.random((h, w)).astype(np.float32)
    img[grain > 0.965] = img[grain > 0.965] * 0.45 + 0.55 * ghibli.hex_rgb("#BDB7AC")
    img[grain < 0.03] *= 0.6
    for col, count, size in (("#A7A298", 260, (2, 6)), ("#6F6A62", 220, (2, 5)), ("#C4BEB2", 120, (1.5, 4)),
                             ("#8C4E36", 40, (3, 7)), ("#3F3A35", 90, (1.5, 3.5))):
        for _ in range(count):  # gravel, stone chips and brick bits (~1-3 cm)
            r = rng.uniform(*size)
            _stamp(img, rng.uniform(0, w), rng.uniform(0, h), r, r * rng.uniform(0.6, 1.0), rng.uniform(0, math.pi),
                   ghibli.hex_rgb(col), amt=rng.uniform(0.6, 0.95), power=0.6)
    for col, count in (("#6B4A2E", 300), ("#A7803F", 260), ("#8A6A3A", 160), ("#556B34", 30)):
        ghibli.strokes(img, rng, count, (4, 10), (2, 4), ghibli.hex_rgb(col) - ghibli.hex_rgb(base), spread=math.pi)
    for col, count in (("#E4E1D8", 10), ("#3C6FB0", 3), ("#D9467A", 2), ("#E0A12A", 3), ("#C0C4C8", 4),
                       ("#2E2B28", 4)):
        for _ in range(count):  # flattened paper, plastic, foil and cigarette packets
            _stamp(img, rng.uniform(0, w * 0.85), rng.uniform(0, h), rng.uniform(4, 11), rng.uniform(3, 7),
                   rng.uniform(0, math.pi), ghibli.hex_rgb(col), amt=0.85, power=0.4)
    for _ in range(4):  # oil drips where bikes stand
        _stamp(img, rng.uniform(0.2, 0.8) * w, rng.uniform(0, h), rng.uniform(12, 30), rng.uniform(8, 18),
               rng.uniform(0, math.pi), ghibli.hex_rgb("#3A342E"), amt=0.4, power=1.2)
    img *= (1 + 0.05 * (_noise(h, w, 3, 246) - 0.5))[..., None]
    # coverage: solid at the kerb, a ragged edge wandering between 45 and 90 % of the band
    edge = 0.45 + 0.4 * _noise(h, 1, 90, 247)[:, :1] + 0.1 * (_noise(h, 1, 14, 248)[:, :1] - 0.5)
    a = 1 - _smooth(u, edge - 0.18, edge + 0.04)
    spill = _smooth(_noise(h, w, 16, 249), 0.6, 0.8) * (1 - _smooth(u, edge, edge + 0.3))
    a = np.maximum(a, 0.85 * spill)
    a *= 1 - 0.45 * _smooth(_noise(h, w, 9, 250), 0.68, 0.85) * _smooth(u, 0.2, 0.6)  # asphalt showing through
    a = np.clip(a * 0.97, 0, 1)
    return np.concatenate([np.clip(img, 0, 1), a[..., None]], axis=2)


STAIN_CELLS = 4  # tex_stains: 2 x 2 cells: oil, dust wash, red mud / paan, damp + gum


def tex_stains():
    """Four soft stain cards (512 px each) in a 2 x 2 atlas: cell k at u0 = (k % 2) / 2, v0 = (k // 2) / 2."""
    n, c = 1024, 512
    out = np.zeros((n, n, 4), dtype=np.float32)
    rng = np.random.default_rng(211)
    y, x = np.mgrid[0:c, 0:c].astype(np.float32)
    ux, vy = (x + 0.5) / c * 2 - 1, (y + 0.5) / c * 2 - 1
    specs = (("#433D36", 0.6, 212), ("#BDB19C", 0.55, 213), ("#6A4A3A", 0.5, 214), ("#4E4A42", 0.6, 215))
    for k, (col, amax, seed) in enumerate(specs):
        warp = 0.35 * (_noise(c, c, 96, seed) - 0.5)
        rad = np.sqrt((ux + warp) ** 2 + (vy - warp) ** 2)
        a = np.clip(1 - _smooth(rad, 0.35, 0.95), 0, 1) * (0.55 + 0.6 * _noise(c, c, 40, seed + 50))
        img = _canvas(c, c, col) * (1 + 0.14 * (_noise(c, c, 24, seed + 60) - 0.5))[..., None]
        if k == 0:  # oil: darker core, a drying ring, drips
            a = np.maximum(a, 0.9 * np.exp(-((rad - 0.55) / 0.06) ** 2) * _noise(c, c, 20, 216))
            for _ in range(40):
                _stamp(img, rng.uniform(80, 430), rng.uniform(80, 430), rng.uniform(4, 16), rng.uniform(3, 10),
                       rng.uniform(0, math.pi), ghibli.hex_rgb("#1F1C19"), amt=0.6)
        elif k == 2:  # red mud splash with paan spots
            a *= _smooth(_noise(c, c, 18, 217), 0.3, 0.7) + 0.3
            for _ in range(30):
                _stamp(img, rng.uniform(60, 450), rng.uniform(60, 450), rng.uniform(3, 12), rng.uniform(2, 7),
                       rng.uniform(0, math.pi), ghibli.hex_rgb("#6E3A2E"), amt=0.6)
        elif k == 3:  # damp patch peppered with gum
            for _ in range(14):
                cx, cy = rng.uniform(120, 390), rng.uniform(120, 390)
                _stamp(img, cx, cy, rng.uniform(4, 7), rng.uniform(4, 7), 0.0, ghibli.hex_rgb("#2E2A25"), amt=0.5)
        a = np.clip(a * amax, 0, 1)
        r0, c0 = (k // 2) * c, (k % 2) * c
        out[r0:r0 + c, c0:c0 + c, :3] = np.clip(img, 0, 1)
        out[r0:r0 + c, c0:c0 + c, 3] = a
    return out


MARK_V = 3.0  # stripe texture length along a marking (m)


def tex_mark_rgba(col):
    """Faded thermoplastic paint on ONE stripe: u = 0..1 across the stripe, v = 3 m along it. RGBA.

    Dust-greyed paint (albedo ~0.55, never fresh white), thinned by traffic in soft patches, with
    chipped, ragged long edges, bites broken out of them and flecks worn through to the asphalt."""
    h, w = 1024, 128
    rng = np.random.default_rng(223)
    u = ((np.arange(w) + 0.5) / w)[None, :]
    img = _canvas(h, w, col)
    img = _mix(img, "#A8A196", 0.42 + 0.25 * _noise(h, w, 40, 224))  # dust ground into the paint
    img = _mix(img, "#6E6A63", 0.3 * _smooth(_noise(h, w, 14, 225), 0.5, 0.8))  # tyre grime
    img *= (1 + 0.06 * (_noise(h, w, 2, 226) - 0.5))[..., None]
    a = 0.6 + 0.3 * _noise(h, w, 160, 227)  # evenly faded, patchy over metres
    a *= 1 - 0.55 * _smooth(_noise(h, w, 50, 230), 0.55, 0.8)  # worn thin where the tyres cross
    a *= 1 - 0.5 * _smooth(_noise(h, w, 3, 228), 0.6, 0.78)  # fine flecks worn through
    a *= 1 - 0.4 * _smooth(_noise(h, w, 12, 229), 0.62, 0.8)
    # ragged, chipped long edges: the paint line wanders a few % in, with bites taken out of it
    e = np.minimum(u, 1 - u)
    left = u < 0.5
    rag = np.where(left, _noise(h, 1, 6, 231), _noise(h, 1, 6, 232)) * 0.07 \
        + np.where(left, _noise(h, 1, 40, 233), _noise(h, 1, 40, 234)) * 0.06
    a *= _smooth(e, rag, rag + 0.025)
    for _ in range(70):  # bites broken out of the edges
        cy = rng.uniform(0, h)
        cx = rng.choice((0.0, w - 1.0)) + rng.normal(0, 0.04 * w)
        r = rng.uniform(0.06, 0.22) * w
        yy = np.arange(int(cy - r * 3), int(cy + r * 3)) % h
        q = ((u[0] * w - cx) / r) ** 2 + ((np.arange(int(cy - r * 3), int(cy + r * 3))[:, None] - cy) / (r * 2.5)) ** 2
        a[yy] *= np.clip(q, 0, 1) ** 0.5
    return np.concatenate([np.clip(img, 0, 1), np.clip(a, 0, 1)[..., None]], axis=2)


TEXTURES_RGBA = {
    "avenue_tex_kerbdirt": tex_kerbdirt,
    "avenue_tex_verge_a": tex_verge_rgba,
    "avenue_tex_stains": tex_stains,
    "avenue_tex_markw_a": lambda: tex_mark_rgba("#E8E6DE"),
    "avenue_tex_marky_a": lambda: tex_mark_rgba("#E6B92A"),
}


def texture_rgba(name):
    """Like texture() for the RGBA decal sheets (alpha kept)."""
    path = TEX_DIR / f"{name}.png"
    regen = os.environ.get("AVENUE_TEX_REGEN") == "1" and name not in _REGENERATED
    if regen or not path.exists():
        _REGENERATED.add(name)
        TEX_DIR.mkdir(parents=True, exist_ok=True)
        if name in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[name])
        arr = TEXTURES_RGBA[name]()
        h, w, _ = arr.shape
        img = bpy.data.images.new(name + "_gen", w, h, alpha=True)
        img.pixels.foreach_set(np.ascontiguousarray(arr, dtype=np.float32).ravel())  # arrays are built v-up
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
    img = bpy.data.images.load(str(path), check_existing=True)
    img.name = name
    return img


def _decal_material(kit, name, image, rough=0.95):
    """Alpha-blended overlay material (glTF alphaMode BLEND), texture colour and alpha."""
    if name in kit.MATS:
        return kit.MATS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True
    kit.MATS[name] = mat
    kit.TILE[name] = 1.0
    return mat


TEXTURES = {
    "avenue_tex_road": tex_road,
    "avenue_tex_mkerb_bw": lambda: tex_median_kerb("#EDEAE0"),
    "avenue_tex_mkerb_by": lambda: tex_median_kerb("#C4A94A"),
    "avenue_tex_kerb": tex_kerb,
    "avenue_tex_pavers_grey": tex_pavers_grey,
    "avenue_tex_pavers_red": tex_pavers_red,
    "avenue_tex_pavers_grey_h": lambda: tex_pavers_height(0.02, 131),
    "avenue_tex_pavers_red_h": lambda: tex_pavers_height(0.0, 141),
    "avenue_tex_tactile": tex_tactile,
    "avenue_tex_drain": tex_drain,
    "avenue_tex_grate": tex_grate,
    "avenue_tex_earth": tex_earth,
    "avenue_tex_grass": tex_grass,
    "avenue_tex_asphalt": tex_asphalt,
    "avenue_tex_kerb_broken": tex_kerb_broken,
    "avenue_tex_verge": tex_verge,
    "avenue_tex_mark_white": lambda: tex_mark("#E8E6DE"),
    "avenue_tex_mark_yellow": lambda: tex_mark("#E6B92A"),
}


_REGENERATED = set()


def texture(name):
    """Load blender/signs/avenue/<name>.png, generating it first if missing (or AVENUE_TEX_REGEN=1)."""
    path = TEX_DIR / f"{name}.png"
    regen = os.environ.get("AVENUE_TEX_REGEN") == "1" and name not in _REGENERATED
    if regen or not path.exists():
        _REGENERATED.add(name)
        TEX_DIR.mkdir(parents=True, exist_ok=True)
        if name in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[name])
        ghibli.save_image(name, TEXTURES[name]()[::-1], TEX_DIR)  # arrays are built v-up
    img = bpy.data.images.load(str(path), check_existing=True)
    img.name = name
    return img


def _bump(kit, name, image, distance, strength=1.0):
    """Render-only relief: a Bump node driven by `image` (a height map, or the colour texture's own
    luminance when image is None). Skipped for web builds (glTF drops bump anyway)."""
    mat = kit.MATS.get(name)
    if mat is None or getattr(kit, "WEB", False) or not mat.use_nodes:
        return
    nt = mat.node_tree
    if any(nd.type == "BUMP" for nd in nt.nodes):
        return
    bsdf = nt.nodes["Principled BSDF"]
    src = next((nd for nd in nt.nodes if nd.type == "TEX_IMAGE"), None)
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.image.colorspace_settings.name = "Non-Color"
        if src is not None and src.inputs["Vector"].links:
            nt.links.new(src.inputs["Vector"].links[0].from_socket, tex.inputs["Vector"])
        src = tex
    if src is None:
        return
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    if "Distance" in bump.inputs:
        bump.inputs["Distance"].default_value = distance
    nt.links.new(src.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def materials(kit):
    """Register the avenue materials (idempotent)."""
    tex = {
        "avenue_road": "avenue_tex_road",
        "avenue_mkerb_bw": "avenue_tex_mkerb_bw",
        "avenue_mkerb_by": "avenue_tex_mkerb_by",
        "avenue_kerb": "avenue_tex_kerb",
        "avenue_pavers_grey": "avenue_tex_pavers_grey",
        "avenue_pavers_red": "avenue_tex_pavers_red",
        "avenue_tactile": "avenue_tex_tactile",
        "avenue_drain": "avenue_tex_drain",
        "avenue_grate": "avenue_tex_grate",
        "avenue_earth": "avenue_tex_earth",
        "avenue_grass": "avenue_tex_grass",
        "avenue_side_road": "avenue_tex_asphalt",
        "avenue_kerb_broken": "avenue_tex_kerb_broken",
    }
    for name, img in tex.items():
        if name not in kit.MATS:
            ghibli.paint(kit, name, None, texture(img), rough=0.92)
    # settled, rocking pavers and ravelled aggregate catch raking sun (render only)
    _bump(kit, "avenue_pavers_grey", texture("avenue_tex_pavers_grey_h"), 0.012)
    _bump(kit, "avenue_pavers_red", texture("avenue_tex_pavers_red_h"), 0.012)
    _bump(kit, "avenue_road", None, 0.004, strength=0.6)
    _bump(kit, "avenue_kerb", None, 0.004, strength=0.7)

    # worn, dust-filled paint (coverage in alpha) and the grime overlays
    _decal_material(kit, "avenue_mark_white", texture_rgba("avenue_tex_markw_a"), rough=0.85)
    _decal_material(kit, "avenue_mark_yellow", texture_rgba("avenue_tex_marky_a"), rough=0.85)
    _decal_material(kit, "avenue_kerbdirt", texture_rgba("avenue_tex_kerbdirt"), rough=0.97)
    _decal_material(kit, "avenue_stains", texture_rgba("avenue_tex_stains"), rough=0.9)
    _decal_material(kit, "avenue_verge", texture_rgba("avenue_tex_verge_a"), rough=0.97)
    if "avenue_patch" not in kit.MATS:
        ghibli.paint(kit, "avenue_patch", "#A09E9A", texture("avenue_tex_asphalt"), rough=0.9)  # newer, darker
    if "avenue_soil" not in kit.MATS:
        ghibli.paint(kit, "avenue_soil", "#C9B8A8", texture("avenue_tex_earth"), rough=0.97)
    if "avenue_ramp" not in kit.MATS:
        ghibli.paint(kit, "avenue_ramp", "#E2DDD4", texture("avenue_tex_drain"), rough=0.9)
    if "avenue_slab" not in kit.MATS:
        ghibli.paint(kit, "avenue_slab", "#F2EEE6", texture("avenue_tex_drain"), rough=0.9)
    if "avenue_tar" not in kit.MATS:  # fresh bitumen patching: near black, a little glossy
        ghibli.paint(kit, "avenue_tar", "#6E6C68", texture("avenue_tex_asphalt"), rough=0.7)
    if "avenue_gravel" not in kit.MATS:
        ghibli.paint(kit, "avenue_gravel", "#B8B2AA", texture("avenue_tex_verge"), rough=0.97)
    flats = {
        "avenue_pothole": ("#35312D", 0.95),
        "avenue_oil": ("#3E3C39", 0.45),
        "avenue_manhole": ("#6E6A64", 0.6),
        "avenue_litter_paper": ("#E9E6DD", 0.9),
        "avenue_litter_blue": ("#3F6FAE", 0.6),
        "avenue_litter_pink": ("#D24C7E", 0.6),
        "avenue_litter_foil": ("#B9BDC0", 0.4),
        "avenue_litter_orange": ("#E08A2A", 0.6),
        "avenue_litter_cup": ("#C9B89A", 0.9),
        "avenue_void": ("#2A2622", 1.0),
        "avenue_katte": ("#DDD5C5", 0.95),
        "avenue_rim": ("#B7B1A5", 0.9),
        "avenue_leaf_a": ("#5A6A3C", 0.9),
        "avenue_leaf_b": ("#737C48", 0.9),
        "avenue_leaf_c": ("#475A36", 0.9),
        "avenue_hedge": ("#5B6B3E", 0.9),
        "avenue_bloom_mag": ("#C8367A", 0.85),
        "avenue_bloom_red": ("#E0542E", 0.85),
        "avenue_trunk": ("#5E4C3D", 0.95),
        "avenue_rail": ("#8E9392", 0.75),
        "avenue_rail_black": ("#2C2B29", 0.7),
        "avenue_rail_yellow": ("#D9AE2B", 0.75),
        "avenue_stud_amber": ("#F2A11A", 0.8),
        "avenue_stud_red": ("#D23A2C", 0.8),
        "avenue_litter_a": ("#8E6A45", 0.95),
        "avenue_litter_b": ("#A38A56", 0.95),
        "avenue_litter_c": ("#7E5B37", 0.95),
        "avenue_pod": ("#4B3628", 0.95),
        "avenue_stone": ("#9E998F", 0.9),
        "avenue_stone_dark": ("#6A655E", 0.9),
        "avenue_brickbat": ("#9A5E46", 0.95),
        "avenue_bed": ("#5E5448", 0.97),  # sand / grit bed under a missing paver
        "avenue_leaf_d": ("#6E7440", 0.85),
        "avenue_leaf_dry": ("#8C7F4E", 0.9),
    }
    for name, (col, rough) in flats.items():
        ghibli.paint(kit, name, col, rough=rough)


SMOOTH = {"avenue_soil", "avenue_leaf_a", "avenue_leaf_b", "avenue_leaf_c", "avenue_bloom_mag", "avenue_bloom_red",
          "avenue_trunk", "avenue_rail"}


# ========================================================= centreline ===
def _fillet(pts, radius, step_deg=4.0):
    """Round interior corners with circular arcs (tangent length clamped to half of each segment)."""
    if len(pts) < 3:
        return list(pts)
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        l1, l2 = math.dist(a, b), math.dist(b, c)
        d1 = ((b[0] - a[0]) / l1, (b[1] - a[1]) / l1)
        d2 = ((c[0] - b[0]) / l2, (c[1] - b[1]) / l2)
        turn = math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1])
        if abs(turn) < math.radians(1.0):
            out.append(b)
            continue
        half = math.tan(abs(turn) / 2)
        tan_len = min(radius * half, 0.5 * l1, 0.5 * l2)
        r = tan_len / half
        p_in = (b[0] - d1[0] * tan_len, b[1] - d1[1] * tan_len)
        sgn = 1 if turn > 0 else -1
        centre = (p_in[0] - d1[1] * r * sgn, p_in[1] + d1[0] * r * sgn)
        vx, vy = p_in[0] - centre[0], p_in[1] - centre[1]
        n = max(2, math.ceil(abs(turn) / math.radians(step_deg)))
        for k in range(n + 1):
            ang = turn * k / n
            ca, sa = math.cos(ang), math.sin(ang)
            out.append((centre[0] + vx * ca - vy * sa, centre[1] + vx * sa + vy * ca))
    out.append(pts[-1])
    return out


class Line:
    """Filleted centreline with mitred offsets: xy(s, t) = P(s) + t * M(s), M the miter vector."""

    def __init__(self, pts, fillet=FILLET_R):
        clean = [tuple(map(float, pts[0]))]
        for p in pts[1:]:
            if math.dist(p, clean[-1]) > 0.05:
                clean.append(tuple(map(float, p)))
        if len(clean) < 2:
            raise ValueError("avenue polyline needs two distinct points")
        self.raw = clean
        self.v = _fillet(clean, fillet)
        self.S = [0.0]
        for a, b in zip(self.v, self.v[1:]):
            self.S.append(self.S[-1] + math.dist(a, b))
        self.L = self.S[-1]
        self.d = []
        for a, b in zip(self.v, self.v[1:]):
            ln = math.dist(a, b) or 1.0
            self.d.append(((b[0] - a[0]) / ln, (b[1] - a[1]) / ln))
        normals = [(-dy, dx) for dx, dy in self.d]
        self.M = [normals[0]]
        for i in range(1, len(self.v) - 1):
            n0, n1 = normals[i - 1], normals[i]
            mx, my = n0[0] + n1[0], n0[1] + n1[1]
            ml = math.hypot(mx, my) or 1.0
            mx, my = mx / ml, my / ml
            scale = 1.0 / max(0.35, mx * n1[0] + my * n1[1])
            self.M.append((mx * scale, my * scale))
        self.M.append(normals[-1])
        self.inner = self.S[1:-1]

    def _seg(self, s):
        return min(max(bisect_right(self.S, s) - 1, 0), len(self.S) - 2)

    def xy(self, s, t=0.0):
        i = self._seg(s)
        s0, s1 = self.S[i], self.S[i + 1]
        u = (s - s0) / ((s1 - s0) or 1.0)
        (ax, ay), (bx, by) = self.v[i], self.v[i + 1]
        (mx0, my0), (mx1, my1) = self.M[i], self.M[i + 1]
        px, py = ax + (bx - ax) * u, ay + (by - ay) * u
        mx, my = mx0 + (mx1 - mx0) * u, my0 + (my1 - my0) * u
        return (px + t * mx, py + t * my)

    def angle(self, s):
        """Heading of travel at s, radians."""
        dx, dy = self.d[self._seg(s)]
        return math.atan2(dy, dx)

    def stations(self, s0, s1):
        """Polyline vertex positions strictly inside (s0, s1)."""
        lo, hi = min(s0, s1), max(s0, s1)
        inner = [s for s in self.inner if lo + 1e-4 < s < hi - 1e-4]
        return inner if s0 <= s1 else inner[::-1]

    @staticmethod
    def project_on(pts, x, y):
        best, best_s, acc = 1e18, 0.0, 0.0
        for a, b in zip(pts, pts[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln2 = dx * dx + dy * dy or 1e-9
            u = min(1.0, max(0.0, ((x - a[0]) * dx + (y - a[1]) * dy) / ln2))
            d = (a[0] + dx * u - x) ** 2 + (a[1] + dy * u - y) ** 2
            if d < best:
                best, best_s = d, acc + u * math.sqrt(ln2)
            acc += math.sqrt(ln2)
        return best_s

    def from_raw(self, s_raw):
        """s along the input polyline -> s along the filleted line."""
        acc = 0.0
        pts = self.raw
        for a, b in zip(pts, pts[1:]):
            ln = math.dist(a, b)
            if s_raw <= acc + ln or b is pts[-1]:
                u = min(1.0, max(0.0, (s_raw - acc) / (ln or 1.0)))
                x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
                return self.project_on(self.v, x, y)
            acc += ln
        return self.L


# ========================================================= geometry ===
def _newell(pts):
    nx = ny = nz = 0.0
    for i, (x0, y0, z0) in enumerate(pts):
        x1, y1, z1 = pts[(i + 1) % len(pts)]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return nx, ny, nz


class Acc:
    """Per-material geometry with explicit UVs, flushed as one kit.mesh_object per material."""

    def __init__(self, line):
        self.line = line
        self.parts = {}

    def _part(self, mat):
        return self.parts.setdefault(mat, ([], [], []))

    def add(self, mat, xyz, uvs):
        verts, faces, fuv = self._part(mat)
        base = len(verts)
        verts.extend(xyz)
        faces.append(tuple(range(base, base + len(xyz))))
        fuv.append(list(uvs))

    def mesh(self, mat, verts_xyz, faces, uv_scale=1.0):
        """Shared-vertex mesh (props); planar top-down UVs."""
        verts, fl, fuv = self._part(mat)
        base = len(verts)
        verts.extend(verts_xyz)
        for f in faces:
            fl.append(tuple(base + i for i in f))
            fuv.append([(verts_xyz[i][0] / uv_scale, verts_xyz[i][1] / uv_scale + verts_xyz[i][2] / uv_scale)
                        for i in f])

    def face(self, mat, stz, uvs, want=None):
        """Face in road coordinates (s, t, z); flipped to agree with `want` (an (s, t, z) direction)."""
        if want is not None:
            n = _newell(stz)
            if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
                stz, uvs = stz[::-1], uvs[::-1]
        self.add(mat, [(*self.line.xy(s, t), z) for s, t, z in stz], uvs)

    def strip(self, mat, s0, s1, t0, t1, z, uv, zfn=None):
        """Horizontal band [s0, s1] x [t0, t1] split at the polyline vertices."""
        ss = [s0, *self.line.stations(s0, s1), s1]
        for a, b in zip(ss, ss[1:]):
            pts = [(a, t0), (b, t0), (b, t1), (a, t1)]
            self.face(mat, [(s, t, zfn(s, t) if zfn else z) for s, t in pts], [uv(s, t) for s, t in pts],
                      want=(0, 0, 1))

    def sbox(self, mat, s, t, z, ls, lt, h, uv_scale=0.5):
        """Box aligned with the road at (s, t), base z, no bottom face."""
        s0, s1, t0, t1, z1 = s - ls / 2, s + ls / 2, t - lt / 2, t + lt / 2, z + h
        top = [(s0, t0, z1), (s1, t0, z1), (s1, t1, z1), (s0, t1, z1)]
        self.face(mat, top, [(a / uv_scale, b / uv_scale) for a, b, _ in top], want=(0, 0, 1))
        sides = (((s0, t0), (s1, t0), (0, -1)), ((s1, t0), (s1, t1), (1, 0)),
                 ((s1, t1), (s0, t1), (0, 1)), ((s0, t1), (s0, t0), (-1, 0)))
        for (sa, ta), (sb, tb), (ns, nt) in sides:
            q = [(sa, ta, z), (sb, tb, z), (sb, tb, z1), (sa, ta, z1)]
            ln = math.hypot(sb - sa, tb - ta)
            self.face(mat, q, [(0, 0), (ln / uv_scale, 0), (ln / uv_scale, h / uv_scale), (0, h / uv_scale)],
                      want=(ns, nt, 0))

    def densify(self, pts, closed):
        """Insert polyline stations into path segments so offsets follow bends."""
        out = []
        n = len(pts)
        for i in range(n if closed else n - 1):
            a, b = pts[i], pts[(i + 1) % n]
            out.append(a)
            if abs(b[0] - a[0]) > 1e-6:
                for s in self.line.stations(a[0], b[0]):
                    u = (s - a[0]) / (b[0] - a[0])
                    out.append((s, a[1] + (b[1] - a[1]) * u))
        if not closed:
            out.append(pts[-1])
        return out

    def sweep(self, mat, pts, profile, z0, v_tile, closed=False, caps=False):
        """Extrude `profile` [(offset, dz, u)] along a path in (s, t); +offset = right of travel."""
        pts = self.densify(pts, closed)
        n = len(pts)
        seg_n = []
        for i in range(n if closed else n - 1):
            a, b = pts[i], pts[(i + 1) % n]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) or 1.0
            seg_n.append((dy / ln, -dx / ln))
        normals = []
        for i in range(n):
            if closed:
                n0, n1 = seg_n[i - 1], seg_n[i % len(seg_n)]
            else:
                n0 = seg_n[max(i - 1, 0)]
                n1 = seg_n[min(i, len(seg_n) - 1)]
            mx, my = n0[0] + n1[0], n0[1] + n1[1]
            ml = math.hypot(mx, my) or 1.0
            mx, my = mx / ml, my / ml
            k = 1.0 / max(0.4, mx * n1[0] + my * n1[1])
            normals.append((mx * k, my * k))
        vs = [0.0]
        for i in range(1, n + (1 if closed else 0)):
            vs.append(vs[-1] + math.dist(pts[i - 1], pts[i % n]))
        ring = [[(p[0] + nm[0] * off, p[1] + nm[1] * off, z0 + dz) for off, dz, _ in profile]
                for p, nm in zip(pts, normals)]
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            nav = ((normals[i][0] + normals[j][0]) / 2, (normals[i][1] + normals[j][1]) / 2)
            for k in range(len(profile) - 1):
                (o0, z0k, u0), (o1, z1k, u1) = profile[k], profile[k + 1]
                want = (nav[0] * (z1k - z0k), nav[1] * (z1k - z0k), -(o1 - o0))
                quad = [ring[i][k], ring[j][k], ring[j][k + 1], ring[i][k + 1]]
                uv = [(u0, vs[i] / v_tile), (u0, vs[i + 1] / v_tile), (u1, vs[i + 1] / v_tile), (u1, vs[i] / v_tile)]
                self.face(mat, quad, uv, want=want)
        if caps and not closed:
            for idx, sign in ((0, -1), (n - 1, 1)):
                a, b = pts[max(idx - 1, 0)], pts[min(idx + 1, n - 1)]
                d = (b[0] - a[0], b[1] - a[1])
                cap = ring[idx]
                self.face(mat, cap, [(o, dz) for o, dz, _ in profile], want=(d[0] * sign, d[1] * sign, 0))

    def blob(self, mat, x, y, z, rx, ry, rz, rng, segs=9, rings=6, jitter=0.07):
        """Low-poly smooth ellipsoid (shrubs, canopies) in local xy, base near z."""
        verts = [(x, y, z + 2 * rz)]
        rot = rng.uniform(0, math.tau)
        for r in range(1, rings):
            phi = math.pi * r / rings
            for k in range(segs):
                th = rot + math.tau * k / segs
                j = 1 + rng.uniform(-jitter, jitter)
                verts.append((x + rx * j * math.sin(phi) * math.cos(th), y + ry * j * math.sin(phi) * math.sin(th),
                              z + rz * (1 + math.cos(phi)) * (1 + rng.uniform(-jitter, jitter) * 0.5)))
        verts.append((x, y, z + rz * 0.05))
        faces = [(0, 1 + k, 1 + (k + 1) % segs) for k in range(segs)]
        for r in range(rings - 2):
            b0, b1 = 1 + r * segs, 1 + (r + 1) * segs
            for k in range(segs):
                faces.append((b0 + k, b1 + k, b1 + (k + 1) % segs, b0 + (k + 1) % segs))
        last = len(verts) - 1
        b0 = 1 + (rings - 2) * segs
        faces += [(b0 + k, last, b0 + (k + 1) % segs) for k in range(segs)]
        self.mesh(mat, verts, faces)

    def cyl(self, mat, x, y, z, r, h, segs=6, r_top=None):
        """Upright prism with a top cap."""
        rt = r if r_top is None else r_top
        verts = []
        for k in range(segs):
            a = math.tau * k / segs
            verts.append((x + r * math.cos(a), y + r * math.sin(a), z))
            verts.append((x + rt * math.cos(a), y + rt * math.sin(a), z + h))
        faces = [(2 * k, 2 * ((k + 1) % segs), 2 * ((k + 1) % segs) + 1, 2 * k + 1) for k in range(segs)]
        faces.append(tuple(2 * k + 1 for k in range(segs)))
        self.mesh(mat, verts, faces, uv_scale=0.5)

    def bar(self, mat, p, q, w, h):
        """Square bar between local 3D points p and q."""
        dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
        ln = math.sqrt(dx * dx + dy * dy + dz * dz)
        if ln < 1e-6:
            return
        hx, hy = -dy / (math.hypot(dx, dy) or 1) * w / 2, dx / (math.hypot(dx, dy) or 1) * w / 2
        corners = [(hx, hy, -h / 2), (-hx, -hy, -h / 2), (-hx, -hy, h / 2), (hx, hy, h / 2)]
        verts = [(p[0] + cx, p[1] + cy, p[2] + cz) for cx, cy, cz in corners]
        verts += [(q[0] + cx, q[1] + cy, q[2] + cz) for cx, cy, cz in corners]
        faces = [(4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3)]
        self.mesh(mat, verts, faces, uv_scale=0.5)

    def flush(self, kit, prefix):
        made = []
        for mat, (verts, faces, fuv) in self.parts.items():
            if not faces:
                continue
            obj = kit.mesh_object(f"{prefix}_{mat}", verts, faces, mat, uvs=fuv)
            if mat in SMOOTH:
                obj.data.shade_smooth()
            made.append(obj)
        self.parts.clear()
        return made


# ======================================================== footpath run ===
class Run:
    """A kerbed footpath strip in its own frame: a runs along the kerb, b from the kerb face inwards.

    (s, t) = origin + a * along + b * into.
    """

    def __init__(self, av, side, a0, a1, width, origin, along, into, on_avenue, drain_w, paver):
        self.av, self.side = av, side
        self.a0, self.a1, self.width = a0, a1, width
        self.origin, self.along, self.into = origin, along, into
        self.on_avenue = on_avenue
        self.drain_w = drain_w
        self.paver = paver
        self.ramps = []  # (a_centre, width, flare, drop)
        self.paint = []  # painted-kerb intervals
        self.holes = []  # dug-up intervals
        self.broken = []  # chipped / sunken kerb stones (a0, a1)
        self.broken_d = []  # (a0, a1, depth)
        self.caps = [False, False]
        self.kerb_paint = "avenue_mkerb_bw"  # painted-kerb colours on this run

    def st(self, a, b):
        return (self.origin[0] + a * self.along[0] + b * self.into[0],
                self.origin[1] + a * self.along[1] + b * self.into[1])

    def vec(self, wa, wb, wz=0.0):
        return (wa * self.along[0] + wb * self.into[0], wa * self.along[1] + wb * self.into[1], wz)

    def drop(self, a, b):
        best = 0.0
        for ac, w, f, dmax in self.ramps:
            da = abs(a - ac)
            if da >= w / 2 + f:
                continue
            phi = 1.0 if da <= w / 2 else 1 - (da - w / 2) / f
            best = max(best, phi * dmax * max(0.0, 1 - b / RAMP_L))
        return best

    def z(self, a, b):
        return self.av.zt - self.drop(a, b)

    def splits(self, a0, a1):
        mid = self.av.line.stations(a0, a1) if self.on_avenue else []
        return [a0, *mid, a1]

    def quad(self, mat, abz, uvs, want):
        self.av.E.face(mat, [(*self.st(a, b), z) for a, b, z in abz], uvs, want=want)

    def band(self, mat, a, b, b0, b1, uv, dz=0.0):
        for p, q in zip(self.splits(a, b)[:-1], self.splits(a, b)[1:]):
            pts = [(p, b0), (q, b0), (q, b1), (p, b1)]
            self.quad(mat, [(x, y, self.z(x, y) + dz) for x, y in pts], [uv(x, y) for x, y in pts],
                      want=(0, 0, 1))

    def cuts(self):
        cuts = {self.a0, self.a1}
        for ac, w, f, _ in self.ramps:
            cuts.update((ac - w / 2 - f, ac - w / 2, ac + w / 2, ac + w / 2 + f))
        for p0, p1 in self.paint + self.holes + self.broken:
            cuts.update((p0, p1))
        if self.on_avenue:
            cuts.update(self.av.line.stations(self.a0, self.a1))
        return sorted(c for c in cuts if self.a0 - 1e-6 <= c <= self.a1 + 1e-6)

    def build(self):
        av = self.av
        z0, zt = av.z0, av.zt
        bo = self.width - self.drain_w
        hb = self.hole_b()

        def puv(a, b):
            return (b / PAVER_TILE, a / PAVER_TILE)

        cuts = self.cuts()
        for a, b in zip(cuts, cuts[1:]):
            if b - a < 1e-4:
                continue
            mid = 0.5 * (a + b)
            painted = any(p0 - 1e-6 <= mid <= p1 + 1e-6 for p0, p1 in self.paint)
            kmat, vt = (self.kerb_paint, 2.0) if painted else ("avenue_kerb", 2.0)
            in_ramp = self.drop(mid, 0) > 1e-6
            hole = any(h0 - 1e-6 <= mid <= h1 + 1e-6 for h0, h1 in self.holes)
            brk = next((d for k0, k1, d in self.broken_d if k0 - 1e-6 <= mid <= k1 + 1e-6), 0.0) if not in_ramp else 0.0
            if brk:
                kmat, vt = "avenue_kerb_broken", 1.0
            za, zb = self.z(a, 0) - brk, self.z(b, 0) - brk
            ch = KERB_CHAMFER
            self.quad(kmat, [(a, 0, z0), (b, 0, z0), (b, 0, zb - ch), (a, 0, za - ch)],
                      [(0, a / vt), (0, b / vt), (0.41, b / vt), (0.41, a / vt)], want=self.vec(0, -1))
            self.quad(kmat, [(a, 0, za - ch), (b, 0, zb - ch), (b, ch, self.z(b, ch) - brk), (a, ch, self.z(a, ch) - brk)],
                      [(0.41, a / vt), (0.41, b / vt), (0.47, b / vt), (0.47, a / vt)], want=self.vec(0, -1, 1))
            self.quad(kmat, [(a, ch, self.z(a, ch) - brk), (b, ch, self.z(b, ch) - brk),
                             (b, KERB_W, self.z(b, KERB_W) - brk), (a, KERB_W, self.z(a, KERB_W) - brk)],
                      [(0.47, a / vt), (0.47, b / vt), (1.0, b / vt), (1.0, a / vt)], want=(0, 0, 1))
            if brk:  # the broken stone sits below the paving: show the paver bed edge
                self.quad("avenue_kerb_broken", [(a, KERB_W, self.z(a, KERB_W) - brk), (b, KERB_W, self.z(b, KERB_W) - brk),
                                                 (b, KERB_W, self.z(b, KERB_W)), (a, KERB_W, self.z(a, KERB_W))],
                          [(0, 0), (1, 0), (1, 0.1), (0, 0.1)], want=self.vec(0, -1))
            if hole:
                self.band(self.paver, a, b, hb, bo, puv)
            else:
                ruv = (lambda x, y: (y / 0.6, x / 1.8)) if in_ramp else puv
                self.band("avenue_ramp" if in_ramp else self.paver, a, b, KERB_W, RAMP_L, ruv)
                self.band(self.paver, a, b, RAMP_L, bo, puv)
            if self.drain_w:
                self.band("avenue_drain", a, b, bo, self.width, lambda x, y: ((y - bo) / self.drain_w, x / 1.8))
            self.quad(self.paver, [(a, self.width, z0 - 0.03), (b, self.width, z0 - 0.03), (b, self.width, zt),
                                   (a, self.width, zt)],
                      [(0, a / PAVER_TILE), (0, b / PAVER_TILE), (0.12, b / PAVER_TILE), (0.12, a / PAVER_TILE)],
                      want=self.vec(0, 1))
        for idx, a in ((0, self.a0), (1, self.a1)):
            if not self.caps[idx]:
                continue
            sign = -1 if idx == 0 else 1
            pts = [(a, 0, z0 - 0.03), (a, self.width, z0 - 0.03), (a, self.width, zt), (a, KERB_W, self.z(a, KERB_W)),
                   (a, 0, self.z(a, 0))]
            self.quad("avenue_kerb", pts, [(b / 2, z / 2) for _, b, z in pts], want=self.vec(sign, 0))
        for ac, w, f, dmax in self.ramps:
            if dmax > KERB_H * 0.8:  # crossing ramp: tactile warning pad on the slope
                pad = [(ac - w / 2 + 0.2, 0.3), (ac + w / 2 - 0.2, 0.3), (ac + w / 2 - 0.2, 0.9), (ac - w / 2 + 0.2, 0.9)]
                self.quad("avenue_tactile", [(x, y, self.z(x, y) + 0.005) for x, y in pad],
                          [((y - 0.3) / 0.3, x / 0.6) for x, y in pad], want=(0, 0, 1))
        for h0, h1 in self.holes:
            self.dug_up(h0, h1, hb)

    def hole_b(self):
        """Dug-up trenches take the kerb-side part of the path, leaving a walkable strip."""
        return min(2.3, self.width - self.drain_w - 0.6)

    def dug_up(self, h0, h1, bo):
        """Paving lifted for cable work: earth floor, cut edges, a soil heap and loose slabs."""
        av, rng = self.av, self.av.rng
        E = av.E
        zf = av.zt - 0.1
        self.band("avenue_soil", h0, h1, KERB_W, bo, lambda a, b: (b / 2.5, a / 2.5), dz=-0.1)
        for a, sign in ((h0, 1), (h1, -1)):
            self.quad(self.paver, [(a, KERB_W, zf), (a, bo, zf), (a, bo, av.zt), (a, KERB_W, av.zt)],
                      [(0, 0), (bo / 1.6, 0), (bo / 1.6, 0.06), (0, 0.06)], want=self.vec(sign, 0))
        for b, sign in ((KERB_W, 1), (bo, -1)):
            self.quad("avenue_kerb" if sign > 0 else self.paver,
                      [(h0, b, zf), (h1, b, zf), (h1, b, av.zt), (h0, b, av.zt)],
                      [(0, h0 / 2), (0, h1 / 2), (0.2, h1 / 2), (0.2, h0 / 2)], want=self.vec(0, sign))
        # soil heap in the trench
        ac = h0 + (h1 - h0) * rng.uniform(0.3, 0.7)
        s, t = self.st(ac, (KERB_W + bo) / 2)
        x, y = av.line.xy(s, t)
        E.blob("avenue_soil", x, y, zf - 0.03, 0.55, 0.45, 0.2, rng, segs=8, rings=4, jitter=0.2)
        # loose slabs leaning on the kerb side and a pile of lifted pavers on the path
        for k in range(3):
            a = h0 + 0.5 + k * 0.35
            self._slab(a, bo + 0.45, 0.55, 0.8, 0.06, av.zt + 0.01 + k * 0.06, rng.uniform(-12, 12), "avenue_slab")
        for k in range(6):
            a = h1 + 0.3 + rng.uniform(0, 1.2)
            b = rng.uniform(KERB_W + 0.3, bo - 0.3)
            self._slab(a, b, 0.2, 0.1, 0.06, av.zt + (0.06 if k > 3 else 0.0), rng.uniform(-40, 40), self.paver)

    def _slab(self, a, b, la, lb, h, z, rot_deg, mat, tilt=0.04):
        """Loose block lying at (a, b), rotated in plan, slightly tilted."""
        av = self.av
        s, t = self.st(a, b)
        cx, cy = av.line.xy(s, t)
        ang = av.line.angle(s) + math.radians(rot_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        tilt = av.rng.uniform(-tilt, tilt)
        verts = []
        for dz in (0.0, h):
            for ea, eb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                px, py = ea * la / 2, eb * lb / 2
                verts.append((cx + px * ca - py * sa, cy + px * sa + py * ca, z + dz + px * tilt))
        faces = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        av.E.mesh(mat, verts, faces, uv_scale=1.6)


# ============================================================ avenue ===
class Avenue:
    def __init__(self, kit, polyline, carriage_w, median_w, foot_w, seed, junctions, driveways, z0):
        self.kit = kit
        self.line = Line(polyline)
        self.L = self.line.L
        self.E = Acc(self.line)
        self.rng = random.Random(seed * 7919 + 13)
        self.grng = random.Random(seed * 104729 + 71)  # grime / entropy: own stream, layout unchanged
        self.works = []  # (side, s0, s1) road-works trenches: no parking there
        self.seed = seed
        self.c = carriage_w / 2
        self.m = median_w / 2
        self.fw = foot_w
        self.B = self.c + foot_w
        self.z0 = z0
        self.zt = z0 + KERB_H
        self.zm = z0 + MEDIAN_H
        self.R = min(CORNER_R, foot_w - 0.5)
        self.lanes_w = min(2 * LANE_W, self.c - self.m - 1.5)
        self.shoulder_t = self.m + self.lanes_w  # lane/shoulder boundary
        self.junctions = []
        for j in junctions or ():
            s = self.line.from_raw(float(j["s"]))
            w = float(j.get("width", 10.0))
            self.junctions.append({"s": s, "width": w, "side": j.get("side", "both"),
                                   "stub": float(j.get("stub", STUB_LEN)),
                                   "z1": s - w / 2 - self.R - 2.7, "z2": s + w / 2 + self.R + 2.7})
        self.junctions.sort(key=lambda j: j["s"])
        self.driveways = []
        for d in driveways or ():
            if isinstance(d, dict):
                s, side, w = d["s"], d.get("side", "both"), d.get("width", 3.6)
            elif isinstance(d, (tuple, list)):
                s, side, w = d[0], d[1] if len(d) > 1 else "both", 3.6
            else:
                s, side, w = d, "both", 3.6
            s = self.line.from_raw(float(s))
            for sg in self.sides_of(side):
                self.driveways.append((s, sg, float(w)))
        self.pits_st = []
        self.out = {"tree_pits": [], "parking_slots": [], "pole_spots": [], "bus_stop_spots": [],
                    "crossings": [], "road_works": [], "dug": [], "footprints": {"carriageway": [], "median": [], "footpaths": []}}

    @staticmethod
    def sides_of(side):
        return {"both": (1, -1), "left": (1,), "right": (-1,)}.get(side, (1, -1))

    def xyz(self, s, t, z):
        x, y = self.line.xy(s, t)
        return {"x": round(x, 3), "y": round(y, 3), "z": round(z, 3)}

    def jside(self, j, side):
        return side in self.sides_of(j["side"])

    def near_junction(self, s, margin):
        return any(j["z1"] - 1.5 - margin < s < j["z2"] + 1.5 + margin for j in self.junctions)

    # ---------------------------------------------------------- plan ---
    def plan(self):
        rng = self.rng
        self.bus = {1: [], -1: []}
        for side, first in ((1, 45.0), (-1, 170.0)):
            s = first
            while s < self.L - 15:
                for _ in range(8):
                    if not self.near_junction(s, 8) and not self._blocked_drive(s, side, 7):
                        self.bus[side].append(s)
                        break
                    s += 6.0
                s += 250.0
        # dirt shoulders (scooter parking) and parking slots
        self.earth = {1: [], -1: []}
        for side in (1, -1):
            s = rng.uniform(2, 20)
            while s < self.L - 5:
                ln = rng.uniform(10, 32)
                if rng.random() < 0.55:
                    self.earth[side].append((s, min(s + ln, self.L - 1)))
                s += ln + rng.uniform(8, 30)
        g = random.Random(self.seed * 3301 + 17)  # own stream: the layout above is unchanged
        self.verge_phase = {1: g.uniform(0, 20), -1: g.uniform(0, 20)}
        self.earth_w = {sd: [(e0, e1, g.uniform(2.0, 2.8)) for e0, e1 in self.earth[sd]] for sd in (1, -1)}
        # dug-up footpath: about one per 200 m
        self.dug = []
        for k in range(max(1, round(self.L / 200))):
            for _ in range(20):
                side = rng.choice((1, -1))
                s = rng.uniform(20 + k * 200, min(self.L - 20, 180 + k * 200))
                if not (self.near_junction(s, 10) or self._blocked_drive(s, side, 6) or self._near_bus(s, side, 10)):
                    self.dug.append((side, s, s + 3.2))
                    self.out["dug"].append({"side": side, "s0": round(s, 2), "s1": round(s + 3.2, 2)})
                    break

    def _blocked_drive(self, s, side, margin):
        return any(sd == side and abs(s - ds) < w / 2 + margin for ds, sd, w in self.driveways)

    def _near_bus(self, s, side, margin):
        return any(abs(s - b) < margin for b in self.bus.get(side, ()))

    # ------------------------------------------------------ carriageway ---
    def carriageway(self):
        E, c = self.E, self.c
        for side in (1, -1):
            voff = 0.0 if side > 0 else 0.5

            def uv(s, t, voff=voff):
                return (0.002 + abs(t) / c * 0.996, s / PANEL_TILE + voff)

            E.strip("avenue_road", 0.0, self.L, 0.0, side * c, self.z0, uv)
        ring = [self.line.xy(s, c) for s in [0.0, *self.line.inner, self.L]]
        ring += [self.line.xy(s, -c) for s in [self.L, *self.line.inner[::-1], 0.0]]
        self.out["footprints"]["carriageway"].append(_ccw(ring))

    def markings(self):
        E, z = self.E, self.z0 + MARK_Z
        m, sh = self.m, self.shoulder_t
        box = [(j["z1"] - 4.8, j["z2"] + 4.8) for j in self.junctions]
        gaps = [(j["z1"] - 2.5, j["z2"] + 2.5) for j in self.junctions]

        def intervals(blocks, lo=0.0, hi=None):
            hi = self.L if hi is None else hi
            out, cur = [], lo
            for b0, b1 in sorted(blocks):
                if b1 <= cur:
                    continue
                if b0 > cur:
                    out.append((cur, min(b0, hi)))
                cur = max(cur, b1)
            if cur < hi:
                out.append((cur, hi))
            return [(a, b) for a, b in out if b - a > 0.2]

        def along_s(t0, t1):
            """Stripe-local UVs for a marking running along s between offsets t0 and t1."""
            return lambda s, t: ((t - t0) / (t1 - t0), s / MARK_V)

        def across_s(s0, s1):
            """Stripe-local UVs for a marking running across the road (stop lines)."""
            return lambda s, t: ((s - s0) / (s1 - s0), t / MARK_V)

        rng = random.Random(self.seed * 53 + 5)

        def worn_line(mat, a, b, t0, t1):
            """A long line worn through in places: gaps of 0.5-4 m every 8-40 m."""
            s = a
            while s < b:
                e = min(b, s + rng.uniform(8, 40))
                E.strip(mat, s, e, t0, t1, z, along_s(t0, t1))
                s = e + (rng.uniform(0.5, 4.0) if rng.random() < 0.6 else 0.0) + 0.01

        lane_t = m + self.lanes_w / 2
        for side in (1, -1):
            # solid yellow by the median (stops with the median), solid white at the shoulder
            for a, b in intervals(gaps):
                worn_line("avenue_mark_yellow", a + 0.8, b - 0.8, side * (m + 0.25), side * (m + 0.37))
            for a, b in intervals(box):
                worn_line("avenue_mark_white", a, b, side * (sh - 0.06), side * (sh + 0.06))
                s = a + (self.seed * 1.7) % 7.5
                while s + 3.0 <= b:
                    roll = rng.random()
                    if roll > 0.1:  # the odd dash is gone entirely, others are scuffed short
                        d0 = rng.uniform(0.0, 0.8) if roll < 0.35 else 0.0
                        d1 = rng.uniform(0.0, 1.2) if roll > 0.8 else 0.0
                        E.strip("avenue_mark_white", s + d0, s + 3.0 - d1, side * (lane_t - 0.06),
                                side * (lane_t + 0.06), z, along_s(side * (lane_t - 0.06), side * (lane_t + 0.06)))
                    s += 7.5
        for j in self.junctions:
            for sz in (j["z1"], j["z2"]):
                t = -self.c + 0.45
                while t + 0.5 <= self.c - 0.4:
                    roll = rng.random()
                    if roll < 0.2:  # stripe worn through across the wheel path
                        cut = rng.uniform(-1.0, 0.6)
                        E.strip("avenue_mark_white", sz - 1.5, sz + cut, t, t + 0.5, z, along_s(t, t + 0.5))
                        E.strip("avenue_mark_white", sz + cut + rng.uniform(0.3, 0.8), sz + 1.5, t, t + 0.5, z,
                                along_s(t, t + 0.5))
                    elif roll < 0.92:
                        E.strip("avenue_mark_white", sz - 1.5 + rng.uniform(0, 0.25), sz + 1.5 - rng.uniform(0, 0.25),
                                t, t + 0.5, z, along_s(t, t + 0.5))
                    t += 1.0
                self.out["crossings"].append({"a": self.line.xy(sz, -self.B), "b": self.line.xy(sz, self.B),
                                              "width": 3.0})
            # stop lines: left carriageway approaches from lower s, right from higher s
            E.strip("avenue_mark_white", j["z1"] - 3.3, j["z1"] - 3.0, m + 0.1, sh, z, across_s(j["z1"] - 3.3, j["z1"] - 3.0))
            E.strip("avenue_mark_white", j["z2"] + 3.0, j["z2"] + 3.3, -sh, -(m + 0.1), z,
                    across_s(j["z2"] + 3.0, j["z2"] + 3.3))

    def patches(self):
        """Old asphalt patches, a trench reinstatement and a couple of potholes by the kerb."""
        E, rng = self.E, self.rng
        n = max(2, round(self.L / 45))
        for _ in range(n):
            s = rng.uniform(5, self.L - 5)
            if self.near_junction(s, 0):
                continue
            side = rng.choice((1, -1))
            if rng.random() < 0.4:  # rectangular trench patch across a lane or two
                t0 = self.m + rng.choice((0.2, LANE_W))
                t1 = min(self.c - 0.1, t0 + rng.uniform(3.0, 6.5))
                ln = rng.uniform(1.0, 1.8)
                E.strip("avenue_patch", s, s + ln, side * t0, side * t1, self.z0 + PATCH_Z, lambda a, b: (b / 3, a / 3))
            else:
                t = side * rng.uniform(self.m + 1.5, self.c - 1.5)
                self._blob_patch("avenue_patch", s, t, rng.uniform(0.7, 1.7), rng.uniform(0.5, 1.1), PATCH_Z)
        for _ in range(max(2, round(self.L / 70))):
            s = rng.uniform(5, self.L - 5)
            side = rng.choice((1, -1))
            if self.near_junction(s, 0):
                continue
            t = side * (self.c - rng.uniform(0.5, 1.4))
            r = rng.uniform(0.28, 0.45)
            self._blob_patch("avenue_patch", s, t, r * 1.5, r * 1.2, PATCH_Z)
            self._blob_patch("avenue_pothole", s, t, r, r * 0.75, PATCH_Z + 0.002)
        self._grime()
        self._repairs()

    def _repairs(self):
        """More patch-on-patch repairs (own RNG stream: the layout and the other grime stay put): cut
        trench reinstatements across a lane, ragged bitumen skims and dust-dulled old patches."""
        g = random.Random(self.seed * 8117 + 29)
        c, m = self.c, self.m
        free = [s for s in np.arange(6.0, self.L - 6.0, 1.0) if not self.near_junction(s, 0)]
        if not free:
            return
        for _ in range(round(self.L / 30)):
            s, side = g.choice(free), g.choice((1, -1))
            roll = g.random()
            if roll < 0.35:  # utility trench reinstatement: a straight-cut band across one lane
                t0 = m + g.choice((0.3, LANE_W + 0.1))
                t1 = min(c - 0.3, t0 + g.uniform(2.2, 3.6))
                self.E.strip("avenue_patch", s, s + g.uniform(0.6, 1.4), side * t0, side * t1, self.z0 + PATCH_Z - 0.0003,
                             lambda a, b: (b / 3, a / 3))
            elif roll < 0.75:  # ragged bitumen skim
                self._blob_patch("avenue_tar", s, side * g.uniform(m + 0.8, c - 1.0), g.uniform(0.6, 2.4),
                                 g.uniform(0.4, 1.2), PATCH_Z - 0.0007, rng=g)
            else:  # an old, dust-dulled patch
                self._blob_patch("avenue_patch", s, side * g.uniform(m + 0.8, c - 1.0), g.uniform(1.0, 3.0),
                                 g.uniform(0.6, 1.5), PATCH_Z - 0.0009, rng=g)

    def _grime(self):
        """Entropy on the carriageway: tar patches, idling oil stains, lane potholes, manholes, road works."""
        rng, c, m = self.grng, self.c, self.m
        free = [s for s in np.arange(6.0, self.L - 6.0, 1.0) if not self.near_junction(s, 0)]
        if not free:
            return
        for _ in range(round(self.L / 22)):  # dark bitumen patches, ragged, some big
            s = rng.choice(free)
            t = rng.choice((1, -1)) * rng.uniform(m + 0.8, c - 0.6)
            big = rng.random() < 0.3
            self._blob_patch("avenue_tar", s, t, rng.uniform(1.2, 3.2) if big else rng.uniform(0.35, 0.9),
                             rng.uniform(0.6, 1.4) if big else rng.uniform(0.25, 0.6), PATCH_Z - 0.0005, rng=rng)
        for j in self.junctions:  # oil puddles where traffic idles at the stop lines
            for sgn, sz in ((1, j["z1"] - 6.0), (-1, j["z2"] + 6.0)):
                for _ in range(rng.randint(4, 8)):
                    s = sz - sgn * rng.uniform(0, 30)
                    lane = sgn * (m + LANE_W * (rng.randrange(2) + 0.5))
                    self._blob_patch("avenue_oil", s, lane + rng.gauss(0, 0.25), rng.uniform(0.2, 0.7),
                                     rng.uniform(0.15, 0.4), PATCH_Z - 0.001, rng=rng)
        for _ in range(round(self.L / 90) + 1):  # a pothole or two out in the lanes
            s = rng.choice(free)
            t = rng.choice((1, -1)) * (m + LANE_W * rng.uniform(0.3, 1.7))
            r = rng.uniform(0.3, 0.55)
            self._blob_patch("avenue_tar", s, t, r * 2.0, r * 1.6, PATCH_Z, rng=rng)
            self._blob_patch("avenue_pothole", s, t, r, r * 0.8, PATCH_Z + 0.002, rng=rng)
        for _ in range(round(self.L / 70)):  # BWSSB manholes: iron disc in a concrete ring
            s = rng.choice(free)
            t = rng.choice((1, -1)) * (m + LANE_W * rng.uniform(0.4, 1.6))
            self._blob_patch("avenue_patch", s, t, 0.55, 0.55, PATCH_Z + 0.001, n=12, rng=rng, jitter=0.03)
            self._blob_patch("avenue_manhole", s, t, 0.33, 0.33, PATCH_Z + 0.0025, n=12, rng=rng, jitter=0.0)
        # one road-works trench at the kerb (BBMP barricades stand round it: props/avenue_extras.py)
        for _ in range(40):
            s0 = rng.uniform(60, self.L - 60)
            side = rng.choice((1, -1))
            if self.near_junction(s0, 15) or self._near_bus(s0, side, 20) or self._blocked_drive(s0, side, 10):
                continue
            s1 = s0 + rng.uniform(6.0, 8.5)
            t0, t1 = c - 2.4, c - 0.35
            z = self.z0 + PATCH_Z + 0.0015
            self.E.strip("avenue_soil", s0, s1, side * t0, side * t1, z, lambda a, b: (b / 2.5, a / 2.5))
            for k in range(3):
                x, y = self.line.xy(s0 + (s1 - s0) * (0.2 + 0.3 * k), side * (t0 + 0.6))
                self.E.blob("avenue_soil" if k != 1 else "avenue_gravel", x, y, self.z0 - 0.05,
                            rng.uniform(0.6, 0.9), rng.uniform(0.45, 0.7), rng.uniform(0.18, 0.3), rng, segs=8,
                            rings=4, jitter=0.2)
            self.out["road_works"].append({"s0": round(s0, 2), "s1": round(s1, 2), "side": side,
                                           "t0": round(t0, 2), "t1": round(t1, 2)})
            self.works.append((side, s0 - 3.0, s1 + 3.0))
            break

    def verge_w(self, side, s):
        """Width (m) of the dirt verge decal band at s: 1.1-1.6 m, widening to 2-2.8 m over the dirt
        shoulders where scooters park (self.earth)."""
        ph = self.verge_phase[side]
        w = 1.85 + 0.3 * math.sin(s * 0.19 + ph) + 0.15 * math.sin(s * 0.83 + ph * 1.7)
        for e0, e1, ew in self.earth_w[side]:
            if e0 - 2.5 < s < e1 + 2.5:
                ramp = min(1.0, (s - e0 + 2.5) / 3.0, (e1 + 2.5 - s) / 3.0)
                w = max(w, w + (ew * 1.2 - w) * ramp)
        if self._blocked_drive(s, side, 0.8):  # tyres keep the dropped kerbs half swept
            w *= 0.55
        return w

    def verge(self):
        """Continuous red-earth and gravel verge along both kerbs (decal, ragged outer edge) with litter on it."""
        rng, c = self.grng, self.c
        mats = ("avenue_litter_paper", "avenue_litter_paper", "avenue_litter_blue", "avenue_litter_pink",
                "avenue_litter_foil", "avenue_litter_orange", "avenue_litter_cup")
        z = self.z0 + PATCH_Z + 0.0005
        for side in (1, -1):
            phase = rng.uniform(0, 20)  # unused since the decal verge; the draw keeps the grime stream stable
            ss = []
            s = 0.5
            while s < self.L - 0.5:
                if not self.near_junction(s, -1.0):  # dust drifts across the driveways too (narrower)
                    ss.append(s)
                elif ss:
                    self._verge_run(side, ss, phase, z)
                    ss = []
                s += 1.0
            if ss:
                self._verge_run(side, ss, phase, z)
            s = rng.uniform(0, 2)
            while s < self.L:
                if not self.near_junction(s, -1.0):
                    t = side * (c - 0.05 - 1.3 * rng.random() ** 1.6)
                    ln, wd = rng.uniform(0.08, 0.26), rng.uniform(0.05, 0.16)
                    a = rng.uniform(0, math.pi)
                    ca, sa = math.cos(a), math.sin(a)
                    pts = [(s + ca * dl - sa * dw, t + sa * dl + ca * dw)
                           for dl, dw in ((-ln / 2, -wd / 2), (ln / 2, -wd / 2), (ln / 2, wd / 2), (-ln / 2, wd / 2))]
                    self.E.face(rng.choice(mats), [(p, q, self.z0 + 0.012) for p, q in pts],
                                [(0, 0), (1, 0), (1, 1), (0, 1)], want=(0, 0, 1))
                s += rng.uniform(0.6, 2.4)
            # loose gravel, stone chips and brick bats on the verge (real geometry: catches the low sun)
            s = rng.uniform(0, 1)
            while s < self.L:
                if not self.near_junction(s, -1.0) and not self._blocked_drive(s, side, 0.2):
                    t = side * (c - 0.08 - 1.0 * rng.random() ** 1.3)
                    x, y = self.line.xy(s, t)
                    roll = rng.random()
                    if roll < 0.12:
                        self._pebble("avenue_brickbat", x, y, self.z0, rng.uniform(0.05, 0.1), rng)
                    elif roll < 0.2:
                        self._pebble("avenue_litter_paper", x, y, self.z0, rng.uniform(0.04, 0.08), rng, flat=True)
                    else:
                        self._pebble(rng.choice(("avenue_stone", "avenue_stone_dark", "avenue_rim")), x, y, self.z0,
                                     rng.uniform(0.025, 0.07), rng)
                s += rng.uniform(0.15, 0.7)

    def _pebble(self, mat, x, y, z, r, rng, flat=False):
        """A stone chip (low irregular pyramid, 4 tris) or a crumpled scrap (flat=True)."""
        a0 = rng.uniform(0, math.tau)
        base = [(x + r * rng.uniform(0.7, 1.2) * math.cos(a0 + k * math.tau / 3 + rng.uniform(-0.3, 0.3)),
                 y + r * rng.uniform(0.7, 1.2) * math.sin(a0 + k * math.tau / 3 + rng.uniform(-0.3, 0.3)), z - 0.005)
                for k in range(3)]
        top = (x + rng.uniform(-0.3, 0.3) * r, y + rng.uniform(-0.3, 0.3) * r,
               z + (0.012 if flat else r * rng.uniform(0.5, 0.9)))
        verts = [*base, top]
        self.E.mesh(mat, verts, [(0, 1, 3), (1, 2, 3), (2, 0, 3)], uv_scale=0.2)

    def _verge_run(self, side, ss, phase, z):
        if len(ss) < 2:
            return
        c = self.c
        for sa, sb in zip(ss, ss[1:]):
            wa, wb = self.verge_w(side, sa), self.verge_w(side, sb)
            pts = [(sa, side * c), (sb, side * c), (sb, side * (c - wb)), (sa, side * (c - wa))]
            uvs = [(0.0, sa / 4.0), (0.0, sb / 4.0), (1.0, sb / 4.0), (1.0, sa / 4.0)]
            self.E.face("avenue_verge", [(a, b, z) for a, b in pts], uvs, want=(0, 0, 1))

    def _blob_patch(self, mat, s, t, rs, rt, dz, n=11, z=None, rng=None, jitter=None):
        rng = rng or self.rng
        if jitter is not None:
            pts = []
            for k in range(n):
                a = math.tau * k / n
                j = 1 + rng.uniform(-jitter, jitter)
                pts.append((s + math.cos(a) * rs * j, t + math.sin(a) * rt * j))
            base = self.z0 if z is None else z
            self.E.face(mat, [(a, b, base + dz) for a, b in pts], [(b / 2.5, a / 2.5) for a, b in pts], want=(0, 0, 1))
            return
        pts = []
        rot = rng.uniform(0, math.pi)
        for k in range(n):
            a = math.tau * k / n
            j = rng.uniform(0.75, 1.15)
            ds, dt = math.cos(a) * rs * j, math.sin(a) * rt * j
            pts.append((s + ds * math.cos(rot) - dt * math.sin(rot), t + ds * math.sin(rot) + dt * math.cos(rot)))
        base = self.z0 if z is None else z
        self.E.face(mat, [(a, b, base + dz) for a, b in pts], [(b / 2.5, a / 2.5) for a, b in pts], want=(0, 0, 1))

    # ------------------------------------------------------------ median ---
    def median(self):
        m = self.m
        pieces, cur = [], (0.0, False)
        for j in self.junctions:
            g0, g1 = j["z1"] - 2.5, j["z2"] + 2.5
            if g0 - cur[0] > 2 * m + 1:
                pieces.append((cur[0], g0, cur[1], True))
            cur = (g1, True)
        if self.L - cur[0] > 2 * m + 1:
            pieces.append((cur[0], self.L, cur[1], False))
        rails = [self.rng.random() < 0.75 for _ in pieces]
        for idx, (s0, s1, nose0, nose1) in enumerate(pieces):
            self._median_piece(s0, s1, nose0, nose1, rail=rails[idx])

    def _median_piece(self, s0, s1, nose0, nose1, rail):
        E, rng, m = self.E, self.rng, self.m
        e0 = m if nose0 else 0.0
        e1 = m if nose1 else 0.0
        loop = [(s0 + e0, -m), (s1 - e1, -m)]
        arc_n = 10
        if nose1:
            loop += [(s1 - m + m * math.cos(-math.pi / 2 + math.pi * k / arc_n), m * math.sin(-math.pi / 2 + math.pi * k / arc_n))
                     for k in range(1, arc_n)]
        loop += [(s1 - e1, m), (s0 + e0, m)]
        if nose0:
            loop += [(s0 + m + m * math.cos(math.pi / 2 + math.pi * k / arc_n), m * math.sin(math.pi / 2 + math.pi * k / arc_n))
                     for k in range(1, arc_n)]
        mat = "avenue_mkerb_by" if rng.random() < 0.75 else "avenue_mkerb_bw"  # mostly black / yellow
        kw = min(MEDIAN_KERB_W, m * 0.8)
        profile = [(0.0, 0.0, 0.0), (-0.05, MEDIAN_H, 0.6), (-kw, MEDIAN_H, 0.92), (-kw, MEDIAN_H - 0.05, 1.0)]
        E.sweep(mat, loop, profile, self.z0, 2.0, closed=True)
        self.out["footprints"]["median"].append(_ccw([self.line.xy(s, t) for s, t in E.densify(loop, True)]))
        # lawn fill
        fz = self.zm - 0.05
        inner = m - kw
        f0, f1 = s0 + (m if nose0 else kw), s1 - (m if nose1 else kw)
        E.strip("avenue_grass", f0, f1, -inner, inner, fz, lambda s, t: (t / 2.0, s / 2.0))
        for nose, cs, a0 in ((nose1, s1 - m, -math.pi / 2), (nose0, s0 + m, math.pi / 2)):
            if not nose or inner < 0.02:
                continue
            pts = [(cs + inner * math.cos(a0 + math.pi * k / arc_n), inner * math.sin(a0 + math.pi * k / arc_n))
                   for k in range(arc_n + 1)]
            E.face("avenue_grass", [(a, b, fz) for a, b in pts], [(b / 2, a / 2) for a, b in pts], want=(0, 0, 1))
        # reflector studs on the kerb tops
        s = f0 + 1.0
        while s < f1 - 1.0:
            for side in (1, -1):
                smat = "avenue_stud_red" if rng.random() < 0.2 else "avenue_stud_amber"
                E.sbox(smat, s, side * (m - 0.13), self.zm, 0.13, 0.08, 0.035)
            s += 3.0
        self._planting(f0 + 1.2, f1 - 1.2, inner, fz, rail)

    def _planting(self, s0, s1, inner, fz, rail):
        """Dusty, patchy median planting: shrub clumps with bare earth between, the odd small tree."""
        E = self.E
        rng = random.Random(self.seed * 7717 + round(s0 * 10))
        if s1 - s0 < 2 or inner < 0.15:
            return
        style = rng.choices(("shrubs", "sparse", "bare"), (0.45, 0.4, 0.15))[0]
        trees = []
        s = s0 + rng.uniform(15, 35)
        while s < s1 - 10:
            if rng.random() < 0.6:
                trees.append(s)
            s += rng.uniform(45, 75)
        density = {"shrubs": 0.8, "sparse": 0.4, "bare": 0.12}[style]
        leaves = ("avenue_leaf_a", "avenue_leaf_b", "avenue_leaf_c", "avenue_leaf_d")
        s = s0
        while s < s1:
            s += rng.uniform(0.9, 2.4)
            if s > s1 or any(abs(s - ts) < 2.0 for ts in trees) or rng.random() > density:
                continue
            t0 = rng.uniform(-1, 1) * max(0.0, inner - 0.35)
            x, y = self.line.xy(s, t0)
            if rng.random() < 0.2:  # bougainvillea: a leggy magenta / brick-red spray
                fm = "avenue_bloom_mag" if rng.random() < 0.65 else "avenue_bloom_red"
                self._spray(rng, x, y, fz, rng.uniform(0.35, 0.6), rng.uniform(0.6, 1.1),
                            ((fm, 0.5), ("avenue_leaf_c", 0.3), ("avenue_leaf_a", 0.2)), rng.randint(90, 130))
            else:  # scraggly mixed hedge (ixora / duranta / weeds): open, twiggy, dusty
                main = rng.choice(leaves)
                mix = ((main, 0.55), (rng.choice(leaves), 0.25), ("avenue_leaf_dry", 0.2))
                self._spray(rng, x, y, fz, rng.uniform(0.25, 0.5), rng.uniform(0.3, 0.8), mix, rng.randint(70, 110))
        for ts in trees:  # a young tree held in place by a bamboo guard
            x, y = self.line.xy(ts, 0.0)
            h = rng.uniform(2.2, 3.0)
            E.cyl("avenue_trunk", x, y, fz - 0.05, 0.07, h, segs=5, r_top=0.035)
            for k in range(4):  # leaning bamboo guard
                a = math.tau * k / 4 + 0.4
                E.bar("avenue_pod", (x + 0.3 * math.cos(a), y + 0.3 * math.sin(a), fz - 0.02),
                      (x + 0.12 * math.cos(a), y + 0.12 * math.sin(a), fz + 1.3), 0.03, 0.03)
            for k in range(rng.randint(3, 5)):  # open canopy of loose leaf sprays on thin limbs
                a = rng.uniform(0, math.tau)
                r = rng.uniform(0.3, 0.8)
                z = fz + h * rng.uniform(0.6, 0.95)
                px, py = x + r * math.cos(a), y + r * math.sin(a)
                E.bar("avenue_trunk", (x, y, z - 0.5), (px, py, z + 0.15), 0.035, 0.035)
                self._spray(rng, px, py, z - 0.2, rng.uniform(0.45, 0.75), rng.uniform(0.5, 0.8),
                            (("avenue_leaf_a", 0.4), ("avenue_leaf_d", 0.35), ("avenue_leaf_c", 0.25)), 110,
                            leaf=(0.06, 0.11))
        if rail:
            self._railing(s0 - 0.6, s1 + 0.6, fz, rng)

    def _spray(self, rng, x, y, z, r, h, mats, n, leaf=(0.05, 0.1)):
        """Loose foliage: `n` small randomly-tilted leaf triangles in a ragged dome of radius r, height h,
        denser and darker at the core, with a few bare twigs poking out. `mats` = ((material, weight), ...)."""
        names = [m for m, _ in mats]
        wts = [w for _, w in mats]
        tris = {}
        for k in range(n):
            ang = rng.uniform(0, math.tau)
            rad = r * rng.random() ** 0.6
            hz = h * (1 - (rad / r) ** 2) ** 0.5 * rng.uniform(0.35, 1.05)
            cx, cy = x + rad * math.cos(ang) * rng.uniform(0.8, 1.2), y + rad * math.sin(ang)
            cz = z + max(0.03, hz)
            sz = rng.uniform(*leaf)
            a0 = rng.uniform(0, math.tau)
            tilt = rng.uniform(0.2, 1.2)
            pts = []
            for j in range(3):
                aj = a0 + j * math.tau / 3 + rng.uniform(-0.4, 0.4)
                dx, dy = math.cos(aj) * sz, math.sin(aj) * sz
                pts.append((cx + dx, cy + dy * math.cos(tilt), cz + dy * math.sin(tilt) + rng.uniform(-0.3, 0.3) * sz))
            mat = "avenue_leaf_c" if rad < 0.35 * r and rng.random() < 0.6 else rng.choices(names, wts)[0]
            tris.setdefault(mat, []).append(pts)
        for k in range(rng.randint(2, 5)):  # bare twigs
            ang = rng.uniform(0, math.tau)
            tip = (x + r * 1.1 * math.cos(ang), y + r * 1.1 * math.sin(ang), z + h * rng.uniform(0.5, 1.1))
            tris.setdefault("avenue_trunk", []).append([(x - 0.01, y, z), (x + 0.01, y, z), tip])
        for mat, lst in tris.items():
            verts = [p for tri in lst for p in tri]
            self.E.mesh(mat, verts, [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(lst))], uv_scale=0.5)

    def _railing(self, s0, s1, fz, rng):
        """Median railing: galvanised pipe, or black-and-yellow MS, broken off in places, a post or two knocked askew."""
        E = self.E
        painted = rng.random() < 0.45
        post_mat = "avenue_rail_yellow" if painted else "avenue_rail"
        rail_mat = "avenue_rail_black" if painted else "avenue_rail"
        a = s0
        while a < s1 - 2.0:
            b = min(s1, a + rng.uniform(14, 60))
            if b - a > 2.0:
                n = max(1, round((b - a) / 2.0))
                for k in range(n + 1):
                    s = a + (b - a) * k / n
                    x, y = self.line.xy(s, 0.0)
                    lean = (rng.uniform(-0.25, 0.25), rng.uniform(-0.2, 0.2)) if rng.random() < 0.05 else (0.0, 0.0)
                    hw = 0.025
                    verts = [(x + dx, y + dy, fz - 0.02) for dx, dy in ((-hw, -hw), (hw, -hw), (hw, hw), (-hw, hw))]
                    verts += [(x + lean[0] + dx, y + lean[1] + dy, fz + 0.98) for dx, dy in ((-hw, -hw), (hw, -hw), (hw, hw), (-hw, hw))]
                    E.mesh(post_mat, verts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], uv_scale=0.5)
                ss = [a, *self.line.stations(a, b), b]
                for hgt in (0.35, 0.65, 0.95):
                    for p, q in zip(ss, ss[1:]):
                        E.bar(rail_mat, (*self.line.xy(p, 0), fz + hgt), (*self.line.xy(q, 0), fz + hgt), 0.04, 0.04)
            a = b + (rng.uniform(1.5, 6.0) if rng.random() < 0.5 else 0.0)

    # ---------------------------------------------------------- footpaths ---
    def footpaths(self):
        c, B, R = self.c, self.B, self.R
        for side in (1, -1):
            cuts = []
            for j in self.junctions:
                if self.jside(j, side):
                    cuts.append((j["s"] - j["width"] / 2 - R, j["s"] + j["width"] / 2 + R, j))
            a, prev = 0.0, None
            spans = []
            for c0, c1, j in cuts:
                spans.append((a, c0, prev, j))
                a, prev = c1, j
            spans.append((a, self.L, prev, None))
            for k, (a0, a1, j0, j1) in enumerate(spans):
                if a1 - a0 < 1.0:
                    continue
                paver = "avenue_pavers_red" if random.Random(self.seed * 31 + k * 7 + side).random() < 0.55 \
                    else "avenue_pavers_grey"
                run = Run(self, side, a0, a1, self.fw, (0.0, side * c), (1.0, 0.0), (0.0, float(side)), True,
                          DRAIN_W, paver)
                run.caps = [j0 is None, j1 is None]
                if random.Random(self.seed * 43 + k * 11 + side).random() < 0.5:
                    run.kerb_paint = "avenue_mkerb_by"
                self._dress_run(run)
                run.build()
                self._run_details(run)
                ring = [self.line.xy(s, side * c) for s in [a0, *self.line.stations(a0, a1), a1]]
                ring += [self.line.xy(s, side * B) for s in [a1, *self.line.stations(a1, a0), a0]]
                self.out["footprints"]["footpaths"].append(_ccw(ring))
            for c0, c1, j in cuts:
                self._junction_side(j, side)

    def _dress_run(self, run):
        side = run.side
        for j in self.junctions:  # crossing ramps and painted kerbs around every junction
            for sz in (j["z1"], j["z2"]):
                if run.a0 + 2.4 < sz < run.a1 - 2.4:
                    run.ramps.append((sz, 3.0, 0.8, KERB_H - 0.02))
            lo, hi = j["z1"] - 12.0, j["z2"] + 12.0
            if hi > run.a0 and lo < run.a1:
                run.paint.append((max(lo, run.a0), min(hi, run.a1)))
        for ds, sd, w in self.driveways:
            if sd == side and run.a0 + 2 < ds < run.a1 - 2:
                run.ramps.append((ds, w, 0.6, KERB_H - 0.05))
        for bs in self.bus[side]:
            if run.a0 < bs < run.a1:
                run.paint.append((max(run.a0, bs - 7), min(run.a1, bs + 7)))
        for sd, h0, h1 in self.dug:
            if sd == side and run.a0 + 3 < h0 and h1 < run.a1 - 3:
                run.holes.append((h0, h1))
        run.paint = _merge(run.paint)
        g = self.grng
        a = run.a0 + g.uniform(4, 14)
        while a < run.a1 - 3:  # a chipped or sunken kerb stone every 10-30 m
            ln = g.uniform(0.35, 1.1)
            if run.drop(a, 0) < 1e-6 and run.drop(a + ln, 0) < 1e-6:
                run.broken.append((a, a + ln))
                run.broken_d.append((a, a + ln, g.uniform(0.04, 0.1)))
            a += g.uniform(10, 30)

    def _run_details(self, run):
        """Tree pits, poles, tactile strip, drain covers, broken paving, parking along one avenue run."""
        rng, side = self.rng, run.side
        zt = self.zt
        busy = []  # (s0, s1) intervals where pits/poles may not go
        for ac, w, f, _ in run.ramps:
            busy.append((ac - w / 2 - f - 0.6, ac + w / 2 + f + 0.6))
        for bs in self.bus[side]:
            busy.append((bs - 7.0, bs + 7.0))
        for h0, h1 in run.holes:
            busy.append((h0 - 1.0, h1 + 1.0))

        def free(s, pad=0.0):
            return run.a0 + 2.0 < s < run.a1 - 2.0 and not any(b0 - pad < s < b1 + pad for b0, b1 in busy)

        theta = self.line.angle
        face_road = (lambda s: math.degrees(theta(s))) if side > 0 else (lambda s: math.degrees(theta(s)) + 180)
        # poles every ~30 m, staggered between the two sides
        s = (12.0 if side > 0 else 27.0) + math.floor(run.a0 / 30.0) * 30.0
        while s < run.a1:
            for shift in (0, 2.5, -2.5, 5.0):
                if free(s + shift, 0.5):
                    ps = s + shift
                    self.out["pole_spots"].append({**self.xyz(ps, side * (self.c + 0.45), zt),
                                                   "heading": round(face_road(ps), 2), "s": round(ps, 2),
                                                   "side": side})
                    busy.append((ps - 1.8, ps + 1.8))
                    break
            s += 30.0
        for bs in self.bus[side]:
            if run.a0 < bs < run.a1:
                self.out["bus_stop_spots"].append({**self.xyz(bs, side * (self.c + self.fw * 0.55), zt),
                                                   "heading": round(face_road(bs), 2), "s": round(bs, 2),
                                                   "side": side, "length": 8.0})
        # tree pits, irregular 8-15 m, with the odd lost tree
        s = run.a0 + rng.uniform(3, 8)
        while s < run.a1:
            if free(s, 0.9) and rng.random() > 0.12:
                self._tree_pit(run, s)
                busy.append((s - 1.2, s + 1.2))
            s += rng.uniform(8, 15)
        # tactile guide strip, often discontinuous
        a = run.a0 + 1.0
        tb0, tb1 = TACTILE
        tgap = random.Random(self.seed * 911 + round(run.a0 * 10) + side)  # lost / never-laid stretches
        while a < run.a1 - 1.0:
            b = min(run.a1 - 1.0, a + rng.uniform(6, 26))
            for p, q in _subtract((a, b), [(h0 - 0.3, h1 + 0.3) for h0, h1 in run.holes]):
                if q - p > 0.6 and tgap.random() < 0.6:
                    run.band("avenue_tactile", p, q, tb0, tb1, lambda x, y: ((y - tb0) / 0.3, x / 0.6), dz=0.005)
            a = b + (rng.uniform(0.6, 4.0) if rng.random() < 0.5 else 0.0) + 0.01
        # drain covers every ~10 m, one open gap now and then
        bo = run.width - run.drain_w
        a = run.a0 + rng.uniform(3, 8)
        while a < run.a1 - 1:
            if not any(h0 - 1 < a < h1 + 1 for h0, h1 in run.holes):
                if rng.random() < 0.08:
                    q = [(a - 0.3, bo + 0.12), (a + 0.3, bo + 0.12), (a + 0.3, bo + 0.48), (a - 0.3, bo + 0.48)]
                    run.quad("avenue_void", [(x, y, zt + 0.003) for x, y in q], [(0, 0)] * 4, want=(0, 0, 1))
                else:
                    q = [(a - 0.27, bo + 0.03), (a + 0.27, bo + 0.03), (a + 0.27, bo + 0.57), (a - 0.27, bo + 0.57)]
                    run.quad("avenue_grate", [(x, y, zt + 0.004) for x, y in q], [(0, 0), (0, 1), (1, 1), (1, 0)],
                             want=(0, 0, 1))
            a += rng.uniform(9.0, 11.0)
        # patches of missing pavers (bare earth)
        for _ in range(max(1, round((run.a1 - run.a0) / 45))):
            a = rng.uniform(run.a0 + 3, run.a1 - 3)
            if free(a, 0.5):
                b = rng.uniform(2.4, bo - 0.5)
                s, t = run.st(a, b)
                self._blob_patch("avenue_earth", s, t, rng.uniform(0.35, 0.8), rng.uniform(0.25, 0.45), 0.004,
                                 n=9, z=zt)
        self._footpath_grime(run)
        self._parking(run)

    # ------------------------------------------------------- grime decals ---
    def _stain_quad(self, pts_stz, k):
        """One stain card (atlas cell k) on the given (s, t, z) corners."""
        u0, v0 = (k % 2) * 0.5, (k // 2) * 0.5
        uvs = [(u0 + 0.004, v0 + 0.004), (u0 + 0.496, v0 + 0.004), (u0 + 0.496, v0 + 0.496), (u0 + 0.004, v0 + 0.496)]
        self.E.face("avenue_stains", pts_stz, uvs, want=(0, 0, 1))

    def _footpath_grime(self, run):
        """Red-brown dirt against the kerb, oil / dust / paan stains and missing paver units."""
        g = random.Random(self.seed * 4099 + round(run.a0 * 10) + (7 if run.side > 0 else 3))
        bo = run.width - run.drain_w
        holes = [(h0 - 0.5, h1 + 0.5) for h0, h1 in run.holes]
        # kerb dirt: patchy runs of 3-14 m, 0.5-1.2 m deep, following ramps
        a = run.a0 + g.uniform(0, 3)
        while a < run.a1 - 1:
            b = min(run.a1 - 0.3, a + g.uniform(3, 14))
            depth = g.uniform(0.5, 1.2)
            for p, q in _subtract((a, b), holes):
                if q - p > 0.5:
                    run.band("avenue_kerbdirt", p, q, KERB_W, KERB_W + depth,
                             lambda x, y, d=depth: ((y - KERB_W) / d, x / 4.0), dz=0.003)
            a = b + (g.uniform(0.5, 5.0) if g.random() < 0.55 else 0.0)
        # scattered stains, denser near the kerb and the shop steps
        n = max(2, round((run.a1 - run.a0) / 1.1))
        for _ in range(n):
            a = g.uniform(run.a0 + 0.8, run.a1 - 0.8)
            if any(h0 < a < h1 for h0, h1 in holes):
                continue
            b = KERB_W + 0.2 + (bo - KERB_W - 0.4) * g.random() ** 1.4
            k = g.choices(range(STAIN_CELLS), (0.18, 0.42, 0.25, 0.15))[0]
            w = g.uniform(1.2, 2.6) if k == 1 else g.uniform(0.3, 1.2)  # dust sheets are big
            d = w * g.uniform(0.5, 1.0)
            ang = g.uniform(0, math.pi)
            ca, sa = math.cos(ang), math.sin(ang)
            corners = [(a + ca * x - sa * y, b + sa * x + ca * y) for x, y in
                       ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
            if any(not (KERB_W + 0.02 < cb < run.width - 0.02) or run.drop(ca_, cb) > 1e-6 for ca_, cb in corners):
                continue
            self._stain_quad([(*run.st(ca_, cb), self.zt + 0.0035) for ca_, cb in corners], k)
        # missing paver units: clusters of 2-12 gaps showing the sand / soil bed, aligned to the laying pattern
        a = run.a0 + g.uniform(2, 9)
        while a < run.a1 - 2:
            b = g.uniform(RAMP_L + 0.1, bo - 0.3)
            if not any(h0 - 1 < a < h1 + 1 for h0, h1 in holes) and run.drop(a, b) < 1e-6:
                self._missing_units(run, a, b, g)
            a += g.uniform(3, 9)
        # sunken / broken patches: a ragged hollow of cracked pavers and soil (~0.6-1.4 m)
        a = run.a0 + g.uniform(4, 20)
        while a < run.a1 - 3:
            b = g.uniform(RAMP_L + 0.4, bo - 0.6)
            if not any(h0 - 1 < a < h1 + 1 for h0, h1 in holes) and run.drop(a, b) < 1e-6:
                s, t = run.st(a, b)
                self._blob_patch("avenue_soil", s, t, g.uniform(0.3, 0.7), g.uniform(0.25, 0.5), 0.0026, n=10,
                                 z=self.zt, rng=g)
                for _ in range(g.randint(3, 7)):
                    run._slab(a + g.uniform(-0.6, 0.6), min(bo - 0.15, max(KERB_W + 0.15, b + g.uniform(-0.4, 0.4))),
                              0.2, 0.1, 0.06, self.zt - 0.03, g.uniform(-50, 50), run.paver, tilt=0.25)
            a += g.uniform(12, 30)
        # leaf fall and the odd scrap of litter across the whole path
        mats = ("avenue_litter_a", "avenue_litter_b", "avenue_litter_c", "avenue_leaf_dry", "avenue_pod")
        a = run.a0 + g.uniform(0, 0.5)
        while a < run.a1 - 0.2:
            b = KERB_W + 0.05 + (bo - KERB_W - 0.1) * g.random() ** 0.8
            if run.drop(a, b) < 1e-6 and not any(h0 < a < h1 for h0, h1 in holes):
                paper = g.random() < 0.06
                mat = g.choice(("avenue_litter_paper", "avenue_litter_blue", "avenue_litter_cup")) if paper \
                    else g.choices(mats, (0.3, 0.25, 0.2, 0.15, 0.1))[0]
                ln, wd = (g.uniform(0.06, 0.14), g.uniform(0.04, 0.09)) if paper else (g.uniform(0.05, 0.1), 0.035)
                ang = g.uniform(0, math.pi)
                ca, sa = math.cos(ang), math.sin(ang)
                pts = [(a + ca * dl - sa * dw, b + sa * dl + ca * dw)
                       for dl, dw in ((-ln / 2, -wd / 2), (ln / 2, -wd / 2), (ln / 2, wd / 2), (-ln / 2, wd / 2))]
                run.quad(mat, [(x, y, self.zt + 0.006) for x, y in pts], [(0, 0), (1, 0), (1, 1), (0, 1)],
                         want=(0, 0, 1))
            a += g.uniform(0.15, 0.6)

    def _missing_units(self, run, a, b, g):
        """Knock out a cluster of 0.2 x 0.1 m pavers round (a, b): shadowed gap with soil and grit at the bottom."""
        ph, pw = PAVER_TILE / 16, PAVER_TILE / 8
        r0 = math.floor(a / ph)
        c0 = math.floor((b + (r0 % 2) * pw / 2) / pw)
        cells = {(r0, c0)}
        for _ in range(g.randint(1, 11)):
            r, c = g.choice(sorted(cells))
            dr, dc = g.choice(((1, 0), (-1, 0), (0, 1), (0, -1), (1, 0), (-1, 0)))
            cells.add((r + dr, c + dc))
        bo = run.width - run.drain_w
        z = self.zt
        for r, c in cells:
            a0, a1 = r * ph, (r + 1) * ph
            b0 = c * pw - (r % 2) * pw / 2
            b1 = b0 + pw
            if not (KERB_W + 0.05 < b0 and b1 < bo - 0.05 and run.a0 + 0.3 < a0 and a1 < run.a1 - 0.3):
                continue
            if run.drop(a0, b0) > 1e-6 or run.drop(a1, b1) > 1e-6:
                continue
            e = 0.012
            run.quad("avenue_void", [(a0, b0, z + 0.002), (a1, b0, z + 0.002), (a1, b1, z + 0.002), (a0, b1, z + 0.002)],
                     [(0, 0)] * 4, want=(0, 0, 1))
            pts = [(a0 + e, b0 + e * 1.6), (a1 - e * 0.6, b0 + e * 1.6), (a1 - e * 0.6, b1 - e), (a0 + e, b1 - e)]
            run.quad("avenue_bed", [(x, y, z + 0.0026) for x, y in pts], [(y / 2.5, x / 2.5) for x, y in pts],
                     want=(0, 0, 1))
        if g.random() < 0.6:  # the knocked-out block lying nearby
            ra = a + g.uniform(-0.6, 0.6)
            rb = min(bo - 0.2, max(KERB_W + 0.3, b + g.uniform(-0.5, 0.5)))
            if run.drop(ra, rb) < 1e-6:
                run._slab(ra, rb, 0.2, 0.1, 0.06, z, g.uniform(-60, 60), run.paver, tilt=0.15)

    def _road_stains(self):
        """Oil under the parking shoulder, dust and damp smears in the lanes, over the concrete."""
        g = random.Random(self.seed * 6151 + 5)
        c, m = self.c, self.m
        z = self.z0 + PATCH_Z + 0.002
        for side in (1, -1):
            s = g.uniform(1, 4)
            while s < self.L - 2:
                if not self.near_junction(s, -2):
                    shoulder = g.random() < 0.55
                    t_out = max(self.shoulder_t + 0.35, c - self.verge_w(side, s) - 1.0)
                    t = side * (g.uniform(self.shoulder_t + 0.3, t_out) if shoulder
                                else g.uniform(m + 0.5, self.shoulder_t - 0.3))
                    k = (0 if g.random() < 0.6 else 1) if shoulder else g.choices(range(STAIN_CELLS), (0.65, 0.15, 0.05, 0.15))[0]
                    w = g.uniform(0.6, 1.8)
                    d = w * g.uniform(0.35, 0.8)
                    ang = g.uniform(-0.3, 0.3)
                    ca, sa = math.cos(ang), math.sin(ang)
                    pts = [(s + ca * x - sa * y, t + sa * x + ca * y, z) for x, y in
                           ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
                    self._stain_quad(pts, k)
                s += g.uniform(2.0, 6.0)

    def _tree_pit(self, run, a):
        E, rng, zt = self.E, self.rng, self.zt
        b = 0.85
        s, t = run.st(a, b)
        kind = rng.choices(("earth", "katte", "rim"), (0.45, 0.3, 0.25))[0]
        z = zt
        if kind == "katte":  # raised masonry platform
            E.sbox("avenue_katte", s, t, zt - 0.02, 1.3, 1.3, 0.4)
            E.face("avenue_soil", [(s - 0.58, t - 0.58, zt + 0.385), (s + 0.58, t - 0.58, zt + 0.385),
                                   (s + 0.58, t + 0.58, zt + 0.385), (s - 0.58, t + 0.58, zt + 0.385)],
                   [(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)], want=(0, 0, 1))
            z = zt + 0.38
        elif kind == "rim":  # thin concrete rim round a square of earth
            E.face("avenue_soil", [(s - 0.6, t - 0.6, zt + 0.005), (s + 0.6, t - 0.6, zt + 0.005),
                                   (s + 0.6, t + 0.6, zt + 0.005), (s - 0.6, t + 0.6, zt + 0.005)],
                   [(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)], want=(0, 0, 1))
            for ds, dt, ls, lt in ((0, -0.62, 1.34, 0.1), (0, 0.62, 1.34, 0.1), (-0.62, 0, 0.1, 1.14), (0.62, 0, 0.1, 1.14)):
                E.sbox("avenue_rim", s + ds, t + dt, zt - 0.01, ls, lt, 0.09)
        else:  # bare earth, ragged paver edge, heaved pavers round it
            self._blob_patch("avenue_soil", s, t, 0.68, 0.6, 0.005, n=12, z=zt)
            for _ in range(rng.randint(2, 5)):
                ang = rng.uniform(0, math.tau)
                ab = (a + math.cos(ang) * 0.85, b + math.sin(ang) * 0.6)
                if KERB_W + 0.1 < ab[1] < TACTILE[0] - 0.1:
                    run._slab(ab[0], ab[1], 0.2, 0.1, 0.06, zt - 0.035, rng.uniform(-20, 20), run.paver, tilt=0.22)
        self.pits_st.append((s, t))
        self.out["tree_pits"].append({**self.xyz(s, t, z), "s": round(a, 2), "side": run.side, "kind": kind,
                                      "r": round(rng.uniform(0.35, 0.6), 2)})

    def _parking(self, run):
        """Scooters angled on the dirt shoulders, cars parallel elsewhere (slots only)."""
        rng, side = self.rng, run.side
        theta = self.line.angle
        blocked = []
        for j in self.junctions:
            blocked.append((j["z1"] - 12, j["z2"] + 10))
        for ds, sd, w in self.driveways:
            if sd == side:
                blocked.append((ds - w / 2 - 1.0, ds + w / 2 + 1.0))
        for bs in self.bus[side]:
            blocked.append((bs - 12, bs + 8))
        blocked += [(w0, w1) for sd, w0, w1 in self.works if sd == side]
        earth = self.earth[side]

        def ok(s):
            return run.a0 + 1 < s < run.a1 - 1 and not any(b0 < s < b1 for b0, b1 in blocked)

        s = run.a0 + 2.0
        while s < run.a1 - 2:
            on_earth = any(e0 + 1 < s < e1 - 1 for e0, e1 in earth)
            if on_earth:
                if ok(s):
                    flow = math.degrees(theta(s)) + (0 if side > 0 else 180)
                    alpha = rng.uniform(62, 80)
                    self.out["parking_slots"].append({**self.xyz(s, side * (self.c - 1.05), self.z0),
                                                      "heading": round(flow + alpha - 90, 2), "kind": "scooter",
                                                      "s": round(s, 2), "side": side})
                s += 0.9
            else:
                if ok(s) and ok(s + 5.0):
                    sc = s + 2.5
                    flow = math.degrees(theta(sc)) + (0 if side > 0 else 180)
                    self.out["parking_slots"].append({**self.xyz(sc, side * (self.c - 1.15), self.z0),
                                                      "heading": round(flow - 90, 2), "kind": "car",
                                                      "s": round(sc, 2), "side": side})
                    s += 5.8
                else:
                    s += 1.0

    def leaf_litter(self):
        """Fallen leaves and rain-tree pods round the tree pits and swept into the kerb gutters."""
        rng = self.rng
        mats = ("avenue_litter_a", "avenue_litter_b", "avenue_litter_c", "avenue_pod")

        def leaf(s, t, z):
            mat = rng.choices(mats, (0.35, 0.3, 0.25, 0.1))[0]
            if mat == "avenue_pod":
                ln, wd = rng.uniform(0.14, 0.2), 0.022
            else:
                ln, wd = rng.uniform(0.05, 0.09), rng.uniform(0.02, 0.035)
            a = rng.uniform(0, math.pi)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(s + ca * dl - sa * dw, t + sa * dl + ca * dw)
                   for dl, dw in ((-ln / 2, -wd / 2), (ln / 2, -wd / 2), (ln / 2, wd / 2), (-ln / 2, wd / 2))]
            self.E.face(mat, [(p, q, z) for p, q in pts], [(0, 0), (1, 0), (1, 1), (0, 1)], want=(0, 0, 1))

        for s, t in self.pits_st:
            side = 1 if t > 0 else -1
            for _ in range(36):
                r, ang = rng.uniform(0.75, 2.8), rng.uniform(0, math.tau)
                ls, lt = s + r * math.cos(ang) * 1.3, t + r * math.sin(ang) * 0.7
                b = abs(lt) - self.c
                if KERB_W + 0.05 < b < self.fw - 0.1 and not (1.3 < b < 1.9 and rng.random() < 0.7):
                    leaf(ls, lt, self.zt + 0.007)
        for side in (1, -1):
            s = rng.uniform(0, 0.5)
            while s < self.L:
                if not self.near_junction(s, -2):
                    leaf(s, side * (self.c - 0.04 - 0.7 * rng.random() ** 2), self.z0 + 0.011)
                s += rng.uniform(0.1, 0.55)

    # --------------------------------------------------------- junctions ---
    def _junction_side(self, j, side):
        """Corner kerbs, side-road stub with footpaths, ramps, zebra and stop line on one side."""
        E, c, B, R = self.E, self.c, self.B, self.R
        z0, zt = self.z0, self.zt
        w, sj, stub = j["width"], j["s"], j["stub"]
        far = B + stub
        # side-road surface (asphalt) from the avenue kerb line to the end of the stub
        rect = [(sj - w / 2, side * c), (sj + w / 2, side * c), (sj + w / 2, side * far), (sj - w / 2, side * far)]
        E.face("avenue_side_road", [(a, b, z0) for a, b in rect], [(b / 3, a / 3) for a, b in rect], want=(0, 0, 1))
        self.out["footprints"]["carriageway"].append(_ccw([self.line.xy(a, b) for a, b in rect]))
        arc_n = 8
        for k in (-1, 1):
            edge = sj + k * w / 2
            cs = edge + k * R
            ct = side * (c + R)
            # arc from (cs, side*c) round to (edge, side*(c+R)), radius R about (cs, ct)
            a0 = math.atan2(-side, 0.0)
            a1 = math.atan2(0.0, -k)
            da = (a1 - a0 + math.pi) % math.tau - math.pi
            arc = [(cs + R * math.cos(a0 + da * i / arc_n), ct + R * math.sin(a0 + da * i / arc_n)) for i in range(arc_n + 1)]
            # traverse clockwise so +offset (right of travel) points at the road
            cross = (arc[1][0] - cs) * (arc[2][1] - ct) - (arc[1][1] - ct) * (arc[2][0] - cs)
            path = arc if cross < 0 else arc[::-1]
            E.sweep("avenue_mkerb_bw", path, [(0.0, 0.0, 0.0), (0.0, KERB_H, 0.45), (-KERB_W, KERB_H, 1.0)], z0, 1.0)
            # paved quarter disc behind the kerb
            rin = R - KERB_W
            fan = [(cs + rin * math.cos(a0 + da * i / arc_n), ct + rin * math.sin(a0 + da * i / arc_n))
                   for i in range(arc_n + 1)]
            pmat = "avenue_pavers_grey"
            for p, q in zip(fan, fan[1:]):
                tri = [(cs, ct), p, q]
                E.face(pmat, [(a, b, zt) for a, b in tri], [((abs(b) - c) / PAVER_TILE, a / PAVER_TILE) for a, b in tri],
                       want=(0, 0, 1))
            # road fill outside the kerb arc
            corner = (edge, side * c)
            for p, q in zip(arc, arc[1:]):
                tri = [corner, p, q]
                E.face("avenue_side_road", [(a, b, z0) for a, b in tri], [(b / 3, a / 3) for a, b in tri],
                       want=(0, 0, 1))
            # side-road footpath stub
            run = Run(self, side, c + R, far, R, (edge, 0.0), (0.0, float(side)), (float(k), 0.0), False, 0.0, pmat)
            run.caps = [False, True]
            zc = c + R + 2.1
            run.ramps.append((zc, 3.0, 0.6, KERB_H - 0.02))
            run.paint.append((c + R, far))
            run.build()
            quad = [run.st(c + R, 0), run.st(far, 0), run.st(far, R), run.st(c + R, R)]
            self.out["footprints"]["footpaths"].append(_ccw([self.line.xy(a, b) for a, b in quad]))
        # zebra across the side-road mouth and a stop line for traffic leaving the side road
        zc = c + R + 2.1
        zz = z0 + MARK_Z
        s = sj - w / 2 + 0.45
        while s + 0.5 <= sj + w / 2 - 0.35:
            pts = [(s, side * (zc - 1.5)), (s + 0.5, side * (zc - 1.5)), (s + 0.5, side * (zc + 1.5)), (s, side * (zc + 1.5))]
            E.face("avenue_mark_white", [(a, b, zz) for a, b in pts], [((a - s) / 0.5, b / MARK_V) for a, b in pts],
                   want=(0, 0, 1))
            s += 1.0
        self.out["crossings"].append({"a": self.line.xy(sj - w / 2 - R, side * zc),
                                      "b": self.line.xy(sj + w / 2 + R, side * zc), "width": 3.0})
        # inbound half: traffic heading towards the avenue keeps left
        h0, h1 = (sj + 0.1, sj + w / 2 - 0.2) if side > 0 else (sj - w / 2 + 0.2, sj - 0.1)
        ts = side * (zc + 2.6)
        pts = [(h0, ts), (h1, ts), (h1, ts + 0.3 * side), (h0, ts + 0.3 * side)]
        E.face("avenue_mark_white", [(a, b, zz) for a, b in pts], [((b - ts) / (0.3 * side), a / MARK_V) for a, b in pts],
               want=(0, 0, 1))

    # ------------------------------------------------------------ build ---
    def build(self):
        self.plan()
        self.carriageway()
        self.markings()
        self.patches()
        self._road_stains()
        self.verge()
        self.median()
        self.footpaths()
        self.leaf_litter()
        self.E.flush(self.kit, "avenue")
        out = self.out
        out["footprints"] = {k: [[(round(x, 3), round(y, 3)) for x, y in ring] for ring in v]
                             for k, v in out["footprints"].items()}
        out["crossings"] = [{"a": tuple(round(v, 3) for v in cr["a"]), "b": tuple(round(v, 3) for v in cr["b"]),
                             "width": cr["width"]} for cr in out["crossings"]]
        out["levels"] = {"road": self.z0, "footpath": self.zt, "median": self.zm}
        out["length"] = round(self.L, 2)
        out["junctions"] = [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in j.items()}
                            for j in self.junctions]
        return out


def _ccw(ring):
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
    return list(ring) if area >= 0 else list(ring)[::-1]


def _merge(intervals):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _subtract(span, cuts):
    parts = [span]
    for c0, c1 in cuts:
        nxt = []
        for a, b in parts:
            if c1 <= a or c0 >= b:
                nxt.append((a, b))
                continue
            if c0 > a:
                nxt.append((a, c0))
            if c1 < b:
                nxt.append((c1, b))
        parts = nxt
    return parts


# =============================================================== API ===
def build_avenue(kit, polyline, carriage_w=21.0, median_w=1.8, foot_w=4.0, seed=0, junctions=(), driveways=(),
                 z0=0.02):
    """Build the complete 100 Feet Road cross-section along `polyline`; see the module docstring."""
    materials(kit)
    return Avenue(kit, polyline, carriage_w, median_w, foot_w, seed, junctions, driveways, z0).build()


SHOWCASE = {
    "polyline": [(0.0, -80.0), (0.0, 80.0)],
    "junctions": [{"s": 100.0, "width": 10.0, "side": "both"}],
    "driveways": [(28.0, "left"), (55.0, "right"), (140.0, "left")],
}
BEND = {
    "polyline": [(0.0, -80.0), (0.0, 0.0), (35.0, 75.0)],
    "junctions": [{"s": 120.0, "width": 9.0, "side": "left"}],
    "driveways": [(40.0, "both")],
}


def build(kit, variant="showcase"):
    """Preview: a 160 m straight avenue with one crossroads ("showcase") or a bent one ("bend")."""
    cfg = BEND if variant == "bend" else SHOWCASE
    return build_avenue(kit, cfg["polyline"], seed=0, junctions=cfg["junctions"], driveways=cfg["driveways"])
