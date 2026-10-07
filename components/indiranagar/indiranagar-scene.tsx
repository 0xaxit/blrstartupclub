"use client";

import {
  CameraControls,
  CameraControlsImpl,
  Environment,
  useProgress,
} from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { RootState } from "@react-three/fiber";
import {
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  Box3,
  CanvasTexture,
  Color,
  LinearSRGBColorSpace,
  MathUtils,
  NoToneMapping,
  Plane,
  Vector3,
} from "three";
import type { Fog, Group, Scene, WebGLRenderer } from "three";

import { assetUrl } from "./asset-url";
import { DEV_HOOKS } from "./dev-hooks";
import type { CollisionWorld } from "./explore-colliders";
import { ExplorePlayer } from "./explore-player";
import type { ExploreStore } from "./explore-store";
import { GameCanvasLayer } from "./game/game-mounts";
import { GltfModel } from "./gltf-prepare";
import { GraphicsGovernor } from "./graphics/graphics-governor";
import { getGraphics, useGraphics } from "./graphics/graphics-settings";
import { setChunkedInstances, updateChunkDistance } from "./instance-chunks";
import { LandmarkPin } from "./landmark-pin";
import type { Landmark, Manifest, ManifestBounds } from "./manifest";
import type { MapStyle } from "./map-style";
import { PaintedSky } from "./painted-sky";
import { GhibliEffects, RealisticEffects } from "./scene-effects";
import { Sun } from "./scene-sun";
import {
  CAMERA_FOV,
  ExploreModeContext,
  mapFrame,
  overviewDistance,
  overviewLookAt,
  plinthDepth,
  sphericalLookAt,
  useAspect,
  useViewFocus,
} from "./scene-view";
import type { LookAt } from "./scene-view";
import { applyMapStyle } from "./toon-materials";

const SKY_URL = assetUrl("/real/sky_1k.hdr");

// Every distance below is either a ratio of the map's span (the longer side
// of manifest.bounds) or an absolute clamp, so any installed export frames
// itself: the 800 m plate B square and the 1.7 x 2.4 km OSM district alike.

// Sky/bounce fill so shaded walls stay warm instead of going flat grey.
const ENVIRONMENT_INTENSITY = 0.6;
const HEMI_SKY = "#dce8f2";
const HEMI_GROUND = "#c9a97c";
const HEMI_INTENSITY = 0.45;

// Ghibli lighting is authored as linear radiance ratios against the albedo
// (three's Lambert divides by pi, so intensity pi means "1 × albedo").
// The hemisphere is the cool blue-violet fill that *is* the shadow colour;
// the sun adds a strongly warm term on top, so lit faces land on warm cream
// and shaded faces on lavender instead of grey.
const linear = (r: number, g: number, b: number) =>
  new Color().setRGB(r, g, b, LinearSRGBColorSpace);
const GHIBLI_HEMI_SKY = linear(0.4, 0.45, 0.72);
const GHIBLI_HEMI_GROUND = linear(0.46, 0.42, 0.52);
const GHIBLI_HEMI_INTENSITY = Math.PI;

const MIN_DISTANCE_PER_SPAN = 0.03;
const MIN_DISTANCE_FLOOR = 15;
const MAX_DISTANCE_PER_OVERVIEW = 1.3;
const MIN_POLAR = 0;
// ~63 deg from vertical: low enough for a street glance, never edge-on.
const MAX_POLAR = 1.1;
const LANDMARK_POLAR = 0.85;
const LANDMARK_DISTANCE_PER_METRE = 3.2;
const LANDMARK_DISTANCE_MIN = 40;
const LANDMARK_DISTANCE_PER_SPAN = 0.5;
const LANDMARK_TARGET_HEIGHT = 0.45;
const FLY_SMOOTH_TIME = 0.7;
const DRAG_SMOOTH_TIME = 0.12;

// Fog starts just past the target and only tints the far edge of the plate.
const FOG_COLOR = "#efe8dc";
// Ghibli haze: a pale sky-blue veil toward the far edge of the plate.
const GHIBLI_FOG_COLOR = "#d6e6f0";
const FOG_NEAR_PER_SPAN = 0.1;
const FOG_FAR_PER_SPAN = 1.6;
// Near/far track the orbit distance to keep depth precision on thin road decals.
const NEAR_PER_METRE = 0.01;
const NEAR_MIN = 0.3;
const NEAR_MAX = 10;
const FAR_PER_SPAN = 2;

// The plate: geometry is clipped to the bounds and sits on a thin board with
// a soft contact shadow, so the edge reads as a designed diorama base.
const PLINTH_COLOR = "#efe2c8";
// Below the lowest map surface (lakes sit at y ≈ −0.35, open drains lower still).
const PLINTH_TOP_INSET = 1.2;
const PLATE_SHADOW_SPREAD = 0.12;
const PLATE_SHADOW_OPACITY = 0.45;
const PLATE_SHADOW_TEXTURE_SIZE = 256;
const PLATE_SHADOW_COLOR = "#3b2f22";

// Hero offices are built at 5× so they read from the aerial overview; load them
// from any zoom level rather than only near the camera.
const LANDMARK_LOAD_PER_SPAN = 4;
const LANDMARK_CHECK_INTERVAL = 0.25;
// Seconds another download may hold the queue before the next model starts.
const LANDMARK_PATIENCE = 6;

// Portrait screens need to back off further to fit the same width.
const portraitFactor = (aspect: number) => Math.max(1, 1.2 / aspect);

// Approach from the landmark's street-facing front-left when the pipeline provides it.
const landmarkAzimuth = (landmark: Landmark, fallback: number): number =>
  landmark.view ? Math.atan2(landmark.view[0], landmark.view[1]) : fallback;

const landmarkLookAt = (
  landmark: Landmark,
  azimuth: number,
  aspect: number,
  span: number
): LookAt =>
  sphericalLookAt(
    new Vector3(
      landmark.x,
      landmark.height * LANDMARK_TARGET_HEIGHT,
      landmark.z
    ),
    MathUtils.clamp(
      landmark.height * LANDMARK_DISTANCE_PER_METRE,
      LANDMARK_DISTANCE_MIN,
      Math.max(LANDMARK_DISTANCE_MIN, span * LANDMARK_DISTANCE_PER_SPAN)
    ) * portraitFactor(aspect),
    LANDMARK_POLAR,
    azimuth
  );

const INITIAL_ASPECT = 1.6;

const initialCameraPosition = (
  bounds: ManifestBounds
): [number, number, number] => {
  const [x, y, z] = overviewLookAt(bounds, INITIAL_ASPECT);
  return [x, y, z];
};

// Keeps x in [minX, maxX] and z in [minZ, maxZ]; three.js clips negative sides.
const boundsClipPlanes = (bounds: ManifestBounds): Plane[] => [
  new Plane(new Vector3(1, 0, 0), -bounds.minX),
  new Plane(new Vector3(-1, 0, 0), bounds.maxX),
  new Plane(new Vector3(0, 0, 1), -bounds.minZ),
  new Plane(new Vector3(0, 0, -1), bounds.maxZ),
];

// Soft, feathered rectangle drawn once into a canvas: the plate's contact
// shadow on the page. Canvas shadowBlur works in every browser (ctx.filter
// does not), so the rectangle is drawn off-canvas and only its blur lands.
const createPlateShadowTexture = (spread: number): CanvasTexture => {
  const size = PLATE_SHADOW_TEXTURE_SIZE;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  if (context) {
    const inner = size / (1 + spread * 2);
    const offset = (size - inner) / 2;
    context.shadowColor = PLATE_SHADOW_COLOR;
    context.shadowBlur = offset * 0.8;
    context.shadowOffsetX = size * 2;
    context.fillStyle = PLATE_SHADOW_COLOR;
    context.fillRect(offset - size * 2, offset, inner, inner);
  }
  return new CanvasTexture(canvas);
};

const PlateBase = ({
  bounds,
  mapStyle,
}: {
  bounds: ManifestBounds;
  mapStyle: MapStyle;
}) => {
  const groupRef = useRef<Group>(null);
  const { center } = mapFrame(bounds);
  const depth = plinthDepth(bounds);
  const width = bounds.maxX - bounds.minX;
  const length = bounds.maxZ - bounds.minZ;
  const [shadowTexture] = useState(() =>
    createPlateShadowTexture(PLATE_SHADOW_SPREAD)
  );

  useEffect(() => () => shadowTexture.dispose(), [shadowTexture]);

  useLayoutEffect(() => {
    if (groupRef.current) {
      applyMapStyle(groupRef.current, mapStyle);
    }
  }, [mapStyle]);

  return (
    <group position={[center.x, 0, center.z]} ref={groupRef}>
      <mesh position={[0, -depth / 2 - PLINTH_TOP_INSET, 0]} receiveShadow>
        <boxGeometry args={[width, depth, length]} />
        <meshStandardMaterial color={PLINTH_COLOR} roughness={0.9} />
      </mesh>
      {/* The page shadow would float in the painted sky, so Ghibli drops it. */}
      <mesh
        position={[0, -depth - PLINTH_TOP_INSET * 2, 0]}
        rotation-x={-Math.PI / 2}
        visible={mapStyle === "realistic"}
      >
        <planeGeometry
          args={[
            width * (1 + PLATE_SHADOW_SPREAD * 2),
            length * (1 + PLATE_SHADOW_SPREAD * 2),
          ]}
        />
        <meshBasicMaterial
          depthWrite={false}
          fog={false}
          map={shadowTexture}
          opacity={PLATE_SHADOW_OPACITY}
          transparent
        />
      </mesh>
    </group>
  );
};

declare global {
  interface Window {
    __perf?: {
      gl: WebGLRenderer;
      scene: Scene;
      /** R3F store, so a profiler can time each frame subscriber. */
      r3f: () => RootState;
    };
  }
}

// Dev-only handle for profiling: renderer, scene and the R3F store.
const PerfProbe = () => {
  const { gl, scene, get } = useThree();
  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }
    window.__perf = { gl, r3f: get, scene };
  }, [get, gl, scene]);
  return null;
};

// In Explore, instanced props render as spatial cells that frustum-cull and
// distance-cull individually; the map overview keeps single draw calls. Both
// views drive the LOD levels (and the render-distance scale) every frame.
const InstanceCulling = ({ explore }: { explore: boolean }) => {
  useEffect(() => {
    setChunkedInstances(explore);
    return () => setChunkedInstances(false);
  }, [explore]);
  useFrame(({ camera }) => {
    updateChunkDistance(camera, getGraphics().range.chunkScale);
  });
  return null;
};

const ReadySignal = ({ onReady }: { onReady: () => void }) => {
  useEffect(() => {
    onReady();
  }, [onReady]);
  return null;
};

// drei's CameraControls (camera-controls) over MapControls: it has built-in,
// interruptible damped transitions for position *and* target (setLookAt), a
// target boundary box, and dolly-to-cursor, so fly-to needs no custom tweening.
// Buttons are remapped to map conventions: left/one-finger pans on the ground
// plane, right-drag orbits, wheel/pinch zooms, two-finger twist rotates.
const CameraRig = ({
  bounds,
  focus,
}: {
  bounds: ManifestBounds;
  focus: Landmark | null;
}) => {
  const controlsRef = useRef<CameraControlsImpl>(null);
  const getState = useThree(({ get }) => get);
  const aspect = useAspect();
  const hasFlown = useRef(false);
  const { span } = mapFrame(bounds);
  const minDistance = Math.max(
    span * MIN_DISTANCE_PER_SPAN,
    MIN_DISTANCE_FLOOR
  );
  const maxDistance =
    overviewDistance(bounds, aspect) * MAX_DISTANCE_PER_OVERVIEW;

  useEffect(() => {
    const controls = controlsRef.current;
    if (!controls) {
      return;
    }
    const { ACTION } = CameraControlsImpl;
    controls.mouseButtons.left = ACTION.SCREEN_PAN;
    controls.mouseButtons.right = ACTION.ROTATE;
    controls.mouseButtons.middle = ACTION.DOLLY;
    controls.mouseButtons.wheel = ACTION.DOLLY;
    controls.touches.one = ACTION.TOUCH_SCREEN_PAN;
    controls.touches.two = ACTION.TOUCH_DOLLY_ROTATE;
    controls.touches.three = ACTION.TOUCH_ROTATE;
    controls.setBoundary(
      new Box3(
        new Vector3(bounds.minX, 0, bounds.minZ),
        new Vector3(bounds.maxX, 0, bounds.maxZ)
      )
    );
  }, [bounds]);

  useEffect(() => {
    const controls = controlsRef.current;
    if (!controls) {
      return;
    }
    const { size } = getState();
    const currentAspect = size.width / Math.max(size.height, 1);
    const lookAt = focus
      ? landmarkLookAt(
          focus,
          landmarkAzimuth(focus, controls.azimuthAngle),
          currentAspect,
          mapFrame(bounds).span
        )
      : overviewLookAt(bounds, currentAspect);
    controls.setLookAt(...lookAt, hasFlown.current);
    hasFlown.current = true;
  }, [bounds, focus, getState]);

  return (
    <CameraControls
      dollyToCursor
      draggingSmoothTime={DRAG_SMOOTH_TIME}
      makeDefault
      maxDistance={maxDistance}
      maxPolarAngle={MAX_POLAR}
      minDistance={minDistance}
      minPolarAngle={MIN_POLAR}
      ref={controlsRef}
      smoothTime={FLY_SMOOTH_TIME}
    />
  );
};

// Fog and clip planes scale with zoom: the fog band sits just behind the
// target so it only softens the plate's far edge, and near/far stay tight
// enough to avoid z-fighting on road markings.
const Atmosphere = ({
  span,
  mapStyle,
}: {
  span: number;
  mapStyle: MapStyle;
}) => {
  const viewFocus = useViewFocus();
  const fogRef = useRef<Fog>(null);

  useFrame(({ camera }) => {
    const fog = fogRef.current;
    const focus = viewFocus(camera);
    if (!(focus && fog)) {
      return;
    }
    if (focus.explore) {
      // The player's lens owns near, the render distance owns far and the fog.
      const { cameraFar, fogFar, fogNear } = getGraphics().range;
      fog.near = fogNear;
      fog.far = fogFar;
      if (camera.far !== cameraFar) {
        camera.far = cameraFar;
        camera.updateProjectionMatrix();
      }
      return;
    }
    const { distance } = focus;
    fog.near = distance + span * FOG_NEAR_PER_SPAN;
    fog.far = distance + span * FOG_FAR_PER_SPAN;
    const near = MathUtils.clamp(distance * NEAR_PER_METRE, NEAR_MIN, NEAR_MAX);
    const far = distance + span * FAR_PER_SPAN;
    if (camera.near !== near || camera.far !== far) {
      camera.near = near;
      camera.far = far;
      camera.updateProjectionMatrix();
    }
  });

  return (
    <fog
      args={[
        new Color(mapStyle === "ghibli" ? GHIBLI_FOG_COLOR : FOG_COLOR),
        span * FOG_NEAR_PER_SPAN,
        span * FOG_FAR_PER_SPAN,
      ]}
      attach="fog"
      ref={fogRef}
    />
  );
};

/** Anything with a lazily loaded GLB: the offices and the food hotspots. */
type PlacedModel = Pick<Landmark, "height" | "id" | "url" | "x" | "z">;

// Mounts landmark GLBs once the camera comes within range. Streaming is
// staggered: at most one new model per check, nearest first, and none while
// another asset is still downloading or parsing, so entering the map never
// queues a dozen GLB parses into one long main-thread task. In Explore the
// render distance decides how far away a model is worth loading.
const LandmarkProximity = ({
  landmarks,
  loadedIds,
  mapLoadDistance,
  explore,
  onNear,
}: {
  landmarks: readonly PlacedModel[];
  loadedIds: ReadonlySet<string>;
  mapLoadDistance: number;
  explore: boolean;
  onNear: (id: string) => void;
}) => {
  const elapsed = useRef(0);
  const blocked = useRef(0);
  const [probe] = useState(() => new Vector3());

  useFrame(({ camera }, delta) => {
    elapsed.current += delta;
    if (elapsed.current < LANDMARK_CHECK_INTERVAL) {
      return;
    }
    elapsed.current = 0;
    // Wait for the asset in flight, but never starve the queue for long.
    if (useProgress.getState().active && blocked.current < LANDMARK_PATIENCE) {
      blocked.current += LANDMARK_CHECK_INTERVAL;
      return;
    }
    blocked.current = 0;
    const loadDistance = explore
      ? getGraphics().range.landmarkLoad
      : mapLoadDistance;
    let nearestId: string | null = null;
    let nearest = loadDistance;
    for (const { id, x, z, height } of landmarks) {
      if (loadedIds.has(id)) {
        continue;
      }
      const distance = camera.position.distanceTo(probe.set(x, height / 2, z));
      if (distance < nearest) {
        nearest = distance;
        nearestId = id;
      }
    }
    if (nearestId) {
      onNear(nearestId);
    }
  });

  return null;
};

export const LoadingStatus = () => {
  const { active, progress } = useProgress();
  const percent = Math.round(progress);

  if (!active) {
    return null;
  }

  return (
    <div
      aria-live="polite"
      className="bg-chip pointer-events-none absolute top-3 right-3 z-30 flex w-44 flex-col gap-1.5 rounded-xl px-3 py-2 text-xs shadow-sm backdrop-blur sm:top-auto sm:right-auto sm:bottom-20 sm:left-6"
      role="status"
    >
      <span className="text-muted flex justify-between font-medium">
        <span>Loading the district</span>
        <span className="text-foreground tabular-nums">{percent}%</span>
      </span>
      <progress
        aria-label="Map loading progress"
        className="[&::-moz-progress-bar]:bg-ochre [&::-webkit-progress-bar]:bg-chip-hover [&::-webkit-progress-value]:bg-ochre bg-chip-hover block h-1 w-full appearance-none overflow-hidden rounded-full"
        max={100}
        value={percent}
      />
    </div>
  );
};

// Give the browser a paint between GLB parses, including after the district.
const LAYER_BREATH_MS = 100;

const DelayedReadySignal = ({ onReady }: { onReady: () => void }) => {
  useEffect(() => {
    const timer = window.setTimeout(onReady, LAYER_BREATH_MS);
    return () => window.clearTimeout(timer);
  }, [onReady]);
  return null;
};

// Deferred layers mount one after the next, with a short paint window after
// each parse so the main thread does not process all three base GLBs at once.
const StaggeredLayers = ({
  layers,
  clipPlanes,
  mapStyle,
}: {
  layers: readonly { id: string; url: string }[];
  clipPlanes: Plane[];
  mapStyle: MapStyle;
}) => {
  const [count, setCount] = useState(0);
  const advance = useCallback(
    () => setCount((value) => Math.min(value + 1, layers.length)),
    [layers.length]
  );
  useEffect(() => {
    const timer = window.setTimeout(advance, LAYER_BREATH_MS);
    return () => window.clearTimeout(timer);
  }, [advance]);
  return layers.slice(0, count).map(({ id, url }, index) => (
    <Suspense fallback={null} key={id}>
      <GltfModel clipPlanes={clipPlanes} mapStyle={mapStyle} url={url} />
      {index === count - 1 ? <DelayedReadySignal onReady={advance} /> : null}
    </Suspense>
  ));
};

interface IndiranagarSceneProps {
  manifest: Manifest;
  mapStyle: MapStyle;
  painterly: boolean;
  selectedId: string | null;
  loadedIds: ReadonlySet<string>;
  onSelect: (id: string) => void;
  onRequestLandmark: (id: string) => void;
  /** First-person mode; null keeps the orbiting map camera. */
  explore: ExploreConfig | null;
}

export interface ExploreConfig {
  store: ExploreStore;
  world: CollisionWorld | null;
  spawnId: string | null;
}

export const IndiranagarScene = ({
  manifest,
  mapStyle,
  painterly,
  selectedId,
  loadedIds,
  onSelect,
  onRequestLandmark,
  explore,
}: IndiranagarSceneProps) => {
  const [eagerReady, setEagerReady] = useState(false);
  const { profile, quality } = useGraphics();
  const { bounds, landmarks, layers } = manifest;
  const [clipPlanes] = useState(() => boundsClipPlanes(bounds));
  const { span } = mapFrame(bounds);
  const primaryLayer =
    layers.find(({ id }) => id === "district") ??
    layers.find(({ eager }) => eager) ??
    layers[0];
  const deferredLayers = layers.filter((layer) => layer !== primaryLayer);
  const focus = landmarks.find(({ id }) => id === selectedId) ?? null;
  const models: PlacedModel[] = [
    ...landmarks,
    ...manifest.hotspots.flatMap(({ height, id, url, x, z }) =>
      url ? [{ height, id, url, x, z }] : []
    ),
  ];
  const districtUrl = primaryLayer?.url;

  return (
    <>
      <Canvas
        camera={{
          far: span * FAR_PER_SPAN * 4,
          fov: CAMERA_FOV,
          near: 1,
          position: initialCameraPosition(bounds),
        }}
        dpr={profile.dpr}
        gl={{
          alpha: true,
          antialias: false,
          localClippingEnabled: true,
          // Tone mapping lifts the colour of transparent and edge pixels past
          // their alpha; straight alpha keeps that from glowing white on the page.
          // The game is the heavy thing on the page: ask for the fast GPU.
          powerPreference: "high-performance",
          premultipliedAlpha: false,
          toneMapping: NoToneMapping,
        }}
        shadows={profile.shadows ? "percentage" : false}
      >
        <ExploreModeContext value={explore !== null}>
          <Environment
            environmentIntensity={ENVIRONMENT_INTENSITY}
            files={SKY_URL}
          />
          {mapStyle === "ghibli" ? (
            <>
              <PaintedSky />
              <hemisphereLight
                args={[
                  GHIBLI_HEMI_SKY,
                  GHIBLI_HEMI_GROUND,
                  GHIBLI_HEMI_INTENSITY,
                ]}
                key="ghibli-fill"
              />
            </>
          ) : (
            <hemisphereLight
              args={[HEMI_SKY, HEMI_GROUND, HEMI_INTENSITY]}
              key="realistic-fill"
            />
          )}
          <PerfProbe />
          <GraphicsGovernor active={eagerReady} />
          <InstanceCulling explore={explore !== null} />
          <Sun bounds={bounds} mapStyle={mapStyle} />
          <Atmosphere key={`fog-${mapStyle}`} mapStyle={mapStyle} span={span} />
          <PlateBase bounds={bounds} mapStyle={mapStyle} />
          <Suspense fallback={null}>
            {primaryLayer ? (
              <GltfModel
                clipPlanes={clipPlanes}
                mapStyle={mapStyle}
                url={primaryLayer.url}
              />
            ) : null}
            <ReadySignal onReady={() => setEagerReady(true)} />
          </Suspense>
          {eagerReady ? (
            <StaggeredLayers
              clipPlanes={clipPlanes}
              layers={deferredLayers}
              mapStyle={mapStyle}
            />
          ) : null}
          {eagerReady &&
            models.flatMap(({ id, url }) =>
              loadedIds.has(id)
                ? [
                    <Suspense fallback={null} key={id}>
                      <GltfModel
                        clipPlanes={clipPlanes}
                        mapStyle={mapStyle}
                        url={url}
                      />
                    </Suspense>,
                  ]
                : []
            )}
          {explore
            ? null
            : landmarks.map((landmark) => (
                <LandmarkPin
                  key={landmark.id}
                  landmark={landmark}
                  onPreload={onRequestLandmark}
                  onSelect={onSelect}
                  selected={landmark.id === selectedId}
                />
              ))}
          <LandmarkProximity
            explore={explore !== null}
            landmarks={models}
            loadedIds={loadedIds}
            mapLoadDistance={span * LANDMARK_LOAD_PER_SPAN}
            onNear={onRequestLandmark}
          />
          {explore ? null : <CameraRig bounds={bounds} focus={focus} />}
          {explore && eagerReady && districtUrl ? (
            <Suspense fallback={null}>
              <ExplorePlayer
                districtUrl={districtUrl}
                landmarks={landmarks}
                mapFov={CAMERA_FOV}
                spawnId={explore.spawnId}
                store={explore.store}
                world={explore.world}
              />
            </Suspense>
          ) : null}
          {eagerReady ? <GameCanvasLayer /> : null}
          {mapStyle === "ghibli" ? (
            <GhibliEffects
              bounds={bounds}
              explore={explore !== null}
              key={`effects-ghibli-${quality}`}
              painterly={painterly}
              profile={profile}
            />
          ) : (
            <RealisticEffects
              bounds={bounds}
              explore={explore !== null}
              key={`effects-realistic-${quality}`}
              profile={profile}
            />
          )}
        </ExploreModeContext>
      </Canvas>
      <LoadingStatus />
    </>
  );
};
