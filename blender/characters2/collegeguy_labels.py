"""Kingfisher bottle label textures for the collegeguy prop (runs on m071, PIL only).

    ~/indiranagar/chars2/py collegeguy_labels.py <decals_png_dir> <out_dir>

Writes kf_body_label.png (oval front label, RGBA) and kf_neck_label.png
(neck band). The bird + red banner is the official Kingfisher logo
(decals/png/kingfisher_logo_upscaled_from240px.png, from Wikipedia). The
cream oval, gold rims, "PREMIUM" tag and "LAGER BEER" line are a layout
approximation of the real green-bottle label, not official artwork.
"""

import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

CREAM = (243, 238, 224, 255)
GOLD = (196, 158, 72, 255)
RED = (178, 28, 38, 255)
YELLOW = (246, 206, 60, 255)
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


def _fit(logo, w):
    return logo.resize((w, round(logo.height * w / logo.width)), Image.LANCZOS)


def _centered(draw, cx, y, text, font, fill):
    x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
    draw.text((cx - (x1 - x0) / 2 - x0, y), text, font=font, fill=fill)
    return y + (y1 - y0)


def body_label(logo, path, w=900, h=1000):
    ss = 2
    W, H = w * ss, h * ss
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, W - 1, H - 1), fill=GOLD)
    d.ellipse((22 * ss, 22 * ss, W - 22 * ss, H - 22 * ss), fill=CREAM)
    d.ellipse((40 * ss, 40 * ss, W - 40 * ss, H - 40 * ss), outline=GOLD, width=5 * ss)
    lg = _fit(logo, int(W * 0.8))
    img.alpha_composite(lg, ((W - lg.width) // 2, int(H * 0.16)))
    y = int(H * 0.16) + lg.height + int(H * 0.04)
    tag = ImageFont.truetype(SERIF, 54 * ss)
    x0, y0, x1, y1 = d.textbbox((0, 0), "PREMIUM", font=tag)
    tw, th = x1 - x0, y1 - y0
    pad = 16 * ss
    d.rectangle((W / 2 - tw / 2 - pad, y, W / 2 + tw / 2 + pad, y + th + 2 * pad), fill=YELLOW, outline=GOLD,
                width=3 * ss)
    _centered(d, W / 2, y + pad, "PREMIUM", tag, RED)
    y += th + 2 * pad + int(H * 0.035)
    _centered(d, W / 2, y, "LAGER BEER", ImageFont.truetype(SERIF, 60 * ss), RED)
    img = img.resize((w, h), Image.LANCZOS)
    img.save(path)


def neck_label(logo, path, w=1024, h=256):
    img = Image.new("RGBA", (w, h), CREAM)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 14), fill=GOLD)
    d.rectangle((0, h - 14, w, h), fill=GOLD)
    lg = _fit(logo, int(h * 0.78 * logo.width / logo.height))
    # logo twice round the neck so one faces the viewer from either side
    for cx in (w * 0.25, w * 0.75):
        img.alpha_composite(lg, (int(cx - lg.width / 2), (h - lg.height) // 2))
    img.save(path)


def main():
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    logo = Image.open(os.path.join(src, "kingfisher_logo_upscaled_from240px.png")).convert("RGBA")
    bbox = logo.getbbox()
    logo = logo.crop(bbox).filter(ImageFilter.UnsharpMask(2, 60, 2))
    body_label(logo, os.path.join(out, "kf_body_label.png"))
    neck_label(logo, os.path.join(out, "kf_neck_label.png"))
    print("labels", out)


if __name__ == "__main__":
    main()
