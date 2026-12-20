"use client";

import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useRef, useState } from "react";
import {
  Group,
  Mesh,
  MeshToonMaterial,
  PerspectiveCamera,
  Vector3,
} from "three";
import type { Camera, Object3D } from "three";

import { DEV_HOOKS } from "../../dev-hooks";
import { getGraphics, useGraphics } from "../../graphics/graphics-settings";
import { applyMapStyle } from "../../toon-materials";
import { useGameContext } from "../game-context";
import { gameStore } from "../game-store";
import type { TrafficBody } from "../game-store";
import { hideStaticTraffic } from "./hide-static-traffic";
import type { Circle } from "./network";
import { signalLight } from "./signal-phase";
import { linkSignals } from "./signals";
import type { SignalLamps } from "./signals";
import type { Bubble, DriverKind, TrafficEvent, TrafficStats } from "./sim";
import { SpeechBubble } from "./speech-bubble";
import { templateInfos } from "./template-info";
import {
  buildTemplates,
  flushTemplates,
  patchPivotMaterial,
  VEHICLES_URL,
} from "./templates";
import type { TemplateSet } from "./templates";
import { createTrafficClient } from "./traffic-client";
import type { TrafficClient } from "./traffic-client";
import type {
  LaneSummary,
  PedestrianDebug,
  StepFocus,
  StepSettings,
  VehicleDebug,
} from "./traffic-protocol";

// In-canvas traffic: autos, cars, two-wheelers and BMTC buses on every road of
// the map (lanes.json), walkers, stray dogs and a cow on the footpaths. Reads
// gameStore.player to brake / honk / shout (audio-bus) and writes
// gameStore.traffic. Mounted in both Map and Explore; in Map the whole
// district fills with traffic, in Explore it spawns around the player.
//
// The simulation runs in a Web Worker (traffic.worker.ts) at a fixed tick;
// this component only posts the player / camera pose each tick and, every
// frame, interpolates the last two snapshots into the instance buffers
// (traffic-client.ts).

const DRACO_DECODER_PATH = "/draco/";

/**
 * Explore: vehicles around the player (side streets are topped up
 * separately in sim.ts, and the farthest are trimmed to stay on budget).
 */
const EXPLORE_TARGET = 130;

/**
 * Map: how many vehicles to simulate depends on how big a car is on screen
 * (pixels). At the default overview a car is a speck, so only a light
 * sprinkle runs, stepped at a lower rate (`every` 60 fps frames per tick);
 * zoomed in, the full count.
 */
const MAP_TIERS = [
  { every: 3, minPixels: 0, target: 40 },
  { every: 2, minPixels: 7, target: 90 },
  { every: 1, minPixels: 12, target: 150 },
] as const;

/** Pedestrian counts at density 1 (matches the sim default). */
const PED_TARGET = { cow: 2, dog: 6, walker: 38 } as const;
const CAR_LENGTH = 4.2;
const MAP_TIER_EVERY = 0.5;

/** Simulation tick (worker), seconds; frames in between are interpolated. */
const TICK_SECONDS = 1 / 30;
const MAP_FRAME_SECONDS = 1 / 60;
const TICK_SLACK = 0.5;
const TIMING_SMOOTHING = 0.05;

/** Rescans for newly loaded static traffic / signal props, seconds. */
const HIDE_EVERY = 3;
const STYLE_EVERY = 1;
const SIGNAL_ATTEMPTS = 30;

type Style = "ghibli" | "realistic";

type MapTier = (typeof MAP_TIERS)[number];

const scratchForward = new Vector3();

/** Size of a car on screen at the ground point the camera looks at, pixels. */
const carPixels = (camera: Camera, viewportHeight: number) => {
  if (!(camera instanceof PerspectiveCamera)) {
    return Number.POSITIVE_INFINITY;
  }

  camera.getWorldDirection(scratchForward);
  const down = -scratchForward.y;

  const range =
    down > 0.05
      ? camera.position.y / down
      : camera.position.length() + Number.EPSILON;

  const metresPerPixel =
    (2 * range * Math.tan((camera.fov * Math.PI) / 360)) /
    Math.max(viewportHeight, 1);

  return CAR_LENGTH / metresPerPixel;
};

const mapTier = (pixels: number): MapTier => {
  let tier: MapTier = MAP_TIERS[0];

  for (const candidate of MAP_TIERS) {
    if (pixels >= candidate.minPixels) {
      tier = candidate;
    }
  }

  return tier;
};

interface TrafficDebug {
  state: () => TrafficStats & {
    bubbleText: string[];
    target: number;
    /** Map mode: frames per simulation step (1 in Explore). */
    every: number;
    /** Map mode: length of a car on screen, pixels (picks the tier). */
    carPixels: number;
    /** Solid bodies handed to the player this frame. */
    bodies: number;
    /** Smoothed main-thread cost of traffic (step post, interpolation, upload), ms per frame. */
    simMs: number;
    /** Smoothed worker cost of one simulation tick, ms. */
    workerMs: number;
  };
  /** From the worker: resolves with the event log as of the next message. */
  events: () => Promise<TrafficEvent[]>;
  /** Oriented boxes the player collides with (near the player only). */
  bodies: () => TrafficBody[];
  pedestrians: () => Promise<PedestrianDebug[]>;
  /** Vehicle positions as drawn this frame (interpolated). */
  poses: () => { id: number; x: number; z: number }[];
  vehicles: () => Promise<VehicleDebug[]>;
  signals: () => {
    junction: number;
    group: number;
    light: string;
    lens: { x: number; y: number; z: number };
    facing: { x: number; z: number };
  }[];
  /** Kerb-parked vehicles the traffic avoids, as circles. */
  parked: () => Circle[];
  spawnToward: (distance: number, kind?: DriverKind) => Promise<number>;
  setTarget: (count: number, pedestrians?: boolean) => void;
}

declare global {
  interface Window {
    /** Dev-only traffic hook for headless tests. */
    __traffic?: TrafficDebug;
  }
}

/** The scene's current map style, read off a loaded district material. */
const detectStyle = (scene: Object3D, own: Object3D): Style | null => {
  const stack: Object3D[] = [scene];

  while (stack.length > 0) {
    const object = stack.pop();

    if (!object || object === own) {
      continue;
    }

    if (object instanceof Mesh && object.name.startsWith("district")) {
      const material = Array.isArray(object.material)
        ? object.material[0]
        : object.material;

      return material instanceof MeshToonMaterial ? "ghibli" : "realistic";
    }

    stack.push(...object.children);
  }

  return null;
};

const restyle = (set: TemplateSet, style: Style) => {
  applyMapStyle(set.group, style);
  set.group.traverse((object) => {
    if (
      object instanceof Mesh &&
      object !== set.blobs.mesh &&
      !Array.isArray(object.material)
    ) {
      patchPivotMaterial(object.material);
    }
  });
};

/** Last light shown per junction approach (for the test hook). */
const lastLights = new Map<string, string>();

/** Junctions with a signal flag set (to tell which linkSignals turned off). */
const signalledJunctions = (summary: LaneSummary) =>
  summary.junctions.flatMap((junction) => (junction?.signal ? [junction] : []));

interface TrafficWorldProps {
  client: TrafficClient;
  summary: LaneSummary;
}

const TrafficWorld = ({ client, summary }: TrafficWorldProps) => {
  const { playing } = useGameContext();
  const { scene: vehicleScene } = useGLTF(VEHICLES_URL, DRACO_DECODER_PATH);
  const scene = useThree((state) => state.scene);
  const camera = useThree((state) => state.camera);
  const [set] = useState<TemplateSet>(() => buildTemplates(vehicleScene));
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const seenBubbles = useRef(0);
  const timers = useRef({ hide: 0, signalAttempts: 0, style: 0 });
  const parked = useRef<Circle[]>([]);
  // Signal lamps are attached to this group once linked, so the frame loop
  // never has to schedule a React render for them.
  const [lampGroup] = useState(() => new Group());
  const lampsRef = useRef<SignalLamps | null>(null);
  const style = useRef<Style | null>(null);
  const timing = useRef(0);
  const lod = useRef({ acc: 0, every: 1, pixels: 0, timer: 0 });

  // Sent with every step (posting copies them, so mutating later is safe).
  const [settings] = useState<StepSettings>(() => ({
    density: 1,
    pedTarget: { ...PED_TARGET },
    range: 1,
    target: EXPLORE_TARGET,
  }));

  const [focus] = useState<StepFocus>(() => ({
    camera: { x: 0, y: 0, z: 0 },
    forwardX: 0,
    forwardZ: -1,
    listener: { x: 0, y: 0, z: 0 },
    playing: false,
    x: 0,
    z: 0,
  }));

  useEffect(() => {
    client.start(templateInfos(set.templates));
  }, [client, set]);

  useEffect(() => {
    gameStore.traffic.bodies = client.bodies;
    gameStore.crowd = client.crowd;

    return () => {
      gameStore.traffic.bodies = [];
      gameStore.crowd = [];
    };
  }, [client]);

  const { profile, range } = useGraphics();
  const density = profile.traffic;
  const trafficRange = range.traffic;

  // Graphics settings: how many, and how far out they live.
  useEffect(() => {
    settings.range = trafficRange;
    settings.density = density;
    settings.pedTarget = {
      cow: Math.round(PED_TARGET.cow * density),
      dog: Math.round(PED_TARGET.dog * density),
      walker: Math.round(PED_TARGET.walker * density),
    };
    settings.target = Math.round(
      (playing ? EXPLORE_TARGET : MAP_TIERS[0].target) * density
    );
    lod.current.every = 1;
    lod.current.timer = 0;
  }, [density, playing, settings, trafficRange]);

  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }

    window.__traffic = {
      bodies: () => client.bodies.map((body) => ({ ...body })),
      events: () => client.query({ what: "events" }),
      parked: () => [...parked.current],
      pedestrians: () => client.query({ what: "pedestrians" }),
      poses: () => client.vehicles.map(({ id, x, z }) => ({ id, x, z })),
      setTarget: (count, pedestrians) => {
        settings.target = count;

        if (pedestrians !== undefined) {
          settings.pedTarget = {
            cow: pedestrians ? 2 : 0,
            dog: pedestrians ? 6 : 0,
            walker: pedestrians ? 38 : 0,
          };
        }
      },
      signals: () =>
        (lampsRef.current?.heads ?? []).map(
          ({ facing, group, junction, lens }) => ({
            facing,
            group,
            junction,
            lens,
            light: lastLights.get(`${junction}:${group}`) ?? "unknown",
          })
        ),
      spawnToward: (distance, kind) =>
        client.query({
          distance,
          kind,
          what: "spawnToward",
          x: gameStore.player.x,
          z: gameStore.player.z,
        }),
      state: () => ({
        ...client.stats,
        bodies: client.bodies.length,
        bubbleText: client.bubbles.map((b) => b.kannada),
        carPixels: lod.current.pixels,
        every: lod.current.every,
        simMs: timing.current,
        target: settings.target,
        workerMs: client.workMs,
      }),
      vehicles: () => client.query({ what: "vehicles" }),
    };

    return () => {
      window.__traffic = undefined;
    };
  }, [client, settings]);

  /**
   * Posts the next simulation step when one is due (to within half a frame,
   * so a 60 Hz display ticks every second frame, not every second or third)
   * and none is in flight.
   */
  const stepWorker = (time: number, delta: number) => {
    const l = lod.current;

    const tick = playing
      ? TICK_SECONDS
      : Math.max(TICK_SECONDS, l.every * MAP_FRAME_SECONDS);

    if (l.acc + delta * TICK_SLACK < tick || client.busy()) {
      return;
    }

    const { player, listener } = gameStore;
    const flat = Math.hypot(listener.fx, listener.fz) || 1;
    focus.playing = playing;
    focus.x = player.x;
    focus.z = player.z;
    focus.forwardX = listener.fx / flat;
    focus.forwardZ = listener.fz / flat;
    focus.listener.x = listener.x;
    focus.listener.y = listener.y;
    focus.listener.z = listener.z;
    focus.camera.x = camera.position.x;
    focus.camera.y = camera.position.y;
    focus.camera.z = camera.position.z;
    client.step(l.acc, time, focus, settings);
    l.acc = 0;
  };

  /** Re-scans for static traffic props to hide and signal props to link. */
  const scanScene = () => {
    const t = timers.current;
    const scan = hideStaticTraffic(scene, summary.roads);

    if (scan.parked.length > 0) {
      parked.current = [...parked.current, ...scan.parked];
      client.setObstacles(parked.current);
    }

    if (lampsRef.current || t.signalAttempts >= SIGNAL_ATTEMPTS) {
      return;
    }

    t.signalAttempts += 1;
    const before = signalledJunctions(summary);

    const linked = linkSignals(scene, {
      junctions: summary.junctions,
      lanes: summary.signalLanes,
    });

    if (linked) {
      lampsRef.current = linked;
      lampGroup.add(linked.mesh);
      // Junctions without a visible signal prop now run unsignalled.
      const off = before.filter((junction) => !junction.signal);
      client.disableSignals(off.map(({ id }) => id));
    }
  };

  useFrame(({ clock, size }, delta) => {
    const started = performance.now();
    const { player, traffic } = gameStore;
    const l = lod.current;

    if (!playing) {
      // Map: pick the tier for how big a car is on screen right now.
      l.timer -= delta;

      if (l.timer <= 0) {
        l.timer = MAP_TIER_EVERY;
        l.pixels = carPixels(camera, size.height);
        const tier = mapTier(l.pixels);
        l.every = tier.every;
        settings.target = Math.round(
          tier.target * getGraphics().profile.traffic
        );
      }
    }

    l.acc += delta;
    stepWorker(clock.elapsedTime, delta);
    const shownAt = client.render(set, clock.elapsedTime);
    flushTemplates(set);
    const spent = performance.now() - started;
    timing.current += (spent - timing.current) * TIMING_SMOOTHING;

    traffic.count = client.vehicles.length;
    let nearest = Number.POSITIVE_INFINITY;

    if (playing) {
      for (const veh of client.vehicles) {
        const d = Math.hypot(veh.x - player.x, veh.z - player.z);

        if (d < nearest) {
          nearest = d;
        }
      }
    }

    traffic.nearestDistance = nearest;

    if (client.bubbleVersion !== seenBubbles.current) {
      seenBubbles.current = client.bubbleVersion;
      setBubbles(playing ? [...client.bubbles] : []);
    }

    const t = timers.current;
    t.style -= delta;

    if (t.style <= 0) {
      t.style = STYLE_EVERY;
      const next = detectStyle(scene, set.group);

      if (next && next !== style.current) {
        style.current = next;
        restyle(set, next);
      }
    }

    t.hide -= delta;

    if (t.hide <= 0) {
      t.hide = HIDE_EVERY;
      scanScene();
    }

    // Lights follow the time the drawn traffic is at, so a queue starts
    // moving the moment its light is seen to turn green.
    lampsRef.current?.update((junction, group) => {
      const light = signalLight(junction, group, shownAt);
      lastLights.set(`${junction}:${group}`, light);

      return light;
    });
  });

  return (
    <>
      <primitive object={set.group} />
      <primitive object={lampGroup} />
      {bubbles.map((bubble) => (
        <SpeechBubble
          bubble={bubble}
          key={bubble.key}
          vehicles={client.vehicles}
        />
      ))}
    </>
  );
};

interface TrafficReady {
  client: TrafficClient;
  summary: LaneSummary;
}

export const TrafficSystem = () => {
  const [ready, setReady] = useState<TrafficReady | null>(null);

  // The worker fetches and parses lanes.json while the vehicle GLB loads.
  useEffect(() => {
    const client = createTrafficClient();
    let alive = true;

    const load = async () => {
      const summary = await client.lanes;

      if (alive && summary && summary.spawnable > 0) {
        setReady({ client, summary });
      }
    };

    load();

    return () => {
      alive = false;
      client.dispose();
    };
  }, []);

  return ready ? (
    <Suspense fallback={null}>
      <TrafficWorld client={ready.client} summary={ready.summary} />
    </Suspense>
  ) : null;
};
