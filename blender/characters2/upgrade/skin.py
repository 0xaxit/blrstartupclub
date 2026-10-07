"""Face / eye / skin / shoe detail passes on the finished albedo (glTF-safe:
everything lives in the base-colour texture, so it survives the web toon shader).

process(ctx, prof): after texture.process. Works in UV space through the
rest-pose position raster (common.raster), so regions are found in 3D:

  face  front-facing head texels are projected onto a 0.5 mm grid in the face
        plane (x, z); eyes = dark iris blobs with bright sclera left and right,
        found as a symmetric pair; nose tip = the most forward face point;
        mouth = the reddest band under the nose
  eyes  pupil/iris contrast + limbal ring, cleaner sclera, a painted catchlight
  skin  fine mottling (breaks the airbrushed wax), low-frequency warm/cool
        variation, cheek/nose/ear flush, lip colour and a mouth line
  shoes sole wall + groove, stitch line, toe-cap seam, laces over the tongue
        (profile "shoes": sneaker | formal | heel | sandal)

Writes <work>/skin_debug.png (face-plane view with the landmarks) for checks.
"""

import os

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import common
import texture

GRID = 0.0005  # face-plane cell (m)


def _img_path(ctx):
    return os.path.join(ctx["work"], f"albedo_{ctx['id']}.png")


def _vertex_weights(body, names):
    idx = {g.index for g in body.vertex_groups if g.name in names}
    w = np.zeros(len(body.data.vertices), np.float32)
    for v in body.data.vertices:
        w[v.index] = sum(e.weight for e in v.groups if e.group in idx)
    return w


def _poly_weight(body, names):
    vw = _vertex_weights(body, names)
    out = np.zeros(len(body.data.polygons), np.float32)
    for p in body.data.polygons:
        out[p.index] = vw[list(p.vertices)].mean()
    return out


def _blur(a, r):
    """Separable Gaussian (sigma r px) on a float 2-D array, edge-clamped."""
    if r <= 0:
        return a
    rad = max(1, int(3 * r))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / r) ** 2).astype(np.float32)
    k /= k.sum()
    p = np.pad(a, rad, mode="edge")
    tmp = sum(k[i] * p[:, i:i + a.shape[1]] for i in range(2 * rad + 1))
    return sum(k[i] * tmp[i:i + a.shape[0], :] for i in range(2 * rad + 1)).astype(np.float32)


def _noise(shape, scale, seed):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(np.float32)
    n = _blur(n, scale)
    return n / max(float(n.std()), 1e-6)


# ----------------------------------------------------------------------------- face plane

def face_plane(ctx, rgb, pos, nrm, face):
    arm, body = ctx["arm"], ctx["body"]
    head = arm.matrix_world @ arm.data.bones["head"].head_local
    hw = _poly_weight(body, {"head", "neck_01"})
    valid = face >= 0
    fw = np.zeros(face.shape, np.float32)
    fw[valid] = hw[face[valid]]
    x, y, z = pos[..., 0] - head.x, pos[..., 1], pos[..., 2] - head.z
    sel = valid & (fw > 0.5) & (nrm[..., 1] < -0.2) & (np.abs(x) < 0.09) & (z > -0.06) & (z < 0.2)
    # near-black texels (bake gaps, inner-mouth/socket layers) speckle the projection
    # and fake iris blobs (collegegirl): keep them out of the landmark view
    proj = sel & (rgb.max(-1) > 0.05)
    ys, xs = np.nonzero(proj)
    gx = ((x[ys, xs] + 0.09) / GRID).astype(int)
    gz = ((0.2 - z[ys, xs]) / GRID).astype(int)
    W, H = int(0.18 / GRID), int(0.26 / GRID)
    depth = np.full((H, W), 1e9, np.float32)
    ty = np.full((H, W), -1, np.int32)
    tx = np.full((H, W), -1, np.int32)
    order = np.argsort(-y[ys, xs])  # far first, near last wins
    gz_o, gx_o = gz[order], gx[order]
    ok = (gz_o >= 0) & (gz_o < H) & (gx_o >= 0) & (gx_o < W)
    depth[gz_o[ok], gx_o[ok]] = y[ys, xs][order][ok]
    ty[gz_o[ok], gx_o[ok]] = ys[order][ok]
    tx[gz_o[ok], gx_o[ok]] = xs[order][ok]
    have = ty >= 0
    col = np.zeros((H, W, 3), np.float32)
    col[have] = rgb[ty[have], tx[have]]
    col, have2 = common.dilate(col, have, iters=8)
    dep, _ = common.dilate(depth[..., None], have, iters=8)
    return dict(head=head, col=col, have=have2, depth=dep[..., 0], W=W, H=H, sel=sel, x=x, z=z, y=pos[..., 1])


def _gx(xm):
    return int((xm + 0.09) / GRID)


def _gz(zm):
    return int((0.2 - zm) / GRID)


def eye_hint_xz(ctx, fp, hint):
    """Profile eye hint {x, drop} (metres at height 1.66, like collegegirl_hair's measured
    CG_EYE_CENTER: |x| off the midline, drop below the top of the mesh) -> face-plane
    (x, z) of the (left, right) eyes. Used when hair-wisp geometry over the face breaks the
    colour-based pair search (collegegirl)."""
    s = ctx["height"] / 1.66
    top = max((ctx["body"].matrix_world @ v.co).z for v in ctx["body"].data.vertices)
    ez = top - hint["drop"] * s - fp["head"].z
    if "xl" in hint:  # measured per eye, head-relative (the face is not centred on the head joint)
        return {"l": (hint["xl"] * s, ez), "r": (hint["xr"] * s, ez)}
    hx = hint["x"] * s
    return {"l": (hx - fp["head"].x, ez), "r": (-hx - fp["head"].x, ez)}


def landmarks(fp, hint_xz=None):
    col, have = fp["col"], fp["have"]
    lum = col.mean(-1)
    lum = np.where(have, lum, lum[have].mean())
    # median first: thin dark strands (hair-wisp geometry over the forehead and
    # cheeks) are frontmost in the projection and read as dark blobs
    lum8 = Image.fromarray((np.clip(lum, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(7))
    L = _blur(np.asarray(lum8).astype(np.float32) / 255, 2.5)
    d = int(0.007 / GRID)
    # iris score: darker than both horizontal neighbours (sclera), brows fail this
    left = np.roll(L, d, 1)
    right = np.roll(L, -d, 1)
    side_min = np.minimum(left, right)
    # sclera test: both horizontal neighbours brighter than typical skin (brow tips
    # and nostrils have skin on one side only; collegegirl picked the brow tails)
    skin_med = float(np.median(L[have]))
    score = side_min - L + 0.6 * np.clip(side_min - skin_med, -0.2, 0.3)
    # candidates per side: the strongest local maxima in the search band
    # (2-16 cm above the head joint, 1.5-4.7 cm off centre), then the most
    # mirror-symmetric, level pair wins
    z0, z1 = _gz(0.16), _gz(0.02)
    r = int(0.006 / GRID)
    cands = {}
    for side, sgn in (("l", 1), ("r", -1)):
        xs = sorted((_gx(sgn * 0.015), _gx(sgn * 0.047)))
        win = score[z0:z1, xs[0]:xs[1]].copy()
        found = []
        for _ in range(6):
            k = np.unravel_index(np.argmax(win), win.shape)
            found.append((z0 + k[0], xs[0] + k[1], float(win[k])))
            win[max(0, k[0] - r):k[0] + r, max(0, k[1] - r):k[1] + r] = -1e9
        cands[side] = found
    top = max(c[2] for c in cands["l"] + cands["r"])
    best_pair, best_cost = None, 1e9
    for a in cands["l"]:
        for b in cands["r"]:
            xa, xb = a[1] * GRID - 0.09, b[1] * GRID - 0.09
            dz = abs(a[0] - b[0]) * GRID
            cost = -(a[2] + b[2]) / max(top, 1e-6) + abs(xa + xb) / 0.03 + dz / 0.005
            if cost < best_cost:
                best_pair, best_cost = (a, b), cost
    best = {"l": best_pair[0], "r": best_pair[1]}
    # snap each eye to the darkest blob nearby (the pupil): the score peaks on
    # the sclera/iris edge, e.g. techie's outer eye corner
    rx, rz = int(0.007 / GRID), int(0.003 / GRID)
    for side, (gz_, gx_, sc) in list(best.items()):
        win = L[gz_ - rz:gz_ + rz + 1, gx_ - rx:gx_ + rx + 1]
        k = np.unravel_index(np.argmin(win), win.shape)
        best[side] = (gz_ - rz + k[0], gx_ - rx + k[1], sc)
    eyes = {s: (b[1] * GRID - 0.09, 0.2 - b[0] * GRID) for s, b in best.items()}
    if hint_xz:
        # trust the profile hint over the blob search when they disagree by > 5 mm; either way
        # snap the final position to the darkest blob (pupil) within +-4 x 2.5 mm of the hint
        hx_, hz_ = int(0.004 / GRID), int(0.0025 / GRID)
        for side, (hx, hz) in hint_xz.items():
            det = eyes[side]
            off = float(np.hypot(det[0] - hx, det[1] - hz))
            g_x, g_z = _gx(hx), _gz(hz)
            win = L[g_z - hz_:g_z + hz_ + 1, g_x - hx_:g_x + hx_ + 1]
            k = np.unravel_index(np.argmin(win), win.shape)
            snapped = ((g_x - hx_ + k[1]) * GRID - 0.09, 0.2 - (g_z - hz_ + k[0]) * GRID)
            print(f"SKIN eye hint {side}: detected {tuple(round(c, 4) for c in det)} hint "
                  f"{(round(hx, 4), round(hz, 4))} off {off * 1000:.1f} mm -> "
                  f"{'hint' if off > 0.005 else 'detected'}")
            if off > 0.005:
                eyes[side] = snapped
    ez = (eyes["l"][1] + eyes["r"][1]) / 2
    sep = abs(eyes["l"][0] - eyes["r"][0])
    # nose tip: most forward point below the eyes, near the midline
    dep = fp["depth"]
    zz0, zz1 = _gz(ez - 0.01), _gz(ez - 0.075)
    xx0, xx1 = _gx(-0.015), _gx(0.015)
    win = np.where(have[zz0:zz1, xx0:xx1], dep[zz0:zz1, xx0:xx1], 1e9)
    k = np.unravel_index(np.argmin(win), win.shape)
    nose = (xx0 + k[1]) * GRID - 0.09, 0.2 - (zz0 + k[0]) * GRID
    # mouth: reddest horizontal band 1.5-5 cm under the nose tip
    red = col[..., 0] - col[..., 1]
    red = _blur(np.where(have, red, 0), 2)
    zz0, zz1 = _gz(nose[1] - 0.012), _gz(nose[1] - 0.05)
    xx0, xx1 = _gx(-0.02), _gx(0.02)
    prof = red[zz0:zz1, xx0:xx1].mean(1)
    mz = 0.2 - (zz0 + int(np.argmax(prof))) * GRID
    # mouth line: darkest row within +-6 mm of the lip centre
    lum2 = _blur(lum, 1.2)
    a, b = _gz(mz + 0.006), _gz(mz - 0.006)
    rows = lum2[a:b, xx0:xx1].mean(1)
    mline = 0.2 - (a + int(np.argmin(rows))) * GRID
    ok = 0.045 < sep < 0.075 and 0.018 < ez - nose[1] < 0.065 and abs(eyes["l"][1] - eyes["r"][1]) < 0.006
    lm = dict(eyes=eyes, eye_z=ez, eye_sep=sep, nose=nose, mouth=(0.0, mz), mouth_line=mline, eyes_ok=ok,
              iris_score={s: round(b[2], 4) for s, b in best.items()})
    print("SKIN landmarks", {k: (tuple(round(c, 4) for c in v) if isinstance(v, tuple) else v)
                             for k, v in lm.items() if k != "eyes"},
          {s: tuple(round(c, 4) for c in v) for s, v in eyes.items()})
    return lm


def debug_image(fp, lm, path):
    im = Image.fromarray((np.clip(fp["col"], 0, 1) * 255).astype(np.uint8)).resize((fp["W"] * 2, fp["H"] * 2))
    d = ImageDraw.Draw(im)

    def mark(xm, zm, r, c):
        X, Z = _gx(xm) * 2, _gz(zm) * 2
        d.ellipse((X - r, Z - r, X + r, Z + r), outline=c, width=2)
    for e in lm["eyes"].values():
        mark(e[0], e[1], 14, (0, 255, 0))
    mark(lm["nose"][0], lm["nose"][1], 10, (255, 255, 0))
    mark(0, lm["mouth"][1], 10, (255, 0, 255))
    d.line((_gx(-0.025) * 2, _gz(lm["mouth_line"]) * 2, _gx(0.025) * 2, _gz(lm["mouth_line"]) * 2), fill=(0, 200, 255))
    im.save(path)


# ----------------------------------------------------------------------------- passes

def _face_dist(fp, lm_xz, sx, sz):
    x, z = fp["x"], fp["z"]
    return np.sqrt(((x - lm_xz[0]) / sx) ** 2 + ((z - lm_xz[1]) / sz) ** 2)


def eyes_pass(rgb, fp, lm, k=1.0, depth_gate=False):
    """depth_gate: only texels on the eye surface (within 4 mm of the iris texels' median
    depth) are painted, so hair-wisp / lash geometry floating in front of the eye is not
    smeared with iris colour (collegegirl)."""
    out = rgb.copy()
    iris_r = 0.0062
    for s, (ex, ez) in lm["eyes"].items():
        sel = fp["sel"]
        dx, dz = fp["x"] - ex, fp["z"] - ez
        r = np.sqrt(dx ** 2 + dz ** 2)
        m_iris = sel & (r < iris_r * 1.15)
        if not m_iris.any():
            continue
        if depth_gate:
            ymed = float(np.median(fp["y"][m_iris]))
            sel = sel & (np.abs(fp["y"] - ymed) < 0.004)
            m_iris = m_iris & sel
            if not m_iris.any():
                continue
        base = out[m_iris]
        rr = r[m_iris] / iris_r
        lum = base.mean(-1, keepdims=True)
        # iris: deep warm brown, darker pupil, darker limbal ring
        iris_col = np.array([0.20, 0.12, 0.07], np.float32)
        tint = np.clip(lum / max(float(lum.mean()), 1e-3), 0.6, 1.4) * iris_col
        pupil = np.clip(1 - (rr - 0.3) / 0.15, 0, 1)[:, None]
        limbal = np.clip((rr - 0.78) / 0.2, 0, 1)[:, None]
        edge = np.clip((1.15 - rr) / 0.15, 0, 1)[:, None]
        new = tint * (1 - 0.55 * limbal)
        new = new * (1 - pupil) + np.array([0.03, 0.025, 0.02]) * pupil
        a = 0.4 * k * edge
        out[m_iris] = base * (1 - a) + new * a
        # sclera: bright, low-saturation texels right beside the iris -> clean warm white
        m_scl = sel & (np.abs(dz) < iris_r * 0.75) & (np.abs(dx) > iris_r * 1.05) & (np.abs(dx) < iris_r * 2.2)
        if m_scl.any():
            b = out[m_scl]
            lum = b.mean(-1)
            sat = (b.max(-1) - b.min(-1)) / np.maximum(b.max(-1), 1e-3)
            q = ((lum > 0.42) & (sat < 0.3)).astype(np.float32)[:, None] * 0.7 * k
            tgt = np.array([0.86, 0.81, 0.76], np.float32) * np.clip(lum / max(float(lum.max()), 1e-3), 0.75, 1.0)[:, None]
            out[m_scl] = b * (1 - q) + tgt * q
        # catchlight: small soft highlight up and toward the key light (viewer's left)
        cx, cz = ex + 0.0018, ez + 0.0019
        rc = np.sqrt((fp["x"] - cx) ** 2 + (fp["z"] - cz) ** 2)
        m_c = sel & (rc < 0.0026)
        if m_c.any():
            a = (np.clip(1 - rc[m_c] / 0.0026, 0, 1) ** 1.2)[:, None] * 0.95 * k
            out[m_c] = out[m_c] * (1 - a) + np.array([0.92, 0.9, 0.88]) * a
    return out


def skin_pass(rgb, fp, lm, k=1.0, seed=7, desat=0.12, flush=1.0, lip=1.0):
    """Mottling on all skin + flush on cheeks/nose/ears + lips."""
    skin = texture.skin_mask(rgb)
    skin = _blur(skin, 1.5)
    out = rgb.copy()
    # fine mottling (pores / uneven tone) and blotchy low-frequency hue variation
    fine = _noise(rgb.shape[:2], 0.7, seed)
    fine *= 0.0  # u5 critics: blotchy/melted skin read worse than the generator's own texture
    blot = _noise(rgb.shape[:2], 6.0, seed + 1)
    lum_gain = 1 + 0.035 * k * fine
    warm = np.stack([1 + 0.03 * blot, 1 - 0.005 * blot, 1 - 0.03 * blot], -1)
    out = out * (1 - skin[..., None]) + np.clip(out * lum_gain[..., None] * warm, 0, 1) * skin[..., None]
    # less orange: pull skin 12% toward its luminance (critics: "waxy orange skin")
    lum = out.mean(-1, keepdims=True)
    out = out * (1 - desat * k * skin[..., None]) + lum * desat * k * skin[..., None]
    sel = fp["sel"]
    ez, sep = lm["eye_z"], max(lm["eye_sep"], 0.05)
    flush_col = np.array([0.66, 0.30, 0.24], np.float32)
    regions = [(lm["nose"], 0.011, 0.013, 0.16 * flush)]
    if lm.get("eyes_ok", True):
        regions += [((sep * 0.62, ez - 0.032), 0.022, 0.018, 0.2 * flush), ((-sep * 0.62, ez - 0.032), 0.022, 0.018, 0.2 * flush)]
    for (cx, cz), sx, sz, a in regions:
        dd = _face_dist(fp, (cx, cz), sx, sz)
        m = sel & (dd < 1.5)
        w = (np.exp(-dd[m] ** 2) * a * k)[:, None] * skin[m][:, None]
        lum = out[m].mean(-1, keepdims=True)
        tgt = flush_col * lum / max(float(flush_col.mean()), 1e-3)
        out[m] = out[m] * (1 - w) + np.clip(tgt, 0, 1) * w
    # lips: redden + deepen, darker mouth line
    lip_c = (0.0, lm["mouth"][1])
    dd = _face_dist(fp, lip_c, 0.022, 0.0085)
    m = sel & (dd < 1.4)
    if m.any():
        w = (np.clip(1.4 - dd[m], 0, 1) ** 0.8 * 0.3 * lip * k)[:, None]
        lum = out[m].mean(-1, keepdims=True)
        tgt = np.array([0.52, 0.24, 0.22], np.float32) * lum / 0.33
        out[m] = out[m] * (1 - w) + np.clip(tgt, 0, 1) * w
    dz = np.abs(fp["z"] - lm["mouth_line"])
    m = sel & (dz < 0.0014) & (np.abs(fp["x"]) < 0.021)
    if m.any():
        taper = np.clip(1 - np.abs(fp["x"][m]) / 0.021, 0, 1) ** 0.5
        w = ((1 - dz[m] / 0.0014) * taper * 0.35 * k)[:, None]
        out[m] = out[m] * (1 - w) + out[m] * 0.45 * w
    return out


def ears_flush(rgb, pos, face, body, head, k=1.0):
    hw = _poly_weight(body, {"head"})
    valid = face >= 0
    fw = np.zeros(face.shape, np.float32)
    fw[valid] = hw[face[valid]]
    x = np.abs(pos[..., 0] - head.x)
    z = pos[..., 2] - head.z
    m = valid & (fw > 0.5) & (x > 0.062) & (z > 0.02) & (z < 0.12) & (texture.skin_mask(rgb) > 0.5)
    out = rgb.copy()
    if m.any():
        w = 0.18 * k
        lum = out[m].mean(-1, keepdims=True)
        out[m] = out[m] * (1 - w) + np.clip(np.array([0.66, 0.3, 0.24]) * lum / 0.4, 0, 1) * w
    print("SKIN ears texels", int(m.sum()))
    return out


def shoes_pass(rgb, pos, nrm, face, ctx, style="sneaker", k=1.0):
    if not style:
        return rgb
    arm, body = ctx["arm"], ctx["body"]
    out = rgb.copy()
    valid = face >= 0
    for s in ("l", "r"):
        fw = _poly_weight(body, {f"foot_{s}", f"ball_{s}"})
        w = np.zeros(face.shape, np.float32)
        w[valid] = fw[face[valid]]
        ankle = arm.matrix_world @ arm.data.bones[f"foot_{s}"].head_local
        ball = arm.matrix_world @ arm.data.bones[f"ball_{s}"].head_local
        f = ball - ankle
        f.z = 0
        f.normalize()
        lat = np.array((-f.y, f.x, 0.0), np.float32)
        fv = np.array((f.x, f.y, 0.0), np.float32)
        rel = pos - np.array((ankle.x, ankle.y, 0.0), np.float32)
        u = rel @ fv  # along the foot (toe positive)
        v = rel @ lat
        z = pos[..., 2]
        shoe = valid & (w > 0.5) & (z < ankle.z + 0.01)
        if shoe.sum() < 50:
            continue
        zmin = float(np.percentile(z[shoe], 1))
        umax = float(np.percentile(u[shoe], 99.5))
        umin = float(np.percentile(u[shoe], 0.5))
        side_wall = shoe & (np.abs(nrm[..., 2]) < 0.75)
        sole_h = {"sneaker": 0.026, "formal": 0.016, "heel": 0.012, "sandal": 0.018}.get(style, 0.02)
        lum_all = out[shoe].mean(-1)
        shoe_lum = float(np.median(lum_all))
        # sole wall: slightly different tone (off-white rubber on sneakers, dark edge on formal)
        sole = side_wall & (z < zmin + sole_h)
        if style == "sneaker":
            sole_col = np.array([0.86, 0.85, 0.82]) if shoe_lum > 0.55 else np.array([0.82, 0.8, 0.76])
            out[sole] = out[sole] * 0.35 + sole_col * np.clip(out[sole].mean(-1, keepdims=True) / max(shoe_lum, 1e-3), 0.8, 1.05) * 0.65
            # tread band at the very bottom
            bot = side_wall & (z < zmin + 0.006)
            out[bot] *= 0.72
        else:
            out[sole] = out[sole] * 0.4 + np.array([0.09, 0.075, 0.065]) * 0.6
        # groove line where the sole meets the upper
        g = side_wall & (np.abs(z - (zmin + sole_h)) < 0.0016)
        out[g] *= 1 - 0.55 * k
        if style in ("sneaker", "formal"):
            # stitch line: dashes 4 mm above the groove along the upper
            st = side_wall & (np.abs(z - (zmin + sole_h + 0.0045)) < 0.0009)
            dash = (np.floor((u + v) / 0.0032) % 2) == 0
            out[st & dash] *= 1 - 0.3 * k
            # toe-cap seam
            ts = shoe & (np.abs(u - (umax - 0.04)) < 0.0012) & (z > zmin + sole_h)
            out[ts] *= 1 - 0.35 * k
        if style == "sneaker":
            # laces over the tongue: bars across the instep with eyelets, slight shading
            top = shoe & (nrm[..., 2] > 0.3) & (z > zmin + sole_h + 0.02)
            u0, u1 = umin + 0.07 * (umax - umin) + 0.03, umax - 0.065
            span = u1 - u0
            if span > 0.02:
                n = 5
                bars = np.zeros(face.shape, bool)
                edge = np.zeros(face.shape, bool)
                eyelet = np.zeros(face.shape, bool)
                for i in range(n):
                    uc = u0 + span * (i + 0.5) / n
                    half = 0.015 + 0.003 * (i / n)
                    d = np.abs(u - uc - 0.12 * v)  # slight diagonal
                    in_w = np.abs(v) < half
                    bars |= top & in_w & (d < 0.0021)
                    edge |= top & in_w & (d >= 0.0021) & (d < 0.0033)
                    for sv in (-1, 1):
                        de = np.sqrt((u - uc) ** 2 + (v - sv * (half + 0.003)) ** 2)
                        eyelet |= top & (de < 0.0022)
                lace_col = np.array([0.93, 0.92, 0.9]) if shoe_lum > 0.5 else np.array([0.12, 0.12, 0.13])
                out[edge] *= 1 - 0.55 * k
                out[bars] = out[bars] * 0.3 + lace_col * 0.7
                out[eyelet] *= 1 - 0.55 * k
                # tongue shadow each side of the lace field
                tg = top & (np.abs(np.abs(v) - 0.021) < 0.0015) & (u > u0 - 0.005) & (u < u1 + 0.005)
                out[tg] *= 1 - 0.25 * k
                print("SKIN shoe", s, "lace texels", int(bars.sum()), "eyelets", int(eyelet.sum()))
        print("SKIN shoe", s, style, "texels", int(shoe.sum()), "sole", int(sole.sum()), "lum", round(shoe_lum, 2))
    return out


def roughness_pass(ctx, rgb, fp, lm, pos, face):
    """Matte hair (the sculpted shell read as a glossy helmet, u1), less waxy skin,
    wet eyes. Edits the roughness map texture.process wrote (rough_<id>.png)."""
    rp = os.path.join(ctx["work"], f"rough_{ctx['id']}.png")
    if not os.path.exists(rp):
        print("SKIN no roughness map")
        return
    body = ctx["body"]
    size = rgb.shape[0]
    hw = _poly_weight(body, {"head"})
    valid = face >= 0
    fw = np.zeros(face.shape, np.float32)
    fw[valid] = hw[face[valid]]
    lum = rgb.mean(-1)
    hair = valid & (fw > 0.5) & (lum < 0.16) & (texture.skin_mask(rgb) < 0.5)
    skin = texture.skin_mask(rgb) > 0.5
    eyes = np.zeros(face.shape, bool)
    for ex, ez in (lm["eyes"].values() if lm["eyes_ok"] else []):
        eyes |= fp["sel"] & (np.sqrt((fp["x"] - ex) ** 2 + (fp["z"] - ez) ** 2) < 0.009)
    im = Image.open(rp).convert("L")
    r = np.asarray(im.resize((size, size), Image.BILINEAR)).astype(np.float32) / 255
    r = np.where(skin, np.maximum(r, 0.72), r)
    r = np.where(hair, np.maximum(r, 0.85), r)
    r = np.where(eyes, 0.22, r)
    out = Image.fromarray((np.clip(r, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.BILINEAR)
    out.convert("RGB").save(rp)
    img = next((i for i in bpy.data.images if i.filepath and os.path.abspath(bpy.path.abspath(i.filepath)) == rp), None)
    if img is not None:
        img.reload()
    # lower dielectric specular on the body material (nose/forehead hotspots, u3)
    for m in body.data.materials:
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None
        if bsdf is not None and "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = min(bsdf.inputs["Specular IOR Level"].default_value, 0.35)
    print("SKIN roughness hair", int(hair.sum()), "skin", int(skin.sum()), "eyes", int(eyes.sum()), "img", bool(img))


def match_hands(rgb, face, body, fp, k=0.7):
    """Pull hand skin to the face's mean skin colour (u1/u2 critic: orange toy
    hands, a different skin tone from the face)."""
    skin = texture.skin_mask(rgb) > 0.5
    fsel = fp["sel"] & skin
    if fsel.sum() < 200:
        return rgb
    fmean = rgb[fsel].reshape(-1, 3).mean(0)
    hw = _poly_weight(body, {"hand_l", "hand_r", "lowerarm_l", "lowerarm_r"})
    valid = face >= 0
    w = np.zeros(face.shape, np.float32)
    w[valid] = hw[face[valid]]
    hsel = valid & (w > 0.5) & skin
    if hsel.sum() < 200:
        return rgb
    hmean = rgb[hsel].reshape(-1, 3).mean(0)
    gain = fmean / np.maximum(hmean, 1e-3)
    m = _blur((valid & (w > 0.35)).astype(np.float32) * texture.skin_mask(rgb), 1.5)[..., None] * k
    out = rgb * (1 - m) + np.clip(rgb * gain, 0, 1) * m
    print("SKIN hands", (hmean * 255).round().tolist(), "-> face", (fmean * 255).round().tolist())
    return out


def eye_polygons(fp, lm, face):
    """Body polygons covering the eye openings (iris + visible sclera)."""
    m = np.zeros(face.shape, bool)
    for ex, ez in lm["eyes"].values():
        dx, dz = np.abs(fp["x"] - ex), np.abs(fp["z"] - ez)
        m |= fp["sel"] & (dx < 0.0125) & (dz < 0.0055)
    polys = np.unique(face[m])
    return [int(p) for p in polys if p >= 0]


def eye_material(ctx):
    """Give the eye openings their own material: wet (low roughness), low broad
    specular so the dark iris is not washed grey by sky reflection but the sun
    still leaves a small sharp catchlight (u1-u4 and collegeguy critics:
    'pale grey glassy eyes' under the single body material). glTF-safe: a
    second material on the body mesh (one more draw call in game)."""
    polys = ctx.get("eye_polys")
    body = ctx["body"]
    if not polys:
        print("SKIN eye material skipped (no eye polygons)")
        return
    base = body.data.materials[0]
    eye = base.copy()
    eye.name = f"{ctx['id']}_eyes"
    nt = eye.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    for link in list(bsdf.inputs["Roughness"].links):
        nt.links.remove(link)
    for link in list(bsdf.inputs["Normal"].links):
        nt.links.remove(link)
    bsdf.inputs["Roughness"].default_value = 0.1
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22
    body.data.materials.append(eye)
    idx = len(body.data.materials) - 1
    for p in polys:
        body.data.polygons[p].material_index = idx
    body.data.update()
    print("SKIN eye material polys", len(polys))


def process(ctx, prof, skip=()):
    body = ctx["body"]
    path = _img_path(ctx)
    if not os.path.exists(path):
        print("SKIN no albedo at", path)
        return
    im = Image.open(path).convert("RGB")
    size = im.size[0]
    rgb = np.asarray(im).astype(np.float32) / 255
    pos, nrm, face = common.raster(body, size)
    fk = prof.get("face", {})
    if "face" not in skip:
        fp = face_plane(ctx, rgb, pos, nrm, face)
        hint = fk.get("eye_hint")
        lm = landmarks(fp, eye_hint_xz(ctx, fp, hint) if hint else None)
        debug_image(fp, lm, os.path.join(ctx["work"], "skin_debug.png"))
        if not lm["eyes_ok"]:
            print("SKIN eye pair implausible: eye pass and cheek flush skipped")
        if fk.get("eyes", 1.0) > 0 and lm["eyes_ok"]:
            rgb = eyes_pass(rgb, fp, lm, fk.get("eyes", 1.0), fk.get("depth_gate", False))
        rgb = skin_pass(rgb, fp, lm, fk.get("skin", 1.0), desat=fk.get("desat", 0.12),
                      flush=fk.get("flush", 1.0), lip=fk.get("lip", 1.0))
        rgb = ears_flush(rgb, pos, face, body, fp["head"], fk.get("skin", 1.0))
        rgb = match_hands(rgb, face, body, fp)
        roughness_pass(ctx, rgb, fp, lm, pos, face)
        fp2 = face_plane(ctx, rgb, pos, nrm, face)
        debug_image(fp2, lm, os.path.join(ctx["work"], "skin_debug_after.png"))
        ctx["face_lm"], ctx["face_fp"] = lm, fp2  # for builder passes chained on post_texture
        if lm["eyes_ok"]:
            ctx["eye_polys"] = eye_polygons(fp, lm, face)
    if "shoes" not in skip:
        rgb = shoes_pass(rgb, pos, nrm, face, ctx, prof.get("shoes"))
    # edge padding: the generator's grey UV gutters bleed into light garments as
    # dark crack lines at in-game mip levels (uncle request 3)
    used = face >= 0
    rgb, _ok = common.dilate(rgb, used, iters=16)
    print("SKIN gutter padding texels", int((~used).sum()))
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)
    img = bpy.data.images.get(f"albedo_{ctx['id']}")
    if img is not None:
        img.reload()
    print("SKIN wrote", path)
