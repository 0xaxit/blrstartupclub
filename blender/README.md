# Blender pipeline: Indiranagar 3D map

Python sources that build the Bengaluru / Indiranagar map and the playable characters: a plate (or OpenStreetMap extract) goes through `district.py` into layered GLBs, plus lane graphs, colliders, vehicle templates and rigged characters for the web viewer in the repo root. Everything here is a script; nothing is an add-on.

## Requirements

| What | Needed for |
| --- | --- |
| **Blender 5.2** (Linux build tested; Cycles needs a GPU for renders) | `district.py`, `kit/preview.py`, landmark/prop modules, `props/export_vehicles.py vehicles`, `signs/*/` prep scripts that say "in Blender", all characters |
| **MPFB 2** (MakeHuman for Blender, installed as a Blender extension) plus the `makehuman_system_assets` pack | `characters/` (the MakeHuman pipeline). Not needed for `characters2/`. |
| **Python 3.10+** with `shapely`, `numpy`, `Pillow` | plate, colliders, lanes, preview tools. `shapely` must be importable by `district.py` inside Blender: install it into `$BLR_PYLIB` (below). |
| `vtracer`, `fonttools`, `scipy`, `opencv-python-headless`, `mapbox-earcut` | only the logo and texture prep scripts under `signs/` (each script's docstring says which) |
| **Node.js** and `playwright` with a Chromium | sign-face generators (`signs/*/*.mjs`, `landmarks/_hero_logos.py`) |
| **KTX-Software** (`toktx` 4.x on `PATH`), `cwebp` | optional post-processing of the exported GLBs: `scripts/glb/optimize-glb.mjs --ktx ...` (outside `blender/`) converts textures to KTX2 for the viewer's `KTX2Loader`; `cwebp` makes the landmark stills. No script inside `blender/` calls them. |

Heavy builds (district export, Cycles renders, GLB export) want a Linux machine with a recent NVIDIA GPU, plenty of RAM and fast CPU cores; smaller `--crop` builds work on a laptop. Use [Blender's own downloads](https://www.blender.org/download/) and unpack it anywhere.

## Configuration: environment variables

All machine-specific locations come from environment variables (read in `blr_paths.py`, which has the full table). Nothing is hard-coded, and every variable is optional.

| Variable | Meaning | Default |
| --- | --- | --- |
| `BLR_WORK_DIR` | Root for everything generated or downloaded (`osm/`, `plate/`, `out/`, `out_plate/`, `out_traffic/`, `work/<module>/`) | `~/blr-work` |
| `BLENDER_BIN` | The Blender executable (a symlink is fine) | `blender` on `PATH` |
| `POLYHAVEN_DIR` | Poly Haven CC0 models, textures and HDRI (see below) | `$BLR_WORK_DIR/assets` |
| `BLR_PYLIB` | Extra site-packages directory appended to `sys.path` (holds `shapely` built for Blender's Python) | `$BLR_WORK_DIR/pylib` |
| `BLR_CHARS_DIR` | Inputs and outputs of the MakeHuman character pipeline (`pylib/`, `dl/bvh/`, `logos/`, `hdri/`, `refs/`, `out/`, `work/`) | `$BLR_WORK_DIR/chars` |
| `BLR_CHARS2_DIR` | Same, for the AI-mesh character pipeline (`out/`, `<id>/`, `anim/`, ...) | `$BLR_WORK_DIR/chars2` |
| `PW` | Path to `node_modules/playwright` for `landmarks/_hero_logos.py` | `$BLR_WORK_DIR/node_modules/playwright` |
| `CHROME` | Chromium/Chrome binary for the `signs/*/*.mjs` generators (some fall back to Playwright's own) | unset |

Once, in your shell (the snippets below use these names; `BLENDER_PY` is only a convenience for the docs, no script reads it):

```bash
export BLR_WORK_DIR=~/blr-work
export BLENDER_BIN=~/opt/blender/blender           # wherever you unpacked Blender
export BLENDER_PY=~/opt/blender/5.2/python/bin/python3.13   # Blender's bundled Python
export POLYHAVEN_DIR=$BLR_WORK_DIR/assets
mkdir -p "$BLR_WORK_DIR"
```

`shapely` has to match Blender's Python, so install it with that interpreter:

```bash
"$BLENDER_PY" -m ensurepip
"$BLENDER_PY" -m pip install --target "$BLR_PYLIB" shapely numpy pillow
```

(`pip install --target` for `vtracer`, `fonttools` etc. into the same directory covers the sign prep scripts.) The plain-Python tools `plate/plate_b.py` and `plate/export_colliders.py` pick `$BLR_PYLIB` up automatically and, when the system Python cannot import it, re-run themselves under Blender's bundled Python found next to `$BLENDER_BIN`.

On a machine shared between jobs, wrap heavy runs in `flock "$BLR_WORK_DIR/.heavy.lock" ...` (district builds) or `.gpu.lock` (Cycles renders) so they do not fight over RAM or the GPU. The scripts do not take locks themselves.

## Get the CC0 assets (Poly Haven)

The landmark and prop modules use Poly Haven models, PBR textures and one HDRI (all CC0). They are not in the repo:

```bash
python3 blender/fetch_assets.py                  # writes to $POLYHAVEN_DIR (or --out DIR)
python3 blender/signs/araku/fetch_assets.py      # extra Poly Haven items + ARAKU's own product shots
```

Layout: `$POLYHAVEN_DIR/models/<asset>/<asset>.gltf`, `textures/<id>/{diffuse,nor_gl,rough}.jpg`, `hdri/<name>_<2k|1k>.hdr`. The scripts skip files that already exist.

## Directory map

```
blender/
  blr_paths.py       environment-variable configuration (see above)
  district.py        composes the map from a plate/OSM JSON + modules; layered GLB export; renders; critic stills
  kit/               core.py (materials, geometry, layers, finalize/export/render), parts.py, preview.py
  plate/             plate_b.py (SVG plan -> district.json), export_colliders.py, preview.py, plate_b_plan.svg
  osm/               fetch.py (Overpass), project.py (lat/lon -> local metres); alternative to the plate
  landmarks/         six hero offices plus five playable hotspots (see below); _hero_logos.py makes the aerial logo PNGs
  characters/        MakeHuman pipeline: build.py, specs.py (six picks), hair.py, mh.py, retarget.py (shared mocap retarget)
  characters2/       AI-mesh pipeline: build2.py + per-character wrappers (<id>_build.py), chars.py specs, upgrade/ passes
  props/             district and 100 Feet Road props (below)
  signs/             sign, logo and texture sources: signs/<module>/ (HTML + .mjs generators, SVGs, PNGs, prep scripts)
  fetch_assets.py    CC0 Poly Haven downloads
```

World frame: metres, x = east, y = north, z up, origin lat 12.9770 lon 77.6415. The web export is Y-up (`x = east, z = -north`).

## Build the map end to end

Commands run from the repo root. Replace `blender` in paths if you run from elsewhere.

1. **Plate** (default; no Blender). Reads the SVG plan (800 x 800 m) and writes the district JSON:

   ```bash
   python3 blender/plate/plate_b.py [--svg S] [--out $BLR_WORK_DIR/plate/plate_b.json] [--preview P]
   python3 blender/plate/preview.py $BLR_WORK_DIR/plate/plate_b.json out.png      # 2D check
   ```

   _OSM alternative:_ `python3 blender/osm/fetch.py [--out raw.json] [--refresh]`, then `python3 blender/osm/project.py [--raw ..] [--out $BLR_WORK_DIR/osm/district.json]`.

2. **District build + web export.**

   ```bash
   "$BLENDER_BIN" -b --python blender/district.py -- \
       --osm "$BLR_WORK_DIR/plate/plate_b.json" --out "$BLR_WORK_DIR/out_plate" --web
   ```

   Flags (defaults in brackets): `--osm` [`$BLR_WORK_DIR/osm/district.json`], `--out` [`$BLR_WORK_DIR/out`], `--work` [`$BLR_WORK_DIR/work/district`], `--web` (web LOD, writes GLBs + manifest), `--render none|top|hero|close|street|critic|all` (comma list; `all` = top,hero,close,street), `--critic-out` [`<work>/critic`], `--critic-samples` [160], `--crop=x0,y0,x1,y1` (metres, for fast iteration), `--landmark-scale` [3.0], `--samples` [192], `--size` [2000], `--save-blend`. Writes to `--out`: `district.glb`, `props.glb`, `avenue.glb`, `landmark-<id>.glb` (one per landmark), `manifest.json`, `avenue_colliders.json`; to `--work`: `export_stats.json`, `district_log.txt`, renders.

   For a quick sanity build, add `--crop=-150,-150,150,150` (note the `=`: argparse rejects a leading minus otherwise) and skip `--web` and `--render`.

3. **Colliders** (plain Python, no Blender), run after step 2 so the avenue colliders merge in: `python3 blender/plate/export_colliders.py [--plate $BLR_WORK_DIR/plate/plate_b.json] [--out $BLR_WORK_DIR/out_plate/colliders.json]`. It also writes the per-office Explore spawns.
4. **Install.** Copy `$BLR_WORK_DIR/out_plate/*.{glb,json}` to `public/indiranagar/` in the web app. Landmark stills come from `kit/preview.py`; convert each to `render-<id>.webp` (`cwebp -q 85`) first. Publishing large assets to object storage is a maintainer step (`scripts/upload-assets.mjs`).

Export layers: `district` (ground, roads, buildings, water, parks, metro), `props` (street life, temples, street trees), `avenue` (100 Feet Road frontages and dressing), `landmark-<id>`. Eager = district + props + avenue; landmarks load lazily.

## Playable hotspots

The five hotspot modules are `landmarks/toit.py`, `mtr.py`, `rameshwaram.py`, `araku.py`, and `paperandpie.py`. The plate places them on 100 Feet Road; `district.py` exports one `landmark-<id>.glb` per site and adds a separate `hotspots` array to `manifest.json`. The game uses each entry's `entrance` and `radius` for its E interaction. Rebuild the plate, district, colliders, and lanes together after moving an entrance or road. The current plate simplifies real geography: ARAKU fronts the avenue in game although its real frontage is on 12th Main.

Sign assets live under `signs/<hotspot>/`.

## Moving vehicles, walkers, and lanes

`props/export_vehicles.py` makes the runtime `vehicles.glb` templates (autos, cars, scooters, bikes, buses, walkers, dogs, and a cow) and `lanes.json`. These are separate from the static parked props in the district export. Lane positions use web coordinates (`x` east, `z` negative north) and left-side driving; the graph also contains junctions, signals, bus stops, and footpath walks.

```bash
"$BLENDER_PY" blender/props/export_vehicles.py lanes --plate "$BLR_WORK_DIR/plate/plate_b.json" --out "$BLR_WORK_DIR/out_traffic/lanes.json"
python3 blender/props/export_vehicles.py preview "$BLR_WORK_DIR/out_traffic/lanes.json" "$BLR_WORK_DIR/out_traffic/lanes.png"
"$BLENDER_BIN" -b --python blender/props/export_vehicles.py -- vehicles --out "$BLR_WORK_DIR/out_traffic/vehicles.glb"
cp "$BLR_WORK_DIR"/out_traffic/{lanes.json,vehicles.glb} public/indiranagar/
```

Regenerate lanes whenever `plate_b.json` changes. The vehicle export only needs rerunning when the templates change.

## Playable characters

The six picks are `techie`, `corporate`, `collegegirl`, `collegeguy`, `swiggy`, and `uncle`. Two pipelines exist and both are live; `components/indiranagar/game/characters/roster.ts` takes whichever GLB you install as `public/indiranagar/characters/<id>.glb` (+ `<id>.webp` portrait).

**MakeHuman (`characters/`).** `characters/specs.py` holds the six specs; `build.py` creates each rigged GLB with `idle`, `walk`, `run`, and `jump` clips and a matching portrait; `retarget.py` applies the shared skeleton and CMU mocap clips (BVH files in `$BLR_CHARS_DIR/dl/bvh`). Needs MPFB 2, `Pillow` and `numpy` in `$BLR_CHARS_DIR/pylib`, official logo PNGs in `$BLR_CHARS_DIR/logos`, and (for renders) an HDRI in `$BLR_CHARS_DIR/hdri`. Build one character at a time:

```bash
"$BLENDER_BIN" -b --python blender/characters/build.py -- --id techie --render portrait
cp "$BLR_CHARS_DIR/out/techie.glb" public/indiranagar/characters/
```

Defaults: `--out $BLR_CHARS_DIR/out`, `--work $BLR_CHARS_DIR/work`. Repeat with each ID and install the generated `.webp` portraits too.

**AI mesh (`characters2/`).** Starts from a rigged GLB produced by an external image-to-3D + auto-rig service (the raw GLBs are not in the repo). `prep.py` cleans a raw GLB, `build2.py` renames the rig to the game skeleton, decimates, textures, adds props from `chars.py`, retargets the shared clips (reusing `characters/retarget.py` and `characters/hair.py`) and exports; `<id>_build.py` wrappers register per-character props; `shots.py`/`preview.py` render stills and contact sheets; `upgrade/` holds the optional `--upgrade` passes (clips, hands, normals, skin, profiles). Example:

```bash
"$BLENDER_BIN" -b --python blender/characters2/build2.py -- --id techie --rigged raw/rigged.glb --render all
```

Defaults: `--out $BLR_CHARS2_DIR/out`, work dir `$BLR_CHARS2_DIR/<id>`.

**Web budgets.** Eager GLBs (district + props + avenue) <= **16 MB** total: district.py logs `eager GLBs ... MB`, check it every build. Per landmark <= 150k triangles and <= 3 MB. Texture caps: district 1024 px, avenue 1024, props 512. Trees are <= 2.9k triangles each (bushes <= 0.7k); `kit.WEB = True` under `--web` enables tree LODs.

## Landmark and prop preview

```bash
"$BLENDER_BIN" -b -P blender/kit/preview.py -- \
  --module landmarks.chumbak --out "$BLR_WORK_DIR/work/chumbak" --closeup --size 1000 --samples 96
```

Also `--web`, `--variant NAME`, `--assets DIR` (default `$POLYHAVEN_DIR`). Writes `<name>_preview.png`, `_closeup.png`, `<name>.glb`, `.blend` and prints `STATS` (objects, triangles, GLB MB, bounds). Props with variants (`avenue_dressing`, `people_vehicles`, `trees`, `frontage`) are previewed the same way with `--module props.<name> --variant showcase|lineup|...`.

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
   $BLENDER_BIN -b --python blender/district.py -- --osm $BLR_WORK_DIR/plate/plate_b.json --web --render critic --critic-out $BLR_WORK_DIR/work/critic --critic-samples 160
   ```

2. **References.** Real photos `ref_NN.jpg` are not in the repo (photo licences); collect your own reference photos of the street and re-pin the cameras in `CRITIC_PINS` to match them. Each still is metered to its reference's median luminance (`METER`).
3. **Randomised A/B.** For each pair, randomly assign render and reference to A/B, write the key to a file outside the critic's reach (e.g. `blind/rN_key.json`), strip filenames and metadata.
4. **Fresh critic.** Give only the two images to a new critic agent (no history), ask which is real and to list concrete differences, harshly. Fix the top defects in the modules, rebuild, repeat with a new fresh critic until it cannot pick the render.

## Logos and signs

Every office or shop sign uses the **official** logo, fetched from the brand's site, press kit or a brand-asset repo (public-domain Wikimedia for BMTC and Namma Metro). Never approximate a brand with generic text. If the official asset or font is unavailable or commercially licensed, say so and name the stand-in. Render sign faces to PNG with alpha (HTML -> headless Chrome via playwright, `signs/<brand>/*.mjs`, run with `CHROME=<chrome>`) into `blender/signs/<brand>/`, mount with `kit.decal(kit.sign("file.png", "<brand>"), ...)`. For stand-off 3D letters trace the SVG (e.g. `signs/chumbak/trace_logo.py`, `make_logo3d.py`; `signs/mokobara/prep_logo.py`).

## Adding a landmark

1. Fetch the official logo and any font; put sources in `blender/signs/<id>/`, with each font's licence text beside it (see [CREDITS.md](../CREDITS.md)).
2. Write `blender/landmarks/<id>.py` with `FOOTPRINT` and `build(kit)`; preview with `kit/preview.py` until it meets the budget.
3. Register it: `LANDMARK_INFO` in `district.py`; `LANDMARKS` (and avenue order) in `plate/plate_b.py`.
4. Rebuild the plate, district, colliders, then install (see Build). Check the `landmark-<id>.glb` size.

## Adding a prop

1. Create `blender/props/<name>.py` following the module contract (docstring with frame, API and budgets; seeded RNG; ghibli-compatible materials with foliage/sign names as above).
2. Add textures under `blender/signs/<name>/` with a generator script.
3. Wire it in `district.py` (a `sb_*` source or a `dress_*`/`build_*` step) inside the right layer, preview it, then run a full `--web` build and check the eager MB.
