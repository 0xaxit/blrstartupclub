import { useSyncExternalStore } from "react";

// Tiny shared UI state between the DOM overlay and the Canvas pins. The camera
// owner can drive `setHover` from a building raycast (see requests-camera.md).
interface MapUiState {
  hoveredId: string | null;
}

let state: MapUiState = { hoveredId: null };
const listeners = new Set<() => void>();

const subscribe = (listener: () => void) => {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
};

export const setHover = (hoveredId: string | null) => {
  if (state.hoveredId === hoveredId) {
    return;
  }

  state = { hoveredId };

  for (const listener of listeners) {
    listener();
  }
};

export const getHover = () => state.hoveredId;

export const useHoveredId = (): string | null =>
  useSyncExternalStore(subscribe, getHover, () => null);
