// The /assets catalogue: which category each open-sourced file belongs to and
// which licence applies to it. The licence mapping mirrors LICENSE-ASSETS.md,
// CREDITS.md and TRADEMARKS.md; update it when those files change.

export type AssetCategory =
  | "models"
  | "audio"
  | "images"
  | "data"
  | "environment"
  | "logos";

export type LicenceId =
  | "cc-by-4.0"
  | "odbl-1.0"
  | "cc0-1.0"
  | "trademark"
  | "game-use";

export interface AssetLicence {
  id: LicenceId;
  /** Extra conditions or exclusions for this one file. */
  notes: string[];
}

export interface AssetEntry {
  path: string;
  bytes: number;
  category: AssetCategory;
  /** "bucket": Cloudflare R2 (NEXT_PUBLIC_ASSET_BASE); "site": in git under public/. */
  source: "bucket" | "site";
  licence: AssetLicence;
  /** Site path of a pre-rendered thumbnail (models only), if one exists. */
  thumb?: string;
}

/** "landmark-paperandpie.glb" -> "Landmark Paperandpie". */
export const titleOf = (assetPath: string) =>
  (assetPath.split("/").at(-1) ?? assetPath)
    .replace(/\.[^.]+$/u, "")
    .split(/[-_\s]+/u)
    .filter(Boolean)
    .map((word) => `${word.charAt(0).toUpperCase()}${word.slice(1)}`)
    .join(" ");

export const CATEGORIES: { id: AssetCategory; label: string }[] = [
  { id: "models", label: "3D models" },
  { id: "audio", label: "Audio" },
  { id: "images", label: "Renders & images" },
  { id: "data", label: "Data" },
  { id: "environment", label: "Environment / HDR" },
  { id: "logos", label: "Logos" },
];

export const OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright";
export const CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/";
export const ODBL_URL = "https://opendatacommons.org/licenses/odbl/1-0/";
export const CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/";

export const PROJECT_CREDIT =
  "Indiranagar 3D map assets by blr startup club contributors, CC BY 4.0.";

export const OSM_CREDIT = `Map data © OpenStreetMap contributors, ODbL 1.0 (${OSM_COPYRIGHT_URL}).`;

export const LICENCES: Record<
  LicenceId,
  { label: string; short: string; summary: string; url: string | null }
> = {
  "cc-by-4.0": {
    label: "CC BY 4.0",
    short: "CC BY 4.0",
    summary:
      "Original work made for this project. Share and adapt for any purpose, including commercially, with credit.",
    url: CC_BY_URL,
  },
  "cc0-1.0": {
    label: "CC0 1.0 (Poly Haven)",
    short: "CC0",
    summary: "Public domain dedication. No conditions; credited anyway.",
    url: CC0_URL,
  },
  "odbl-1.0": {
    label: "ODbL 1.0 (OpenStreetMap-derived)",
    short: "ODbL",
    summary:
      "OpenStreetMap-derived data. Credit “© OpenStreetMap contributors”; adapted databases must stay under the ODbL.",
    url: ODBL_URL,
  },
  trademark: {
    label: "Trademark, not licensed",
    short: "Trademark",
    summary:
      "Logos belong to their owners and appear for identification only. No licence is granted; remove them from forks.",
    url: null,
  },
  "game-use": {
    label: "For use with this game",
    short: "Game use",
    summary:
      "Provided for use with this game. The original source is not recorded, so this project does not relicense these files.",
    url: null,
  },
};

const NOTE_OSM =
  "Built from the street plan drawn with OpenStreetMap as the reference: reuse must also credit “© OpenStreetMap contributors” (ODbL 1.0).";

const NOTE_TRADEMARK_SIGNS =
  "Logos, signage and brand artwork in it are trademarks of their owners and not covered by CC BY (see TRADEMARKS.md).";

const NOTE_TRADEMARK_RENDER =
  "Logos visible in the render are trademarks of their owners and not covered by CC BY.";

const NOTE_STREET_BRANDS =
  "BMTC and Namma Metro (BMRCL) liveries and signs are trademarks of their owners.";

const CHARACTER_BRANDS = new Map([
  [
    "collegeguy",
    "The Kingfisher bottle label is a trademark of United Breweries.",
  ],
  ["swiggy", "The Swiggy tee and bag carry Swiggy's trademark."],
  ["techie", "The Devfolio hoodie carries Devfolio's trademark."],
]);

const licence = (id: LicenceId, ...notes: string[]): AssetLicence => ({
  id,
  notes,
});

const basename = (path: string) => path.slice(path.lastIndexOf("/") + 1);
const stem = (path: string) => basename(path).replace(/\.[^.]+$/u, "");

const characterLicence = (path: string): AssetLicence => {
  const brand = CHARACTER_BRANDS.get(stem(path));

  return brand ? licence("cc-by-4.0", brand) : licence("cc-by-4.0");
};

const landmarkLicence = (path: string): AssetLicence => {
  const notes = [NOTE_TRADEMARK_SIGNS];
  const name = stem(path).replace("landmark-", "");

  if (name === "araku") {
    notes.push(
      "The ARAKU product photos on the shelves are © ARAKU Coffee and not covered by this project's licences."
    );
  }

  if (name === "mtr") {
    notes.push(
      "The fascia texture contains Carsten Nebel's photo “Panorama Kangchenjunga range from Sikkim”, CC BY-SA 3.0; that part stays under CC BY-SA 3.0."
    );
  }

  notes.push("Includes Poly Haven plants and textures (CC0).");

  return { id: "cc-by-4.0", notes };
};

// LICENSE-ASSETS.md: zones.json uses OSM place names and positions (ODbL).
const OSM_DATA = new Set(["indiranagar/audio/zones.json"]);

// Built from the OSM-referenced street plan: Produced Works that stay CC BY
// 4.0 but must carry the OpenStreetMap credit.
const MAP_DERIVED = new Set([
  "indiranagar/district.glb",
  "indiranagar/lods.glb",
  "indiranagar/avenue.glb",
  "indiranagar/outskirts.glb",
  "indiranagar/colliders.json",
  "indiranagar/avenue_colliders.json",
  "indiranagar/lanes.json",
]);

/** The licence for one asset path, as LICENSE-ASSETS.md and CREDITS.md state it. */
export const licenceFor = (path: string): AssetLicence => {
  if (
    path.startsWith("indiranagar/logos/") ||
    path.startsWith("indiranagar/jobs/")
  ) {
    return licence(
      "trademark",
      "Trademark of its owner, shown for identification only. Not licensed by this project (see TRADEMARKS.md)."
    );
  }

  if (path.startsWith("indiranagar/characters/")) {
    return characterLicence(path);
  }

  if (path.startsWith("indiranagar/audio/") && path.endsWith(".mp3")) {
    return licence(
      "game-use",
      "Original source not recorded; not relicensed under CC BY 4.0."
    );
  }

  if (OSM_DATA.has(path)) {
    return licence(
      "odbl-1.0",
      "OpenStreetMap place names and positions: © OpenStreetMap contributors."
    );
  }

  if (path === "real/sky_1k.hdr") {
    return licence(
      "cc0-1.0",
      "Poly Haven HDRI “kloofendal_48d_partly_cloudy_puresky” by Greg Zaal."
    );
  }

  if (basename(path).startsWith("landmark-")) {
    return landmarkLicence(path);
  }

  if (basename(path).startsWith("render-")) {
    return licence("cc-by-4.0", NOTE_TRADEMARK_RENDER);
  }

  if (MAP_DERIVED.has(path)) {
    return path.endsWith(".glb")
      ? licence(
          "cc-by-4.0",
          NOTE_OSM,
          "Includes Poly Haven models and textures (CC0)."
        )
      : licence("cc-by-4.0", NOTE_OSM);
  }

  if (path === "indiranagar/props.glb" || path === "indiranagar/vehicles.glb") {
    return licence("cc-by-4.0", NOTE_STREET_BRANDS);
  }

  return licence("cc-by-4.0");
};

const EXTENSION_CATEGORY = new Map<string, AssetCategory>([
  ["glb", "models"],
  ["hdr", "environment"],
  ["jpg", "images"],
  ["json", "data"],
  ["mp3", "audio"],
  ["png", "images"],
  ["svg", "images"],
  ["webp", "images"],
]);

export const extensionOf = (path: string) =>
  path.slice(path.lastIndexOf(".") + 1).toLowerCase();

export const categoryFor = (path: string): AssetCategory => {
  if (
    path.startsWith("indiranagar/logos/") ||
    path.startsWith("indiranagar/jobs/")
  ) {
    return "logos";
  }

  return EXTENSION_CATEGORY.get(extensionOf(path)) ?? "data";
};

export const fileName = basename;

const KB = 1024;
const MB = KB * KB;

export const formatBytes = (bytes: number): string => {
  if (bytes >= MB) {
    return `${(bytes / MB).toFixed(1)} MB`;
  }

  if (bytes >= KB) {
    return `${Math.round(bytes / KB)} KB`;
  }

  return `${bytes} B`;
};

/** ATTRIBUTION.txt for a download: the credit lines and every file's licence. */
export const attributionText = (assets: AssetEntry[], pageUrl: string) => {
  const lines = [
    "Indiranagar 3D map: open assets",
    "",
    `Downloaded from ${pageUrl}`,
    "",
    "Credit for the project's original assets:",
    `  ${PROJECT_CREDIT}`,
    "",
    "Credit for map data (the street plan was drawn with OpenStreetMap as the reference):",
    `  ${OSM_CREDIT}`,
    "",
    "Licences used below:",
  ];

  for (const [id, info] of Object.entries(LICENCES)) {
    const label = info.label === info.short ? "" : ` (${info.label})`;

    lines.push(
      `  ${info.short}${label}: ${info.summary}${info.url ? ` ${info.url}` : ""}`
    );

    if (id === "trademark") {
      lines.push("    See TRADEMARKS.md in this archive.");
    }
  }

  lines.push(
    "",
    "The full terms are in LICENSE-ASSETS.md and TRADEMARKS.md in this archive.",
    "",
    "Files:"
  );

  for (const asset of assets) {
    lines.push(`  ${asset.path}  [${LICENCES[asset.licence.id].short}]`);

    for (const note of asset.licence.notes) {
      lines.push(`      ${note}`);
    }
  }

  return `${lines.join("\n")}\n`;
};
