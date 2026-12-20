import { useSyncExternalStore } from "react";

// This module is the I/O boundary for the stored settings, so it has to
// inspect raw JSON; the anti-slop rules below target code past that boundary.
/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/require-safety-comment-for-type-assertion */

// Master volume and mute, persisted per browser. localStorage can throw or
// be empty (private windows, blocked storage), so every access is wrapped and
// the page works without it.

const STORAGE_KEY = "indiranagar.audio.v1";
const DEFAULT_VOLUME = 0.8;

export interface AudioSettings {
  /** 0..1 */
  volume: number;
  muted: boolean;
}

const clamp01 = (value: number): number => Math.min(1, Math.max(0, value));

const readStored = (): AudioSettings => {
  const fallback: AudioSettings = { muted: false, volume: DEFAULT_VOLUME };

  try {
    const raw = globalThis.localStorage?.getItem(STORAGE_KEY);

    if (!raw) {
      return fallback;
    }

    const parsed: unknown = JSON.parse(raw);

    if (typeof parsed !== "object" || parsed === null) {
      return fallback;
    }

    const { volume, muted } = parsed as { volume?: unknown; muted?: unknown };

    return {
      muted: muted === true,
      volume: typeof volume === "number" ? clamp01(volume) : DEFAULT_VOLUME,
    };
  } catch {
    return fallback;
  }
};

const writeStored = (settings: AudioSettings): void => {
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Storage unavailable: settings last for this page view only.
  }
};

let current: AudioSettings | null = null;
const listeners = new Set<() => void>();

export const getAudioSettings = (): AudioSettings => {
  current ??= readStored();

  return current;
};

const setSettings = (next: AudioSettings): void => {
  const prev = getAudioSettings();

  if (prev.muted === next.muted && prev.volume === next.volume) {
    return;
  }

  current = next;
  writeStored(next);

  for (const listener of listeners) {
    listener();
  }
};

export const subscribeAudioSettings = (listener: () => void): (() => void) => {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
};

export const setAudioVolume = (volume: number): void => {
  setSettings({ ...getAudioSettings(), volume: clamp01(volume) });
};

export const setAudioMuted = (muted: boolean): void => {
  setSettings({ ...getAudioSettings(), muted });
};

export const toggleAudioMuted = (): void => {
  setAudioMuted(!getAudioSettings().muted);
};

const SERVER_SETTINGS: AudioSettings = {
  muted: false,
  volume: DEFAULT_VOLUME,
};

export const useAudioSettings = (): AudioSettings =>
  useSyncExternalStore(
    subscribeAudioSettings,
    getAudioSettings,
    () => SERVER_SETTINGS
  );
