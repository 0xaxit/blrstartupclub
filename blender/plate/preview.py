"""2D check of a plate JSON at plate scale (1 px = 0.5 m). System python3 + PIL, no shapely.

    python3 blender/plate/preview.py $BLR_WORK_DIR/plate/plate_b.json out.png
"""

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

M_PER_PX = 0.5
LANDMARK_PAD = 3.0


def rect(cx, cy, rot, w, d):
    t = math.radians(rot)
    ca, sa = math.cos(t), math.sin(t)
    return [(cx + ca * u - sa * v, cy + sa * u + ca * v) for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]


def main():
    data = json.loads(Path(sys.argv[1]).expanduser().read_text())
    ext = data["extent"]
    size = int(round((ext["xmax"] - ext["xmin"]) / M_PER_PX))
    img = Image.new("RGB", (size, size), "#D6CDBA")
    dr = ImageDraw.Draw(img)

    def px(p):
        return ((p[0] - ext["xmin"]) / M_PER_PX, (ext["ymax"] - p[1]) / M_PER_PX)

    for w in data["water"]:
        dr.polygon([px(p) for p in w["ring"]], fill="#A9CBDC")
    for p in data["parks"]:
        dr.polygon([px(q) for q in p["ring"]], fill="#BFC7AB")
    for r in data["roads"]:
        dr.line([px(p) for p in r["pts"]], fill="#7C7B75", width=max(1, int(r["width"] / M_PER_PX)), joint="curve")
    for ln in data["metro"]["lines"]:
        dr.line([px(p) for p in ln], fill="#7A4FA8", width=9)
    colors = {2: "#F6F3EC", 3: "#F0E3C2", 4: "#F2DA8A", 5: "#F3CFB0", 6: "#E0A080"}
    for b in data["buildings"]:
        fill = "#4FA3A0" if b.get("type") == "commercial_frontage" else colors.get(b["levels"], "#ccc")
        dr.polygon([px(p) for p in b["ring"]], fill=fill, outline="#8a8070")
    for t in data["hints"]["trees"]:
        x, y = px(t)
        dr.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#5E8A3A")
    for s in data["metro"]["stations"]:
        dr.polygon([px(p) for p in rect(s["xy"][0], s["xy"][1], s["heading"], 130, 24)], outline="#7A4FA8", width=3)
    for t in data["temples"]:
        dr.polygon([px(p) for p in t["ring"]], fill="#E0762B")
    for x, y in data["hints"]["signals"]:
        x, y = px((x, y))
        dr.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#D03030")
    for b in data["hints"]["bus_stops"]:
        x, y = px(b["xy"])
        dr.rectangle((x - 4, y - 4, x + 4, y + 4), fill="#2F6FB8")
    for lm in data["landmarks"]:
        if lm.get("zone"):
            dr.polygon([px(p) for p in lm["zone"]], outline="#E020C0", width=2)
        w, d = ((v - 2 * LANDMARK_PAD) * lm.get("scale", 1.0) for v in lm["plot"])
        dr.polygon([px(p) for p in rect(lm["xy"][0], lm["xy"][1], lm["rot"], w, d)], fill="#E020C0")
        r = math.radians(lm["rot"])
        c = px(lm["xy"])
        f = px((lm["xy"][0] + math.sin(r) * 14, lm["xy"][1] - math.cos(r) * 14))
        dr.line([c, f], fill="#000", width=3)
        dr.text((c[0] + 14, c[1] - 6), lm["id"], fill="#000")
        if lm.get("plate_px"):
            tx, ty = lm["plate_px"]
            dr.ellipse((tx - 7, ty - 7, tx + 7, ty + 7), outline="#000", width=2)
    img.save(Path(sys.argv[2]).expanduser())
    print(f"preview {sys.argv[2]}")


if __name__ == "__main__":
    main()
