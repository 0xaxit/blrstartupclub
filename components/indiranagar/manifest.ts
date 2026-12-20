// Data contract written by the Blender pipeline to
// public/indiranagar/manifest.json. Coordinates are three.js metres:
// x = east, y = up, z = -north.

import { assetUrl } from "./asset-url";

// This module *is* the parse step at the I/O boundary, so it has to inspect
// raw JSON; the anti-slop rules below target code past that boundary.
/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/no-unknown-parameters, anti-slop/no-unsafe-dictionary-type */

export const MANIFEST_URL = assetUrl("/indiranagar/manifest.json");

export interface ManifestBounds {
  minX: number;
  maxX: number;
  minZ: number;
  maxZ: number;
}

export interface ManifestLayer {
  id: string;
  url: string;
  /** Eager layers load before any landmark; the rest stream in afterwards. */
  eager: boolean;
  /**
   * False for layers that deliberately extend past `bounds` (the outskirts
   * ring): they get no plate clip planes. Defaults to true.
   */
  clip: boolean;
}

/** The built city ring around the plate (three.js metres), when exported. */
export interface ManifestOutskirts extends ManifestBounds {
  /** Width of the flat painted far-city apron beyond the ring, metres. */
  apron: number;
}

export interface Landmark {
  id: string;
  name: string;
  tagline: string;
  /** Pin and fly-to anchor only; the GLB itself is baked in world space. */
  x: number;
  z: number;
  height: number;
  url: string;
  /** Optional Cycles still for the "Cycles render" view. */
  render?: string;
  /** Unit (x, z) direction from the landmark towards a flattering front-left camera. */
  view?: [number, number];
}

export interface AvenueOffice {
  id: string;
  side: "west" | "east";
  /** Metres along the polyline from its first point. */
  s: number;
}

export interface Avenue {
  name: string;
  /** Centreline as [x, z] pairs, first point to last. */
  polyline: [number, number][];
  width: number;
  /** Lateral offset of the footpath's centre line from the road axis. */
  footCentre: number;
  /** Lateral offset of the building line; the walkable corridor edge. */
  buildingLine: number;
  offices: AvenueOffice[];
}

/**
 * Food / culture hotspot (Toit, MTR, ...). Written by the integrator from
 * blender/landmarks/<id>.py; absent in older builds. Unlike offices a hotspot
 * may have no GLB of its own (baked into the avenue layer).
 */
export interface Hotspot {
  id: string;
  kind: "hotspot";
  name: string;
  tagline: string;
  /** e.g. "brewpub", "cafe", "tiffin", "bakery". */
  category: string;
  x: number;
  z: number;
  height: number;
  /** Door / counter point the player walks up to; defaults to (x, z). */
  entrance?: [number, number];
  /** Interaction radius around the entrance, metres. */
  radius?: number;
  url?: string;
  render?: string;
}

export interface Manifest {
  version: number;
  origin: { lat: number; lon: number };
  bounds: ManifestBounds;
  layers: ManifestLayer[];
  landmarks: Landmark[];
  /** Food hotspots; empty when the build has none. */
  hotspots: Hotspot[];
  /** The main street the offices line up along; absent in older builds. */
  avenue?: Avenue;
  /** True while the files are generated stand-ins, not the Blender export. */
  placeholder?: boolean;
  /** City ring beyond the plate; absent in builds without it. */
  outskirts?: ManifestOutskirts;
}

type UnknownRecord = Record<string, unknown>;

const isRecord = (value: unknown): value is UnknownRecord =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const readNumber = (record: UnknownRecord, key: string): number => {
  const value = record[key];

  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new TypeError(`manifest: "${key}" must be a finite number`);
  }

  return value;
};

const readString = (record: UnknownRecord, key: string): string => {
  const value = record[key];

  if (typeof value !== "string" || value.length === 0) {
    throw new TypeError(`manifest: "${key}" must be a non-empty string`);
  }

  return value;
};

const readRecord = (record: UnknownRecord, key: string): UnknownRecord => {
  const value = record[key];

  if (!isRecord(value)) {
    throw new TypeError(`manifest: "${key}" must be an object`);
  }

  return value;
};

const readArray = (record: UnknownRecord, key: string): UnknownRecord[] => {
  const value = record[key];

  if (!(Array.isArray(value) && value.every(isRecord))) {
    throw new TypeError(`manifest: "${key}" must be an array of objects`);
  }

  return value;
};

const parseLayer = (layer: UnknownRecord): ManifestLayer => ({
  clip: layer.clip !== false,
  eager: layer.eager === true,
  id: readString(layer, "id"),
  url: assetUrl(readString(layer, "url")),
});

const readView = (landmark: UnknownRecord): [number, number] | undefined => {
  const { view } = landmark;

  if (!Array.isArray(view) || view.length !== 2) {
    return undefined;
  }

  const [x, z] = view;

  if (typeof x !== "number" || typeof z !== "number") {
    return undefined;
  }

  return [x, z];
};

const parseLandmark = (landmark: UnknownRecord): Landmark => ({
  height: readNumber(landmark, "height"),
  id: readString(landmark, "id"),
  name: readString(landmark, "name"),
  render:
    typeof landmark.render === "string" && landmark.render.length > 0
      ? assetUrl(landmark.render)
      : undefined,
  tagline: typeof landmark.tagline === "string" ? landmark.tagline : "",
  url: assetUrl(readString(landmark, "url")),
  view: readView(landmark),
  x: readNumber(landmark, "x"),
  z: readNumber(landmark, "z"),
});

const readPoint = (value: unknown): [number, number] | null => {
  if (!Array.isArray(value) || value.length < 2) {
    return null;
  }

  const [x, z] = value;

  return typeof x === "number" && typeof z === "number" ? [x, z] : null;
};

const readOffice = (value: UnknownRecord): AvenueOffice | null => {
  const { id, side, s } = value;

  if (
    typeof id !== "string" ||
    typeof s !== "number" ||
    (side !== "west" && side !== "east")
  ) {
    return null;
  }

  return { id, s, side };
};

// Optional block: any malformed piece drops the avenue instead of failing
// the whole manifest.
const parseAvenue = (value: unknown): Avenue | undefined => {
  if (!isRecord(value) || !Array.isArray(value.polyline)) {
    return undefined;
  }

  const polyline = value.polyline
    .map(readPoint)
    .filter((point): point is [number, number] => point !== null);

  const offsets = isRecord(value.offsets) ? value.offsets : {};
  const { name, width } = value;
  const footCentre = offsets.footpath_centre;
  const buildingLine = offsets.building_line;

  if (
    polyline.length < 2 ||
    typeof name !== "string" ||
    typeof width !== "number" ||
    typeof footCentre !== "number" ||
    typeof buildingLine !== "number"
  ) {
    return undefined;
  }

  const offices: AvenueOffice[] = [];

  for (const raw of Array.isArray(value.offices) ? value.offices : []) {
    const office = isRecord(raw) ? readOffice(raw) : null;

    if (office) {
      offices.push(office);
    }
  }

  return { buildingLine, footCentre, name, offices, polyline, width };
};

const optionalString = (value: unknown): string | undefined =>
  typeof value === "string" && value.length > 0 ? value : undefined;

const optionalAsset = (value: unknown): string | undefined => {
  const path = optionalString(value);

  return path === undefined ? undefined : assetUrl(path);
};

// Optional block: a malformed hotspot is dropped, never fails the manifest.
const parseHotspot = (value: unknown): Hotspot | null => {
  if (!isRecord(value)) {
    return null;
  }

  const { id, name, x, z } = value;

  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    typeof x !== "number" ||
    typeof z !== "number"
  ) {
    return null;
  }

  return {
    category: optionalString(value.category) ?? "food",
    entrance: readPoint(value.entrance) ?? undefined,
    height: typeof value.height === "number" ? value.height : 0,
    id,
    kind: "hotspot",
    name,
    radius: typeof value.radius === "number" ? value.radius : undefined,
    render: optionalAsset(value.render),
    tagline: optionalString(value.tagline) ?? "",
    url: optionalAsset(value.url),
    x,
    z,
  };
};

const parseHotspots = (value: unknown): Hotspot[] =>
  Array.isArray(value)
    ? value
        .map(parseHotspot)
        .filter((hotspot): hotspot is Hotspot => hotspot !== null)
    : [];

// Optional block: a malformed ring is dropped, never fails the manifest.
const parseOutskirts = (value: unknown): ManifestOutskirts | undefined => {
  if (!isRecord(value)) {
    return undefined;
  }

  const { minX, maxX, minZ, maxZ, apron } = value;

  if (
    typeof minX !== "number" ||
    typeof maxX !== "number" ||
    typeof minZ !== "number" ||
    typeof maxZ !== "number"
  ) {
    return undefined;
  }

  return {
    apron: typeof apron === "number" ? apron : 0,
    maxX,
    maxZ,
    minX,
    minZ,
  };
};

export const parseManifest = (data: unknown): Manifest => {
  if (!isRecord(data)) {
    throw new TypeError("manifest: root must be an object");
  }

  const origin = readRecord(data, "origin");
  const bounds = readRecord(data, "bounds");

  return {
    avenue: parseAvenue(data.avenue),
    bounds: {
      maxX: readNumber(bounds, "maxX"),
      maxZ: readNumber(bounds, "maxZ"),
      minX: readNumber(bounds, "minX"),
      minZ: readNumber(bounds, "minZ"),
    },
    hotspots: parseHotspots(data.hotspots),
    landmarks: readArray(data, "landmarks").map(parseLandmark),
    layers: readArray(data, "layers").map(parseLayer),
    origin: { lat: readNumber(origin, "lat"), lon: readNumber(origin, "lon") },
    outskirts: parseOutskirts(data.outskirts),
    placeholder: data.placeholder === true,
    version: readNumber(data, "version"),
  };
};
