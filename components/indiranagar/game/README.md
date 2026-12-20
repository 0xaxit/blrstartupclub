# Indiranagar game

This README describes the installed game. Next.js serves the map at `/`; **Explore** starts third-person play after the six-character picker. The map and game share one scene: traffic, wind, and audio run in both modes, while the player rig and game overlays mount in Explore.

## Play and controls

Choose a character, then use **WASD** or arrow keys to walk, the **mouse** to look, **Shift** to sprint, **Space** to jump, and **V** to switch camera view. **E** opens a nearby office board or hotspot card; **Esc** closes the card or pauses. **T** opens teleport, **1–6** jump to offices, and **0** starts on 100 Feet Road. The pause menu returns to Map and exposes graphics quality and render distance. **M** toggles sound; the sound control adjusts volume. On touch screens, drag to look, use the joystick to move, and tap the jump or interaction control. The character pick and graphics/audio preferences persist in the browser.

## Modules and data

| Area | Code | Installed data |
| --- | --- | --- |
| Mode, state, mounting | `game-store.ts`, `game-context.ts`, `game-mounts.tsx`, `../indiranagar-map.tsx` | `public/indiranagar/manifest.json` |
| Player and interactions | `player/`, `hud/`, `../explore-player.tsx`, `interactables.ts` | `public/indiranagar/colliders.json` and `avenue_colliders.json` |
| Six playable characters | `characters/` | `public/indiranagar/characters/<id>.glb` and `.webp` |
| Left-driving traffic, pedestrians, signals, Kannada shouts | `traffic/`, `kannada-lines.ts`, `audio-bus.ts` | `public/indiranagar/lanes.json`, `vehicles.glb` |
| Spatial ambience and effects | `audio/` | `public/indiranagar/audio/` |
| Foliage sway and particles | `wind/`, `../toon-materials.ts` | Wind uniforms on foliage materials |
| Six office job boards, five hotspot cards | `jobs/`, `app/api/jobs/` | `data/jobs/`, `manifest.json` |
| Quality and distance presets | `../graphics/` | Browser local storage |

Traffic follows the lane graph, responds to signals and parked vehicles, and brakes for the player. Nearby vehicles can honk and use one of ten Kannada lines with bilingual speech bubbles. Audio starts after a user gesture. Wind drives tree and shrub sway plus floating particles. Quality presets are Low, Medium, High, and Ultra; independent render-distance choices are Near, Medium, Far, and Max.

## Jobs and hotspot content

`GET /api/jobs/<company>` tries the source, validates and caches the response, then falls back to `data/jobs/<company>.json` when needed. `?fresh=1` bypasses the in-memory cache. `data/jobs/sources.json` documents each company feed and its limits. Postman uses its public careers JSON feed; Pixxel's Darwinbox API needs a browser and normally uses the saved snapshot; Devfolio reads its public Notion careers database; Mokobara reads FosterClub but its six saved roles are historical. Chumbak and Kinara currently have no readable feed. The boards mark live, snapshot, historical, and no-feed states explicitly. Hotspot descriptions and source links are in `data/jobs/hotspots.json`; prices are omitted because they change.

To refresh fallback snapshots, start the dev server (`pnpm dev`) and run this from the repo root. Pass `--port N` or `--base-url URL` (or set `JOBS_PORT` / `JOBS_BASE_URL`) when the app is not on `http://localhost:3000`. Pixxel needs Chromium once: `pnpm exec playwright install chromium`.

```bash
node data/jobs/refresh-snapshots.mjs
```

The script reads Postman, Devfolio, and Mokobara through the live API route, then uses Playwright Chromium for Pixxel. It aborts on a blocked or empty Pixxel response. Review the saved `fetchedAt`, counts, and source states before publishing; Chumbak and Kinara have no snapshot to refresh. This is an on-demand command, not an automatic scheduled job.

## Asset and brand credits

The [Blender README](../../../blender/README.md) covers district, hotspot, lane, vehicle, and character exports. Brand signs must use verified official assets.
