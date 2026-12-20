// What the player is standing on, for footstep sounds: asphalt on a
// carriageway, grass in a park, pavement everywhere else (footpaths,
// forecourts, lanes between houses). Sampled a few times a second.

import { locateOnAvenue } from "../../explore-avenue";
import type { AvenueRoute } from "../../explore-avenue";
import type { CollisionWorld } from "../../explore-colliders";
import type { FootstepSurface } from "../game-store";

const inside = (pts: Float32Array, x: number, z: number): boolean => {
  let result = false;
  const n = pts.length;

  for (let i = 0, j = n - 2; i < n; j = i, i += 2) {
    const zi = pts[i + 1];
    const zj = pts[j + 1];

    const crosses =
      zi > z !== zj > z &&
      x < ((pts[j] - pts[i]) * (z - zi)) / (zj - zi) + pts[i];

    if (crosses) {
      result = !result;
    }
  }

  return result;
};

const distanceToLine = (pts: Float32Array, x: number, z: number): number => {
  let best = Number.POSITIVE_INFINITY;

  for (let i = 2; i < pts.length; i += 2) {
    const ax = pts[i - 2];
    const az = pts[i - 1];
    const ex = pts[i] - ax;
    const ez = pts[i + 1] - az;
    const len2 = ex * ex + ez * ez;

    const t =
      len2 > 0
        ? Math.min(1, Math.max(0, ((x - ax) * ex + (z - az) * ez) / len2))
        : 0;

    best = Math.min(best, Math.hypot(x - (ax + ex * t), z - (az + ez * t)));
  }

  return best;
};

export const surfaceAt = (
  world: CollisionWorld | null,
  avenue: AvenueRoute | null,
  x: number,
  z: number
): FootstepSurface => {
  const fix = avenue ? locateOnAvenue(avenue, x, z) : null;

  if (fix && avenue) {
    return Math.abs(fix.lateral) < avenue.avenue.width / 2
      ? "asphalt"
      : "pavement";
  }

  if (!world) {
    return "pavement";
  }

  const { parks, roads } = world.minimap;

  if (parks.some((pts) => inside(pts, x, z))) {
    return "grass";
  }

  const onRoad = roads.some(
    ({ pts, width }) => distanceToLine(pts, x, z) < width / 2
  );

  return onRoad ? "asphalt" : "pavement";
};
