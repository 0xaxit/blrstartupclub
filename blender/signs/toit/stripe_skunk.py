"""Restore the skunk's white back stripe on tex_badge.png (run after make_badge_relief.py).

On the 134 x 174 px official badge the skunk's broad white-grey back stripe is only a few pixels
thick, so the palette upscale loses most of it and the street badge reads as a black blob. The
official art (and the physical sign) shows a black body with a wide white stripe from the head
along the back to the tail. This paints that stripe back: inside the skunk relief polygon, the
top part of the first (upper) run of dark pixels in every column turns to the sign's off-white.

    ~/indiranagar/work/toit/venv3/bin/python stripe_skunk.py
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
WHITE = np.array((238, 233, 222), np.float32)
GREY = np.array((170, 166, 160), np.float32)  # soft edge under the stripe
STRIPE = 0.42  # stripe share of the body thickness
DARK = 90  # luma below this counts as black fur
HEAD_U = 0.66  # right of this the head keeps its own markings (eye, snout)


def main():
    base = HERE / "tex_badge_base.png"  # the unstriped upscale, kept so reruns are idempotent
    if not base.exists():
        Image.open(HERE / "tex_badge.png").save(base, optimize=True)
    tex = Image.open(base).convert("RGBA")
    w, h = tex.size
    arr = np.asarray(tex).astype(np.float32)
    poly = json.loads((HERE / "badge_relief.json").read_text())["layers"]["skunk"][0]
    mask_img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask_img)
    pts = [(u * w, (1 - v) * h) for u, v in poly["uv"]]
    for loop in poly["loops"]:
        draw.polygon([pts[i] for i in loop], fill=255)
    mask = np.asarray(mask_img) > 0
    luma = arr[..., :3] @ np.array((0.3, 0.59, 0.11), np.float32)
    dark = mask & (luma < DARK)
    paint = np.zeros((h, w), np.float32)
    x_head = int(HEAD_U * w)
    for x in range(w):
        col = np.flatnonzero(dark[:, x])
        if col.size == 0:
            continue
        # first contiguous run from the top = the body (the tail curl hangs lower)
        breaks = np.flatnonzero(np.diff(col) > 3)
        run = col[: breaks[0] + 1] if breaks.size else col
        thick = run[-1] - run[0] + 1
        if thick < 12:
            continue
        share = STRIPE if x < x_head else STRIPE * max(0.0, 1.0 - (x - x_head) / 40.0)
        top = run[0] + int(thick * 0.08)  # a thin black outline stays on the very top
        paint[top: run[0] + int(thick * share), x] = 1.0
    soft = np.asarray(Image.fromarray((paint * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3)),
                      np.float32) / 255.0
    soft *= mask
    colour = WHITE * soft[..., None] + GREY * (1 - soft[..., None])
    alpha = np.clip(soft * 1.4, 0, 1)[..., None]
    arr[..., :3] = arr[..., :3] * (1 - alpha) + colour * alpha
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA").save(HERE / "tex_badge.png", optimize=True)
    print("striped", int(paint.sum()), "px")


if __name__ == "__main__":
    main()
