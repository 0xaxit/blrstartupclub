"""Postman — beige G+3 office block with wraparound balconies and grey concrete cores.

Local frame: plot centre at origin, street front towards −y. Deep balconies with
thick beige parapets wrap every floor; exposed board-marked concrete cores cut
through each face; ground-floor shops (orange awnings on the front). The roof
carries the official Postman sign — the orange disc with the white astronaut
mark and stand-off "POSTMAN" letters on posts — extruded from the official SVGs
by signs/postman/prep_sign.py into signs/postman/postman_sign.blend.
"""

import bpy
from mathutils import Matrix

from kit import parts
from landmarks import _hero

FOOTPRINT = (18.0, 17.0)

OX, OY = 7.0, 6.5  # half extents of the balcony (outer) line
BAL = 1.6  # balcony depth
PLINTH = 0.45
LEVELS = (PLINTH, 3.85, 7.15, 10.45)  # finished floor levels, G..3
ROOF = 13.75
PARAPET = 1.05
SLAB = 0.32
WALL = 0.22
CORE_PROUD = 0.08
SIGN_BLEND = "postman_sign.blend"

# (rotation, half width along face, half depth to face, core span in face-local x, awnings)
FACES = (
    (0, OX, OY, (-1.8, 2.8), True),
    (90, OY, OX, (-1.0, 1.4), False),
    (180, OX, OY, (-2.2, 0.6), False),
    (270, OY, OX, (-2.0, 0.4), False),
)

_SIGN = {}


def materials(kit):
    kit.textured("postman_beige", "painted_plaster_wall", 4.0, tint="#F4F2ED", normal_strength=0.3)
    kit.textured("postman_board", "brushed_concrete", 2.0, tint="#E6E7E6", normal_strength=0.9)
    kit.textured("postman_board_b", "brushed_concrete", 1.7, tint="#D3D5D4", normal_strength=1.0)
    kit.textured("postman_plinth", "concrete_floor_worn_001", 3.0, tint="#B9B6AE", normal_strength=0.7)
    kit.flat("postman_joint", "#55544F", rough=0.9)
    kit.flat("postman_frame", "#2A2C2F", rough=0.4, metal=0.4, bevel=True)
    kit.flat("postman_awning", "#E2531C", rough=0.7)
    kit.flat("postman_orange", "#F4581E", rough=0.3, coat=0.4)
    kit.flat("postman_white", "#FFFFFF", rough=0.35, coat=0.35)
    kit.flat("postman_door", "#3B3F44", rough=0.5, metal=0.5)


def build(kit):
    materials(kit)
    box = kit.box
    # plinth, deeper at the street front
    box("postman_plinth", -OX - 1.3, -OY - 1.9, 0.0, OX + 1.3, OY + 1.0, PLINTH)
    box("postman_plinth", -OX - 1.45, -OY - 2.05, 0.0, OX + 1.45, OY + 1.15, 0.12)
    # ground-floor mass behind the shopfronts
    box("postman_beige", -OX + 0.6, -OY + 0.6, PLINTH, OX - 0.6, OY - 0.6, LEVELS[1] - SLAB)
    # recessed upper walls behind the balconies
    box("postman_beige", -OX + BAL, -OY + BAL, LEVELS[1], OX - BAL, OY - BAL, ROOF)
    # floor slabs (balcony floors) and the roof slab
    for z in (*LEVELS[1:], ROOF):
        box("postman_beige", -OX, -OY, z - SLAB, OX, OY, z)
    # corner piers
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, y0 = sx * OX, sy * OY
            box("postman_beige", min(x0, x0 - sx * 0.42), min(y0, y0 - sy * 0.42), PLINTH,
                max(x0, x0 - sx * 0.42), max(y0, y0 - sy * 0.42), ROOF)
    for rot, hw, hd, core, awnings in FACES:
        with kit.at(rot_deg=rot):
            _face(kit, hw, hd, core, awnings)
    _roof(kit)
    _sign(kit)
    _hero_pass(kit)


# ------------------------------------------------------------ facades ---
def _face(kit, hw, hd, core, awnings):
    box = kit.box
    y_out = -hd
    y_in = -hd + BAL
    ca, cb = core
    # parapet bands: slab edge + solid wall + coping, every balcony level and the roof
    for z in (*LEVELS[1:], ROOF):
        top = z + PARAPET + (0.08 if z == ROOF else 0.0)
        box("postman_beige", -hw, y_out, z, hw, y_out + WALL, top)
        box("postman_beige", -hw - 0.04, y_out - 0.04, top, hw + 0.04, y_out + WALL + 0.02, top + 0.08)
        box("postman_beige", -hw - 0.03, y_out - 0.03, z - SLAB - 0.1, hw + 0.03, y_out + 0.2, z - SLAB + 0.02)
    # exposed concrete core: solid tower from the plinth to the roof parapet
    core_top = ROOF + PARAPET + 0.25
    box("postman_board", ca, y_out - CORE_PROUD, PLINTH, cb, y_in + 0.3, core_top)
    _board_joints(kit, ca, cb, y_out - CORE_PROUD, core_top)
    # ground-floor door in the core
    mid = (ca + cb) / 2
    _window(kit, mid - 0.75, mid + 0.75, y_out - CORE_PROUD, PLINTH, PLINTH + 2.4, mullions=1, transom=2.0,
            door=True)
    spans = [(-hw + 0.42, ca), (cb, hw - 0.42)]
    for a, b in spans:
        _shops(kit, a, b, y_out, awnings)
        for z in LEVELS[1:]:
            _upper_windows(kit, a + 0.25, b - 0.25, y_in, z)


def _board_joints(kit, x0, x1, y, top):
    """Board-marked concrete: panel skins in two tones with shadow-gap joints and tie holes."""
    width = x1 - x0
    n = 2 if width > 3.0 else 1
    gap = 0.035
    row = 0
    z = PLINTH
    while z < top - 0.2:
        z1 = min(z + 1.65, top)
        for i in range(n):
            a = x0 + width * i / n
            b = x0 + width * (i + 1) / n
            mat = "postman_board_b" if (row + i) % 2 else "postman_board"
            kit.box(mat, a + gap / 2, y - 0.015, z + gap / 2, b - gap / 2, y + 0.01, z1 - gap / 2)
            if z1 - z > 1.0:
                for k in range(3):
                    x = a + (b - a) * (k + 0.5) / 3
                    kit.cyl("postman_joint", x, y - 0.012, (z + z1) / 2 + 0.35, 0.03, 0.01, segs=6, axis="Y")
        z = z1
        row += 1


def _window(kit, x0, x1, y, z0, z1, mullions=1, transom=None, door=False):
    """Dark-framed opening on a wall plane at y (facing −y)."""
    box = kit.box
    f = 0.07
    box("postman_frame", x0, y - 0.06, z0, x1, y + 0.02, z0 + f)
    box("postman_frame", x0, y - 0.06, z1 - f, x1, y + 0.02, z1)
    box("postman_frame", x0, y - 0.06, z0, x0 + f, y + 0.02, z1)
    box("postman_frame", x1 - f, y - 0.06, z0, x1, y + 0.02, z1)
    box("glass" if not door else "postman_door", x0 + f, y - 0.025, z0 + f, x1 - f, y + 0.01, z1 - f)
    for i in range(1, mullions + 1):
        x = x0 + (x1 - x0) * i / (mullions + 1)
        box("postman_frame", x - 0.03, y - 0.05, z0, x + 0.03, y, z1)
    if transom:
        box("postman_frame", x0, y - 0.05, z0 + transom - 0.03, x1, y, z0 + transom + 0.03)
    # sill
    if not door:
        box("postman_beige", x0 - 0.06, y - 0.1, z0 - 0.06, x1 + 0.06, y + 0.02, z0)


def _shops(kit, a, b, y_out, awnings):
    box = kit.box
    y_shop = y_out + 0.45
    top = LEVELS[1] - SLAB - 0.1
    width = b - a
    n = max(1, round(width / 3.2))
    step = width / n
    for i in range(n):
        x0 = a + i * step
        x1 = x0 + step
        # piers between shops at the outer line
        box("postman_beige", x0, y_out + 0.02, PLINTH, x0 + 0.34, y_shop, top + 0.1)
        box("postman_beige", x1 - 0.34, y_out + 0.02, PLINTH, x1, y_shop, top + 0.1)
        box("postman_beige", x0, y_out + 0.1, top - 0.45, x1, y_shop, top + 0.1)
        _window(kit, x0 + 0.34, x1 - 0.34, y_shop, PLINTH + 0.15, top - 0.45,
                mullions=max(1, round((x1 - x0) / 1.3)), transom=2.0)
        if awnings and (i == 0 if a < 0 else i == n - 1):
            parts.awning(x0 + 0.25, x1 - 0.25, y_out + 0.05, top - 0.5, depth=1.1, drop=0.4, mat="postman_awning")


def _upper_windows(kit, a, b, y_in, z):
    """Balcony door + windows on the recessed wall of one floor."""
    width = b - a
    if width < 1.2:
        return
    n = max(1, round(width / 2.6))
    step = width / n
    for i in range(n):
        c = a + (i + 0.5) * step
        if i % 2 == 0 and step > 2.0:
            _window(kit, c - 0.55, c + 0.55, y_in, z + 0.02, z + 2.25, mullions=1, transom=1.8, door=False)
        else:
            _window(kit, c - 0.7, c + 0.7, y_in, z + 0.9, z + 2.2, mullions=1)


# --------------------------------------------------------------- roof ---
def _roof(kit):
    box = kit.box
    box("concrete", -OX + WALL, -OY + WALL, ROOF, OX - WALL, OY - WALL, ROOF + 0.04)
    # the roof is the brand: only a thin AC strip on the far (screen-up, -x) edge
    _hero.ac_bank(kit, -6.55, -3.0, 1, 5, ROOF + 0.04, size=0.8, gap=0.3)
    parts.dish(-6.2, 4.6, ROOF + 0.04, r=0.45, rot_deg=40)


# --------------------------------------------------------------- sign ---
def _sign_meshes(kit):
    """Official-SVG geometry from signs/postman/postman_sign.blend: name -> (verts, faces)."""
    if not _SIGN:
        path = kit.sign(SIGN_BLEND, "postman")
        with bpy.data.libraries.load(str(path)) as (src, dst):
            names = [n for n in src.meshes if n.startswith("postman_sign_")]
            dst.meshes = list(names)  # the loader replaces list items with datablocks
        for name, mesh in zip(names, dst.meshes):
            _SIGN[name] = ([tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons])
            bpy.data.meshes.remove(mesh)
    return _SIGN


def _emit(kit, meshes, name, mat):
    verts, faces = meshes[name]
    kit.mesh_object(name, verts, faces, mat)


def _sign(kit):
    meshes = _sign_meshes(kit)
    parapet_top = ROOF + PARAPET + 0.16
    sy = -OY + 0.95  # back plane of the letters
    disc_d = 3.0
    cap = 1.42
    disc_x = -OX + 0.35 + disc_d / 2
    centre_z = parapet_top + 0.3 + disc_d / 2
    # disc: orange body + white mark relief on both faces
    with kit.at(disc_x, sy - 0.2, z=centre_z, scale=disc_d):
        _emit(kit, meshes, "postman_sign_disc", "postman_orange")
        _emit(kit, meshes, "postman_sign_mark", "postman_white")
        _emit(kit, meshes, "postman_sign_detail", "postman_orange")
    back = sy - 0.2 + disc_d * 0.06
    for dx in (-0.55, 0.55):
        kit.box("steel", disc_x + dx - 0.05, back, ROOF, disc_x + dx + 0.05, back + 0.1, centre_z + 0.6)
    kit.box("steel", disc_x - 0.8, back, ROOF + 1.4, disc_x + 0.8, back + 0.1, ROOF + 1.5)
    # stand-off letters on thin posts
    letters = sorted(n for n in meshes if n.startswith("postman_sign_letter_"))
    word_x = disc_x + disc_d / 2 + 0.3
    letter_z = centre_z - cap / 2
    for name in letters:
        with kit.at(word_x, sy, z=letter_z, scale=cap):
            _emit(kit, meshes, name, "postman_orange")
        xs = [v[0] for v in meshes[name][0]]
        x0, x1 = word_x + min(xs) * cap, word_x + max(xs) * cap
        for f in (0.28, 0.72):
            x = x0 + (x1 - x0) * f
            kit.cyl("steel", x, sy + 0.04, ROOF, 0.028, letter_z - ROOF + 0.35, segs=8)
    x_end = word_x + max(v[0] for n in letters for v in meshes[n][0]) * cap
    kit.box("steel", word_x, sy + 0.01, letter_z - 0.35, x_end, sy + 0.07, letter_z - 0.29)
    kit.box("steel", word_x, sy + 0.01, ROOF + 0.5, x_end, sy + 0.07, ROOF + 0.56)


# ---------------------------------------------------------- hero (Map) ---
def _hero_pass(kit):
    """Aerial brand read: whole roof orange with a huge roundel, thick orange crown, big leaning sign."""
    _hero.materials(kit)
    side = _hero.camera_side(kit)
    orange = _hero.paint(kit, "postman_orange", "#F95A24", rough=0.32)
    kit.box(orange, -OX + WALL, -OY + WALL, ROOF + 0.04, OX - WALL, OY - WALL, ROOF + 0.09)
    _hero.roof_logo(kit, kit.sign("hero_icon.png", "postman"), -1.9, 0.7, 9.6, 9.6, ROOF + 0.09,
                    panel="hero_roof_white", pad=0.3)
    _hero.wrap_band(kit, -OX, -OY, OX, OY, ROOF - 1.3, ROOF + PARAPET + 0.5, orange, proud=0.22)
    for sx in (-1, 1):
        for sy in (-1, 1):
            kit.box(orange, sx * OX - 0.45 + (0.45 if sx > 0 else 0) - 0.1 * (sx < 0), sy * OY - 0.45 + (0.45 if sy > 0 else 0),
                    PLINTH, sx * OX + 0.75 * (sx > 0), sy * OY + 0.75 * (sy > 0), ROOF - 1.3)
    # one heavy board: white-knockout official logo on solid orange, leaning to the camera
    a, b, n = _hero.face(-OX, -OY, OX, OY, side)
    mid_x, mid_y = (a[0] + b[0]) / 2 - n.x * 1.1, (a[1] + b[1]) / 2 - n.y * 1.1
    _hero.roof_sign(kit, kit.sign("hero_logo_white.png", "postman"), mid_x, mid_y, ROOF + 0.09, 11.6,
                    facing=n, legs=0.4, tilt_deg=22.0, panel=orange)
