"""Number-plate atlas for props/people_vehicles.py (fictional Karnataka registrations).

    python3 blender/signs/people_vehicles/make_plates.py   ->  plates.png (2048 x 2048)

Layout (must match PLATE_ATLAS in people_vehicles.py):
  top half    single-line plates, 4 cols x 8 rows of 512 x 128 px; rows 0-5 white (private), rows 6-7 yellow (commercial)
  bottom half two-line plates,    8 cols x 8 rows of 256 x 128 px; rows 0-5 white, rows 6-7 yellow
White HSRP-style plates carry the blue "IND" strip; all numbers are random and fictional.
"""

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = ("/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf")
RTO = ("01", "02", "03", "03", "03", "04", "05", "41", "50", "51", "53")
WHITE, YELLOW, INK, BLUE = (238, 238, 232), (242, 196, 38), (18, 18, 20), (24, 64, 160)


def font(size):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def reg(rng):
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    return (f"KA {rng.choice(RTO)}", f"{rng.choice(letters)}{rng.choice(letters)} {rng.randint(1000, 9999)}")


def plate(img, box, lines, yellow, rng, two_line=False):
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    pad = 6
    bg = YELLOW if yellow else WHITE
    d.rounded_rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), radius=10, fill=bg, outline=INK, width=4)
    tx0 = x0 + pad + 8
    if not yellow or rng.random() < 0.5:  # HSRP strip: chakra hologram + IND
        sw = (y1 - y0) // 4
        d.rectangle((x0 + pad + 6, y0 + pad + 8, x0 + pad + 6 + sw, y1 - pad - 8), fill=BLUE)
        cx, cy = x0 + pad + 6 + sw / 2, y0 + (y1 - y0) * 0.36
        r = sw * 0.3
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(200, 205, 215), width=2)
        f = font(int(sw * 0.42))
        d.text((cx, y1 - pad - 18), "IND", font=f, fill=(235, 235, 235), anchor="ms")
        tx0 += sw + 4
    w, h = x1 - pad - 10 - tx0, y1 - y0 - 2 * pad - 16
    cx = (tx0 + x1 - pad - 10) / 2
    if not two_line:
        text = f"{lines[0][0]} {lines[0][1]}"
        size = int(h * 0.95)
        f = font(size)
        while d.textlength(text, font=f) > w and size > 10:
            size -= 2
            f = font(size)
        d.text((cx, (y0 + y1) / 2), text, font=f, fill=INK, anchor="mm")
    else:
        size = int(h * 0.5)
        f = font(size)
        while max(d.textlength(t, font=f) for t in lines[0]) > w and size > 8:
            size -= 2
            f = font(size)
        d.text((cx, y0 + (y1 - y0) * 0.3), lines[0][0], font=f, fill=INK, anchor="mm")
        d.text((cx, y0 + (y1 - y0) * 0.72), lines[0][1], font=f, fill=INK, anchor="mm")


def main():
    rng = random.Random(3)
    img = Image.new("RGB", (2048, 2048), (40, 40, 40))
    for row in range(8):
        for col in range(4):
            plate(img, (col * 512, row * 128, col * 512 + 512, row * 128 + 128), [reg(rng)], row >= 6, rng)
    for row in range(8):
        for col in range(8):
            y = 1024 + row * 128
            plate(img, (col * 256, y, col * 256 + 256, y + 128), [reg(rng)], row >= 6, rng, two_line=True)
    img.save(HERE / "plates.png", optimize=True)


if __name__ == "__main__":
    main()
