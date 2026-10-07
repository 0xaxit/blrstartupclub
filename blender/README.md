# Blender pipeline: Indiranagar 3D map

Heavy work (Blender builds, Cycles renders, GLB export, OSM/plate processing, asset downloads) runs on the Linux box **m071** (RTX 3090, 60 GB RAM). Blender 5.2.2 is at `~/opt/blender`. Run the commands below directly on m071, or use `ssh -o BatchMode=yes m071 '...'` from another machine. The source tree on m071 is `~/indiranagar/blender/`; Poly Haven assets are in `~/realistic/assets`.

```bash
rsync -az --exclude __pycache__ blender/ m071:~/indiranagar/blender/  # only from another machine
```

## Directory map

```
blender/
  district.py        composes the map from a plate/OSM JSON + modules; layered GLB export; renders; critic stills
  kit/               core.py (materials, geometry, layers, finalize/export/render), parts.py, preview.py
  plate/             plate_b.py (Paper SVG -> district.json), export_colliders.py, preview.py, plate_b_plan.svg
  osm/               fetch.py (Overpass), project.py (lat/lon -> local metres); alternative to the plate
  landmarks/         six hero offices plus five playable hotspots (see below)
  characters/        six rigged player models, portraits, and animation retargeting
  props/             district and 100 Feet Road props (below)
  signs/             sign, logo and texture sources: signs/<module>/ (HTML + .mjs atlas/texture generators, SVGs, PNGs)
  fetch_assets.py    CC0 Poly Haven downloads
```

World frame: metres, x = east, y = north, z up, origin lat 12.9770 lon 77.6415. The web export is Y-up (`x = east, z = -north`).

## Build on m071 (end to end)

1. **Plate** (default; no Blender). Reads the SVG plan (800 x 800 m) and writes the district JSON: `python3 ~/indiranagar/blender/plate/plate_b.py [--svg S] [--out ~/indiranagar/plate/plate_b.json] [--preview P]`. Check it in 2D with `python3 blender/plate/preview.py plate_b.json out.png`. _OSM alternative:_ `python3 blender/osm/fetch.py [--out raw.json] [--refresh]`, then `python3 blender/osm/project.py [--raw ..] [--out ~/indiranagar/osm/district.json]`.
2. **District build + web export.** Needs `shapely` (in `~/indiranagar/pylib`, added to `sys.path` automatically):

   ```bash
   B=~/opt/blender; D=~/indiranagar/blender/district.py
   flock ~/indiranagar/.heavy.lock $B -b --python $D -- --osm ~/indiranagar/plate/plate_b.json --out ~/indiranagar/out_plate --work ~/indiranagar/work/district --web
   ```

   Flags (defaults in brackets): `--osm` [`~/indiranagar/osm/district.json`], `--out` [`~/indiranagar/out`], `--work` [`~/indiranagar/work/district`], `--web` (web LOD, writes GLBs + manifest), `--render none|top|hero|close|street|critic|all` (comma list; `all` = top,hero,close,street), `--critic-out` [`<work>/critic`], `--critic-samples` [160], `--crop x0,y0,x1,y1` (metres, for fast iteration), `--landmark-scale` [3.0], `--samples` [192], `--size` [2000], `--save-blend`. Writes to `--out`: `district.glb`, `props.glb`, `avenue.glb`, `landmark-<id>.glb` (one per landmark), `manifest.json`, `avenue_colliders.json`; to `--work`: `export_stats.json`, `district_log.txt`, renders.

3. **Colliders** (plain Python, no Blender), run after step 2 so the avenue colliders merge in: `python3 ~/indiranagar/blender/plate/export_colliders.py [--plate ~/indiranagar/plate/plate_b.json] [--out ~/indiranagar/out_plate/colliders.json]`. It also writes the per-office Explore spawns.
4. **Install** (on m071, from `~/indiranagar/web`): copy `~/indiranagar/out_plate/*.{glb,json}` to `public/indiranagar/`. Landmark stills come from `kit/preview.py`; convert each to `render-<id>.webp` (`cwebp -q 85`) before copying. Then run `node scripts/upload-assets.mjs` to publish to Cloudflare R2.

Export layers: `district` (ground, roads, buildings, water, parks, metro), `props` (street life, temples, street trees), `avenue` (100 Feet Road frontages and dressing), `landmark-<id>`. Eager = district + props + avenue; landmarks load lazily.

## Playable hotspots

The five hotspot modules are `landmarks/toit.py`, `mtr.py`, `rameshwaram.py`, `araku.py`, and `paperandpie.py`. The plate places them on 100 Feet Road; `district.py` exports one `landmark-<id>.glb` per site and adds a separate `hotspots` array to `manifest.json`. The game uses each entry's `entrance` and `radius` for its E interaction. Rebuild the plate, district, colliders, and lanes together after moving an entrance or road. The current plate simplifies real geography: ARAKU fronts the avenue in game although its real frontage is on 12th Main.

Sign assets live under `signs/<hotspot>/`. Full district builds must hold `~/indiranagar/.heavy.lock`; Cycles renders must hold `~/indiranagar/.gpu.lock`.

## Moving vehicles, walkers, and lanes

`props/export_vehicles.py` makes the runtime `vehicles.glb` templates (autos, cars, scooters, bikes, buses, walkers, dogs, and a cow) and `lanes.json`. These are separate from the static parked props in the district export. Lane positions use web coordinates (`x` east, `z` negative north) and left-side driving; the graph also contains junctions, signals, bus stops, and footpath walks.

```bash
cd ~/indiranagar
BP=~/opt/blender-5.2.2-linux-x64/5.2/python/bin/python3.13
$BP blender/props/export_vehicles.py lanes --plate ~/indiranagar/plate/plate_b.json --out ~/indiranagar/out_traffic/lanes.json
python3 blender/props/export_vehicles.py preview ~/indiranagar/out_traffic/lanes.json ~/indiranagar/out_traffic/lanes.png
~/opt/blender -b --python blender/props/export_vehicles.py -- vehicles --out ~/indiranagar/out_traffic/vehicles.glb
cp ~/indiranagar/out_traffic/{lanes.json,vehicles.glb} ~/indiranagar/web/public/indiranagar/
```

Regenerate lanes whenever `plate_b.json` changes. The vehicle export only needs rerunning when the templates change.

## Playable characters

`characters/specs.py` defines the six picks: `techie`, `corporate`, `collegegirl`, `collegeguy`, `swiggy`, and `uncle`. `characters/build.py` creates each rigged GLB with `idle`, `walk`, `run`, and `jump` clips and a matching portrait; `retarget.py` applies the shared skeleton and mocap clips. Build one character at a time on m071:

```bash
flock ~/indiranagar/.gpu.lock ~/opt/blender -b --python ~/indiranagar/blender/characters/build.py -- --id techie --out ~/indiranagar/chars/out --work ~/indiranagar/chars/work --render portrait
cp ~/indiranagar/chars/out/techie.glb ~/indiranagar/web/public/indiranagar/characters/
```

Repeat with each ID. Install the generated `.webp` portraits from the character output too.

**Web budgets.** Eager GLBs (district + props + avenue) <= **16 MB** total: district.py logs `eager GLBs ... MB`, check it every build. Per landmark <= 150k triangles and <= 3 MB. Texture caps: district 1024 px, avenue 1024, props 512. Trees are <= 2.9k triangles each (bushes <= 0.7k); `kit.WEB = True` under `--web` enables tree LODs.

## Landmark and prop preview

```bash
ssh -o BatchMode=yes m071 'cd ~/indiranagar && ~/opt/blender -b -P blender/kit/preview.py -- \
  --module landmarks.chumbak --out ~/indiranagar/work/chumbak --closeup --size 1000 --samples 96'
```

Also `--web`, `--variant NAME`, `--assets DIR`. Writes `<name>_preview.png`, `_closeup.png`, `<name>.glb`, `.blend` and prints `STATS` (objects, triangles, GLB MB, bounds). Props with variants (`avenue_dressing`, `people_vehicles`, `trees`, `frontage`) are previewed the same way with `--module props.<name> --variant showcase|lineup|...`.

## Module contract

```python
FOOTPRINT = (w, d)            # landmarks: metres at 1x, plot incl. forecourt
def build(kit, variant=None): ...
```

- **Frame.** Local metres: origin at plot centre, ground z = 0, street front toward -y, x right. District places you via `with kit.layer(...), kit.at(x, y, rot_deg): build(kit)`. Never assume world position.
- **Helpers.** Only `kit` helpers (so transform and layer stacks apply): `box obox cyl cone sphere segment extrude_polygon polygon band mesh_object decal flat_decal place`, `kit.parts.*`, `kit.rng` (or your own seeded `random.Random`) so builds are deterministic. No `bpy.ops` in build code.
- **Materials.** `kit.build_base_materials()` names, or `kit.flat(...)` / `kit.textured(...)`; both idempotent by name. Prefix new names with the module (`chumbak_coral`).
- **Landmark registration.** `district.LANDMARK_INFO` (name, tagline) and `plate_b.LANDMARKS` (px spot + footprint) plus its office order along the avenue.

## Props modules

| Module | Purpose and main API |
| --- | --- |
| `avenue.py` | 100 Feet Road cross-section: `build_avenue(kit, polyline, carriage_w, median_w, foot_w, seed, junctions, driveways)` |
| `frontage.py` | shop street wall: `build_frontage(kit, w, d, floors, style, seed)`; styles glass_box, acp_showroom, converted_bungalow, mixed_commercial, rooftop_billboard |
| `avenue_dressing.py` | trees (`rain_tree gulmohar tabebuia_pink tall_tree palm`), `plant_trees`, `street_light`, `cable_pole`, `cable_span`, `bus_shelter`, `direction_sign`, `traffic_signal`, `bollards`, `pedestrian`, `dress_avenue` |
| `avenue_extras.py` | foot-over-bridge, extra cable spans, barricades, food stalls, valet stands: `plan_fob(ctx)`, `build_extras(kit, ctx)` |
| `people_vehicles.py` | `person(seed, pose)`, `scooter`, `motorcycle`, `auto_rickshaw`, `car(body)`, `bus`; vertex-coloured, web-light |
| `trees.py` | district trees: `materials(kit, work)`, `SPECIES` (rain neem mango honge gulmohar tabebuia coconut areca bougain shrub), `build(kit, species, variant)` |
| `ghibli.py` | painted pastel materials: `materials(kit, work)` |
| `park.py` | BBMP park fitted to a polygon: `build(kit, ring=, name=, gate_toward=, tree=)` |
| `temple.py` | Dravidian temple: `build(kit, variant="small"\|"medium"\|"large")` (`"medium:7"` seeds) |
| `street_life.py` | stalls, potholes, trash, vehicles, BMTC bus, pink tree: `tea_stall coconut_cart dosa_stall flower_seller pothole trash_pile bmtc_bus ...` |
| `construction.py` | `half_built(kit)`, `metro_pillar_site(kit)` |

`props/_trees_preview.py` is a temporary lookdev harness.

## Ghibli material conventions

- Call `ghibli.materials(kit, work)` **before** `kit.build_base_materials()`: same-name materials win, so stylised "concrete", "asphalt", "grass" etc. replace the photographic sets everywhere. Brand materials (module-prefixed) are untouched.
- glTF-clean: base colour (painted texture x tint), **roughness 0.8-1.0** for plasters, ground and roofs (glass 0.35-0.4, metals 0.6-0.7), **metallic 0**, no normal maps.
- **Foliage naming.** `components/indiranagar/toon-materials.ts` picks its shader by material name. Foliage (wrapped light) matches `/leaf|fern|shrub|calathea|orbifolia|hyacinth|reed|foliage|canopy/`; unlit-ish "flat" (signs/logos hold brand colour) matches `/^img_|logo|sign|neon|board/`; `water`/`puddle` get water. Name new leaf materials with `leaf` (e.g. `avenue_rain_leaf`) and sign faces with `sign`, or they render as plain surfaces.
- **Vertex-colour trees.** Every tree is a bark skeleton plus alpha-cut leaf-spray cards; the painted light lives in glTF `COLOR_0`, the leaf texture is near white so vertex colour carries hue. Keep `vertexColors` on export; do not bake tone into the texture.

## 100 Feet Road avenue system

Plate: `plate_b.py` makes the widest N-S road the avenue (22 m kerb to kerb, 1.8 m median, 4 m footpaths; road fields `median_w`, `foot_w`, top-level `avenue`), lines it with the six hero offices (alternating sides, 4-6 m forecourt) and fills gaps with `commercial_frontage` lots. Build (`district.py`): `plan_avenue` -> `build_avenue_road` (`props/avenue.py`; footpath kerb 0.18 m, median 0.30 m) -> `build_frontages` -> `dress_avenue_life` (`avenue_dressing`, `people_vehicles`) -> `build_avenue_extras` (`avenue_extras`). Everything sits in the `avenue` layer and is indexed by chainage `s` along the filleted centreline, `t` = lateral offset (t > 0 left/east). Outputs: `avenue.glb`, the `manifest.json` `avenue` block (polyline, offsets, levels, office spawns) and `avenue_colliders.json`, merged by `export_colliders.py`. Side-street footpaths meet the avenue flush (`FOOT_Z`). Signs on the avenue are fictional (shop list in `signs/frontage/shops.json`, atlases via `cd blender/signs/frontage && CHROME=<chrome> node atlas.mjs`); only the six hero offices carry real brand logos.

## Blind-critic workflow

Goal: judge the render against real photos of 100 Feet Road without bias, iterate to AAA.

1. **Render pinned stills.** `--render critic` (needs the avenue, i.e. a plate with `avenue`) renders the five `CRITIC_PINS` cameras (`crit_02 crit_26 crit_09 crit_03 crit_14`: midday, overcast, overcast, golden, night; obstacles on a pin are logged, `clear=True` hides traffic in the corridor). Cameras are fixed constants, so views do not drift as props change:

   ```bash
   $B -b --python $D -- --osm ~/indiranagar/plate/plate_b.json --web --render critic --critic-out ~/indiranagar/work/critic --critic-samples 160
   ```

2. **References.** Real photos `ref_NN.jpg` live in the session scratchpad at `.../scratchpad/100ft/refs/`, with the art brief at `.../scratchpad/100ft/brief.md`. **This is local, not in the repo**; on a fresh machine collect new references and re-pin cameras. Each still is metered to its reference's median luminance (`METER`).
3. **Randomised A/B.** For each pair, randomly assign render and reference to A/B, write the key to a file outside the critic's reach (e.g. `blind/rN_key.json`), strip filenames and metadata.
4. **Fresh critic.** Give only the two images to a new critic agent (no history), ask which is real and to list concrete differences, harshly. Fix the top defects in the modules, rebuild, repeat with a new fresh critic until it cannot pick the render.

## Logos and signs

Every office or shop sign uses the **official** logo, fetched from the brand's site, press kit or a brand-asset repo (public-domain Wikimedia for BMTC and Namma Metro). Never approximate a brand with generic text. If the official asset or font is unavailable or commercially licensed, say so and name the stand-in. Render sign faces to PNG with alpha (HTML -> headless Chrome via playwright, `signs/<brand>/*.mjs`, run with `CHROME=<chrome>`) into `blender/signs/<brand>/`, mount with `kit.decal(kit.sign("file.png", "<brand>"), ...)`. For stand-off 3D letters trace the SVG on m071 (e.g. `signs/chumbak/trace_logo.py`, `make_logo3d.py`; `signs/mokobara/prep_logo.py`).

## Adding a landmark

1. Fetch the official logo and any font; put sources in `blender/signs/<id>/`.
2. Write `blender/landmarks/<id>.py` with `FOOTPRINT` and `build(kit)`; preview with `kit/preview.py` until it meets the budget.
3. Register it: `LANDMARK_INFO` in `district.py`; `LANDMARKS` (and avenue order) in `plate/plate_b.py`.
4. Rebuild the plate, district, colliders, then install (see Build). Check the `landmark-<id>.glb` size.

## Adding a prop

1. Create `blender/props/<name>.py` following the module contract (docstring with frame, API and budgets; seeded RNG; ghibli-compatible materials with foliage/sign names as above).
2. Add textures under `blender/signs/<name>/` with a generator script.
3. Wire it in `district.py` (a `sb_*` source or a `dress_*`/`build_*` step) inside the right layer, preview it, then run a full `--web` build and check the eager MB.
