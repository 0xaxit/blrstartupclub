"""Fetch the Indiranagar OpenStreetMap extract from Overpass.

Plain Python 3 (no Blender):
    python3 blender/osm/fetch.py [--out $BLR_WORK_DIR/osm/raw.json] [--refresh]

The cached raw.json is reused unless --refresh is passed.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blr_paths  # noqa: E402


BBOX = (12.966, 77.634, 12.988, 77.650)  # south, west, north, east
USER_AGENT = "blrstartupdotclub-map/1.0"
MIRRORS = (
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
ROUNDS = 3
TIMEOUT_S = 180
BACKOFF_S = 8


def build_query(bbox: tuple[float, float, float, float]) -> str:
    b = ",".join(f"{v}" for v in bbox)
    return f"""[out:json][timeout:{TIMEOUT_S}];
(
  way["highway"]({b});
  way["building"]({b});
  relation["building"]({b});
  way["natural"="water"]({b});
  relation["natural"="water"]({b});
  way["water"]({b});
  relation["water"]({b});
  way["waterway"]({b});
  way["leisure"~"^(park|garden|playground)$"]({b});
  relation["leisure"~"^(park|garden|playground)$"]({b});
  way["railway"]({b});
  node["railway"~"^(station|stop|halt)$"]({b});
  node["public_transport"="station"]({b});
  nwr["amenity"="place_of_worship"]({b});
  node["natural"="tree"]({b});
  nwr["amenity"~"^(cafe|fast_food|restaurant)$"]({b});
  node["highway"~"^(bus_stop|traffic_signals)$"]({b});
);
out geom;"""


def fetch(query: str) -> dict:
    body = urllib.parse.urlencode({"data": query}).encode()
    last_error = None
    for attempt in range(ROUNDS):
        for url in MIRRORS:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
            try:
                print(f"fetch {url} (round {attempt + 1})", flush=True)
                with urllib.request.urlopen(req, timeout=TIMEOUT_S + 30) as resp:
                    raw = resp.read()
                data = json.loads(raw)
                if not isinstance(data.get("elements"), list) or not data["elements"]:
                    raise ValueError("response has no elements array")
                print(f"  ok: {len(data['elements'])} elements, {len(raw) / 1e6:.1f} MB")
                return data
            except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
                last_error = exc
                print(f"  failed: {exc}", flush=True)
        time.sleep(BACKOFF_S * (attempt + 1))
    raise RuntimeError(f"all Overpass mirrors failed: {last_error}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(blr_paths.OSM_DIR / "raw.json"))
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    out = Path(args.out).expanduser()
    if out.exists() and not args.refresh:
        print(f"cached: {out} ({out.stat().st_size / 1e6:.1f} MB); pass --refresh to refetch")
        return
    data = fetch(build_query(BBOX))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
