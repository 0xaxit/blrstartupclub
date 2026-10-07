"""Vectorise ARAKU Coffee's official logo PNG (black "araku" wordmark + "COFFEE").

Source: https://www.arakucoffee.in/cdn/shop/files/Araku_Coffee_Black_with_R_7d6d61a2-af67-47d3-987e-208e9ca14e72.png
(saved here as logo_official.png). The registered mark (R) at the top right is
masked out: the Indiranagar storefront carries the letters only (plus a tiny TM).

Run on m071 with Blender's python + vtracer:
    PYTHONPATH=~/chumbak_py ~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13 trace_logo.py
Writes logo_mask.png and logo_traced.svg (single colour).
"""

from pathlib import Path

import numpy as np
import vtracer
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
SCALE = 4

src = Image.open(HERE / "logo_official.png").convert("RGBA")
ink = np.array(src.getchannel("A")) > 40

# the (R) sits alone at the top right of the wordmark, clear of the "u" stem
REG_BOX = (1422, 120, 1500, 205)  # x0, y0, x1, y1 in logo_official.png pixels
ink[REG_BOX[1] : REG_BOX[3], REG_BOX[0] : REG_BOX[2]] = False

alpha = Image.fromarray((ink * 255).astype(np.uint8))
bbox = alpha.getbbox()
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
