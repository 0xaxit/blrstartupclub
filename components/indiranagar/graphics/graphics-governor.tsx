"use client";

import { useProgress } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useRef, useState } from "react";

import { DEV_HOOKS } from "../dev-hooks";
import { GpuTimer } from "./gpu-timer";
import { didDetectThisVisit } from "./graphics-detect";
import {
  DPR_HARD_FLOOR,
  QUALITY_LABELS,
  SHED_LEVELS,
  applyDetected,
  exposeGraphicsForTests,
  getGraphics,
  markDecided,
  notifyGraphics,
  presetDpr,
  reportGovernor,
  setGraphicsTuning,
  stepGraphicsDown,
} from "./graphics-settings";
import type { GovernorReport, QualityId } from "./graphics-settings";

// Keeps the game smooth without making it blurry. Every frame is measured
// three ways: the interval between frames, the main-thread time of the frame
// loop (every useFrame callback plus the composer's render calls), and, where
// the browser has EXT_disjoint_timer_query_webgl2, the GPU time of the frame.
// Once a second the window of frames is classified:
//  - GPU bound (GPU time fills the frame, or without a GPU timer the frame
//    loop leaves most of the interval idle): lower the pixel ratio a notch,
//    never under the preset's floor (0.85 on Low; 0.75 only when very GPU
//    bound), then check that it helped. If it did not, put it back and stop
//    trying for a while (30 s, doubling): the bottleneck is elsewhere.
//  - Unknown (no GPU timer, busy frame loop): the same resolution trial, as
//    an experiment; a failed trial sends the next slow window to shedding.
//  - CPU bound (GPU timer shows the GPU idle part of the frame): shed
//    CPU-side work (traffic, wind particles, character animation rate,
//    shadow cadence) and leave the pixels alone.
//  - Comfortable for a few seconds: give resolution back first, then the
//    shed work, checking each step so it cannot oscillate.
// If frames stay under SAFETY_FPS with everything already shed, the preset
// steps down one notch for this session only (never stored).
// On a first visit a two-second probe also classifies the device and may
// lower the preset static detection chose.
// Frames while assets stream in are ignored (parsing a GLB is not the GPU's
// fault), except after LOADING_PATIENCE seconds.

const PRE_PRIORITY = -1000;
const MS_PER_SECOND = 1000;
const WINDOW_SECONDS = 1;
const WINDOW_MIN_FRAMES = 8;

/** A frame longer than this is a hidden tab or a debugger pause. */
const STALL_MS = 250;
const LOADING_PATIENCE = 15;

const SLOW_MS = MS_PER_SECOND / 45;
const SAFETY_MS = MS_PER_SECOND / 28;
const SAFETY_SECONDS = 4;
const VERY_GPU_BOUND_MS = MS_PER_SECOND / 30;

/** GPU time at or above this share of the interval means GPU bound. */
const GPU_BOUND_SHARE = 0.75;

/** Without a GPU timer: a frame loop this idle while slow is GPU bound. */
const CPU_IDLE_SHARE = 0.5;
const DEFAULT_REFRESH_MS = MS_PER_SECOND / 60;
const MIN_REFRESH_MS = MS_PER_SECOND / 165;

/** Comfortable: within this factor of the display's frame interval. */
const CALM_FACTOR = 1.2;
const CALM_GPU_SHARE = 0.7;

const SLOW_WINDOWS_TO_ACT = 2;
const CALM_WINDOWS_TO_ACT = 3;

/** Up steps add this much pixel ratio; down steps scale by DPR_DOWN. */
const DPR_STEP = 0.1;

/** About a fifth fewer pixels per down step. */
const DPR_DOWN = 0.9;
const DPR_EPSILON = 0.01;

/**
 * A down step must cut the frame interval by at least this share of the
 * pixels it removed (a GPU-bound frame scales roughly with pixel count).
 */
const MIN_GAIN_PER_PIXEL = 0.35;

/** An up step that makes frames this much slower is undone. */
const MAX_LOSS = 0.1;

/** After a useless DPR step, wait this long (doubling each time) to retry. */
const USELESS_DPR_COOLDOWN = 30;
const USELESS_DPR_COOLDOWN_MAX = 240;
const UP_BACKOFF_START = 8;
const UP_BACKOFF_MAX = 120;

/** After a change, let buffers resize and shaders settle before judging. */
const SETTLE_SECONDS = 0.75;
const QUALITY_SETTLE_SECONDS = 4;

const PROBE_SECONDS = 2;
const PROBE_MIN_FRAMES = 20;
const PROBE_SKIP_FRAMES = 8;
const PROBE_SLOW_MS = 45;
const PROBE_MEDIOCRE_MS = 28;
const SAFETY_TOAST = "Lowered graphics to keep it smooth.";

const BOUND_NOTES: Record<Bound, string> = {
  cpu: " (CPU-bound)",
  gpu: " (graphics-bound)",
  unknown: "",
};

interface Samples {
  intervals: number[];
  cpus: number[];
  gpus: number[];
  time: number;
}

interface FrameStats {
  intervalMs: number;
  cpuMs: number;
  gpuMs: number | null;
}

/**
 * "unknown": no GPU timer and the frame loop is busy. Chromium's main thread
 * blocks inside WebGL calls once the GPU falls behind, so a busy loop does
 * not prove the CPU is the bottleneck; the governor then finds out by trying
 * a resolution step and undoing it if it did not help.
 */
type Bound = "cpu" | "gpu" | "unknown";

interface Trial {
  kind: "dpr-down" | "dpr-up" | "shed-down";
  beforeMs: number;
  dpr: number | null;
  shed: number;
}

interface Control {
  age: number;
  settle: number;
  lowFor: number;
  slow: number;
  calm: number;
  dprCooldown: number;
  dprBackoff: number;
  upCooldown: number;
  upBackoff: number;
  refreshMs: number;
  trial: Trial | null;
  /** GPU bound with the pixel ratio already at its floor. */
  gpuAtFloor: boolean;
}

const emptySamples = (): Samples => ({
  cpus: [],
  gpus: [],
  intervals: [],
  time: 0,
});

const median = (values: number[]): number => {
  const sorted = values.toSorted((a, b) => a - b);

  return sorted[Math.floor(sorted.length / 2)] ?? 0;
};

const summarize = (samples: Samples): FrameStats => ({
  cpuMs: median(samples.cpus),
  gpuMs: samples.gpus.length ? median(samples.gpus) : null,
  intervalMs: median(samples.intervals),
});

/** Which side of the frame is the bottleneck. */
const boundOf = ({ intervalMs, cpuMs, gpuMs }: FrameStats): Bound => {
  if (gpuMs !== null) {
    return gpuMs >= GPU_BOUND_SHARE * intervalMs ? "gpu" : "cpu";
  }

  return cpuMs < CPU_IDLE_SHARE * intervalMs ? "gpu" : "unknown";
};

const isVeryGpuBound = (stats: FrameStats): boolean =>
  stats.gpuMs === null
    ? stats.intervalMs > VERY_GPU_BOUND_MS &&
      stats.cpuMs < CPU_IDLE_SHARE * CPU_IDLE_SHARE * stats.intervalMs
    : stats.gpuMs > VERY_GPU_BOUND_MS;

const snapDpr = (value: number): number => Math.round(value * 20) / 20;

const probeTarget = (
  stats: FrameStats,
  quality: QualityId
): QualityId | null => {
  const ms = stats.intervalMs;

  if (ms > PROBE_SLOW_MS && quality !== "low") {
    return "low";
  }

  // A CPU-bound machine at a mediocre rate keeps its preset: the governor
  // sheds CPU work at run time, and fewer effects would not help it.
  const gpuBound = boundOf(stats) === "gpu";

  if (
    gpuBound &&
    ms > PROBE_MEDIOCRE_MS &&
    (quality === "high" || quality === "ultra")
  ) {
    return "medium";
  }

  return null;
};

const newControl = (): Control => ({
  age: 0,
  calm: 0,
  dprBackoff: USELESS_DPR_COOLDOWN,
  dprCooldown: 0,
  gpuAtFloor: false,
  lowFor: 0,
  refreshMs: DEFAULT_REFRESH_MS,
  settle: 0,
  slow: 0,
  trial: null,
  upBackoff: UP_BACKOFF_START,
  upCooldown: 0,
});

const currentDpr = (): number => {
  const { quality, tuning } = getGraphics();

  return tuning.dpr ?? presetDpr(quality);
};

/** Lowers the pixel ratio a notch; false when already at the floor. */
const lowerDpr = (control: Control, stats: FrameStats): boolean => {
  const { profile } = getGraphics();

  const floor = isVeryGpuBound(stats)
    ? Math.min(profile.dprFloor, DPR_HARD_FLOOR)
    : profile.dprFloor;

  const now = currentDpr();

  if (now - DPR_EPSILON <= floor) {
    return false;
  }

  const { tuning } = getGraphics();
  control.trial = {
    beforeMs: stats.intervalMs,
    dpr: tuning.dpr,
    kind: "dpr-down",
    shed: tuning.shed,
  };
  setGraphicsTuning({ dpr: Math.max(floor, snapDpr(now * DPR_DOWN)) });

  return true;
};

/** Gives back resolution first, then shed work. False when nothing is left. */
const stepUp = (control: Control, stats: FrameStats): boolean => {
  const { quality, tuning } = getGraphics();

  const trial = {
    beforeMs: stats.intervalMs,
    dpr: tuning.dpr,
    shed: tuning.shed,
  };

  if (tuning.dpr !== null) {
    const target = presetDpr(quality);
    const next = snapDpr(tuning.dpr + DPR_STEP);
    control.trial = { ...trial, kind: "dpr-up" };
    setGraphicsTuning({ dpr: next >= target - DPR_EPSILON ? null : next });

    return true;
  }

  if (tuning.shed > 0) {
    control.trial = { ...trial, kind: "shed-down" };
    setGraphicsTuning({ shed: tuning.shed - 1 });

    return true;
  }

  return false;
};

/** Judges the last change against the window before it. */
const judgeTrial = (control: Control, trial: Trial, stats: FrameStats) => {
  control.trial = null;

  if (trial.kind === "dpr-down") {
    const before = trial.dpr ?? presetDpr(getGraphics().quality);
    const after = currentDpr();
    const removed = 1 - (after * after) / (before * before);

    if (
      stats.intervalMs >
      trial.beforeMs * (1 - MIN_GAIN_PER_PIXEL * removed)
    ) {
      // Fewer pixels did not help: the frame is bound elsewhere.
      setGraphicsTuning({ dpr: trial.dpr });
      control.dprCooldown = control.dprBackoff;
      control.dprBackoff = Math.min(
        control.dprBackoff * 2,
        USELESS_DPR_COOLDOWN_MAX
      );
      control.settle = SETTLE_SECONDS;
    }

    return;
  }

  const worse =
    stats.intervalMs > Math.max(trial.beforeMs * (1 + MAX_LOSS), SLOW_MS);

  if (worse) {
    setGraphicsTuning({ dpr: trial.dpr, shed: trial.shed });
    control.upCooldown = control.upBackoff;
    control.upBackoff = Math.min(control.upBackoff * 2, UP_BACKOFF_MAX);
    control.settle = SETTLE_SECONDS;
  } else {
    control.upCooldown = SETTLE_SECONDS;
  }
};

const onSlow = (control: Control, stats: FrameStats, bound: Bound): string => {
  control.calm = 0;
  control.slow += 1;

  if (control.slow < SLOW_WINDOWS_TO_ACT) {
    return "watching";
  }

  control.slow = 0;

  if (bound !== "cpu" && control.dprCooldown <= 0) {
    if (lowerDpr(control, stats)) {
      control.settle = SETTLE_SECONDS;

      return "lower resolution";
    }

    if (bound === "gpu") {
      // Shedding CPU work cannot help a GPU-bound frame; the safety net
      // takes over from here.
      control.gpuAtFloor = true;

      return "gpu at floor";
    }
  }

  const { shed } = getGraphics().tuning;

  if (shed < SHED_LEVELS.length - 1) {
    setGraphicsTuning({ shed: shed + 1 });
    control.settle = SETTLE_SECONDS;

    return "shed cpu work";
  }

  return "at limit";
};

const onCalm = (control: Control, stats: FrameStats): string => {
  control.slow = 0;
  control.calm += 1;

  if (control.calm < CALM_WINDOWS_TO_ACT || control.upCooldown > 0) {
    return "calm";
  }

  control.calm = 0;

  if (stepUp(control, stats)) {
    control.settle = SETTLE_SECONDS;

    return "step up";
  }

  return "calm";
};

/** The once-a-second decision. Returns what it did, for the dev report. */
const decide = (control: Control, stats: FrameStats): string => {
  control.refreshMs = Math.max(
    MIN_REFRESH_MS,
    Math.min(control.refreshMs, stats.intervalMs)
  );
  control.dprCooldown -= WINDOW_SECONDS;
  control.upCooldown -= WINDOW_SECONDS;
  control.lowFor =
    stats.intervalMs > SAFETY_MS ? control.lowFor + WINDOW_SECONDS : 0;

  const { trial } = control;

  if (trial) {
    judgeTrial(control, trial, stats);

    return `judged ${trial.kind}`;
  }

  const bound = boundOf(stats);
  const shedMaxed = getGraphics().tuning.shed >= SHED_LEVELS.length - 1;

  if (bound !== "gpu") {
    control.gpuAtFloor = false;
  }

  if (control.lowFor >= SAFETY_SECONDS && (shedMaxed || control.gpuAtFloor)) {
    control.lowFor = 0;

    if (stepGraphicsDown()) {
      notifyGraphics(SAFETY_TOAST);

      return "safety step down";
    }
  }

  if (stats.intervalMs > SLOW_MS) {
    return onSlow(control, stats, bound);
  }

  const calmGpu =
    stats.gpuMs === null || stats.gpuMs < control.refreshMs * CALM_GPU_SHARE;

  if (stats.intervalMs <= control.refreshMs * CALM_FACTOR && calmGpu) {
    return onCalm(control, stats);
  }

  control.slow = 0;
  control.calm = 0;

  return "steady";
};

declare global {
  interface Window {
    /**
     * Profiling hook: set before load to freeze the governor (no tuning, no
     * GPU timer queries) for clean A/B runs. Only read when DEV_HOOKS is on.
     */
    __governorFrozen?: boolean;
  }
}

const governorFrozen = (): boolean =>
  DEV_HOOKS && globalThis.window?.__governorFrozen === true;

export const GraphicsGovernor = ({ active }: { active: boolean }) => {
  const [control] = useState<{ current: Control }>(() => ({
    current: newControl(),
  }));

  const [samples] = useState<{ current: Samples }>(() => ({
    current: emptySamples(),
  }));

  const [probe] = useState(() => ({
    current: { done: false, samples: emptySamples(), seen: 0 },
  }));

  const frame = useRef({ last: 0, start: 0, timing: false });

  // gpu is null when this browser has no GPU timer.
  const timer = useRef<{ gpu: GpuTimer | null; looked: boolean }>({
    gpu: null,
    looked: false,
  });

  const lastQuality = useRef(getGraphics().quality);

  useEffect(() => exposeGraphicsForTests(), []);
  useEffect(
    () => () => {
      timer.current.gpu?.dispose();
      timer.current = { gpu: null, looked: false };
    },
    []
  );

  const finishProbe = () => {
    probe.current.done = true;
    const collected = probe.current.samples;
    const stats = summarize(collected);
    const { quality, source } = getGraphics();

    const target =
      source === "detected" && collected.intervals.length >= PROBE_MIN_FRAMES
        ? probeTarget(stats, quality)
        : null;

    if (!target) {
      markDecided();

      return;
    }

    const bound = BOUND_NOTES[boundOf(stats)];
    applyDetected(
      target,
      `Auto-detected: frames took ${Math.round(stats.intervalMs)} ms${bound} in the start-up test.`
    );
    notifyGraphics(
      `Graphics set to ${QUALITY_LABELS[target]} to keep it smooth.`
    );
  };

  /** Adds one finished frame to the probe or the current stats. */
  const record = (intervalMs: number, cpuMs: number, delta: number) => {
    const state = control.current;
    const first = probe.current;

    if (!first.done && didDetectThisVisit()) {
      first.seen += 1;
      first.samples.time += delta;

      if (first.seen > PROBE_SKIP_FRAMES) {
        first.samples.intervals.push(intervalMs);
        first.samples.cpus.push(cpuMs);
      }

      if (first.samples.time >= PROBE_SECONDS) {
        finishProbe();
        state.settle = QUALITY_SETTLE_SECONDS;
      }

      return;
    }

    first.done = true;

    if (state.settle > 0) {
      state.settle -= delta;
      samples.current = emptySamples();

      return;
    }

    const meter = samples.current;
    meter.intervals.push(intervalMs);
    meter.cpus.push(cpuMs);
    meter.time += delta;

    if (
      meter.time < WINDOW_SECONDS ||
      meter.intervals.length < WINDOW_MIN_FRAMES
    ) {
      return;
    }

    samples.current = emptySamples();
    const stats = summarize(meter);
    const action = decide(state, stats);

    const report: GovernorReport = {
      action,
      bound: boundOf(stats),
      cpuMs: stats.cpuMs,
      gpuMs: stats.gpuMs,
      intervalMs: stats.intervalMs,
    };

    reportGovernor(report);
  };

  // Runs first in every frame: closes out the previous frame's numbers and
  // starts timing this one. A microtask queued here runs as soon as the
  // frame loop's rAF callback returns, i.e. after the composer has rendered,
  // without taking a render priority (which would take over rendering).
  useFrame(({ gl }, delta) => {
    const now = performance.now();
    const times = frame.current;
    const intervalMs = times.last ? now - times.last : 0;
    times.last = now;
    const state = control.current;

    if (governorFrozen()) {
      return;
    }

    if (!timer.current.looked) {
      timer.current = { gpu: GpuTimer.create(gl.getContext()), looked: true };
    }

    const gpuTimer = timer.current.gpu;
    gpuTimer?.poll((ms) => {
      samples.current.gpus.push(ms);
      probe.current.samples.gpus.push(ms);
    });

    if (!active || intervalMs <= 0) {
      return;
    }

    state.age += delta;

    const loading =
      useProgress.getState().active && state.age < LOADING_PATIENCE;

    if (intervalMs > STALL_MS || loading) {
      samples.current = emptySamples();
      state.lowFor = 0;

      return;
    }

    const { quality } = getGraphics();

    if (quality !== lastQuality.current) {
      lastQuality.current = quality;
      Object.assign(state, newControl(), {
        age: state.age,
        settle: QUALITY_SETTLE_SECONDS,
      });
      samples.current = emptySamples();
    }

    times.start = now;
    times.timing = gpuTimer?.begin() ?? false;
    queueMicrotask(() => {
      const cpuMs = performance.now() - times.start;

      if (times.timing) {
        gpuTimer?.end();
        times.timing = false;
      }

      record(intervalMs, cpuMs, delta);
    });
  }, PRE_PRIORITY);

  return null;
};
