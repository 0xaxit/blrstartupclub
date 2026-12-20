# Credits and asset provenance

This file lists every third-party thing the game ships or the asset pipeline uses, where it came from and under which licence. It is the basis for the licensing in [LICENSE](LICENSE), [LICENSE-ASSETS.md](LICENSE-ASSETS.md) and [TRADEMARKS.md](TRADEMARKS.md).

"Shipped" means the file reaches players: it is in `public/` or inside a runtime asset (GLB, audio, HDR) served from Cloudflare R2. "Pipeline" means it is only used to build assets.

## Release blockers

These items have an unknown source or a licence that does not fit an open release. Resolve each before the repository or the R2 assets are made public.

| # | Item | Status | What is needed |
| --- | --- | --- | --- |
| 1 | **All 76 audio clips** in `public/indiranagar/audio/` (ambiences, birds, vehicles, honks, footsteps, UI, 30 Kannada voice shouts) | **UNKNOWN source and licence.** No script, comment, metadata or commit records where they came from. The files carry only an ffmpeg encoder tag (`Lavf61.1.100`). `kannada-lines.ts` says the shouts were "recorded or synthesised". | Name the source of every clip (library, recording, TTS or AI voice provider) and its licence, or replace the clips. |
| 2 | **The six playable characters** (`public/indiranagar/characters/*.glb` and `.webp` portraits) | **UNKNOWN licence.** The shipped rigs have the Meshy bone layout (no finger bones, except `techie`, which has the added finger bones and the Meshy `jog` clip), so they almost certainly come from the AI pipeline in `blender/characters2/`: concept image, then Tripo image-to-3D mesh, then Meshy auto-rig. The concept image generator is not recorded. | Confirm which pipeline built each shipped character, which concept-image tool was used, and that the Tripo, Meshy and image-tool terms on the plan used allow redistribution under an open licence. |
| 3 | **Meshy animation clips** (techie's `idle`, `walk`, `jog`, `run`, `jump`, from `blender/characters2/upgrade/clips.py`) | **Licence UNKNOWN.** Bought from Meshy's animation library. | Check whether Meshy's terms allow redistribution of the clips inside an open-source game. |
| 4 | **ARAKU product shots** (`blender/signs/araku/tins_atlas.jpg`, shown on the shelves in `landmark-araku.glb`) | **Third-party copyright, all rights reserved.** Downloaded from arakucoffee.in's Shopify catalogue by `blender/signs/araku/fetch_assets.py`. | Get permission, or replace the atlas with original artwork. |
| 5 | **Street plan** `blender/plate/plate_b_plan.svg` (Paper file "upliftingblrmap", the source of every road, park and lake in the map) | **Source of the geometry UNKNOWN.** It may be hand-drawn, traced from OpenStreetMap (ODbL, needs attribution) or traced from a proprietary map (not allowed). | Record how the plan was drawn. If it is OSM-derived, keep the ODbL attribution below. |
| 6 | **MTR fascia texture** `blender/signs/mtr/tex_word_chrome.png` | **CC BY-SA 3.0 derivative.** It contains a crop of Carsten Nebel's photo "Panorama Kangchenjunga range from Sikkim" (`photo_himalaya.jpg`). Share-alike means it cannot be relicensed under CC BY 4.0. | Keep it under CC BY-SA 3.0 with attribution (listed below and excluded in LICENSE-ASSETS.md), or replace the photo. |
| 7 | **Brand logos and likenesses** (all companies listed under "Trademarks") | Trademarks of their owners; they cannot be relicensed. | Decide whether to ask each company for permission or ship a fork-safe default. See [TRADEMARKS.md](TRADEMARKS.md). |

## Third-party assets

### Poly Haven (CC0 1.0)

Downloaded by [`blender/fetch_assets.py`](blender/fetch_assets.py) and [`blender/signs/araku/fetch_assets.py`](blender/signs/araku/fetch_assets.py) from [polyhaven.com](https://polyhaven.com). CC0, no attribution required; credited here anyway.

| Kind | Assets | Shipped? |
| --- | --- | --- |
| Models | `fern_02`, `calathea_orbifolia_01`, `shrub_03`, `shrub_02`, `jacaranda_tree`, `anthurium_botany_01`, `potted_plant_02`, `pachira_aquatica_01`, `potted_plant_04` | Yes, baked into the district, prop and landmark GLBs |
| Textures | `painted_plaster_wall`, `plastered_wall_02`, `brushed_concrete`, `asphalt_02`, `concrete_pavers`, `brown_planks_05`, `clay_roof_tiles`, `leafy_grass`, `granite_tile`, `granite_tile_02` | Yes, inside GLBs where the photographic materials are used |
| HDRI | `kloofendal_48d_partly_cloudy_puresky` (Greg Zaal). The 1k file is served as `public/real/sky_1k.hdr` (MD5 matches Poly Haven's file) | Yes |
| HDRI | `palermo_sidewalk` (2k), lighting for character renders in `blender/characters/build.py` | Only in the portrait renders |

### MakeHuman and MPFB (CC0 1.0)

[`blender/characters/`](blender/characters) builds bodies, skins, hair shells and garments with the MPFB2 Blender extension and the `makehuman_system_assets` pack, whose assets and exported output are CC0. MPFB itself (GPL-3.0) is a build tool and is not shipped. See blocker 2 for which pipeline the shipped characters actually use.

### Motion capture

- **CMU Graphics Lab Motion Capture Database**, via the cgspeed "MotionBuilder-friendly" BVH conversion. Retargeted by [`blender/characters/retarget.py`](blender/characters/retarget.py) into `idle`, `walk`, `run` and `jump` clips. CMU's terms: free to use, modify and redistribute, including commercially; selling the raw data itself is not allowed. Credit: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217."
- **Meshy animation library**: see blocker 3.

### Fonts

All font files in the repository are used only to render sign and texture images; the rendered PNGs are what ships.

| Font | Files | Licence |
| --- | --- | --- |
| Montserrat | `blender/signs/mtr/Montserrat-VF.ttf`, `blender/signs/frontage/src/Montserrat.ttf` | SIL OFL 1.1, © The Montserrat Project Authors |
| Noto Sans Kannada Bold | `blender/signs/{mtr,mokobara,avenue_dressing/src,frontage/src,street/src}/NotoSansKannada-Bold.ttf` | SIL OFL 1.1, © Google Inc. |
| Noto Serif Kannada | `blender/signs/frontage/src/NotoSerifKannada.ttf` | SIL OFL 1.1, © The Noto Project Authors |
| Archivo Bold | `blender/signs/mtr/Archivo-Bold.ttf` | SIL OFL 1.1, © The Archivo Project Authors |
| Archivo Black | `blender/signs/frontage/src/ArchivoBlack-Regular.ttf` | SIL OFL 1.1, © The Archivo Black Project Authors |
| Baloo Tamma 2 | `blender/signs/frontage/src/BalooTamma2.ttf` | SIL OFL 1.1, © The Baloo 2 Project Authors |
| Oswald | `blender/signs/frontage/src/Oswald.ttf` | SIL OFL 1.1, © The Oswald Project Authors |
| Pacifico | `blender/signs/frontage/src/Pacifico-Regular.ttf` | SIL OFL 1.1, © The Pacifico Project Authors |
| Playfair Display | `blender/signs/frontage/src/PlayfairDisplay.ttf` | SIL OFL 1.1, © The Playfair Display Project Authors |
| Marcellus | `blender/signs/paperandpie/Marcellus-Regular.ttf` (licence text in `Marcellus-OFL.txt`) | SIL OFL 1.1, © Brian J. Bonislawsky (Astigmatic) |
| Cinzel Bold and Black | `blender/signs/toit/fonts/Cinzel-*.ttf` | SIL OFL 1.1, © The Cinzel Project Authors |
| Arvo Bold | `blender/signs/toit/fonts/Arvo-Bold.ttf` | SIL OFL 1.1 as published on Google Fonts, © Anton Koovit. The embedded licence URL points to korkork.com: confirm this copy is the OFL release. |
| Yellowtail | `blender/signs/mokobara/Yellowtail.woff2` | Apache-2.0 as published on Google Fonts (Astigmatic). The name table was not readable here: confirm the copy's licence. |
| DejaVu Sans and Serif | System fonts on the build box, used by several Pillow texture scripts | Bitstream Vera / DejaVu licence (free, redistributable) |
| Figtree | Referenced by `blender/signs/signs.html` but not in the repository | SIL OFL 1.1 (Google Fonts) |
| Geist, Geist Mono | Loaded by the web app through `next/font/google` (`app/layout.tsx`) | SIL OFL 1.1, © Vercel |

OFL fonts may be bundled and redistributed with the project as long as each font keeps its copyright notice and licence; add the OFL text next to each font file before release (only Marcellus has one today).

### Photos

- `blender/signs/mtr/photo_himalaya.jpg`: crop of "Panorama Kangchenjunga range from Sikkim" by Carsten Nebel, CC BY-SA 3.0, via Wikimedia Commons. Used in `blender/signs/mtr/tex_word_chrome.png` and the MTR landmark (blocker 6).
- `blender/signs/araku/tins_atlas.jpg`: ARAKU product photos (blocker 4).

### Map data

- **OpenStreetMap** (ODbL 1.0). [`blender/osm/fetch.py`](blender/osm/fetch.py) fetches the Indiranagar extract from Overpass for the OSM build path. The audio zones (`public/indiranagar/audio/zones.json`: temple, park and stall names and positions) look OSM-derived. Required attribution: "© OpenStreetMap contributors", with a link to <https://www.openstreetmap.org/copyright>. Show it in the app as well as here.
- The default map uses the street plan in `blender/plate/plate_b_plan.svg` (blocker 5).

### Code and binaries shipped as files

- **Draco decoder** (`public/draco/`): Google Draco, Apache-2.0. The files are byte-identical to `three/examples/jsm/libs/draco/gltf/` from three r187.

### npm dependencies

Summary from `pnpm licenses list` (210 packages including dev dependencies):

| Licence | Packages |
| --- | --- |
| MIT | 174 |
| Apache-2.0 | 15 |
| ISC | 10 |
| BSD-2-Clause | 2 (eslint-scope, estraverse) |
| BSD-3-Clause | 2 (ieee754, source-map-js) |
| MPL-2.0 | 2 (lightningcss, build only) |
| LGPL-3.0-or-later | 1 (`@img/sharp-libvips`, a native binary pulled in by Next.js image optimisation; not bundled into the client) |
| CC-BY-4.0 | 1 (caniuse-lite, data) |
| BlueOak-1.0.0 | 1 (graceful-fs) |
| CC0-1.0 | 1 (n8ao) |
| Zlib | 1 (postprocessing) |

All of these are compatible with releasing this project's code under MIT.

### Job and venue data

- `data/jobs/*.json` are snapshots of public job listings from each company's careers feed (sources in [`data/jobs/sources.json`](data/jobs/sources.json)). The listings are the companies' content, shown with links back to the original postings.
- `data/jobs/hotspots.json` holds short venue descriptions written for this project, with links to their sources.

## Trademarks

Every name and logo below belongs to its owner and appears only to identify the real place or company. None of them is covered by this project's licences. See [TRADEMARKS.md](TRADEMARKS.md).

| Owner | Where it appears | Source of the artwork |
| --- | --- | --- |
| Postman | `landmark-postman.glb`, `public/indiranagar/{logos,jobs}/postman.svg`, `blender/signs/postman/` | Official SVGs from voyager.postman.com |
| Devfolio (and its "2586 Labs" sign) | `landmark-devfolio.glb`, logos, jobs, the techie's hoodie, `blender/signs/devfolio/`, `blender/signs/tex_*` | Official brand artwork (source URL not recorded) |
| Pixxel | `landmark-pixxel.glb`, logos, jobs, `blender/signs/pixxel/` | media-kit.pixxel.space |
| Mokobara | `landmark-mokobara.glb`, logos, jobs, `blender/signs/mokobara/` | Official SVG wordmark (source URL not recorded) |
| Chumbak | `landmark-chumbak.glb`, logos, jobs, `blender/signs/chumbak/` (logo and owl; facade patterns drawn in Chumbak's style) | chumbak.com |
| Kinara Capital | `landmark-kinara.glb`, logos, jobs, `blender/signs/kinara/` | kinaracapital.com |
| Toit | `landmark-toit.glb`, logos, `blender/signs/toit/` | toit.in |
| MTR (Mavalli Tiffin Rooms) | `landmark-mtr.glb`, logos, `blender/signs/mtr/` | mavallitiffinrooms.com; fascia logotype hand-traced from photos |
| The Rameshwaram Cafe | `landmark-rameshwaram.glb`, logos, `blender/signs/rameshwaram/` | therameshwaramcafe.org |
| Paper & Pie | `landmark-paperandpie.glb`, logos, `blender/signs/paperandpie/` | paperandpie.in |
| ARAKU Coffee | `landmark-araku.glb`, logos, `blender/signs/araku/` | arakucoffee.in |
| Swiggy | The `swiggy` character's tee and bag (`blender/characters/specs.py`, `blender/characters2/chars.py`) | 2024 logo SVG from Wikipedia |
| Kingfisher (United Breweries) | The `collegeguy` character's bottle label | Logo from Wikipedia, label layout approximated |
| BMTC | Bus livery and signs (`blender/signs/street/`) | `bmtc_logo.jpg`, source not recorded |
| Namma Metro (BMRCL) | Metro signs and construction board (`blender/signs/street/`) | Wikimedia Commons "Namma Metro Logo.png", recorded as public domain in `blender/props/construction.py` (verify the file page) |

The shop fronts along 100 Feet Road (`blender/signs/frontage/shops.json`) use fictional names on purpose.

## Original work

Everything else (the Blender scripts, the generated textures and atlases in `blender/signs/`, the procedural buildings, props, vehicles, trees and the exported GLBs, apart from the third-party parts above) was made for this project. Code is under [LICENSE](LICENSE) and original assets under [LICENSE-ASSETS.md](LICENSE-ASSETS.md).
