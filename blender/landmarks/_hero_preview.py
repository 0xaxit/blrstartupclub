"""Hero preview: build one landmark exactly as district.py places it, render Map + street views.

    flock ~/indiranagar/.gpu.lock ~/opt/blender -b -P blender/landmarks/_hero_preview.py -- \
        --id toit --out ~/indiranagar/work/heroes/toit [--views map,close,street] [--samples 64] \
        [--plate ~/indiranagar/plate/plate_b.json] [--export] [--no-ghibli]

Like kit/preview.py, but the module is built inside kit.at(x, y, rot, scale) from the plate, so
_hero.to_camera() sees the real placement. A ring of generic blocks + the avenue gives context.
Views (all Cycles, AgX):
  map    Map-mode camera (azimuth 0 = from the south, polar 0.64 rad, FOV-22 lens) at --ppm
         pixels per metre (default 2.6 ~ the CoC overview zoom), 512 px: is the brand legible?
  close  same angle framed on the building, 900 px (critic image).
  street eye level (1.7 m) from the far footpath of 100 Feet Road, looking at the storefront.
--export writes <out>/landmark-<id>.glb with district.py's export settings, in world
coordinates, so it can replace web/public/indiranagar/landmark-<id>.glb as-is.
Prints STATS (tris, MB) for the web budget (<= 150k tris, <= 3 MB).
"""

import argparse
import importlib
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from kit import core as kit  # noqa: E402

MAP_POLAR = 0.64
MAP_FOV = 22.0  # degrees, vertical (three.js)


def lens_for(fov_deg, sensor=36.0):
    return sensor / 2 / math.tan(math.radians(fov_deg) / 2)


def context_blocks(cx, cy, rot, fp, seed=7):
    """Generic 2-6 storey blocks round the plot (not in the subject layer)."""
    rng = random.Random(seed)
    r = math.radians(rot)
    fx, fy = math.sin(r), -math.cos(r)  # street front direction
    sx, sy = math.cos(r), math.sin(r)  # along the street
    w, d = fp
    with kit.layer("context"):
        # ground + the avenue in front
        kit.box("pavers", cx - 260, cy - 260, -0.06, cx + 260, cy + 260, 0.0)
        ax, ay = cx + fx * (d / 2 + 24), cy + fy * (d / 2 + 24)
        with kit.at(ax, ay, rot):
            kit.box("asphalt", -260, -11, 0.0, 260, 11, 0.03)
            kit.box("concrete", -260, -0.9, 0.03, 260, 0.9, 0.3)
            for k in range(-40, 41):
                kit.box("marking", k * 6 - 1.5, -5.6, 0.031, k * 6 + 1.5, -5.4, 0.034)
                kit.box("marking", k * 6 - 1.5, 5.4, 0.031, k * 6 + 1.5, 5.6, 0.034)
        mats = ["white_plaster", "cream_plaster", "concrete", "pink_plaster", "ochre_plaster"]
        for i in range(-6, 7):
            for j in range(-3, 6):
                u, v = i * 34.0, j * 34.0 + d / 2
                if abs(u) < w / 2 + 18 and -d / 2 - 40 < v - d / 2 < d / 2 + 18:
                    continue
                if j < 0:
                    continue
                for side in (1, -1):
                    vv = v if side == 1 else -(v + d + 48)
                    bx = cx + sx * u - fx * vv
                    by = cy + sy * u - fy * vv
                    bw, bd = rng.uniform(16, 26), rng.uniform(16, 26)
                    h = rng.choice((7, 10, 13, 16, 20, 24))
                    with kit.at(bx, by, rot + rng.uniform(-3, 3)):
                        kit.box(rng.choice(mats), -bw / 2, -bd / 2, 0, bw / 2, bd / 2, h)
                        kit.box("hero_roof_white" if "hero_roof_white" in kit.MATS else "concrete",
                                -bw / 2 + 0.4, -bd / 2 + 0.4, h, bw / 2 - 0.4, bd / 2 - 0.4, h + 0.2)
                        if rng.random() < 0.5:
                            kit.cyl("sintex_yellow", bw / 4, bd / 4, h, 1.2, 2.0, segs=16)
                    # a street tree
                    tx, ty = bx + fx * (bd / 2 + 4), by + fy * (bd / 2 + 4)
                    kit.cyl("bark", tx, ty, 0, 0.5, 4, segs=6)
                    kit.sphere("hero_leaf", tx, ty, 7.5, rng.uniform(4, 6), segs=10, rings=6, scale=(1, 1, 0.7))


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--id", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--plate", default=str(Path.home() / "indiranagar" / "plate" / "plate_b.json"))
    p.add_argument("--views", default="map,close,street")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--ppm", type=float, default=2.6)
    p.add_argument("--export", action="store_true")
    p.add_argument("--no-ghibli", action="store_true")
    p.add_argument("--no-context", action="store_true")
    args = p.parse_args(argv)

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    plate = json.loads(Path(args.plate).expanduser().read_text())
    lm = next(entry for entry in plate["landmarks"] if entry["id"] == args.id)
    x, y = lm["xy"]
    rot = lm["rot"]
    scale = float(lm.get("scale", 3.0))

    kit.WEB = True
    kit.reset()
    if not args.no_ghibli:
        from props import ghibli

        ghibli.materials(kit, out / "_tex")
    kit.build_base_materials()
    from landmarks import _hero

    _hero.materials(kit)

    mod = importlib.import_module(f"landmarks.{args.id}")
    fp = getattr(mod, "FOOTPRINT", (20.0, 20.0))
    with kit.layer(f"landmark-{args.id}"), kit.at(x, y, rot, scale=scale):
        mod.build(kit)
    if not args.no_context:
        context_blocks(x, y, rot, (fp[0] * scale, fp[1] * scale))

    kit.finalize()
    subject = kit.layer_objects([f"landmark-{args.id}"])
    lo, hi = kit.bounds(subject)
    count, tris = kit.stats(subject)
    glb = out / f"landmark-{args.id}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in subject:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb), export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
        export_image_format="WEBP", export_image_quality=70,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=12, export_draco_normal_quantization=8,
        export_draco_texcoord_quantization=11, export_draco_color_quantization=8,
        export_draco_generic_quantization=10, export_gpu_instances=True,
    )
    mb = glb.stat().st_size / 1e6
    ok = tris <= 150_000 and mb <= 3.0
    print(f"STATS id={args.id} objects={count} tris={tris} glb_mb={mb:.2f} budget={'OK' if ok else 'OVER'} "
          f"height={hi.z:.1f} bounds=({lo.x:.1f},{lo.y:.1f})..({hi.x:.1f},{hi.y:.1f})")
    (out / "stats.json").write_text(json.dumps({"id": args.id, "tris": tris, "mb": round(mb, 2), "objects": count,
                                                "height": round(hi.z, 1), "budget_ok": ok}))

    kit.setup_world(rotation_deg=140)
    centre = (lo + hi) / 2
    views = set(args.views.split(","))
    # Map camera: from the south (world -y), polar 0.64 rad from vertical
    to_cam = Vector((0.0, -math.sin(MAP_POLAR), math.cos(MAP_POLAR)))
    if "map" in views:
        size = 512
        # FOV-22 over an 800 px tall screen => metres per px at distance D; pick D for --ppm
        dist = 800 / (args.ppm * 2 * math.tan(math.radians(MAP_FOV / 2)))
        fov_crop = 2 * math.degrees(math.atan(math.tan(math.radians(MAP_FOV / 2)) * size / 800))
        kit.camera(Vector((centre.x, centre.y, hi.z * 0.4)), to_cam, dist, lens=lens_for(fov_crop))
        kit.render(out / f"{args.id}_map.png", size=size, samples=args.samples, transparent=False)
    if "close" in views:
        radius = max((hi - lo).length / 2, 8.0)
        kit.camera(Vector((centre.x, centre.y, hi.z * 0.45)), to_cam, radius * 2.0 / math.tan(math.radians(14)),
                   lens=lens_for(28))
        kit.render(out / f"{args.id}_close.png", size=900, samples=args.samples, transparent=False)
    if "street" in views:
        r = math.radians(rot)
        fx, fy = math.sin(r), -math.cos(r)
        d = fp[1] * scale
        eye = Vector((x + fx * (d / 2 + 38), y + fy * (d / 2 + 38), 1.7))
        eye += Vector((math.cos(r), math.sin(r), 0)) * (-0.35 * fp[0] * scale)
        target = Vector((x + fx * d / 2, y + fy * d / 2, min(hi.z * 0.4, 14)))
        kit.camera(target, eye - target, (eye - target).length, lens=20)
        kit.render(out / f"{args.id}_street.png", width=1200, height=800, samples=args.samples, transparent=False)
    print(f"DONE hero preview {out}")


main()
