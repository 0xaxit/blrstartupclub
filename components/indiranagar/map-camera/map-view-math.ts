import { MathUtils } from "three";

import type { ManifestBounds, ManifestOutskirts } from "../manifest";

// Pure geometry for the Clash-of-Clans style map camera: a fixed-pitch
// perspective camera described by the ground point under the screen centre,
// an orbit distance and an azimuth. Everything here is allocation-free so it
// can run several times per frame (zoom anchoring, edge clamping, the
// max-zoom search).

/** Camera state: the ground target (y = 0) plus how the lens looks at it. */
export interface MapView {
  x: number;
  z: number;
  distance: number;
  /** Radians; 0 puts the camera due south of the target (map north is up). */
  azimuth: number;
  /** Added to the zoom-driven pitch; only non-zero while flying in from Explore. */
  polarOffset: number;
}

export interface GroundPoint {
  x: number;
  z: number;
}

export interface AxisRange {
  min: number;
  max: number;
}

export interface TargetRange {
  x: AxisRange;
  z: AxisRange;
}

export interface LensConfig {
  /** Vertical field of view, degrees. */
  fov: number;
  aspect: number;
}

// --- Tuning -----------------------------------------------------------------

/** Polar angle (from straight down) at the closest zoom: ~44 deg below horizon. */
export const POLAR_CLOSE = 0.8;

/** Polar angle at the widest zoom: ~55 deg below horizon, like the aerial art. */
export const POLAR_FAR = 0.6;

/** Street-level-ish: a few buildings fill the screen, facade logos are legible. */
export const MIN_DISTANCE = 100;

/** Never search past this; the footprint test is what really limits zoom-out. */
const DISTANCE_SEARCH_MAX = 6000;
const DISTANCE_SEARCH_STEPS = 28;

/** Keep the visible ground this far inside the manifest bounds (clip edge, fog). */
export const EDGE_INSET = 6;

/**
 * With the outskirts ring exported the clamp widens past the plate by up to
 * this much per side, keeping OUTSKIRTS_SPARE metres of built ring beyond the
 * screen corners (the ring's detail thins out toward its outer edge).
 */
const OUTSKIRTS_WIDEN_MAX = 300;
const OUTSKIRTS_SPARE = 80;

/** Rubber-band zone at the edges, as a fraction of the orbit distance. */
const RUBBER_PER_DISTANCE = 0.07;
const RUBBER_MIN = 3;
const RUBBER_MAX = 45;

/** Rays steeper than this never reach the ground (y-component of the ray). */
const MIN_RAY_DROP = 1e-3;

const DEG_TO_RAD = Math.PI / 180;

// --- Clamp area --------------------------------------------------------------

const widenBy = (plate: number, ring: number, sign: 1 | -1): number =>
  plate +
  sign *
    MathUtils.clamp(
      sign * (ring - plate) - OUTSKIRTS_SPARE,
      0,
      OUTSKIRTS_WIDEN_MAX
    );

/**
 * The ground the Map camera may show: the plate, or the plate widened into
 * the outskirts ring when the export has one (older builds keep the plate).
 */
export const cameraBoundsFor = (
  bounds: ManifestBounds,
  outskirts: ManifestOutskirts | undefined
): ManifestBounds =>
  outskirts
    ? {
        maxX: widenBy(bounds.maxX, outskirts.maxX, 1),
        maxZ: widenBy(bounds.maxZ, outskirts.maxZ, 1),
        minX: widenBy(bounds.minX, outskirts.minX, -1),
        minZ: widenBy(bounds.minZ, outskirts.minZ, -1),
      }
    : bounds;

// --- Pitch -------------------------------------------------------------------

/** Closer is a little flatter, as in Clash of Clans; interpolated in log-distance. */
export const polarForDistance = (
  distance: number,
  maxDistance: number
): number => {
  const far = Math.max(maxDistance, MIN_DISTANCE * 1.01);

  const t = MathUtils.clamp(
    Math.log(distance / MIN_DISTANCE) / Math.log(far / MIN_DISTANCE),
    0,
    1
  );

  return MathUtils.lerp(POLAR_CLOSE, POLAR_FAR, t);
};

// --- Rays --------------------------------------------------------------------

export interface CameraPose {
  /** Camera position. */
  px: number;
  py: number;
  pz: number;
  /** Forward, right and up basis (unit vectors). */
  fx: number;
  fy: number;
  fz: number;
  rx: number;
  rz: number;
  ux: number;
  uy: number;
  uz: number;
  tanV: number;
  tanH: number;
}

export const createPose = (): CameraPose => ({
  fx: 0,
  fy: 0,
  fz: 0,
  px: 0,
  py: 0,
  pz: 0,
  rx: 0,
  rz: 0,
  tanH: 0,
  tanV: 0,
  ux: 0,
  uy: 0,
  uz: 0,
});

/**
 * Same basis three.js gets from camera.lookAt(target) with up = +y, so the
 * analytic rays line up with the rendered pixels exactly.
 */
export const poseFor = (
  view: MapView,
  polar: number,
  lens: LensConfig,
  out: CameraPose
): CameraPose => {
  const sp = Math.sin(polar);
  const cp = Math.cos(polar);
  const sa = Math.sin(view.azimuth);
  const ca = Math.cos(view.azimuth);
  out.px = view.x + view.distance * sp * sa;
  out.py = view.distance * cp;
  out.pz = view.z + view.distance * sp * ca;
  out.fx = -sp * sa;
  out.fy = -cp;
  out.fz = -sp * ca;
  out.rx = ca;
  out.rz = -sa;
  out.ux = -sa * cp;
  out.uy = sp;
  out.uz = -ca * cp;
  out.tanV = Math.tan((lens.fov * DEG_TO_RAD) / 2);
  out.tanH = out.tanV * lens.aspect;

  return out;
};

/** Where the ray through NDC (nx, ny) meets y = 0; false above the horizon. */
export const groundAtNdc = (
  pose: CameraPose,
  nx: number,
  ny: number,
  out: GroundPoint
): boolean => {
  const sx = nx * pose.tanH;
  const sy = ny * pose.tanV;
  const dx = pose.fx + pose.rx * sx + pose.ux * sy;
  const dy = pose.fy + pose.uy * sy;
  const dz = pose.fz + pose.rz * sx + pose.uz * sy;

  if (dy > -MIN_RAY_DROP) {
    return false;
  }

  const t = -pose.py / dy;
  out.x = pose.px + dx * t;
  out.z = pose.pz + dz * t;

  return true;
};

// --- Footprint and limits ----------------------------------------------------

const CORNERS = [
  [-1, -1],
  [1, -1],
  [1, 1],
  [-1, 1],
] as const;

const scratchPose = createPose();
const scratchPoint: GroundPoint = { x: 0, z: 0 };

const scratchView: MapView = {
  azimuth: 0,
  distance: 0,
  polarOffset: 0,
  x: 0,
  z: 0,
};

export const rubberBand = (distance: number): number =>
  MathUtils.clamp(distance * RUBBER_PER_DISTANCE, RUBBER_MIN, RUBBER_MAX);

/**
 * The range the target may take so every screen corner's ray lands on the
 * map: the bounds shrunk by the visible ground footprint at this zoom, pitch,
 * azimuth and aspect. Empty (min > max) when the footprint is wider than the
 * map. Returns false if a corner ray misses the ground.
 */
export const hardRange = (
  bounds: ManifestBounds,
  distance: number,
  polar: number,
  azimuth: number,
  lens: LensConfig,
  out: TargetRange
): boolean => {
  scratchView.x = 0;
  scratchView.z = 0;
  scratchView.distance = distance;
  scratchView.azimuth = azimuth;
  const pose = poseFor(scratchView, polar, lens, scratchPose);
  let minOx = Number.POSITIVE_INFINITY;
  let maxOx = Number.NEGATIVE_INFINITY;
  let minOz = Number.POSITIVE_INFINITY;
  let maxOz = Number.NEGATIVE_INFINITY;

  for (const [nx, ny] of CORNERS) {
    if (!groundAtNdc(pose, nx, ny, scratchPoint)) {
      return false;
    }

    minOx = Math.min(minOx, scratchPoint.x);
    maxOx = Math.max(maxOx, scratchPoint.x);
    minOz = Math.min(minOz, scratchPoint.z);
    maxOz = Math.max(maxOz, scratchPoint.z);
  }

  out.x.min = bounds.minX + EDGE_INSET - minOx;
  out.x.max = bounds.maxX - EDGE_INSET - maxOx;
  out.z.min = bounds.minZ + EDGE_INSET - minOz;
  out.z.max = bounds.maxZ - EDGE_INSET - maxOz;

  return true;
};

export const createRange = (): TargetRange => ({
  x: { max: 0, min: 0 },
  z: { max: 0, min: 0 },
});

const searchRange = createRange();

const fitsWithRubber = (
  bounds: ManifestBounds,
  distance: number,
  polar: number,
  azimuth: number,
  lens: LensConfig
): boolean => {
  if (!hardRange(bounds, distance, polar, azimuth, lens, searchRange)) {
    return false;
  }

  const slack = 2 * rubberBand(distance);

  return (
    searchRange.x.max - searchRange.x.min >= slack &&
    searchRange.z.max - searchRange.z.min >= slack
  );
};

/**
 * Widest zoom whose footprint (plus the rubber band on both sides) still fits
 * inside the map. The pitch depends on the zoom, which depends on this limit,
 * so the search assumes the far pitch; the far end of the pitch curve is by
 * definition the pitch used at this distance.
 */
export const maxDistanceFor = (
  bounds: ManifestBounds,
  azimuth: number,
  lens: LensConfig
): number => {
  let low = MIN_DISTANCE;
  let high = DISTANCE_SEARCH_MAX;

  if (!fitsWithRubber(bounds, low, POLAR_FAR, azimuth, lens)) {
    return MIN_DISTANCE;
  }

  for (let step = 0; step < DISTANCE_SEARCH_STEPS; step += 1) {
    const mid = (low + high) / 2;

    if (fitsWithRubber(bounds, mid, POLAR_FAR, azimuth, lens)) {
      low = mid;
    } else {
      high = mid;
    }
  }

  return low;
};

// --- Clamping ----------------------------------------------------------------

const centreOf = (range: AxisRange) => (range.min + range.max) / 2;

/** Hard clamp: the target can never put void on screen. */
export const clampAxis = (value: number, range: AxisRange): number =>
  range.min > range.max
    ? centreOf(range)
    : MathUtils.clamp(value, range.min, range.max);

/**
 * Rubber band: free inside [min + band, max - band], then resistance that
 * approaches (never reaches) the hard limit as the finger keeps pulling.
 */
export const rubberAxis = (
  raw: number,
  range: AxisRange,
  band: number
): number => {
  const softMin = range.min + band;
  const softMax = range.max - band;

  if (softMin > softMax) {
    return centreOf(range);
  }

  if (raw < softMin) {
    return softMin - band * (1 - Math.exp(-(softMin - raw) / band));
  }

  if (raw > softMax) {
    return softMax + band * (1 - Math.exp(-(raw - softMax) / band));
  }

  return raw;
};

/** The point inside the soft range the spring pulls back to. */
export const softAxis = (
  value: number,
  range: AxisRange,
  band: number
): number => {
  const softMin = range.min + band;
  const softMax = range.max - band;

  if (softMin > softMax) {
    return centreOf(range);
  }

  return MathUtils.clamp(value, softMin, softMax);
};

/** Shortest signed angle from `from` to `to`. */
export const angleDelta = (from: number, to: number): number => {
  const full = Math.PI * 2;
  let delta = (to - from) % full;

  if (delta > Math.PI) {
    delta -= full;
  } else if (delta < -Math.PI) {
    delta += full;
  }

  return delta;
};
