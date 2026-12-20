// Derived lane-graph data the simulation needs on top of lanes.json:
// - which junction connectors cross or merge (so two vehicles never occupy
//   crossing paths at once),
// - which walk samples are on a carriageway (pedestrians wait at the kerb),
// - how far into each lane parked vehicles intrude (moving traffic squeezes
//   past or changes lane instead of driving through them).

import { distanceToPolyline } from "./lanes";
import type { Lane, LaneNet } from "./lanes";

/** Connectors whose paths come closer than this (m) cannot be used together. */
const CONFLICT_DISTANCE = 2.4;

/** Samples compared when testing two connectors for a conflict, metres apart. */
const CONFLICT_STEP = 2;

/** Carriageway runs shorter than this on a walk are kerb brushes, not crossings. */
const MIN_CROSSING = 3;
const GRID_CELL = 8;

export interface Circle {
  x: number;
  z: number;
  r: number;
}

/** Static obstacles (kerb-parked vehicles) in a uniform grid for near queries. */
export interface CircleGrid {
  cells: Map<number, Circle[]>;
  count: number;
}

const cellKey = (cx: number, cz: number) => cx * 4096 + cz;

export const buildCircleGrid = (circles: readonly Circle[]): CircleGrid => {
  const cells = new Map<number, Circle[]>();

  for (const circle of circles) {
    const key = cellKey(
      Math.floor(circle.x / GRID_CELL),
      Math.floor(circle.z / GRID_CELL)
    );

    const list = cells.get(key) ?? [];
    list.push(circle);
    cells.set(key, list);
  }

  return { cells, count: circles.length };
};

/** Calls `visit` for every circle whose cell is within `reach` of (x, z). */
export const forCirclesNear = (
  grid: CircleGrid,
  x: number,
  z: number,
  reach: number,
  visit: (circle: Circle) => void
) => {
  if (grid.count === 0) {
    return;
  }

  const x0 = Math.floor((x - reach) / GRID_CELL);
  const x1 = Math.floor((x + reach) / GRID_CELL);
  const z0 = Math.floor((z - reach) / GRID_CELL);
  const z1 = Math.floor((z + reach) / GRID_CELL);

  for (let cx = x0; cx <= x1; cx += 1) {
    for (let cz = z0; cz <= z1; cz += 1) {
      const list = grid.cells.get(cellKey(cx, cz));

      if (list) {
        for (const circle of list) {
          visit(circle);
        }
      }
    }
  }
};

const minDistance = (a: Lane, b: Lane) => {
  const stepA = Math.max(1, Math.round(CONFLICT_STEP / a.step));
  const stepB = Math.max(1, Math.round(CONFLICT_STEP / b.step));
  let best = Number.POSITIVE_INFINITY;

  for (let i = 0; i < a.xs.length; i += stepA) {
    for (let j = 0; j < b.xs.length; j += stepB) {
      const d = Math.hypot(a.xs[i] - b.xs[j], a.zs[i] - b.zs[j]);

      if (d < best) {
        best = d;
      }
    }
  }

  // Always compare the end points too (merges into the same exit lane).
  const ea = a.xs.length - 1;
  const eb = b.xs.length - 1;

  return Math.min(best, Math.hypot(a.xs[ea] - b.xs[eb], a.zs[ea] - b.zs[eb]));
};

/** Lanes shorter than this sit inside a junction (median gaps of dual carriageways). */
export const SHORT_LANE = 12;

/** Metres of an ordinary lane's end / start checked against crossing paths. */
const ZONE_REACH = 10;

/** Stop at least this far before the end of the lane, metres. */
const MIN_STOP_BACK = 0.8;

interface Bounds {
  minX: number;
  minZ: number;
  maxX: number;
  maxZ: number;
}

const boundsOf = (lane: Lane): Bounds => {
  const b = {
    maxX: Number.NEGATIVE_INFINITY,
    maxZ: Number.NEGATIVE_INFINITY,
    minX: Number.POSITIVE_INFINITY,
    minZ: Number.POSITIVE_INFINITY,
  };

  for (let i = 0; i < lane.xs.length; i += 1) {
    b.minX = Math.min(b.minX, lane.xs[i]);
    b.maxX = Math.max(b.maxX, lane.xs[i]);
    b.minZ = Math.min(b.minZ, lane.zs[i]);
    b.maxZ = Math.max(b.maxZ, lane.zs[i]);
  }

  return b;
};

const boundsMeet = (a: Bounds, b: Bounds, pad: number) =>
  a.minX - pad <= b.maxX &&
  b.minX - pad <= a.maxX &&
  a.minZ - pad <= b.maxZ &&
  b.minZ - pad <= a.maxZ;

const distanceToLane = (lane: Lane, x: number, z: number) => {
  let best = Number.POSITIVE_INFINITY;

  for (let i = 0; i < lane.xs.length; i += 1) {
    const d = Math.hypot(lane.xs[i] - x, lane.zs[i] - z);

    if (d < best) {
      best = d;
    }
  }

  return best;
};

/** Metres from one end of `lane` that cross any of `others` (0 when clear). */
const zoneLength = (
  lane: Lane,
  others: readonly Lane[],
  fromEnd: boolean,
  hit: Set<number>
) => {
  let clear = 0;

  for (let d = 0; d <= ZONE_REACH; d += 1) {
    const s = fromEnd ? lane.length - d : d;

    const i = Math.min(
      Math.max(Math.round(s / lane.step), 0),
      lane.xs.length - 1
    );

    let crossed = false;

    for (const other of others) {
      if (distanceToLane(other, lane.xs[i], lane.zs[i]) < CONFLICT_DISTANCE) {
        hit.add(other.id);
        crossed = true;
      }
    }

    if (!crossed) {
      return clear;
    }

    clear = d + 1;
  }

  return clear;
};

/**
 * Junction geometry: marks lanes inside junctions (`gated`), which of them
 * cross or merge (`conflicts`), where an approach must stop so it is clear of
 * crossing paths (`stopBack`) and how far the start of an exit lane is still
 * inside the junction box (`startClear`, `startConflicts`).
 */
export const linkJunctions = (net: LaneNet) => {
  const all = net.lanes.filter(Boolean);
  const bounds = new Map<Lane, Bounds>();
  const gated: Lane[] = [];

  for (const lane of all) {
    lane.gated = lane.connector || lane.length < SHORT_LANE;
    bounds.set(lane, boundsOf(lane));

    if (lane.gated) {
      gated.push(lane);
    }
  }

  const box = (lane: Lane) => bounds.get(lane) ?? boundsOf(lane);
  const nextOf = new Map(all.map((lane) => [lane, new Set(lane.next)]));
  const follows = (a: Lane, b: Lane) => nextOf.get(a)?.has(b.id) === true;

  for (let i = 0; i < gated.length; i += 1) {
    const a = gated[i];

    for (let j = i + 1; j < gated.length; j += 1) {
      const b = gated[j];
      // One after the other on the same path: vehicles simply follow.
      const sequential = follows(a, b) || follows(b, a);

      if (
        !sequential &&
        boundsMeet(box(a), box(b), CONFLICT_DISTANCE) &&
        minDistance(a, b) < CONFLICT_DISTANCE
      ) {
        a.conflicts.push(b.id);
        b.conflicts.push(a.id);
      }
    }
  }

  for (const lane of all) {
    if (lane.gated) {
      continue;
    }

    const near = gated.filter((g) =>
      boundsMeet(box(lane), box(g), CONFLICT_DISTANCE + 1)
    );

    // End: anything crossing except this lane's own exits.
    const crossingEnd = near.filter((g) => !lane.next.includes(g.id));
    lane.stopBack = Math.max(
      MIN_STOP_BACK,
      zoneLength(lane, crossingEnd, true, new Set())
    );
    // Start: anything crossing except the paths that feed this lane.
    const crossingStart = near.filter((g) => !g.next.includes(lane.id));
    const hit = new Set<number>();
    lane.startClear = zoneLength(lane, crossingStart, false, hit);
    lane.startConflicts = [...hit];
  }
};

/**
 * Zebra crossings (district.py at signals, avenue.py at every 100 Feet Road
 * junction) sit a few metres out from the junction, beyond where the lane
 * graph ends. Metres from the junction centre, past the half width of the
 * crossing road, that a queue must stay behind (zebra plus stop line).
 */
const SIGNAL_ZEBRA_CLEAR = 5.8;
const AVENUE_ZEBRA_CLEAR = 8.9;

/** Never hold a vehicle back more than this share of a short lane. */
const MAX_STOP_SHARE = 0.4;

/**
 * Widest road at a junction apart from `own` (-1 counts every leg): the
 * avenue's zebra lies past the side road, a district zebra past the widest leg.
 */
const crossingWidth = (widths: ReadonlyMap<number, number>, own: number) => {
  let widest = 0;

  for (const [road, width] of widths) {
    if (road !== own) {
      widest = Math.max(widest, width);
    }
  }

  return widest;
};

/** Distance from a lane's end to the junction centre along the direction of travel. */
const toJunction = (lane: Lane, junction: { x: number; z: number }) => {
  const end = lane.xs.length - 1;

  if (end < 1) {
    return 0;
  }

  const tx = lane.xs[end] - lane.xs[end - 1];
  const tz = lane.zs[end] - lane.zs[end - 1];
  const norm = Math.hypot(tx, tz) || 1;

  return (
    ((junction.x - lane.xs[end]) * tx + (junction.z - lane.zs[end]) * tz) / norm
  );
};

/**
 * Pushes `stopBack` out so queues wait at the stop line, before the zebra,
 * rather than on it: signalled junctions and every junction on a road with a
 * median (100 Feet Road).
 */
export const stopBeforeZebras = (net: LaneNet) => {
  const roads = new Map(net.roads.map((road) => [road.id, road]));
  const legs = new Map<number, Map<number, number>>();
  const avenue = new Set<number>();

  for (const lane of net.lanes) {
    const road = lane && !lane.connector ? roads.get(lane.road) : undefined;

    if (!(lane && road)) {
      continue;
    }

    const widths = legs.get(lane.junction) ?? new Map<number, number>();
    widths.set(road.id, road.width);
    legs.set(lane.junction, widths);

    if (road.median > 0) {
      avenue.add(lane.junction);
    }
  }

  for (const lane of net.lanes) {
    const junction = lane && !lane.gated ? net.junctions[lane.junction] : null;
    const onAvenue = junction ? avenue.has(junction.id) : false;

    if (lane && junction && (junction.signal || onAvenue)) {
      const widths = legs.get(junction.id) ?? new Map<number, number>();

      const want =
        crossingWidth(widths, onAvenue ? lane.road : -1) / 2 +
        (onAvenue ? AVENUE_ZEBRA_CLEAR : SIGNAL_ZEBRA_CLEAR);

      const back = Math.min(
        want - toJunction(lane, junction),
        lane.length * MAX_STOP_SHARE
      );

      lane.stopBack = Math.max(lane.stopBack, back);
    }
  }
};

/** Marks each walk sample that lies on a carriageway (a road crossing). */
export const markCrossings = (net: LaneNet) => {
  const boxes = net.roads.map((road) => {
    let minX = Number.POSITIVE_INFINITY;
    let minZ = Number.POSITIVE_INFINITY;
    let maxX = Number.NEGATIVE_INFINITY;
    let maxZ = Number.NEGATIVE_INFINITY;

    for (let i = 0; i < road.pts.length; i += 2) {
      minX = Math.min(minX, road.pts[i]);
      maxX = Math.max(maxX, road.pts[i]);
      minZ = Math.min(minZ, road.pts[i + 1]);
      maxZ = Math.max(maxZ, road.pts[i + 1]);
    }

    const pad = road.width / 2;

    return {
      maxX: maxX + pad,
      maxZ: maxZ + pad,
      minX: minX - pad,
      minZ: minZ - pad,
      road,
    };
  });

  for (const walk of net.walks) {
    const flags = new Uint8Array(walk.xs.length);

    for (let i = 0; i < walk.xs.length; i += 1) {
      const x = walk.xs[i];
      const z = walk.zs[i];

      for (const box of boxes) {
        if (x < box.minX || x > box.maxX || z < box.minZ || z > box.maxZ) {
          continue;
        }

        if (distanceToPolyline(box.road.pts, x, z) < box.road.width / 2) {
          flags[i] = 1;
          break;
        }
      }
    }

    // Drop brushes shorter than a real crossing.
    let start = -1;

    for (let i = 0; i <= flags.length; i += 1) {
      const on = i < flags.length && flags[i] === 1;

      if (on && start < 0) {
        start = i;
      } else if (!on && start >= 0) {
        if ((i - start) * walk.step < MIN_CROSSING) {
          flags.fill(0, start, i);
        }

        start = -1;
      }
    }

    walk.road = flags;
  }
};

interface LaneLimits {
  kerb: Float32Array | null;
  median: Float32Array | null;
  n: number;
}

interface LaneSample {
  i: number;
  x: number;
  z: number;
  tx: number;
  tz: number;
  width: number;
}

/** Narrows one lane sample's lateral room by a parked vehicle's circle. */
const narrowAt = (limits: LaneLimits, p: LaneSample, c: Circle) => {
  const dx = c.x - p.x;
  const dz = c.z - p.z;
  const along = dx * p.tx + dz * p.tz;

  if (Math.abs(along) >= c.r) {
    return;
  }

  const lat = dx * p.tz - dz * p.tx;

  if (Math.abs(lat) > p.width / 2 + c.r + 0.3) {
    return;
  }

  const half = Math.sqrt(c.r * c.r - along * along);

  if (lat >= 0) {
    limits.kerb ??= new Float32Array(limits.n).fill(Number.POSITIVE_INFINITY);
    limits.kerb[p.i] = Math.min(limits.kerb[p.i], lat - half);
  } else {
    limits.median ??= new Float32Array(limits.n).fill(Number.NEGATIVE_INFINITY);
    limits.median[p.i] = Math.max(limits.median[p.i], lat + half);
  }
};

/**
 * Per-sample lateral limits from parked vehicles: `kerbLimit[i]` is the
 * largest lateral offset a body edge may reach on the kerb (+) side,
 * `medianLimit[i]` the smallest on the median (-) side.
 */
export const applyObstacles = (net: LaneNet, grid: CircleGrid) => {
  for (const lane of net.lanes) {
    if (!lane) {
      continue;
    }

    lane.kerbLimit = null;
    lane.medianLimit = null;

    if (grid.count === 0) {
      continue;
    }

    const n = lane.xs.length;
    const limits: LaneLimits = { kerb: null, median: null, n: lane.xs.length };
    const reach = lane.width / 2 + 2.5;

    for (let i = 0; i < n; i += 1) {
      const j = Math.min(i + 1, n - 1);
      const k = Math.max(j - 1, 0);

      const len =
        Math.hypot(lane.xs[j] - lane.xs[k], lane.zs[j] - lane.zs[k]) || 1;

      const sample: LaneSample = {
        i,
        tx: (lane.xs[j] - lane.xs[k]) / len,
        tz: (lane.zs[j] - lane.zs[k]) / len,
        width: lane.width,
        x: lane.xs[i],
        z: lane.zs[i],
      };

      forCirclesNear(grid, sample.x, sample.z, reach, (c) =>
        narrowAt(limits, sample, c)
      );
    }

    lane.kerbLimit = limits.kerb;
    lane.medianLimit = limits.median;
  }
};
