"""Preview harness: build one module on a small ground plot, render it, export its GLB.

    ~/opt/blender -b -P ~/indiranagar/blender/kit/preview.py -- \
        --module landmarks.chumbak --out ~/indiranagar/work/chumbak [--closeup] [--web] \
        [--samples 128] [--size 1000] [--variant NAME] [--assets ~/realistic/assets]

Writes <out>/<name>_preview.png (3/4 front-left view like the reference images),
<out>/<name>_closeup.png with --closeup, <out>/<name>.glb (Draco+WebP) and
<out>/<name>.blend, and prints STATS lines (objects, triangles, GLB size).
"""

import argparse
import importlib
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mathutils import Vector  # noqa: E402

from kit import core as kit  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", required=True, help="e.g. landmarks.chumbak or props.temple")
    parser.add_argument("--out", required=True)
    parser.add_argument("--closeup", action="store_true")
    parser.add_argument("--web", action="store_true", help="web LOD assets (lighter trees)")
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--variant", default=None)
    parser.add_argument("--assets", default=str(kit.ASSETS))
    parser.add_argument("--no-ground", action="store_true")
    args = parser.parse_args(argv)

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    kit.ASSETS = Path(args.assets).expanduser()
    kit.WEB = args.web
    kit.reset()
    kit.build_base_materials()

    module = importlib.import_module(args.module)
    name = args.module.split(".")[-1] + (f"_{args.variant}" if args.variant else "")
    w, d = getattr(module, "FOOTPRINT", (20.0, 20.0))

    if not args.no_ground:
        with kit.layer("ground"):
            pad = 8.0
            kit.box("pavers", -w / 2 - pad, -d / 2 - pad, -0.05, w / 2 + pad, d / 2 + pad, 0.0)
            kit.box("asphalt", -w / 2 - pad - 6, -d / 2 - pad - 7, -0.05, w / 2 + pad + 6, -d / 2 - pad, 0.02)

    build = module.build
    kwargs = {}
    if args.variant and "variant" in inspect.signature(build).parameters:
        kwargs["variant"] = args.variant
    with kit.layer("subject"):
        build(kit, **kwargs)

    kit.finalize()
    subject = kit.layer_objects(["subject"])
    lo, hi = kit.bounds(subject)
    count, tris = kit.stats(subject)
    glb = out / f"{name}.glb"
    kit.export_glb(glb, layers=["subject"])
    print(f"STATS module={args.module} objects={count} tris={tris} glb_mb={glb.stat().st_size / 1e6:.2f} "
          f"bounds=({lo.x:.1f},{lo.y:.1f},{lo.z:.1f})..({hi.x:.1f},{hi.y:.1f},{hi.z:.1f})")

    kit.setup_world()
    centre = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 3.0)
    # front faces −y; reference images look from the front-left, elevated
    kit.camera(centre, Vector((-1.0, -1.25, 0.95)), radius * 3.3, lens=50)
    bpy_file = out / f"{name}.blend"
    import bpy

    bpy.ops.wm.save_as_mainfile(filepath=str(bpy_file))
    kit.render(out / f"{name}_preview.png", size=args.size, samples=args.samples)
    if args.closeup:
        kit.camera(centre + Vector((0, 0, (hi.z - lo.z) * 0.1)), Vector((-0.55, -1.3, 0.45)), radius * 2.1, lens=50)
        kit.render(out / f"{name}_closeup.png", size=args.size, samples=args.samples)
    print(f"DONE preview {out}")


main()
