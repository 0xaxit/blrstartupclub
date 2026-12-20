# Credits and asset provenance

This file lists every third-party thing the game ships or the asset pipeline uses, where it came from and under which licence. It is the basis for the licensing in [LICENSE](LICENSE), [LICENSE-ASSETS.md](LICENSE-ASSETS.md) and [TRADEMARKS.md](TRADEMARKS.md).

"Shipped" means the file reaches players: it is in `public/` or inside a runtime asset (GLB, audio, HDR) served from Cloudflare R2. "Pipeline" means it is only used to build assets.

## Licensing decisions

The maintainers settled these open questions before the release (December 2026):

| Item | Decision |
| --- | --- |
| **Audio clips** in `public/indiranagar/audio/` (ambiences, birds, vehicles, honks, footsteps, UI, 30 Kannada voice shouts) | Shipped from the asset bucket. Their original source is not recorded, so they are not relicensed under CC BY 4.0 (see [LICENSE-ASSETS.md](LICENSE-ASSETS.md)). |
| **The six playable characters** (`characters/*.glb` and `.webp` portraits) and their animation clips | Built by the maintainer in Blender for this project. Original work under CC BY 4.0. |
| **ARAKU product shots** (`blender/signs/araku/tins_atlas.jpg`, on the shelves in `landmark-araku.glb`) | Kept as is. ARAKU Coffee's copyright, downloaded from arakucoffee.in by `blender/signs/araku/fetch_assets.py`; not covered by this project's licences. |
| **Street plan** `blender/plate/plate_b_plan.svg` (the source of every road, park and lake in the map) | Drawn by hand using OpenStreetMap as the reference. The plan is ODbL 1.0 and everything built from it carries the OpenStreetMap credit below. |
| **MTR fascia texture** `blender/signs/mtr/tex_word_chrome.png` | Kept as is under CC BY-SA 3.0, because it contains a crop of Carsten Nebel's photo "Panorama Kangchenjunga range from Sikkim" (`photo_himalaya.jpg`). |
| **Brand logos and likenesses** (all companies listed under "Trademarks") | Kept as is. This is a non-commercial fan project; the marks remain their owners'. See [TRADEMARKS.md](TRADEMARKS.md). |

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

[`blender/characters/`](blender/characters) builds bodies, skins, hair shells and garments with the MPFB2 Blender extension and the `makehuman_system_assets` pack, whose assets and exported output are CC0. MPFB itself (GPL-3.0) is a build tool and is not shipped. The shipped characters were built by the maintainer in Blender (see "Licensing decisions").

### Motion capture

- **CMU Graphics Lab Motion Capture Database**, via the cgspeed "MotionBuilder-friendly" BVH conversion. Retargeted by [`blender/characters/retarget.py`](blender/characters/retarget.py) into `idle`, `walk`, `run` and `jump` clips. CMU's terms: free to use, modify and redistribute, including commercially; selling the raw data itself is not allowed. Credit: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217."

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
| Arvo Bold | `blender/signs/toit/fonts/Arvo-Bold.ttf` | SIL OFL 1.1, © Anton Koovit (the Google Fonts release; replaced the earlier copy with the `google/fonts` file) |
| Yellowtail | `blender/signs/mokobara/Yellowtail.woff2` | Apache-2.0, © Brian J. Bonislawsky (Astigmatic); the name table states Apache 2.0 and the Google Fonts release is under `apache/yellowtail` |
| DejaVu Sans and Serif | System fonts on the build machine, used by several Pillow texture scripts | Bitstream Vera / DejaVu licence (free, redistributable) |
| Figtree | Referenced by `blender/signs/signs.html` but not in the repository | SIL OFL 1.1 (Google Fonts) |
| Geist, Geist Mono | Loaded by the web app through `next/font/google` (`app/layout.tsx`) | SIL OFL 1.1, © Vercel |

OFL fonts may be bundled and redistributed with the project as long as each font keeps its copyright notice and licence. Each font folder holds the licence text taken from the [google/fonts](https://github.com/google/fonts) repository: `OFL-<Family>.txt` per OFL family (Marcellus keeps `Marcellus-OFL.txt`) and `LICENSE-2.0.txt` for Yellowtail (Apache-2.0). The copyright line in a licence file is the upstream one and can differ from the one inside an older font file (for example Noto Sans Kannada, whose font says © Google Inc. 2018 and whose upstream licence says © The Noto Project Authors).

### Photos

- `blender/signs/mtr/photo_himalaya.jpg`: crop of "Panorama Kangchenjunga range from Sikkim" by Carsten Nebel, CC BY-SA 3.0, via Wikimedia Commons. Used in `blender/signs/mtr/tex_word_chrome.png` and the MTR landmark.
- `blender/signs/araku/tins_atlas.jpg`: ARAKU product photos, © ARAKU Coffee.

### Map data

- **OpenStreetMap** (ODbL 1.0). [`blender/osm/fetch.py`](blender/osm/fetch.py) fetches the Indiranagar extract from Overpass for the OSM build path. The audio zones (`public/indiranagar/audio/zones.json`: temple, park and stall names and positions) are OSM-derived. Required attribution: "© OpenStreetMap contributors", with a link to <https://www.openstreetmap.org/copyright>. Show it in the app as well as here.
- The default map uses the street plan in `blender/plate/plate_b_plan.svg`, drawn by hand from OpenStreetMap, so it carries the same attribution.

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
