// Traffic simulation worker: owns lanes.json, the vehicles and pedestrians
// (sim.ts), and the occlusion rays used to spawn out of sight. The main
// thread (traffic-client.ts) posts one `step` per tick; the worker answers
// with a `frame`: every agent's pose in a transferable Float32Array, the
// sounds the tick triggered, and the bubble list when it changed.

/// <reference lib="webworker" />

import { clearFraction, requestColliders } from "../../explore-colliders";
import type { CollisionWorld } from "../../explore-colliders";
import { registerAudioEngine } from "../audio-bus";
import type { AudioEngine } from "../audio-bus";
import { requestLanes } from "./lanes";
import type { LaneNet } from "./lanes";
import { createTrafficSim, setTrafficTuning } from "./sim";
import type { FocusInput, TrafficSim } from "./sim";
import { catalogOf } from "./template-info";
import { AGENT_STRIDE } from "./traffic-protocol";
import type {
  FromWorker,
  LaneSummary,
  Query,
  QueryResults,
  SoundCall,
  StepFocus,
  ToWorker,
} from "./traffic-protocol";

declare const self: DedicatedWorkerGlobalScope;

/** The simulation never advances more than this per update (sim.ts clamps). */
const MAX_SUBSTEP = 0.05;
const MAX_SUBSTEPS = 3;

/** Occlusion rays for spawning out of sight, per update at most. */
const OCCLUSION_BUDGET = 12;
const OCCLUSION_STEP = 2;
const OCCLUSION_TARGET_Y = 1.4;

let net: LaneNet | null = null;
let sim: TrafficSim | null = null;
let capacity = 0;
let world: CollisionWorld | null = null;
let worldRequested = false;
let seenBubbles = -1;
const spare: ArrayBuffer[] = [];
const sounds: SoundCall[] = [];

const post = (message: FromWorker, transfer: Transferable[] = []) =>
  self.postMessage(message, transfer);

// Sounds the simulation plays are queued and replayed on the main thread,
// where the audio engine lives.
const recorder: AudioEngine = {
  playOneShot: (id, options) => {
    sounds.push({ id, kind: "shot", options });
  },
  setLoop: (id, options, key) => {
    sounds.push({ id, key, kind: "loop", options });
  },
  stopAll: () => {
    sounds.length = 0;
  },
};

registerAudioEngine(recorder);

const summarise = (lanes: LaneNet): LaneSummary => ({
  junctions: lanes.junctions,
  roads: lanes.roads,
  signalLanes: lanes.lanes.flatMap((lane) => {
    if (!lane || lane.connector || lane.group < 0) {
      return [];
    }

    const n = lane.xs.length;

    return [
      {
        connector: false,
        group: lane.group,
        junction: lane.junction,
        xs: lane.xs.slice(n - 2),
        zs: lane.zs.slice(n - 2),
      },
    ];
  }),
  spawnable: lanes.spawnable.length,
});

const loadLanes = async () => {
  net = await requestLanes();
  post({ summary: net ? summarise(net) : null, type: "lanes" });
};

const loadWorld = async () => {
  worldRequested = true;
  world = await requestColliders();
};

const budget = { left: 0 };
const rayTarget = { x: 0, y: OCCLUSION_TARGET_Y, z: 0 };
let camera = { x: 0, y: 0, z: 0 };

/** Line of sight from the camera to a ground point, blocked by buildings? */
const occluded = (x: number, z: number) => {
  if (!world || budget.left <= 0) {
    return false;
  }

  budget.left -= 1;
  rayTarget.x = x;
  rayTarget.z = z;

  return clearFraction(world, camera, rayTarget, OCCLUSION_STEP) < 1;
};

const focusOf = (step: StepFocus): FocusInput => ({
  ...step,
  occluded: step.playing && world ? occluded : undefined,
});

const takeBuffer = () => {
  const bytes = capacity * AGENT_STRIDE * Float32Array.BYTES_PER_ELEMENT;

  for (;;) {
    const buffer = spare.pop();

    if (!buffer) {
      return new ArrayBuffer(bytes);
    }

    if (buffer.byteLength === bytes) {
      return buffer;
    }
  }
};

const step = (message: Extract<ToWorker, { type: "step" }>) => {
  spare.push(...message.spare);

  if (!sim) {
    return;
  }

  const started = performance.now();
  const { dt, focus: stepFocus, settings, time } = message;

  if (stepFocus.playing && !worldRequested) {
    loadWorld();
  }

  setTrafficTuning(settings.range, settings.density);
  sim.target = settings.target;
  sim.pedTarget = settings.pedTarget;
  ({ camera } = stepFocus);
  const focus = focusOf(stepFocus);

  const steps = Math.min(
    Math.max(Math.ceil(dt / MAX_SUBSTEP), 1),
    MAX_SUBSTEPS
  );

  const sub = dt / steps;

  for (let i = 0; i < steps; i += 1) {
    budget.left = OCCLUSION_BUDGET;
    sim.update(sub, time - dt + sub * (i + 1), focus);
  }

  const buffer = takeBuffer();
  const count = sim.writeAgents(new Float32Array(buffer), focus);
  const bubblesChanged = sim.bubbleVersion !== seenBubbles;
  seenBubbles = sim.bubbleVersion;

  post(
    {
      bubbles: bubblesChanged ? [...sim.bubbles] : undefined,
      buffer,
      count,
      sounds: sounds.splice(0),
      stats: sim.stats(),
      time,
      type: "frame",
      workMs: performance.now() - started,
    },
    [buffer]
  );
};

const answer = (query: Query): QueryResults[Query["what"]] => {
  if (!sim) {
    return query.what === "spawnToward" ? -1 : [];
  }

  switch (query.what) {
    case "events": {
      return [...sim.events];
    }

    case "pedestrians": {
      return sim.pedestrians();
    }

    case "spawnToward": {
      return sim.spawnToward(query.x, query.z, query.distance, query.kind);
    }

    default: {
      return sim.vehicles.map((v) => ({
        blocked: v.blocked,
        committed: v.committed,
        halfWidth: v.halfWidth,
        id: v.id,
        kind: v.kind,
        lane: v.lane.id,
        lat: v.lat,
        length: v.template.length,
        limit: v.limit,
        playerGap: v.playerGap,
        s: v.s,
        v: v.v,
        width: v.template.width,
        x: v.x,
        yaw: v.yaw,
        z: v.z,
      }));
    }
  }
};

self.addEventListener("message", (event: MessageEvent<ToWorker>) => {
  const message = event.data;

  switch (message.type) {
    case "start": {
      if (!net) {
        return;
      }

      sim?.dispose();
      sim = createTrafficSim(net, catalogOf(message.templates));
      capacity = message.templates.reduce((sum, t) => sum + t.capacity, 0);
      spare.length = 0;
      seenBubbles = -1;

      return;
    }

    case "step": {
      step(message);

      return;
    }

    case "obstacles": {
      sim?.setObstacles(message.circles);

      return;
    }

    case "signals-off": {
      sim?.disableSignals(message.junctions);

      return;
    }

    default: {
      post({ id: message.id, result: answer(message.query), type: "reply" });
    }
  }
});

loadLanes();
