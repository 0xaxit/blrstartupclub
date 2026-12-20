// Main-thread side of the traffic worker. Posts one `step` per tick (at most
// one in flight), keeps the last two agent snapshots the worker sends back
// and, every rendered frame, interpolates between them to write the instance
// matrices, the solid bodies the player collides with, the crowd the player
// pushes through and the vehicle poses speech bubbles follow. Sounds the
// tick triggered are replayed here, where the audio engine lives.

import type { TypedArray } from "three";

import { playOneShot, setLoop } from "../audio-bus";
import type { SoundId } from "../audio-bus";
import type { TrafficBody } from "../game-store";
import type { Circle } from "./network";
import type { Bubble, TrafficStats } from "./sim";
import type { TemplateInfo } from "./template-info";
import type { TemplateSet } from "./templates";
import { AGENT, AGENT_STRIDE } from "./traffic-protocol";
import type {
  FrameMessage,
  FromWorker,
  LaneSummary,
  Query,
  QueryResults,
  StepFocus,
  StepSettings,
  ToWorker,
} from "./traffic-protocol";

/** Blob shadows float this far above the road to avoid z-fighting. */
const BLOB_LIFT = 0.025;

/** Moved further than this between two ticks: a respawn, so no tween, metres. */
const SNAP_DISTANCE = 8;

/** Wheel roll distance wraps at this (sim.ts writes spin modulo 1000). */
const SPIN_WRAP = 1000;

/** Smoothing of the reported worker time per tick. */
const WORK_SMOOTHING = 0.1;

/**
 * Snapshots kept for interpolation. With uneven frame times (or a refresh
 * rate that is not a multiple of the tick rate) the drawn time does not
 * always fall between the newest two, so a few more are kept and the pair
 * around it is used.
 */
const HISTORY = 4;

/**
 * The drawn time trails the main clock by `delay`: how far past the newest
 * snapshot it may run before the next one lands (tick spacing plus reply
 * lag). The delay rises quickly when replies come later and creeps back
 * down slowly, so it covers the slow ticks without hopping every frame.
 */
const DELAY_RISE = 0.3;
const DELAY_FALL = 0.02;

interface Snapshot {
  buffer: ArrayBuffer;
  data: Float32Array;
  count: number;
  /** Main-thread clock (seconds) the state is for. */
  time: number;
  /** Agent id -> record offset (built when first used as the older one). */
  index: Map<number, number>;
  indexed: boolean;
}

/** An interpolated vehicle (speech bubbles, nearest-vehicle distance). */
export interface VehicleView {
  id: number;
  x: number;
  y: number;
  z: number;
  height: number;
}

interface CrowdView {
  x: number;
  z: number;
  radius: number;
}

export interface TrafficClient {
  /** Resolves once the worker has parsed lanes.json (null: no lanes). */
  lanes: Promise<LaneSummary | null>;
  /** Creates the simulation for these templates (once the GLB is in). */
  start: (templates: TemplateInfo[]) => void;
  /** True while a step is being simulated (do not post another). */
  busy: () => boolean;
  step: (
    dt: number,
    time: number,
    focus: StepFocus,
    settings: StepSettings
  ) => void;
  /**
   * Interpolates to `time` (main clock, seconds) and writes instances into
   * `set` plus the bodies / crowd / vehicle views below. Returns the render
   * time actually shown (time minus the interpolation delay).
   */
  render: (set: TemplateSet, time: number) => number;
  setObstacles: (circles: Circle[]) => void;
  disableSignals: (junctions: number[]) => void;
  query: <Q extends Query>(query: Q) => Promise<QueryResults[Q["what"]]>;
  /** Solid bodies near the player (stable array, pooled items). */
  bodies: TrafficBody[];
  /** Walkers, dogs and the cow (stable array, pooled items). */
  crowd: CrowdView[];
  /** All live vehicles (stable array, pooled items). */
  vehicles: VehicleView[];
  bubbles: Bubble[];
  bubbleVersion: number;
  stats: TrafficStats;
  /** Smoothed worker time per tick, milliseconds. */
  workMs: number;
  dispose: () => void;
}

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

const lerpAngle = (a: number, b: number, t: number) => {
  let d = b - a;

  while (d > Math.PI) {
    d -= Math.PI * 2;
  }

  while (d < -Math.PI) {
    d += Math.PI * 2;
  }

  return a + d * t;
};

const lerpSpin = (a: number, b: number, t: number) => {
  const wrapped = b < a - SPIN_WRAP / 2 ? b + SPIN_WRAP : b;

  return lerp(a, wrapped, t) % SPIN_WRAP;
};

/**
 * Column-major rotation (Euler YXZ: yaw about y, then pitch x, roll z) plus
 * translation, unit scale, as Matrix4.compose writes it.
 */
const writePose = (
  out: TypedArray,
  o: number,
  x: number,
  y: number,
  z: number,
  yaw: number,
  pitch: number,
  roll: number
) => {
  const a = Math.cos(pitch);
  const b = Math.sin(pitch);
  const c = Math.cos(yaw);
  const d = Math.sin(yaw);
  const e = Math.cos(roll);
  const f = Math.sin(roll);
  const ce = c * e;
  const cf = c * f;
  const de = d * e;
  const df = d * f;
  out[o] = ce + df * b;
  out[o + 1] = a * f;
  out[o + 2] = cf * b - de;
  out[o + 3] = 0;
  out[o + 4] = de * b - cf;
  out[o + 5] = a * e;
  out[o + 6] = df + ce * b;
  out[o + 7] = 0;
  out[o + 8] = a * d;
  out[o + 9] = -b;
  out[o + 10] = a * c;
  out[o + 11] = 0;
  out[o + 12] = x;
  out[o + 13] = y;
  out[o + 14] = z;
  out[o + 15] = 1;
};

/** Yaw-only rotation scaled (sx, 1, sz) in x/z, plus translation. */
const writeBlob = (
  out: TypedArray,
  o: number,
  x: number,
  y: number,
  z: number,
  yaw: number,
  sx: number,
  sz: number
) => {
  const c = Math.cos(yaw);
  const d = Math.sin(yaw);
  out[o] = c * sx;
  out[o + 1] = 0;
  out[o + 2] = -d * sx;
  out[o + 3] = 0;
  out[o + 4] = 0;
  out[o + 5] = 1;
  out[o + 6] = 0;
  out[o + 7] = 0;
  out[o + 8] = d * sz;
  out[o + 9] = 0;
  out[o + 10] = c * sz;
  out[o + 11] = 0;
  out[o + 12] = x;
  out[o + 13] = y;
  out[o + 14] = z;
  out[o + 15] = 1;
};

/** Builds `snapshot.index` once (it is the older of an interpolated pair). */
const indexOf = (snapshot: Snapshot) => {
  if (!snapshot.indexed) {
    snapshot.index.clear();

    for (let i = 0; i < snapshot.count; i += 1) {
      const o = i * AGENT_STRIDE;
      snapshot.index.set(snapshot.data[o + AGENT.id], o);
    }

    snapshot.indexed = true;
  }

  return snapshot.index;
};

const noop = () => null;

const templateOf = (set: TemplateSet, index: number) => set.templates[index];

/** Item `list.length` of `pool` (made once), appended to `list`. */
const pooled = <T>(pool: T[], list: T[], make: () => T): T => {
  const item = pool[list.length] ?? make();
  pool[list.length] = item;
  list.push(item);

  return item;
};

export const createTrafficClient = (): TrafficClient => {
  const worker = new Worker(new URL("traffic.worker.ts", import.meta.url), {
    name: "traffic",
    type: "module",
  });

  let resolveLanes: (summary: LaneSummary | null) => void = noop;

  // oxlint-disable-next-line promise/avoid-new
  const lanes = new Promise<LaneSummary | null>((resolve) => {
    resolveLanes = resolve;
  });

  /** Oldest first; the newest is the last. */
  const history: Snapshot[] = [];
  /** Index maps of dropped snapshots, reused for new ones. */
  const maps: Map<number, number>[] = [];
  /** Arrived since the last render (applied on the render thread's clock). */
  let incoming: FrameMessage | null = null;
  let inFlight = false;
  let started = false;
  const spare: ArrayBuffer[] = [];
  /** Seconds the drawn traffic trails the main clock. */
  let delay = 0;
  /** Simulation time drawn last frame (never goes backward). */
  let shown = 0;
  let nextQuery = 1;

  const pending = new Map<
    number,
    (result: QueryResults[Query["what"]]) => void
  >();

  /** Engine loops left playing (silenced on dispose). */
  const loops = new Map<string, SoundId>();
  const vehiclePool: VehicleView[] = [];
  const crowdPool: CrowdView[] = [];
  const bodyPool: TrafficBody[] = [];

  const send = (message: ToWorker, transfer: Transferable[] = []) =>
    worker.postMessage(message, transfer);

  const client: TrafficClient = {
    bodies: [],
    bubbleVersion: 0,
    bubbles: [],
    busy: () => inFlight || !started,
    crowd: [],
    disableSignals: (junctions) => send({ junctions, type: "signals-off" }),
    dispose: () => {
      worker.terminate();

      for (const [key, id] of loops) {
        setLoop(id, { volume: 0 }, key);
      }

      loops.clear();
      resolveLanes(null);
    },
    lanes,
    query: (query) => {
      const id = nextQuery;
      nextQuery += 1;
      send({ id, query, type: "query" });

      // oxlint-disable-next-line promise/avoid-new
      return new Promise((resolve) => {
        // SAFETY: the worker answers query `id` with QueryResults[what].
        pending.set(
          id,
          resolve as (result: QueryResults[Query["what"]]) => void
        );
      });
    },
    render: () => 0,
    setObstacles: (circles) => send({ circles, type: "obstacles" }),
    start: (templates) => {
      send({ templates, type: "start" });
      started = true;
      inFlight = false;
      history.length = 0;
      incoming = null;
      spare.length = 0;
      delay = 0;
      shown = 0;
    },
    stats: {
      blocked: 0,
      bubbles: 0,
      meanSpeed: 0,
      moving: 0,
      parked: 0,
      pedestrians: 0,
      vehicles: 0,
    },
    step: (dt, time, focus, settings) => {
      inFlight = true;
      const buffers = spare.splice(0);
      send(
        { dt, focus, settings, spare: buffers, time, type: "step" },
        buffers
      );
    },
    vehicles: [],
    workMs: 0,
  };

  const replaySounds = (message: FrameMessage) => {
    for (const call of message.sounds) {
      if (call.kind === "shot") {
        playOneShot(call.id, call.options);
        continue;
      }

      const key = call.key ?? call.id;

      if (call.options.volume > 0) {
        loops.set(key, call.id);
      } else {
        loops.delete(key);
      }

      setLoop(call.id, call.options, call.key);
    }
  };

  worker.addEventListener("message", (event: MessageEvent<FromWorker>) => {
    const message = event.data;

    if (message.type === "lanes") {
      resolveLanes(message.summary);

      return;
    }

    if (message.type === "reply") {
      pending.get(message.id)?.(message.result);
      pending.delete(message.id);

      return;
    }

    inFlight = false;
    replaySounds(message);
    client.stats = message.stats;
    client.workMs += (message.workMs - client.workMs) * WORK_SMOOTHING;

    if (message.bubbles) {
      client.bubbles = message.bubbles;
      client.bubbleVersion += 1;
    }

    // Two frames arrived between renders: the older one is never shown.
    if (incoming) {
      spare.push(incoming.buffer);
    }

    incoming = message;
  });

  /** Adds the frame that arrived since the last render to the history. */
  const accept = (time: number) => {
    const message = incoming;

    if (!message) {
      return;
    }

    incoming = null;
    const newest = history.at(-1);
    const gap = newest ? message.time - newest.time : 0;
    // Until the next snapshot lands, the drawn time may advance this far
    // past the newest one: the tick spacing plus how late replies arrive.
    const needed = gap + Math.max(time - message.time, 0);

    const rate = needed > delay ? DELAY_RISE : DELAY_FALL;
    delay = delay === 0 ? needed : lerp(delay, needed, rate);

    history.push({
      buffer: message.buffer,
      count: message.count,
      data: new Float32Array(message.buffer),
      index: maps.pop() ?? new Map(),
      indexed: false,
      time: message.time,
    });

    while (history.length > HISTORY) {
      const dropped = history.shift();

      if (dropped) {
        spare.push(dropped.buffer);
        maps.push(dropped.index);
      }
    }
  };

  /** The two snapshots around `at` (older, newer); one twice when alone. */
  const pairAt = (at: number): [Snapshot, Snapshot] | null => {
    const last = history.length - 1;

    if (last < 0) {
      return null;
    }

    for (let j = last - 1; j > 0; j -= 1) {
      if (at >= history[j].time) {
        return [history[j], history[j + 1]];
      }
    }

    return [history[0], history[Math.min(1, last)]];
  };

  client.render = (set, time) => {
    accept(time);
    // Never backward: when the delay jumps up (a hitch), hold instead.
    const showAt = Math.max(time - delay, shown);
    const pair = pairAt(showAt);

    if (!pair) {
      return time;
    }

    const [older, newer] = pair;
    const span = newer.time - older.time;

    const t =
      span > 0 ? Math.min(Math.max((showAt - older.time) / span, 0), 1) : 1;

    const olderIndex = indexOf(older);

    for (const template of set.templates) {
      template.count = 0;
    }

    const { blobs } = set;
    blobs.count = 0;
    const blobArray = blobs.mesh.instanceMatrix.array;
    client.bodies.length = 0;
    client.crowd.length = 0;
    client.vehicles.length = 0;
    const now = newer.data;

    for (let i = 0; i < newer.count; i += 1) {
      const o = i * AGENT_STRIDE;
      const id = now[o + AGENT.id];
      const template = templateOf(set, now[o + AGENT.template]);

      if (!template) {
        continue;
      }

      const p = olderIndex.get(id);
      const before = p === undefined ? now : older.data;
      const q = p ?? o;
      let x = now[o + AGENT.x];
      let z = now[o + AGENT.z];
      const jump = Math.hypot(x - before[q + AGENT.x], z - before[q + AGENT.z]);
      const k = jump > SNAP_DISTANCE ? 1 : t;
      x = lerp(before[q + AGENT.x], x, k);
      z = lerp(before[q + AGENT.z], z, k);
      const y = lerp(before[q + AGENT.y], now[o + AGENT.y], k);
      const yaw = lerpAngle(before[q + AGENT.yaw], now[o + AGENT.yaw], k);

      if (id > 0) {
        const vehicle = pooled(vehiclePool, client.vehicles, () => ({
          height: 0,
          id: 0,
          x: 0,
          y: 0,
          z: 0,
        }));

        vehicle.id = id;
        vehicle.x = x;
        vehicle.y = y;
        vehicle.z = z;
        vehicle.height = template.height;
      } else {
        const agent = pooled(crowdPool, client.crowd, () => ({
          radius: 0,
          x: 0,
          z: 0,
        }));

        agent.x = x;
        agent.z = z;
        agent.radius = now[o + AGENT.radius];
      }

      if (now[o + AGENT.body] === 1) {
        const body = pooled(bodyPool, client.bodies, () => ({
          dirX: 0,
          dirZ: 1,
          halfLength: 0,
          halfWidth: 0,
          x: 0,
          z: 0,
        }));

        body.x = x;
        body.z = z;
        body.dirX = Math.sin(yaw);
        body.dirZ = Math.cos(yaw);
        body.halfLength = template.length / 2;
        body.halfWidth = template.width / 2;
      }

      if (now[o + AGENT.draw] !== 1 || template.count >= template.capacity) {
        continue;
      }

      const slot = template.count;
      template.count += 1;
      writePose(
        template.matrices.array,
        slot * 16,
        x,
        y,
        z,
        yaw,
        lerp(before[q + AGENT.pitch], now[o + AGENT.pitch], k),
        lerp(before[q + AGENT.roll], now[o + AGENT.roll], k)
      );
      template.anim.array[slot * 2] = lerpSpin(
        before[q + AGENT.spin],
        now[o + AGENT.spin],
        k
      );
      template.anim.array[slot * 2 + 1] = lerp(
        before[q + AGENT.gait],
        now[o + AGENT.gait],
        k
      );

      if (blobs.count < blobs.capacity) {
        writeBlob(
          blobArray,
          blobs.count * 16,
          x,
          y + BLOB_LIFT,
          z,
          yaw,
          template.width * 1.15 + 0.2,
          template.length * 1.05 + 0.3
        );
        blobs.count += 1;
      }
    }

    shown = older.time + span * t;

    return shown;
  };

  return client;
};
