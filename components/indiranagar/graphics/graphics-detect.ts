import {
  QUALITY_IDS,
  QUALITY_LABELS,
  applyDetected,
  getGraphics,
} from "./graphics-settings";
import type { QualityId } from "./graphics-settings";

// First-load auto-detect. Static signals (WebGL renderer string, device
// memory, cores, mobile) pick a starting preset before the canvas mounts, so a
// weak device never renders a heavy first frame. The frame-time probe in
// graphics-governor.tsx can then only lower it further: the browser caps
// frames at the display rate, so frame time cannot prove headroom for more.
// Low is no longer a low-resolution preset (it renders at about one pixel
// per CSS pixel with a single post pass), so landing on it costs effects and
// shadows, not sharpness.

const SOFTWARE_RENDERER =
  /swiftshader|llvmpipe|softpipe|software|basic render|microsoft basic|lavapipe/iu;

const MOBILE_GPU = /mali|adreno|powervr|videocore|immortalis|xclipse/iu;

const INTEL_INTEGRATED =
  /intel.*(?:hd graphics|uhd|iris|xe graphics|graphics [0-9]+|gma)/iu;

const INTEL_ARC = /intel.*arc/iu;

const AMD_INTEGRATED =
  /radeon(?!.*(?:rx|pro|vii)).*graphics|vega [0-9]+\b|radeon r[0-9]/iu;

const APPLE_GPU = /apple/iu;
const MOBILE_UA = /android|iphone|ipad|ipod|mobile/iu;
const MEMORY_LOW_GB = 2;
const MEMORY_MID_GB = 4;
const MEMORY_STRONG_GB = 8;
const MOBILE_STRONG_MEMORY_GB = 6;
const CORES_LOW = 2;
const CORES_MID = 4;
const CORES_STRONG = 8;

export interface DeviceSignals {
  /** Unmasked WebGL renderer string, "" when the browser hides it. */
  renderer: string;
  /** navigator.deviceMemory in GB (Chromium only, capped at 8). */
  memory: number | null;
  cores: number | null;
  mobile: boolean;
}

export interface DeviceVerdict {
  quality: QualityId;
  software: boolean;
  integrated: boolean;
  reasons: string[];
}

const lower = (a: QualityId, b: QualityId): QualityId =>
  QUALITY_IDS[Math.min(QUALITY_IDS.indexOf(a), QUALITY_IDS.indexOf(b))];

interface Cap {
  quality: QualityId;
  reason: string;
}

/** Memory and CPU threads each cap the preset; fewer means lower. */
const resourceCaps = (memory: number | null, cores: number | null): Cap[] => {
  const caps: Cap[] = [];

  if (memory !== null && memory <= MEMORY_MID_GB) {
    caps.push({
      quality: memory <= MEMORY_LOW_GB ? "low" : "medium",
      reason: `${memory} GB memory`,
    });
  }

  if (cores !== null && cores <= CORES_MID) {
    caps.push({
      quality: cores <= CORES_LOW ? "low" : "medium",
      reason: `${cores} CPU threads`,
    });
  }

  return caps;
};

/**
 * Room for Medium on integrated graphics. Firefox and Safari do not report
 * device memory at all; there eight or more CPU threads is taken as a modern
 * laptop (the start-up probe can still lower it). Chromium's value is capped
 * at 8 GB, so 8 means "8 or more".
 */
const isRoomy = (memory: number | null, cores: number | null) =>
  (cores ?? 0) >= CORES_STRONG &&
  (memory === null || memory >= MEMORY_STRONG_GB);

/** Pure classification of the signals, so it is easy to test. */
export const classifyDevice = (signals: DeviceSignals): DeviceVerdict => {
  const { renderer, memory, cores, mobile } = signals;
  const software = SOFTWARE_RENDERER.test(renderer);

  const integrated =
    !INTEL_ARC.test(renderer) &&
    (INTEL_INTEGRATED.test(renderer) ||
      AMD_INTEGRATED.test(renderer) ||
      MOBILE_GPU.test(renderer));

  const caps: Cap[] = [];

  if (software) {
    caps.push({ quality: "low", reason: "software renderer" });
  } else if (integrated) {
    caps.push({
      quality: isRoomy(memory, cores) ? "medium" : "low",
      reason: "integrated graphics",
    });
  }

  if (mobile) {
    const strong =
      (cores ?? 0) >= CORES_STRONG && (memory ?? 0) >= MOBILE_STRONG_MEMORY_GB;

    caps.push({ quality: strong ? "medium" : "low", reason: "mobile device" });
  }

  caps.push(...resourceCaps(memory, cores));

  if (APPLE_GPU.test(renderer) && caps.length === 0) {
    caps.push({ quality: "high", reason: "Apple GPU" });
  }

  let quality: QualityId = "high";

  for (const cap of caps) {
    quality = lower(quality, cap.quality);
  }

  return {
    integrated,
    quality,
    reasons: caps.map(({ reason }) => reason),
    software,
  };
};

/** Reads the unmasked renderer from a throwaway context (then releases it). */
const readRenderer = (): string => {
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");

    if (!gl) {
      return "";
    }

    const info = gl.getExtension("WEBGL_debug_renderer_info");

    const renderer = String(
      gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
    );

    gl.getExtension("WEBGL_lose_context")?.loseContext();

    return renderer;
  } catch {
    return "";
  }
};

export const readDeviceSignals = (): DeviceSignals => {
  const nav: Navigator & { deviceMemory?: number } = navigator;
  const coarse = window.matchMedia("(pointer: coarse)").matches;

  return {
    cores: nav.hardwareConcurrency > 0 ? nav.hardwareConcurrency : null,
    memory: nav.deviceMemory ?? null,
    mobile: MOBILE_UA.test(nav.userAgent) || (coarse && nav.maxTouchPoints > 1),
    renderer: readRenderer(),
  };
};

let ran = false;
let pendingMessage: string | null = null;

/** The one-time "set for this device" message, once; null after that. */
export const takeDetectionMessage = (): string | null => {
  const message = pendingMessage;
  pendingMessage = null;

  return message;
};

/** True when this page load picked the preset itself (no stored choice). */
export const didDetectThisVisit = (): boolean => ran;

/**
 * Applies the static verdict once per page when nothing is stored. When the
 * device is put below High, a one-line message waits in takeDetectionMessage.
 */
export const runStaticDetection = (): void => {
  if (ran || getGraphics().decided) {
    return;
  }

  ran = true;
  const verdict = classifyDevice(readDeviceSignals());

  const note = verdict.reasons.length
    ? `Auto-detected from ${verdict.reasons.join(", ")}.`
    : "Auto-detected from this device.";

  applyDetected(verdict.quality, note);

  if (verdict.quality !== "high") {
    pendingMessage = `Graphics set to ${QUALITY_LABELS[verdict.quality]} for this device. Change it in the pause menu.`;
  }
};
