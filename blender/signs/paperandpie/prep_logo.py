"""Vectorise the official Paper & Pie logo and render the flat fascia texts (run on m071).

    PYTHONPATH=~/chumbak_py ~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13 prep_logo.py

Source: logo_official.png (olive "knot in a diamond" emblem over the "PAPER & PIE"
wordmark, transparent PNG from the brand's own site paperandpie.in).

Writes:
  emblem_mask.png / emblem_traced.svg   the emblem alone (for the halo-lit wall mark)
  word_mask.png / word_traced.svg       the wordmark alone, slightly emboldened (see WORD_BOLD)
  tex_kannada.png                        "ಪೇಪರ್ ಅಂಡ್ ಪೈ" fascia lettering (stand-in font)
  tex_cafe.png                           "— CAFE —" fascia lettering (Montserrat Bold stand-in)
  tex_word_halo.png / tex_emblem_halo.png  soft warm glow behind the halo-lit channel letters
"""

from pathlib import Path

import numpy as np
import vtracer
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
SCALE = 2
# The storefront's channel letters are a touch heavier than the hairline logo artwork; dilate the
# wordmark strokes by this many source pixels (logo is ~5100 px wide) so they hold up at sign scale.
WORD_BOLD = 3
INK = (22, 21, 19, 255)  # near-black bronze-charcoal of the fascia lettering in the photos
HALO_RGB = (255, 226, 188)  # warm-white LED halo; the rim is kept tight (grow 2, blur 3-3.5)  # warm-white (~3000 K) LED halo: a tight bright rim hugging each letter on the plaster


def _trace(alpha: Image.Image, stem: str, dilate: int = 0) -> None:
    if dilate:
        alpha = alpha.filter(ImageFilter.MaxFilter(dilate * 2 + 1))
    bbox = alpha.getbbox()
    alpha = alpha.crop(bbox)
    big = alpha.resize((alpha.width // SCALE, alpha.height // SCALE), Image.LANCZOS)
    big = big.filter(ImageFilter.GaussianBlur(0.6))
    mask = big.point(lambda a: 0 if a > 110 else 255).convert("RGB")
    pad = Image.new("RGB", (mask.width + 40, mask.height + 40), "white")
    pad.paste(mask, (20, 20))
    pad.save(HERE / f"{stem}_mask.png")
    vtracer.convert_image_to_svg_py(
        str(HERE / f"{stem}_mask.png"),
        str(HERE / f"{stem}_traced.svg"),
        colormode="binary",
        mode="spline",
        filter_speckle=8,
        corner_threshold=60,
        length_threshold=4.0,
        splice_threshold=45,
        path_precision=3,
    )
    print("traced", stem, bbox, pad.size)


def _split_rows(alpha: np.ndarray) -> tuple[slice, slice]:
    """Emblem rows and wordmark rows: the two ink bands separated by the widest empty gap."""
    ink_rows = alpha.max(axis=1) > 40
    idx = np.where(ink_rows)[0]
    gaps = np.diff(idx)
    k = int(np.argmax(gaps))
    return slice(idx[0], idx[k] + 1), slice(idx[k + 1], idx[-1] + 1)


def _text(path: Path, text: str, font_path: Path, px: int, rules: bool = False, weight: int = 0) -> None:
    font = ImageFont.truetype(str(font_path), px)
    if weight:
        font.set_variation_by_axes([weight])
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    x0, y0, x1, y1 = probe.textbbox((0, 0), text, font=font)
    rule = int(px * 0.85) if rules else 0  # the long dashes either side of CAFE
    gap = int(px * 0.32) if rules else 0
    pad = int(px * 0.12)
    w = (x1 - x0) + 2 * (rule + gap) + 2 * pad
    h = (y1 - y0) + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((pad + rule + gap - x0, pad - y0), text, font=font, fill=INK)
    if rules:
        cy = h // 2
        t = max(2, px // 9)
        d.rectangle((pad, cy - t // 2, pad + rule, cy + t // 2), fill=INK)
        d.rectangle((w - pad - rule, cy - t // 2, w - pad, cy + t // 2), fill=INK)
    im.save(path)
    print("text", path.name, im.size)


def _halo(stem: str, grow: int, blur: float) -> None:
    """Warm-white LED halo on the wall: the letter mask, grown and blurred, as an alpha glow."""
    mask = Image.open(HERE / f"{stem}_mask.png").convert("L").point(lambda v: 255 - v)
    pad = int(grow * 3 + blur * 9)
    canvas = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0)
    canvas.paste(mask, (pad, pad))
    rim = canvas.filter(ImageFilter.MaxFilter(grow * 2 + 1)).filter(ImageFilter.GaussianBlur(blur))
    wide = canvas.filter(ImageFilter.GaussianBlur(blur * 3))
    # a tight bright rim (the LEDs washing the wall right behind the letter returns) over a faint wider falloff
    glow = Image.fromarray(np.clip(np.asarray(rim, np.float32) * 1.6 + np.asarray(wide, np.float32) * 0.2, 0, 255)
                           .astype(np.uint8))
    small = (canvas.width // 2, canvas.height // 2)
    rgba = Image.new("RGBA", small, HALO_RGB + (0,))
    rgba.putalpha(glow.resize(small, Image.LANCZOS))
    rgba.save(HERE / f"tex_{stem}_halo.png")
    print("halo", stem, rgba.size, "pad", pad, "of", mask.size)


def main() -> None:
    src = Image.open(HERE / "logo_official.png").convert("RGBA")
    alpha = np.array(src.getchannel("A"))
    emblem_rows, word_rows = _split_rows(alpha)
    for stem, rows, dilate in (("emblem", emblem_rows, 0), ("word", word_rows, WORD_BOLD)):
        part = np.zeros_like(alpha)
        part[rows] = alpha[rows]
        _trace(Image.fromarray(part), stem, dilate)
    work = Path.home() / "indiranagar/work/paperandpie"
    kannada_font = HERE.parent / "mtr" / "NotoSansKannada-Bold.ttf"
    _text(HERE / "tex_kannada.png", "ಪೇಪರ್ ಅಂಡ್ ಪೈ", kannada_font, 220)
    # heavy geometric sans, as on the fascia (Montserrat Bold, variable font shared with signs/mtr)
    montserrat = HERE.parent / "mtr" / "Montserrat-VF.ttf"
    if not montserrat.exists():
        montserrat = work / "Montserrat-VF.ttf"
    _text(HERE / "tex_cafe.png", "CAFE", montserrat, 220, rules=True, weight=700)
    _halo("word", 2, 3.5)  # tight warm rim round the dark letters (ext_34right), faint wider spill
    _halo("emblem", 2, 3)


main()
