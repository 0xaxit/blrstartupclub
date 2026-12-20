# Asset licence

## What this licence covers

The original 3D models, textures, sign and texture atlases, and renders made for this project are licensed under the **Creative Commons Attribution 4.0 International licence (CC BY 4.0)**: <https://creativecommons.org/licenses/by/4.0/legalcode>.

That includes:

- the GLB exports in `public/indiranagar/` and served from the project's asset bucket (`district.glb`, `props.glb`, `avenue.glb`, `outskirts.glb`, `lods.glb`, `vehicles.glb`, `landmark-*.glb`), minus the excluded parts below;
- the generated images in `blender/signs/` (atlases, decals, grime, street furniture, fictional shop signs);
- the six playable characters (`characters/*.glb` and their `.webp` portraits) and their animation clips, which were generated with Tripo and Meshy and finished in Blender for this project (both services' terms allow redistribution);
- the Cycles renders (`render-*.webp`) and `docs/screenshot.webp`, minus the logos visible in them;
- the derived data files (`manifest.json`, `colliders.json`, `avenue_colliders.json`, `lanes.json`), except where they derive from OpenStreetMap (see below).

You can browse and download every asset, one at a time or as a zip, at the game's `/assets` page.

You may share and adapt these assets for any purpose, including commercially, as long as you give appropriate credit. A suitable credit is:

> Indiranagar 3D map assets by blr startup club contributors, CC BY 4.0.

The source code is licensed separately under the MIT licence in [LICENSE](LICENSE).

## What this licence does not cover

The following keep their own licences or remain the property of their owners. They are listed in detail in [CREDITS.md](CREDITS.md).

1. **Trademarks.** Company names, logos, wordmarks, signage and recognisable brand artwork (Postman, Devfolio, Pixxel, Mokobara, Chumbak, Kinara Capital, Toit, MTR, The Rameshwaram Cafe, Paper & Pie, ARAKU Coffee, Swiggy, Kingfisher, BMTC, Namma Metro and any other brand). This applies to the logo files, to every texture and mesh that reproduces them (for example the extruded sign letters and logo decals inside the `landmark-*.glb` files and character models), and to their appearance in renders and screenshots. See [TRADEMARKS.md](TRADEMARKS.md).
2. **Third-party assets** under their own licences: Poly Haven models, textures and HDRIs (CC0), MakeHuman assets (CC0), CMU motion capture data, fonts (SIL OFL 1.1 or Apache-2.0), the Draco decoder (Apache-2.0), OpenStreetMap data (ODbL 1.0).
3. **Share-alike material:** `blender/signs/mtr/photo_himalaya.jpg` and the texture made from it, `blender/signs/mtr/tex_word_chrome.png`, are under CC BY-SA 3.0 (photo by Carsten Nebel).
4. **OpenStreetMap-derived map data.** The street plan `blender/plate/plate_b_plan.svg` was drawn by hand using OpenStreetMap as the reference, and `audio/zones.json` uses OSM place names and positions. These are available under the **Open Database Licence 1.0 (ODbL)**, © OpenStreetMap contributors. The models and renders built from the plan are Produced Works under the ODbL: they stay under CC BY 4.0, but any reuse must also carry the credit "© OpenStreetMap contributors" with a link to <https://www.openstreetmap.org/copyright>.
5. **ARAKU product photos** (`blender/signs/araku/tins_atlas.jpg`, shown on the shelves in `landmark-araku.glb`) are ARAKU Coffee's copyright and are included only to depict the real store.
6. **Audio clips** (`public/indiranagar/audio/`): their original source is not recorded, so this project does not relicense them. They are provided for use with this game.
7. **Job listings** in `data/jobs/`, which are the companies' own content.
