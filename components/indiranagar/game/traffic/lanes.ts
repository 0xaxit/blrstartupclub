// Lane graph for the traffic simulation, parsed from public/indiranagar/lanes.json
// (written on m071 by blender/props/export_vehicles.py). Web frame: x = east,
// z = -north, metres. India drives on the LEFT: lane index 0 is beside the
// median, count - 1 is the kerb lane.

/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/no-unknown-parameters, anti-slop/no-unsafe-dictionary-type */
// This module is the parse step at the I/O boundary, so it inspects raw JSON.

import { CatmullRomCurve3, Vector3 } from "three";

import { assetUrl } from "../../asset-url";

export const LANES_URL = assetUrl("/indiranagar/lanes.json");

/** Arc-length step of the smoothed lane samples, metres. */
const SAMPLE_STEP = 1;

export type TurnKind = "straight" | "left" | "right" | "uturn";

export interface Lane {
  id: number;
  connector: boolean;
  road: number;
  edge: number;
  dir: number;
  index: number;
  count: number;
  width: number;
  /** Speed limit, m/s. */
  speed: number;
  bus: boolean;
  /** Junction at the end of the lane (connectors: the junction they cross). */
  junction: number;
  /** Signal group of the approach (0 | 1) or -1 when unsignalled. */
  group: number;
  turn: TurnKind;
  stops: number[];
  next: number[];
  /** Evenly spaced Catmull-Rom samples. */
  xs: Float32Array;
  zs: Float32Array;
  step: number;
  length: number;
  /** Sibling lane toward the kerb (left) / the median (right), -1 if none. */
  leftId: number;
  rightId: number;
  /** Inside a junction: a connector, or a lane too short to stop in (network.ts). */
  gated: boolean;
  /** Gated lanes only: ids of gated lanes whose paths cross or merge with this one. */
  conflicts: number[];
  /** Ordinary lanes: stop this far before the end to stay clear of crossing paths. */
  stopBack: number;
  /** Ordinary lanes: the first metres still inside the junction box, and what crosses them. */
  startClear: number;
  startConflicts: number[];
  /** Lateral room left by parked vehicles per sample (network.ts), null when none. */
  kerbLimit: Float32Array | null;
  medianLimit: Float32Array | null;
}

export interface Junction {
  id: number;
  x: number;
  z: number;
  signal: boolean;
}

export interface Walk {
  id: number;
  y: number;
  /** 1 where the sample is on a carriageway (a crossing), filled by network.ts. */
  road: Uint8Array;
  xs: Float32Array;
  zs: Float32Array;
  step: number;
  length: number;
}

export interface RoadLine {
  id: number;
  width: number;
  median: number;
  pts: Float32Array;
}

export interface LaneNet {
  y: number;
  lanes: Lane[];
  /** Plain lanes (not connectors), for spawning. */
  spawnable: Lane[];
  junctions: Junction[];
  walks: Walk[];
  roads: RoadLine[];
}

export interface LanePoint {
  x: number;
  z: number;
  /** Unit tangent. */
  tx: number;
  tz: number;
}

type UnknownRecord = Record<string, unknown>;

const isRecord = (value: unknown): value is UnknownRecord =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const num = (value: unknown, fallback = 0): number =>
  typeof value === "number" && Number.isFinite(value) ? value : fallback;

const points = (value: unknown): [number, number][] => {
  if (!Array.isArray(value)) {
    return [];
  }

  const out: [number, number][] = [];

  for (const p of value) {
    if (
      Array.isArray(p) &&
      typeof p[0] === "number" &&
      typeof p[1] === "number"
    ) {
      out.push([p[0], p[1]]);
    }
  }

  return out;
};

const numbers = (value: unknown): number[] =>
  Array.isArray(value)
    ? value.filter((n): n is number => typeof n === "number")
    : [];

const toTurn = (value: unknown): TurnKind => {
  switch (value) {
    case "left":
    case "right":
    case "uturn": {
      return value;
    }

    default: {
      return "straight";
    }
  }
};

interface Sampled {
  xs: Float32Array;
  zs: Float32Array;
  step: number;
  length: number;
}

const sample = (pts: [number, number][], smooth: boolean): Sampled => {
  let length = 0;

  for (let i = 1; i < pts.length; i += 1) {
    length += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  }

  const n = Math.max(2, Math.ceil(length / SAMPLE_STEP) + 1);
  const xs = new Float32Array(n);
  const zs = new Float32Array(n);

  if (smooth && pts.length > 2) {
    const curve = new CatmullRomCurve3(
      pts.map(([x, z]) => new Vector3(x, 0, z)),
      false,
      "centripetal"
    );

    curve.arcLengthDivisions = Math.max(50, n * 2);
    const spaced = curve.getSpacedPoints(n - 1);

    for (const [i, p] of spaced.entries()) {
      xs[i] = p.x;
      zs[i] = p.z;
    }

    length = curve.getLength();
  } else {
    // Linear resample at even spacing.
    let seg = 1;
    let segStart = 0;

    for (let i = 0; i < n; i += 1) {
      const s = (i / (n - 1)) * length;

      while (seg < pts.length - 1) {
        const segLen = Math.hypot(
          pts[seg][0] - pts[seg - 1][0],
          pts[seg][1] - pts[seg - 1][1]
        );

        if (segStart + segLen >= s) {
          break;
        }

        segStart += segLen;
        seg += 1;
      }

      const [ax, az] = pts[seg - 1];
      const [bx, bz] = pts[Math.min(seg, pts.length - 1)];
      const segLen = Math.hypot(bx - ax, bz - az) || 1;
      const t = Math.min(Math.max((s - segStart) / segLen, 0), 1);
      xs[i] = ax + (bx - ax) * t;
      zs[i] = az + (bz - az) * t;
    }
  }

  return {
    length: Math.max(length, 0.01),
    step: length / (n - 1) || 1,
    xs,
    zs,
  };
};

/** Position and unit tangent at arc length s (clamped to the lane). */
export const pointOn = (
  path: Sampled,
  s: number,
  out: LanePoint
): LanePoint => {
  const n = path.xs.length;
  const f = Math.min(Math.max(s / path.step, 0), n - 1.0001);
  const i = Math.floor(f);
  const t = f - i;
  const ax = path.xs[i];
  const az = path.zs[i];
  const bx = path.xs[i + 1];
  const bz = path.zs[i + 1];
  out.x = ax + (bx - ax) * t;
  out.z = az + (bz - az) * t;
  const len = Math.hypot(bx - ax, bz - az) || 1;
  out.tx = (bx - ax) / len;
  out.tz = (bz - az) / len;

  return out;
};

const siblingKey = (edge: number, dir: number, index: number) =>
  `${edge}:${dir}:${index}`;

const parseLane = (raw: UnknownRecord): Lane | null => {
  const pts = points(raw.pts);

  if (pts.length < 2) {
    return null;
  }

  return {
    ...sample(pts, true),
    bus: raw.bus === true,
    conflicts: [],
    connector: raw.kind === "connector",
    count: num(raw.count, 1),
    dir: num(raw.dir),
    edge: num(raw.edge, -1),
    gated: false,
    group: num(raw.group, -1),
    id: num(raw.id),
    index: num(raw.index),
    junction: num(raw.junction, -1),
    kerbLimit: null,
    leftId: -1,
    medianLimit: null,
    next: numbers(raw.next),
    rightId: -1,
    road: num(raw.road),
    speed: num(raw.speed, 8),
    startClear: 0,
    startConflicts: [],
    stopBack: 0.8,
    stops: numbers(raw.stops),
    turn: toTurn(raw.turn),
    width: num(raw.width, 3),
  };
};

/** Links each lane to its kerb-side / median-side siblings and drops dangling next ids. */
const linkLanes = (lanes: Lane[], byId: Lane[]) => {
  const siblings = new Map<string, number>();

  for (const lane of lanes) {
    if (!lane.connector) {
      siblings.set(siblingKey(lane.edge, lane.dir, lane.index), lane.id);
    }
  }

  for (const lane of lanes) {
    lane.next = lane.next.filter((id) => byId[id] !== undefined);

    if (lane.connector) {
      continue;
    }

    lane.leftId =
      siblings.get(siblingKey(lane.edge, lane.dir, lane.index + 1)) ?? -1;
    lane.rightId =
      siblings.get(siblingKey(lane.edge, lane.dir, lane.index - 1)) ?? -1;
  }
};

const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);

const parseJunction = (raw: UnknownRecord): Junction => ({
  id: num(raw.id),
  signal: raw.signal === true,
  x: num(raw.x),
  z: num(raw.z),
});

const parseWalk = (raw: UnknownRecord): Walk | null => {
  const pts = points(raw.pts);

  return pts.length >= 2
    ? {
        id: num(raw.id),
        road: new Uint8Array(0),
        y: num(raw.y, 0.06),
        ...sample(pts, false),
      }
    : null;
};

const parseRoad = (raw: UnknownRecord): RoadLine | null => {
  const pts = points(raw.pts);

  return pts.length >= 2
    ? {
        id: num(raw.id),
        median: num(raw.median),
        pts: Float32Array.from(pts.flat()),
        width: num(raw.width, 6),
      }
    : null;
};

/** Parses every entry, keeping the ones that are valid (one pass). */
const parseAll = <T>(
  items: unknown[],
  parse: (raw: UnknownRecord) => T | null
): T[] => {
  const out: T[] = [];

  for (const raw of items) {
    const item = isRecord(raw) ? parse(raw) : null;

    if (item !== null) {
      out.push(item);
    }
  }

  return out;
};

export const parseLanes = (data: unknown): LaneNet => {
  if (!isRecord(data) || !Array.isArray(data.lanes)) {
    throw new TypeError("lanes.json: missing lanes");
  }

  const lanes = parseAll(data.lanes, parseLane);
  // Ids are dense in the file; index by id anyway so a dropped lane can't shift them.
  const byId: Lane[] = [];

  for (const lane of lanes) {
    byId[lane.id] = lane;
  }

  linkLanes(lanes, byId);
  const junctions: Junction[] = [];

  for (const junction of parseAll(list(data.junctions), parseJunction)) {
    junctions[junction.id] = junction;
  }

  return {
    junctions,
    lanes: byId,
    roads: parseAll(list(data.roads), parseRoad),
    spawnable: lanes.filter((lane) => !lane.connector && lane.length > 12),
    walks: parseAll(list(data.walks), parseWalk),
    y: num(data.y, 0.02),
  };
};

/** Distance from (x, z) to a flat [x0, z0, x1, z1, ...] polyline. */
export const distanceToPolyline = (
  pts: Float32Array,
  x: number,
  z: number
): number => {
  let best = Number.POSITIVE_INFINITY;

  for (let i = 2; i < pts.length; i += 2) {
    const ax = pts[i - 2];
    const az = pts[i - 1];
    const dx = pts[i] - ax;
    const dz = pts[i + 1] - az;
    const len2 = dx * dx + dz * dz || 1;
    const t = Math.min(Math.max(((x - ax) * dx + (z - az) * dz) / len2, 0), 1);
    const d = Math.hypot(x - (ax + dx * t), z - (az + dz * t));

    if (d < best) {
      best = d;
    }
  }

  return best;
};

let pending: Promise<LaneNet | null> | null = null;

/** Fetches and parses lanes.json once per page; null when the file is missing. */
export const requestLanes = (): Promise<LaneNet | null> => {
  pending ??= (async () => {
    try {
      const response = await fetch(LANES_URL);

      if (!response.ok) {
        return null;
      }

      return parseLanes(await response.json());
    } catch {
      return null;
    }
  })();

  return pending;
};
