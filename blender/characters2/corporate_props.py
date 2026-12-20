"""Corporate (Priya) props for build2.py: ID lanyard with a readable card and a
leather shoulder tote. Registered into props.py's namespace by
corporate_build.py (shared scripts are not edited).

Both props are built on the rest-pose surface and pushed out of the body with
a nearest-surface test, so straps drape over the collar, bust and shoulder
instead of floating or cutting in.

  corporate_lanyard: ribbon round the back of the collar, two legs drawn taut
      over the chest to a metal clip, a CR80-sized card tilted so its lower
      edge rests on the stomach. The card face is a generated texture: a plain
      colour band, the character's own concept face as the photo, name, role,
      employee number and a barcode. No company name or logo on purpose.
  corporate_tote: cognac leather tote hanging behind the right hip, two
      handles over the right shoulder. The bag is rigid on the pelvis, the
      handles copy the torso weights.
"""

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

import blr_paths
import common
import props

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
CONCEPT_DIR = str(blr_paths.CHARS2_DIR / "corporate" / "concept")
CARD_W, CARD_H, CARD_T = 0.058, 0.092, 0.0024


# --------------------------------------------------------------------------- geometry helpers

def push_out(bvh, p, off, iters=3):
    """Move p to at least `off` outside the nearest body surface."""
    p = p.copy()
    nrm_out = None
    for _ in range(iters):
        loc, nrm, _i, _d = bvh.find_nearest(p)
        if loc is None:
            break
        nrm_out = nrm
        gap = (p - loc).dot(nrm)
        if gap >= off - 1e-4:
            break
        p = loc + nrm * off
    return p, nrm_out


def smooth_open(pts, iters=2, fixed=()):
    pts = [p.copy() for p in pts]
    n = len(pts)
    for _ in range(iters):
        nxt = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, n - 1)] + [pts[-1]]
        for i in fixed:
            nxt[i] = pts[i]
        pts = nxt
    return pts


def resample(ctrl, n):
    """Catmull-Rom through ctrl, n points (ends included)."""
    c = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    segs = len(ctrl) - 1
    out = []
    for k in range(n):
        t = k / (n - 1) * segs
        i = min(int(t), segs - 1)
        u = t - i
        p0, p1, p2, p3 = c[i], c[i + 1], c[i + 2], c[i + 3]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return out


def drape(bvh, ctrl, n, off, fixed_ends=True):
    pts = resample(ctrl, n)
    for _ in range(3):
        res = [push_out(bvh, p, off) for p in pts]
        pts = [r[0] for r in res]
        pts = smooth_open(pts, 1, fixed=(0, len(pts) - 1) if fixed_ends else ())
    res = [push_out(bvh, p, off) for p in pts]
    pts = [r[0] for r in res]
    nrms = [r[1] if r[1] is not None else Vector((0, -1, 0)) for r in res]
    return pts, nrms


def ribbon(points, normals, width, thick, name, material):
    return props._strip(points, normals, width, thick, name, material, closed=False)


# --------------------------------------------------------------------------- ID card

def card_image(work, concept="v1.png"):
    CONCEPT = os.path.join(CONCEPT_DIR, concept)
    from PIL import Image, ImageDraw, ImageFont
    W, H = 432, 688
    im = Image.new("RGB", (W, H), (248, 248, 245))
    d = ImageDraw.Draw(im)
    band = (22, 92, 110)
    d.rectangle((0, 0, W, 104), fill=band)
    d.rectangle((0, H - 30, W, H), fill=band)

    def font(bold, size):
        try:
            return ImageFont.truetype(FONT_DIR + ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)
        except OSError:
            return ImageFont.load_default()

    # punched slot for the clip; the band carries no lettering (r1 critic read
    # small header text as a garbled brand strip)
    d.rounded_rectangle((W // 2 - 44, 30, W // 2 + 44, 48), radius=8, fill=(236, 238, 238))
    box = (86, 124, W - 86, 124 + 316)
    if os.path.exists(CONCEPT):
        src = Image.open(CONCEPT).convert("RGB")
        w, h = src.size
        face = src.crop((int(w * 0.375), int(h * 0.015), int(w * 0.625), int(h * 0.225)))
        im.paste(face.resize((box[2] - box[0], box[3] - box[1])), box[:2])
    else:
        d.rectangle(box, fill=(200, 205, 212))
    d.rectangle(box, outline=(90, 90, 90), width=3)
    d.text((W // 2, 492), "PRIYA", font=font(True, 78), fill=(18, 18, 22), anchor="mm")
    d.text((W // 2, 556), "RAO", font=font(True, 56), fill=(40, 40, 46), anchor="mm")
    import random
    rr = random.Random(7)
    x = 70
    while x < W - 70:
        bw = rr.choice((2, 3, 5))
        d.rectangle((x, 596, x + bw - 1, 640), fill=(20, 20, 20))
        x += bw + rr.choice((2, 3, 4))
    path = os.path.join(work, "id_card.png")
    im.save(path)
    img = bpy.data.images.load(path)
    img.name = "id_card_print"
    return img


def card_mesh(place, img):
    """Card box in local coords (face normal -Y, top edge at z=0), UV front face
    to the whole image, everything else to the white margin."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, -CARD_H / 2))
                          @ Matrix.Diagonal((CARD_W, CARD_T, CARD_H, 1)))
    for f in bm.faces:
        front = f.normal.y < -0.9
        for lp in f.loops:
            co = lp.vert.co
            if front:
                lp[uv].uv = (co.x / CARD_W + 0.5, (co.z + CARD_H) / CARD_H)
            else:
                lp[uv].uv = (0.97, 0.55)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) > 1e-5],
                    offset=0.004, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    m = common.plain_material("id_card_print", image=img, rough=0.28)
    return props.mesh_obj(bm, "id_card", m, sharp_deg=60)


# --------------------------------------------------------------------------- lanyard

def corporate_lanyard(ctx):
    arm, body = ctx["arm"], ctx["body"]
    bvh = props.body_bvh(body)
    neck = props.bone_head(arm, "neck_01")
    head = props.bone_head(arm, "head")
    s3 = props.bone_head(arm, "spine_03")
    s2 = props.bone_head(arm, "spine_02")
    off = 0.004
    # bust apex: the most forward (-Y) front surface point between spine_02 and the neck
    apex_y, apex_z = 0.0, s3.z
    z = s2.z
    while z < neck.z - 0.06:
        for x in (-0.075, -0.05, 0.05, 0.075):
            loc, _n = props._project(bvh, x, z, -1)
            if loc is not None and loc.y < apex_y:
                apex_y, apex_z = loc.y, z
        z += 0.005
    # collar ring: from inside the neck pushed out to the skin/collar surface,
    # low at the back so it sits under the ponytail, not round it (r1)
    zc = neck.z + 0.004
    ring = []
    for deg in range(45, 316, 15):
        a = math.radians(deg)
        d = Vector((math.sin(a), -math.cos(a), 0))
        p = Vector((neck.x, neck.y + 0.012, zc + 0.012 * math.cos(a))) + d * 0.035
        q, _n = push_out(bvh, p, 0.004)
        ring.append(q)
    # clip under the bust; the card hangs from it and leans out just enough to
    # clear the stomach and belt, so its lower edge rests on them (r1: it cut
    # into the belt)
    zclip = apex_z - ctx["spec"].get("clip_below_apex", 0.05)
    loc, _n = props._project(bvh, 0.0, zclip, -1)
    yclip = min(loc.y if loc else apex_y, apex_y + 0.03) - 0.006
    clip = Vector((0.0, yclip, zclip))
    card_top = Vector((0.0, yclip + 0.001, zclip - 0.012))
    lean = 0.0
    for k in range(1, 11):
        dz = CARD_H * k / 10
        for x in (-CARD_W / 2, 0.0, CARD_W / 2):
            loc, _n = props._project(bvh, x, card_top.z - dz, -1)
            if loc is not None:
                need = (card_top.y - (loc.y - 0.004)) / dz  # >0: must lean out (-Y)
                lean = max(lean, need)
    ybot = card_top.y - lean * CARD_H
    zbot = card_top.z - CARD_H
    down = (Vector((0.0, ybot, zbot)) - card_top).normalized()
    fwd = Vector((1, 0, 0)).cross(down).normalized()  # card face normal, toward -Y
    if fwd.y > 0:
        fwd = -fwd
    basis = Matrix((Vector((1, 0, 0)), -fwd, -down)).transposed().to_4x4()
    img = card_image(ctx["work"], ctx["spec"].get("concept", "v1.png"))
    card = card_mesh(Matrix.Translation(card_top) @ basis, img)
    # clip + short plastic tab from the ribbon to the card slot
    metal = props.mat("id_clip_metal", "#b8bbc0", rough=0.3, metal=0.85)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(clip + Vector((0, 0, -0.004)))
                          @ Matrix.Diagonal((0.012, 0.004, 0.018, 1)))
    clip_obj = props.mesh_obj(bm, "id_clip", metal)
    # legs: taut from the ring ends to the clip, pushed over the bust
    navy = props.mat("lanyard_black", "#17181c", rough=0.8)
    left_end, right_end = ring[0], ring[-1]
    legs = []
    for end in (left_end, right_end):
        mid = end.lerp(clip, 0.5)
        mid.y = min(mid.y, apex_y - 0.004)
        legs.append([end, mid, clip + Vector((0, 0, 0.006))])
    ctrl = list(reversed(legs[0][1:])) + ring + legs[1][1:]
    pts, nrms = drape(bvh, ctrl, 64, off)
    lan = ribbon(pts, nrms, 0.016, 0.0016, "lanyard", navy)
    props.skin_like_body(lan, arm, props.body_kd(body, props.TORSO))
    kd = props.body_kd(body, ("spine_01", "spine_02", "spine_03"))
    for o in (card, clip_obj):
        o["keep_res"] = True
        props.skin_like_body(o, arm, kd)
    print("PROP lanyard apex", round(apex_y, 3), round(apex_z, 3), "clip", tuple(round(c, 3) for c in clip),
          "card bottom y", round(ybot, 3), "ring", len(ring), "head", round(head.z, 3))


# --------------------------------------------------------------------------- tote

def _tote_bm(wt, wb, h, dt, db, pillow):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=4, use_grid_fill=True)
    for v in bm.verts:
        x, y, z = v.co.x * 2, v.co.y * 2, v.co.z * 2
        u = (z + 1) / 2
        w = wb + (wt - wb) * u
        d = db + (dt - db) * u
        bulge = pillow * max(0.0, 1 - x * x) * max(0.0, 1 - z * z) if abs(y) > 0.99 else 0.0
        # the top edge dips a little in the middle like soft leather
        dip = -0.012 * (1 - x * x) if z > 0.99 else 0.0
        v.co = Vector((x * w / 2, y * d / 2 + math.copysign(bulge, y), z * h / 2 + dip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def corporate_tote(ctx):
    arm, body = ctx["arm"], ctx["body"]
    bvh = props.body_bvh(body)
    s = ctx["height"] / 1.75
    pel = props.bone_head(arm, "pelvis")
    sh = props.bone_head(arm, "upperarm_r")
    neck = props.bone_head(arm, "neck_01")
    up = Vector((0, 0, 1))
    theta = math.radians(ctx["spec"].get("tote_yaw_deg", 55))
    n = Vector((-math.sin(theta), math.cos(theta), 0))  # outward: back (+Y) toward the right (-X)
    t = Vector((math.cos(theta), math.sin(theta), 0))
    wt, wb, h, dt, db = 0.36 * s, 0.30 * s, 0.29 * s, 0.07, 0.11
    top_z = pel.z + ctx["spec"].get("tote_top", 0.07) * s
    ctr = Vector((pel.x, pel.y, top_z - h / 2)) + n * 0.45
    basis = Matrix((t, n, up)).transposed().to_4x4()
    bm = _tote_bm(wt, wb, h, dt, db, 0.01)
    rest = [v.co.copy() for v in bm.verts]
    # slide the bag in along -n until it touches the hip/buttock (no gap, no cut-in)
    for _ in range(120):
        place = Matrix.Translation(ctr) @ basis
        close = False
        for co in rest:
            p = place @ co
            loc, nrm, _i, dist = bvh.find_nearest(p)
            if loc is not None and ((p - loc).dot(nrm) < 0 or dist < 0.004):
                close = True
                break
        if close:
            break
        ctr = ctr - n * 0.004
    ctr += n * 0.002
    place = Matrix.Translation(ctr) @ basis
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if props._hard(e)], offset=0.01, segments=2,
                    affect="EDGES", clamp_overlap=True, profile=0.5)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    leather = props.mat("tote_leather", "#8a4f2b", rough=0.5)
    bag = props.mesh_obj(bm, "tote_bag", leather, sharp_deg=70)
    # darker edge binding round the opening
    trim = props.mat("tote_trim", "#4a2716", rough=0.45)
    rim = []
    for k in range(24):
        a = 2 * math.pi * k / 24
        x, y = math.cos(a), math.sin(a)
        xx = max(-1.0, min(1.0, x * 1.25))
        rim.append(place @ Vector((xx * wt / 2 * 0.99, y * (dt / 2 + 0.003), h / 2 - 0.012 * (1 - xx * xx) - 0.002)))
    rim_n = [n] * len(rim)
    bind = props._strip(rim, rim_n, 0.012, 0.006, "tote_rim", trim, closed=True)
    gold = props.mat("tote_hw", "#c9a24e", rough=0.3, metal=0.9)
    # one handle loop over the right shoulder (r1 critic: the doubled handles
    # floated in front of the arm); both legs drop behind the shoulder to the bag
    x_top = sh.x * 0.72 + neck.x * 0.28
    top, top_n = props.hit(bvh, (x_top, sh.y, neck.z + 0.4), (0, 0, -1), 1.0)
    handles, hw = [], []
    for face, dx in ((1, 0.0),):
        ends = []
        for side in (-1, 1):
            ends.append(place @ Vector((side * 0.06 * s, face * (dt / 2 + 0.004), h / 2 - 0.02)))
        crest = top + top_n * 0.004 + Vector((dx, 0, 0))
        front = crest + Vector((0, -0.03, -0.015))
        back = crest + Vector((0, 0.05, -0.05))
        a, b = ends
        if a.y > b.y:
            a, b = b, a
        ctrl = [a, a.lerp(back, 0.5), crest + Vector((0, 0.012, 0.0)), back, b.lerp(back, 0.5), b]
        pts, _nrms = drape(bvh, ctrl, 40, 0.0035)
        # flat side toward the shoulder line all the way (body normals in free
        # air twisted the handles into ribbons, r1)
        axis_a, axis_b = neck, sh
        ax = (axis_b - axis_a).normalized()
        nrms = []
        for p in pts:
            c = axis_a + ax * (p - axis_a).dot(ax)
            r = p - c
            r.x = 0.0
            radial = r.normalized() if r.length > 1e-4 else Vector((0, 0, 1))
            # hanging legs: flat side toward the body/bag, radial only over the shoulder
            w = min(1.0, max(0.0, (p.z - (crest.z - 0.16)) / 0.1))
            nrms.append((n * (1 - w) + radial * w).normalized())
        handles.append(ribbon(pts, nrms, 0.026 * s, 0.006, f"tote_handle_{len(handles)}", trim))
        for e in (a, b):
            bmh = bmesh.new()
            bmesh.ops.create_cube(bmh, size=1.0, matrix=Matrix.Translation(e) @ basis
                                  @ Matrix.Diagonal((0.026, 0.006, 0.02, 1)))
            hw.append(props.mesh_obj(bmh, "tote_tab", gold))
    kd = props.body_kd(body, props.TORSO)
    for hd in handles:
        props.skin_like_body(hd, arm, kd)
    for o in [bag, bind] + hw:
        props.rigid(o, arm, {"pelvis": 0.65, "spine_01": 0.35})
    print("PROP tote ctr", tuple(round(c, 3) for c in ctr), "crest", tuple(round(c, 3) for c in top))
