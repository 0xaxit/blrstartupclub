"""Prep step (run on m071, plain Python): outlines of the MTR 1924 fascia lettering -> letters.json.

    cd ~/indiranagar/blender/signs/mtr && \
      ~/.local/bin/uv run --no-project --with fonttools --with shapely python make_letters.py

Writes `letters.json`: {key: {"rings": [[[x, z], ...], ...], "aspect": w / h}} in a unit frame
(x centred, baseline z = 0, cap height 1). build_sign.py extrudes it in Blender.

- `mtr_word`: the fascia "MTR" logotype. MTR publishes no vector of the fascia lettering (only
  the monogram, signs/mtr/mtr_logo.svg), so it is TRACED by hand from the street photos of the
  Indiranagar fascia (refs yp472579 / yp472580); see logotype(). Aspect ~2.66.
- `mtr_1924` / `mtr_1924_in`: the outlined channel numerals. Stand-in font Montserrat ExtraBold
  (OFL; closest free match for the geometric 9/2/4), with a foot bar added to the "1" as on the
  sign. `mtr_1924` is the whole letter (bright orange tube rim + darker returns); `mtr_1924_in`
  is the orange inset face and `mtr_1924_line` the thin dark inline between rim and face.
"""

import json
import math
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
FONT_NUM = HERE / "Montserrat-VF.ttf"
NUM_WEIGHT = 800
TRACKING = 0.06  # extra space between numerals, x cap height
RIM = 0.075  # orange rim width, x cap height
INLINE = 0.014  # dark inline just inside the rim, x cap height
STEPS = 10  # curve flattening


class FlatPen(BasePen):
    """Flatten a glyph into closed point rings."""

    def __init__(self, glyphset):
        super().__init__(glyphset)
        self.rings = []
        self.cur = []

    def _moveTo(self, pt):
        self.cur = [pt]

    def _lineTo(self, pt):
        self.cur.append(pt)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, STEPS + 1):
            t = i / STEPS
            u = 1 - t
            self.cur.append(tuple(u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d
                                  for a, b, c, d in zip(p0, p1, p2, p3)))

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur[-1]
        for i in range(1, STEPS + 1):
            t = i / STEPS
            u = 1 - t
            self.cur.append(tuple(u * u * a + 2 * u * t * b + t * t * c for a, b, c in zip(p0, p1, p2)))

    def _closePath(self):
        if len(self.cur) >= 3:
            self.rings.append(self.cur)
        self.cur = []

    _endPath = _closePath


def glyph_shape(font, char):
    """Glyph as a shapely (multi)polygon; outer contours minus holes by winding."""
    gs = font.getGlyphSet()
    name = font.getBestCmap()[ord(char)]
    pen = FlatPen(gs)
    gs[name].draw(pen)
    outers, holes = [], []
    for ring in pen.rings:
        poly = Polygon(ring)
        if not poly.is_valid:
            poly = poly.buffer(0)
        area = sum((x0 * y1 - x1 * y0) for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2
        (outers if area < 0 else holes).append(poly)  # TrueType: outer contours clockwise
    shape = unary_union(outers)
    if holes:
        shape = shape.difference(unary_union(holes))
    return shape, gs[name].width


def numerals():
    font = TTFont(str(FONT_NUM))
    font = instantiateVariableFont(font, {"wght": NUM_WEIGHT})
    cap = font["OS/2"].sCapHeight or 700
    x = 0.0
    parts = []
    for ch in "1924":
        shape, adv = glyph_shape(font, ch)
        if ch == "1":
            # the sign's "1" stands on a foot bar
            minx, _, maxx, _ = shape.bounds
            stem_r = maxx
            stem_l = stem_r - (maxx - minx) * 0.62
            mid = (stem_l + stem_r) / 2
            half = (stem_r - stem_l) * 1.05
            shape = unary_union([shape, box(mid - half, 0, mid + half, cap * 0.16)])
            minx, _, maxx, _ = shape.bounds
            shape = affinity.translate(shape, -minx + cap * 0.02)
            adv = maxx - minx + cap * 0.08
        parts.append(affinity.translate(shape, x))
        x += adv + cap * TRACKING
    outer = unary_union(parts).buffer(cap * 0.012, join_style="round")
    inner = outer.buffer(-cap * RIM, join_style="round")
    return outer, inner, cap


def logotype():
    """Hand trace of the fascia "MTR" (units: cap height 100, baseline 0).

    Traced from 5x crops of the day photos (refs yp472580, yp472579): a bold condensed sans set so
    tight that the T's crossbar runs into the M and the R, so the top ~30 % is one unbroken band.
    Slots are cut up from the baseline to ~70 % height between the legs: M = left stem | a
    wedge rising to its left diagonal | the wide middle V standing on the baseline | a wedge |
    right stem; a narrow V notch cuts down from the top of the M to about half height; T = one
    stem; R = stem, a round bowl with a small counter, and a kicked leg. Corners are crisp (small
    radius), only the R's bowl is round.
    """
    bowl_c, bowl_r = (236.0, 68.0), 32.0
    bowl = Polygon([(bowl_c[0] + bowl_r * math.cos(a / 40 * math.tau), bowl_c[1] + bowl_r * math.sin(a / 40 * math.tau))
                    for a in range(40)])
    slab = unary_union([box(0, 0, 236, 100), bowl,
                        Polygon([(214, 0), (265, 0), (252, 40), (234, 40)])])  # R leg
    counter = Polygon([(213, 66), (234, 66)] + [
        (234 + 11 * math.cos(math.pi / 2 - a / 12 * math.pi), 55 + 11 * math.sin(math.pi / 2 - a / 12 * math.pi))
        for a in range(13)] + [(234, 44), (213, 44)])
    cuts = [
        Polygon([(26, -1), (36, -1), (27.5, 70), (26, 70)]),  # M: left stem | left diagonal
        Polygon([(64, -1), (84, -1), (84, 68), (83, 68)]),  # M: middle V | right stem
        Polygon([(43, 100.5), (65, 100.5), (55.5, 44)]),  # M: wide V notch from the top, below half height
        box(109, -1, 133, 70),  # M | T
        box(158, -1, 183, 67),  # T | R
        Polygon([(212, -1), (227, -1), (215, 44), (212, 44)]),  # R: stem | leg
        counter,
    ]
    word = slab.difference(unary_union(cuts))
    # crisp corners: only a hair of rounding on the slot heads and outer corners
    word = word.buffer(0.8, join_style="round").buffer(-0.8, join_style="round")
    word = word.buffer(-1.0, join_style="round").buffer(1.0, join_style="round")
    return word, 100.0


def rings_of(shape):
    polys = shape.geoms if isinstance(shape, MultiPolygon) else [shape]
    out = []
    for p in polys:
        out.append([list(c) for c in p.exterior.coords[:-1]])
        out.extend([list(c) for c in hole.coords[:-1]] for hole in p.interiors)
    return out


def normalise(shape, ref_bounds, cap):
    minx, _, maxx, _ = ref_bounds
    cx = (minx + maxx) / 2
    return affinity.scale(affinity.translate(shape, -cx, 0), 1 / cap, 1 / cap, origin=(0, 0))


def main():
    info = {}
    word, wcap = logotype()
    w = normalise(word, word.bounds, wcap)
    info["mtr_word"] = {"rings": rings_of(w), "aspect": (w.bounds[2] - w.bounds[0])}
    outer, inner, cap = numerals()
    o = normalise(outer, outer.bounds, cap)
    i = normalise(inner, outer.bounds, cap)
    info["mtr_1924"] = {"rings": rings_of(o), "aspect": (o.bounds[2] - o.bounds[0]), "top": o.bounds[3],
                        "bottom": o.bounds[1]}
    info["mtr_1924_in"] = {"rings": rings_of(i), "aspect": (o.bounds[2] - o.bounds[0])}
    # dark inline between the bright tube rim and the face (the "double line" of the numerals)
    line = inner.buffer(cap * INLINE, join_style="round").difference(inner)
    info["mtr_1924_line"] = {"rings": rings_of(normalise(line, outer.bounds, cap)),
                             "aspect": (o.bounds[2] - o.bounds[0])}
    (HERE / "letters.json").write_text(json.dumps(info))
    print("LETTERS", {k: round(v["aspect"], 3) for k, v in info.items()}, "bounds", o.bounds)


main()
