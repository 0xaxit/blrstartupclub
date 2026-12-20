// Messages between the main thread (traffic-client.ts) and the traffic
// worker (traffic.worker.ts), and the layout of the agent snapshot the
// worker posts after every simulation tick.
//
// Snapshot: one Float32Array, AGENT_STRIDE floats per vehicle / pedestrian,
// in a transferable ArrayBuffer. The main thread keeps the last two to
// interpolate between and hands older buffers back with the next step, so
// steady state allocates nothing.

import type { LoopOptions, OneShotOptions, SoundId } from "../audio-bus";
import type { Junction, RoadLine } from "./lanes";
import type { Circle } from "./network";
import type { PedKind } from "./pedestrians";
import type {
  Bubble,
  DriverKind,
  FocusInput,
  TrafficEvent,
  TrafficStats,
} from "./sim";
import type { TemplateInfo } from "./template-info";

/** Field offsets inside one agent record. */
export const AGENT = {
  /** 1: solid to the player (vehicles and the cow near the player). */
  body: 11,
  /** 1: draw this agent (in range and in front of the camera). */
  draw: 10,
  gait: 9,
  /** Vehicles > 0, pedestrians < 0; stable for the agent's life. */
  id: 0,
  pitch: 6,
  /** Pedestrians: body radius (player push-out); vehicles: 0. */
  radius: 12,
  roll: 7,
  /** Wheel roll distance modulo 1000, metres. */
  spin: 8,
  /** Index into TemplateSet.templates. */
  template: 1,
  x: 2,
  y: 3,
  yaw: 5,
  z: 4,
} as const;

export const AGENT_STRIDE = 13;

/** What the main thread needs of lanes.json (signals, static-prop hiding). */
export interface SignalLane {
  connector: boolean;
  junction: number;
  group: number;
  /** The last two samples of the lane (its heading into the junction). */
  xs: Float32Array;
  zs: Float32Array;
}

export interface LaneSummary {
  junctions: (Junction | undefined)[];
  roads: RoadLine[];
  signalLanes: SignalLane[];
  spawnable: number;
}

/** Focus plus the camera position, for the worker's occlusion rays. */
export interface StepFocus extends Omit<FocusInput, "occluded"> {
  camera: { x: number; y: number; z: number };
}

export interface StepSettings {
  target: number;
  pedTarget: Record<PedKind, number>;
  range: number;
  density: number;
}

export type SoundCall =
  | { kind: "shot"; id: SoundId; options?: OneShotOptions }
  | { kind: "loop"; id: SoundId; options: LoopOptions; key?: string };

export interface VehicleDebug {
  id: number;
  kind: DriverKind;
  x: number;
  z: number;
  v: number;
  yaw: number;
  lane: number;
  blocked: number;
  playerGap: number;
  lat: number;
  s: number;
  halfWidth: number;
  length: number;
  width: number;
  committed: boolean;
  limit: string;
}

export interface PedestrianDebug {
  kind: string;
  x: number;
  z: number;
  yaw: number;
}

export type Query =
  | { what: "vehicles" }
  | { what: "pedestrians" }
  | { what: "events" }
  | {
      what: "spawnToward";
      x: number;
      z: number;
      distance: number;
      kind?: DriverKind;
    };

export interface QueryResults {
  vehicles: VehicleDebug[];
  pedestrians: PedestrianDebug[];
  events: TrafficEvent[];
  spawnToward: number;
}

export type ToWorker =
  | { type: "start"; templates: TemplateInfo[] }
  | {
      type: "step";
      /** Seconds of simulation to advance. */
      dt: number;
      /** Main-thread clock (seconds) the new state is for. */
      time: number;
      focus: StepFocus;
      settings: StepSettings;
      /** Snapshot buffers the main thread is done with. */
      spare: ArrayBuffer[];
    }
  | { type: "obstacles"; circles: Circle[] }
  | { type: "signals-off"; junctions: number[] }
  | { type: "query"; id: number; query: Query };

export interface FrameMessage {
  type: "frame";
  time: number;
  buffer: ArrayBuffer;
  count: number;
  sounds: SoundCall[];
  /** Only when the bubble list changed since the last frame. */
  bubbles?: Bubble[];
  stats: TrafficStats;
  /** Worker time spent on this tick, milliseconds. */
  workMs: number;
}

export type FromWorker =
  | { type: "lanes"; summary: LaneSummary | null }
  | FrameMessage
  | { type: "reply"; id: number; result: QueryResults[Query["what"]] };
