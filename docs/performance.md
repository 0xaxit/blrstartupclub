# Performance

The game has to run smoothly in a browser on a weak laptop. This page defines what "weak laptop" means and gives the budget for each graphics preset. It also records what we measured and lists the bottlenecks to work on next.

## Measuring

```sh
pnpm build
pnpm bench                                  # every preset, Map + Explore, 1x and 4x CPU (~10 min)
pnpm bench --presets low --throttle 4       # a subset
pnpm bench --url http://127.0.0.1:3121      # against a server you started
```

`scripts/bench/bench.mjs` starts `next start` on the production build. It then opens `/?bench` in headless Chromium (Playwright) once per preset and CPU throttle, and measures two views:

- **Map**: the overview at its home framing, slowly orbiting for 20 s.
- **Explore**: the default character teleported to 100 Feet Road, then walked along a fixed 120 m stretch of its footpath at 4.5 m/s for 20 s. The walk is driven pose by pose through the `__explore` hook, so every run sees the same frames.

Before measuring, the script waits until no long task has started for 3 s, so GLB parses from landmarks still streaming in stay out of the window. It writes `bench-results/<stamp>.json` and `.md` (gitignored). The runs quoted below are copied into `docs/bench/`.

What is recorded:

| metric | how |
| --- | --- |
| frame time p50 / p95 / p99, frames > 50 ms | rAF deltas in the page |
| long tasks | Long Tasks API, during load and during the window |
| main ms / frame | CDP `Performance.getMetrics` TaskDuration ÷ frames |
| render CPU ms | time inside `renderer.render`, summed over every pass of a frame |
| draw calls, triangles | `renderer.info`, summed over every `render` call of a frame (the composer renders several times) |
| texture MB | unique textures on scene materials, width × height × 4 B × 4/3 for mips (an estimate: nothing is GPU-compressed today) |
| JS heap | CDP `JSHeapUsedSize` |
| first interactive frame | first rAF after the `blr:eager-ready` User Timing mark (district layer in, map draggable); `blr:layers-ready` marks all base layers |
| bytes by kind | CDP `Network.loadingFinished` encoded bytes up to layers-ready; also lists any audio request |
| traffic worker | `__traffic.state()` at the end of the walk: vehicle target, live vehicles and pedestrians, worker ms per step |

`?bench` turns on the debug handles (`components/indiranagar/dev-hooks.ts`) in the production build. The init script pins the preset (stored as a user choice, so auto-detect leaves it alone), mutes audio and sets `__governorFrozen`, so the governor never changes resolution or sheds load in the middle of a run.

**GPU.** Playwright's headless shell uses the real GPU on macOS through ANGLE Metal (`--use-angle=metal --enable-gpu --ignore-gpu-blocklist`). The WebGL renderer string goes into every report. If it ever says SwiftShader, the run rendered in software and its numbers mean nothing. Frames are capped at the display rate. Uncapped (`--disable-frame-rate-limit`) runs paced rAF unevenly, even on a blank page, so they are not used. A fast preset therefore reads 16.7 ms at p50; compare the tails, main ms/frame and render CPU.

**Noise.** Two identical runs differ by about ±15% on the tails (p95, p99) and by one frame bucket (16.7 / 33.3 / 50 ms) on p50. Other jobs on the machine add to that. Before claiming a win from a single row, run that preset 3 times.

## Reference device

|  | target |
| --- | --- |
| CPU | 4-core laptop CPU of 2018-2020 (i5-8250U class), emulated as an M3 Pro at **4x CDP CPU throttle**. Throttling slows the main thread and workers but not the GPU process. |
| GPU | Intel UHD 620 / Iris Xe class integrated GPU, sharing system memory |
| memory | 8 GB system, of which the browser tab may use about 1 GB including GPU memory |
| display | 1366×768 at DPR 1 (the bench viewport), or 1920×1080 at DPR 1 |
| network | 20 Mbit/s, so first load ≈ 7 s per 15 MB |

The bench machine's GPU (Apple M3 Pro) is far stronger than an Intel UHD. So GPU-side budgets (triangles, texture memory, full-screen passes) are checked against the numbers below, not against measured GPU time. The bench cannot measure GPU time yet.

## Budgets

Each preset is held to these limits on the reference device: CPU numbers at 4x throttle; draw calls, triangles and texture memory as counted by the bench.

|  | Low | Medium | High | Ultra |
| --- | --- | --- | --- | --- |
| intended for | reference device | reference CPU, mid iGPU (Iris Xe, M1) | discrete GPU / Apple Pro | high-end desktop |
| frame time p50 / p95 | 33 / 33 ms at 4x | 33 / 50 ms at 4x | 16.7 / 33 ms at 1x | 16.7 / 33 ms at 1x |
| main thread per frame | ≤ 25 ms at 4x | ≤ 30 ms at 4x | ≤ 12 ms at 1x | ≤ 14 ms at 1x |
| draw calls | ≤ 800 | ≤ 1,200 | ≤ 2,000 | ≤ 3,000 |
| triangles | ≤ 1.5 M | ≤ 2.5 M | ≤ 4 M | ≤ 7 M |
| texture memory | ≤ 256 MB | ≤ 384 MB | ≤ 512 MB | ≤ 768 MB |
| JS heap | ≤ 150 MB | ≤ 150 MB | ≤ 200 MB | ≤ 250 MB |
| full-screen passes | 0 | ≤ 3 | ≤ 6 | any |
| first-load download | ≤ 15 MB | ≤ 18 MB | ≤ 20 MB | ≤ 25 MB |
| first interactive frame | ≤ 6 s at 4x | ≤ 6 s at 4x | ≤ 5 s | ≤ 5 s |
| audio before a gesture | 0 bytes | 0 | 0 | 0 |

Every preset is over its draw-call, triangle and texture budget today. Those three need asset work (bottlenecks 1, 4 and 5); preset tuning cannot fix them.

## Measured (December 2026)

These runs are on the build with the traffic simulation in a Web Worker (`indiranagar-game` at 78c4122). Chromium 161, ANGLE Metal on an Apple M3 Pro, 1366×768 at DPR 1, 20 s per view. The full tables are in [bench/2026-12-baseline.md](bench/2026-12-baseline.md) (before this work) and [bench/2026-12-after-low.md](bench/2026-12-after-low.md) (after the Low and audio changes below).

### Baseline, all presets

| view | preset | CPU | p50 | p95 | p99 | >50 ms | main ms/frame | draw calls | triangles |
| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: |
| Map | low | 1x | 16.7 | 16.7 | 16.8 | 0 | 8.1 | 1,830 | 4.96 M |
| Map | medium | 1x | 16.7 | 33.3 | 49.9 | 7 | 9.0 | 1,961 | 5.56 M |
| Map | high | 1x | 33.3 | 33.4 | 50.1 | 8 | 9.9 | 2,143 | 6.02 M |
| Map | ultra | 1x | 33.3 | 50.1 | 66.7 | 41 | 10.5 | 2,212 | 6.30 M |
| Map | low | 4x | 33.4 | 50.1 | 83.3 | 49 | 34.2 | 1,827 | 4.96 M |
| Map | medium | 4x | 33.4 | 50.1 | 116.7 | 38 | 39.7 | 2,126 | 6.17 M |
| Map | high | 4x | 50.0 | 83.3 | 133.4 | 163 | 52.1 | 2,402 | 6.89 M |
| Map | ultra | 4x | 50.1 | 66.8 | 83.4 | 184 | 44.8 | 2,443 | 7.05 M |
| Explore | low | 1x | 16.7 | 16.7 | 16.8 | 0 | 6.8 | 1,423 | 2.07 M |
| Explore | medium | 1x | 16.7 | 33.3 | 33.4 | 1 | 9.6 | 2,121 | 3.31 M |
| Explore | high | 1x | 33.3 | 50.1 | 66.7 | 36 | 12.0 | 2,677 | 4.71 M |
| Explore | ultra | 1x | 33.4 | 66.6 | 66.8 | 50 | 12.8 | 2,984 | 5.89 M |
| Explore | low | 4x | 33.3 | 33.4 | 50.0 | 4 | 28.2 | 1,415 | 2.04 M |
| Explore | medium | 4x | 50.0 | 83.3 | 133.4 | 126 | 54.7 | 2,467 | 4.00 M |
| Explore | high | 4x | 66.7 | 116.6 | 166.6 | 230 | 70.1 | 3,138 | 5.74 M |
| Explore | ultra | 4x | 66.7 | 83.4 | 116.6 | 246 | 65.2 | 3,353 | 6.89 M |

The same for every preset: texture memory ≈ 719 MB on the Map and ≈ 594 MB in Explore (estimated, uncompressed). First load is 16.5 to 18 MB (GLB 13.9 to 15.3 MB, JS 0.8 MB, images 1.6 MB). The first interactive frame comes at 4.0 to 7.9 s, and all base layers are in after 7.5 to 12.4 s.

High and Ultra miss 60 fps even unthrottled on the M3 Pro (Map p50 33 ms at only 9 to 10 ms of main-thread work per frame): they are GPU bound. At 4x CPU every preset above Low drops to 15 to 20 fps in Explore, with hundreds of long tasks in the 20 s walk.

### Low, before and after

The Low changes are listed under "What changed" below.

| view | CPU |  | p50 | p95 | p99 | >50 ms frames | long tasks | main ms/frame | draw calls | triangles |
| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: |
| Map | 4x | before | 33.4 | 50.1 | 83.3 | 49 | 13 (993 ms) | 34.2 | 1,827 | 4.96 M |
| Map | 4x | after | 33.3 | **33.4** | **66.6** | **10** | 9 (827 ms) | **28.6** | **1,554** | **4.38 M** |
| Explore | 4x | before | 33.3 | 33.4 | 50.0 | 4 | 3 (184 ms) | 28.2 | 1,415 | 2.04 M |
| Explore | 4x | after | 33.3 | 33.4 | **33.5** | **1** | 2 (105 ms) | **26.4** | 1,408 | 2.02 M |
| Map | 1x | before | 16.7 | 16.7 | 16.8 | 0 | 0 | 8.1 | 1,830 | 4.96 M |
| Map | 1x | after | 16.7 | 16.8 | 33.4 | 7 | 8 (566 ms) | 8.4 | 1,528 | 4.35 M |
| Explore | 1x | before | 16.7 | 16.7 | 16.8 | 0 | 0 | 6.8 | 1,423 | 2.07 M |
| Explore | 1x | after | 16.7 | 16.7 | 16.8 | 0 | 0 | 6.4 | 1,408 | 2.03 M |

Traffic in the worker at the end of the Low walk: vehicle target 59 → 39, pedestrians 21 → 14. The preset's 0.3x multiplier reaches the worker.

On the reference CPU, Low now holds 30 fps with flat tails. Its Map main-thread cost fell about 16%, draw calls about 15% and triangles about 12%. The Map 1x "after" row picked up 8 long tasks. Those are landmark GLB parses that landed inside the window on that run: the quiet wait gave up after 45 s while landmarks were still streaming. They are not a cost of the change.

On the reference GPU, the bigger saving is what no longer runs at all. The scene buffer used to be a half-float RGBA render target, written once and read back once with FXAA's 9 taps per pixel. At 1366×768 that is about 8 MB written and read again every frame (about 17 MB of traffic), gone. The bench cannot measure that on Apple silicon; it is an estimate.

Low is still far over its draw-call and triangle budgets: 1,554 vs 800 draw calls and 4.4 M vs 1.5 M triangles on the Map. See bottlenecks 1 and 4.

Earlier runs on the pre-worker build were the same story: at 4x Explore, p95 66.6 → 50.0 ms, p99 116.6 → 66.6 ms, frames over 50 ms 52 → 9, long tasks 38 → 10. Part of that came from audio: with the old code, 59 mp3s were fetched and decoded on entering Explore even while muted.

### Audio on first load

Checked in a production build, with a request listener in Playwright:

| scenario | audio requests |
| --- | --- |
| page load, no gesture (every preset) | 0 (also no `index.json`, no `zones.json`) |
| first click with sound on, Map | 16: index, zones, the eager one-shots (footsteps, honks), and only the beds of the zone in view (avenue, residential, park) plus `metro_pass` near the station |
| entering Explore and walking | the shouts, brakes, door and UI sounds, `wind_leaves` once walking |
| stored as muted, clicks and keys | 0; pressing M to unmute then loads 23 |

Before this change, entering Explore with sound muted still fetched and decoded 59 files (3.2 MB).

## Top bottlenecks

Ranked by the expected win on the reference device.

### 1. Draw calls: about 1,000 unique materials

**Evidence.** A CPU profile (CDP Profiler, 6 s, pre-worker build) of Low at 4x shows three.js render submission taking most of each frame: `renderBufferDirect` 9 to 13%, the minified `setProgram` / `renderObject` 14 to 23%, `bindVertexArray` 5%, plus `refreshMaterialUniforms` and uniform `upload` 3 to 6%. Together that is about half of all main-thread time. Render CPU (time inside `renderer.render`) is 25 to 30 ms of the 28 to 34 ms per frame at 4x.

Capturing one frame's `renderBufferDirect` calls on the Low Map gives 1,643 draws and 1,035 unique materials. About 950 of the draws come from the district's offline-merged cell groups (`merge~x,z,solid|see`). There, every mesh already has a material of its own, so runtime batching (`gltf-batching.ts`) finds nothing left to merge. Those 483 meshes carry 144 distinct materials once colour is ignored, and 89 once roughness, metalness and emissive are ignored too.

**Fix.** In the asset pipeline: atlas facade and signage textures, or use texture arrays. Fold per-material roughness and metalness into vertex attributes or a small lookup texture, then merge per cell and material class. Targets: 89 classes × 6 cells ≈ 530 draws on the Map, and a coarser merge (one cell per 250 m) for the map overview. Expected: 40 to 60% fewer draw calls on every preset, the largest CPU win available.

### 2. GPU-heavy post chain and shadows on Medium and above

**Evidence.** High and Ultra run at p50 33 ms on the Map at 1x with only 9 to 10 ms of main-thread work per frame, so the GPU is the bottleneck even on an M3 Pro. Their chain is full-resolution N8AO, Kuwahara, tilt-shift, ink edges, temporal AA, MSAA 4x on a half-float target, and 2048 to 4096 shadow maps. Medium (half-resolution AO, ink, 2048 shadow map, no MSAA) also drops frames on the Map at 1x (p95 33 ms, p99 50 ms). An Intel UHD-class iGPU has several times less fill rate than an M3 Pro (not measured here).

**Fix.** Give the bench a GPU timer (`EXT_disjoint_timer_query_webgl2`, which `gpu-timer.ts` already wraps). Then run AO at half resolution on High, drop the Kuwahara pass when the camera moves, cap shadow maps at 2048 below Ultra and refresh them at a lower cadence on the Map. Expected: High back to 60 fps on an M-series laptop. Medium within budget on Iris Xe.

### 3. Scene-graph matrix updates every frame

**Evidence.** `updateMatrixWorld` 6 to 7%, `multiplyMatrices` 1.5 to 2%, `getNormalMatrix` 3% and `intersectsObject` 4% of main-thread time at 4x. That is 10 to 15% of each frame. The scene holds about 4,500 instanced bucket meshes (most of them hidden), about 1,800 geometries and the district nodes. Nearly all of it is static, yet three re-composes and multiplies every matrix every frame.

**Fix.** Once a GLB is placed and batched, set `matrixAutoUpdate = false` and `matrixWorldAutoUpdate = false` on its static subtrees (gltf-prepare and the instance-chunk buckets). Expected: −3 to −4 ms per frame at 4x on every preset.

### 4. Triangle counts

**Evidence.** The Low Map draws 4.4 M triangles per frame (budget 1.5 M) and Ultra 6.3 M. The instance-chunk stats on the Low Map show 6,458 instances at LOD0 next to 8,087 at LOD2, and the district merge groups add about 1 M. In Explore, Low is at 2.0 M and Ultra at 6.8 M. An integrated GPU's vertex throughput, together with shadow passes (which redraw casters), makes this the main GPU cost once the post chain is gone.

**Fix.** Use a steeper LOD bias on Low and Medium (`QUALITY_LOD_BIAS`, now 0.75 and 0.9), impostors or billboards for trees at overview zoom, and an LOD for the district merge groups at Map distance (asset pipeline). Expected: about 40% fewer triangles on Low.

### 5. Texture memory and load-time long tasks

**Evidence.** About 210 textures stay resident on the Map, an estimated 600 to 720 MB uncompressed. They include 2048² logos at 21 MB each with mips (`hero_icon`, `hero_mark_gold`, `albedo_techie`) and a 1024×2048 road. On an integrated GPU that memory comes out of system RAM, and uploading it causes the load-time long tasks. At 4x throttle the load has 12 to 21 long tasks (longest 0.3 to 0.4 s; up to 3.4 s at 1x in an earlier run on the pre-worker build). The first interactive frame comes at 4 to 6 s, and base layers are in after 10 to 12 s.

**Fix.** KTX2 / Basis textures and meshopt geometry (in progress on the assets branch), logos capped at 1024 px below High, and GLB decode off the main thread. Expected: GPU texture memory down 4 to 6×, and no long task over 100 ms during load.

## What changed in this round

- `scripts/bench/`: the benchmark (`pnpm bench`). The page sets `blr:eager-ready` / `blr:layers-ready` User Timing marks, and `?bench` exposes the debug hooks in the production build.
- **Low preset** (`graphics-settings.ts`, `scene-effects.tsx`, `instance-chunks.ts`, `wind-system.tsx`):
  - No composer. The scene renders straight to the canvas with renderer tone mapping (AgX at the same exposure on the Map, Neutral in Explore), so there is no FXAA, grade or vignette.
  - On the Map, each instanced prop source draws at one detail level, the one most of its instances use, in a single call.
  - Small props are culled beyond 180 m on the Map (so at overview zoom).
  - Traffic and pedestrians are cut from 0.45x to 0.3x.
  - Wind particles are unmounted.
  - Shadows and AO were already off.
- **Audio** (`game/audio/`):
  - Nothing (context, index, zone file, mp3) loads before a user gesture with sound on. A muted player loads nothing until they unmute.
  - After unlock, only the eager one-shots are warmed.
  - Loops load when their zone first asks for them within earshot (this was already the case for loops; they are no longer bulk-warmed).
  - Lazy one-shots are prefetched by the director as the listener nears what plays them.
