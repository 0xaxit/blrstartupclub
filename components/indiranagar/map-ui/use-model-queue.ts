"use client";

import { useProgress } from "@react-three/drei";
import { useCallback, useEffect, useRef, useState } from "react";

const MODEL_QUEUE_INTERVAL_MS = 250;
const MODEL_START_GAP_MS = 800;
const MODEL_LOAD_PATIENCE_MS = 8000;

export const useModelQueue = () => {
  const [loadedIds, setLoadedIds] = useState<ReadonlySet<string>>(
    () => new Set()
  );

  const modelQueue = useRef<string[]>([]);
  const mountedModels = useRef(new Set<string>());
  const lastModelStart = useRef(0);
  const loadingSince = useRef(0);

  // React can receive focus, hover and camera-proximity requests in the same
  // frame. Mount one GLB at a time so its parse and scene preparation get a
  // chance to finish before the next starts.
  useEffect(() => {
    const timer = window.setInterval(() => {
      const now = performance.now();
      const loading = useProgress.getState().active;

      if (loading) {
        loadingSince.current ||= now;
      } else {
        loadingSince.current = 0;
      }

      if (
        modelQueue.current.length === 0 ||
        now - lastModelStart.current < MODEL_START_GAP_MS ||
        (loading && now - loadingSince.current < MODEL_LOAD_PATIENCE_MS)
      ) {
        return;
      }

      const id = modelQueue.current.shift();

      if (!id || mountedModels.current.has(id)) {
        return;
      }

      mountedModels.current.add(id);
      lastModelStart.current = now;
      setLoadedIds((current) => new Set(current).add(id));
    }, MODEL_QUEUE_INTERVAL_MS);

    return () => window.clearInterval(timer);
  }, []);

  const requestLandmark = useCallback((id: string, urgent = false) => {
    if (mountedModels.current.has(id)) {
      return;
    }

    const queue = modelQueue.current;
    const previous = queue.indexOf(id);

    if (previous !== -1) {
      if (urgent && previous > 0) {
        queue.splice(previous, 1);
        queue.unshift(id);
      }

      return;
    }

    if (urgent) {
      queue.unshift(id);
    } else {
      queue.push(id);
    }
  }, []);

  return { loadedIds, requestLandmark };
};
