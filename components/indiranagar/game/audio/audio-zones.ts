// Pure geometry for the soundscape: where the player is relative to the
// avenue, parks and trees, temples, stalls and the metro viaduct. No audio
// calls here, so it is easy to reason about and to test.

import type { ZoneData, ZonePoint } from "./audio-types";

export interface Point2 {
  x: number;
  z: number;
}

export interface WorldAudioGeometry {
  /** Avenue centreline, [x, z] pairs. */
  avenue: readonly (readonly [number, number])[];
  zones: ZoneData;
  /** Metro stations; the viaduct runs through them. */
  stations: readonly ZonePoint[];
  /** Eateries the player can walk up to; vendors call near them. */
  eateries: readonly ZonePoint[];
}

export interface ZoneMix {
  /** 0.1 (far) .. 1 (at the kerb): how loud the avenue traffic bed is. */
  avenue: number;
  /** 0..1 how green it is (park interior or tree cover). */
  green: number;
  /** 0..1 tree cover only (for leaf rustle). */
  trees: number;
  templeDistance: number;
  temple: ZonePoint | null;
  stallDistance: number;
  stall: ZonePoint | null;
  stationDistance: number;
  station: ZonePoint | null;
  /** Distance to the metro viaduct line, metres. */
  metroDistance: number;
  busStopDistance: number;
  busStop: ZonePoint | null;
}

const AVENUE_NEAR = 14;
const AVENUE_SCALE = 70;
const AVENUE_FLOOR = 0.1;
const PARK_FADE = 28;
const TREE_SCALE = 45;
const TREE_NORM = 40;
const VIADUCT_HALF_LENGTH = 340;

const clamp01 = (value: number): number => Math.min(1, Math.max(0, value));

/**
 * Graphics settings: points of interest farther than this many metres are
 * ignored (no temple bell, stall or station far across the map), which also
 * trims the per-mix scan. Infinity = everything counts.
 */
let zoneRange = Number.POSITIVE_INFINITY;

export const setAudioZoneRange = (metres: number): void => {
  zoneRange = metres;
};

export const distanceToSegment = (
  px: number,
  pz: number,
  ax: number,
  az: number,
  bx: number,
  bz: number
): number => {
  const dx = bx - ax;
  const dz = bz - az;
  const lengthSq = dx * dx + dz * dz;

  const t =
    lengthSq === 0 ? 0 : clamp01(((px - ax) * dx + (pz - az) * dz) / lengthSq);

  return Math.hypot(px - (ax + t * dx), pz - (az + t * dz));
};

const distanceToPolyline = (
  px: number,
  pz: number,
  line: readonly (readonly [number, number])[]
): number => {
  let best = Number.POSITIVE_INFINITY;

  for (let i = 1; i < line.length; i += 1) {
    const [ax, az] = line[i - 1];
    const [bx, bz] = line[i];
    best = Math.min(best, distanceToSegment(px, pz, ax, az, bx, bz));
  }

  return best;
};

const nearest = <T extends ZonePoint>(
  px: number,
  pz: number,
  points: readonly T[],
  within = Number.POSITIVE_INFINITY
) => {
  let point: T | null = null;
  let distance = Number.POSITIVE_INFINITY;

  for (const candidate of points) {
    const d = Math.hypot(candidate.x - px, candidate.z - pz);

    if (d < distance && d <= within) {
      distance = d;
      point = candidate;
    }
  }

  return { distance, point };
};

/** Unit direction and midpoint of the metro viaduct through the stations. */
export const viaductLine = (
  stations: readonly ZonePoint[]
): { mid: Point2; dir: Point2 } | null => {
  if (stations.length < 2) {
    return null;
  }

  const [a, b] = stations;
  const length = Math.hypot(b.x - a.x, b.z - a.z) || 1;

  return {
    dir: { x: (b.x - a.x) / length, z: (b.z - a.z) / length },
    mid: { x: (a.x + b.x) / 2, z: (a.z + b.z) / 2 },
  };
};

export const computeMix = (
  px: number,
  pz: number,
  geo: WorldAudioGeometry
): ZoneMix => {
  const avenueDistance = distanceToPolyline(px, pz, geo.avenue);

  const avenue =
    AVENUE_FLOOR +
    (1 - AVENUE_FLOOR) *
      Math.exp(-Math.max(0, avenueDistance - AVENUE_NEAR) / AVENUE_SCALE);

  let parkWeight = 0;

  for (const park of geo.zones.parks) {
    const d = Math.hypot(park.x - px, park.z - pz);
    parkWeight = Math.max(
      parkWeight,
      clamp01(1 - Math.max(0, d - park.r) / PARK_FADE)
    );
  }

  let treeSum = 0;

  for (const cell of geo.zones.treeCells) {
    const d = Math.hypot(cell.x - px, cell.z - pz);

    if (d > zoneRange) {
      continue;
    }

    treeSum += cell.n * Math.exp(-((d / TREE_SCALE) ** 2));
  }

  const trees = clamp01(treeSum / TREE_NORM);
  const green = Math.max(parkWeight, trees * 0.9);

  const temple = nearest(px, pz, geo.zones.temples, zoneRange);
  const vendors = [...geo.zones.stalls, ...geo.eateries];
  const stall = nearest(px, pz, vendors, zoneRange);
  const station = nearest(px, pz, geo.stations, zoneRange);
  const busStop = nearest(px, pz, geo.zones.busStops, zoneRange);
  const line = viaductLine(geo.stations);

  const metroDistance = line
    ? distanceToSegment(
        px,
        pz,
        line.mid.x - line.dir.x * VIADUCT_HALF_LENGTH,
        line.mid.z - line.dir.z * VIADUCT_HALF_LENGTH,
        line.mid.x + line.dir.x * VIADUCT_HALF_LENGTH,
        line.mid.z + line.dir.z * VIADUCT_HALF_LENGTH
      )
    : Number.POSITIVE_INFINITY;

  return {
    avenue,
    busStop: busStop.point,
    busStopDistance: busStop.distance,
    green,
    metroDistance,
    stall: stall.point,
    stallDistance: stall.distance,
    station: station.point,
    stationDistance: station.distance,
    temple: temple.point,
    templeDistance: temple.distance,
    trees,
  };
};
