// Player vs traffic: vehicles (and the cow) are solid oriented boxes. The
// traffic system writes the boxes near the player into
// gameStore.traffic.bodies every frame; the player's movement step calls
// resolveTrafficCollisions on each sub-step, BEFORE resolving against the
// static colliders, so a vehicle can nudge the player (a gentle bump) but
// buildings always win and the player is never pushed through geometry.

import { gameStore } from "../game-store";
import type { TrafficBody } from "../game-store";

interface MutablePoint {
  x: number;
  z: number;
}

/** Keeps a separating hair between body and box after a push, metres. */
const SKIN = 0.01;

/** Largest push per call, metres: a bump, never a teleport. */
const MAX_PUSH = 0.6;

const pushOutOfBody = (
  p: MutablePoint,
  radius: number,
  body: TrafficBody
): boolean => {
  const dx = p.x - body.x;
  const dz = p.z - body.z;
  // Box frame: `along` the heading, `side` perpendicular (-dirZ, dirX).
  const along = dx * body.dirX + dz * body.dirZ;
  const side = -dx * body.dirZ + dz * body.dirX;
  const reachAlong = body.halfLength + radius;
  const reachSide = body.halfWidth + radius;

  if (Math.abs(along) >= reachAlong || Math.abs(side) >= reachSide) {
    return false;
  }

  const nearAlong = Math.min(
    Math.max(along, -body.halfLength),
    body.halfLength
  );

  const nearSide = Math.min(Math.max(side, -body.halfWidth), body.halfWidth);
  let pushAlong = 0;
  let pushSide = 0;

  if (nearAlong === along && nearSide === side) {
    // Centre inside the box: leave by the shallowest face.
    const outAlong = reachAlong - Math.abs(along);
    const outSide = reachSide - Math.abs(side);

    if (outAlong < outSide) {
      pushAlong = (along >= 0 ? 1 : -1) * (outAlong + SKIN);
    } else {
      pushSide = (side >= 0 ? 1 : -1) * (outSide + SKIN);
    }
  } else {
    // Outside the box but within the radius of its edge or corner.
    const offAlong = along - nearAlong;
    const offSide = side - nearSide;
    const distance = Math.hypot(offAlong, offSide);

    if (distance >= radius || distance === 0) {
      return false;
    }

    const depth = radius - distance + SKIN;
    pushAlong = (offAlong / distance) * depth;
    pushSide = (offSide / distance) * depth;
  }

  const length = Math.hypot(pushAlong, pushSide);

  if (length > MAX_PUSH) {
    pushAlong *= MAX_PUSH / length;
    pushSide *= MAX_PUSH / length;
  }

  p.x += pushAlong * body.dirX - pushSide * body.dirZ;
  p.z += pushAlong * body.dirZ + pushSide * body.dirX;

  return true;
};

/**
 * Pushes a body of `radius` at `p` (feet, x/z) out of every vehicle box near
 * the player. Returns true if anything was hit. Cheap: only the handful of
 * vehicles within reach of the player are in `bodies`.
 */
export const resolveTrafficCollisions = (
  p: MutablePoint,
  radius: number,
  bodies: readonly TrafficBody[] = gameStore.traffic.bodies
): boolean => {
  let hit = false;

  for (const body of bodies) {
    if (pushOutOfBody(p, radius, body)) {
      hit = true;
    }
  }

  return hit;
};

/** Is the point (with `radius`) inside any traffic body? For tests and spawns. */
export const insideTraffic = (
  x: number,
  z: number,
  radius: number,
  bodies: readonly TrafficBody[] = gameStore.traffic.bodies
): boolean => {
  const probe = { x, z };

  for (const body of bodies) {
    probe.x = x;
    probe.z = z;

    if (pushOutOfBody(probe, radius, body)) {
      return true;
    }
  }

  return false;
};
