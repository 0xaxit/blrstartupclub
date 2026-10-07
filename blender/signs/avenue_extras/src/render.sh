#!/bin/sh
# Render the bilingual barricade / board faces: cd blender/signs/avenue_extras/src && CHROME=<chrome> sh render.sh
CHROME=${CHROME:-"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"}
for spec in bbmp_mesh:1024,512 roadwork_kn:640,400 full_kn:640,420 police_panel:1024,320; do
  id=${spec%%:*}; size=${spec#*:}
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --default-background-color=00000000 \
    --window-size="$size" --screenshot="../ax_$id.png" "file://$PWD/barricades.html#$id" >/dev/null 2>&1
done
# the mesh panel is see-through: Chrome paints the page background white, key it out
python3 - <<'PY'
from PIL import Image
im = Image.open("../ax_bbmp_mesh.png").convert("RGBA")
px = im.load()
for y in range(im.size[1]):
    for x in range(im.size[0]):
        r, g, b, a = px[x, y]
        if r > 245 and g > 245 and b > 245:
            px[x, y] = (0, 0, 0, 0)
im.save("../ax_bbmp_mesh.png")
PY
# dust + scuffs from ax_grime.png (multiplied), then quantise to a small palette for the web budget
python3 - <<'PY'
from PIL import Image, ImageChops
grime = Image.open("../ax_grime.png").convert("RGB")
for n in ("bbmp_mesh", "roadwork_kn", "full_kn", "police_panel"):
    p = f"../ax_{n}.png"
    im = Image.open(p).convert("RGBA")
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)  # ~4 px/cm on a 2 m barricade is plenty
    g = grime.resize(im.size).point(lambda v: min(255, int(v * 1.08)))
    rgb = ImageChops.multiply(im.convert("RGB"), g)
    rgb.putalpha(im.getchannel("A"))
    rgb.quantize(64, method=Image.Quantize.FASTOCTREE).save(p, optimize=True)
PY
