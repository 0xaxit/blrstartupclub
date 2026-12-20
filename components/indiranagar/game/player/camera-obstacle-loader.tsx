"use client";

import { useGLTF } from "@react-three/drei";
import { Suspense, useEffect } from "react";

import { indexScene } from "./camera-obstacles";
import type { CameraObstacles } from "./camera-obstacles";

// Feeds GLB scenes into the follow camera's obstacle set. The GLBs are the
// same cached objects the scene renders, so nothing loads twice; indexing
// waits a moment so the first Explore frames stay smooth.

const DRACO_DECODER_PATH = "/draco/";
const INDEX_DELAY_MS = 600;

export interface ObstacleSource {
  url: string;
}

const SceneIndexer = ({
  obstacles,
  source,
}: {
  obstacles: CameraObstacles;
  source: ObstacleSource;
}) => {
  const { scene } = useGLTF(source.url, DRACO_DECODER_PATH);

  useEffect(() => {
    let dispose: (() => void) | null = null;

    const timer = window.setTimeout(() => {
      dispose = indexScene(obstacles, scene);
    }, INDEX_DELAY_MS);

    return () => {
      window.clearTimeout(timer);
      dispose?.();
    };
  }, [obstacles, scene]);

  return null;
};

export const CameraObstacleLoader = ({
  obstacles,
  sources,
}: {
  obstacles: CameraObstacles;
  sources: readonly ObstacleSource[];
}) => (
  <>
    {sources.map((source) => (
      <Suspense fallback={null} key={source.url}>
        <SceneIndexer obstacles={obstacles} source={source} />
      </Suspense>
    ))}
  </>
);
