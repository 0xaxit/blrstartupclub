"use client";

import { useSyncExternalStore } from "react";

import { DEV_HOOKS } from "../dev-hooks";

// This module is the I/O boundary for the stored settings, so it has to
// inspect raw JSON; the anti-slop rules below target code past that boundary.
/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/require-safety-comment-for-type-assertion */

// Graphics settings for the map and the game: a quality preset (what is drawn
// and how sharply) and a render distance (how far the world is kept alive),
// persisted per browser. One module singleton, same pattern as game-store:
// per-frame code calls `getGraphics()` (a stable object that is replaced only
// when a setting changes), React code uses `useGraphics()`.
//
// Nothing here touches three.js; the systems that obey the settings read
// `profile` and `range` and decide for themselves what to do with them.

export const QUALITY_IDS = ["low", "medium", "high", "ultra"] as const;

export type QualityId = (typeof QUALITY_IDS)[number];

export const DISTANCE_IDS = ["near", "medium", "far", "max"] as const;

export type DistanceId = (typeof DISTANCE_IDS)[number];

export interface QualityProfile {
  /**
   * Canvas pixel-ratio range; the device ratio is clamped into it. While the
   * governor is scaling resolution this is [scale, scale].
   */
  dpr: [number, number];
  /** Floor the governor may lower the pixel ratio to when GPU bound. */
  dprFloor: number;
  shadows: boolean;
  /** Shadow map edge in pixels, Map (whole plate) and Explore (near player). */
  shadowMap: number;
  shadowExplore: number;
  /** Re-render the shadow map every Nth frame (1 = every frame). */
  shadowCadence: number;
  /**
   * Post-processing composer. Off (Low): the scene renders straight to the
   * canvas with the renderer's own tone mapping: no HDR scene buffer, no
   * full-screen pass, no AA, grade or vignette.
   */
  postprocessing: boolean;
  /** Map view: draw small props (people, two-wheelers) at overview zoom. */
  mapSmallProps: boolean;
  /**
   * Map view: one detail level per instanced source (the one most of its
   * instances use), so each source is a single draw call.
   */
  mapSingleLevel: boolean;
  /** Ambient occlusion pass; null drops it. */
  ao: "performance" | "low" | "medium" | "high" | null;
  /** Run the AO at half resolution (depth-aware upsampled). */
  aoHalfRes: boolean;
  /**
   * Light sharpen in the one-pass resolve (presets without MSAA), 0 to 0.5.
   * It wins back texture detail when rendering under the device ratio.
   */
  sharpen: number;
  /** Kuwahara brush-stroke filter (Map, Ghibli style). */
  painterly: boolean;
  /** Ink outlines (Ghibli style). */
  ink: boolean;
  /** Miniature tilt-shift blur (Map). */
  tiltShift: boolean;
  vignette: boolean;
  /** Temporal stability pass. */
  temporal: boolean;
  /**
   * MSAA samples on the post composer. 0 = no MSAA: the frame is tone mapped
   * and FXAA'd in one resolve pass instead.
   */
  msaa: number;
  /** Share of the wind particles (leaves, petals, dust), 0..1. */
  windParticles: number;
  /** Multiplier on vehicle and pedestrian counts. */
  traffic: number;
  /** Animate characters every Nth frame (1 = every frame). */
  characterStep: number;
  /** Preload every character model on the picker (off: only the pick). */
  preloadCharacters: boolean;
  /** Audio buffers decoded per batch while warming. */
  audioBatch: number;
}

interface DistanceProfile {
  /** Explore fog start and end, metres. */
  fogNear: number;
  fogFar: number;
  /** Explore camera far plane, metres. */
  cameraFar: number;
  /** Multiplier on the instance-chunk culling radii. */
  chunkScale: number;
  /** Explore: load landmark and hotspot GLBs within this many metres. */
  landmarkLoad: number;
  /** Multiplier on traffic and pedestrian spawn, draw and despawn radii. */
  traffic: number;
  /** Multiplier on the wind particle and tree-sway radii. */
  wind: number;
  /** Metres within which temples, stalls, stations and stops sound. */
  audio: number;
}

export const QUALITY_LABELS: Record<QualityId, string> = {
  high: "High",
  low: "Low",
  medium: "Medium",
  ultra: "Ultra",
};

export const DISTANCE_LABELS: Record<DistanceId, string> = {
  far: "Far",
  max: "Max",
  medium: "Medium",
  near: "Near",
};

// No preset renders under ~0.85 pixels per CSS pixel: the game is CPU and
// draw-call bound on most machines, so fewer pixels buys little and costs a
// lot of sharpness. Low saves on passes and draw calls instead: no
// post-processing at all (straight to the canvas, renderer tone mapping), no
// shadows, fewer traffic bodies and no wind particles, and on the map one
// draw per instanced prop source with the small props culled at overview
// zoom (scripts/bench measures each preset). Medium adds shadows, half-res AO
// and ink; High and Ultra keep the full look (MSAA, full AO, Kuwahara,
// temporal stability).
const QUALITY_PROFILES: Record<QualityId, QualityProfile> = {
  high: {
    ao: "medium",
    aoHalfRes: false,
    audioBatch: 3,
    characterStep: 1,
    dpr: [1, 1.75],
    dprFloor: 1,
    ink: true,
    mapSingleLevel: false,
    mapSmallProps: true,
    msaa: 4,
    painterly: true,
    postprocessing: true,
    preloadCharacters: true,
    shadowCadence: 1,
    shadowExplore: 2048,
    shadowMap: 4096,
    shadows: true,
    sharpen: 0,
    temporal: true,
    tiltShift: true,
    traffic: 1,
    vignette: true,
    windParticles: 1,
  },
  low: {
    ao: null,
    aoHalfRes: true,
    audioBatch: 1,
    characterStep: 2,
    dpr: [0.85, 1],
    dprFloor: 0.85,
    ink: false,
    mapSingleLevel: true,
    mapSmallProps: false,
    msaa: 0,
    painterly: false,
    postprocessing: false,
    preloadCharacters: false,
    shadowCadence: 2,
    shadowExplore: 1024,
    shadowMap: 1024,
    shadows: false,
    sharpen: 0,
    temporal: false,
    tiltShift: false,
    traffic: 0.3,
    vignette: false,
    windParticles: 0,
  },
  medium: {
    ao: "performance",
    aoHalfRes: true,
    audioBatch: 2,
    characterStep: 1,
    dpr: [1, 1.25],
    dprFloor: 0.85,
    ink: true,
    mapSingleLevel: false,
    mapSmallProps: true,
    msaa: 0,
    painterly: false,
    postprocessing: true,
    preloadCharacters: false,
    shadowCadence: 1,
    shadowExplore: 1024,
    shadowMap: 2048,
    shadows: true,
    sharpen: 0.2,
    temporal: false,
    tiltShift: true,
    traffic: 0.7,
    vignette: true,
    windParticles: 0.6,
  },
  ultra: {
    ao: "high",
    aoHalfRes: false,
    audioBatch: 4,
    characterStep: 1,
    dpr: [1.25, 2],
    dprFloor: 1,
    ink: true,
    mapSingleLevel: false,
    mapSmallProps: true,
    msaa: 4,
    painterly: true,
    postprocessing: true,
    preloadCharacters: true,
    shadowCadence: 1,
    shadowExplore: 4096,
    shadowMap: 4096,
    shadows: true,
    sharpen: 0,
    temporal: true,
    tiltShift: true,
    traffic: 1.2,
    vignette: true,
    windParticles: 1,
  },
};

/** Absolute pixel-ratio floor, only when frames are heavily GPU bound. */
export const DPR_HARD_FLOOR = 0.75;

/**
 * Runtime load shedding for CPU-bound frames, lightest first. Level 0 is the
 * preset as chosen. Each level scales the CPU-side features the frame loop
 * pays for every frame; none of them touches resolution.
 */
interface ShedLevel {
  traffic: number;
  windParticles: number;
  characterStep: number;
  shadowCadence: number;
}

export const SHED_LEVELS: readonly ShedLevel[] = [
  { characterStep: 1, shadowCadence: 1, traffic: 1, windParticles: 1 },
  { characterStep: 1, shadowCadence: 2, traffic: 0.75, windParticles: 0.6 },
  { characterStep: 2, shadowCadence: 3, traffic: 0.5, windParticles: 0.3 },
];

/** What the governor has changed this session (never stored). */
export interface GraphicsTuning {
  /** Pixel ratio the governor is holding, or null for the preset's range. */
  dpr: number | null;
  /** Index into SHED_LEVELS. */
  shed: number;
}

const NO_TUNING: GraphicsTuning = { dpr: null, shed: 0 };

const tuneProfile = (
  base: QualityProfile,
  tuning: GraphicsTuning
): QualityProfile => {
  if (tuning.dpr === null && tuning.shed === 0) {
    return base;
  }

  const shed = SHED_LEVELS[tuning.shed] ?? SHED_LEVELS[0];

  return {
    ...base,
    characterStep: Math.max(base.characterStep, shed.characterStep),
    dpr: tuning.dpr === null ? base.dpr : [tuning.dpr, tuning.dpr],
    shadowCadence: Math.max(base.shadowCadence, shed.shadowCadence),
    traffic: base.traffic * shed.traffic,
    windParticles: base.windParticles * shed.windParticles,
  };
};

/** The pixel ratio a preset starts at on this display. */
export const presetDpr = (quality: QualityId): number => {
  const device = globalThis.devicePixelRatio || 1;
  const [min, max] = QUALITY_PROFILES[quality].dpr;

  return Math.min(Math.max(device, min), max);
};

const DISTANCE_PROFILES: Record<DistanceId, DistanceProfile> = {
  far: {
    audio: 500,
    cameraFar: 720,
    chunkScale: 1,
    fogFar: 560,
    fogNear: 70,
    landmarkLoad: 800,
    traffic: 1,
    wind: 1,
  },
  max: {
    audio: Number.POSITIVE_INFINITY,
    cameraFar: 1200,
    chunkScale: 1.6,
    fogFar: 900,
    fogNear: 100,
    landmarkLoad: 1400,
    traffic: 1.25,
    wind: 1.2,
  },
  medium: {
    audio: 250,
    cameraFar: 460,
    chunkScale: 0.6,
    fogFar: 340,
    fogNear: 50,
    landmarkLoad: 450,
    traffic: 0.8,
    wind: 0.8,
  },
  near: {
    audio: 120,
    cameraFar: 280,
    chunkScale: 0.35,
    fogFar: 200,
    fogNear: 30,
    landmarkLoad: 250,
    traffic: 0.55,
    wind: 0.6,
  },
};

/** The render distance each preset starts with. */
const DEFAULT_DISTANCE: Record<QualityId, DistanceId> = {
  high: "far",
  low: "near",
  medium: "medium",
  ultra: "max",
};

/** Why the current values are what they are. */
type GraphicsSource = "default" | "detected" | "user" | "safety";

interface GraphicsToast {
  id: number;
  message: string;
}

export interface GraphicsSnapshot {
  quality: QualityId;
  distance: DistanceId;
  profile: QualityProfile;
  range: DistanceProfile;
  source: GraphicsSource;
  /** True when a stored choice (or a finished detection) means no probing. */
  decided: boolean;
  /** One line on why auto-detect picked this, for the settings panel. */
  note: string | null;
  toast: GraphicsToast | null;
  /** The governor's live adjustments, already folded into `profile`. */
  tuning: GraphicsTuning;
}

// localStorage can throw or be empty (private windows, blocked storage), so
// every access is wrapped and the page works without it.
const STORAGE_KEY = "indiranagar.graphics.v1";
const FALLBACK_QUALITY: QualityId = "medium";

const isQuality = (value: string | undefined): value is QualityId =>
  QUALITY_IDS.some((id) => id === value);

const isDistance = (value: string | undefined): value is DistanceId =>
  DISTANCE_IDS.some((id) => id === value);

interface Stored {
  quality: QualityId;
  distance: DistanceId;
  source: GraphicsSource;
}

const readStored = (): Stored | null => {
  try {
    const raw = globalThis.localStorage?.getItem(STORAGE_KEY);

    if (!raw) {
      return null;
    }

    const parsed: unknown = JSON.parse(raw);

    if (typeof parsed !== "object" || parsed === null) {
      return null;
    }

    const { quality, distance, source } = parsed as {
      quality?: string;
      distance?: string;
      source?: string;
    };

    if (!(isQuality(quality) && isDistance(distance))) {
      return null;
    }

    return {
      distance,
      quality,
      source: source === "user" ? "user" : "detected",
    };
  } catch {
    return null;
  }
};

const writeStored = (stored: Stored): void => {
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify(stored));
  } catch {
    // Storage unavailable: settings last for this page view only.
  }
};

interface SnapshotParts {
  quality: QualityId;
  distance: DistanceId;
  source: GraphicsSource;
  decided: boolean;
  note: string | null;
  toast: GraphicsToast | null;
  tuning: GraphicsTuning;
}

const build = (parts: SnapshotParts): GraphicsSnapshot => ({
  ...parts,
  profile: tuneProfile(QUALITY_PROFILES[parts.quality], parts.tuning),
  range: DISTANCE_PROFILES[parts.distance],
});

const partsOf = (snapshot: GraphicsSnapshot): SnapshotParts => ({
  decided: snapshot.decided,
  distance: snapshot.distance,
  note: snapshot.note,
  quality: snapshot.quality,
  source: snapshot.source,
  toast: snapshot.toast,
  tuning: snapshot.tuning,
});

let current: GraphicsSnapshot | null = null;

/**
 * The preset the player (or detection) chose, which is what gets stored. A
 * safety step-down changes the live preset for this session only.
 */
let chosen: QualityId | null = null;
let toastId = 0;
const listeners = new Set<() => void>();

const initial = (): GraphicsSnapshot => {
  const stored = readStored();
  const quality = stored?.quality ?? FALLBACK_QUALITY;
  chosen = quality;

  return build({
    decided: stored !== null,
    distance: stored?.distance ?? DEFAULT_DISTANCE[quality],
    note: null,
    quality,
    source: stored?.source ?? "default",
    toast: null,
    tuning: NO_TUNING,
  });
};

export const getGraphics = (): GraphicsSnapshot => {
  current ??= initial();

  return current;
};

const update = (changes: Partial<SnapshotParts>, persist: boolean): void => {
  const next = build({ ...partsOf(getGraphics()), ...changes });
  current = next;

  if (persist) {
    writeStored({
      distance: next.distance,
      quality: chosen ?? next.quality,
      source: next.source === "user" ? "user" : "detected",
    });
  }

  for (const listener of listeners) {
    listener();
  }
};

const subscribeGraphics = (listener: () => void): (() => void) => {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
};

/** The player picks a preset; its render distance comes with it. */
export const setQuality = (quality: QualityId): void => {
  const prev = getGraphics();

  if (quality === prev.quality) {
    return;
  }

  chosen = quality;
  update(
    {
      decided: true,
      distance: DEFAULT_DISTANCE[quality],
      quality,
      source: "user",
      toast: null,
      tuning: NO_TUNING,
    },
    true
  );
};

export const setDistance = (distance: DistanceId): void => {
  if (distance === getGraphics().distance) {
    return;
  }

  update({ decided: true, distance, source: "user" }, true);
};

/** Auto-detect (first load only): applies a preset and remembers it. */
export const applyDetected = (quality: QualityId, note: string): void => {
  chosen = quality;
  update(
    {
      decided: true,
      distance: DEFAULT_DISTANCE[quality],
      note,
      quality,
      source: "detected",
      tuning: NO_TUNING,
    },
    true
  );
};

/** Marks detection finished without changing anything (probe found no issue). */
export const markDecided = (): void => {
  if (getGraphics().decided) {
    return;
  }

  update({ decided: true }, true);
};

export const notifyGraphics = (message: string): void => {
  toastId += 1;
  update({ toast: { id: toastId, message } }, false);
};

export const dismissGraphicsToast = (id: number): void => {
  if (getGraphics().toast?.id !== id) {
    return;
  }

  update({ toast: null }, false);
};

/**
 * The governor's runtime adjustments: a held pixel ratio (null returns to
 * the preset's range) and a load-shedding level. Session only, never stored.
 */
export const setGraphicsTuning = (tuning: Partial<GraphicsTuning>): void => {
  const prev = getGraphics().tuning;

  const next: GraphicsTuning = {
    dpr: tuning.dpr === undefined ? prev.dpr : tuning.dpr,
    shed: Math.min(
      Math.max(tuning.shed ?? prev.shed, 0),
      SHED_LEVELS.length - 1
    ),
  };

  if (next.dpr === prev.dpr && next.shed === prev.shed) {
    return;
  }

  update({ tuning: next }, false);
};

/**
 * Runtime safety net: one notch down, never up, for this session only (the
 * stored choice is untouched, so the next visit starts where the player
 * left it). Lowers the preset first (and pulls the distance down to that
 * preset's default if it was set higher); once on Low, it shortens the
 * render distance. False when nothing is left.
 */
export const stepGraphicsDown = (): boolean => {
  const prev = getGraphics();
  const qualityIndex = QUALITY_IDS.indexOf(prev.quality);

  if (qualityIndex > 0) {
    const quality = QUALITY_IDS[qualityIndex - 1];
    const floor = DEFAULT_DISTANCE[quality];

    const distance =
      DISTANCE_IDS.indexOf(prev.distance) > DISTANCE_IDS.indexOf(floor)
        ? floor
        : prev.distance;

    update({ distance, quality, source: "safety", tuning: NO_TUNING }, false);

    return true;
  }

  const distanceIndex = DISTANCE_IDS.indexOf(prev.distance);

  if (distanceIndex > 0) {
    update(
      { distance: DISTANCE_IDS[distanceIndex - 1], source: "safety" },
      false
    );

    return true;
  }

  return false;
};

export const useGraphics = (): GraphicsSnapshot =>
  useSyncExternalStore(subscribeGraphics, getGraphics, getGraphics);

/** What the governor last measured, for the dev hook and headless tests. */
export interface GovernorReport {
  intervalMs: number;
  cpuMs: number;
  gpuMs: number | null;
  bound: "cpu" | "gpu" | "unknown";
  action: string;
}

let governorReport: GovernorReport | null = null;

export const reportGovernor = (report: GovernorReport): void => {
  governorReport = report;
};

declare global {
  interface Window {
    /** Dev-only handle on the graphics settings, for headless tests. */
    __graphics?: {
      get: () => GraphicsSnapshot;
      setQuality: (quality: QualityId) => void;
      setDistance: (distance: DistanceId) => void;
      stepDown: () => boolean;
      tune: (tuning: Partial<GraphicsTuning>) => void;
      governor: () => GovernorReport | null;
    };
  }
}

export const exposeGraphicsForTests = (): (() => void) => {
  if (!DEV_HOOKS) {
    return () => null;
  }

  window.__graphics = {
    get: getGraphics,
    governor: () => governorReport,
    setDistance,
    setQuality,
    stepDown: stepGraphicsDown,
    tune: setGraphicsTuning,
  };

  return () => {
    window.__graphics = undefined;
  };
};
