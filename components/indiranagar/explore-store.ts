"use client";

import { useSyncExternalStore } from "react";

import type { AvenueRoute } from "./explore-avenue";

// Shared state between the in-canvas player and the DOM HUD. Per-frame values
// (pose, input) are plain mutable fields read in loops; only the low-rate UI
// state goes through subscribe/getSnapshot so React re-renders stay rare.

/**
 * start    Waiting for the first click (pointer lock needs a gesture).
 * playing  Walking with pointer lock (or touch controls).
 * paused   Pointer released; the pause card is up.
 * menu     Teleport menu.
 * board    A job board / hotspot card is open (game phase "board").
 */
export type ExplorePhase = "start" | "playing" | "paused" | "menu" | "board";

/** Third-person follow camera, or the old eye-level view (V toggles). */
export type ExploreView = "third" | "first";

export interface NearbyOffice {
  id: string;
  name: string;
  tagline: string;
  /** Metres to the office's entrance, rounded. */
  distance: number;
  /** Close enough to the front to show the prompt card. */
  atFront: boolean;
}

export interface StreetInfo {
  name: string;
  /** Next office ahead along the street, if any. */
  next: { id: string; name: string; distance: number } | null;
}

export interface ExploreUiState {
  /** Set while the player is inside the main street's corridor. */
  street: StreetInfo | null;
  phase: ExplorePhase;
  nearest: NearbyOffice | null;
  /** Screen is fading to black for a teleport. */
  fading: boolean;
  view: ExploreView;
}

export interface ExplorePose {
  /** Player feet, world metres. */
  x: number;
  y: number;
  z: number;
  /** Camera orbit yaw / pitch (three.js YXZ; 0 yaw looks toward -z). */
  yaw: number;
  pitch: number;
  /** Body facing, same convention as yaw. */
  heading: number;
  /** Horizontal speed, m/s. */
  speed: number;
}

export interface ExploreInput {
  /** Pressed KeyboardEvent.code values. */
  keys: Set<string>;
  /** Virtual joystick, x = strafe right, y = forward; each in [-1, 1]. */
  stickX: number;
  stickY: number;
  /** Accumulated look deltas in radians, consumed by the player each frame. */
  lookYaw: number;
  lookPitch: number;
  /** One-shot jump request from a touch button. */
  jump: boolean;
}

const FADE_OUT_MS = 260;

export interface ExploreStore {
  pose: ExplorePose;
  input: ExploreInput;
  /** Landmark id waiting to be applied by the player once the screen is dark. */
  pendingTeleport: string | null;
  /** Element that receives pointer lock (the WebGL canvas). */
  lockTarget: HTMLElement | null;
  touch: boolean;
  /** Main street geometry from the manifest; null when the build has none. */
  avenue: AvenueRoute | null;
  /**
   * Walkable surface height at (x, z) from the district BVH, or null while
   * it is still building. Set by the player; markers use it to sit on the
   * ground.
   */
  groundAt: ((x: number, z: number) => number | null) | null;
  getState: () => ExploreUiState;
  subscribe: (listener: () => void) => () => void;
  update: (patch: Partial<ExploreUiState>) => void;
  /** Fade out, move the player to the office, fade back in. */
  teleport: (id: string) => void;
  /** Called by the player after it applied a teleport. */
  teleported: () => void;
  /** Ask for pointer lock (desktop) or just start playing (touch). */
  play: () => Promise<void>;
  release: () => void;
}

export const createExploreStore = (
  touch: boolean,
  avenue: AvenueRoute | null = null
): ExploreStore => {
  let state: ExploreUiState = {
    fading: false,
    nearest: null,
    phase: "start",
    street: null,
    view: "third",
  };

  const listeners = new Set<() => void>();

  const emit = () => {
    for (const listener of listeners) {
      listener();
    }
  };

  const store: ExploreStore = {
    avenue,
    getState: () => state,
    groundAt: null,
    input: {
      jump: false,
      keys: new Set(),
      lookPitch: 0,
      lookYaw: 0,
      stickX: 0,
      stickY: 0,
    },
    lockTarget: null,
    pendingTeleport: null,
    play: async () => {
      const target = store.lockTarget;

      if (touch || !target) {
        store.update({ phase: "playing" });

        return;
      }

      // Chrome refuses a re-lock for ~1 s after Esc; stay paused if so.
      try {
        await target.requestPointerLock();
      } catch {
        store.update({ phase: "paused" });
      }
    },
    pose: { heading: 0, pitch: 0, speed: 0, x: 0, y: 0, yaw: 0, z: 0 },
    release: () => {
      store.input.keys.clear();

      if (document.pointerLockElement) {
        document.exitPointerLock();
      }
    },
    subscribe: (listener) => {
      listeners.add(listener);

      return () => listeners.delete(listener);
    },
    teleport: (id) => {
      store.update({ fading: true });
      window.setTimeout(() => {
        store.pendingTeleport = id;
      }, FADE_OUT_MS);
    },
    teleported: () => {
      store.pendingTeleport = null;
      store.update({ fading: false });
    },
    touch,
    update: (patch) => {
      const next = { ...state, ...patch };

      const unchanged =
        next.phase === state.phase &&
        next.nearest === state.nearest &&
        next.fading === state.fading &&
        next.street === state.street &&
        next.view === state.view;

      if (unchanged) {
        return;
      }

      state = next;
      emit();
    },
  };

  return store;
};

export const useExploreState = (store: ExploreStore): ExploreUiState =>
  useSyncExternalStore(store.subscribe, store.getState, store.getState);

/** Re-renders only when the camera view changes. */
export const useExploreView = (store: ExploreStore): ExploreView => {
  const view = () => store.getState().view;

  return useSyncExternalStore(store.subscribe, view, view);
};
