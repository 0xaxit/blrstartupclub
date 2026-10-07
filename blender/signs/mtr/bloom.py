"""Post step for the night reference view (run on m071 with Pillow + numpy): a camera-like bloom.

    ~/.local/bin/uv run --no-project --with numpy --with pillow python bloom.py night.png

Cycles has no bloom; phone night photos flare around lit signs. Bright pixels are thresholded,
blurred at two radii and added back (screen blend). Only used for the A/B comparison renders.
"""

import sys

import numpy as np
from PIL import Image, ImageFilter

THRESHOLD = 0.62
RADII = ((6, 0.55), (22, 0.45))


def main():
    path = sys.argv[1]
    img = Image.open(path).convert("RGB")
    a = np.asarray(img, dtype=float) / 255
    lum = a.max(axis=2, keepdims=True)
    bright = np.clip((lum - THRESHOLD) / (1 - THRESHOLD), 0, 1) * a
    src = Image.fromarray((bright * 255).astype(np.uint8))
    glow = np.zeros_like(a)
    for radius, gain in RADII:
        glow += np.asarray(src.filter(ImageFilter.GaussianBlur(radius)), dtype=float) / 255 * gain
    out = 1 - (1 - a) * (1 - np.clip(glow, 0, 1))
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(path)
    print("BLOOM", path)


main()
