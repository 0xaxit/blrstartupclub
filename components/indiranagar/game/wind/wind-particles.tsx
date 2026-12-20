"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useState } from "react";

import { useGameContext } from "../game-context";
import { gameStore } from "../game-store";
import { createParticleAssets } from "./particle-assets";
import type { ParticleState } from "./particle-sim";
import {
  createParticleState,
  hideParticles,
  showParticles,
  stepParticles,
} from "./particle-sim";

// Things the breeze carries around the player, in Explore only: drifting
// leaves, pink Tabebuia petals near the pink trees, dust wisps in gusts and
// an occasional plastic bag. Simulation in particle-sim.ts.

declare global {
  interface Window {
    /** Dev-only particle state for headless tests. */
    __windParticles?: ParticleState;
  }
}

// Long stalls would teleport particles; clamp the step.
const MAX_STEP = 0.1;

export const WindParticles = () => {
  const { world, playing } = useGameContext();
  const [assets] = useState(createParticleAssets);
  const [state] = useState(createParticleState);

  useEffect(() => assets.dispose, [assets]);
  useEffect(() => {
    if (process.env.NODE_ENV === "production") {
      return;
    }

    window.__windParticles = state;

    return () => {
      window.__windParticles = undefined;
    };
  }, [state]);

  useFrame(({ camera, scene }, delta) => {
    if (!playing || gameStore.getState().mode !== "explore") {
      hideParticles(assets);

      return;
    }

    showParticles(assets);
    stepParticles(state, {
      assets,
      camera,
      delta: Math.min(delta, MAX_STEP),
      player: gameStore.player,
      scene,
      wind: gameStore.wind,
      world,
    });
  });

  return (
    <group name="wind-particles">
      <primitive object={assets.leaves} />
      <primitive object={assets.petals} />
      <primitive object={assets.dust} />
      <primitive object={assets.bag} />
    </group>
  );
};
