"""Download the CC0 Poly Haven assets used by the landmark and prop modules.

Run with any Python 3 (no Blender needed):
    python3 blender/fetch_assets.py [--out DIR]     # default: $POLYHAVEN_DIR, else $BLR_WORK_DIR/assets
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blr_paths  # noqa: E402

API = "https://api.polyhaven.com/files/"
RES = "1k"
USER_AGENT = "blrstartupdotclub-asset-fetch/1.0"

opener = urllib.request.build_opener()
opener.addheaders = [("User-Agent", USER_AGENT)]
urllib.request.install_opener(opener)

MODELS = [
    "fern_02",
    "calathea_orbifolia_01",
    "shrub_03",
    "shrub_02",
    "jacaranda_tree",
    "cement_bag",
]

# texture id -> maps to fetch (Poly Haven map keys)
TEXTURES = {
    "painted_plaster_wall": ["Diffuse", "nor_gl", "Rough"],
    "plastered_wall_02": ["Diffuse", "nor_gl", "Rough"],
    "brushed_concrete": ["Diffuse", "nor_gl", "Rough"],
    "asphalt_02": ["Diffuse", "nor_gl", "Rough"],
    "concrete_pavers": ["Diffuse", "nor_gl", "Rough"],
    "brown_planks_05": ["Diffuse", "nor_gl", "Rough"],
    "clay_roof_tiles": ["Diffuse", "nor_gl", "Rough"],
    "leafy_grass": ["Diffuse", "nor_gl", "Rough"],
    "red_bricks_04": ["Diffuse", "nor_gl", "Rough"],
    "red_brick_03": ["Diffuse", "nor_gl", "Rough"],
    "concrete_floor_worn_001": ["Diffuse", "nor_gl", "Rough"],
    "coast_sand_01": ["Diffuse", "nor_gl", "Rough"],
    "gravel_floor": ["Diffuse", "nor_gl", "Rough"],
    "corrugated_iron_02": ["Diffuse", "nor_gl", "Rough"],
    "rusty_corrugated_iron": ["Diffuse", "nor_gl", "Rough"],
    "plywood": ["Diffuse", "nor_gl", "Rough"],
    "dry_ground_01": ["Diffuse", "nor_gl", "Rough"],
    "brown_mud_02": ["Diffuse", "nor_gl", "Rough"],
    "worn_asphalt": ["Diffuse", "nor_gl", "Rough"],
}

HDRIS = {"kloofendal_48d_partly_cloudy_puresky": ["2k", "1k"]}


def fetch_json(asset_id):
    with opener.open(API + asset_id) as resp:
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
    out = Path(parser.parse_args().out).expanduser()

    for model in MODELS:
        print("model", model)
        entry = fetch_json(model)["gltf"][RES]["gltf"]
        base = out / "models" / model
        download(entry["url"], base / f"{model}.gltf")
        for rel, info in entry["include"].items():
            download(info["url"], base / rel)

    for tex, maps in TEXTURES.items():
        print("texture", tex)
        files = fetch_json(tex)
        for key in maps:
            info = files[key][RES]["jpg"]
            download(info["url"], out / "textures" / tex / f"{key.lower()}.jpg")

    for hdri, sizes in HDRIS.items():
        print("hdri", hdri)
        files = fetch_json(hdri)["hdri"]
        for size in sizes:
            download(files[size]["hdr"]["url"], out / "hdri" / f"{hdri}_{size}.hdr")


main()
