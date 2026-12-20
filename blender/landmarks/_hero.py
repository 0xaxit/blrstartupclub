"""Hero-building kit: aerial-readable brand signage, rooftop dressing and crisp materials.

Shared by the 11 landmark modules (6 offices + 5 hotspots) so each reads instantly from the
Map-mode camera, like the hero buildings in the Clash-of-Clans style reference.

Map camera (components/indiranagar/scene-view.ts): OVERVIEW_AZIMUTH 0 puts the camera due
south of its target looking north (map north = screen up); OVERVIEW_POLAR 0.64 rad from the
vertical, i.e. ~53 deg elevation; FOV 22. Landmarks are placed rotated (avenue offices face
east or west), so the module cannot know which local side faces the camera. `to_camera(kit)`
reads the placement from kit's transform stack and returns that side in local metres; in
kit/preview.py (identity placement) it is local -y.

All helpers author in the current local frame through kit (transform + layer stacks apply).
Signage only uses official logo PNGs under blender/signs/<brand>/ (see _hero_logos.py), mounted
through kit.image_material, so material names start with "img_" and the web viewer keeps them
flat and bright (toon-materials.ts FLAT_NAME).
"""

import math

import bpy
from mathutils import Matrix, Vector

from kit import parts

# Keep in sync with scene-view.ts (OVERVIEW_AZIMUTH / OVERVIEW_POLAR).
MAP_AZIMUTH = math.radians(-30.0)  # camera SSW (bearing 210), map-view-math BASE_AZIMUTH
MAP_POLAR = 0.64


# --------------------------------------------------------- camera frame ---
def to_camera(kit):
    """Local horizontal unit vector from the building towards the Map camera."""
    world = Vector((math.sin(MAP_AZIMUTH), -math.cos(MAP_AZIMUTH), 0.0))
    local = kit.xf().to_3x3().inverted() @ world
    local.z = 0.0
    return local.normalized() if local.length > 1e-6 else Vector((0.0, -1.0, 0.0))


def snap(v):
    """Nearest local axis (unit) to a horizontal vector."""
    if abs(v.x) >= abs(v.y):
        return Vector((math.copysign(1.0, v.x), 0.0, 0.0))
    return Vector((0.0, math.copysign(1.0, v.y), 0.0))


def screen_up(kit):
    """Local axis that points up the screen in the Map view (away from the camera), snapped."""
    return -snap(to_camera(kit))


def camera_side(kit):
    """Name of the local face the camera sees best: '-y' (street front), '+x', '+y' or '-x'."""
    c = snap(to_camera(kit))
    return {(0, -1): "-y", (1, 0): "+x", (0, 1): "+y", (-1, 0): "-x"}[(round(c.x), round(c.y))]


def face(x0, y0, x1, y1, side):
    """(a, b, normal) of a box face: a -> b runs left to right as seen from outside."""
    return {
        "-y": ((x0, y0), (x1, y0), Vector((0, -1, 0))),
        "+x": ((x1, y0), (x1, y1), Vector((1, 0, 0))),
        "+y": ((x1, y1), (x0, y1), Vector((0, 1, 0))),
        "-x": ((x0, y1), (x0, y0), Vector((-1, 0, 0))),
    }[side]


def camera_face(kit, x0, y0, x1, y1):
    """The camera-facing face of the local box footprint (x0, y0)-(x1, y1)."""
    return face(x0, y0, x1, y1, camera_side(kit))


# ------------------------------------------------------------ materials ---
def materials(kit):
    """Crisp hero materials (idempotent). glTF-clean: base colour + roughness/metal, no emission maps."""
    kit.flat("hero_glass", "#3F5A6B", rough=0.04, metal=0.35, coat=1.0)
    kit.flat("hero_glass_blue", "#2C4E6E", rough=0.04, metal=0.4, coat=1.0)
    kit.flat("hero_glass_dark", "#1B242B", rough=0.05, metal=0.3, coat=1.0)
    kit.flat("hero_mullion", "#B7BCC0", rough=0.3, metal=0.9)
    kit.flat("hero_mullion_dark", "#2A2E32", rough=0.35, metal=0.8)
    kit.textured("hero_concrete", "brushed_concrete", 3.0, tint="#D6D3CD", normal_strength=0.6)
    kit.textured("hero_concrete_dark", "brushed_concrete", 3.0, tint="#8E8C88", normal_strength=0.6)
    kit.textured("hero_brick", "red_bricks_04", 1.6, tint="#E2B6A0", normal_strength=0.8)
    kit.textured("hero_roof", "concrete_floor_worn_001", 4.0, tint="#E4E1DA", normal_strength=0.5, bevel=False)
    kit.flat("hero_roof_white", "#ECEBE6", rough=0.75)
    kit.flat("hero_steel", "#3A3E42", rough=0.45, metal=0.85)
    kit.flat("hero_grating", "#55595D", rough=0.6, metal=0.7)
    kit.flat("hero_coping", "#F1EFEA", rough=0.5, bevel=True)
    kit.flat("hero_leaf", "#4F7F35", rough=0.85)
    kit.flat("hero_leaf_light", "#76A548", rough=0.85)
    kit.flat("hero_soil", "#3E2C20", rough=0.95)
    kit.flat("hero_umbrella_white", "#F2EFE8", rough=0.8)
    kit.flat("hero_teak", "#8A5A34", rough=0.6)
    kit.flat("hero_paint_white", "#F4F3EF", rough=0.6)
    kit.flat("hero_paint_black", "#16181A", rough=0.5)


def paint(kit, name, hex_str, rough=0.6):
    """A flat brand-colour paint for roof panels / sign backs (prefixed hero_paint_)."""
    full = f"hero_paint_{name}"
    kit.flat(full, hex_str, rough=rough)
    return full


# -------------------------------------------------------------- logos ---
def aspect(image):
    img = bpy.data.images.load(str(image), check_existing=True)
    w, h = img.size
    return w / max(h, 1)


def _quad(kit, image, corners, emission=0.0, rough=0.5):
    """Textured quad from 4 local corners (bl, br, tr, tl)."""
    mat = kit.image_material(image, rough=rough, coat=0.0, emission=emission)
    return kit.mesh_object(f"hero_{image.stem}", corners, [(0, 1, 2, 3)], mat,
                           uvs=[[(0, 0), (1, 0), (1, 1), (0, 1)]])


def fit(image, max_w, max_h):
    a = aspect(image)
    w = min(max_w, max_h * a)
    return w, w / a


def roof_logo(kit, image, cx, cy, max_w, max_d, z, panel=None, pad=0.6, up=None, panel_h=0.06):
    """Logo painted flat on a roof, upright on screen in the Map view (top towards screen-up).

    max_w / max_d bound it along local x / y. `panel` = material of a painted backing slab
    (pad metres larger all round). Returns (w, h) of the logo.
    """
    u = snap(up) if up is not None else screen_up(kit)
    r = Vector((u.y, -u.x, 0.0))  # screen-right
    along_r = max_w if abs(r.x) > 0.5 else max_d
    along_u = max_d if abs(u.y) > 0.5 else max_w
    w, h = fit(image, along_r - 2 * pad if panel else along_r, along_u - 2 * pad if panel else along_u)
    c = Vector((cx, cy, z))
    top = z
    if panel:
        pw, ph = w + 2 * pad, h + 2 * pad
        ex = pw if abs(r.x) > 0.5 else ph
        ey = ph if abs(r.x) > 0.5 else pw
        kit.box(panel, cx - ex / 2, cy - ey / 2, z, cx + ex / 2, cy + ey / 2, z + panel_h)
        top = z + panel_h
    c.z = top + 0.015
    hr, hu = r * (w / 2), u * (h / 2)
    _quad(kit, image, [c - hr - hu, c + hr - hu, c + hr + hu, c - hr + hu])
    return w, h


def facade_logo(kit, image, a, b, normal, z0, max_w, max_h, along=0.5, offset=0.05, panel=None,
                pad=0.35, panel_depth=0.2, emission=0.0):
    """Upright logo on a wall a->b (left->right from outside) with its bottom at z0.

    Centred at fraction `along` of the wall, fitted into max_w x max_h. Optional `panel`
    material: a sign box behind the logo standing proud of the wall. Returns (w, h).
    """
    a, b = Vector((*a, 0.0)), Vector((*b, 0.0))
    t = (b - a).normalized()
    n = Vector(normal).normalized()
    w, h = fit(image, max_w, max_h)
    centre = a + (b - a) * along
    proud = offset
    if panel:
        pw, ph = w + 2 * pad, h + 2 * pad
        mid = centre + n * (panel_depth / 2) + Vector((0, 0, z0 - pad + ph / 2))
        rot = t.to_track_quat("X", "Z").to_matrix().to_4x4()
        kit.obox(panel, Matrix.Translation(mid) @ rot, pw, panel_depth, ph)
        proud = panel_depth + 0.02
    pa = centre - t * (w / 2) + n * proud + Vector((0, 0, z0))
    pb = centre + t * (w / 2) + n * proud + Vector((0, 0, z0))
    kit.decal(image, tuple(pa), tuple(pb), h, emission=emission, rough=0.45)
    return w, h


def camera_facade_logo(kit, image, x0, y0, x1, y1, z0, max_w, max_h, **kw):
    """facade_logo on whichever face of the box footprint the Map camera sees."""
    a, b, n = camera_face(kit, x0, y0, x1, y1)
    return facade_logo(kit, image, a, b, n, z0, max_w, max_h, **kw)


def roof_sign(kit, image, cx, cy, z, width, height=None, facing=None, panel="hero_paint_white",
              frame="hero_steel", legs=1.4, tilt_deg=10.0, pad=0.3, emission=0.0, lights=True):
    """Rooftop sign frame: a logo board on a braced steel frame, leaning back `tilt_deg` so it
    faces the elevated Map camera. Board width `width` (height from the logo aspect unless
    given). `facing` = local horizontal direction (default: towards the Map camera, snapped).
    Returns the board (w, h).
    """
    f = snap(facing) if facing is not None else snap(to_camera(kit))
    rot_deg = math.degrees(math.atan2(f.x, -f.y))  # local -y -> f
    a = aspect(image)
    lw = width - 2 * pad
    lh = (height - 2 * pad) if height else lw / a
    lw = min(lw, lh * a)
    bw, bh = lw + 2 * pad, lh + 2 * pad
    tilt = math.radians(tilt_deg)
    with kit.at(cx, cy, rot_deg, z=z):
        # board: bottom edge at (y=0, z=legs), leaning back towards +y
        up = Vector((0, math.sin(tilt), math.cos(tilt)))
        base = Vector((0, 0, legs))
        centre = base + up * (bh / 2)
        n = Vector((0, -math.cos(tilt), math.sin(tilt)))  # board front normal
        lean = Matrix.Rotation(-tilt, 4, "X")
        if panel:
            kit.obox(panel, Matrix.Translation(centre - n * 0.06) @ lean, bw, 0.12, bh)
        kit.obox(frame, Matrix.Translation(centre - n * 0.17) @ lean, bw - 0.1, 0.1, bh - 0.1)
        front = centre + n * 0.015
        right = Vector((lw / 2, 0, 0))
        hu = up * (lh / 2)
        _quad(kit, image, [front - right - hu, front + right - hu, front + right + hu, front - right + hu],
              emission=emission)
        # legs + rakers: posts under the board's bottom and top edges, diagonal braces
        top_y = up.y * bh + 0.15
        n_posts = max(2, int(bw / 3.0) + 1)
        for i in range(n_posts):
            x = -bw / 2 + 0.25 + (bw - 0.5) * i / (n_posts - 1)
            kit.box(frame, x - 0.07, 0.05, 0, x + 0.07, 0.19, legs + 0.1)
            kit.box(frame, x - 0.07, top_y, 0, x + 0.07, top_y + 0.14, legs + up.z * bh - 0.1)
            kit.segment(frame, (x, 0.12, 0.1), (x, top_y + 0.07, legs + up.z * bh * 0.7), 0.08, 0.08)
        kit.segment(frame, (-bw / 2, top_y + 0.07, legs * 0.5), (bw / 2, top_y + 0.07, legs * 0.5), 0.08, 0.08)
        # catwalk with toe-rail at the board's foot
        kit.box("hero_grating", -bw / 2, -0.75, legs - 0.12, bw / 2, 0.05, legs - 0.04)
        if lights:
            for i in range(max(2, int(bw / 2.5))):
                x = -bw / 2 + 0.6 + (bw - 1.2) * i / max(1, int(bw / 2.5) - 1)
                kit.segment(frame, (x, -0.1, legs - 0.05), (x, -0.7, legs + 0.25), 0.04, 0.04)
                kit.box("hero_paint_black", x - 0.12, -0.82, legs + 0.18, x + 0.12, -0.6, legs + 0.32)
    return bw, bh


def wrap_band(kit, x0, y0, x1, y1, z0, z1, mat, proud=0.15):
    """A coloured parapet/fascia band wrapping a box footprint (brand-colour crown)."""
    kit.box(mat, x0 - proud, y0 - proud, z0, x1 + proud, y0 + 0.25, z1)
    kit.box(mat, x0 - proud, y1 - 0.25, z0, x1 + proud, y1 + proud, z1)
    kit.box(mat, x0 - proud, y0, z0, x0 + 0.25, y1, z1)
    kit.box(mat, x1 - 0.25, y0, z0, x1 + proud, y1, z1)


# ------------------------------------------------------- rooftop dressing ---
def parapet(kit, x0, y0, x1, y1, z, h=1.0, t=0.25, mat="hero_concrete", coping="hero_coping"):
    """Parapet wall with a white coping round a roof rectangle (outer edge on the rectangle)."""
    for bx0, by0, bx1, by1 in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0 + t, x0 + t, y1 - t),
                               (x1 - t, y0 + t, x1, y1 - t)):
        kit.box(mat, bx0, by0, z, bx1, by1, z + h)
        kit.box(coping, bx0 - 0.04, by0 - 0.04, z + h, bx1 + 0.04, by1 + 0.04, z + h + 0.08)


def roof_deck(kit, x0, y0, x1, y1, z, mat="hero_roof", t=0.12):
    """Roof membrane slab (top at z + t). Returns the top z."""
    kit.box(mat, x0, y0, z, x1, y1, z + t)
    return z + t


def ac_bank(kit, x0, y0, cols, rows, z, size=0.95, gap=0.35, plinth=True):
    """Grid of rooftop AC condensers on a concrete plinth from local min corner (x0, y0)."""
    step = size + gap
    if plinth:
        kit.box("hero_concrete", x0 - 0.2, y0 - 0.2, z, x0 + cols * step - gap + 0.2, y0 + rows * step - gap + 0.2, z + 0.15)
        z += 0.15
    for i in range(cols):
        for j in range(rows):
            parts.ac_unit(x0 + i * step, y0 + j * step, z, size=size, seed=i * 3 + j)


def water_tanks(kit, positions, z, r=0.7, h=1.2, kind="sintex"):
    """Water tanks on a raised steel stand (Bengaluru roof signature)."""
    for x, y in positions:
        kit.box("hero_steel", x - r - 0.1, y - r - 0.1, z, x + r + 0.1, y + r + 0.1, z + 0.08)
        for dx in (-r, r):
            for dy in (-r, r):
                kit.box("hero_steel", x + dx * 0.9 - 0.05, y + dy * 0.9 - 0.05, z, x + dx * 0.9 + 0.05, y + dy * 0.9 + 0.05, z + 0.6)
        kit.box("hero_steel", x - r - 0.1, y - r - 0.1, z + 0.6, x + r + 0.1, y + r + 0.1, z + 0.7)
        if kind == "sintex":
            parts.sintex(x, y, z + 0.7, r=r, h=h)
        else:
            parts.grey_tank(x, y, z + 0.7, r=r, h=h)


def solar_rows(kit, x0, y0, x1, y1, z, panel_w=1.7, panel_d=1.0, tilt_deg=13.0, gap=0.9):
    """Rows of solar panels tilted towards the sun side (world south = Map camera side)."""
    f = snap(to_camera(kit))
    rot = math.degrees(math.atan2(f.x, -f.y))
    along_x = abs(f.y) > 0.5  # rows run perpendicular to the facing
    span_w = (x1 - x0) if along_x else (y1 - y0)
    span_d = (y1 - y0) if along_x else (x1 - x0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    n_cols = max(1, int(span_w // (panel_w + 0.05)))
    n_rows = max(1, int((span_d + gap) // (panel_d + gap)))
    tilt = math.radians(tilt_deg)
    with kit.at(cx, cy, rot, z=z):
        for j in range(n_rows):
            yy = -span_d / 2 + panel_d / 2 + j * (panel_d + gap)
            for i in range(n_cols):
                xx = -span_w / 2 + panel_w / 2 + i * (panel_w + 0.05)
                m = Matrix.Translation((xx, yy, 0.45)) @ Matrix.Rotation(tilt, 4, "X")
                kit.obox("solar", m, panel_w, panel_d, 0.04)
                kit.obox("aluminium", m @ Matrix.Translation((0, 0, -0.03)), panel_w + 0.04, panel_d + 0.04, 0.03)
            kit.box("aluminium", -span_w / 2, yy - 0.03, 0, span_w / 2, yy + 0.03, 0.35)


def planter_box(kit, x0, y0, x1, y1, z, h=0.6, mat="hero_concrete", seed=0, density=1.0, tall=False):
    """Raised roof-garden planter with low-poly shrub mounds (leaf material, web-light)."""
    import random

    rng = random.Random(seed)
    kit.box(mat, x0, y0, z, x1, y1, z + h)
    kit.box("hero_soil", x0 + 0.1, y0 + 0.1, z + h - 0.02, x1 - 0.1, y1 - 0.1, z + h + 0.02)
    w, d = x1 - x0, y1 - y0
    n = max(1, int(w * d * 0.9 * density))
    for _ in range(n):
        x = rng.uniform(x0 + 0.35, x1 - 0.35)
        y = rng.uniform(y0 + 0.35, y1 - 0.35)
        r = rng.uniform(0.35, 0.6) * (1.5 if tall else 1.0)
        mat_leaf = "hero_leaf" if rng.random() < 0.6 else "hero_leaf_light"
        kit.sphere(mat_leaf, x, y, z + h + r * 0.55, r, segs=8, rings=5, scale=(1, 1, 0.8 if not tall else 1.4))


def umbrella(kit, x, y, z, r=1.4, mat="hero_umbrella_white", table=True):
    """Terrace parasol with a round table (8-sided, web-light)."""
    kit.cyl("hero_steel", x, y, z, 0.04, 2.3, segs=6)
    kit.cone(mat, Matrix.Translation((x, y, z + 2.35)), r, 0.05, 0.45, segs=8)
    if table:
        kit.cyl("hero_teak", x, y, z + 0.72, 0.5, 0.05, segs=10)
        kit.cyl("hero_steel", x, y, z, 0.05, 0.72, segs=6)


def stair_hut(kit, x0, y0, x1, y1, z, h=2.8, mat="hero_concrete", door_side="-y"):
    """Stair/lift headroom ('mumty') with a door on one face and a slab hood."""
    kit.box(mat, x0, y0, z, x1, y1, z + h)
    kit.box("hero_coping", x0 - 0.15, y0 - 0.15, z + h, x1 + 0.15, y1 + 0.15, z + h + 0.15)
    a, b, n = face(x0, y0, x1, y1, door_side)
    mid = (Vector((*a, 0)) + Vector((*b, 0))) / 2
    t = (Vector((*b, 0)) - Vector((*a, 0))).normalized()
    rot = t.to_track_quat("X", "Z").to_matrix().to_4x4()
    kit.obox("hero_mullion_dark", Matrix.Translation(mid + n * 0.03 + Vector((0, 0, z + 1.05))) @ rot, 0.95, 0.06, 2.1)


def skylight(kit, x0, y0, x1, y1, z, h=0.5):
    """Glazed roof light: low upstand with a glass top (reads as crisp glass from the air)."""
    kit.box("hero_concrete", x0, y0, z, x1, y1, z + h)
    kit.box("hero_glass", x0 + 0.1, y0 + 0.1, z + h, x1 - 0.1, y1 - 0.1, z + h + 0.06)
    n = max(1, int((x1 - x0) / 1.2))
    for i in range(1, n):
        x = x0 + (x1 - x0) * i / n
        kit.box("hero_mullion", x - 0.03, y0 + 0.1, z + h, x + 0.03, y1 - 0.1, z + h + 0.09)


def curtain_wall(kit, a, b, z0, z1, mat="hero_glass", mullion="hero_mullion", bay=1.5, floor=3.6, proud=0.05):
    """Glazed wall a->b (left->right from outside) with mullions and floor transoms."""
    a, b = Vector((*a, 0.0)), Vector((*b, 0.0))
    t = b - a
    length = t.length
    t.normalize()
    n = Vector((t.y, -t.x, 0.0))
    rot = t.to_track_quat("X", "Z").to_matrix().to_4x4()
    mid = (a + b) / 2
    kit.obox(mat, Matrix.Translation(mid + Vector((0, 0, (z0 + z1) / 2))) @ rot, length, 0.06, z1 - z0)
    nb = max(1, round(length / bay))
    for i in range(nb + 1):
        p = a + t * (length * i / nb) + n * proud
        kit.obox(mullion, Matrix.Translation(p + Vector((0, 0, (z0 + z1) / 2))) @ rot, 0.08, 0.12, z1 - z0)
    z = z0
    while z <= z1 + 1e-3:
        kit.obox(mullion, Matrix.Translation(mid + n * proud + Vector((0, 0, z))) @ rot, length, 0.14, 0.12)
        z += floor
