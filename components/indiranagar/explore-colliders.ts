// Walk colliders for Explore mode, written by blender/plate/export_colliders.py
// to public/indiranagar/colliders.json. The file stores decimetres as integers
// in three.js axes (x = east, z = -north); shapes are flat [x0, z0, x1, z1, ...].

// This module is the parse step at the I/O boundary, so it inspects raw JSON.
/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/no-unknown-parameters, anti-slop/no-unsafe-dictionary-type */

import { assetUrl } from "./asset-url";
import type { Landmark } from "./manifest";

export const COLLIDERS_URL = assetUrl("/indiranagar/colliders.json");

const DECIMETRE = 0.1;

// Grid cell for the broad phase, metres. Houses are ~10–20 m across.
const GRID_CELL = 16;
const GRID_KEY_STRIDE = 4096;
const GRID_KEY_OFFSET = 2048;
const RESOLVE_ITERATIONS = 4;

// Obstacles whose top is within this of the feet can be stood over (never
// happens for walls, but keeps a jump over a low stair block possible).
const TOP_CLEARANCE = 0.05;

// Teleport candidates: distances out from the entrance (metres) and turns
// off the front axis (radians). The furthest spot with a clear view of the
// entrance wins, with a penalty for looking at the facade too obliquely.
const TELEPORT_DISTANCES = [4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24];
const TELEPORT_TURNS = [0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9];
const TELEPORT_BEST_DISTANCE = 18;
const TELEPORT_TURN_PENALTY = 6;
const SIGHT_STEP = 0.5;

// Start the sight line just outside the plot so it doesn't hit the office.
const SIGHT_ENTRANCE_OFFSET = 1;
const SPAWN_CLEARANCE = 0.8;
const EYE_HEIGHT = 1.7;
const SIGN_LOOK_HEIGHT = 9;
const MAX_SPAWN_PITCH = 0.38;

// colliders.json landmark "spawn": [x, z] decimetres, then yaw and pitch in radians.
const SPAWN_FIELDS = 4;

export interface Polygon2 {
  /** Flat x/z pairs in metres. */
  pts: Float32Array;
  /** Top of the solid in metres; Infinity for no-walk zones (water). */
  top: number;
  /** Blocks the follow camera (buildings); water and plots do not. */
  solid: boolean;
  minX: number;
  maxX: number;
  minZ: number;
  maxZ: number;
}

export interface Circle2 {
  x: number;
  z: number;
  r: number;
}

export interface LandmarkPlot {
  id: string;
  x: number;
  z: number;
  /** Half extents of the plot (FOOTPRINT × scale). */
  halfW: number;
  halfD: number;
  rot: number;
  /** Unit (x, z) normal of the street front. */
  front: [number, number];
  /** Mid-point of the front edge of the plot. */
  entrance: [number, number];
  pts: Float32Array;
  /** Authored Explore spawn (100 Feet Road offices: near lane, facing the front). */
  spawn?: Pose;
}

export interface MinimapLayers {
  roads: { width: number; pts: Float32Array }[];
  parks: Float32Array[];
  water: Float32Array[];
  buildings: Float32Array[];
  metro: Float32Array[];
}

export interface CollisionWorld {
  bounds: { minX: number; minZ: number; maxX: number; maxZ: number };
  polygons: Polygon2[];
  circles: Circle2[];
  landmarks: LandmarkPlot[];
  minimap: MinimapLayers;
  grid: Map<number, number[]>;
  circleGrid: Map<number, number[]>;
  /** Scratch stamp per polygon so a query visits each once. */
  stamp: Uint32Array;
  stampId: number;
}

type UnknownRecord = Record<string, unknown>;

const isRecord = (value: unknown): value is UnknownRecord =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const numberArray = (value: unknown): number[] => {
  if (!(Array.isArray(value) && value.every((n) => typeof n === "number"))) {
    throw new TypeError("colliders: expected an array of numbers");
  }

  return value;
};

const arrays = (record: UnknownRecord, key: string): number[][] => {
  const value = record[key];

  if (!Array.isArray(value)) {
    return [];
  }

  return value.map(numberArray);
};

const metres = (values: number[]): Float32Array =>
  Float32Array.from(values, (v) => v * DECIMETRE);

const polygonOf = (pts: Float32Array, top: number, solid = true): Polygon2 => {
  let minX = Infinity;
  let maxX = -Infinity;
  let minZ = Infinity;
  let maxZ = -Infinity;

  for (let i = 0; i < pts.length; i += 2) {
    minX = Math.min(minX, pts[i]);
    maxX = Math.max(maxX, pts[i]);
    minZ = Math.min(minZ, pts[i + 1]);
    maxZ = Math.max(maxZ, pts[i + 1]);
  }

  return { maxX, maxZ, minX, minZ, pts, solid, top };
};

const cellOf = (v: number) => Math.floor(v / GRID_CELL);

const gridKey = (ix: number, iz: number) =>
  (ix + GRID_KEY_OFFSET) * GRID_KEY_STRIDE + (iz + GRID_KEY_OFFSET);

const addToGrid = (
  grid: Map<number, number[]>,
  index: number,
  minX: number,
  maxX: number,
  minZ: number,
  maxZ: number
) => {
  for (let ix = cellOf(minX); ix <= cellOf(maxX); ix += 1) {
    for (let iz = cellOf(minZ); iz <= cellOf(maxZ); iz += 1) {
      const key = gridKey(ix, iz);
      const bucket = grid.get(key);

      if (bucket) {
        bucket.push(index);
      } else {
        grid.set(key, [index]);
      }
    }
  }
};

const readSpawn = (value: unknown): Pose | undefined => {
  if (!Array.isArray(value) || value.length !== SPAWN_FIELDS) {
    return undefined;
  }

  const [x, z, yaw, pitch] = numberArray(value);

  return { pitch, x: x * DECIMETRE, yaw, z: z * DECIMETRE };
};

const parseLandmark = (value: unknown): LandmarkPlot => {
  if (!isRecord(value) || typeof value.id !== "string") {
    throw new TypeError("colliders: bad landmark");
  }

  const [fx, fz] = numberArray(value.front);
  const [ex, ez] = numberArray(value.entrance);

  const num = (key: string) => {
    const n = value[key];

    if (typeof n !== "number") {
      throw new TypeError(`colliders: landmark "${key}" must be a number`);
    }

    return n;
  };

  return {
    entrance: [ex * DECIMETRE, ez * DECIMETRE],
    front: [fx, fz],
    halfD: (num("d") * DECIMETRE) / 2,
    halfW: (num("w") * DECIMETRE) / 2,
    id: value.id,
    pts: metres(numberArray(value.poly)),
    rot: num("rot"),
    spawn: readSpawn(value.spawn),
    x: num("x") * DECIMETRE,
    z: num("z") * DECIMETRE,
  };
};

export const parseColliders = (data: unknown): CollisionWorld => {
  if (!isRecord(data)) {
    throw new TypeError("colliders: root must be an object");
  }

  const [minX, minZ, maxX, maxZ] = numberArray(data.bounds).map(
    (v) => v * DECIMETRE
  );

  const polygons: Polygon2[] = [];
  const buildings: Float32Array[] = [];

  for (const key of ["buildings", "temples", "stairs"]) {
    for (const [height, ...ring] of arrays(data, key)) {
      const pts = metres(ring);
      polygons.push(polygonOf(pts, height * DECIMETRE));
      buildings.push(pts);
    }
  }

  const water = arrays(data, "water").map(metres);

  for (const pts of water) {
    polygons.push(polygonOf(pts, Infinity, false));
  }

  const landmarks = Array.isArray(data.landmarks)
    ? data.landmarks.map(parseLandmark)
    : [];

  // Plots stop the walker at any height, but the follow camera tests the
  // office GLBs themselves: a plot's low forecourt plinth must not squash
  // the spring arm right where the E prompt lives.
  for (const plot of landmarks) {
    polygons.push(polygonOf(plot.pts, Infinity, false));
  }

  const circles = arrays(data, "pillars").map(([x, z, r]) => ({
    r: r * DECIMETRE,
    x: x * DECIMETRE,
    z: z * DECIMETRE,
  }));

  const grid = new Map<number, number[]>();

  for (const [index, poly] of polygons.entries()) {
    addToGrid(grid, index, poly.minX, poly.maxX, poly.minZ, poly.maxZ);
  }

  const circleGrid = new Map<number, number[]>();

  for (const [index, { x, z, r }] of circles.entries()) {
    addToGrid(circleGrid, index, x - r, x + r, z - r, z + r);
  }

  return {
    bounds: { maxX, maxZ, minX, minZ },
    circleGrid,
    circles,
    grid,
    landmarks,
    minimap: {
      buildings,
      metro: arrays(data, "metro").map(metres),
      parks: arrays(data, "parks").map(metres),
      roads: arrays(data, "roads").map(([width, ...line]) => ({
        pts: metres(line),
        width: width * DECIMETRE,
      })),
      water,
    },
    polygons,
    stamp: new Uint32Array(polygons.length),
    stampId: 0,
  };
};

const loadColliders = async (): Promise<CollisionWorld | null> => {
  try {
    const response = await fetch(COLLIDERS_URL);

    if (!response.ok) {
      return null;
    }

    return parseColliders(await response.json());
  } catch {
    return null;
  }
};

let collidersRequest: Promise<CollisionWorld | null> | null = null;

/** One request per page load; resolves to null when the file is missing. */
export const requestColliders = (): Promise<CollisionWorld | null> => {
  collidersRequest ??= loadColliders();

  return collidersRequest;
};

// ------------------------------------------------------------ geometry ---

const pointInPolygon = (pts: Float32Array, x: number, z: number): boolean => {
  let inside = false;
  const n = pts.length;

  for (let i = 0, j = n - 2; i < n; j = i, i += 2) {
    const xi = pts[i];
    const zi = pts[i + 1];
    const xj = pts[j];
    const zj = pts[j + 1];

    const crosses =
      zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi;

    if (crosses) {
      inside = !inside;
    }
  }

  return inside;
};

const closest = { d2: 0, x: 0, z: 0 };

// Closest point on the polygon outline to (x, z), written into `closest`.
const closestOnOutline = (pts: Float32Array, x: number, z: number) => {
  closest.d2 = Infinity;
  const n = pts.length;

  for (let i = 0, j = n - 2; i < n; j = i, i += 2) {
    const ax = pts[j];
    const az = pts[j + 1];
    const ex = pts[i] - ax;
    const ez = pts[i + 1] - az;
    const len2 = ex * ex + ez * ez;

    const t =
      len2 > 0
        ? Math.min(1, Math.max(0, ((x - ax) * ex + (z - az) * ez) / len2))
        : 0;

    const px = ax + ex * t;
    const pz = az + ez * t;
    const d2 = (x - px) ** 2 + (z - pz) ** 2;

    if (d2 < closest.d2) {
      closest.d2 = d2;
      closest.x = px;
      closest.z = pz;
    }
  }
};

export interface MutablePoint {
  x: number;
  z: number;
}

const forEachNearbyPolygon = (
  world: CollisionWorld,
  x: number,
  z: number,
  radius: number,
  visit: (poly: Polygon2) => void
) => {
  world.stampId += 1;
  const { stampId, stamp, grid, polygons } = world;

  for (let ix = cellOf(x - radius); ix <= cellOf(x + radius); ix += 1) {
    for (let iz = cellOf(z - radius); iz <= cellOf(z + radius); iz += 1) {
      const bucket = grid.get(gridKey(ix, iz));

      if (!bucket) {
        continue;
      }

      for (const index of bucket) {
        if (stamp[index] === stampId) {
          continue;
        }

        stamp[index] = stampId;
        const poly = polygons[index];

        const overlaps =
          x + radius >= poly.minX &&
          x - radius <= poly.maxX &&
          z + radius >= poly.minZ &&
          z - radius <= poly.maxZ;

        if (overlaps) {
          visit(poly);
        }
      }
    }
  }
};

const pushOutOfPolygons = (
  world: CollisionWorld,
  p: MutablePoint,
  radius: number,
  feetY: number,
  solidOnly = false
): boolean => {
  let moved = false;
  forEachNearbyPolygon(world, p.x, p.z, radius, (poly) => {
    if (feetY > poly.top - TOP_CLEARANCE || (solidOnly && !poly.solid)) {
      return;
    }

    const inside = pointInPolygon(poly.pts, p.x, p.z);
    closestOnOutline(poly.pts, p.x, p.z);
    const d = Math.sqrt(closest.d2);

    if (!inside && d >= radius) {
      return;
    }

    // Outward direction: away from the outline when outside, towards it when inside.
    let nx = inside ? closest.x - p.x : p.x - closest.x;
    let nz = inside ? closest.z - p.z : p.z - closest.z;
    const len = Math.hypot(nx, nz);

    if (len < 1e-6) {
      nx = 1;
      nz = 0;
    } else {
      nx /= len;
      nz /= len;
    }

    p.x = closest.x + nx * radius;
    p.z = closest.z + nz * radius;
    moved = true;
  });

  return moved;
};

const pushOutOfCircles = (
  world: CollisionWorld,
  p: MutablePoint,
  radius: number
): boolean => {
  let moved = false;

  for (let ix = cellOf(p.x - radius); ix <= cellOf(p.x + radius); ix += 1) {
    for (let iz = cellOf(p.z - radius); iz <= cellOf(p.z + radius); iz += 1) {
      for (const index of world.circleGrid.get(gridKey(ix, iz)) ?? []) {
        const c = world.circles[index];
        const dx = p.x - c.x;
        const dz = p.z - c.z;
        const d = Math.hypot(dx, dz);
        const min = c.r + radius;

        if (d >= min) {
          continue;
        }

        const [nx, nz] = d > 1e-6 ? [dx / d, dz / d] : [1, 0];
        p.x = c.x + nx * min;
        p.z = c.z + nz * min;
        moved = true;
      }
    }
  }

  return moved;
};

/**
 * Pushes a walker's circle out of every solid it overlaps. Resolving after
 * each small step gives wall sliding for free: only the into-wall component
 * of the motion is removed.
 */
export const resolveCollisions = (
  world: CollisionWorld,
  p: MutablePoint,
  radius: number,
  feetY: number
) => {
  for (let iteration = 0; iteration < RESOLVE_ITERATIONS; iteration += 1) {
    const hitPolygon = pushOutOfPolygons(world, p, radius, feetY);
    const hitCircle = pushOutOfCircles(world, p, radius);

    if (!(hitPolygon || hitCircle)) {
      break;
    }
  }

  const { minX, maxX, minZ, maxZ } = world.bounds;
  p.x = Math.min(maxX - radius, Math.max(minX + radius, p.x));
  p.z = Math.min(maxZ - radius, Math.max(minZ + radius, p.z));
};

/**
 * Pushes the follow camera's point out of walls it overlaps or grazes
 * (camera-blocking polygons only: plots and water are see-through).
 */
export const pushCameraOut = (
  world: CollisionWorld,
  p: MutablePoint,
  radius: number,
  y: number
) => {
  for (let iteration = 0; iteration < RESOLVE_ITERATIONS; iteration += 1) {
    if (!pushOutOfPolygons(world, p, radius, y, true)) {
      break;
    }
  }
};

const blocksCamera = (
  world: CollisionWorld,
  x: number,
  y: number,
  z: number
): boolean => {
  let blocked = false;
  forEachNearbyPolygon(world, x, z, 0, (poly) => {
    if (
      !blocked &&
      poly.solid &&
      y < poly.top &&
      pointInPolygon(poly.pts, x, z)
    ) {
      blocked = true;
    }
  });

  return blocked;
};

/**
 * Fraction (0..1) of the straight segment a→b that is clear of solids
 * taller than the segment at that point, sampled every `step` metres.
 * 1 means the whole segment is clear. For the follow camera's spring arm.
 */
export const clearFraction = (
  world: CollisionWorld,
  a: { x: number; y: number; z: number },
  b: { x: number; y: number; z: number },
  step: number
): number => {
  const length = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
  const steps = Math.max(1, Math.ceil(length / step));

  for (let i = 1; i <= steps; i += 1) {
    const t = i / steps;

    const blocked = blocksCamera(
      world,
      a.x + (b.x - a.x) * t,
      a.y + (b.y - a.y) * t,
      a.z + (b.z - a.z) * t
    );

    if (blocked) {
      return (i - 1) / steps;
    }
  }

  return 1;
};

export const isSpotFree = (
  world: CollisionWorld,
  x: number,
  z: number,
  clearance: number
): boolean => {
  const { minX, maxX, minZ, maxZ } = world.bounds;

  if (
    x < minX + clearance ||
    x > maxX - clearance ||
    z < minZ + clearance ||
    z > maxZ - clearance
  ) {
    return false;
  }

  const probe = { x, z };
  resolveCollisions(world, probe, clearance, 0);

  return Math.hypot(probe.x - x, probe.z - z) < 1e-3;
};

export interface Pose {
  x: number;
  z: number;
  yaw: number;
  pitch: number;
}

/** Yaw that makes a YXZ camera look along (dx, dz). */
export const yawTowards = (dx: number, dz: number) => Math.atan2(-dx, -dz);

const rotate = ([x, z]: [number, number], angle: number): [number, number] => [
  x * Math.cos(angle) - z * Math.sin(angle),
  x * Math.sin(angle) + z * Math.cos(angle),
];

const insideSolid = (world: CollisionWorld, x: number, z: number): boolean => {
  let inside = false;
  forEachNearbyPolygon(world, x, z, 0, (poly) => {
    if (!inside && pointInPolygon(poly.pts, x, z)) {
      inside = true;
    }
  });

  return inside;
};

/** True when no building, lake or plot lies on the straight line a→b. */
const hasLineOfSight = (
  world: CollisionWorld,
  ax: number,
  az: number,
  bx: number,
  bz: number
): boolean => {
  const steps = Math.ceil(Math.hypot(bx - ax, bz - az) / SIGHT_STEP);

  for (let step = 1; step < steps; step += 1) {
    const t = step / steps;

    if (insideSolid(world, ax + (bx - ax) * t, az + (bz - az) * t)) {
      return false;
    }
  }

  return true;
};

/**
 * A standing spot in front of an office: on its forecourt or the street,
 * up to ~20 m out from the entrance, between the front normal and the
 * landmark's flattering 3/4 view, with a clear view of the entrance and
 * facing it with the signage in frame.
 */
export const teleportPose = (
  landmark: Landmark,
  world: CollisionWorld | null
): Pose => {
  const plot = world?.landmarks.find(({ id }) => id === landmark.id);

  if (plot?.spawn) {
    return { ...plot.spawn };
  }

  const [ex, ez] = plot?.entrance ?? [landmark.x, landmark.z];
  const front = plot?.front ?? landmark.view ?? [0, 1];
  const view = landmark.view ?? front;
  // Blend the front normal with the 3/4 view so the facade reads, not a flank.
  const bx = front[0] * 0.6 + view[0] * 0.4;
  const bz = front[1] * 0.6 + view[1] * 0.4;
  const blen = Math.hypot(bx, bz) || 1;
  const base: [number, number] = [bx / blen, bz / blen];

  const pose = (x: number, z: number): Pose => {
    const distance = Math.hypot(ex - x, ez - z);

    return {
      pitch: Math.min(
        MAX_SPAWN_PITCH,
        Math.atan2(SIGN_LOOK_HEIGHT - EYE_HEIGHT, distance)
      ),
      x,
      yaw: yawTowards(ex - x, ez - z),
      z,
    };
  };

  const fallback = pose(
    ex + base[0] * TELEPORT_BEST_DISTANCE,
    ez + base[1] * TELEPORT_BEST_DISTANCE
  );

  if (!world) {
    return fallback;
  }

  const sx = ex + front[0] * SIGHT_ENTRANCE_OFFSET;
  const sz = ez + front[1] * SIGHT_ENTRANCE_OFFSET;
  let best: { score: number; x: number; z: number } | null = null;

  for (const distance of TELEPORT_DISTANCES) {
    for (const turn of TELEPORT_TURNS) {
      const [dx, dz] = rotate(base, turn);
      const x = ex + dx * distance;
      const z = ez + dz * distance;

      const score =
        Math.min(distance, TELEPORT_BEST_DISTANCE) -
        Math.abs(turn) * TELEPORT_TURN_PENALTY;

      const worthTesting = !best || score > best.score;

      if (
        worthTesting &&
        isSpotFree(world, x, z, SPAWN_CLEARANCE) &&
        hasLineOfSight(world, x, z, sx, sz)
      ) {
        best = { score, x, z };
      }
    }
  }

  return best ? pose(best.x, best.z) : fallback;
};

/** Distance from (x, z) to the office's front entrance point. */
export const entranceDistance = (
  landmark: Landmark,
  world: CollisionWorld | null,
  x: number,
  z: number
): number => {
  const plot = world?.landmarks.find(({ id }) => id === landmark.id);
  const [ex, ez] = plot?.entrance ?? [landmark.x, landmark.z];

  return Math.hypot(x - ex, z - ez);
};
