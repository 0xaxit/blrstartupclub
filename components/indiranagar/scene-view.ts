import { CameraControlsImpl } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { createContext, use, useState } from "react";
import { PerspectiveCamera, Vector3 } from "three";
import type { Camera } from "three";

import type { ManifestBounds } from "./manifest";

// Shared view framing for the scene, the sun and the post effects: the map's
// frame, the overview fit and "what is the viewer looking at".

// A longish lens keeps the plate square-ish on screen, like the aerial art.
export const CAMERA_FOV = 22;
const OVERVIEW_POLAR = 0.64;

// Azimuth 0 puts the camera due south of the target: map north is screen up.
const OVERVIEW_AZIMUTH = 0;

// Fraction of the viewport (NDC half-extent) the plate may fill.
const OVERVIEW_FILL_X = 0.94;
const OVERVIEW_FILL_Y = 0.86;
const FIT_ITERATIONS = 32;

// The plate sits on a thin board this deep (see PlateBase).
const PLINTH_DEPTH_PER_SPAN = 0.022;

// Centre the shadow box this far ahead of the eye, where you are looking.
const EXPLORE_SHADOW_LEAD = 30;

export type LookAt = [number, number, number, number, number, number];

interface MapFrame {
  center: Vector3;
  span: number;
}

export const mapFrame = (bounds: ManifestBounds): MapFrame => ({
  center: new Vector3(
    (bounds.minX + bounds.maxX) / 2,
    0,
    (bounds.minZ + bounds.maxZ) / 2
  ),
  span: Math.max(bounds.maxX - bounds.minX, bounds.maxZ - bounds.minZ),
});

export const plinthDepth = (bounds: ManifestBounds) =>
  mapFrame(bounds).span * PLINTH_DEPTH_PER_SPAN;

export const sphericalLookAt = (
  target: Vector3,
  distance: number,
  polar: number,
  azimuth: number
): LookAt => [
  target.x + distance * Math.sin(polar) * Math.sin(azimuth),
  target.y + distance * Math.cos(polar),
  target.z + distance * Math.sin(polar) * Math.cos(azimuth),
  target.x,
  target.y,
  target.z,
];

// Binary-search the orbit distance at which the plate's corners (top and
// base) just fit the viewport, so it fills landscape and portrait alike.
export const overviewDistance = (
  bounds: ManifestBounds,
  aspect: number
): number => {
  const { center, span } = mapFrame(bounds);
  const depth = plinthDepth(bounds);

  const corners = [0, -depth].flatMap((y) => [
    new Vector3(bounds.minX, y, bounds.minZ),
    new Vector3(bounds.maxX, y, bounds.minZ),
    new Vector3(bounds.minX, y, bounds.maxZ),
    new Vector3(bounds.maxX, y, bounds.maxZ),
  ]);

  const camera = new PerspectiveCamera(CAMERA_FOV, aspect, 1, span * 100);
  const projected = new Vector3();

  const fits = (distance: number) => {
    const [x, y, z] = sphericalLookAt(
      center,
      distance,
      OVERVIEW_POLAR,
      OVERVIEW_AZIMUTH
    );

    camera.position.set(x, y, z);
    camera.lookAt(center);
    camera.updateMatrixWorld();

    return corners.every((corner) => {
      projected.copy(corner).project(camera);

      return (
        Math.abs(projected.x) <= OVERVIEW_FILL_X &&
        Math.abs(projected.y) <= OVERVIEW_FILL_Y
      );
    });
  };

  let low = span * 0.2;
  let high = span * 20;

  for (let step = 0; step < FIT_ITERATIONS; step += 1) {
    const mid = (low + high) / 2;

    if (fits(mid)) {
      high = mid;
    } else {
      low = mid;
    }
  }

  return high;
};

export const overviewLookAt = (
  bounds: ManifestBounds,
  aspect: number
): LookAt =>
  sphericalLookAt(
    mapFrame(bounds).center,
    overviewDistance(bounds, aspect),
    OVERVIEW_POLAR,
    OVERVIEW_AZIMUTH
  );

export const useCameraControls = (): CameraControlsImpl | null =>
  useThree(({ controls }) =>
    controls instanceof CameraControlsImpl ? controls : null
  );

export const useAspect = (): number =>
  useThree(({ size }) => size.width / Math.max(size.height, 1));

export const ExploreModeContext = createContext(false);

export interface ViewFocus {
  /** Orbit distance in Map mode; 0 at eye level. */
  distance: number;
  /** Ground point the view is about: orbit target, or just ahead of the eye. */
  target: Vector3;
  explore: boolean;
}

// One source for "how far away is the viewer and what are they looking at",
// shared by the fog, the sun's shadow box and the zoom-driven effects.
export const useViewFocus = (): ((camera: Camera) => ViewFocus | null) => {
  const explore = use(ExploreModeContext);
  const controls = useCameraControls();

  const [focus] = useState<ViewFocus>(() => ({
    distance: 0,
    explore: false,
    target: new Vector3(),
  }));

  const [forward] = useState(() => new Vector3());

  return (camera) => {
    focus.explore = explore;

    if (explore) {
      camera.getWorldDirection(forward);
      forward.y = 0;
      forward.normalize();
      focus.distance = 0;
      focus.target
        .copy(camera.position)
        .addScaledVector(forward, EXPLORE_SHADOW_LEAD);
      focus.target.y = 0;

      return focus;
    }

    if (!controls) {
      return null;
    }

    focus.distance = controls.distance;
    controls.getTarget(focus.target);

    return focus;
  };
};
