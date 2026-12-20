"""Devfolio "2586" — ochre slab with curved planted balconies (100 Feet Road).

Ported from the original standalone Devfolio build. Local frame: plot centre at origin,
balcony (south) face towards −y, narrow plaque face towards −x.
"""

import math


from kit import parts

from landmarks import _hero

from pathlib import Path

SIGNS = Path(__file__).resolve().parent.parent / "signs" / "devfolio"
FOOTPRINT = (15.5, 13.0)

# Original plot-space layout, recentred on the plot by build().
X0, X1 = 28.0, 41.0
Y0, Y1 = 30.0, 38.0
PIER = 2.4
ROOF_Z = 17.6
PARAPET_Z = 18.4
TIER_Z = (1.4, 5.5, 9.6, 13.7)
CENTRE = ((X0 + X1 + 0.3) / 2, (Y0 - 3.9 + Y1 + 0.3) / 2)


def balcony_depth(t):
    return 1.3 + 2.3 * math.sin(math.pi * t) ** 0.8


def balcony_curve(offset=0.0, samples=48):
    xa, xb = X0 + PIER, X1 + 0.3
    return [(xa + (xb - xa) * i / samples, Y0 - balcony_depth(i / samples) + offset) for i in range(samples + 1)]


def build(kit):
    with kit.at(-CENTRE[0], -CENTRE[1]):
        _build(kit)


def _build(kit):
    box = kit.box
    _hero.materials(kit)
    box("concrete", X0 - 0.3, Y0 - 3.9, 0.0, X1 + 0.6, Y1 + 0.3, 0.3)

    # solid ochre walls
    box("ochre_plaster", X0, Y0, 0.3, X0 + 0.3, Y1, PARAPET_Z)
    box("ochre_plaster", X0, Y1 - 0.3, 0.3, X1, Y1, PARAPET_Z)
    box("ochre_plaster", X1 - 0.3, Y0, 0.3, X1, Y1, PARAPET_Z)
    box("ochre_plaster", X0, Y0, 0.3, X0 + PIER, Y0 + 0.3, PARAPET_Z)
    box("ochre_plaster", X0 + PIER, Y0, ROOF_Z - 0.4, X1, Y0 + 0.3, PARAPET_Z)
    # set-back glazing behind the balconies
    gy = Y0 + 0.9
    box("hero_glass", X0 + PIER, gy, 0.3, X1 - 0.3, gy + 0.08, ROOF_Z - 0.4)
    for zf in (0.3, *TIER_Z, ROOF_Z - 0.8):
        box("concrete", X0 + PIER, gy - 0.05, zf - 0.15, X1 - 0.3, gy + 0.2, zf + 0.2)
    for x in [X0 + PIER + 1.6 * i for i in range(1, 7)]:
        box("aluminium", x - 0.04, gy - 0.06, 0.3, x + 0.04, gy, ROOF_Z - 0.4)
    box("ochre_plaster", X0 + PIER - 0.05, Y0, 0.3, X0 + PIER + 0.25, gy + 0.1, ROOF_Z - 0.4)

    # roof: camera (+x) half is a green terrace with a painted logo; services on the far (-x) half
    box("deck", X0 + 0.3, Y0 + 0.3, ROOF_Z - 0.1, X1 - 0.3, Y1 - 0.3, ROOF_Z)
    box("concrete", X0 + 0.3, Y0 + 0.3, ROOF_Z - 0.5, X1 - 0.3, Y1 - 0.3, ROOF_Z - 0.1)
    # blue crown storey: raises the mass, Devfolio blue on every visible face
    blue = _hero.paint(kit, "devfolio_blue", "#3770FF")
    CZ = PARAPET_Z + 3.8
    box(blue, X0 - 0.1, Y0 - 0.1, PARAPET_Z, X1 + 0.1, Y1 + 0.1, CZ)
    for zb in (PARAPET_Z + 0.9, PARAPET_Z + 2.6):  # glazing strips on the camera-side crown
        box("hero_glass_dark", X1 + 0.1, Y0 + 0.9, zb, X1 + 0.16, Y1 - 0.9, zb + 0.9)
    # window banding on the plain +x wall, one glazed strip per tier
    for tz in TIER_Z:
        box("hero_concrete", X1 - 0.02, Y0 + 0.5, tz + 0.9, X1 + 0.12, Y1 - 0.5, tz + 1.05)
        box("hero_glass_dark", X1 - 0.02, Y0 + 0.7, tz + 1.05, X1 + 0.08, Y1 - 0.7, tz + 3.1)
        for k in range(1, 5):
            yy = Y0 + 0.7 + (Y1 - Y0 - 1.4) * k / 5
            box("hero_mullion", X1 - 0.02, yy - 0.05, tz + 1.05, X1 + 0.1, yy + 0.05, tz + 3.1)
    # new roof on the crown: thick solid blue parapet with white coping
    RZ = CZ
    _hero.parapet(kit, X0 - 0.1, Y0 - 0.1, X1 + 0.1, Y1 + 0.1, RZ, h=0.7, t=0.55, mat=blue)
    _hero.roof_deck(kit, X0 + 0.45, Y0 + 0.45, X1 - 0.45, Y1 - 0.45, RZ - 0.02, mat="hero_roof_white")
    # the roof hero: the full official wordmark on a white plate, big, nothing overlapping it
    _hero.roof_logo(kit, SIGNS / "hero_logo.png", X0 + 4.1, (Y0 + Y1) / 2, 4.6, 7.2, RZ + 0.1,
                    panel="hero_paint_white", pad=0.5)
    # different official element, no duplicate: the blue D mark painted big on the camera half
    _hero.roof_logo(kit, SIGNS / "hero_mark.png", X0 + 9.0, (Y0 + Y1) / 2, 5.6, 5.6, RZ + 0.1)
    # services on a thin far strip, clear of the plate
    _hero.ac_bank(kit, X0 + 0.9, Y1 - 2.7, 1, 2, RZ + 0.1, size=0.8, gap=0.25)
    parts.grey_tank(X0 + 1.2, Y0 + 1.5, RZ + 0.1, r=0.7, h=1.0)

    # curved planted balcony tiers; front row stays clear where signs hang
    mid_x = (X0 + PIER + X1 + 0.3) / 2
    sign_spans = {
        3: [(mid_x - 2.85, mid_x - 0.35), (mid_x - 0.1, mid_x + 2.5)],
        2: [(mid_x - 1.2, mid_x + 2.0)],
    }
    outer = balcony_curve()
    for t_index, tz in enumerate(TIER_Z):
        slab = [*outer, (X1 + 0.3, Y0 + 0.9), (X0 + PIER, Y0 + 0.9)]
        kit.extrude_polygon("concrete", slab, tz - 0.35, tz)
        kit.band("concrete", outer, 0.2, tz, tz + 0.95)
        inner = balcony_curve(offset=0.2)
        kit.extrude_polygon("soil", [*inner, (X1 + 0.1, Y0 + 0.85), (X0 + PIER + 0.1, Y0 + 0.85)], tz, tz + 0.75)
        _plant_tier(kit, tz, clear=sign_spans.get(t_index, ()))
        rail = [(x, y + 0.1) for x, y in outer]
        height = 2.1 if t_index == len(TIER_Z) - 1 else 1.0
        parts.railing(rail, tz + 0.95, height)
        if height > 1.5:
            for a, b in zip(rail, rail[1:]):
                kit.segment("black_metal", (*a, tz + 0.95 + height / 2), (*b, tz + 0.95 + height / 2), 0.03, 0.03)

    # signage: official artwork as textured panels (blender/signs/)
    def fence_y(x):
        t = (x - (X0 + PIER)) / (X1 + 0.3 - (X0 + PIER))
        return Y0 - balcony_depth(t) + 0.04

    def rail_sign(image, xa, xb, z0, height):
        kit.decal(kit.sign(image), (xa, fence_y(xa), z0), (xb, fence_y(xb), z0), height, offset=0.12, backing=True)

    top, third = TIER_Z[3], TIER_Z[2]
    (k0, k1), (f0, f1) = sign_spans[3]
    rail_sign("tex_sign_kannada.png", k0, k1, top + 1.02, 0.95)
    rail_sign("tex_sign_fold.png", f0, f1, top + 1.02, 0.94)
    ((d0, d1),) = sign_spans[2]
    rail_sign("tex_sign_devfolio.png", d0, d1, third + 0.98, 0.77)

    wx = X0 - 0.012
    kit.decal(kit.sign("tex_2586.png"), (wx, Y0 + 3.3, 12.3), (wx, Y0 + 1.1, 12.3), 3.04)
    kit.decal(kit.sign("tex_mural.png"), (wx, Y0 + 7.35, 5.7), (wx, Y0 + 0.85, 5.7), 3.58)
    lx = X0 + PIER - 0.55
    kit.decal(kit.sign("tex_sign_labs.png"), (lx - 0.34, Y0 - 0.015, 11.9), (lx, Y0 - 0.015, 11.9), 2.3,
              rotate_uv=True, backing=True)
    box("led", X0 + PIER - 0.12, Y0 - 0.04, 0.3, X0 + PIER - 0.02, Y0 + 0.01, ROOF_Z - 0.4)


def _plant_tier(kit, tz, clear=()):
    rng = kit.rng
    xa, xb = X0 + PIER + 0.3, X1
    x = xa
    while x < xb:
        t = (x - (X0 + PIER)) / (X1 + 0.3 - (X0 + PIER))
        front = Y0 - balcony_depth(t) + 0.45
        blocked = any(a - 0.5 <= x <= b + 0.5 for a, b in clear)
        for y in (front, Y0 + 0.5):
            if blocked and y == front:
                continue
            asset = rng.choices(["fern_02", "calathea_orbifolia_01", "shrub_03"], weights=(5, 2, 1))[0]
            h = {"fern_02": rng.uniform(0.9, 1.5), "calathea_orbifolia_01": rng.uniform(0.6, 0.9),
                 "shrub_03": rng.uniform(0.8, 1.2)}[asset]
            if y == Y0 + 0.5:
                h *= 1.5
            kit.place(asset, x + rng.uniform(-0.3, 0.3), y + rng.uniform(-0.15, 0.15), tz + 0.7, height=h, tilt=0.35)
        x += rng.uniform(1.05, 1.4)
