"""Vectorise Chumbak's official logo PNG (chumbak.com/cdn/shop/files/test.png) to SVG.

Run on m071 with Blender's python + vtracer:
    PYTHONPATH=~/chumbak_py ~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13 trace_logo.py
Writes logo_traced.svg (owl mark + CHUMBAK wordmark, single colour).
"""

from pathlib import Path

import vtracer
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
SCALE = 8

src = Image.open(HERE / "logo_alt.png").convert("RGBA")
alpha = src.getchannel("A")
bbox = alpha.point(lambda a: 255 if a > 40 else 0).getbbox()
alpha = alpha.crop(bbox)
big = alpha.resize((alpha.width * SCALE, alpha.height * SCALE), Image.LANCZOS)
big = big.filter(ImageFilter.GaussianBlur(SCALE * 0.35))
mask = big.point(lambda a: 0 if a > 128 else 255).convert("RGB")  # black ink on white
pad = Image.new("RGB", (mask.width + 40, mask.height + 40), "white")
pad.paste(mask, (20, 20))
pad.save(HERE / "logo_mask.png")
vtracer.convert_image_to_svg_py(
    str(HERE / "logo_mask.png"),
    str(HERE / "logo_traced.svg"),
    colormode="binary",
    mode="spline",
    filter_speckle=16,
    corner_threshold=60,
    length_threshold=4.0,
    splice_threshold=45,
    path_precision=3,
)
print("traced", bbox, pad.size)
