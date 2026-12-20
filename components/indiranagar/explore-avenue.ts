import type { Pose } from "./explore-colliders";
import { yawTowards } from "./explore-colliders";
import type { Avenue, AvenueOffice } from "./manifest";

// Geometry for the main street, derived entirely from manifest.avenue.

/** Extra lateral slack beyond the building line that still counts as "on the street". */
const CORRIDOR_MARGIN = 4;

/** How far past either end of the road still counts as on the street. */
const END_MARGIN = 10;

/**
 * Spawn this far along the road from its northern end: far enough in that
 * the play-area margin never pins the spawn and the view back down the
 * road is still the district, not the plate edge.
 */
const SPAWN_ALONG = 55;
const SPAWN_PITCH = 0.04;

/** Below this speed-independent dot product the facing is ambiguous; assume forward. */
const FACING_EPS = 0.05;

/** Marker id used with store.teleport for the avenue start. */
export const AVENUE_TELEPORT_ID = "@avenue";

export interface AvenueRoute {
  avenue: Avenue;
  /** Cumulative length at each polyline vertex. */
  cumulative: number[];
  length: number;
}

export interface AvenueFix {
  /** Distance along the road, clamped to [0, length]. */
  s: number;
  /** Signed lateral offset; negative is west. */
  lateral: number;
  /** Unit tangent in the direction of increasing s. */
  tx: number;
  tz: number;
}

export const buildAvenueRoute = (
  avenue: Avenue | undefined
): AvenueRoute | null => {
  if (!avenue) {
    return null;
  }

  const cumulative = [0];

  for (let i = 1; i < avenue.polyline.length; i += 1) {
    const [ax, az] = avenue.polyline[i - 1];
    const [bx, bz] = avenue.polyline[i];
    cumulative.push(cumulative[i - 1] + Math.hypot(bx - ax, bz - az));
  }

  const length = cumulative.at(-1) ?? 0;

  return length > 0 ? { avenue, cumulative, length } : null;
};

/** Point and unit tangent at distance s along the centreline. */
const pointAt = (route: AvenueRoute, s: number) => {
  const { polyline } = route.avenue;
  const clamped = Math.min(Math.max(s, 0), route.length);
  let i = 1;

  while (i < polyline.length - 1 && route.cumulative[i] < clamped) {
    i += 1;
  }

  const [ax, az] = polyline[i - 1];
  const [bx, bz] = polyline[i];
  const seg = route.cumulative[i] - route.cumulative[i - 1] || 1;
  const t = (clamped - route.cumulative[i - 1]) / seg;

  return {
    tx: (bx - ax) / seg,
    tz: (bz - az) / seg,
    x: ax + (bx - ax) * t,
    z: az + (bz - az) * t,
  };
};

/** Unit normal pointing west (towards -x) for a tangent. */
const westNormal = (tx: number, tz: number): [number, number] => {
  const nx = -tz;
  const nz = tx;

  return nx <= 0 ? [nx, nz] : [-nx, -nz];
};

export interface XZ {
  x: number;
  z: number;
}

/** Point on the west or east footpath centre line at distance s. */
export const footpathPoint = (
  route: AvenueRoute,
  s: number,
  side: AvenueOffice["side"]
): XZ => {
  const p = pointAt(route, s);
  const [nx, nz] = westNormal(p.tx, p.tz);
  const sign = side === "west" ? 1 : -1;
  const { footCentre } = route.avenue;

  return { x: p.x + nx * footCentre * sign, z: p.z + nz * footCentre * sign };
};

/** West footpath at the north end, facing along the road away from that end. */
export const avenueStartPose = (route: AvenueRoute): Pose => {
  const { polyline } = route.avenue;
  const northFirst = polyline[0][1] <= (polyline.at(-1)?.[1] ?? 0);

  const s = northFirst
    ? Math.min(SPAWN_ALONG, route.length)
    : Math.max(route.length - SPAWN_ALONG, 0);

  const { x, z } = footpathPoint(route, s, "west");
  const p = pointAt(route, s);
  const dir = northFirst ? 1 : -1;

  return {
    pitch: SPAWN_PITCH,
    x,
    yaw: yawTowards(p.tx * dir, p.tz * dir),
    z,
  };
};

/** Project a world position onto the road; null when outside the corridor. */
export const locateOnAvenue = (
  route: AvenueRoute,
  x: number,
  z: number
): AvenueFix | null => {
  const { polyline, buildingLine } = route.avenue;
  let best: (AvenueFix & { dist: number }) | null = null;

  for (let i = 1; i < polyline.length; i += 1) {
    const [ax, az] = polyline[i - 1];
    const [bx, bz] = polyline[i];
    const seg = route.cumulative[i] - route.cumulative[i - 1] || 1;
    const tx = (bx - ax) / seg;
    const tz = (bz - az) / seg;
    const along = (x - ax) * tx + (z - az) * tz;
    const clamped = Math.min(Math.max(along, 0), seg);
    const dist = Math.hypot(x - (ax + tx * clamped), z - (az + tz * clamped));

    if (!best || dist < best.dist) {
      const [nx, nz] = westNormal(tx, tz);
      const lateral = -((x - ax) * nx + (z - az) * nz);
      best = {
        dist,
        lateral,
        s: route.cumulative[i - 1] + along,
        tx,
        tz,
      };
    }
  }

  if (!best) {
    return null;
  }

  const inside =
    Math.abs(best.lateral) <= buildingLine + CORRIDOR_MARGIN &&
    best.s >= -END_MARGIN &&
    best.s <= route.length + END_MARGIN;

  return inside
    ? {
        lateral: best.lateral,
        s: Math.min(Math.max(best.s, 0), route.length),
        tx: best.tx,
        tz: best.tz,
      }
    : null;
};

export interface NextOffice {
  id: string;
  distance: number;
}

/** Nearest office ahead of the player along the road, given their facing. */
export const nextOfficeAhead = (
  route: AvenueRoute,
  fix: AvenueFix,
  yaw: number
): NextOffice | null => {
  // Camera forward is (-sin yaw, -cos yaw) in x/z.
  const facing = -Math.sin(yaw) * fix.tx + -Math.cos(yaw) * fix.tz;
  const dir = facing < -FACING_EPS ? -1 : 1;
  let best: NextOffice | null = null;

  for (const office of route.avenue.offices) {
    const delta = (office.s - fix.s) * dir;

    if (delta > 0 && (!best || delta < best.distance)) {
      best = { distance: delta, id: office.id };
    }
  }

  return best ? { distance: Math.round(best.distance), id: best.id } : null;
};
