"""Aerial logo textures for the hero buildings (Map-mode readability), from OFFICIAL sources only.

Run on m071 with the system python (Pillow) from the repo's blender/ folder:

    python3 landmarks/_hero_logos.py [--only toit,mtr]

SVG sources are rasterised with headless Chromium through the Playwright copy in
~/indiranagar/flicker (override with PW=<node_modules/playwright>). Outputs go to
blender/signs/<brand>/hero_<variant>.png: trimmed RGBA logos at <= 2048 px, recoloured only
where the brand itself publishes that colourway (white knock-out / single-colour versions).
Nothing here draws lettering: every glyph comes from the brand's own artwork.
"""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

SIGNS = Path(__file__).resolve().parents[1] / "signs"
PW = os.environ.get("PW", str(Path.home() / "indiranagar" / "flicker" / "node_modules" / "playwright"))
MAX_W = 2048

# brand -> list of (output name, source, mode). mode: "keep" (as published), "white" (knock-out of
# a single-colour logo), "hex" recolour of a single-colour logo, "svg:<width>" rasterise.
JOBS = {
    "devfolio": [("hero_logo", "../tex_sign_devfolio.png", "keep")],
    "chumbak": [("hero_logo", "logo_mask.png", "mask:#24304F"), ("hero_logo_white", "logo_mask.png", "mask:#FFFFFF")],
    "mokobara": [("hero_logo_white", "mokobara_white.svg", "svg"), ("hero_logo_dark", "mokobara_dark.svg", "svg")],
    "pixxel": [("hero_logo_white", "pixxel_logo_official.png", "keep"), ("hero_logo_navy", "pixxel_logo_navy.png", "keep")],
    "postman": [("hero_logo", "src/postman-logo-orange.svg", "svg"), ("hero_logo_stacked", "src/postman-logo-orange-stacked.svg", "svg"),
                ("hero_icon", "src/postman-logo-icon-orange.svg", "svg"), ("hero_logo_2021", "src/Postman-logo-orange-2021.svg", "svg")],
    "kinara": [("hero_logo", "kinara-logo-color.svg", "svg"), ("hero_logo_white", "kinara-logo-white.svg", "svg")],
    "toit": [("hero_badge", "logo_color.png", "keep")],
    "mtr": [("hero_logo", "mtr_logo.svg", "svg")],
    "rameshwaram": [("hero_logo", "src/Rameshwaram-Cafe-Logo.svg", "svg"), ("hero_footer", "src/Footer-logo.svg", "svg"),
                    ("hero_logo_png", "tex_logo.png", "keep")],
    "araku": [("hero_logo", "logo_official.png", "keep"), ("hero_logo_white", "logo_official.png", "white")],
    "paperandpie": [("hero_logo", "logo_official.png", "keep"), ("hero_logo_white", "logo_official.png", "white")],
}

RASTER_JS = r"""
const { chromium } = require(process.env.PW);
const jobs = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 2400, height: 2400 }, deviceScaleFactor: 1 });
  for (const j of jobs) {
    const html = j.out + '.html';
    require('fs').writeFileSync(html, `<html><body style="margin:0;background:transparent">
      <img id="i" src="file://${j.src}" style="display:block;width:${j.width}px;height:auto"></body></html>`);
    await page.goto('file://' + html);
    await page.waitForSelector('#i');
    await page.evaluate(() => new Promise(r => { const i = document.getElementById('i'); i.complete ? r() : (i.onload = r); }));
    await page.locator('#i').screenshot({ path: j.out, omitBackground: true });
  }
  await browser.close();
})();
"""


def trim(im, pad_frac=0.02):
    box = im.getchannel("A").getbbox()
    if box:
        im = im.crop(box)
    pad = int(max(im.size) * pad_frac)
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    out.paste(im, (pad, pad))
    return out


def recolour(im, hex_str):
    rgb = tuple(int(hex_str.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    solid = Image.new("RGBA", im.size, (*rgb, 255))
    solid.putalpha(im.getchannel("A"))
    return solid


def from_mask(path, hex_str):
    """A mask traced from the official logo -> RGBA in the brand colour."""
    mask = Image.open(path).convert("L")
    if mask.getpixel((0, 0)) > 127:  # dark glyphs on white: flip to glyph = opaque
        mask = ImageOps.invert(mask)
    rgb = tuple(int(hex_str.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    out = Image.new("RGBA", mask.size, (*rgb, 255))
    out.putalpha(mask)
    return out


def finish(im, out):
    im = trim(im)
    if im.width > MAX_W:
        im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)
    print(f"{out.relative_to(SIGNS)} {im.size}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    only = {s for s in args.only.split(",") if s}
    svg_jobs, post = [], []
    tmp = Path(tempfile.mkdtemp(prefix="hero_logos_"))
    for brand, items in JOBS.items():
        if only and brand not in only:
            continue
        for name, src, mode in items:
            src_path = (SIGNS / brand / src).resolve()
            out = SIGNS / brand / f"{name}.png"
            if mode == "svg":
                raw = tmp / f"{brand}_{name}.png"
                svg_jobs.append({"src": str(src_path), "out": str(raw), "width": 2200})
                post.append((raw, out, "keep"))
            else:
                post.append((src_path, out, mode))
    if svg_jobs:
        jf = tmp / "jobs.json"
        jf.write_text(json.dumps(svg_jobs))
        js = tmp / "raster.cjs"
        js.write_text(RASTER_JS)
        subprocess.run(["node", str(js), str(jf)], check=True, env={**os.environ, "PW": PW})
    for src, out, mode in post:
        if mode.startswith("mask:"):
            im = from_mask(src, mode[5:])
        else:
            im = Image.open(src).convert("RGBA")
            if mode == "white":
                im = recolour(im, "#FFFFFF")
        finish(im, out)


if __name__ == "__main__":
    main()
