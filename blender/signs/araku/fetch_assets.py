"""Download the extra CC0 Poly Haven assets and the official ARAKU packaging shots used by landmarks/araku.py.

Run with any Python 3 (no Blender needed):
    python3 blender/signs/araku/fetch_assets.py [--out $POLYHAVEN_DIR] [--work $BLR_WORK_DIR/work/araku]

Poly Haven models / textures land in <out>/models and <out>/textures (same layout as blender/fetch_assets.py).
Product photos from arakucoffee.in's own Shopify catalogue land in <work>/products (then pack_tins.py).
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import blr_paths  # noqa: E402

API = "https://api.polyhaven.com/files/"
RES = "1k"
USER_AGENT = "blrstartupdotclub-asset-fetch/1.0"
SHOP = "https://www.arakucoffee.in/products.json?limit=250"

opener = urllib.request.build_opener()
opener.addheaders = [("User-Agent", USER_AGENT)]
urllib.request.install_opener(opener)

MODELS = ["anthurium_botany_01", "potted_plant_02", "pachira_aquatica_01", "potted_plant_04"]
TEXTURES = {"granite_tile_02": ["Diffuse", "nor_gl", "Rough"], "granite_tile": ["Diffuse", "nor_gl", "Rough"]}


def fetch_json(url):
    with opener.open(url) as resp:
        return json.load(resp)


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return
    urllib.request.urlretrieve(url, dest)
    print("  ", dest.name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(blr_paths.POLYHAVEN_DIR))
    parser.add_argument("--work", default=str(blr_paths.SCRATCH_DIR / "araku"))
    args = parser.parse_args()
    out = Path(args.out).expanduser()
    work = Path(args.work).expanduser()
    for model in MODELS:
        print("model", model)
        entry = fetch_json(API + model)["gltf"][RES]["gltf"]
        base = out / "models" / model
        download(entry["url"], base / f"{model}.gltf")
        for rel, info in entry["include"].items():
            download(info["url"], base / rel)
    for tex, maps in TEXTURES.items():
        print("texture", tex)
        files = fetch_json(API + tex)
        for key in maps:
            download(files[key][RES]["jpg"]["url"], out / "textures" / tex / f"{key.lower()}.jpg")
    products = fetch_json(SHOP)["products"]
    listing = []
    for p in products:
        if not p.get("images"):
            continue
        img = p["images"][0]["src"].split("?")[0]
        dest = work / "products" / f"{p['handle']}{Path(img).suffix}"
        try:
            download(img, dest)
        except OSError as exc:
            print("skip", p["handle"], exc)
            continue
        listing.append({"handle": p["handle"], "title": p["title"], "type": p.get("product_type"), "src": img})
    (work / "products" / "listing.json").write_text(json.dumps(listing, indent=1))
    print("products", len(listing))


main()
