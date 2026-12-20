"use client";

import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import {
  Group,
  Mesh,
  MeshToonMaterial,
  PerspectiveCamera,
  Vector3,
} from "three";
import type { Camera, Object3D } from "three";

import { DEV_HOOKS } from "../../dev-hooks";
import { clearFraction } from "../../explore-colliders";
import type { CollisionWorld } from "../../explore-colliders";
import { getGraphics, useGraphics } from "../../graphics/graphics-settings";
import { applyMapStyle } from "../../toon-materials";
import { useGameContext } from "../game-context";
import { gameStore } from "../game-store";
import { hideStaticTraffic } from "./hide-static-traffic";
import { requestLanes } from "./lanes";
import type { LaneNet } from "./lanes";
import type { Circle } from "./network";
import { linkSignals } from "./signals";
import type { SignalLamps } from "./signals";
import { createTrafficSim, setTrafficTuning } from "./sim";
import type { Bubble, DriverKind, TrafficEvent, TrafficStats } from "./sim";
import { SpeechBubble } from "./speech-bubble";
import {
  buildTemplates,
  flushTemplates,
  patchPivotMaterial,
  VEHICLES_URL,
} from "./templates";
import type { TemplateSet } from "./templates";

// In-canvas traffic: autos, cars, two-wheelers and BMTC buses on every road of
// the map (lanes.json), walkers, stray dogs and a cow on the footpaths. Reads
// gameStore.player to brake / honk / shout (audio-bus) and writes
// gameStore.traffic. Mounted in both Map and Explore; in Map the whole
// district fills with traffic, in Explore it spawns around the player.

const DRACO_DECODER_PATH = "/draco/";

/**
 * Explore: vehicles around the player (side streets are topped up
 * separately in sim.ts, and the farthest are trimmed to stay on budget).
 */
const EXPLORE_TARGET = 130;

/**
 * Map: how many vehicles to simulate depends on how big a car is on screen
 * (pixels). At the default overview a car is a speck, so only a light
 * sprinkle runs, stepped every third frame; zoomed in, the full count.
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

/** Occlusion rays for spawning out of sight, per frame at most. */
const OCCLUSION_BUDGET = 12;
const OCCLUSION_STEP = 2;
const OCCLUSION_TARGET_Y = 1.4;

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

/** Line of sight from the camera to a ground point, blocked by buildings? */
const makeOccluder = (
  world: CollisionWorld,
  camera: Camera,
  budget: { left: number }
) => {
  const target = { x: 0, y: OCCLUSION_TARGET_Y, z: 0 };

  return (x: number, z: number) => {
    if (budget.left <= 0) {
      return false;
    }

    budget.left -= 1;
    target.x = x;
    target.z = z;

    return clearFraction(world, camera.position, target, OCCLUSION_STEP) < 1;
  };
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
    /** Smoothed CPU cost of the simulation + instance upload, ms per frame. */
    simMs: number;
  };
  events: () => TrafficEvent[];
  /** Oriented boxes the player collides with (near the player only). */
  bodies: () => {
    x: number;
    z: number;
    dirX: number;
    dirZ: number;
    halfLength: number;
    halfWidth: number;
  }[];
  pedestrians: () => { kind: string; x: number; z: number; yaw: number }[];
  vehicles: () => {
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
  }[];
  signals: () => {
    junction: number;
    group: number;
    light: string;
    lens: { x: number; y: number; z: number };
    facing: { x: number; z: number };
  }[];
  /** Kerb-parked vehicles the traffic avoids, as circles. */
  parked: () => Circle[];
  spawnToward: (distance: number, kind?: DriverKind) => number;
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

const TrafficWorld = ({ net }: { net: LaneNet }) => {
  const { playing, world } = useGameContext();
  const { scene: vehicleScene } = useGLTF(VEHICLES_URL, DRACO_DECODER_PATH);
  const scene = useThree((state) => state.scene);
  const [set] = useState(() => buildTemplates(vehicleScene));
  const [sim] = useState(() => createTrafficSim(net, set));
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
  const camera = useThree((state) => state.camera);
  const [budget] = useState(() => ({ left: 0 }));

  const occluded = useMemo(
    () => (world ? makeOccluder(world, camera, budget) : undefined),
    [budget, camera, world]
  );

  const lod = useRef({ acc: 0, every: 1, frame: 0, pixels: 0, timer: 0 });

  useEffect(() => () => sim.dispose(), [sim]);

  useEffect(() => {
    gameStore.traffic.bodies = sim.bodies;
    gameStore.crowd = sim.crowd;

    return () => {
      gameStore.traffic.bodies = [];
      gameStore.crowd = [];
    };
  }, [sim]);

  const { profile, range } = useGraphics();
  const density = profile.traffic;
  const trafficRange = range.traffic;

  // Graphics settings: how many, and how far out they live.
  useEffect(() => {
    setTrafficTuning(trafficRange, density);
    sim.pedTarget = {
      cow: Math.round(PED_TARGET.cow * density),
      dog: Math.round(PED_TARGET.dog * density),
      walker: Math.round(PED_TARGET.walker * density),
    };
    sim.target = Math.round(
      (playing ? EXPLORE_TARGET : MAP_TIERS[0].target) * density
    );
    lod.current.every = 1;
    lod.current.timer = 0;
  }, [density, playing, sim, trafficRange]);

  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }

    window.__traffic = {
      bodies: () => sim.bodies.map((body) => ({ ...body })),
      events: () => [...sim.events],
      parked: () => [...parked.current],
      pedestrians: () => sim.pedestrians(),
      setTarget: (count, pedestrians) => {
        sim.target = count;

        if (pedestrians !== undefined) {
          sim.pedTarget = {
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
        sim.spawnToward(gameStore.player.x, gameStore.player.z, distance, kind),
      state: () => ({
        ...sim.stats(),
        bodies: sim.bodies.length,
        bubbleText: sim.bubbles.map((b) => b.kannada),
        carPixels: lod.current.pixels,
        every: lod.current.every,
        simMs: timing.current,
        target: sim.target,
      }),
      vehicles: () =>
        sim.vehicles.map((v) => ({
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
        })),
    };

    return () => {
      window.__traffic = undefined;
    };
  }, [sim]);

  useFrame(({ clock, size }, delta) => {
    const { player, listener, traffic } = gameStore;
    const l = lod.current;

    if (!playing) {
      // Map: pick the tier for how big a car is on screen right now.
      l.timer -= delta;

      if (l.timer <= 0) {
        l.timer = MAP_TIER_EVERY;
        l.pixels = carPixels(camera, size.height);
        const tier = mapTier(l.pixels);
        l.every = tier.every;
        sim.target = Math.round(tier.target * getGraphics().profile.traffic);
      }
    }

    l.frame += 1;
    l.acc += delta;

    if (l.frame % l.every === 0) {
      const started = performance.now();
      const flat = Math.hypot(listener.fx, listener.fz) || 1;
      budget.left = OCCLUSION_BUDGET;
      sim.update(l.acc, clock.elapsedTime, {
        forwardX: listener.fx / flat,
        forwardZ: listener.fz / flat,
        listener,
        occluded: playing ? occluded : undefined,
        playing,
        x: player.x,
        z: player.z,
      });
      l.acc = 0;
      flushTemplates(set);
      // Averaged per rendered frame, so skipped frames count as free.
      const spent = (performance.now() - started) / l.every;
      timing.current += (spent - timing.current) * 0.05;
    }

    traffic.count = sim.vehicles.length;
    let nearest = Number.POSITIVE_INFINITY;

    if (playing) {
      for (const veh of sim.vehicles) {
        const d = Math.hypot(veh.x - player.x, veh.z - player.z);

        if (d < nearest) {
          nearest = d;
        }
      }
    }

    traffic.nearestDistance = nearest;

    if (sim.bubbleVersion !== seenBubbles.current) {
      seenBubbles.current = sim.bubbleVersion;
      setBubbles(playing ? [...sim.bubbles] : []);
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
      const scan = hideStaticTraffic(scene, net.roads);

      if (scan.parked.length > 0) {
        parked.current = [...parked.current, ...scan.parked];
        sim.setObstacles(parked.current);
      }

      if (!lampsRef.current && t.signalAttempts < SIGNAL_ATTEMPTS) {
        t.signalAttempts += 1;
        const linked = linkSignals(scene, net);

        if (linked) {
          lampsRef.current = linked;
          lampGroup.add(linked.mesh);
        }
      }
    }

    lampsRef.current?.update((junction, group) => {
      const light = sim.signalState(junction, group, clock.elapsedTime);
      lastLights.set(`${junction}:${group}`, light);

      return light;
    });
  });

  return (
    <>
      <primitive object={set.group} />
      <primitive object={lampGroup} />
      {bubbles.map((bubble) => (
        <SpeechBubble bubble={bubble} key={bubble.key} sim={sim} />
      ))}
    </>
  );
};

export const TrafficSystem = () => {
  const [net, setNet] = useState<LaneNet | null>(null);
  useEffect(() => {
    let alive = true;

    const load = async () => {
      const loaded = await requestLanes();

      if (alive) {
        setNet(loaded);
      }
    };

    load();

    return () => {
      alive = false;
    };
  }, []);

  return net && net.spawnable.length > 0 ? (
    <Suspense fallback={null}>
      <TrafficWorld net={net} />
    </Suspense>
  ) : null;
};
