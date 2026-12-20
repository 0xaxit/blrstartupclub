"use client";

import { useFrame } from "@react-three/fiber";
import { useRef, useState } from "react";
import { Color, LinearSRGBColorSpace, MathUtils, Vector3 } from "three";
import type { DirectionalLight } from "three";

import { getGraphics } from "./graphics/graphics-settings";
import type { ManifestBounds } from "./manifest";
import type { MapStyle } from "./map-style";
import { mapFrame, useViewFocus } from "./scene-view";
import type { ViewFocus } from "./scene-view";
import { toonSunRadiance } from "./toon-materials";

// Realistic (Map default): a warm, low golden-hour key against the cool sky
// fill in indiranagar-scene.tsx, with crisp PCF edges like a sharp aerial.
const SUN_COLOR = "#ffe4c2";
const SUN_INTENSITY = 4.5;
const SUN_SHADOW_RADIUS = 1.2;
const GHIBLI_SHADOW_RADIUS = 1;

interface SunBasis {
  direction: Vector3;
  /** The shadow camera's screen axes (it looks down -direction, world up). */
  axisX: Vector3;
  axisY: Vector3;
}

const sunBasis = (bearingDeg: number, elevationDeg: number): SunBasis => {
  const bearing = MathUtils.degToRad(bearingDeg);
  const elevation = MathUtils.degToRad(elevationDeg);

  const direction = new Vector3(
    Math.sin(bearing) * Math.cos(elevation),
    Math.sin(elevation),
    -Math.cos(bearing) * Math.cos(elevation)
  );

  const axisX = new Vector3(0, 1, 0).cross(direction).normalize();
  const axisY = direction.clone().cross(axisX).normalize();

  return { axisX, axisY, direction };
};

// Ghibli / Explore: late-morning sun ~45 deg up from the south-west, so the
// south walls are lit and shadows fall parallel to the Purple Line.
const GHIBLI_SUN = sunBasis(235, 45);

// Realistic Map: the Map camera looks north-east, so a sun from the
// west-north-west lights the camera's left, rakes the facing walls and throws
// long-ish shadows toward the lower right, like the reference aerial.
const REAL_SUN = sunBasis(292, 31);
const SUN_DISTANCE_PER_SPAN = 1.5;

// The shadow camera's screen axes are fixed per sun; texel snapping happens
// along them (SunBasis), not along world X/Z.
// The shadow frustum follows the orbit target and tracks the visible ground,
// capped at the whole plate, so texels stay small at every zoom.
const SHADOW_EXTENT_PER_METRE = 0.45;
const SHADOW_EXTENT_MIN = 25;
const SHADOW_EXTENT_PER_SPAN = 0.75;

// The box grows and shrinks in quarter-octave steps, with slack before each
// step, so zooming re-rasterises the shadow map a handful of times instead of
// every few percent (each resize shifts every shadow edge by a sub-texel).
const SHADOW_EXTENT_STEPS_PER_OCTAVE = 4;
const SHADOW_EXTENT_HYSTERESIS = 0.75;

// Explore (first person): the shadow frustum hugs the player.
const EXPLORE_SHADOW_EXTENT = 55;

// The shadow map is not redrawn every frame: it is an expensive second pass
// over nearly the whole scene. It re-renders when its frustum moves or
// resizes, and otherwise on a slow clock so moving things (traffic,
// characters) still get shadows.
const MAP_SHADOW_REFRESH_MS = 100;
const EXPLORE_SHADOW_REFRESH_MS = 50;

// The frustum keeps its (texel-snapped) centre until the view focus drifts
// this fraction of the half-extent away, so walking or panning re-renders the
// map a few times a second instead of every frame, and a still camera never
// re-rasterises static shadows onto a shifted grid.
const MAP_RECENTER_FRACTION = 0.1;
const EXPLORE_RECENTER_FRACTION = 0.2;

// Ghibli sun, as a linear radiance ratio against the albedo (see the
// hemisphere fill in indiranagar-scene.tsx): a strongly warm term on top of
// the cool fill, so lit faces land on warm cream.
const GHIBLI_SUN_COLOR = new Color().setRGB(
  1,
  0.86,
  0.45,
  LinearSRGBColorSpace
);

const GHIBLI_SUN_INTENSITY = 0.62 * Math.PI;

// Shadow box half-size for this view: quantised to quarter-octave steps
// with hysteresis around the current step.
const shadowExtentFor = (
  focus: ViewFocus,
  span: number,
  current: number
): number => {
  if (focus.explore) {
    return EXPLORE_SHADOW_EXTENT;
  }

  const wanted = MathUtils.clamp(
    focus.distance * SHADOW_EXTENT_PER_METRE,
    SHADOW_EXTENT_MIN,
    Math.max(SHADOW_EXTENT_MIN, span * SHADOW_EXTENT_PER_SPAN)
  );

  const level = Math.log2(wanted) * SHADOW_EXTENT_STEPS_PER_OCTAVE;
  const currentLevel = Math.log2(current) * SHADOW_EXTENT_STEPS_PER_OCTAVE;

  if (
    current > 0 &&
    Math.abs(level - currentLevel) < SHADOW_EXTENT_HYSTERESIS
  ) {
    return current;
  }

  return 2 ** (Math.round(level) / SHADOW_EXTENT_STEPS_PER_OCTAVE);
};

interface ShadowPlacement {
  /** Frustum centre in light-plane coordinates (whole texels). */
  x: number;
  y: number;
  extent: number;
  mapSize: number;
  lastRender: number;
  /** Frames drawn since the shadow map last re-rendered. */
  framesSince: number;
  /** A move or clock tick is waiting for the cadence to allow a redraw. */
  pending: boolean;
  placed: boolean;
  sun: SunBasis | null;
}

// Re-centres the frustum onto whole shadow texels in the light's image plane
// (so the texel grid stays fixed in the world and shadow edges never crawl)
// but only when the focus has drifted out of the dead zone or the frustum
// changed size. Returns true when the placement changed and the map must be
// redrawn.
const recentre = (
  sun: SunBasis,
  placement: ShadowPlacement,
  focus: Vector3,
  extent: number,
  mapSize: number,
  recenterFraction: number
): boolean => {
  const fx = focus.dot(sun.axisX);
  const fy = focus.dot(sun.axisY);
  const reach = extent * recenterFraction;
  const resized = placement.extent !== extent || placement.mapSize !== mapSize;

  const drifted =
    Math.abs(fx - placement.x) > reach || Math.abs(fy - placement.y) > reach;

  if (placement.placed && !resized && !drifted) {
    return false;
  }

  const texel = (extent * 2) / mapSize;
  placement.x = Math.round(fx / texel) * texel;
  placement.y = Math.round(fy / texel) * texel;
  placement.extent = extent;
  placement.mapSize = mapSize;
  placement.placed = true;

  return true;
};

// Places the shadow camera in light space at the snapped centre; its depth
// along the sun is fixed relative to the map centre, so stored depths (and so
// the bias) never shift as the focus slides over ground at different
// distances from the sun.
const placeShadowCamera = (
  sun: SunBasis,
  x: number,
  y: number,
  sunDepth: number,
  position: Vector3,
  target: Vector3
) => {
  position
    .set(0, 0, 0)
    .addScaledVector(sun.axisX, x)
    .addScaledVector(sun.axisY, y)
    .addScaledVector(sun.direction, sunDepth);
  target.copy(position).addScaledVector(sun.direction, -1);
};

export const Sun = ({
  bounds,
  mapStyle,
}: {
  bounds: ManifestBounds;
  mapStyle: MapStyle;
}) => {
  const viewFocus = useViewFocus();
  const lightRef = useRef<DirectionalLight>(null);

  const placementRef = useRef<ShadowPlacement>({
    extent: 0,
    framesSince: 0,
    lastRender: Number.NEGATIVE_INFINITY,
    mapSize: 0,
    pending: false,
    placed: false,
    sun: null,
    x: 0,
    y: 0,
  });

  const { center, span } = mapFrame(bounds);
  const sunDistance = span * SUN_DISTANCE_PER_SPAN;

  // First-render values only; useFrame owns them from then on.
  const [{ initialShadowMap, initialShadows }] = useState(() => {
    const { profile } = getGraphics();

    return {
      initialShadowMap: profile.shadowMap,
      initialShadows: profile.shadows,
    };
  });

  // The light sits sunDistance up-sun of the map centre's depth plane.
  const sun = mapStyle === "ghibli" ? GHIBLI_SUN : REAL_SUN;
  const sunDepth = center.dot(sun.direction) + sunDistance;

  useFrame(({ camera, clock }) => {
    const light = lightRef.current;
    const focus = viewFocus(camera);

    if (!(focus && light)) {
      return;
    }

    toonSunRadiance.value.copy(light.color).multiplyScalar(light.intensity);
    const { profile } = getGraphics();
    const wasCasting = light.castShadow;
    light.castShadow = profile.shadows;

    if (!profile.shadows) {
      return;
    }

    const placement = placementRef.current;
    let dirty = !wasCasting;
    const mapSize = focus.explore ? profile.shadowExplore : profile.shadowMap;

    if (light.shadow.mapSize.x !== mapSize) {
      light.shadow.mapSize.set(mapSize, mapSize);
      light.shadow.map?.dispose();
      light.shadow.map = null;
      dirty = true;
    }

    const shadowCamera = light.shadow.camera;
    const extent = shadowExtentFor(focus, span, shadowCamera.right);

    if (shadowCamera.right !== extent) {
      shadowCamera.left = -extent;
      shadowCamera.right = extent;
      shadowCamera.top = extent;
      shadowCamera.bottom = -extent;
      shadowCamera.updateProjectionMatrix();
    }

    // A style switch swaps the sun: force a re-placement.
    if (placement.sun !== sun) {
      placement.sun = sun;
      placement.placed = false;
    }

    const moved = recentre(
      sun,
      placement,
      focus.target,
      extent,
      mapSize,
      focus.explore ? EXPLORE_RECENTER_FRACTION : MAP_RECENTER_FRACTION
    );

    if (moved) {
      placeShadowCamera(
        sun,
        placement.x,
        placement.y,
        sunDepth,
        light.position,
        light.target.position
      );
      light.target.updateMatrixWorld();
    }

    const now = clock.elapsedTime * 1000;

    const refreshMs = focus.explore
      ? EXPLORE_SHADOW_REFRESH_MS
      : MAP_SHADOW_REFRESH_MS;

    // Moves and clock ticks wait until at least `shadowCadence` frames have
    // passed since the last redraw (the governor raises it under CPU load).
    // Deferring a move is safe: the shadow matrix only updates when the map
    // re-renders, so map and matrix stay paired.
    placement.framesSince += 1;
    placement.pending ||= moved || now - placement.lastRender >= refreshMs;
    const cadenceOpen = placement.framesSince >= profile.shadowCadence;

    if (dirty || (placement.pending && cadenceOpen)) {
      light.shadow.needsUpdate = true;
      placement.lastRender = now;
      placement.framesSince = 0;
      placement.pending = false;
    }
  });

  return (
    <directionalLight
      castShadow={initialShadows}
      color={mapStyle === "ghibli" ? GHIBLI_SUN_COLOR : SUN_COLOR}
      intensity={mapStyle === "ghibli" ? GHIBLI_SUN_INTENSITY : SUN_INTENSITY}
      ref={lightRef}
      shadow-autoUpdate={false}
      shadow-bias={-0.0003}
      shadow-camera-far={sunDistance * 2}
      shadow-camera-near={1}
      shadow-mapSize={[initialShadowMap, initialShadowMap]}
      shadow-normalBias={0.05}
      shadow-radius={
        mapStyle === "ghibli" ? GHIBLI_SHADOW_RADIUS : SUN_SHADOW_RADIUS
      }
    />
  );
};
