"use client";

import { Environment, useProgress } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { RootState } from "@react-three/fiber";
import {
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  CanvasTexture,
  Color,
  LinearSRGBColorSpace,
  MathUtils,
  NoToneMapping,
  BufferGeometry,
  Float32BufferAttribute,
  PerspectiveCamera,
  Plane,
  RepeatWrapping,
  SRGBColorSpace,
  Vector3,
} from "three";
import type { Camera, Fog, Group, Scene, WebGLRenderer } from "three";

import { assetUrl } from "./asset-url";
import { DEV_HOOKS } from "./dev-hooks";
import type { CollisionWorld } from "./explore-colliders";
import { ExplorePlayer } from "./explore-player";
import type { ExploreStore } from "./explore-store";
import { GameCanvasLayer } from "./game/game-mounts";
import { preloadCompressedGLTF } from "./gltf-loaders";
import { GltfModel } from "./gltf-prepare";
import { GraphicsGovernor } from "./graphics/graphics-governor";
import { getGraphics, useGraphics } from "./graphics/graphics-settings";
import { setChunkedInstances, updateChunkDistance } from "./instance-chunks";
import { MapPins } from "./landmark-pin";
import type { Landmark, Manifest, ManifestBounds } from "./manifest";
import { MapCameraRig } from "./map-camera/map-camera-rig";
import { cameraBoundsFor } from "./map-camera/map-view-math";
import type { MapStyle } from "./map-style";
import { buildMapItems } from "./map-ui/map-items";
import { PaintedSky } from "./painted-sky";
import { GhibliEffects, RealisticEffects } from "./scene-effects";
import { Sun } from "./scene-sun";
import {
  CAMERA_FOV,
  ExploreModeContext,
  mapFrame,
  overviewLookAt,
  plinthDepth,
  useViewFocus,
} from "./scene-view";
import { applyMapStyle, setReflectionEnvironment } from "./toon-materials";

const SKY_URL = assetUrl("/real/sky_1k.hdr");

// Every distance below is either a ratio of the map's span (the longer side
// of manifest.bounds) or an absolute clamp, so any installed export frames
// itself: the 800 m plate B square and the 1.7 x 2.4 km OSM district alike.

// Ghibli keeps the HDR sky as a soft bounce on its PBR leftovers.
const ENVIRONMENT_INTENSITY = 0.6;

// Realistic (Map default): a cool open-sky fill under the warm sun (see
// scene-sun.tsx), so shade reads blue-grey like a clear late morning. The HDR
// sky is NOT the scene environment here (image-based light on every material
// cost ~8% of a CPU-bound frame); it only feeds glass and water reflections.
const HEMI_SKY = "#9dbde8";
const HEMI_GROUND = "#66707a";
const HEMI_INTENSITY = 0.9;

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

// Realistic haze: aerial perspective toward the sky's horizon colour (also
// the clear colour, so the ground skirt past the plate dissolves into it).
// The long Map lens sees only a narrow band of depths, so the fog band is
// fitted to the frame every frame: the lower part of the frame stays clear
// and the haze reaches REAL_HAZE_TOP at the top edge, more from high up
// (a wide aerial) than near street level.
const FOG_COLOR = "#b3c7dc";
const REAL_HAZE_TOP_WIDE = 0.16;
const REAL_HAZE_TOP_CLOSE = 0.06;
const REAL_HAZE_CLEAR_FRACTION = 0.62;
const REAL_HAZE_WIDE_PER_SPAN = 1.2;
const REAL_HAZE_CLOSE_PER_SPAN = 0.1;

// Steepest ray (from straight down) the fit considers; flatter never lands.
const REAL_HAZE_MAX_RAY = 1.45;

// three's linear fog is smoothstep(near, far, depth): the fraction of the
// band at which it reaches `amount` (inverse smoothstep).
const inverseSmoothstep = (amount: number) =>
  0.5 - Math.sin(Math.asin(1 - 2 * amount) / 3);

const fitHaze = (
  fog: Fog,
  camera: Camera,
  forward: Vector3,
  distance: number,
  span: number
) => {
  const fov = camera instanceof PerspectiveCamera ? camera.fov : CAMERA_FOV;
  const half = MathUtils.degToRad(fov) / 2;
  camera.getWorldDirection(forward);
  const polar = Math.acos(MathUtils.clamp(-forward.y, -1, 1));
  const height = Math.max(camera.position.y, 1);

  // View-space depth (what the fog reads) of the ground at the frame's top
  // and bottom edges along the vertical centre line.
  const depthAt = (angle: number) =>
    (height / Math.cos(MathUtils.clamp(angle, 0, REAL_HAZE_MAX_RAY))) *
    Math.cos(half);

  const top = depthAt(polar + half);
  const bottom = depthAt(polar - half);
  const near = bottom + (top - bottom) * REAL_HAZE_CLEAR_FRACTION;

  const wide = MathUtils.smoothstep(
    distance,
    span * REAL_HAZE_CLOSE_PER_SPAN,
    span * REAL_HAZE_WIDE_PER_SPAN
  );

  const amount = MathUtils.lerp(REAL_HAZE_TOP_CLOSE, REAL_HAZE_TOP_WIDE, wide);
  fog.near = near;
  fog.far = near + (top - near) / inverseSmoothstep(amount);
};

// Ghibli haze: a pale sky-blue veil toward the far edge of the plate.
const GHIBLI_FOG_COLOR = "#d6e6f0";
const FOG_NEAR_PER_SPAN = 0.1;
const FOG_FAR_PER_SPAN = 1.6;

// Near/far track the orbit distance to keep depth precision on thin road decals.
const NEAR_PER_METRE = 0.01;
const NEAR_MIN = 0.3;
const NEAR_MAX = 10;
const FAR_PER_SPAN = 2;

// The plate: geometry is clipped to the bounds and sits on a thin board (the
// Ghibli diorama base; realistic hides it under the ground skirt).
const PLINTH_COLOR = "#efe2c8";

// Below the lowest map surface (lakes sit at y ≈ −0.35, open drains lower still).
const PLINTH_TOP_INSET = 1.2;

// Realistic Map has no plinth: a wide ground skirt continues the city past
// the plate in every direction until the haze swallows it. Its texture is a
// painted top-down suburb (rooftops, lanes, tree clumps) that only ever reads
// through fog, at a distance. Builds with the outskirts layer (a real built
// ring plus a painted apron out to ~3.6 km, see manifest.outskirts) need
// neither the skirt nor the plinth: the Map camera never sees past the apron.
const SKIRT_PER_SPAN = 7;
const SKIRT_Y = -0.03;
const SKIRT_TILE_METRES = 520;
const SKIRT_TEXTURE_SIZE = 1024;
const SKIRT_BLOCK = 64;
const SKIRT_LANE = 6;
const SKIRT_SEED = 7;
const SKIRT_BASE = "#8e8b7e";
const SKIRT_LANES = "#a19f99";

const SKIRT_ROOFS = [
  "#cfcac0",
  "#bdb7ab",
  "#aaa498",
  "#d9d4ca",
  "#b3846c",
  "#a39f97",
  "#c4b9a5",
];

const SKIRT_TREES = ["#4b6a31", "#3d5a29", "#5a7a3a", "#466330"];
const SKIRT_ANISOTROPY = 8;

// Hero offices are built at 5× so they read from the aerial overview; load them
// from any zoom level rather than only near the camera.
const LANDMARK_LOAD_PER_SPAN = 4;
const LANDMARK_CHECK_INTERVAL = 0.25;

const INITIAL_ASPECT = 1.6;

const initialCameraPosition = (
  bounds: ManifestBounds
): [number, number, number] => {
  const [x, y, z] = overviewLookAt(bounds, INITIAL_ASPECT);

  return [x, y, z];
};

/** Layers that extend past the plate on purpose (manifest `clip: false`). */
const NO_CLIP_PLANES: Plane[] = [];

// Keeps x in [minX, maxX] and z in [minZ, maxZ]; three.js clips negative sides.
const boundsClipPlanes = (bounds: ManifestBounds): Plane[] => [
  new Plane(new Vector3(1, 0, 0), -bounds.minX),
  new Plane(new Vector3(-1, 0, 0), bounds.maxX),
  new Plane(new Vector3(0, 0, 1), -bounds.minZ),
  new Plane(new Vector3(0, 0, -1), bounds.maxZ),
];

const skirtRandom = (seed: number) => {
  let counter = 0;

  return () => {
    counter += 1;
    const x = Math.sin(counter * 12.9898 + seed * 78.233) * 43_758.5453;

    return x - Math.floor(x);
  };
};

const pick = (items: readonly string[], random: () => number): string =>
  items[Math.floor(random() * items.length)] ?? SKIRT_BASE;

// Lanes on a block grid, rooftops packed into each block, tree clumps on top.
const paintSkirt = (context: CanvasRenderingContext2D, size: number) => {
  const random = skirtRandom(SKIRT_SEED);
  context.fillStyle = SKIRT_LANES;
  context.fillRect(0, 0, size, size);

  for (let bx = 0; bx < size; bx += SKIRT_BLOCK) {
    for (let by = 0; by < size; by += SKIRT_BLOCK) {
      const inner = SKIRT_BLOCK - SKIRT_LANE;
      context.fillStyle = SKIRT_BASE;
      context.fillRect(bx, by, inner, inner);
      const cells = 3 + Math.floor(random() * 3);
      const cell = inner / cells;

      for (let cx = 0; cx < cells; cx += 1) {
        for (let cy = 0; cy < cells; cy += 1) {
          if (random() < 0.12) {
            continue;
          }

          const w = cell * (0.6 + random() * 0.35);
          const h = cell * (0.6 + random() * 0.35);
          context.fillStyle = pick(SKIRT_ROOFS, random);
          context.fillRect(bx + cx * cell + 1, by + cy * cell + 1, w, h);
        }
      }

      const clumps = 4 + Math.floor(random() * 9);

      for (let t = 0; t < clumps; t += 1) {
        const radius = 3 + random() * 6;
        context.fillStyle = pick(SKIRT_TREES, random);
        context.beginPath();
        context.arc(
          bx + random() * SKIRT_BLOCK,
          by + random() * SKIRT_BLOCK,
          radius,
          0,
          Math.PI * 2
        );
        context.fill();
      }
    }
  }
};

const createSkirtTexture = (): CanvasTexture => {
  const size = SKIRT_TEXTURE_SIZE;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");

  if (context) {
    paintSkirt(context, size);
  }

  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = RepeatWrapping;
  texture.wrapT = RepeatWrapping;
  texture.anisotropy = SKIRT_ANISOTROPY;
  texture.repeat.set(1 / SKIRT_TILE_METRES, 1 / SKIRT_TILE_METRES);

  return texture;
};

// A flat square ring around the plate, on the ground plane, facing up: four
// trapezoids between the plate rectangle and an outer square. UVs are metres
// (the texture's repeat sets the tile size).
const createSkirtGeometry = (width: number, length: number, reach: number) => {
  const w = width / 2;
  const l = length / 2;

  // Outer corners 0-3 and inner corners 4-7, counter-clockwise from -x,-z.
  const corners = [
    [-reach, -reach],
    [reach, -reach],
    [reach, reach],
    [-reach, reach],
    [-w, -l],
    [w, -l],
    [w, l],
    [-w, l],
  ];

  const geometry = new BufferGeometry();
  geometry.setAttribute(
    "position",
    new Float32BufferAttribute(
      corners.flatMap(([x = 0, z = 0]) => [x, 0, z]),
      3
    )
  );
  geometry.setAttribute(
    "normal",
    new Float32BufferAttribute(
      corners.flatMap(() => [0, 1, 0]),
      3
    )
  );
  geometry.setAttribute(
    "uv",
    new Float32BufferAttribute(
      corners.flatMap(([x = 0, z = 0]) => [x, -z]),
      2
    )
  );
  // Wound so the faces point up (+y) for three's counter-clockwise front.
  geometry.setIndex([
    0, 4, 1, 1, 4, 5, 1, 5, 2, 2, 5, 6, 2, 6, 3, 3, 6, 7, 3, 7, 0, 0, 7, 4,
  ]);

  return geometry;
};

const GroundSkirt = ({
  width,
  length,
  span,
}: {
  width: number;
  length: number;
  span: number;
}) => {
  const [texture] = useState(createSkirtTexture);

  const [geometry] = useState(() =>
    createSkirtGeometry(width, length, span * SKIRT_PER_SPAN)
  );

  useEffect(
    () => () => {
      texture.dispose();
      geometry.dispose();
    },
    [geometry, texture]
  );

  return (
    <mesh geometry={geometry} position-y={SKIRT_Y} receiveShadow>
      <meshStandardMaterial map={texture} name="ground_skirt" roughness={1} />
    </mesh>
  );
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
      {mapStyle === "realistic" ? (
        <GroundSkirt
          length={length}
          span={mapFrame(bounds).span}
          width={width}
        />
      ) : null}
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

// The HDR sky: scene-wide image light in Ghibli, reflections only (glass,
// water; see setReflectionEnvironment) in realistic, where the texture
// <Environment> installs is taken off scene.environment again. <Environment>
// is keyed by style, so switching back to Ghibli re-installs it.
const ReflectionSource = ({ mapStyle }: { mapStyle: MapStyle }) => {
  useFrame(({ scene }) => {
    if (!scene.environment) {
      return;
    }

    setReflectionEnvironment(scene.environment);

    if (mapStyle === "realistic") {
      scene.environment = null;
    }
  });

  return null;
};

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

// Map mode's Clash-of-Clans camera lives in ./map-camera (fixed pitch and
// azimuth, drag-anywhere pan with momentum and rubber-band edges, zoom to
// cursor, tap / list fly-to).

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
  const [forward] = useState(() => new Vector3());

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

    if (mapStyle === "realistic") {
      fitHaze(fog, camera, forward, distance, span);
    } else {
      fog.near = distance + span * FOG_NEAR_PER_SPAN;
      fog.far = distance + span * FOG_FAR_PER_SPAN;
    }

    const near = MathUtils.clamp(distance * NEAR_PER_METRE, NEAR_MIN, NEAR_MAX);
    const far = Math.max(distance + span * FAR_PER_SPAN, fog.far * 1.05);

    if (camera.near !== near || camera.far !== far) {
      camera.near = near;
      camera.far = far;
      camera.updateProjectionMatrix();
    }
  });

  return (
    <fog
      args={[
        mapStyle === "ghibli" ? GHIBLI_FOG_COLOR : FOG_COLOR,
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

// Mounts landmark GLBs once the camera comes within range, at most one new
// model per check, nearest first, so their prepare and upload work lands in
// separate tasks. The downloads themselves already run in parallel
// (preloadLandmarks); waiting on each one serially cost ~1 s per model. In
// Explore the render distance decides how far away a model is worth loading.
const LandmarkProximity = ({
  active,
  landmarks,
  loadedIds,
  mapLoadDistance,
  explore,
  onNear,
}: {
  /** False until the base layers are in; a tapped landmark still loads. */
  active: boolean;
  landmarks: readonly PlacedModel[];
  loadedIds: ReadonlySet<string>;
  mapLoadDistance: number;
  explore: boolean;
  onNear: (id: string) => void;
}) => {
  const elapsed = useRef(0);
  const [probe] = useState(() => new Vector3());

  useFrame(({ camera }, delta) => {
    elapsed.current += delta;

    if (!active || elapsed.current < LANDMARK_CHECK_INTERVAL) {
      return;
    }

    elapsed.current = 0;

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

// Start every landmark download at once after the base layers; useGLTF
// caches the parsed result, so LandmarkProximity's staggered mounts resolve
// from memory instead of each waiting for its own request.
const preloadLandmarks = (urls: readonly string[]) => {
  for (const url of urls) {
    preloadCompressedGLTF(url);
  }
};

/** Base layers are in once the deferred ones settle (or there are none). */
const baseLayersReady = (
  eagerReady: boolean,
  layersReady: boolean,
  deferredCount: number
) => layersReady || (eagerReady && deferredCount === 0);

const LandmarkPreload = ({
  active,
  urls,
}: {
  active: boolean;
  urls: readonly string[];
}) => {
  const key = urls.join("\n");
  useEffect(() => {
    if (active) {
      preloadLandmarks(key.split("\n").filter(Boolean));
    }
  }, [active, key]);

  return null;
};

const LoadingStatus = () => {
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
  onDone,
}: {
  layers: readonly { id: string; url: string; clip: boolean }[];
  clipPlanes: Plane[];
  mapStyle: MapStyle;
  /** Fires once every layer has loaded and had its paint window. */
  onDone: () => void;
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

  return layers.slice(0, count).map(({ id, url, clip }, index) => (
    <Suspense fallback={null} key={id}>
      <GltfModel
        clipPlanes={clip ? clipPlanes : NO_CLIP_PLANES}
        mapStyle={mapStyle}
        url={url}
      />
      {index === count - 1 ? (
        <DelayedReadySignal
          onReady={index === layers.length - 1 ? onDone : advance}
        />
      ) : null}
    </Suspense>
  ));
};

// Offices and food spots both fly the camera; hotspots adapt to the Landmark shape.
const focusFor = (
  { landmarks, hotspots }: Manifest,
  selectedId: string | null
): Landmark | null => {
  const landmark = landmarks.find(({ id }) => id === selectedId);

  if (landmark) {
    return landmark;
  }

  const hotspot = hotspots.find(({ id }) => id === selectedId);

  return hotspot
    ? {
        height: hotspot.height,
        id: hotspot.id,
        name: hotspot.name,
        tagline: hotspot.tagline,
        url: "",
        x: hotspot.x,
        z: hotspot.z,
      }
    : null;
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

interface ExploreConfig {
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
  // Base layers all in: landmark downloads start only now, so they do not
  // compete with avenue / lods for bandwidth and the main thread.
  const [layersReady, setLayersReady] = useState(false);

  const markLayersReady = useCallback(() => {
    // User Timing marks: the benchmark (scripts/bench) reads these.
    performance.mark("blr:layers-ready");
    setLayersReady(true);
  }, []);

  // The style toggle is a Map control: Explore keeps its own (Ghibli) look.
  const sceneStyle: MapStyle = explore ? "ghibli" : mapStyle;
  const { profile, quality } = useGraphics();
  const { bounds, landmarks, layers } = manifest;
  const [clipPlanes] = useState(() => boundsClipPlanes(bounds));
  const { span } = mapFrame(bounds);
  const { outskirts } = manifest;

  const cameraBounds = useMemo(
    () => cameraBoundsFor(bounds, outskirts),
    [bounds, outskirts]
  );

  const primaryLayer =
    layers.find(({ id }) => id === "district") ??
    layers.find(({ eager }) => eager) ??
    layers[0];

  const deferredLayers = layers.filter((layer) => layer !== primaryLayer);

  const baseReady = baseLayersReady(
    eagerReady,
    layersReady,
    deferredLayers.length
  );

  const mapItems = useMemo(() => buildMapItems(manifest), [manifest]);
  const focus = focusFor(manifest, selectedId);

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
            key={`environment-${sceneStyle}`}
          />
          <ReflectionSource mapStyle={sceneStyle} />
          {sceneStyle === "ghibli" ? (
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
            <>
              <color args={[FOG_COLOR]} attach="background" />
              <hemisphereLight
                args={[HEMI_SKY, HEMI_GROUND, HEMI_INTENSITY]}
                key="realistic-fill"
              />
            </>
          )}
          <PerfProbe />
          <GraphicsGovernor active={eagerReady} />
          <InstanceCulling explore={explore !== null} />
          <Sun bounds={bounds} mapStyle={sceneStyle} />
          <Atmosphere
            key={`fog-${sceneStyle}`}
            mapStyle={sceneStyle}
            span={span}
          />
          {outskirts ? null : (
            <PlateBase bounds={bounds} mapStyle={sceneStyle} />
          )}
          <Suspense fallback={null}>
            {primaryLayer ? (
              <GltfModel
                clipPlanes={primaryLayer.clip ? clipPlanes : NO_CLIP_PLANES}
                mapStyle={sceneStyle}
                url={primaryLayer.url}
              />
            ) : null}
            <ReadySignal
              onReady={() => {
                performance.mark("blr:eager-ready");
                setEagerReady(true);
              }}
            />
          </Suspense>
          {eagerReady ? (
            <StaggeredLayers
              clipPlanes={clipPlanes}
              layers={deferredLayers}
              mapStyle={sceneStyle}
              onDone={markLayersReady}
            />
          ) : null}
          {eagerReady &&
            models.flatMap(({ id, url }) =>
              loadedIds.has(id)
                ? [
                    <Suspense fallback={null} key={id}>
                      <GltfModel
                        clipPlanes={clipPlanes}
                        mapStyle={sceneStyle}
                        url={url}
                      />
                    </Suspense>,
                  ]
                : []
            )}
          {explore ? null : (
            <MapPins
              items={mapItems}
              onPreload={onRequestLandmark}
              onSelect={onSelect}
              selectedId={selectedId}
              span={span}
            />
          )}
          <LandmarkPreload
            active={baseReady}
            urls={models.map(({ url }) => url)}
          />
          <LandmarkProximity
            active={baseReady}
            explore={explore !== null}
            landmarks={models}
            loadedIds={loadedIds}
            mapLoadDistance={span * LANDMARK_LOAD_PER_SPAN}
            onNear={onRequestLandmark}
          />
          {explore ? null : (
            <MapCameraRig
              bounds={cameraBounds}
              focus={focus}
              hotspots={manifest.hotspots}
              landmarks={landmarks}
              onSelect={onSelect}
            />
          )}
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
          {sceneStyle === "ghibli" ? (
            <GhibliEffects
              bounds={bounds}
              explore={explore !== null}
              key={`effects-ghibli-${quality}`}
              painterly={painterly}
              profile={profile}
            />
          ) : (
            <RealisticEffects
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
