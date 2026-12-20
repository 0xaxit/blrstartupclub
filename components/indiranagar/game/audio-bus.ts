// Fire-and-forget sound API. Traffic, player, wind and UI call these; the
// audio agent registers the real engine from game/audio/*. Until then (and on
// pages without audio) every call is a silent no-op, so callers never depend
// on audio being present or loaded.

import type { FootstepSurface } from "./game-store";
import type { KannadaLineId } from "./kannada-lines";

export type VehicleKind = "auto" | "car" | "bike" | "bus";

export type AmbientZone = "avenue" | "residential" | "park" | "metro";

export type SoundId =
  | `honk_${VehicleKind}`
  | `engine_${VehicleKind}`
  | `shout_kn_${KannadaLineId}`
  | `footstep_${FootstepSurface}`
  | `ambient_${AmbientZone}`
  | "bus_brake"
  | "tyre_skid"
  | "metro_pass"
  | "wind_leaves"
  | "wind_gust"
  | "door_open"
  | "ui_click"
  | "ui_open"
  | "ui_close";

/** World position, three.js metres (x east, y up, z = -north). */
export interface SoundPosition {
  x: number;
  y: number;
  z: number;
}

export interface OneShotOptions {
  /** Omit for non-positional (UI) sounds. */
  position?: SoundPosition;
  /** 0..1, default 1. */
  volume?: number;
  /** Playback rate, default 1 (pitch shifts with it). */
  rate?: number;
}

export interface LoopOptions {
  position?: SoundPosition;
  /** 0 stops (fades out) the loop. */
  volume: number;
  rate?: number;
}

export interface AudioEngine {
  playOneShot: (id: SoundId, options?: OneShotOptions) => void;
  /**
   * Starts, updates or stops a looping sound. `key` separates several
   * instances of one id (e.g. one engine loop per vehicle); default is the id.
   */
  setLoop: (id: SoundId, options: LoopOptions, key?: string) => void;
  stopAll: () => void;
}

const silentEngine: AudioEngine = {
  playOneShot: () => {
    // No engine registered: stay silent.
  },
  setLoop: () => {
    // No engine registered: stay silent.
  },
  stopAll: () => {
    // No engine registered: stay silent.
  },
};

let engine: AudioEngine = silentEngine;

/** Installs the real engine; returns an unregister function. */
export const registerAudioEngine = (next: AudioEngine): (() => void) => {
  engine = next;

  return () => {
    if (engine === next) {
      engine.stopAll();
      engine = silentEngine;
    }
  };
};

export const playOneShot = (id: SoundId, options?: OneShotOptions) =>
  engine.playOneShot(id, options);

export const setLoop = (id: SoundId, options: LoopOptions, key?: string) =>
  engine.setLoop(id, options, key);

export const stopAllSounds = () => engine.stopAll();

export const shoutSoundId = (line: KannadaLineId): SoundId =>
  `shout_kn_${line}`;
