"use client";

import { createContext, use } from "react";

import type { CollisionWorld } from "../explore-colliders";
import type { ExploreStore } from "../explore-store";
import type { Manifest } from "../manifest";
import type { Interactable } from "./interactables";

// Everything a game module needs from the host, handed down by
// game-mounts.tsx so no module has to be threaded props through scene files.
export interface GameContextValue {
  manifest: Manifest;
  /** Walk colliders; null until loaded (or when the build has none). */
  world: CollisionWorld | null;
  /** Explore input / camera-pose store (pointer lock, keys, touch). */
  explore: ExploreStore;
  interactables: readonly Interactable[];
  /** True in Explore (third-person game) mode, false on the map. */
  playing: boolean;
}

export const GameContext = createContext<GameContextValue | null>(null);

export const useGameContext = (): GameContextValue => {
  const value = use(GameContext);

  if (!value) {
    throw new Error("useGameContext must be used under <GameCanvasLayer>");
  }

  return value;
};
