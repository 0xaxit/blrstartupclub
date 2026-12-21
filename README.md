# Indiranagar in 3D: blr startup club

A browser-based 3D map and street game of Indiranagar, Bengaluru's startup mile. Fly over a stylised 800 m square of the neighbourhood around 100 Feet Road, open the offices of six homegrown companies and five local food spots, then drop in as one of six Bengaluru characters and walk the avenue: left-hand traffic that honks and shouts in Kannada, rain trees swaying in the wind, the Purple Line overhead, and live job boards inside each office. The world is built procedurally in Blender with Python, exported as GLBs and rendered in the browser with Next.js and React Three Fiber.

![The Indiranagar map in Realistic style, with the landmarks list on the right](docs/screenshot.webp)

## Features

- **Map view.** A miniature, tilt-shifted overview with momentum panning, zoom to cursor and quarter-turn rotation. Pins and a landmarks list cover six offices (Postman, Devfolio, Pixxel, Mokobara, Chumbak, Kinara Capital) and five food spots (Toit, MTR, The Rameshwaram Cafe, Paper & Pie, ARAKU Coffee); each opens an info card with a Cycles render where one exists. Switch between the **Realistic** and **Ghibli** (painterly, ink-outlined) styles.
- **Explore game.** Pick one of six characters and play in third person: walk, sprint, jump, switch camera views and teleport between offices. Traffic follows a lane graph with signals and brakes for you; nearby vehicles honk and shout one of ten Kannada lines with bilingual speech bubbles. Spatial audio changes by zone (avenue, park, temple, metro, residential), and wind drives tree sway and floating leaves and petals. Touch screens get a joystick and on-screen buttons.
- **Job board.** Walk up to an office and press **E** to open its board. `GET /api/jobs/<company>` reads the company's public careers feed, validates and caches it, and falls back to a saved snapshot in `data/jobs/`. Each board says whether its listings are live, a snapshot, historical or unavailable. Food spots open a hotspot card instead.
- **Graphics presets** with auto-detection and a runtime governor, so weak devices stay smooth (see below).

## Quickstart

Requirements: Node.js 22 or later and [pnpm](https://pnpm.io) 10. Use pnpm only; do not use npm or yarn.

```bash
pnpm install
cp .env.example .env.local    # then set NEXT_PUBLIC_ASSET_BASE (see below)
pnpm dev                      # http://localhost:3000
```

The large runtime assets (GLBs, audio, renders and the sky HDR, about 39 MB in 118 files) are not in git. They live in a Cloudflare R2 bucket under a version prefix and are listed with their SHA-256 hashes in [`scripts/assets.lock.json`](scripts/assets.lock.json). `NEXT_PUBLIC_ASSET_BASE` is the bucket's public URL including the version, for example `https://assets.example.com/v2`.

- **Stream from the bucket** (simplest): set `NEXT_PUBLIC_ASSET_BASE` in `.env.local` and run `pnpm dev`.
- **Work offline or with your own builds:** download the assets into `public/` once, then leave `NEXT_PUBLIC_ASSET_BASE` empty so the app loads them from `public/`:

  ```bash
  NEXT_PUBLIC_ASSET_BASE=https://<bucket-url>/<version> node scripts/upload-assets.mjs --pull
  ```

  `--pull` skips files whose hash already matches, so it is safe to rerun. `--base <url>` works in place of the variable.

Without assets the app still builds and starts, but the map has nothing to show.

Other scripts:

| Command | What it does |
| --- | --- |
| `pnpm build` / `pnpm start` | Production build and server. The build does not need the assets. |
| `pnpm check` | Lint and format check (Ultracite: oxlint + oxfmt). |
| `pnpm fix` | Apply the automatic lint and format fixes. |
| `pnpm thumbs` | With `pnpm dev` running, re-render the `/assets` model thumbnails into `public/asset-thumbs/`. Run it after a model changes and commit the images. |

## Controls

**Map**

| Input | Action |
| --- | --- |
| Drag, or **W A S D** / arrow keys | Pan |
| Scroll, trackpad pinch, two-finger pinch, or **+** / **-** | Zoom |
| **Q** / **E** | Rotate a quarter turn |
| Click or tap a building or pin | Open its info card |
| **Esc** | Close the card |

**Explore**

| Input | Action |
| --- | --- |
| **W A S D** / arrow keys | Walk |
| Mouse | Look |
| **Shift** | Sprint |
| **Space** | Jump |
| **V** | Switch camera view |
| **E** | Open a nearby office board or food-spot card |
| **T** | Teleport menu |
| **1** to **6** | Jump to an office |
| **0** | Start on 100 Feet Road |
| **Esc** | Close the card, or pause (the pause menu returns to the map and has graphics settings) |
| **M** | Mute or unmute sound (works on the map too) |
| Touch | Drag to look, left stick to walk (push to the rim to sprint), on-screen jump and interact buttons |

Audio starts after your first click, tap or key press. The chosen character, graphics and audio settings are saved in the browser.

## Graphics presets

The graphics menu (on the map, and in the Explore pause menu) has two independent settings, auto-detected on first load from the GPU, memory and core count:

| Quality | What changes |
| --- | --- |
| **Low** | One post pass with FXAA and light sharpening, no shadows, no ambient occlusion, no MSAA, fewer vehicles and particles. |
| **Medium** | Adds shadows, half-resolution ambient occlusion and ink outlines. |
| **High** | Full look: 4x MSAA, full ambient occlusion, Kuwahara brush strokes (Ghibli style), temporal stability, 4096 px map shadows. |
| **Ultra** | High plus higher pixel ratio, stronger ambient occlusion, bigger Explore shadows and more traffic. |

**Render distance** (Near, Medium, Far, Max) sets the Explore fog and how far traffic and props stay alive. While you play, a governor watches frame, CPU and GPU time and can lower the pixel ratio or shed traffic, particles and shadow updates; it never raises the preset you chose.

## Architecture

```mermaid
flowchart LR
  subgraph Pipeline["Blender pipeline (Python, offline)"]
    Plan["Street plan SVG<br/>or OpenStreetMap"] --> Plate["plate/plate_b.py<br/>district JSON"]
    Plate --> District["district.py<br/>+ landmarks/, props/, kit/"]
    Signs["signs/: logos, fonts,<br/>generated textures"] --> District
    PolyHaven["Poly Haven CC0<br/>models, textures, HDRI"] --> District
    Chars["characters/, characters2/<br/>rigged players"]
    Traffic["props/export_vehicles.py<br/>vehicles + lanes"]
  end

  District --> GLB["GLBs + manifest.json<br/>+ colliders.json"]
  Chars --> GLB
  Traffic --> GLB
  GLB --> Opt["scripts/glb/<br/>optimise + LODs"]
  Opt --> R2[("Cloudflare R2<br/>versioned, immutable")]
  R2 -- "NEXT_PUBLIC_ASSET_BASE" --> Web

  subgraph Web["Next.js app"]
    Page["app/page.tsx"] --> Viewer["React Three Fiber scene<br/>components/indiranagar/"]
    Viewer --> MapMode["Map mode"]
    Viewer --> Explore["Explore mode<br/>player, traffic, audio, wind"]
    Api["app/api/jobs/[company]"] --> Explore
  end

  Feeds["Company careers feeds<br/>+ data/jobs snapshots"] --> Api
```

1. **Blender pipeline** (`blender/`). Plain Python and Blender 5.2 scripts build the district from a street plan: roads, procedurally lotted houses, the 100 Feet Road avenue with frontages and street life, parks and temples, plus one module per landmark. Each module follows a small contract (`FOOTPRINT`, `build(kit)`) and uses only the shared `kit` helpers, so builds are deterministic.
2. **Export.** `district.py --web` writes layered GLBs (`district`, `props`, `avenue`, one `landmark-<id>` each) with a `manifest.json`; separate scripts export colliders, the traffic lane graph and vehicle templates, and the six rigged characters. `scripts/glb/` optimises the GLBs (Draco, texture caps, instancing) and builds distance LODs.
3. **Hosting.** `scripts/upload-assets.mjs` uploads everything under `public/indiranagar/` and `public/real/` to R2 under a version prefix and writes `scripts/assets.lock.json`. Small logo files stay in git.
4. **Web app** (`app/`, `components/indiranagar/`). One R3F scene serves both modes. It loads the eager GLBs, lazy-loads landmarks, converts materials to the chosen style, and runs the post-processing stack. Explore mounts the player rig, HUD, traffic, wind, audio and job boards on top.

## Repository layout

```
app/                       Next.js App Router: the page, layout and the jobs API route
components/indiranagar/    the R3F viewer, map camera and UI, effects, graphics settings
  game/                    Explore mode: player, characters, traffic, audio, wind, jobs, HUD
data/jobs/                 job feed sources, fallback snapshots, hotspot cards
blender/                   the asset pipeline (district, landmarks, props, characters, signs)
scripts/                   R2 upload/pull, asset lock file, GLB optimiser and LOD builder
public/draco/              Draco decoder for GLB loading
public/indiranagar/        logos and job-board icons (in git); runtime assets (pulled, gitignored)
docs/                      README images
```

The game modules are described in [`components/indiranagar/game/README.md`](components/indiranagar/game/README.md).

## Assets

Browse every open-sourced asset at [`/assets`](app/assets/page.tsx) on the running site (for example <http://localhost:3000/assets>): the GLB models, audio clips, renders, data files, the sky HDR and the logos, with a preview, the size and the licence of each file. Download one file, or select several (a whole category, or everything) and save them as one .zip; the zip keeps the asset paths and includes `LICENSE-ASSETS.md`, `TRADEMARKS.md` and an `ATTRIBUTION.txt` for the files in it. Files download straight from the asset bucket, not through the app. The page is built from `scripts/assets.lock.json` and the logo folders, and the per-file licences in [`components/assets/catalog.ts`](components/assets/catalog.ts) follow LICENSE-ASSETS.md and CREDITS.md.

## Rebuilding the assets

The full pipeline, module contract, budgets and commands are in [`blender/README.md`](blender/README.md). In short, it needs Blender 5.2, Python 3 with `shapely` and Pillow, Node.js with headless Chromium for sign textures, and the Poly Haven downloads from `python3 blender/fetch_assets.py`. A full district build is heavy (the maintainers run it on a Linux box with an RTX 3090 and 60 GB of RAM); the docs in `blender/README.md` use that machine's paths, so adjust them to your own.

After a build, copy the outputs into `public/indiranagar/` and run the app with `NEXT_PUBLIC_ASSET_BASE` empty to test locally. Only maintainers upload to R2.

## Licence and trademarks

- **Code:** MIT, see [LICENSE](LICENSE).
- **Original 3D models, textures and renders:** CC BY 4.0, see [LICENSE-ASSETS.md](LICENSE-ASSETS.md). Third-party assets keep their own licences.
- **Trademarks:** the company names, logos and signage belong to their owners, appear for identification only and are not covered by either licence. Forks must remove or replace them. See [TRADEMARKS.md](TRADEMARKS.md).

## Credits

Every third-party asset, font, dataset and logo, with its source and licence, is listed in [CREDITS.md](CREDITS.md). Map data © OpenStreetMap contributors where used.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
