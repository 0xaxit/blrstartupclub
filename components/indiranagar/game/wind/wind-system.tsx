"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useState, useSyncExternalStore } from "react";

import { useGraphics } from "../../graphics/graphics-settings";
import { gameStore } from "../game-store";
import { windTuning } from "./particle-sim";
import { createWindField, stepWind } from "./wind-field";
import type { WindSample } from "./wind-field";
import { WindParticles } from "./wind-particles";
import {
  windCullRange,
  windDirection,
  windFocus,
  windGust,
  windParticlesEnabled,
  windStrength,
  windTime,
} from "./wind-shader";

// In-canvas wind: steps the global breeze, writes gameStore.wind and pushes
// the shared shader uniforms (vegetation sway, cloth flutter; patched into
// the GLB materials by toon-materials.ts → wind-shader.ts). Mounted in both
// Map and Explore. Owned by the wind agent.

// In Explore, plants beyond this distance from the player stay still: the
// sway is invisible there and skipping it saves vertex work.
const SWAY_FULL_RADIUS = 55;
const SWAY_END_RADIUS = 90;
const MAP_RADIUS = 1e6;

// Long stalls (tab hidden, GLB decode) would fast-forward the breeze.
const MAX_STEP = 0.1;

// The debug flags never change after load, so there is nothing to subscribe to.
const subscribeNever = () => () => {
  // Nothing was subscribed, so there is nothing to undo.
};

interface WindOverride {
  /** Fixed values instead of the noise model (tests, screenshots). */
  strength?: number;
  gust?: number;
  dirX?: number;
  dirZ?: number;
  /** Stop the clock: geometry holds its current displaced pose. */
  frozen?: boolean;
}

interface WindDevHook {
  sample: WindSample;
  set: (override: WindOverride | null) => void;
}

declare global {
  interface Window {
    /** Dev-only wind handle for headless tests. */
    __wind?: WindDevHook;
  }
}

export const WindSystem = () => {
  const [field] = useState(() => createWindField());

  const [sample] = useState<WindSample>(() => ({
    clock: 0,
    dirX: 0.8,
    dirZ: -0.6,
    gust: 0,
    strength: 0.3,
  }));

  const [override] = useState<{ value: WindOverride | null }>(() => ({
    value: null,
  }));

  // The debug flag lives on `window`: the server renders without particles.
  const particlesOn = useSyncExternalStore(
    subscribeNever,
    windParticlesEnabled,
    () => false
  );

  const { profile, range } = useGraphics();
  const particleShare = profile.windParticles;
  const windRange = range.wind;

  // Graphics settings: particle share and how far out the wind is simulated.
  useEffect(() => {
    windTuning.density = particleShare;
    windTuning.radius = windRange;
  }, [particleShare, windRange]);

  useEffect(() => {
    if (process.env.NODE_ENV === "production") {
      return;
    }

    window.__wind = {
      sample,
      set: (value) => {
        override.value = value;
      },
    };

    return () => {
      window.__wind = undefined;
    };
  }, [sample, override]);

  useFrame((_, delta) => {
    const forced = override.value;

    if (!forced?.frozen) {
      stepWind(field, Math.min(delta, MAX_STEP), sample);
    }

    if (forced) {
      sample.strength = forced.strength ?? sample.strength;
      sample.gust = forced.gust ?? sample.gust;

      if (forced.dirX !== undefined && forced.dirZ !== undefined) {
        const length = Math.hypot(forced.dirX, forced.dirZ) || 1;
        sample.dirX = forced.dirX / length;
        sample.dirZ = forced.dirZ / length;
      }
    }

    const { wind } = gameStore;
    wind.strength = sample.strength;
    wind.gust = sample.gust;
    wind.dirX = sample.dirX;
    wind.dirZ = sample.dirZ;
    windTime.value = sample.clock;
    windStrength.value = sample.strength;
    windGust.value = sample.gust;
    windDirection.value.set(sample.dirX, sample.dirZ);

    if (gameStore.getState().mode === "explore") {
      windFocus.value.set(gameStore.player.x, gameStore.player.z);
      windCullRange.value.set(
        SWAY_FULL_RADIUS * windTuning.radius,
        SWAY_END_RADIUS * windTuning.radius
      );
    } else {
      windCullRange.value.set(MAP_RADIUS, MAP_RADIUS + 1);
    }
  });

  // A zero share (Low) unmounts the particle meshes and their per-frame update.
  return particlesOn && particleShare > 0 ? <WindParticles /> : null;
};
