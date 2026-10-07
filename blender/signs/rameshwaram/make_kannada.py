"""Kannada sign face "ದಿ ರಾಮೇಶ್ವರಂ ಕೆಫೆ" as vector outlines (run on m071, plain Python).

    PYTHONPATH=<dir with uharfbuzz + fontTools> python3 blender/signs/rameshwaram/make_kannada.py

STAND-IN: the brand does not publish its Kannada wordmark as a vector. The real fascia
uses a custom Kannada lettering; this shapes the same words with Noto Serif Kannada Bold
(SIL OFL 1.1, /usr/share/fonts/truetype/noto/) through HarfBuzz so conjuncts and vowel
signs are correct, and lays them out like the Indiranagar forecourt slab: "ರಾಮೇಶ್ವರಂ" large with
"ಕೆಫೆ" below it, each line centred. Writes src/kannada_wordmark.svg (y down), and src/kannada_line.svg with the
same words on one line (the building's main fascia panel).
"""

from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
FONT = Path("/usr/share/fonts/truetype/noto/NotoSerifKannada-Bold.ttf")
# (text, size in font units scale, baseline y)
LINES = (("ರಾಮೇಶ್ವರಂ", 1.0, 0.0), ("ಕೆಫೆ", 0.8, 1.4))
ONE_LINE = (("ದಿ ರಾಮೇಶ್ವರಂ ಕೆಫೆ", 1.0, 0.0),)


def shape(text):
    blob = hb.Blob.from_file_path(str(FONT))
    font = hb.Font(hb.Face(blob))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True, "liga": True})
    return buf.glyph_infos, buf.glyph_positions


def write(lines, filename):
    tt = TTFont(str(FONT))
    upem = tt["head"].unitsPerEm
    glyph_set = tt.getGlyphSet()
    order = tt.getGlyphOrder()
    pen = SVGPathPen(glyph_set)
    shaped = [(shape(text), scale, base) for text, scale, base in lines]
    widths = [sum(p.x_advance for p in pos) * scale for (_, pos), scale, _ in shaped]
    widest = max(widths)
    for ((infos, positions), scale, base), width in zip(shaped, widths):
        x = (widest - width) / 2 / scale  # centre each line (font units before scaling)
        for info, pos in zip(infos, positions):
            name = order[info.codepoint]
            s = scale * 1000.0 / upem
            # font y up -> svg y down; baseline at base * 1000
            tpen = TransformPen(pen, (s, 0, 0, -s, (x + pos.x_offset) * s, base * 1000.0 - pos.y_offset * s))
            glyph_set[name].draw(tpen)
            x += pos.x_advance
    d = pen.getCommands()
    out = HERE / "src" / filename
    out.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -900 9000 3300">'
        f'<path d="{d}" fill="#000"/></svg>'
    )
    print("wrote", out, len(d))


def main():
    write(LINES, "kannada_wordmark.svg")
    write(ONE_LINE, "kannada_line.svg")


main()
