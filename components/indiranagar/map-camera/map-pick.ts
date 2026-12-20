import { Vector3 } from "three";
import type { Camera } from "three";

// Screen-space picking of offices and food hotspots: a tap counts as a hit
// when it lands near the building's projected vertical axis (ground to roof),
// within roughly its projected footprint. Cheaper and steadier than ray
// casting the merged district meshes, and it works before a GLB has loaded.

export interface Pickable {
  id: string;
  x: number;
  z: number;
  height: number;
}

/** Footprint radius guess for a building of this height (hero offices are wide). */
const RADIUS_PER_HEIGHT = 0.4;
const RADIUS_MIN = 10;

/** Small buildings far away stay tappable. */
const MIN_HIT_PX = 22;

const base = new Vector3();
const top = new Vector3();
const side = new Vector3();

const toPixels = (point: Vector3, width: number, height: number) => {
  point.x = ((point.x + 1) / 2) * width;
  point.y = ((1 - point.y) / 2) * height;
};

const distanceToSegment = (
  px: number,
  py: number,
  a: Vector3,
  b: Vector3
): number => {
  const abx = b.x - a.x;
  const aby = b.y - a.y;
  const lengthSq = abx * abx + aby * aby;

  const t =
    lengthSq > 0
      ? Math.min(
          1,
          Math.max(0, ((px - a.x) * abx + (py - a.y) * aby) / lengthSq)
        )
      : 0;

  return Math.hypot(px - (a.x + abx * t), py - (a.y + aby * t));
};

/** The best candidate under (px, py) in canvas pixels, or null. */
export const pickAt = <T extends Pickable>(
  candidates: readonly T[],
  camera: Camera,
  px: number,
  py: number,
  width: number,
  height: number
): T | null => {
  let best: T | null = null;
  let bestScore = 1;

  for (const candidate of candidates) {
    base.set(candidate.x, 0, candidate.z).project(camera);
    top.set(candidate.x, candidate.height, candidate.z).project(camera);

    // Behind the camera or off the far plane.
    if (base.z > 1 || top.z > 1) {
      continue;
    }

    const radius = Math.max(RADIUS_MIN, candidate.height * RADIUS_PER_HEIGHT);
    side.set(candidate.x, candidate.height / 2, candidate.z).project(camera);
    const midX = side.x;
    // The footprint radius in pixels: a `radius` offset along the camera's
    // right axis at mid-height.
    side
      .set(candidate.x, candidate.height / 2, candidate.z)
      .applyMatrix4(camera.matrixWorldInverse);
    side.x += radius;
    side.applyMatrix4(camera.projectionMatrix);

    const radiusPx = Math.max(
      MIN_HIT_PX,
      (Math.abs(side.x - midX) * width) / 2
    );

    toPixels(base, width, height);
    toPixels(top, width, height);
    const score = distanceToSegment(px, py, base, top) / radiusPx;

    if (score < bestScore) {
      bestScore = score;
      best = candidate;
    }
  }

  return best;
};
