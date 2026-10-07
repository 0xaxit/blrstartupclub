"""Procedural speckled blue-grey flamed granite (the ARAKU steps and podium), one 1.2 m seamless tile.

    PYTHONPATH=~/chumbak_py ~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13 make_granite.py

Writes tex/granite_diffuse.jpg and tex/granite_rough.jpg (512 px, tileable, no joints: the tread slab joints
are modelled as gaps in landmarks/araku.py). Faint veining, cool blue-grey. Original work, no external source.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
N = 512
rng = np.random.default_rng(968)


def tile_noise(cell, amp):
    """Tileable value noise: random grid tiled 3 x 3, upsampled, centre tile cropped (truly wraps, so the
    1.2 m tile boundaries never show as lines across a long tread)."""
    g = np.tile(rng.random((N // cell, N // cell)), (3, 3))
    im = Image.fromarray((g * 255).astype(np.uint8)).resize((3 * N, 3 * N), Image.BICUBIC)
    return (np.asarray(im, dtype=np.float32)[N : 2 * N, N : 2 * N] / 255 - 0.5) * amp


def wrap_blur(a, radius):
    """Gaussian blur with wraparound (blur a 3 x 3 tiling, keep the centre)."""
    big = Image.fromarray(np.clip(np.tile(a, (3, 3)) * 255, 0, 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius))
    return np.asarray(big, dtype=np.float32)[N : 2 * N, N : 2 * N] / 255


base = np.full((N, N), 0.70, np.float32)  # light salt-and-pepper grey
base += tile_noise(64, 0.06) + tile_noise(16, 0.05)
speck = rng.random((N, N))
base[speck < 0.10] -= 0.22  # dark mica / hornblende
base[speck > 0.93] += 0.14  # white feldspar
base = wrap_blur(base, 0.6)
rough = np.clip(0.62 + tile_noise(32, 0.25), 0, 1)
# faint diagonal veining (tileable: sine bands along u + v, warped by noise)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
warp = tile_noise(64, 3.0) + tile_noise(32, 1.2)
vein = np.abs(np.sin((xx * 2 + yy * 3) * np.pi + warp))
base -= np.clip(0.06 - vein, 0, None) * 1.3
rgb = np.stack([base * 0.97, base * 0.99, base * 1.03], -1)  # faintly cool grey
# faint pink / mauve weathering stains (the JAZ photo's treads), soft tileable blotches
stain = np.clip(tile_noise(128, 1.0) + tile_noise(32, 0.4) - 0.28, 0, None)[..., None]
rgb += stain * np.array([0.10, -0.02, 0.05], np.float32)
Path(HERE / "tex").mkdir(exist_ok=True)
Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(HERE / "tex" / "granite_diffuse.jpg", quality=88)
Image.fromarray((rough * 255).astype(np.uint8)).save(HERE / "tex" / "granite_rough.jpg", quality=88)
print("granite ok")
