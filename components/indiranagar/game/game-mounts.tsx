"use client";

import type { ReactNode } from "react";
import { useEffect, useState } from "react";

import { DEV_HOOKS } from "../dev-hooks";
import type { CollisionWorld } from "../explore-colliders";
import type { ExploreStore } from "../explore-store";
import type { Manifest } from "../manifest";
import { AudioSystem } from "./audio/audio-system";
import { CharacterSelect } from "./characters/character-select";
import { GameContext, useGameContext } from "./game-context";
import type { GameContextValue } from "./game-context";
import { gameStore } from "./game-store";
import type { GameStore } from "./game-store";
import { GameHud } from "./hud/game-hud";
import { buildInteractables } from "./interactables";
import { HotspotCard } from "./jobs/hotspot-card";
import { JobBoard } from "./jobs/job-board";
import { PlayerRig } from "./player/player-rig";
import { TrafficSystem } from "./traffic/traffic-system";
import { WindSystem } from "./wind/wind-system";

// The only place game modules are mounted. Owned by the integrator; module
// owners never edit this file or the scene/map files. Each module renders
// its own component and decides for itself what to do in Map vs Explore
// (useGameContext().playing).

interface GameProviderProps {
  manifest: Manifest;
  /** undefined while colliders are loading. */
  world: CollisionWorld | null | undefined;
  explore: ExploreStore;
  playing: boolean;
  children: ReactNode;
}

/** Wraps scene + overlays; R3F bridges the context into the Canvas. */
export const GameProvider = ({
  manifest,
  world: maybeWorld,
  explore,
  playing,
  children,
}: GameProviderProps) => {
  const world = maybeWorld ?? null;

  const [cache] = useState(
    () => new Map<CollisionWorld | null, GameContextValue["interactables"]>()
  );

  let interactables = cache.get(world);

  if (!interactables) {
    interactables = buildInteractables(manifest, world);
    cache.set(world, interactables);
  }

  const value: GameContextValue = {
    explore,
    interactables,
    manifest,
    playing,
    world,
  };

  return <GameContext value={value}>{children}</GameContext>;
};

declare global {
  interface Window {
    /** Dev-only handle on the shared game store, for headless tests. */
    __game?: GameStore;
  }
}

/** In-canvas systems; mounted by IndiranagarScene once eager layers load. */
export const GameCanvasLayer = () => {
  const { playing } = useGameContext();
  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }

    window.__game = gameStore;

    return () => {
      window.__game = undefined;
    };
  }, []);

  return (
    <>
      <WindSystem />
      <TrafficSystem />
      <AudioSystem />
      {playing ? <PlayerRig /> : null}
    </>
  );
};

/** DOM overlays; mounted by IndiranagarMap above the canvas. */
export const GameOverlayLayer = () => {
  const { playing } = useGameContext();

  if (!playing) {
    return null;
  }

  return (
    <>
      <GameHud />
      <JobBoard />
      <HotspotCard />
      <CharacterSelect />
    </>
  );
};
