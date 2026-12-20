"use client";

import { useSyncExternalStore } from "react";

// Shared game state, one instance per page (module singleton; this module is
// only ever loaded client-side through next/dynamic). Same pattern as
// explore-store.ts: per-frame values are plain mutable fields that systems
// read and write inside useFrame without re-rendering; low-rate UI state goes
// through subscribe/getSnapshot.
//
// Writers (one owner per field):
//   player      -> player, listener, interaction, phase (playing/paused/board)
//   characters  -> characterId, phase (select -> playing)
//   wind        -> wind
//   traffic     -> traffic
//   integrator  -> mode, phase (idle <-> select/playing on mode switch)

/**
 * idle     Map mode, no game running.
 * select   Character picker is open.
 * playing  Walking; pointer locked on desktop.
 * paused   Pointer released / menu open.
 * board    A job board or hotspot card is open (input released).
 */
export type GamePhase = "idle" | "select" | "playing" | "paused" | "board";

export type ViewMode = "map" | "explore";

export type InteractionKind = "office" | "hotspot";

export interface ActiveInteraction {
  kind: InteractionKind;
  id: string;
}

export interface GameUiState {
  mode: ViewMode;
  phase: GamePhase;
  characterId: string | null;
  /** Interactable the player is standing at (prompt shown). */
  interaction: ActiveInteraction | null;
  /** True once the player pressed the interact key on `interaction`. */
  interactionOpen: boolean;
}

/** Player body, world metres; y is the feet. Written every frame by player. */
export interface PlayerPose {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  /** Facing of the body, radians, three.js yaw (0 = looking toward -z). */
  heading: number;
  /** Horizontal speed, m/s. */
  speed: number;
  grounded: boolean;
  /** Current animation the character model should play. */
  animation: CharacterAnimation;
  /** Surface under the feet, for footstep sounds. */
  surface: FootstepSurface;
}

export type FootstepSurface = "asphalt" | "pavement" | "grass" | "gravel";

export type CharacterAnimation = "idle" | "walk" | "run" | "jump";

export interface WindState {
  /** 0 calm .. 1 storm. */
  strength: number;
  /** Unit direction the wind blows toward, x/z. */
  dirX: number;
  dirZ: number;
  /** 0..1 transient gust on top of strength. */
  gust: number;
}

/** Camera / ears transform for the audio listener. Written by player. */
export interface ListenerTransform {
  x: number;
  y: number;
  z: number;
  /** Unit forward vector. */
  fx: number;
  fy: number;
  fz: number;
}

/**
 * A solid moving body (vehicle, cow) as an oriented box on the ground plane,
 * world metres. Written by traffic; the player resolves against these with
 * `resolveTrafficCollisions` (game/traffic/collision.ts).
 */
export interface TrafficBody {
  x: number;
  z: number;
  /** Unit heading of the long axis, x/z. */
  dirX: number;
  dirZ: number;
  halfLength: number;
  halfWidth: number;
}

/** Vehicle near the player, for audio/HUD reactions. Written by traffic. */
export interface TrafficSnapshot {
  /** Vehicles currently simulated. */
  count: number;
  /** Distance to the nearest vehicle, metres (Infinity if none). */
  nearestDistance: number;
  /** Bodies within reach of the player (Explore only; empty on the map). */
  bodies: TrafficBody[];
}

/**
 * Someone on foot the player bumps into (walkers, dogs, the cow), world
 * metres. Traffic may assign its live pedestrian list here each frame
 * (`Pedestrian` already has these fields); player pushes the body out.
 */
export interface CrowdAgent {
  x: number;
  z: number;
  radius: number;
}

export interface GameStore {
  player: PlayerPose;
  /** Written by traffic, read by player (collisions). Empty by default. */
  crowd: readonly CrowdAgent[];
  wind: WindState;
  listener: ListenerTransform;
  traffic: TrafficSnapshot;
  getState: () => GameUiState;
  subscribe: (listener: () => void) => () => void;
  update: (patch: Partial<GameUiState>) => void;
}

const DEFAULT_WIND_DIR_X = 0.8;
const DEFAULT_WIND_DIR_Z = -0.6;
const DEFAULT_WIND_STRENGTH = 0.3;

export const createGameStore = (): GameStore => {
  let state: GameUiState = {
    characterId: null,
    interaction: null,
    interactionOpen: false,
    mode: "map",
    phase: "idle",
  };

  const listeners = new Set<() => void>();

  return {
    crowd: [],
    getState: () => state,
    listener: { fx: 0, fy: 0, fz: -1, x: 0, y: 0, z: 0 },
    player: {
      animation: "idle",
      grounded: true,
      heading: 0,
      speed: 0,
      surface: "pavement",
      vx: 0,
      vy: 0,
      vz: 0,
      x: 0,
      y: 0,
      z: 0,
    },
    subscribe: (listener) => {
      listeners.add(listener);

      return () => listeners.delete(listener);
    },
    traffic: {
      bodies: [],
      count: 0,
      nearestDistance: Number.POSITIVE_INFINITY,
    },
    update: (patch) => {
      // SAFETY: `patch` is Partial<GameUiState>, so its own keys are all
      // keys of GameUiState.
      const keys = Object.keys(patch) as (keyof GameUiState)[];

      if (keys.every((key) => patch[key] === state[key])) {
        return;
      }

      state = { ...state, ...patch };

      for (const listener of listeners) {
        listener();
      }
    },
    wind: {
      dirX: DEFAULT_WIND_DIR_X,
      dirZ: DEFAULT_WIND_DIR_Z,
      gust: 0,
      strength: DEFAULT_WIND_STRENGTH,
    },
  };
};

export const gameStore: GameStore = createGameStore();

export const useGameState = (): GameUiState =>
  useSyncExternalStore(
    gameStore.subscribe,
    gameStore.getState,
    gameStore.getState
  );

export const sameInteraction = (
  a: ActiveInteraction | null,
  b: ActiveInteraction | null
): boolean => a?.kind === b?.kind && a?.id === b?.id;
