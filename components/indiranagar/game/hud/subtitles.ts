"use client";

import { useSyncExternalStore } from "react";

// Subtitle channel for the game HUD. Traffic (Kannada shouts) and anything
// else that speaks calls showSubtitle(); GameHud renders the latest line at
// the bottom of the screen until it expires. Safe to call from useFrame.

export interface SubtitleLine {
  /** Kannada script (or the original language). */
  kannada: string;
  /** English gloss, shown under it. */
  english: string;
  /** Optional romanisation. */
  translit?: string;
  /** Who is speaking, e.g. "Auto driver". */
  speaker?: string;
}

export interface Subtitle extends SubtitleLine {
  id: number;
}

const DEFAULT_DURATION_MS = 3200;

let current: Subtitle | null = null;
let nextId = 1;
let timer = 0;
const listeners = new Set<() => void>();

const emit = () => {
  for (const listener of listeners) {
    listener();
  }
};

/** Shows a line (replacing the previous one) for `durationMs`. */
export const showSubtitle = (
  line: SubtitleLine,
  durationMs = DEFAULT_DURATION_MS
) => {
  current = { ...line, id: nextId };
  nextId += 1;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    current = null;
    emit();
  }, durationMs);
  emit();
};

export const clearSubtitle = () => {
  window.clearTimeout(timer);

  if (current) {
    current = null;
    emit();
  }
};

const subscribe = (listener: () => void) => {
  listeners.add(listener);

  return () => listeners.delete(listener);
};

const snapshot = () => current;

export const useSubtitle = (): Subtitle | null =>
  useSyncExternalStore(subscribe, snapshot, snapshot);
