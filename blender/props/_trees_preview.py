"""Temporary lookdev harness: lineup of all tree species/variants (delete when done)."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bpy  # noqa: E402

from kit import core as kit  # noqa: E402
from props import ghibli, trees  # noqa: E402

out = Path.home() / "indiranagar/work/lookdev"
out.mkdir(parents=True, exist_ok=True)
kit.reset()
kit.WEB = True
ghibli.materials(kit, out)
kit.build_base_materials()
trees.materials(kit, out)
with kit.layer("main"):
    kit.box("lawn", -20, -20, -0.1, 130, 70, 0)
    for si, sp in enumerate(trees.SPECIES):
        for v in range(3):
            with kit.layer(f"t_{sp}_{v}"), kit.at(v * 22, si * 12 - 10, 0, scale=0.8):
                trees.build(kit, sp, v)
made = kit.finalize()
for o in made:
    o.data.shade_smooth()
    o.data.set_sharp_from_angle(angle=math.radians(35))
tris = {}
for o in made:
    o.data.calc_loop_triangles()
    tris[o["layer"]] = tris.get(o["layer"], 0) + len(o.data.loop_triangles)
print("TRIS", {k: v for k, v in tris.items() if k.startswith("t_")})
kit.setup_world()
nt = bpy.context.scene.world.node_tree
for node in [n for n in nt.nodes if n.type in ("TEX_ENVIRONMENT", "MAPPING")]:
    nt.nodes.remove(node)
nt.nodes["Background"].inputs["Color"].default_value = kit.srgb("#B9D6F0")
sun = bpy.data.objects["sun"]
sun.rotation_euler = (math.radians(38), 0, math.radians(-60))
sun.data.energy = 4.4
sun.data.color = (1.0, 0.87, 0.7)
kit.camera((22, 25, 3), (0.2, -1.0, 0.6), 95, lens=40)
bpy.context.scene.view_settings.view_transform = "AgX"
bpy.context.scene.view_settings.look = "AgX - Punchy"
kit.render(out / "trees.png", width=1400, height=900, samples=64, transparent=False)
bpy.context.scene.view_settings.look = "AgX - Punchy"
bpy.data.images["Render Result"].save_render(filepath=str(out / "trees_punchy.png"))
