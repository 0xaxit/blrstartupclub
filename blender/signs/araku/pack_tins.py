"""Pack the official ARAKU tin and bag artwork (arakucoffee.in product shots) into one small atlas.

    python3 blender/signs/araku/pack_tins.py $BLR_WORK_DIR/work/araku/products

Writes signs/araku/tins_atlas.jpg and tins_atlas.json ({"tin": [[u0, v0, u1, v1], ...], "bag": [...],
"box": [...]}, v up). Crops are fractions of each square product shot.
"""

import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BLENDS = ("selection", "signature", "grande-reserve", "micro-climate")
TIN_CROP = (0.565, 0.60, 0.87, 0.86)  # the tin body under the cork lid
BAG_CROP = (0.235, 0.24, 0.49, 0.84)  # the bag front with the logo and the leaf pattern
BOX_CROP = (0.30, 0.18, 0.93, 0.62)  # the white gift box face
CELL = (240, 240)
BAG_CELL = (240, 480)
BOX_CELL = (480, 320)


def crop(path, frac, size):
    im = Image.open(path).convert("RGBA")
    white = Image.new("RGBA", im.size, (255, 255, 255, 255))
    white.alpha_composite(im)
    w, h = im.size
    box = (int(frac[0] * w), int(frac[1] * h), int(frac[2] * w), int(frac[3] * h))
    return white.convert("RGB").crop(box).resize(size, Image.LANCZOS)


def main():
    src = Path(sys.argv[1]).expanduser()
    atlas_w = CELL[0] * len(BLENDS) + BOX_CELL[0]
    atlas_h = CELL[1] + BAG_CELL[1]
    atlas = Image.new("RGB", (atlas_w, atlas_h), "white")
    uv = {"tin": [], "bag": [], "box": []}

    def put(im, x, y, key):
        atlas.paste(im, (x, y))
        uv[key].append([x / atlas_w, 1 - (y + im.height) / atlas_h, (x + im.width) / atlas_w, 1 - y / atlas_h])

    for i, name in enumerate(BLENDS):
        put(crop(src / f"{name}.png", TIN_CROP, CELL), i * CELL[0], 0, "tin")
        put(crop(src / f"{name}.png", BAG_CROP, BAG_CELL), i * CELL[0], CELL[1], "bag")
    put(crop(src / "sapphire-gift-box.jpg", BOX_CROP, BOX_CELL), CELL[0] * len(BLENDS), 0, "box")
    atlas.save(HERE / "tins_atlas.jpg", quality=86)
    (HERE / "tins_atlas.json").write_text(json.dumps(uv))
    print("atlas", atlas.size)


main()
