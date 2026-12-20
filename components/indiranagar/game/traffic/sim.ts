// Bengaluru traffic simulation: lane following on the lanes.json graph (left-
// hand traffic), IDM car-following against the vehicle ahead in the same or a
// neighbouring lane, junction conflict yielding, autos weaving, two-wheelers
// filtering, buses serving stops, signals with free left turns, parked
// vehicles squeezed past, pedestrians given way to, and the player as an
// obstacle (brake, honk, shout in Kannada, swerve). Pure TypeScript: the
// component feeds it the player pose and draws its instances.

import { Euler, Matrix4, Quaternion, Vector3 } from "three";

import { playOneShot, setLoop, shoutSoundId } from "../audio-bus";
import type { SoundId, SoundPosition, VehicleKind } from "../audio-bus";
import type { TrafficBody } from "../game-store";
import { KANNADA_LINES } from "../kannada-lines";
import type { KannadaSpeaker } from "../kannada-lines";
import { pointOn } from "./lanes";
import type { Lane, LaneNet, LanePoint } from "./lanes";
import {
  applyObstacles,
  buildCircleGrid,
  linkJunctions,
  markCrossings,
  stopBeforeZebras,
} from "./network";
import type { Circle, CircleGrid } from "./network";
import { createCrowd } from "./pedestrians";
import type { PedKind, Pedestrian } from "./pedestrians";
import type { SignalLight } from "./signals";
import type { Template, TemplateSet } from "./templates";

export type DriverKind = "auto" | "car" | "scooter" | "bike" | "bus";

interface DriverParams {
  accel: number;
  brake: number;
  headway: number;
  minGap: number;
  speedLo: number;
  speedHi: number;
  /** Max lateral speed, m/s. */
  latSpeed: number;
  /** Seconds between weave / lane-change thoughts. */
  weaveEvery: number;
  sound: VehicleKind;
  speaker: KannadaSpeaker;
  /** Seconds stuck behind the player before trying to get round. */
  patienceLo: number;
  patienceHi: number;
  honkLo: number;
  honkHi: number;
  /** Two quick taps (auto bulb horn, scooter beep) instead of one. */
  doubleHonk: boolean;
  /** Nose-dive per m/s² of braking, radians. */
  dive: number;
}

const DRIVERS: Record<DriverKind, DriverParams> = {
  auto: {
    accel: 1.5,
    brake: 3.2,
    dive: 0.009,
    doubleHonk: true,
    headway: 0.8,
    honkHi: 3,
    honkLo: 1.8,
    latSpeed: 1.6,
    minGap: 1.2,
    patienceHi: 5,
    patienceLo: 2.5,
    sound: "auto",
    speaker: "auto",
    speedHi: 1,
    speedLo: 0.72,
    weaveEvery: 3.5,
  },
  bike: {
    accel: 2.8,
    brake: 4,
    dive: 0.006,
    doubleHonk: true,
    headway: 0.6,
    honkHi: 2.8,
    honkLo: 1.6,
    latSpeed: 1.8,
    minGap: 0.9,
    patienceHi: 3.5,
    patienceLo: 1.5,
    sound: "bike",
    speaker: "bike",
    speedHi: 1.3,
    speedLo: 0.9,
    weaveEvery: 2.5,
  },
  bus: {
    accel: 0.9,
    brake: 2.2,
    dive: 0.004,
    doubleHonk: false,
    headway: 1.5,
    honkHi: 3.8,
    honkLo: 2.4,
    latSpeed: 0.8,
    minGap: 2.5,
    patienceHi: 8,
    patienceLo: 4.5,
    sound: "bus",
    speaker: "bus",
    speedHi: 0.9,
    speedLo: 0.72,
    weaveEvery: 12,
  },
  car: {
    accel: 1.8,
    brake: 2.8,
    dive: 0.008,
    doubleHonk: false,
    headway: 1,
    honkHi: 3.6,
    honkLo: 2.2,
    latSpeed: 1,
    minGap: 1.8,
    patienceHi: 6,
    patienceLo: 3.5,
    sound: "car",
    speaker: "car",
    speedHi: 1.1,
    speedLo: 0.85,
    weaveEvery: 7,
  },
  scooter: {
    accel: 2.4,
    brake: 3.5,
    dive: 0.006,
    doubleHonk: true,
    headway: 0.7,
    honkHi: 3,
    honkLo: 1.8,
    latSpeed: 1.7,
    minGap: 0.9,
    patienceHi: 4,
    patienceLo: 1.8,
    sound: "bike",
    speaker: "bike",
    speedHi: 1.2,
    speedLo: 0.8,
    weaveEvery: 3,
  },
};

/** Bengaluru mix: two-wheelers dominate, autos everywhere, a few buses. */
const KIND_WEIGHTS: [DriverKind, number][] = [
  ["auto", 25],
  ["car", 25],
  ["scooter", 28],
  ["bike", 16],
  ["bus", 6],
];

const TURN_WEIGHT = { left: 2, right: 2, straight: 6, uturn: 0.4 } as const;
const BUS_TURN_WEIGHT = { left: 1, right: 0.6, straight: 8, uturn: 0 } as const;

// ---- tuning ----
const LOOKAHEAD = 55;
const EMERGENCY_BRAKE = 9;

/** Rate at which braking / acceleration can build up, m/s³. */
const JERK_BRAKE = 30;

/** Beyond this demanded deceleration the brakes go on at once. */
const PANIC_BRAKE = 5;
const JERK_ACCEL = 9;
const PLAYER_RADIUS = 0.4;
const PLAYER_MIN_GAP = 2.2;
const PLAYER_SCAN_RANGE = 70;
const PLAYER_BLOCK_GAP = 7;
const PED_MIN_GAP = 1.6;
const STATIC_MIN_GAP = 1.2;
const SCAN_STEP = 0.8;
const FIRST_HONK = 0.3;
const SHOUT_DELAY_LO = 1.3;
const SHOUT_DELAY_HI = 1.9;
const SHOUT_COOLDOWN = 12;
const GLOBAL_SHOUT_GAP = 3.5;
const DOUBLE_HONK_GAP = 0.28;
const BUBBLE_SECONDS = 3.4;
const CLEAR_RESET = 1.2;
const PED_HONK_AFTER = 1.6;
const PED_HONK_EVERY = 4.5;
const STATIC_CHANGE_AFTER = 1.2;
const SIGNAL_CYCLE = 46;
const SIGNAL_GREEN = 18;
const SIGNAL_AMBER = 3;
const SIGNAL_HALF = 23;

/** Decide to enter a junction this far (m) before the stop line, at least. */
const COMMIT_MIN = 7;

/** Exit lane must have this much free room beyond the vehicle, metres. */
const EXIT_ROOM = 1.5;
const JUNCTION_GIVE_UP = 30;

/** Waiting at a junction whose way out is blocked: pick another exit every, s. */
const REROUTE_EVERY = 5;
const STOP_APPROACH = 60;
const STOP_DWELL_LO = 7;
const STOP_DWELL_HI = 13;
const LANE_END_MARGIN = 15;

/**
 * Graphics settings: `range` multiplies every spawn, draw and despawn radius
 * below, `density` the side-street top-up (1 = the tuned defaults).
 */
const tuning = { density: 1, range: 1 };

export const setTrafficTuning = (range: number, density: number) => {
  tuning.range = range;
  tuning.density = density;
};

const DESPAWN_RANGE = 175;
const SPAWN_MAX = 150;

/**
 * Spawns happen out of sight: behind a building, behind the camera (and far
 * enough that an orbiting camera doesn't catch them appearing) or past the
 * draw range.
 */
const SPAWN_BEHIND_MIN = 55;
const SPAWN_OCCLUDED_MIN = 20;
const SPAWN_HIDDEN_COS = 0.2;

/** Explore: keep this many vehicles on the side streets around the player. */
const LOCAL_MINOR_TARGET = 26;

/** Junctions this close (x + z, m) to the player route drivers toward them. */
const ATTRACT_RANGE = 110;
const ATTRACT_CHANCE = 0.55;
const ATTRACT_STRIDE = 4;
const LOCAL_RANGE = 75;
const LOCAL_SPAWN_MIN = 20;
const LOCAL_SPAWN_MAX = 70;

/** Most local spawns land this close, so the street you're on is busy, m. */
const LOCAL_NEAR = 45;
const LOCAL_NEAR_CHANCE = 0.7;
const LOCAL_EVERY = 0.35;
const LOCAL_SAMPLE_STEP = 10;

/** Far from the player (or on the map) the path scan runs every other frame. */
const SCAN_LOD_RANGE = 80;

/** Bodies within this range of the player are solid to the player, metres. */
const BODY_RANGE = 14;

/** Lateral acceleration limit (steering can't snap), m/s². */
const LAT_ACCEL = 4;

/** Heading can turn at most this fast, rad/s (no one-frame yaw snaps). */
const MAX_YAW_RATE = 2.6;

/** A swerve that makes no lateral progress for this long is abandoned. */
const SWERVE_STALL = 2.5;

/** After a failed attempt to get round the player, think again this soon, s. */
const SWERVE_RETRY = 0.5;

/**
 * Blocked this long (s) with no polite way round: nose into the next lane
 * the way a BMTC bus does, as long as whoever is coming can still brake.
 */
const ASSERTIVE_AFTER = 5;

/** Braking a follower in the target lane is expected to manage, m/s². */
const ASSERTIVE_BRAKE = 5;

/** Hold a spawnToward vehicle's line (no weaving) this long past arrival, s. */
const SPAWN_HOLD_LINE = 6;

/** Hold a swerve until the player is this far behind the rear bumper, m. */
const PASS_MARGIN = 2;
const PASS_RANGE = 30;

/** Queued behind a vehicle that is stuck at the player: honk in sympathy. */
const QUEUE_HONK_AFTER = 1.8;
const QUEUE_HONK_LO = 2.5;
const QUEUE_HONK_HI = 5.5;
const QUEUE_HONK_RANGE = 45;
const GLOBAL_QUEUE_HONK_GAP = 0.7;

/** Junction boxes: vehicles on crossing paths keep this lateral margin, m. */
const CROSS_MARGIN = 0.3;
const CROSS_GIVE_UP = 6;
const TELEPORT_JUMP = 30;
const NEAR_SPAWN = 95;
const FAR_SPAWN_SKIP = 0.55;
const WARM_SECONDS = 1.2;
const WARM_SPAWNS = 30;
const STUCK_SECONDS = 25;

/** Stuck at a parked car inside a junction box this long: squeeze past, s. */
const JUNCTION_SQUEEZE = 4;
const ENGINE_VOICES = 6;
const ENGINE_RANGE = 50;
const ENGINE_EVERY = 0.2;

const SWAY_AMPLITUDE: Record<DriverKind, number> = {
  auto: 0.03,
  bike: 0.012,
  bus: 0.008,
  car: 0.01,
  scooter: 0.012,
};

const GRAVITY = 9.81;
const MAX_LEAN = 0.38;
const MAX_DIVE = 0.07;
const PITCH_STIFFNESS = 90;
const PITCH_DAMPING = 11;
const PED_RANGE = 100;
const PED_SPAWN_MIN = 25;
const PED_SPAWN_MAX = 75;
const LOG_LIMIT = 400;

/** On foot: instances past this (fogged out) or this far behind the camera aren't drawn. */
const DRAW_RANGE = 150;
const DRAW_BEHIND = 25;

/** Blob shadows float this far above the road to avoid z-fighting. */
const BLOB_LIFT = 0.025;

/** Pedestrians this close to the camera (x or z, metres) are not drawn. */
const CAMERA_CLEAR = 1.4;

/** Small movers (two-wheelers, pedestrians) are not drawn past this, metres. */
const SMALL_DRAW_RANGE = 95;

/** Lateral clearance kept to other vehicles and parked ones, metres. */
const SIDE_MARGIN = 0.18;
const LATERAL_CREEP = 0.25;

export interface TrafficEvent {
  t: number;
  type: "honk" | "shout" | "skid" | "brake" | "swerve" | "stop" | "yield";
  sound?: SoundId;
  vehicle: number;
  kind: DriverKind;
  x: number;
  z: number;
  line?: string;
}

export interface Bubble {
  key: number;
  vehicle: number;
  kannada: string;
  english: string;
  until: number;
}

/** What is holding a vehicle back this frame (for tests and tuning). */
export type Limit =
  | "free"
  | "leader"
  | "junction"
  | "bus-stop"
  | "player"
  | "pedestrian"
  | "parked";

export interface Vehicle {
  id: number;
  kind: DriverKind;
  params: DriverParams;
  template: Template;
  lane: Lane;
  nextLane: Lane | null;
  /** Cleared through the junction box ahead along `route`. */
  committed: boolean;
  /** Pre-planned lanes through the junction box (starts with nextLane). */
  route: Lane[];
  s: number;
  v: number;
  accel: number;
  speedFactor: number;
  lat: number;
  latTarget: number;
  latBase: number;
  latVel: number;
  length: number;
  halfWidth: number;
  height: number;
  x: number;
  y: number;
  z: number;
  yaw: number;
  pitch: number;
  pitchVel: number;
  roll: number;
  spin: number;
  phase: number;
  weaveTimer: number;
  changeCooldown: number;
  junctionWait: number;
  stuck: number;
  // player reaction
  blocked: number;
  clear: number;
  nextHonk: number;
  doubleHonkAt: number;
  shoutAt: number;
  lastShout: number;
  patience: number;
  swerving: number;
  skidded: boolean;
  playerGap: number;
  /** Straight-line distance to the player (Infinity on the map). */
  playerDistance: number;
  // pedestrians / parked vehicles in the path
  pedGap: number;
  staticGap: number;
  pedWait: number;
  pedHonkAt: number;
  staticWait: number;
  /** This frame's wanted acceleration and the constraint that set it. */
  wanted: number;
  limit: Limit;
  // bus stops
  served: number;
  dwell: number;
  /** Seconds a swerve has made no lateral progress. */
  swerveStall: number;
  /** Heading actually drawn (rate-limited toward the path heading). */
  drawYaw: number;
  /** Arc length and lane of the last full path scan (LOD). */
  scanS: number;
  scanLane: Lane | null;
  /** The vehicle directly ahead (same or next lane), if any. */
  leaderId: number;
  queueWait: number;
  queueHonkAt: number;
}

export interface TrafficStats {
  blocked: number;
  bubbles: number;
  meanSpeed: number;
  moving: number;
  pedestrians: number;
  vehicles: number;
  /** Kerb-parked vehicles known to the simulation (avoidance circles). */
  parked: number;
}

export interface FocusInput {
  playing: boolean;
  x: number;
  z: number;
  listener: SoundPosition;
  /** Camera forward (unit, x/z), for drawing only what can be seen. */
  forwardX: number;
  forwardZ: number;
  /** True when a building hides the ground point from the camera. */
  occluded?: (x: number, z: number) => boolean;
}

export interface TrafficSim {
  vehicles: Vehicle[];
  /** Solid bodies near the player this frame (reused array, pooled items). */
  bodies: TrafficBody[];
  /** Live walkers, dogs and cows (stable array; x, z, radius per agent). */
  crowd: readonly Pedestrian[];
  bubbles: Bubble[];
  bubbleVersion: number;
  events: TrafficEvent[];
  target: number;
  pedTarget: Record<PedKind, number>;
  update: (dt: number, time: number, focus: FocusInput) => void;
  /** Force a vehicle onto the lane under the player, `distance` m upstream. */
  spawnToward: (
    x: number,
    z: number,
    distance: number,
    kind?: DriverKind
  ) => number;
  /** Kerb-parked vehicles to squeeze past (replaces the previous set). */
  setObstacles: (circles: readonly Circle[]) => void;
  /** Light shown to an approach of a signalled junction at `time`. */
  signalState: (junction: number, group: number, time: number) => SignalLight;
  stats: () => TrafficStats;
  /** Walkers, dogs and the cow (positions for tests). */
  pedestrians: () => { kind: string; x: number; z: number; yaw: number }[];
  dispose: () => void;
}

const rand = (lo: number, hi: number) => lo + Math.random() * (hi - lo);

const clamp = (x: number, lo: number, hi: number) =>
  Math.min(Math.max(x, lo), hi);

const pick = <T>(items: readonly T[]): T =>
  items[Math.floor(Math.random() * items.length)];

const weighted = <T>(items: readonly [T, number][]): T => {
  let total = 0;

  for (const [, w] of items) {
    total += w;
  }

  let r = Math.random() * total;

  for (const [item, w] of items) {
    r -= w;

    if (r <= 0) {
      return item;
    }
  }

  const last = items.at(-1);

  if (!last) {
    throw new Error("weighted: empty choice list");
  }

  return last[0];
};

const idm = (
  v: number,
  v0: number,
  gap: number,
  dv: number,
  p: DriverParams,
  minGap: number
) => {
  const desired =
    minGap +
    Math.max(0, v * p.headway + (v * dv) / (2 * Math.sqrt(p.accel * p.brake)));

  const ratio = desired / Math.max(gap, 0.05);

  return p.accel * (1 - (v / Math.max(v0, 0.5)) ** 4 - ratio * ratio);
};

/**
 * IDM, but never braking much harder than the stop actually needs: plain
 * IDM slams on ~9 m/s² for anything that appears inside its desired gap,
 * which reads as hitting a wall.
 */
const brakeFor = (
  veh: Vehicle,
  v0: number,
  gap: number,
  leadSpeed: number,
  minGap: number
) => {
  const { params } = veh;
  const soft = idm(veh.v, v0, gap, veh.v - leadSpeed, params, minGap);
  const closing = veh.v - leadSpeed;

  if (soft >= 0 || closing <= 0) {
    return soft;
  }

  const room = Math.max(gap - minGap * 0.5, 0.1);
  const needed = (closing * closing) / (2 * room);

  return Math.max(soft, -Math.max(needed * 1.3, params.brake * 0.6));
};

const freeAccel = (v: number, v0: number, p: DriverParams) =>
  p.accel * (1 - (v / Math.max(v0, 0.5)) ** 4);

export const signalLight = (
  junction: number,
  group: number,
  time: number
): SignalLight => {
  const offset = (junction * 7.3) % SIGNAL_CYCLE;
  const t = (time + offset) % SIGNAL_CYCLE;
  const start = group * SIGNAL_HALF;

  if (t >= start && t < start + SIGNAL_GREEN) {
    return "green";
  }

  if (t >= start + SIGNAL_GREEN && t < start + SIGNAL_GREEN + SIGNAL_AMBER) {
    return "amber";
  }

  return "red";
};

const wrapAngle = (a: number) => {
  let x = a;

  while (x > Math.PI) {
    x -= Math.PI * 2;
  }

  while (x < -Math.PI) {
    x += Math.PI * 2;
  }

  return x;
};

/** Where a junction connector leads (the lane itself for ordinary lanes). */
const exitOf = (lane: Lane, lanes: Lane[]) =>
  lane.connector && lane.next.length > 0 ? (lanes[lane.next[0]] ?? lane) : lane;

/** Weight of an option whose exit is choked by parked vehicles. */
const CHOKED_WEIGHT = 0.001;

/** Lanes parked vehicles narrow: lane id -> the tightest room left, metres. */
type RoomMap = ReadonlyMap<number, number>;

const chokedFor = (
  lane: Lane,
  lanes: Lane[],
  rooms: RoomMap | undefined,
  need: number
) => (rooms?.get(exitOf(lane, lanes).id) ?? Number.POSITIVE_INFINITY) < need;

const chooseNext = (
  lane: Lane,
  lanes: Lane[],
  bus: boolean,
  rooms?: RoomMap,
  need = 0
): Lane | null => {
  if (lane.next.length === 0) {
    return null;
  }

  const weights = bus ? BUS_TURN_WEIGHT : TURN_WEIGHT;
  const options: [Lane, number][] = [];

  for (const id of lane.next) {
    const next = lanes[id];

    if (next) {
      const blocked = chokedFor(next, lanes, rooms, need);
      const weight = weights[next.turn] + 0.01;
      options.push([next, blocked ? weight * CHOKED_WEIGHT : weight]);
    }
  }

  return options.length > 0 ? weighted(options) : null;
};

/** Relative traffic density by road class (read off the lane speed limit). */
const roadWeight = (lane: Lane) => {
  if (lane.speed >= 11) {
    return 1;
  }

  if (lane.speed >= 9) {
    return 0.4;
  }

  return lane.speed >= 8 ? 0.16 : 0.05;
};

const spawnKind = (lane: Lane): DriverKind => {
  const kerb = lane.index === lane.count - 1;

  for (;;) {
    const kind = weighted(KIND_WEIGHTS);

    if (kind !== "bus" || (lane.bus && kerb)) {
      return kind;
    }
  }
};

/** Side streets: mostly two-wheelers and autos, the odd car, never a bus. */
const MINOR_KIND_WEIGHTS: [DriverKind, number][] = [
  ["auto", 24],
  ["car", 16],
  ["scooter", 40],
  ["bike", 20],
];

const isMinor = (lane: Lane) => !lane.connector && roadWeight(lane) < 1;

/** Within `reach` (x + z, metres) of the player, on foot. */
const nearPlayer = (x: number, z: number, focus: FocusInput, reach: number) =>
  focus.playing && Math.abs(x - focus.x) + Math.abs(z - focus.z) < reach;

/** A walker brushing the follow camera would fill the screen: skip it. */
const atCamera = (x: number, z: number, focus: FocusInput) =>
  focus.playing &&
  Math.abs(x - focus.listener.x) < CAMERA_CLEAR &&
  Math.abs(z - focus.listener.z) < CAMERA_CLEAR;

/** Room a vehicle needs to get by: its width plus the side margins. */
const needOf = (halfWidth: number) => 2 * (halfWidth + SIDE_MARGIN);

const isTwoWheeler = (kind: DriverKind) =>
  kind === "scooter" || kind === "bike";

/** On foot, skip what is far away in the haze or well behind the camera. */
const visible = (
  x: number,
  z: number,
  focus: FocusInput,
  range = DRAW_RANGE * tuning.range
) => {
  if (!focus.playing) {
    return true;
  }

  const dx = x - focus.listener.x;
  const dz = z - focus.listener.z;

  if (dx * dx + dz * dz > range * range) {
    return false;
  }

  return dx * focus.forwardX + dz * focus.forwardZ > -DRAW_BEHIND;
};

/**
 * Could the camera see something appear here? (Spawning only where it
 * can't.) Hidden: past the draw range, behind a building (at least
 * `SPAWN_OCCLUDED_MIN` away), or behind the camera and at least `near` away.
 */
const inSight = (x: number, z: number, focus: FocusInput, near: number) => {
  const dx = x - focus.listener.x;
  const dz = z - focus.listener.z;
  const d = Math.hypot(dx, dz);

  if (d > DRAW_RANGE * tuning.range + 5) {
    return false;
  }

  if (d < Math.min(near, SPAWN_OCCLUDED_MIN)) {
    return true;
  }

  if (focus.occluded?.(x, z)) {
    return false;
  }

  if (d < near) {
    return true;
  }

  return (dx * focus.forwardX + dz * focus.forwardZ) / d > SPAWN_HIDDEN_COS;
};

const INF = Number.POSITIVE_INFINITY;

const hasStatics = (lane: Lane | null) =>
  Boolean(lane && (lane.kerbLimit || lane.medianLimit));

/** Would a body at `lat` (half width `halfWidth`) touch a parked vehicle at `s`? */
const staticHit = (lane: Lane, s: number, lat: number, halfWidth: number) => {
  const i = Math.round(s / lane.step);

  if (i < 0 || i >= lane.xs.length) {
    return false;
  }

  const kerb = lane.kerbLimit ? lane.kerbLimit[i] : INF;
  const median = lane.medianLimit ? lane.medianLimit[i] : -INF;

  return lat + halfWidth > kerb + 0.02 || lat - halfWidth < median - 0.02;
};

interface Neighbour {
  /** Other vehicle's lateral offset and arc length in `veh`'s lane frame. */
  lat: number;
  s: number;
}

export const createTrafficSim = (
  net: LaneNet,
  set: TemplateSet
): TrafficSim => {
  const { lanes } = net;
  linkJunctions(net);
  stopBeforeZebras(net);
  markCrossings(net);
  const vehicles: Vehicle[] = [];
  const events: TrafficEvent[] = [];
  const bubbles: Bubble[] = [];
  const live = new Map<Template, number>();
  const crowd = createCrowd(net, set, live);
  const buckets = new Map<number, Vehicle[]>();
  /** Connector id -> vehicles on it or cleared to enter it. */
  const claims = new Map<number, Vehicle[]>();
  /** Junction id -> vehicles inside its box (on gated lanes) this frame. */
  const boxes = new Map<number, Vehicle[]>();
  const byId = new Map<number, Vehicle>();
  const engineKeys = new Map<string, SoundId>();
  const point: LanePoint = { tx: 0, tz: 1, x: 0, z: 0 };
  const ahead: LanePoint = { tx: 0, tz: 1, x: 0, z: 0 };
  const matrix = new Matrix4();
  const quaternion = new Quaternion();
  const euler = new Euler(0, 0, 0, "YXZ");
  const position = new Vector3();
  const unit = new Vector3(1, 1, 1);
  const blobScale = new Vector3(1, 1, 1);
  const neighbour: Neighbour = { lat: 0, s: 0 };
  let grid: CircleGrid = buildCircleGrid([]);
  let nextId = 1;
  let bubbleKey = 1;
  let lastShout = Number.NEGATIVE_INFINITY;
  let engineTimer = 0;
  let localTimer = 0;
  let queueHonkAt = Number.NEGATIVE_INFINITY;
  let tick = 0;
  let now = 0;
  let warm = 0;
  let lastFocus = { playing: false, x: 0, z: 0 };

  const sim: TrafficSim = {
    bodies: [],
    bubbleVersion: 0,
    bubbles,
    crowd: crowd.peds,
    dispose: () => {
      for (const [key, id] of engineKeys) {
        setLoop(id, { volume: 0 }, key);
      }

      engineKeys.clear();
    },
    events,
    pedTarget: { cow: 2, dog: 6, walker: 38 },
    pedestrians: () => [],
    setObstacles: () => {
      // replaced below
    },
    signalState: signalLight,
    spawnToward: () => -1,
    stats: () => ({
      blocked: 0,
      bubbles: 0,
      meanSpeed: 0,
      moving: 0,
      parked: 0,
      pedestrians: 0,
      vehicles: 0,
    }),
    target: 100,
    update: () => {
      // replaced below
    },
    vehicles,
  };

  const log = (event: TrafficEvent) => {
    events.push(event);

    if (events.length > LOG_LIMIT) {
      events.splice(0, events.length - LOG_LIMIT);
    }
  };

  const logVehicle = (veh: Vehicle, type: TrafficEvent["type"]) =>
    log({ kind: veh.kind, t: now, type, vehicle: veh.id, x: veh.x, z: veh.z });

  const sound = (
    veh: Vehicle,
    type: TrafficEvent["type"],
    id: SoundId,
    volume = 1,
    line?: string
  ) => {
    const pos = { x: veh.x, y: veh.y + veh.height * 0.7, z: veh.z };
    playOneShot(id, { position: pos, rate: rand(0.95, 1.05), volume });
    log({
      kind: veh.kind,
      line,
      sound: id,
      t: now,
      type,
      vehicle: veh.id,
      x: veh.x,
      z: veh.z,
    });
  };

  /** Widest template of each kind (for room checks before choosing one). */
  const kindWidth = new Map<DriverKind, number>();

  // SAFETY: DRIVERS is a Record<DriverKind, …>, so its own keys are DriverKinds.
  for (const kind of Object.keys(DRIVERS) as DriverKind[]) {
    const widths = (set.byKind.get(kind) ?? []).map((t) => t.width);
    kindWidth.set(kind, Math.max(0, ...widths));
  }

  const widthOf = (kind: DriverKind) => kindWidth.get(kind) ?? 0;

  const templateFor = (kind: DriverKind): Template | null => {
    const options = (set.byKind.get(kind) ?? []).filter(
      (t) => (live.get(t) ?? 0) < t.capacity
    );

    return options.length > 0 ? pick(options) : null;
  };

  const clearAt = (lane: Lane, s: number, room: number) => {
    for (const other of buckets.get(lane.id) ?? []) {
      if (Math.abs(other.s - s) < room + other.length / 2) {
        return false;
      }
    }

    return true;
  };

  const bucketAdd = (veh: Vehicle, lane: Lane) => {
    const list = buckets.get(lane.id) ?? [];
    list.push(veh);
    buckets.set(lane.id, list);
  };

  const bucketRemove = (veh: Vehicle, lane: Lane) => {
    const list = buckets.get(lane.id);
    const index = list?.indexOf(veh) ?? -1;

    if (list && index >= 0) {
      list.splice(index, 1);
    }
  };

  // ---- lateral room ----
  interface Range {
    lo: number;
    hi: number;
  }

  const range: Range = { hi: 0, lo: 0 };

  /** Structural lateral limits of a lane for body edges (kerb +, median -). */
  const laneEdges = (lane: Lane, out: Range) => {
    const half = lane.width / 2;
    const left = lane.leftId >= 0 ? lanes[lane.leftId] : undefined;
    const right = lane.rightId >= 0 ? lanes[lane.rightId] : undefined;
    out.hi = left ? half + left.width * 0.6 : half + 0.25;
    out.lo = right ? -(half + right.width * 0.6) : -(half + 0.05);

    return out;
  };

  /** Where the vehicle's centre may be laterally over its length and the next few metres. */
  /** Narrows `out` by the parked vehicles on `lane` between samples i0..i1. */
  const narrowBy = (lane: Lane, i0: number, i1: number, out: Range) => {
    for (
      let i = Math.max(i0, 0);
      i <= Math.min(i1, lane.xs.length - 1);
      i += 1
    ) {
      if (lane.kerbLimit) {
        out.hi = Math.min(out.hi, lane.kerbLimit[i]);
      }

      if (lane.medianLimit) {
        out.lo = Math.max(out.lo, lane.medianLimit[i]);
      }
    }
  };

  const latRange = (veh: Vehicle, out: Range) => {
    const { lane, nextLane } = veh;
    laneEdges(lane, out);
    const reach = veh.length / 2 + 3 + veh.v * 1.2;
    const over = veh.s + reach - lane.length;

    // Line up for parked vehicles just past the end of this lane (a turn
    // into a side street) before getting there, not while stuck at them.
    if (over > 0 && nextLane && hasStatics(nextLane)) {
      narrowBy(nextLane, 0, Math.ceil(over / nextLane.step), out);
    }

    if (lane.kerbLimit || lane.medianLimit) {
      const i0 = Math.max(0, Math.floor((veh.s - veh.length / 2) / lane.step));

      const i1 = Math.min(
        lane.xs.length - 1,
        Math.ceil((veh.s + reach) / lane.step)
      );

      for (let i = i0; i <= i1; i += 1) {
        if (lane.kerbLimit) {
          out.hi = Math.min(out.hi, lane.kerbLimit[i]);
        }

        if (lane.medianLimit) {
          out.lo = Math.max(out.lo, lane.medianLimit[i]);
        }
      }
    }

    out.lo += veh.halfWidth + SIDE_MARGIN;
    out.hi -= veh.halfWidth + SIDE_MARGIN;

    return out;
  };

  // ---- neighbours (same lane and the lanes either side) ----
  /** Puts `other` into `veh`'s lane frame; false when it isn't in or beside `veh`'s lane. */
  const frameOf = (veh: Vehicle, other: Vehicle): boolean => {
    const { lane } = veh;

    if (other.lane === lane) {
      neighbour.lat = other.lat;
      neighbour.s = other.s;

      return true;
    }

    const half = (lane.width + other.lane.width) / 2;

    if (other.lane.id === lane.leftId) {
      neighbour.lat = other.lat + half;
    } else if (other.lane.id === lane.rightId) {
      neighbour.lat = other.lat - half;
    } else {
      return false;
    }

    neighbour.s = (other.s * lane.length) / other.lane.length;

    return true;
  };

  const forNeighbours = (veh: Vehicle, visit: (other: Vehicle) => void) => {
    const { lane } = veh;

    for (const id of [lane.id, lane.leftId, lane.rightId]) {
      if (id < 0) {
        continue;
      }

      for (const other of buckets.get(id) ?? []) {
        if (other !== veh) {
          visit(other);
        }
      }
    }
  };

  interface Leader {
    gap: number;
    speed: number;
    /** Gap to the nearest vehicle ahead in the same lane only. */
    laneGap: number;
    /** Who that is (-1 for none). */
    id: number;
  }

  const leader: Leader = { gap: INF, id: -1, laneGap: INF, speed: 0 };

  /** `other`'s lateral offset in `frame`'s coordinates, NaN unless in or beside it. */
  const latIn = (frame: Lane, other: Vehicle) => {
    if (other.lane === frame) {
      return other.lat;
    }

    const half = (frame.width + other.lane.width) / 2;

    if (other.lane.id === frame.leftId) {
      return other.lat + half;
    }

    return other.lane.id === frame.rightId ? other.lat - half : Number.NaN;
  };

  const findLeader = (veh: Vehicle): Leader => {
    leader.gap = INF;
    leader.speed = 0;
    leader.laneGap = INF;
    leader.id = -1;
    // Lateral span this vehicle is about to sweep.
    const sweep = veh.lat + veh.latVel * 0.4;
    const latLo = Math.min(veh.lat, sweep);
    const latHi = Math.max(veh.lat, sweep);
    forNeighbours(veh, (other) => {
      if (!frameOf(veh, other) || neighbour.s <= veh.s) {
        return;
      }

      const gap = neighbour.s - veh.s - (other.length + veh.length) / 2;

      if (other.lane === veh.lane && gap < leader.laneGap) {
        leader.laneGap = gap;
      }

      const reach = veh.halfWidth + other.halfWidth + SIDE_MARGIN;

      if (neighbour.lat < latLo - reach || neighbour.lat > latHi + reach) {
        return;
      }

      if (gap < leader.gap) {
        leader.gap = gap;
        leader.speed = other.v;
        leader.id = other.id;
      }
    });
    const remaining = veh.lane.length - veh.s;
    const next = veh.nextLane;

    if (leader.gap > remaining && next && remaining < LOOKAHEAD) {
      // The lane after this one, and the lanes beside it.
      for (const id of [next.id, next.leftId, next.rightId]) {
        for (const other of id < 0 ? [] : (buckets.get(id) ?? [])) {
          const lat = latIn(next, other);
          const reach = veh.halfWidth + other.halfWidth + SIDE_MARGIN;

          if (Number.isNaN(lat) || lat < latLo - reach || lat > latHi + reach) {
            continue;
          }

          const s =
            other.lane === next
              ? other.s
              : (other.s * next.length) / other.lane.length;

          const gap = remaining + s - (other.length + veh.length) / 2;

          if (gap < leader.gap) {
            leader.gap = gap;
            leader.speed = other.v;
            leader.id = other.id;
          }
        }
      }
    }

    return leader;
  };

  /** Would moving to `lat` bring the body into a vehicle alongside? */
  const sideBlocked = (veh: Vehicle, lat: number) => {
    let blocked = false;
    forNeighbours(veh, (other) => {
      if (blocked || !frameOf(veh, other)) {
        return;
      }

      const alongside =
        Math.abs(neighbour.s - veh.s) < (other.length + veh.length) / 2 + 0.4;

      if (!alongside) {
        return;
      }

      const reach = veh.halfWidth + other.halfWidth + SIDE_MARGIN;
      const after = Math.abs(lat - neighbour.lat);

      if (after < reach && after < Math.abs(veh.lat - neighbour.lat)) {
        blocked = true;
      }
    });

    return blocked;
  };

  /** Where `other` sits in `veh`'s body frame: ahead distance and side offset. */
  const bodyFrame = { along: 0, halfLength: 0, halfWidth: 0, side: 0 };

  const inFrameOf = (veh: Vehicle, other: Vehicle) => {
    const dirX = Math.sin(veh.yaw);
    const dirZ = Math.cos(veh.yaw);
    const dx = other.x - veh.x;
    const dz = other.z - veh.z;
    bodyFrame.along = dx * dirX + dz * dirZ;
    bodyFrame.side = -dx * dirZ + dz * dirX;
    const rel = other.yaw - veh.yaw;
    const c = Math.abs(Math.cos(rel));
    const sn = Math.abs(Math.sin(rel));
    bodyFrame.halfLength = (c * other.length) / 2 + sn * other.halfWidth;
    bodyFrame.halfWidth = (sn * other.length) / 2 + c * other.halfWidth;

    return bodyFrame;
  };

  /** Is `other` in `veh`'s swept path ahead? Returns |side| / band (< 1 = in path), or Infinity. */
  const pathShare = (veh: Vehicle, other: Vehicle) => {
    const f = inFrameOf(veh, other);
    const band = veh.halfWidth + f.halfWidth + CROSS_MARGIN;

    if (f.along <= 0 || Math.abs(f.side) >= band) {
      return INF;
    }

    return Math.abs(f.side) / band;
  };

  /**
   * Inside a junction box: free distance to a vehicle on a crossing or
   * merging path (not the same or a neighbouring lane, which findLeader
   * covers). When two vehicles each have the other in their path, the one
   * seeing the other more squarely in front yields; head-on both wait.
   */
  const crossGap = (veh: Vehicle) => {
    let best = INF;
    const { lane } = veh;

    for (const other of boxes.get(lane.junction) ?? []) {
      if (
        other === veh ||
        other.lane === lane ||
        other.lane.id === lane.leftId ||
        other.lane.id === lane.rightId
      ) {
        continue;
      }

      const mine = pathShare(veh, other);

      if (mine === INF) {
        continue;
      }

      const gap = bodyFrame.along - veh.length / 2 - bodyFrame.halfLength;

      if (gap >= best || gap > 12) {
        continue;
      }

      const theirs = pathShare(other, veh);
      const headOn = Math.abs(wrapAngle(other.yaw - veh.yaw)) > 2.6;

      const iGo =
        theirs !== INF &&
        !headOn &&
        (theirs < mine || (theirs === mine && veh.id < other.id));

      if (!iGo) {
        best = gap;
      }
    }

    return best;
  };

  // ---- spawning ----
  // ---- routing toward the player ----
  /**
   * On foot, drivers near the player turn toward the player's street more
   * often than chance, so the street the player stands in sees traffic
   * (it arrives from beyond the view instead of popping in).
   */
  const attract = { active: false, x: 0, z: 0 };
  /** Tightest lateral room parked vehicles leave on a lane (lanes with any). */
  const rooms = new Map<number, number>();

  const closestTo = (lane: Lane) => {
    let best = INF;

    for (let i = 0; i < lane.xs.length; i += ATTRACT_STRIDE) {
      best = Math.min(
        best,
        Math.abs(lane.xs[i] - attract.x) + Math.abs(lane.zs[i] - attract.z)
      );
    }

    return best;
  };

  const nextFor = (lane: Lane, bus: boolean, need: number): Lane | null => {
    const end = lane.xs.length - 1;

    const near =
      attract.active &&
      !bus &&
      lane.next.length > 1 &&
      Math.abs(lane.xs[end] - attract.x) + Math.abs(lane.zs[end] - attract.z) <
        ATTRACT_RANGE;

    if (!near || Math.random() > ATTRACT_CHANCE) {
      return chooseNext(lane, lanes, bus, rooms, need);
    }

    let best: Lane | null = null;
    let bestDistance = INF;

    for (const id of lane.next) {
      const option = lanes[id];

      if (
        option &&
        option.turn !== "uturn" &&
        !chokedFor(option, lanes, rooms, need)
      ) {
        const d = closestTo(exitOf(option, lanes));

        if (d < bestDistance) {
          bestDistance = d;
          best = option;
        }
      }
    }

    return best ?? chooseNext(lane, lanes, bus, rooms, need);
  };

  const addVehicle = (kind: DriverKind, lane: Lane, s: number) => {
    const template = templateFor(kind);

    if (!template) {
      return null;
    }

    const params = DRIVERS[kind];

    const latBase = isTwoWheeler(kind)
      ? rand(-lane.width / 2 + 0.6, lane.width / 2 - 0.5)
      : rand(-0.25, 0.25);

    const speedFactor = rand(params.speedLo, params.speedHi);

    const veh: Vehicle = {
      accel: 0,
      blocked: 0,
      changeCooldown: rand(2, 6),
      clear: 0,
      committed: false,
      doubleHonkAt: -1,
      drawYaw: 0,
      dwell: 0,
      // Near-full body width: only the mirror tips may brush.
      halfWidth: Math.max(
        template.width / 2 - (isTwoWheeler(kind) ? 0 : 0.03),
        0.3
      ),
      height: template.height,
      id: nextId,
      junctionWait: 0,
      kind,
      lane,
      lastShout: Number.NEGATIVE_INFINITY,
      lat: latBase,
      latBase,
      latTarget: latBase,
      latVel: 0,
      leaderId: -1,
      length: template.length,
      limit: "free",
      nextHonk: 0,
      nextLane: nextFor(lane, kind === "bus", needOf(template.width / 2)),
      params,
      patience: rand(params.patienceLo, params.patienceHi),
      pedGap: Number.POSITIVE_INFINITY,
      pedHonkAt: PED_HONK_AFTER,
      pedWait: 0,
      phase: rand(0, Math.PI * 2),
      pitch: 0,
      pitchVel: 0,
      playerDistance: Number.POSITIVE_INFINITY,
      playerGap: Number.POSITIVE_INFINITY,
      queueHonkAt: rand(QUEUE_HONK_AFTER, QUEUE_HONK_AFTER + 2),
      queueWait: 0,
      roll: 0,
      route: [],
      s,
      scanLane: null,
      scanS: 0,
      served: -1,
      shoutAt: -1,
      skidded: false,
      speedFactor,
      spin: rand(0, 50),
      staticGap: Number.POSITIVE_INFINITY,
      staticWait: 0,
      stuck: 0,
      swerveStall: 0,
      swerving: 0,
      template,
      v: lane.speed * speedFactor * rand(0.6, 0.9),
      wanted: 0,
      weaveTimer: rand(0, params.weaveEvery),
      x: 0,
      y: net.y,
      yaw: 0,
      z: 0,
    };

    // Start inside the room parked vehicles leave.
    latRange(veh, range);

    if (range.lo > range.hi) {
      return null;
    }

    veh.lat = clamp(veh.lat, range.lo, range.hi);
    nextId += 1;
    pointOn(lane, s, point);
    veh.x = point.x + point.tz * veh.lat;
    veh.z = point.z - point.tx * veh.lat;
    veh.yaw = Math.atan2(point.tx, point.tz);
    veh.drawYaw = veh.yaw;
    live.set(template, (live.get(template) ?? 0) + 1);
    vehicles.push(veh);
    byId.set(veh.id, veh);
    bucketAdd(veh, lane);

    return veh;
  };

  const removeVehicle = (index: number) => {
    const [veh] = vehicles.splice(index, 1);
    byId.delete(veh.id);
    live.set(veh.template, (live.get(veh.template) ?? 1) - 1);
    bucketRemove(veh, veh.lane);
    const key = `veh${veh.id}`;
    const id = engineKeys.get(key);

    if (id) {
      setLoop(id, { volume: 0 }, key);
      engineKeys.delete(key);
    }
  };

  const spawnAllowed = (x: number, z: number, focus: FocusInput) => {
    if (!focus.playing) {
      return true;
    }

    const d = Math.hypot(x - focus.x, z - focus.z);

    if (d > SPAWN_MAX * tuning.range) {
      return false;
    }

    // Keep most of the budget close by, where it can be seen.
    if (d > NEAR_SPAWN && Math.random() < FAR_SPAWN_SKIP) {
      return false;
    }

    if (warm > 0) {
      return d > 12;
    }

    return !inSight(x, z, focus, SPAWN_BEHIND_MIN);
  };

  /** A few more behind a main-road spawn: 100 Feet Road moves in packs. */
  const spawnPack = (lane: Lane, s: number, focus: FocusInput) => {
    let at = s;
    const extra = Math.floor(rand(0, 4.5));

    for (let n = 0; n < extra && vehicles.length < sim.target; n += 1) {
      at -= rand(6.5, 11);

      if (at < 4) {
        return;
      }

      pointOn(lane, at, point);

      if (!(spawnAllowed(point.x, point.z, focus) && clearAt(lane, at, 5))) {
        return;
      }

      addVehicle(spawnKind(lane), lane, at);
    }
  };

  const trySpawn = (focus: FocusInput) => {
    const { spawnable } = net;

    for (let attempt = 0; attempt < 60; attempt += 1) {
      const lane = pick(spawnable);

      // Busy roads get more traffic: 100 Feet Road is jammed, side streets trickle.
      if (Math.random() > roadWeight(lane)) {
        continue;
      }

      const s = rand(4, Math.max(lane.length - 8, 5));
      pointOn(lane, s, point);

      if (!spawnAllowed(point.x, point.z, focus) || !clearAt(lane, s, 9)) {
        continue;
      }

      const kind = spawnKind(lane);

      if ((rooms.get(lane.id) ?? INF) < needOf(widthOf(kind) / 2)) {
        continue;
      }

      const veh = addVehicle(kind, lane, s);

      if (!veh) {
        continue;
      }

      if (roadWeight(lane) >= 1) {
        spawnPack(lane, s, focus);
      }

      return true;
    }

    return false;
  };

  // ---- side streets around the player ----
  interface Slot {
    lane: Lane;
    s: number;
    x: number;
    z: number;
  }

  const minorSlots: Slot[] = [];

  for (const lane of net.spawnable) {
    if (roadWeight(lane) >= 1) {
      continue;
    }

    for (let s = 5; s < lane.length - 6; s += LOCAL_SAMPLE_STEP) {
      pointOn(lane, s, point);
      minorSlots.push({ lane, s, x: point.x, z: point.z });
    }
  }

  const nearSlots: Slot[] = [];

  /**
   * On foot, 100 Feet Road must not take the whole budget: keep a handful of
   * scooters, autos and cars moving on the cross roads within sight. Over
   * the target, the trim in despawnAndSpawn drops the farthest instead.
   */
  const spawnLocal = (focus: FocusInput, dt: number) => {
    localTimer -= dt;

    if (!focus.playing || localTimer > 0) {
      return;
    }

    localTimer = LOCAL_EVERY;
    let count = 0;

    for (const veh of vehicles) {
      if (
        isMinor(veh.lane) &&
        Math.abs(veh.x - focus.x) + Math.abs(veh.z - focus.z) < LOCAL_RANGE
      ) {
        count += 1;
      }
    }

    if (count >= LOCAL_MINOR_TARGET * tuning.density) {
      return;
    }

    nearSlots.length = 0;

    for (const slot of minorSlots) {
      const d = Math.hypot(slot.x - focus.x, slot.z - focus.z);

      if (d > LOCAL_SPAWN_MIN && d < LOCAL_SPAWN_MAX * tuning.range) {
        nearSlots.push(slot);
      }
    }

    for (let attempt = 0; attempt < 6 && nearSlots.length > 0; attempt += 1) {
      let slot = pick(nearSlots);

      // Favour the streets right around the player over ones 60 m off.
      for (let retry = 0; retry < 4; retry += 1) {
        const far = Math.hypot(slot.x - focus.x, slot.z - focus.z) > LOCAL_NEAR;

        if (!far || Math.random() > LOCAL_NEAR_CHANCE) {
          break;
        }

        slot = pick(nearSlots);
      }

      const hidden =
        warm > 0 || !inSight(slot.x, slot.z, focus, SPAWN_BEHIND_MIN);

      if (hidden && clearAt(slot.lane, slot.s, 9)) {
        const veh = addVehicle(weighted(MINOR_KIND_WEIGHTS), slot.lane, slot.s);

        if (veh) {
          return;
        }
      }
    }
  };

  // ---- obstacles on the path: player, pedestrians, parked vehicles ----
  /** Point on the vehicle's own path `d` m ahead of its centre; returns the lane and s used. */
  let pathLane: Lane | null = null;
  let pathS = 0;

  const pathPoint = (veh: Vehicle, d: number, out: LanePoint) => {
    const s = veh.s + d;

    if (s <= veh.lane.length || !veh.nextLane) {
      pathLane = veh.lane;
      pathS = s;

      return pointOn(veh.lane, s, out);
    }

    pathLane = veh.nextLane;
    pathS = s - veh.lane.length;

    return pointOn(veh.nextLane, pathS, out);
  };

  const nearPeds: Pedestrian[] = [];
  const scan = { half: 0, planned: 0, player: false, statics: false };

  const gatherPeds = (veh: Vehicle, reach: number) => {
    nearPeds.length = 0;

    for (const ped of crowd.peds) {
      const px = ped.x - veh.x;
      const pz = ped.z - veh.z;

      if (px * px + pz * pz < (reach + 3) * (reach + 3)) {
        nearPeds.push(ped);
      }
    }
  };

  const pedAt = (veh: Vehicle, px: number, pz: number, gap: number) => {
    for (const ped of nearPeds) {
      if (Math.hypot(ped.x - px, ped.z - pz) < veh.halfWidth + ped.radius) {
        veh.pedGap = gap - ped.radius;

        return;
      }
    }
  };

  /** Checks one point of the path `d` m ahead of the centre. */
  const probeAt = (veh: Vehicle, focus: FocusInput, d: number) => {
    pathPoint(veh, d, ahead);
    // Close in, the body is where it is; further out, where it is steering to.
    const lat = d < scan.half + 1.5 ? veh.lat : scan.planned;
    const px = ahead.x + ahead.tz * lat;
    const pz = ahead.z - ahead.tx * lat;
    const gap = d - scan.half;

    if (
      scan.player &&
      veh.playerGap === INF &&
      Math.hypot(focus.x - px, focus.z - pz) < veh.halfWidth + PLAYER_RADIUS
    ) {
      veh.playerGap = gap - PLAYER_RADIUS;
    }

    if (d >= 0 && veh.pedGap === INF) {
      pedAt(veh, px, pz, gap);
    }

    const lane = pathLane;

    if (
      scan.statics &&
      d >= scan.half &&
      veh.staticGap === INF &&
      lane &&
      !lane.connector &&
      staticHit(lane, pathS, lat, veh.halfWidth)
    ) {
      veh.staticGap = gap;
    }
  };

  /** Sets playerGap / pedGap / staticGap: free distance from the front bumper along the path. */
  const scanPath = (veh: Vehicle, focus: FocusInput) => {
    const far =
      !focus.playing ||
      Math.abs(focus.x - veh.x) + Math.abs(focus.z - veh.z) > SCAN_LOD_RANGE;

    if (far && veh.scanLane === veh.lane && (tick + veh.id) % 2 === 1) {
      // Every other frame out there: the gaps just shrink by what we drove.
      const moved = veh.s - veh.scanS;
      veh.playerGap -= moved;
      veh.pedGap -= moved;
      veh.staticGap -= moved;
      veh.scanS = veh.s;

      return;
    }

    veh.scanLane = veh.lane;
    veh.scanS = veh.s;
    veh.playerGap = INF;
    veh.pedGap = INF;
    veh.staticGap = INF;
    const reachAhead = Math.min(LOOKAHEAD, 6 + veh.v * 3.2 + veh.length);
    const dx = focus.x - veh.x;
    const dz = focus.z - veh.z;
    scan.player =
      focus.playing &&
      dx * dx + dz * dz < PLAYER_SCAN_RANGE * PLAYER_SCAN_RANGE;
    gatherPeds(veh, reachAhead);
    scan.statics = hasStatics(veh.lane) || hasStatics(veh.nextLane);

    if (!(scan.player || scan.statics || nearPeds.length > 0)) {
      return;
    }

    scan.half = veh.length / 2;
    scan.planned = veh.swerving > 0 ? veh.latTarget : veh.lat;

    for (let d = -scan.half + 0.3; d < reachAhead; d += SCAN_STEP) {
      probeAt(veh, focus, d);

      const done =
        veh.staticGap < INF &&
        veh.pedGap < INF &&
        (!scan.player || veh.playerGap < INF);

      if (done) {
        return;
      }
    }
  };

  // ---- lane changes and swerves ----
  /**
   * Room to move into `target` at arc length `s`: nobody in it close by, and
   * nobody from the lane beyond it hanging over into the space we'll use.
   */
  const laneFree = (
    veh: Vehicle,
    target: Lane,
    s: number,
    toLeft: boolean,
    assertive = false
  ) => {
    // Our body sweeps from where it is now to the new lane's centre line.
    const here = veh.lat + (toLeft ? -target.width : target.width);
    const latLo = Math.min(here, veh.latBase) - veh.halfWidth;
    const latHi = Math.max(here, veh.latBase) + veh.halfWidth;

    for (const id of [target.id, target.leftId, target.rightId]) {
      for (const other of id < 0 ? [] : (buckets.get(id) ?? [])) {
        const lat = latIn(target, other);

        if (other === veh || Number.isNaN(lat)) {
          continue;
        }

        const reach = other.halfWidth + SIDE_MARGIN;

        if (id !== target.id && (lat + reach < latLo || lat - reach > latHi)) {
          continue;
        }

        const os =
          other.lane === target
            ? other.s
            : (other.s * target.length) / other.lane.length;

        const behind = assertive
          ? 1.5 + (other.v * other.v) / (2 * ASSERTIVE_BRAKE)
          : 3 + other.v * 1.5;

        const inFront = assertive ? 2 : 5;

        const room =
          (other.length + veh.length) / 2 + (os > s ? inFront : behind);

        if (Math.abs(os - s) < room) {
          return false;
        }
      }
    }

    return true;
  };

  const changeLane = (veh: Vehicle, toLeft: boolean, assertive = false) => {
    const { lane } = veh;
    const targetId = toLeft ? lane.leftId : lane.rightId;
    const target = targetId >= 0 ? lanes[targetId] : undefined;
    // Not while still crossing over from the last change (the frames only reach one lane over).
    const midChange = Math.abs(veh.lat) > lane.width * 0.6;

    if (!target || midChange || lane.length - veh.s < LANE_END_MARGIN) {
      return false;
    }

    const s = (veh.s * target.length) / lane.length;

    if (!laneFree(veh, target, s, toLeft, assertive)) {
      return false;
    }

    bucketRemove(veh, lane);
    bucketAdd(veh, target);
    veh.lane = target;
    veh.s = s;
    // Same spot on the ground, now measured from the new lane's centre.
    veh.lat += toLeft ? -target.width : target.width;
    veh.nextLane = nextFor(target, veh.kind === "bus", needOf(veh.halfWidth));
    veh.committed = false;
    veh.route.length = 0;
    veh.changeCooldown = rand(4, 9);

    return true;
  };

  const shout = (veh: Vehicle) => {
    const { speaker } = veh.params;

    const line = pick(
      KANNADA_LINES.filter((l) => l.speaker === speaker || l.speaker === "any")
    );

    const id = shoutSoundId(line.id);
    sound(veh, "shout", id, 1, line.id);
    veh.lastShout = now;
    lastShout = now;

    for (let i = bubbles.length - 1; i >= 0; i -= 1) {
      if (bubbles[i].vehicle === veh.id) {
        bubbles.splice(i, 1);
      }
    }

    bubbles.push({
      english: line.english,
      kannada: line.kannada,
      key: bubbleKey,
      until: now + BUBBLE_SECONDS,
      vehicle: veh.id,
    });
    bubbleKey += 1;
    sim.bubbleVersion += 1;
  };

  const honk = (veh: Vehicle) => {
    sound(veh, "honk", `honk_${veh.params.sound}`);

    if (veh.params.doubleHonk) {
      veh.doubleHonkAt = now + DOUBLE_HONK_GAP;
    }
  };

  /** Squeeze past the player within the lane (plus part of a neighbour lane). */
  const trySwerve = (veh: Vehicle, focus: FocusInput) => {
    pointOn(veh.lane, veh.s, point);

    const side =
      (focus.x - point.x) * point.tz - (focus.z - point.z) * point.tx;

    const pass = veh.halfWidth + PLAYER_RADIUS + 0.55;
    // The room steering will actually allow (parked vehicles included), so
    // a swerve target is always reachable.
    latRange(veh, range);
    const { hi, lo } = range;
    // Player to our left (kerb side) -> pass on the right, and vice versa.
    const preferred = side > 0 ? side - pass : side + pass;
    const other = side > 0 ? side + pass : side - pass;

    for (const target of [preferred, other]) {
      if (target >= lo && target <= hi && !sideBlocked(veh, target)) {
        veh.latTarget = target;
        veh.swerving = 4;

        return true;
      }
    }

    // No room within the lane: change lane if the next one is clear.
    const assertive = veh.blocked > ASSERTIVE_AFTER;

    if (
      changeLane(veh, side < 0, assertive) ||
      changeLane(veh, side >= 0, assertive)
    ) {
      veh.latTarget = veh.latBase;
      veh.swerving = 3;

      return true;
    }

    // Someone alongside right now: aim for the gap anyway and nose out when
    // it opens (steering waits while blocked; a long stall gives up).
    for (const target of [preferred, other]) {
      if (target >= lo && target <= hi) {
        veh.latTarget = target;
        veh.swerving = 4;

        return true;
      }
    }

    return false;
  };

  const reactToPlayer = (veh: Vehicle, focus: FocusInput, dt: number) => {
    const blockedNow = veh.playerGap < PLAYER_BLOCK_GAP && veh.v < 4;

    if (!blockedNow) {
      // Only a clear path (player out of the way) ends the episode.
      veh.clear = veh.playerGap < LOOKAHEAD ? 0 : veh.clear + dt;

      if (veh.clear > CLEAR_RESET) {
        veh.blocked = 0;
        veh.shoutAt = -1;
        veh.skidded = false;
      }

      return;
    }

    veh.clear = 0;
    const before = veh.blocked;
    veh.blocked += dt;

    if (before < FIRST_HONK && veh.blocked >= FIRST_HONK) {
      honk(veh);
      veh.nextHonk = veh.blocked + rand(veh.params.honkLo, veh.params.honkHi);
      veh.shoutAt = rand(SHOUT_DELAY_LO, SHOUT_DELAY_HI);
      logVehicle(veh, "brake");
    } else if (veh.blocked >= veh.nextHonk && veh.nextHonk > 0) {
      honk(veh);
      veh.nextHonk = veh.blocked + rand(veh.params.honkLo, veh.params.honkHi);
    }

    if (
      veh.shoutAt > 0 &&
      veh.blocked >= veh.shoutAt &&
      now - veh.lastShout > SHOUT_COOLDOWN &&
      now - lastShout > GLOBAL_SHOUT_GAP
    ) {
      shout(veh);
      veh.shoutAt = -1;
    }

    if (veh.blocked > veh.patience && veh.swerving <= 0) {
      if (trySwerve(veh, focus)) {
        logVehicle(veh, "swerve");
        veh.patience =
          veh.blocked +
          rand(veh.params.patienceLo, veh.params.patienceHi) * 0.6;
      } else {
        veh.patience = veh.blocked + SWERVE_RETRY;
      }
    }
  };

  /**
   * Stuck in the queue behind someone who is stopped for the player (or is
   * itself queued for that): lean on the horn now and then, like Bengaluru.
   */
  const queueHonk = (veh: Vehicle, dt: number) => {
    const lead = veh.leaderId >= 0 ? byId.get(veh.leaderId) : undefined;

    const waiting =
      lead !== undefined &&
      veh.limit === "leader" &&
      veh.v < 0.5 &&
      lead.v < 0.5 &&
      (lead.blocked > 1 || lead.queueWait > 1) &&
      veh.playerDistance < QUEUE_HONK_RANGE;

    if (!waiting) {
      veh.queueWait = 0;
      veh.queueHonkAt = rand(QUEUE_HONK_AFTER, QUEUE_HONK_AFTER + 2);

      return;
    }

    veh.queueWait += dt;

    if (
      veh.queueWait >= veh.queueHonkAt &&
      now - queueHonkAt > GLOBAL_QUEUE_HONK_GAP
    ) {
      queueHonkAt = now;
      honk(veh);
      veh.queueHonkAt = veh.queueWait + rand(QUEUE_HONK_LO, QUEUE_HONK_HI);
    }
  };

  /** Pedestrians crossing and parked vehicles: wait, tap the horn, go round. */
  const reactToObstacles = (veh: Vehicle, dt: number) => {
    const pedBlocked = veh.pedGap < 5 && veh.v < 1;
    veh.pedWait = pedBlocked ? veh.pedWait + dt : 0;

    if (!pedBlocked) {
      veh.pedHonkAt = PED_HONK_AFTER;
    } else if (veh.pedWait >= veh.pedHonkAt) {
      honk(veh);
      veh.pedHonkAt += PED_HONK_EVERY;
    }

    const squeezing = veh.lane.gated && veh.staticWait > JUNCTION_SQUEEZE;
    const staticBlocked = squeezing || (veh.staticGap < 8 && veh.v < 1.5);
    veh.staticWait = staticBlocked ? veh.staticWait + dt : 0;

    if (veh.staticWait > STATIC_CHANGE_AFTER && veh.changeCooldown <= 0) {
      // Parked vehicles line the kerb: move out toward the median first.
      if (changeLane(veh, false) || changeLane(veh, true)) {
        veh.staticWait = 0;
      } else {
        veh.changeCooldown = 1;
      }
    }
  };

  // ---- junctions ----
  /** Room at the start of the lane a route leaves the junction box on. */
  const exitRoom = (veh: Vehicle, exit: Lane) => {
    for (const other of buckets.get(exit.id) ?? []) {
      const tail = other.s - other.length / 2;

      if (tail < exit.startClear + veh.length + EXIT_ROOM && other.v < 2) {
        return false;
      }
    }

    return true;
  };

  const conflictBusy = (veh: Vehicle, lane: Lane) => {
    for (const id of lane.conflicts) {
      for (const other of claims.get(id) ?? []) {
        if (other !== veh) {
          return true;
        }
      }
    }

    // Someone standing on a short median lane: the box is full.
    if (!lane.connector) {
      for (const other of buckets.get(lane.id) ?? []) {
        if (other !== veh && other.v < 1) {
          return true;
        }
      }
    }

    return false;
  };

  const claim = (veh: Vehicle, id: number) => {
    const list = claims.get(id) ?? [];
    list.push(veh);
    claims.set(id, list);
  };

  const plan: Lane[] = [];

  /** Lanes through the junction box from `next` up to the first ordinary lane. */
  const planRoute = (veh: Vehicle, next: Lane) => {
    plan.length = 0;
    let lane: Lane | null = next;

    while (lane && plan.length < 6) {
      plan.push(lane);

      if (!lane.gated) {
        break;
      }

      lane = chooseNext(
        lane,
        lanes,
        veh.kind === "bus",
        rooms,
        needOf(veh.halfWidth)
      );
    }

    return plan;
  };

  const routeClear = (veh: Vehicle, route: readonly Lane[]) => {
    for (const lane of route) {
      if (lane.gated && conflictBusy(veh, lane)) {
        return false;
      }
    }

    const exit = route.at(-1);

    return !exit || exit.gated || exitRoom(veh, exit);
  };

  /** Should the vehicle stop at the end of its lane (red light, cross traffic, full exit)? */
  const holdAtJunction = (
    veh: Vehicle,
    dt: number,
    time: number,
    firstInLane: boolean
  ) => {
    const { lane, params } = veh;
    const next = veh.nextLane;
    const remaining = lane.length - veh.s;

    if (
      veh.committed ||
      lane.connector ||
      !next?.gated ||
      remaining >= LOOKAHEAD
    ) {
      return false;
    }

    const junction = net.junctions[lane.junction];
    const stopping = (veh.v * veh.v) / (2 * params.brake);
    const room = remaining - lane.stopBack;

    if (junction?.signal && lane.group >= 0) {
      // Free left on red, like Bengaluru; amber runs if it can't stop comfortably.
      const light = signalLight(junction.id, lane.group, time);
      const freeLeft = next.turn === "left";

      if (light !== "green" && !freeLeft && room > stopping + 1) {
        return true;
      }
    }

    const commitAt = Math.max(
      COMMIT_MIN,
      stopping + veh.length / 2 + lane.stopBack + 3
    );

    if (remaining > commitAt || !firstInLane) {
      // Far off, or queued behind whoever is in front: only the first vehicle decides.
      return false;
    }

    const route = planRoute(veh, next);

    if (!routeClear(veh, route)) {
      const before = veh.junctionWait;
      veh.junctionWait += dt;

      // Blocked for a while (exit jammed, box full): try another way out.
      if (
        Math.floor(veh.junctionWait / REROUTE_EVERY) >
        Math.floor(before / REROUTE_EVERY)
      ) {
        veh.nextLane = nextFor(lane, veh.kind === "bus", needOf(veh.halfWidth));
      }

      return true;
    }

    veh.route = [...route];
    veh.nextLane = route[0] ?? next;
    veh.committed = true;

    for (const part of route) {
      if (part.gated) {
        claim(veh, part.id);
      }
    }

    veh.junctionWait = 0;

    return false;
  };

  /** Bus-stop constraint on the acceleration (kerb lane stops, dwell). */
  const busAccel = (veh: Vehicle, v0: number, dt: number) => {
    const { lane, params } = veh;

    if (veh.dwell > 0) {
      veh.dwell -= dt;

      if (veh.dwell <= 0) {
        veh.latTarget = veh.latBase;
      }

      return -params.brake * 2;
    }

    for (const [i, stop] of lane.stops.entries()) {
      const key = lane.id * 100 + i;
      const d = stop - veh.s;

      if (veh.served === key || d < -1 || d > STOP_APPROACH) {
        continue;
      }

      veh.latTarget = Math.min(lane.width / 2 - veh.halfWidth, 0.6);

      if (d < 1.5 && veh.v < 0.6) {
        veh.dwell = rand(STOP_DWELL_LO, STOP_DWELL_HI);
        veh.served = key;
        sound(veh, "stop", "bus_brake", 0.8);
      }

      return brakeFor(veh, v0, Math.max(d, 0.01), 0, 0.2);
    }

    return Number.POSITIVE_INFINITY;
  };

  const desiredSpeed = (veh: Vehicle) => {
    const remaining = veh.lane.length - veh.s;
    const v0 = veh.lane.speed * veh.speedFactor;

    if (!veh.nextLane || remaining >= 18) {
      return v0;
    }

    const k = remaining / 18;

    return v0 * k + veh.nextLane.speed * veh.speedFactor * (1 - k);
  };

  /** Player constraint: brake (hard if needed), never drive through them. */
  const playerAccel = (veh: Vehicle, v0: number, focus: FocusInput) => {
    veh.playerDistance = focus.playing
      ? Math.hypot(focus.x - veh.x, focus.z - veh.z)
      : Number.POSITIVE_INFINITY;

    if (veh.playerGap >= LOOKAHEAD) {
      return Number.POSITIVE_INFINITY;
    }

    const needed = (veh.v * veh.v) / (2 * Math.max(veh.playerGap - 1, 0.1));

    if (needed > veh.params.brake * 1.4 && !veh.skidded && veh.v > 5) {
      veh.skidded = true;
      sound(veh, "skid", "tyre_skid", 0.9);
    }

    return brakeFor(veh, v0, veh.playerGap, 0, PLAYER_MIN_GAP);
  };

  const integrate = (
    veh: Vehicle,
    wanted: number,
    hardGap: number,
    dt: number
  ) => {
    // Braking builds up fast but not instantly (nose dives rather than snaps).
    const limited =
      wanted < -PANIC_BRAKE
        ? Math.min(wanted, veh.accel)
        : clamp(
            wanted,
            veh.accel - JERK_BRAKE * dt,
            veh.accel + JERK_ACCEL * dt
          );

    veh.accel = clamp(limited, -EMERGENCY_BRAKE, 4);
    let v = Math.max(0, veh.v + veh.accel * dt);
    let ds = v * dt;

    // Hard limit: never overlap the player, a pedestrian or the vehicle in front.
    if (ds > hardGap) {
      ds = Math.max(0, hardGap);
      v = Math.min(v, ds / Math.max(dt, 1e-3));
    }

    if (v === 0 && veh.accel < 0) {
      veh.accel = 0;
    }

    veh.v = v;
    veh.s += ds;
    veh.spin += ds;
    veh.stuck = v < 0.1 && veh.blocked <= 0 ? veh.stuck + dt : 0;
  };

  /** Lowers the wanted acceleration to `accel` if that is stricter, noting why. */
  const constrain = (veh: Vehicle, accel: number, why: Limit) => {
    if (accel < veh.wanted) {
      veh.wanted = accel;
      veh.limit = why;
    }
  };

  const drive = (veh: Vehicle, dt: number, time: number, focus: FocusInput) => {
    const { params } = veh;
    const v0 = desiredSpeed(veh);
    veh.wanted = freeAccel(veh.v, v0, params);
    veh.limit = "free";
    const lead = findLeader(veh);
    const leadGap = lead.gap;

    if (leadGap < LOOKAHEAD) {
      constrain(
        veh,
        brakeFor(veh, v0, leadGap, lead.speed, params.minGap),
        "leader"
      );
    }

    veh.leaderId = lead.id;

    // Waited this long in the box for a crossing vehicle: nose through.
    const crossing =
      veh.lane.gated && veh.stuck < CROSS_GIVE_UP ? crossGap(veh) : INF;

    if (crossing < LOOKAHEAD) {
      constrain(veh, brakeFor(veh, v0, crossing, 0, 0.4), "junction");
    }

    const remaining = veh.lane.length - veh.s;
    const firstInLane = lead.laneGap > remaining - veh.length / 2;
    let stopLine = INF;

    if (holdAtJunction(veh, dt, time, firstInLane)) {
      stopLine = remaining - veh.length / 2 - veh.lane.stopBack;
      constrain(veh, brakeFor(veh, v0, stopLine, 0, 0.3), "junction");
    } else if (!veh.committed) {
      veh.junctionWait = 0;
    }

    if (veh.kind === "bus") {
      constrain(veh, busAccel(veh, v0, dt), "bus-stop");
    }

    scanPath(veh, focus);
    constrain(veh, playerAccel(veh, v0, focus), "player");

    if (veh.pedGap < LOOKAHEAD) {
      constrain(
        veh,
        brakeFor(veh, v0, veh.pedGap, 0, PED_MIN_GAP),
        "pedestrian"
      );
    }

    // Last resort: stranded by a parked car inside the junction box (it
    // blocks every crossing path) -> squeeze past rather than lock it up.
    if (veh.lane.gated && veh.staticWait > JUNCTION_SQUEEZE) {
      veh.staticGap = INF;
    }

    if (veh.staticGap < LOOKAHEAD) {
      constrain(
        veh,
        brakeFor(veh, v0, veh.staticGap, 0, STATIC_MIN_GAP),
        "parked"
      );
    }

    reactToPlayer(veh, focus, dt);
    reactToObstacles(veh, dt);
    queueHonk(veh, dt);

    if (veh.doubleHonkAt > 0 && now >= veh.doubleHonkAt) {
      veh.doubleHonkAt = -1;
      sound(veh, "honk", `honk_${params.sound}`, 0.9);
    }

    const hardGap = Math.min(
      veh.playerGap - 0.3,
      leadGap - 0.15,
      crossing - 0.1,
      veh.pedGap - 0.3,
      veh.staticGap - 0.1,
      // Never creep into a junction it hasn't been cleared for.
      veh.v < 3 ? stopLine + 0.6 : INF
    );

    integrate(veh, veh.wanted, hardGap, dt);
  };

  /** A periodic thought: overtake, filter, or (autos) wander across the lane. */
  const weave = (veh: Vehicle) => {
    const lead = findLeader(veh);
    const slowAhead = lead.gap < 22 && lead.speed < veh.v * 0.85 + 0.5;
    const twoWheeler = isTwoWheeler(veh.kind);

    if (slowAhead && veh.kind !== "bus" && veh.changeCooldown <= 0) {
      const left = Math.random() < 0.5;

      if (!(changeLane(veh, left) || changeLane(veh, !left)) && twoWheeler) {
        // Filter between the lanes (or along the kerb) past the queue.
        const edge = veh.lane.width / 2 - 0.1;
        veh.latTarget = veh.lane.rightId >= 0 ? -edge : edge - 0.3;
      }

      return;
    }

    if (veh.kind === "auto") {
      veh.latTarget = veh.latBase + rand(-0.7, 0.7);

      if (Math.random() < 0.25 && veh.changeCooldown <= 0) {
        changeLane(veh, Math.random() < 0.5);
      }
    } else if (twoWheeler && !slowAhead && veh.swerving <= 0) {
      veh.latTarget = veh.latBase;
    }
  };

  /** The player is still ahead of (or beside) the rear bumper, close by. */
  const stillToPass = (veh: Vehicle, focus: FocusInput) => {
    if (!focus.playing || veh.playerDistance > PASS_RANGE) {
      return false;
    }

    const forward =
      (focus.x - veh.x) * Math.sin(veh.yaw) +
      (focus.z - veh.z) * Math.cos(veh.yaw);

    return forward > -(veh.length / 2 + PASS_MARGIN);
  };

  /** Would sliding from `veh.lat` to `lat` push the body into the player? */
  const playerBeside = (veh: Vehicle, lat: number, focus: FocusInput) => {
    if (!focus.playing || veh.playerDistance > veh.length + 2) {
      return false;
    }

    pointOn(veh.lane, veh.s, point);
    const dx = focus.x - point.x;
    const dz = focus.z - point.z;
    const along = dx * point.tx + dz * point.tz;

    if (Math.abs(along) >= veh.length / 2 + PLAYER_RADIUS) {
      return false;
    }

    // Player's lateral offset in the lane frame (same sign as `lat`).
    const playerLat = dx * point.tz - dz * point.tx;
    const after = Math.abs(playerLat - lat);

    return (
      after < veh.halfWidth + PLAYER_RADIUS &&
      after < Math.abs(playerLat - veh.lat)
    );
  };

  /** Swerve bookkeeping: give up when stalled, hold the line while passing. */
  const updateSwerve = (veh: Vehicle, dt: number, focus: FocusInput) => {
    if (veh.swerving <= 0) {
      return;
    }

    veh.swerving -= dt;
    const pathClear = veh.playerGap >= PLAYER_BLOCK_GAP;

    const stalled =
      Math.abs(veh.latTarget - veh.lat) > 0.15 &&
      Math.abs(veh.latVel) < 0.05 &&
      veh.v < 0.5;

    veh.swerveStall = stalled ? veh.swerveStall + dt : 0;

    if (veh.swerveStall > SWERVE_STALL && !pathClear) {
      // Can't get round this way (someone alongside, no room): give up
      // and think again soon, maybe the other side or another lane.
      veh.swerving = 0;
      veh.swerveStall = 0;
      veh.patience = veh.blocked + 0.4;
      veh.latTarget = veh.lat;
    } else if (
      veh.swerving <= 0 &&
      ((pathClear && stillToPass(veh, focus)) ||
        (Math.abs(veh.latTarget - veh.lat) > 0.15 &&
          Math.abs(veh.latVel) > 0.05))
    ) {
      // Still sliding across, or passing the player: hold the swerve line.
      veh.swerving = 0.5;
    } else if (veh.swerving <= 0) {
      veh.latTarget = veh.latBase;
    }
  };

  const steerLateral = (veh: Vehicle, dt: number, focus: FocusInput) => {
    const { params } = veh;
    veh.weaveTimer -= dt;
    veh.changeCooldown -= dt;
    updateSwerve(veh, dt, focus);

    if (
      veh.weaveTimer <= 0 &&
      !veh.lane.connector &&
      veh.dwell <= 0 &&
      veh.swerving <= 0
    ) {
      veh.weaveTimer = params.weaveEvery * rand(0.6, 1.4);
      weave(veh);
    }

    // Keep clear of parked vehicles and the road edge (turns included:
    // they only steer round, never stop, so a junction can't lock up).
    let target = veh.latTarget;
    latRange(veh, range);

    if (range.lo <= range.hi) {
      target = clamp(target, range.lo, range.hi);
    }

    const speedScale = Math.max(Math.min(veh.v / 3, 1), LATERAL_CREEP);
    const creep = veh.swerving > 0 ? 0.6 : 0;
    const wanted = (target - veh.lat) * 1.3;
    const maxLat = params.latSpeed * Math.max(speedScale, creep);

    // Steering eases in and out: lateral speed can't jump in one frame.
    const latVel = clamp(
      clamp(wanted, -maxLat, maxLat),
      veh.latVel - LAT_ACCEL * dt,
      veh.latVel + LAT_ACCEL * dt
    );

    const next = veh.lat + latVel * dt;

    if (
      Math.abs(latVel) > 1e-3 &&
      (sideBlocked(veh, next) || playerBeside(veh, next, focus))
    ) {
      veh.latVel = 0;

      return;
    }

    veh.latVel = latVel;
    veh.lat = next;
  };

  const advanceLane = (veh: Vehicle) => {
    while (veh.s > veh.lane.length) {
      const next = veh.nextLane;

      if (!next) {
        return false;
      }

      veh.s -= veh.lane.length;
      bucketRemove(veh, veh.lane);
      veh.lane = next;
      bucketAdd(veh, next);

      if (veh.route[0] === next) {
        veh.route.shift();
      }

      veh.nextLane =
        veh.route[0] ??
        nextFor(next, veh.kind === "bus", needOf(veh.halfWidth));

      if (!next.gated) {
        veh.committed = false;
        veh.route.length = 0;
      }

      if (!next.connector) {
        // Re-centre gently after a turn; two-wheelers keep their own line.
        veh.latTarget = veh.swerving > 0 ? veh.latTarget : veh.latBase;
        const half = next.width / 2;
        veh.lat = clamp(veh.lat, -half, half);
      }
    }

    return true;
  };

  const pose = (veh: Vehicle, dt: number) => {
    pointOn(veh.lane, veh.s, point);
    const yaw = Math.atan2(point.tx, point.tz);
    pathPoint(veh, 1.5, ahead);
    const yawAhead = Math.atan2(ahead.tx, ahead.tz);
    const curvature = wrapAngle(yawAhead - yaw) / 1.5;
    veh.x = point.x + point.tz * veh.lat;
    veh.z = point.z - point.tx * veh.lat;
    veh.y = net.y;
    const targetYaw = yaw + Math.atan2(veh.latVel, Math.max(veh.v, 2));
    const turn = wrapAngle(targetYaw - veh.drawYaw);
    const maxTurn = MAX_YAW_RATE * dt;
    veh.drawYaw = wrapAngle(veh.drawYaw + clamp(turn, -maxTurn, maxTurn));
    veh.yaw = veh.drawYaw;
    const lateralAccel = veh.v * veh.v * curvature;

    const sway =
      Math.sin(now * 1.9 + veh.phase) *
      SWAY_AMPLITUDE[veh.kind] *
      Math.min(veh.v / 5, 1);

    const targetRoll = isTwoWheeler(veh.kind)
      ? -clamp(Math.atan(lateralAccel / GRAVITY), -MAX_LEAN, MAX_LEAN) + sway
      : (lateralAccel / GRAVITY) * 0.05 + sway;

    const k = Math.min(dt * 4, 1);
    veh.roll += (targetRoll - veh.roll) * k;

    // Suspension: the nose dips under braking and rocks back when stopped.
    const targetPitch = clamp(
      -veh.accel * veh.params.dive,
      -MAX_DIVE * 0.5,
      MAX_DIVE
    );

    veh.pitchVel +=
      ((targetPitch - veh.pitch) * PITCH_STIFFNESS -
        veh.pitchVel * PITCH_DAMPING) *
      dt;
    veh.pitch += veh.pitchVel * dt;
  };

  const writeInstance = (
    template: Template,
    at: { x: number; y: number; z: number; yaw: number },
    pitch: number,
    roll: number,
    spin: number,
    gait: number
  ) => {
    const slot = template.count;

    if (slot >= template.capacity) {
      return;
    }

    template.count += 1;
    euler.set(pitch, at.yaw, roll, "YXZ");
    quaternion.setFromEuler(euler);
    position.set(at.x, at.y, at.z);
    matrix.compose(position, quaternion, unit);
    matrix.toArray(template.matrices.array, slot * 16);
    const { blobs } = set;

    if (blobs.count < blobs.capacity) {
      euler.set(0, at.yaw, 0, "YXZ");
      quaternion.setFromEuler(euler);
      position.set(at.x, at.y + BLOB_LIFT, at.z);
      blobScale.set(
        template.width * 1.15 + 0.2,
        1,
        template.length * 1.05 + 0.3
      );
      matrix.compose(position, quaternion, blobScale);
      matrix.toArray(blobs.mesh.instanceMatrix.array, blobs.count * 16);
      blobs.count += 1;
    }

    template.anim.array[slot * 2] = spin % 1000;
    template.anim.array[slot * 2 + 1] = gait;
  };

  // ---- audio: engine loops on the nearest few ----
  const updateEngines = (focus: FocusInput) => {
    const wanted = new Set<string>();

    if (focus.playing) {
      const near: { d: number; veh: Vehicle }[] = [];

      for (const veh of vehicles) {
        const d = Math.hypot(
          veh.x - focus.listener.x,
          veh.z - focus.listener.z
        );

        if (d < ENGINE_RANGE) {
          near.push({ d, veh });
        }
      }

      near.sort((a, b) => a.d - b.d);

      for (const { d, veh } of near.slice(0, ENGINE_VOICES)) {
        const id: SoundId = `engine_${veh.params.sound}`;
        const key = `veh${veh.id}`;
        wanted.add(key);
        engineKeys.set(key, id);
        setLoop(
          id,
          {
            position: { x: veh.x, y: veh.y + 0.6, z: veh.z },
            rate: 0.8 + Math.min(veh.v / 12, 1) * 0.6,
            volume: (1 - d / ENGINE_RANGE) * 0.6,
          },
          key
        );
      }
    }

    for (const [key, id] of engineKeys) {
      if (!wanted.has(key)) {
        setLoop(id, { volume: 0 }, key);
        engineKeys.delete(key);
      }
    }
  };

  const rebuildClaims = () => {
    for (const list of claims.values()) {
      list.length = 0;
    }

    for (const list of boxes.values()) {
      list.length = 0;
    }

    for (const veh of vehicles) {
      const { lane } = veh;

      if (lane.gated) {
        claim(veh, lane.id);
        const box = boxes.get(lane.junction) ?? [];
        box.push(veh);
        boxes.set(lane.junction, box);
      } else if (veh.s - veh.length / 2 < lane.startClear) {
        // Still in the junction box at the start of the exit lane.
        for (const id of lane.startConflicts) {
          claim(veh, id);
        }
      }

      if (veh.committed) {
        for (const part of veh.route) {
          if (part.gated) {
            claim(veh, part.id);
          }
        }
      }
    }
  };

  const despawnAndSpawn = (focus: FocusInput) => {
    for (let i = vehicles.length - 1; i >= 0; i -= 1) {
      const veh = vehicles[i];
      const ok = advanceLane(veh);
      const distance = Math.hypot(veh.x - focus.x, veh.z - focus.z);
      const hidden = !focus.playing || !inSight(veh.x, veh.z, focus, 20);
      const far = focus.playing && distance > DESPAWN_RANGE * tuning.range;

      const stuckAway =
        (veh.stuck > STUCK_SECONDS || veh.junctionWait > JUNCTION_GIVE_UP) &&
        distance > 40 &&
        hidden;

      if (!ok || far || stuckAway) {
        removeVehicle(i);
      }
    }

    // Over target (e.g. back on the map, or a test hook): drop the farthest few.
    for (let n = 0; n < 8 && vehicles.length > sim.target; n += 1) {
      let farthest = 0;
      let best = -1;

      for (const [i, veh] of vehicles.entries()) {
        const d = Math.hypot(veh.x - focus.x, veh.z - focus.z);

        if (d > best) {
          best = d;
          farthest = i;
        }
      }

      removeVehicle(farthest);
    }

    let perFrame = focus.playing ? 4 : 10;

    if (warm > 0) {
      perFrame = WARM_SPAWNS;
    }

    for (let n = 0; n < perFrame && vehicles.length < sim.target; n += 1) {
      if (!trySpawn(focus)) {
        break;
      }
    }
  };

  const expireBubbles = () => {
    const before = bubbles.length;

    for (let i = bubbles.length - 1; i >= 0; i -= 1) {
      const bubble = bubbles[i];

      if (
        bubble.until < now ||
        !vehicles.some((v) => v.id === bubble.vehicle)
      ) {
        bubbles.splice(i, 1);
      }
    }

    if (bubbles.length !== before) {
      sim.bubbleVersion += 1;
    }
  };

  const bodyPool: TrafficBody[] = [];

  const addBody = (
    at: { x: number; z: number; yaw: number },
    halfLength: number,
    halfWidth: number
  ) => {
    const index = sim.bodies.length;

    const body = bodyPool[index] ?? {
      dirX: 0,
      dirZ: 1,
      halfLength: 0,
      halfWidth: 0,
      x: 0,
      z: 0,
    };

    bodyPool[index] = body;
    body.x = at.x;
    body.z = at.z;
    body.dirX = Math.sin(at.yaw);
    body.dirZ = Math.cos(at.yaw);
    body.halfLength = halfLength;
    body.halfWidth = halfWidth;
    sim.bodies.push(body);
  };

  const writeInstances = (dt: number, focus: FocusInput) => {
    for (const template of set.templates) {
      template.count = 0;
    }

    set.blobs.count = 0;
    sim.bodies.length = 0;

    for (const veh of vehicles) {
      pose(veh, dt);

      const drawRange =
        (isTwoWheeler(veh.kind) ? SMALL_DRAW_RANGE : DRAW_RANGE) * tuning.range;

      if (visible(veh.x, veh.z, focus, drawRange)) {
        writeInstance(veh.template, veh, veh.pitch, veh.roll, veh.spin, 0);
      }

      if (nearPlayer(veh.x, veh.z, focus, BODY_RANGE)) {
        addBody(veh, veh.length / 2, veh.template.width / 2);
      }
    }

    for (const ped of crowd.peds) {
      if (
        visible(ped.x, ped.z, focus, SMALL_DRAW_RANGE * tuning.range) &&
        !atCamera(ped.x, ped.z, focus)
      ) {
        writeInstance(ped.template, ped, 0, 0, 0, ped.gait);
      }

      if (ped.kind === "cow" && nearPlayer(ped.x, ped.z, focus, BODY_RANGE)) {
        addBody(ped, ped.template.length / 2, ped.template.width / 2);
      }
    }
  };

  const pedPlace = (focus: FocusInput) => (x: number, z: number) => {
    const d = Math.hypot(x - focus.x, z - focus.z);

    if (d < PED_SPAWN_MIN || d > PED_SPAWN_MAX * tuning.range) {
      return false;
    }

    return warm > 0 || !inSight(x, z, focus, PED_SPAWN_MIN);
  };

  const stepCrowd = (dt: number, focus: FocusInput) => {
    const place = pedPlace(focus);
    crowd.sync(
      focus.playing ? sim.pedTarget : { cow: 0, dog: 0, walker: 0 },
      place
    );
    crowd.step(dt, focus, vehicles, grid, (ped) => {
      const far =
        focus.playing &&
        Math.hypot(ped.x - focus.x, ped.z - focus.z) > PED_RANGE * tuning.range;

      // Wandered off: reappear somewhere out of sight (never pops in view).
      return far && !inSight(ped.x, ped.z, focus, 20)
        ? crowd.placeOn(ped, place)
        : false;
    });
  };

  const trackFocus = (focus: FocusInput, dt: number) => {
    const jumped =
      focus.playing !== lastFocus.playing ||
      Math.hypot(focus.x - lastFocus.x, focus.z - lastFocus.z) > TELEPORT_JUMP;

    // Entering the game or a teleport: fill the new neighbourhood at once.
    warm = jumped ? WARM_SECONDS : Math.max(warm - dt, 0);
    lastFocus = { playing: focus.playing, x: focus.x, z: focus.z };
  };

  sim.update = (rawDt, time, focus) => {
    const dt = Math.min(rawDt, 0.05);
    now = time;
    tick += 1;
    trackFocus(focus, dt);
    attract.active = focus.playing;
    attract.x = focus.x;
    attract.z = focus.z;
    rebuildClaims();

    for (const veh of vehicles) {
      drive(veh, dt, time, focus);
      steerLateral(veh, dt, focus);
    }

    despawnAndSpawn(focus);
    spawnLocal(focus, dt);
    stepCrowd(dt, focus);
    expireBubbles();
    writeInstances(dt, focus);
    engineTimer -= dt;

    if (engineTimer <= 0) {
      engineTimer = ENGINE_EVERY;
      updateEngines(focus);
    }
  };

  /** Narrowest lateral room (m) parked vehicles leave along `lane`. */
  const laneRoom = (lane: Lane) => {
    laneEdges(lane, range);
    const { hi, lo } = range;
    let room = hi - lo;

    for (let i = 0; i < lane.xs.length; i += 1) {
      const kerb = lane.kerbLimit ? Math.min(hi, lane.kerbLimit[i]) : hi;
      const median = lane.medianLimit ? Math.max(lo, lane.medianLimit[i]) : lo;
      room = Math.min(room, kerb - median);
    }

    return room;
  };

  sim.setObstacles = (circles) => {
    grid = buildCircleGrid(circles);
    applyObstacles(net, grid);
    // Turning into a lane parked cars choke would strand a vehicle (often
    // inside the junction box, locking it up): route the too-wide elsewhere.
    rooms.clear();

    for (const lane of lanes) {
      if (lane && !lane.connector && hasStatics(lane)) {
        rooms.set(lane.id, laneRoom(lane));
      }
    }
  };

  sim.spawnToward = (x, z, distance, kind = "auto") => {
    let best: { lane: Lane; s: number; d: number } | null = null;

    for (const lane of net.spawnable) {
      for (let i = 0; i < lane.xs.length; i += 2) {
        const d = Math.hypot(lane.xs[i] - x, lane.zs[i] - z);

        if (d < lane.width / 2 + 1.5 && (!best || d < best.d)) {
          best = { d, lane, s: i * lane.step };
        }
      }
    }

    if (!best) {
      return -1;
    }

    const s = Math.max(best.s - distance, 0);
    // Clear the whole corridor from behind the spawn to past the player, so
    // the new vehicle is the front of any queue and meets the player itself.
    const from = s - 12;
    const to = best.s + 8;

    for (let i = vehicles.length - 1; i >= 0; i -= 1) {
      const veh = vehicles[i];
      const sameLane = veh.lane === best.lane;

      const beside =
        veh.lane.id === best.lane.leftId || veh.lane.id === best.lane.rightId;

      if ((sameLane || beside) && veh.s > from && veh.s < to) {
        removeVehicle(i);
      }
    }

    const veh = addVehicle(kind, best.lane, s);

    if (!veh) {
      return -1;
    }

    veh.lat = 0;
    veh.latBase = 0;
    veh.latTarget = 0;
    veh.v = best.lane.speed * 0.9;
    // Hold the line up to the player (no weaving out of the test corridor).
    veh.weaveTimer = distance / Math.max(veh.v, 1) + SPAWN_HOLD_LINE;

    return veh.id;
  };

  sim.pedestrians = () =>
    crowd.peds.map(({ activity, kind, x, yaw, z }) => ({
      activity,
      kind,
      x,
      yaw,
      z,
    }));

  sim.stats = () => {
    let blocked = 0;
    let moving = 0;
    let speed = 0;

    for (const veh of vehicles) {
      blocked += veh.blocked > 0 ? 1 : 0;
      moving += veh.v > 0.5 ? 1 : 0;
      speed += veh.v;
    }

    return {
      blocked,
      bubbles: bubbles.length,
      meanSpeed: vehicles.length > 0 ? speed / vehicles.length : 0,
      moving,
      parked: grid.count,
      pedestrians: crowd.peds.length,
      vehicles: vehicles.length,
    };
  };

  return sim;
};
