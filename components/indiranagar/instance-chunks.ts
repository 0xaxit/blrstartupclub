import {
  Color,
  InstancedMesh,
  Matrix4,
  Mesh,
  PerspectiveCamera,
  Sphere,
  Vector3,
} from "three";
import type {
  BufferGeometry,
  Camera,
  Material,
  Object3D,
  Scene,
  WebGLRenderer,
} from "three";
import { GLTFLoader } from "three-stdlib";

import { assetUrl } from "./asset-url";
import { DEV_HOOKS } from "./dev-hooks";
import { ensureWindLevers } from "./game/wind/wind-shader";
import type { WindKind } from "./game/wind/wind-shader";
import { configureGltfLoader } from "./gltf-loaders";
import { getGraphics } from "./graphics/graphics-settings";
import type { QualityId } from "./graphics/graphics-settings";

// Level of detail and culling for the district's instanced props (parked
// scooters, people, cars, trees, water tanks...).
//
// Each heavy InstancedMesh ("source") is hidden and redrawn as "buckets":
// per spatial cell, one InstancedMesh per detail level. Every instance picks
// its level from its own distance to the camera (with hysteresis), so one
// cell can hold full-detail scooters next to the player and LOD2 ones down
// the street. When every instance of a source sits at one level (the map
// overview), a single whole-source bucket draws it in one call.
//
// LOD1 / LOD2 geometry comes from public/indiranagar/lods.glb, built offline
// by scripts/glb/build-lods.mjs. It loads after the map is up; until then (or
// if it fails, or a source GLB was rebuilt without rebuilding the LODs) every
// instance draws at full detail. Switch distances are baked per mesh from the
// simplifier's measured error (one pixel at 1080p) and scaled here by the
// real screen height, FOV and quality preset.
//
// Small props (people, two-wheelers, litter) never cast shadows; trees, cars
// and tanks still do.

const CHUNK_SUFFIX = "~chunk";
const LODS_URL = assetUrl("/indiranagar/lods.glb");
const LOAD_DELAY_MS = 1500;

// Which instanced meshes are managed (same thresholds as build-lods.mjs).
const MIN_TRIANGLES = 60;
const MIN_TOTAL_TRIANGLES = 3000;
const MIN_INSTANCES = 4;

// Sources with fewer instances stay one cell: more cells only add draws.
const MIN_CELL_INSTANCES = 48;
const CELL_SIZE = 200;
const LEVELS = 3;

// Explore distance culling (metres, times the render-distance setting).
const HARD_CULL_DISTANCE = 600;
const SMALL_PROP_RADIUS = 2.5;
const SMALL_PROP_DISTANCE = 180;

// Culled instances reappear inside the limit and hide again this far past it.
const CULL_HYSTERESIS = 1.1;

// A coarser level returns to finer detail only this far inside its distance.
const LOD_HYSTERESIS = 0.88;

// Shadow casting: props smaller or flatter than this cast none.
const SHADOW_MIN_RADIUS = 1.5;
const SHADOW_MIN_HEIGHT = 0.3;

// Baked LOD distances assume a 1080 px tall view at the explore FOV (64 deg).
const REFERENCE_HEIGHT = 1080;
const REFERENCE_FOV = 64;
const DEG_TO_RAD = Math.PI / 180;

const pixelsPerRadian = (height: number, fov: number) =>
  height / (2 * Math.tan((fov * DEG_TO_RAD) / 2));

const REFERENCE_PIXELS_PER_RADIAN = pixelsPerRadian(
  REFERENCE_HEIGHT,
  REFERENCE_FOV
);

const QUALITY_LOD_BIAS: Record<QualityId, number> = {
  high: 1,
  low: 0.75,
  medium: 0.9,
  ultra: 1.2,
};

const MIN_SCREEN_FACTOR = 0.4;
const MAX_SCREEN_FACTOR = 2;

// Bias snaps to this step so the sprint FOV kick cannot re-sort every frame.
const BIAS_STEP = 0.05;

// Re-sort when the camera has moved this far (metres).
const MOVE_STEP = 2;

// While the scene calls updateChunkDistance every frame, buckets do not
// drive themselves from their render callbacks.
const EXTERNAL_GRACE_MS = 250;
const SELF_DRIVE_INTERVAL_MS = 16;

const MATRIX_SIZE = 16;
const COLOR_SIZE = 3;

interface LodLevel {
  /** null: nothing is drawn at this level (every part was pruned). */
  geometry: BufferGeometry | null;
  distance: number;
}

interface LodEntry {
  levels: (LodLevel | undefined)[];
  srcIndices: number;
  srcVertices: number;
}

interface Cell {
  buckets: InstancedMesh[];
  dirty: boolean;
  members: Uint32Array;
}

interface Source {
  casts: boolean;
  cellOf: Uint16Array;
  cells: Cell[];
  centers: Float32Array;
  count: number;
  hidden: Uint8Array;
  inverseWorld: Matrix4;
  levels: Int8Array;
  lods: (LodLevel | undefined)[];
  matrixVersion: number;
  original: InstancedMesh;
  radii: Float32Array;
  small: boolean;
  usingWhole: boolean;
  whole: InstancedMesh[] | null;
  wholeDirty: boolean;
  worldScale: number;
}

interface Thresholds {
  cull: number;
  lod: number[];
}

const sources: Source[] = [];

// Unmanaged instanced props too small to cast shadows.
const shadowless: InstancedMesh[] = [];
const done = new WeakSet<Object3D>();
let lodTable: Map<string, LodEntry> | null = null;
let lodLoadStarted = false;

let explore = false;
let cullScale = 1;
let biasOverride: number | null = null;
let forcedLevel: number | null = null;
let canvasHeight = REFERENCE_HEIGHT;
let lastExternal = Number.NEGATIVE_INFINITY;
let lastSelfDrive = Number.NEGATIVE_INFINITY;
let lastBias = 0;
let forceRefresh = true;
const lastCamera = new Vector3(Number.POSITIVE_INFINITY, 0, 0);

const WHITE = new Color(1, 1, 1);
const IDENTITY = new Matrix4();
const scratchMatrix = new Matrix4();
const scratchCenter = new Vector3();
const boundsMin = new Vector3();
const boundsMax = new Vector3();
const cameraWorld = new Vector3();
const cameraLocal = new Vector3();

export const isInstanceChunk = (object: Object3D) =>
  object.name.endsWith(CHUNK_SUFFIX);

const triangleCount = (geometry: BufferGeometry) =>
  (geometry.index?.count ?? geometry.attributes.position.count) / 3;

// GLTFLoader keeps the raw glTF node name in userData.name.
const sourceKey = (mesh: Object3D): string =>
  String(mesh.userData.name ?? mesh.name);

const allBuckets = (source: Source) => [
  ...source.cells.flatMap((cell) => cell.buckets),
  ...(source.whole ?? []),
];

// --- filling buckets --------------------------------------------------------

const levelGeometry = (source: Source, level: number) =>
  level === 0
    ? source.original.geometry
    : (source.lods[level]?.geometry ?? null);

const growBounds = (source: Source, id: number) => {
  const r = source.radii[id];
  const o = id * 3;
  const { centers } = source;
  boundsMin.set(
    Math.min(boundsMin.x, centers[o] - r),
    Math.min(boundsMin.y, centers[o + 1] - r),
    Math.min(boundsMin.z, centers[o + 2] - r)
  );
  boundsMax.set(
    Math.max(boundsMax.x, centers[o] + r),
    Math.max(boundsMax.y, centers[o + 1] + r),
    Math.max(boundsMax.z, centers[o + 2] + r)
  );
};

const writeBucket = (
  source: Source,
  bucket: InstancedMesh,
  level: number,
  ids: number[]
) => {
  const { original } = source;
  const src = original.instanceMatrix.array;
  const dst = bucket.instanceMatrix.array;
  const srcColor = original.instanceColor?.array;
  const dstColor = bucket.instanceColor?.array;
  boundsMin.setScalar(Number.POSITIVE_INFINITY);
  boundsMax.setScalar(Number.NEGATIVE_INFINITY);

  for (const [slot, id] of ids.entries()) {
    dst.set(
      src.subarray(id * MATRIX_SIZE, (id + 1) * MATRIX_SIZE),
      slot * MATRIX_SIZE
    );

    if (srcColor && dstColor) {
      dstColor.set(
        srcColor.subarray(id * COLOR_SIZE, (id + 1) * COLOR_SIZE),
        slot * COLOR_SIZE
      );
    }

    growBounds(source, id);
  }

  const geometry = levelGeometry(source, level);
  bucket.count = ids.length;
  bucket.visible = ids.length > 0 && geometry !== null;
  bucket.castShadow = source.casts;

  if (geometry && bucket.geometry !== geometry) {
    bucket.geometry = geometry;
  }

  if (ids.length === 0) {
    return;
  }

  bucket.instanceMatrix.needsUpdate = true;

  if (bucket.instanceColor) {
    bucket.instanceColor.needsUpdate = true;
  }

  // Frustum culling uses this sphere; it covers only this bucket's members.
  const sphere = bucket.boundingSphere ?? new Sphere();
  sphere.center.addVectors(boundsMin, boundsMax).multiplyScalar(0.5);
  sphere.radius = boundsMin.distanceTo(boundsMax) / 2;
  bucket.boundingSphere = sphere;
};

const fillBuckets = (
  source: Source,
  buckets: InstancedMesh[],
  members: Uint32Array
) => {
  const byLevel: number[][] = Array.from({ length: LEVELS }, () => []);

  for (const id of members) {
    const level = source.levels[id];

    if (level >= 0) {
      byLevel[level].push(id);
    }
  }

  for (let level = 0; level < LEVELS; level += 1) {
    writeBucket(source, buckets[level], level, byLevel[level]);
  }
};

const hideBuckets = (buckets: InstancedMesh[]) => {
  for (const bucket of buckets) {
    bucket.visible = false;
  }
};

// Other systems hide instances by collapsing them to zero scale (static
// traffic under live traffic); those never enter a bucket.
const readHidden = (source: Source) => {
  const { array } = source.original.instanceMatrix;

  for (let i = 0; i < source.count; i += 1) {
    const o = i * MATRIX_SIZE;

    const collapsed =
      array[o] === 0 &&
      array[o + 1] === 0 &&
      array[o + 2] === 0 &&
      array[o + 5] === 0 &&
      array[o + 10] === 0;

    source.hidden[i] = collapsed ? 1 : 0;
  }

  source.matrixVersion = source.original.instanceMatrix.version;
};

// --- level selection ----------------------------------------------------------

const lodBias = (camera: Camera) => {
  if (biasOverride !== null) {
    return biasOverride;
  }

  const fov = camera instanceof PerspectiveCamera ? camera.fov : REFERENCE_FOV;

  const screen = Math.min(
    MAX_SCREEN_FACTOR,
    Math.max(
      MIN_SCREEN_FACTOR,
      pixelsPerRadian(canvasHeight, fov) / REFERENCE_PIXELS_PER_RADIAN
    )
  );

  const quality = QUALITY_LOD_BIAS[getGraphics().quality] ?? 1;

  return Math.round((screen * quality) / BIAS_STEP) * BIAS_STEP;
};

const thresholdsFor = (source: Source, bias: number): Thresholds => {
  const lod = [0];

  for (let level = 1; level < LEVELS; level += 1) {
    const entry = source.lods[level];
    lod[level] = entry
      ? (entry.distance * bias) / source.worldScale
      : Number.POSITIVE_INFINITY;
  }

  let cull = Number.POSITIVE_INFINITY;

  if (explore) {
    const base = source.small ? SMALL_PROP_DISTANCE : HARD_CULL_DISTANCE;
    cull = (base * cullScale) / source.worldScale;
  } else if (source.small && !getGraphics().profile.mapSmallProps) {
    // Low: people, two-wheelers and litter are a few pixels from the map
    // overview; they appear once the camera is down near street level.
    cull = SMALL_PROP_DISTANCE / source.worldScale;
  }

  return { cull, lod };
};

const forcedLevelFor = (lod: number[]) => {
  let level = Math.min(forcedLevel ?? 0, LEVELS - 1);

  while (level > 0 && !Number.isFinite(lod[level])) {
    level -= 1;
  }

  return level;
};

const pickLevel = (
  distance: number,
  current: number,
  { cull, lod }: Thresholds
) => {
  const reach = current === -1 ? cull : cull * CULL_HYSTERESIS;

  if (distance > reach) {
    return -1;
  }

  if (forcedLevel !== null) {
    return forcedLevelFor(lod);
  }

  let level = 0;

  for (let l = LEVELS - 1; l > 0; l -= 1) {
    if (distance >= lod[l]) {
      level = l;
      break;
    }
  }

  // Stay coarse until clearly inside the finer level's range.
  if (current > level && distance >= lod[current] * LOD_HYSTERESIS) {
    return current;
  }

  return level;
};

// Returns how many instances sit at each level.
const sortInstances = (source: Source, thresholds: Thresholds) => {
  const perLevel = [0, 0, 0];
  const { centers, radii, levels, hidden, cellOf, cells } = source;

  for (let i = 0; i < source.count; i += 1) {
    let level = -1;

    if (hidden[i] === 0) {
      const o = i * 3;

      const distance = Math.max(
        0,
        Math.hypot(
          centers[o] - cameraLocal.x,
          centers[o + 1] - cameraLocal.y,
          centers[o + 2] - cameraLocal.z
        ) - radii[i]
      );

      level = pickLevel(distance, levels[i], thresholds);
    }

    if (level !== levels[i]) {
      levels[i] = level;
      cells[cellOf[i]].dirty = true;
      source.wholeDirty = true;
    }

    if (level >= 0) {
      perLevel[level] += 1;
    }
  }

  return perLevel;
};

const dominantLevel = (perLevel: number[]) => {
  let best = 0;

  for (let level = 1; level < perLevel.length; level += 1) {
    if (perLevel[level] > perLevel[best]) {
      best = level;
    }
  }

  return best;
};

const collapseToLevel = (source: Source, level: number) => {
  const { levels } = source;

  for (let i = 0; i < source.count; i += 1) {
    if (levels[i] >= 0 && levels[i] !== level) {
      levels[i] = level;
      source.wholeDirty = true;
    }
  }
};

const showWhole = (source: Source, whole: InstancedMesh[]) => {
  if (source.usingWhole && !source.wholeDirty) {
    return;
  }

  const all = Uint32Array.from({ length: source.count }, (_, i) => i);
  fillBuckets(source, whole, all);

  for (const cell of source.cells) {
    hideBuckets(cell.buckets);
    cell.dirty = true;
  }

  source.usingWhole = true;
  source.wholeDirty = false;
};

const showCells = (source: Source) => {
  if (source.usingWhole && source.whole) {
    hideBuckets(source.whole);
    source.usingWhole = false;
    source.wholeDirty = true;
  }

  for (const cell of source.cells) {
    if (cell.dirty) {
      fillBuckets(source, cell.buckets, cell.members);
      cell.dirty = false;
    }
  }
};

const updateSource = (source: Source, bias: number) => {
  if (source.original.instanceMatrix.version !== source.matrixVersion) {
    readHidden(source);
    source.wholeDirty = true;

    for (const cell of source.cells) {
      cell.dirty = true;
    }
  }

  cameraLocal.copy(cameraWorld).applyMatrix4(source.inverseWorld);
  const perLevel = sortInstances(source, thresholdsFor(source, bias));
  let levelsInUse = perLevel.filter((n) => n > 0).length;

  // Low, map view: every instance of a source at the level most of them
  // use, so each source is one draw call instead of one per cell and level.
  if (
    !explore &&
    source.whole &&
    levelsInUse > 1 &&
    getGraphics().profile.mapSingleLevel
  ) {
    collapseToLevel(source, dominantLevel(perLevel));
    levelsInUse = 1;
  }

  // One level everywhere (the overview): one draw for the whole source.
  if (source.whole && levelsInUse <= 1) {
    showWhole(source, source.whole);
  } else {
    showCells(source);
  }
};

// Re-assert the shadow policy after anything else may have touched it.
const enforceShadows = () => {
  for (const mesh of shadowless) {
    mesh.castShadow = false;
  }

  for (const source of sources) {
    for (const bucket of allBuckets(source)) {
      bucket.castShadow = source.casts;
    }
  }
};

const runUpdate = (camera: Camera) => {
  camera.getWorldPosition(cameraWorld);
  const bias = lodBias(camera);
  const moved = cameraWorld.distanceToSquared(lastCamera) >= MOVE_STEP ** 2;

  if (!(moved || forceRefresh || bias !== lastBias)) {
    return;
  }

  if (forceRefresh) {
    enforceShadows();
  }

  lastCamera.copy(cameraWorld);
  lastBias = bias;
  forceRefresh = false;

  for (const source of sources) {
    updateSource(source, bias);
  }
};

// Buckets drive the update themselves (the map view has no per-frame hook);
// the first perspective render of a frame re-sorts for the next one.
const onBucketRender = (
  renderer: WebGLRenderer,
  _scene: Scene,
  camera: Camera
) => {
  canvasHeight = renderer.domElement.height || canvasHeight;
  const now = performance.now();
  const sceneDriven = now - lastExternal < EXTERNAL_GRACE_MS;
  const tooSoon = now - lastSelfDrive < SELF_DRIVE_INTERVAL_MS;

  if (sceneDriven || tooSoon || !(camera instanceof PerspectiveCamera)) {
    return;
  }

  lastSelfDrive = now;
  runUpdate(camera);
};

// --- LOD geometry -------------------------------------------------------------

const windKindOf = (material: Material | Material[]) => {
  const first = Array.isArray(material) ? material[0] : material;

  // SAFETY: only patchWindMaterial writes userData.windKind, always a WindKind.
  return first?.userData.windKind as WindKind | undefined;
};

const attachLods = (source: Source) => {
  const entry = lodTable?.get(sourceKey(source.original));
  const { geometry } = source.original;

  const matches =
    entry !== undefined &&
    entry.srcIndices === (geometry.index?.count ?? -1) &&
    entry.srcVertices === geometry.attributes.position.count;

  if (!matches) {
    return;
  }

  source.lods = entry.levels;

  for (const [index, bucket] of allBuckets(source).entries()) {
    const lodGeometry = entry.levels[index % LEVELS]?.geometry;

    if (index % LEVELS === 0 || !lodGeometry) {
      continue;
    }

    bucket.geometry = lodGeometry;
    // Wind sways each vertex by levers derived from the geometry.
    const kind = windKindOf(bucket.material);

    if (kind) {
      ensureWindLevers(lodGeometry, kind);
    }
  }

  forceRefresh = true;
};

interface LodExtras {
  distance?: number;
  empty?: boolean;
  key?: string;
  level?: number;
  srcIndices?: number;
  srcVertices?: number;
}

const lodGeometryOf = (object: Object3D, empty: boolean) => {
  if (empty || !(object instanceof Mesh)) {
    return null;
  }

  const { geometry } = object;

  if (!object.matrixWorld.equals(IDENTITY)) {
    geometry.applyMatrix4(object.matrixWorld);
  }

  geometry.computeBoundingSphere();

  return geometry;
};

const readLodTable = (root: Object3D) => {
  const table = new Map<string, LodEntry>();
  root.updateMatrixWorld(true);
  root.traverse((object) => {
    // SAFETY: userData holds the node extras build-lods.mjs writes; every
    // field is checked for undefined before use.
    const extras = object.userData as LodExtras;
    const { key, level, distance } = extras;

    if (key === undefined || level === undefined || distance === undefined) {
      return;
    }

    const entry = table.get(key) ?? {
      levels: [],
      srcIndices: extras.srcIndices ?? -1,
      srcVertices: extras.srcVertices ?? -1,
    };

    entry.levels[level] = {
      distance,
      geometry: lodGeometryOf(object, extras.empty === true),
    };
    table.set(key, entry);
  });

  return table;
};

const loadLods = async () => {
  const loader = configureGltfLoader(new GLTFLoader());

  try {
    const gltf = await loader.loadAsync(LODS_URL);
    lodTable = readLodTable(gltf.scene);

    for (const source of sources) {
      attachLods(source);
    }
  } catch {
    // LODs only save work: without them every instance draws in full.
    lodTable = new Map();
  }
};

const scheduleLodLoad = () => {
  if (lodLoadStarted || typeof window === "undefined") {
    return;
  }

  lodLoadStarted = true;
  // Let the district and landmark GLBs have the network first.
  // loadLods handles its own failure.
  window.setTimeout(loadLods, LOAD_DELAY_MS);
};

// --- sources ------------------------------------------------------------------

const createBucket = (original: InstancedMesh, capacity: number) => {
  const mesh = new InstancedMesh(
    original.geometry,
    original.material,
    capacity
  );

  mesh.name = `${original.name}${CHUNK_SUFFIX}`;
  mesh.castShadow = original.castShadow;
  mesh.receiveShadow = original.receiveShadow;
  mesh.layers.mask = original.layers.mask;
  mesh.renderOrder = original.renderOrder;
  mesh.position.copy(original.position);
  mesh.quaternion.copy(original.quaternion);
  mesh.scale.copy(original.scale);
  mesh.matrixAutoUpdate = original.matrixAutoUpdate;
  mesh.matrix.copy(original.matrix);

  if (original.instanceColor) {
    // Allocates instanceColor at this capacity.
    mesh.setColorAt(0, WHITE);
  }

  mesh.count = 0;
  mesh.visible = false;
  mesh.boundingSphere = new Sphere();
  mesh.onBeforeRender = onBucketRender;
  original.parent?.add(mesh);

  return mesh;
};

const castsShadow = (geometry: BufferGeometry, scale: number) => {
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
  const box = geometry.boundingBox;
  const radius = (geometry.boundingSphere?.radius ?? 0) * scale;
  const height = box ? (box.max.y - box.min.y) * scale : 0;

  return radius >= SHADOW_MIN_RADIUS && height >= SHADOW_MIN_HEIGHT;
};

const groupIntoCells = (source: Source) => {
  const { count, centers } = source;

  if (count < MIN_CELL_INSTANCES) {
    return [Uint32Array.from({ length: count }, (_, i) => i)];
  }

  const groups = new Map<string, number[]>();
  const cellSize = CELL_SIZE / source.worldScale;

  for (let i = 0; i < count; i += 1) {
    const key = `${Math.floor(centers[i * 3] / cellSize)},${Math.floor(centers[i * 3 + 2] / cellSize)}`;
    const list = groups.get(key);

    if (list) {
      list.push(i);
    } else {
      groups.set(key, [i]);
    }
  }

  return [...groups.values()].map((list) => Uint32Array.from(list));
};

const isManaged = (mesh: InstancedMesh) => {
  const triangles = triangleCount(mesh.geometry);

  return (
    mesh.count >= MIN_INSTANCES &&
    mesh.parent !== null &&
    triangles >= MIN_TRIANGLES &&
    triangles * mesh.count >= MIN_TOTAL_TRIANGLES
  );
};

const createSource = (original: InstancedMesh): Source => {
  const { count, geometry } = original;
  geometry.computeBoundingSphere();
  const localSphere = geometry.boundingSphere ?? new Sphere();
  original.updateWorldMatrix(true, false);
  const worldScale = original.matrixWorld.getMaxScaleOnAxis();
  const centers = new Float32Array(count * 3);
  const radii = new Float32Array(count);
  let maxScale = 0;

  for (let i = 0; i < count; i += 1) {
    original.getMatrixAt(i, scratchMatrix);
    scratchCenter.copy(localSphere.center).applyMatrix4(scratchMatrix);
    scratchCenter.toArray(centers, i * 3);
    const scale = scratchMatrix.getMaxScaleOnAxis();
    radii[i] = localSphere.radius * scale;
    maxScale = Math.max(maxScale, scale);
  }

  return {
    casts: castsShadow(geometry, maxScale * worldScale),
    cellOf: new Uint16Array(count),
    cells: [],
    centers,
    count,
    hidden: new Uint8Array(count),
    inverseWorld: original.matrixWorld.clone().invert(),
    levels: new Int8Array(count),
    lods: [],
    matrixVersion: -1,
    original,
    radii,
    small: localSphere.radius * maxScale * worldScale < SMALL_PROP_RADIUS,
    usingWhole: false,
    whole: null,
    wholeDirty: true,
    worldScale,
  };
};

const manage = (original: InstancedMesh): Source => {
  const source = createSource(original);
  readHidden(source);
  source.cells = groupIntoCells(source).map((members, index) => {
    for (const id of members) {
      source.cellOf[id] = index;
    }

    return {
      buckets: Array.from({ length: LEVELS }, () =>
        createBucket(original, members.length)
      ),
      dirty: true,
      members,
    };
  });

  if (source.cells.length > 1) {
    source.whole = Array.from({ length: LEVELS }, () =>
      createBucket(original, source.count)
    );
  }

  // Full detail everywhere until the first camera update.
  for (const cell of source.cells) {
    fillBuckets(source, cell.buckets, cell.members);
  }

  original.visible = false;

  return source;
};

export const chunkInstancedMeshes = (root: Object3D) => {
  if (done.has(root)) {
    return;
  }

  done.add(root);
  const meshes: InstancedMesh[] = [];
  root.traverse((object) => {
    if (object instanceof InstancedMesh && !isInstanceChunk(object)) {
      meshes.push(object);
    }
  });

  // This module owns every instanced prop's shadow policy: gltf-prepare
  // leaves InstancedMesh.castShadow alone.
  for (const mesh of meshes) {
    if (isManaged(mesh)) {
      const source = manage(mesh);
      sources.push(source);
      attachLods(source);
      // Hidden; its buckets draw (and cast) instead.
      mesh.castShadow = false;
    } else if (
      castsShadow(mesh.geometry, mesh.matrixWorld.getMaxScaleOnAxis())
    ) {
      mesh.castShadow = true;
    } else {
      mesh.castShadow = false;
      shadowless.push(mesh);
    }
  }

  forceRefresh = true;
  scheduleLodLoad();
};

// Explore switches on distance culling; the map overview draws everything
// (on Low, all but the small props; see thresholdsFor).
export const setChunkedInstances = (enabled: boolean) => {
  explore = enabled;
  forceRefresh = true;
};

/**
 * Re-sorts instances into detail levels around the camera; cheap when the
 * camera has not moved. `scale` is the render-distance multiplier on the
 * explore culling radii. Buckets also drive themselves from their render
 * callbacks, so views that never call this still get LOD.
 */
export const updateChunkDistance = (camera: Camera, scale = 1) => {
  lastExternal = performance.now();

  if (scale !== cullScale) {
    cullScale = scale;
    forceRefresh = true;
  }

  runUpdate(camera);
};

// --- dev handle -----------------------------------------------------------------

interface ChunkStats {
  buckets: number;
  castingTriangles: number;
  instancesByLevel: {
    culled: number;
    lod0: number;
    lod1: number;
    lod2: number;
  };
  lodsLoaded: boolean;
  sources: number;
  sourcesWithLods: number;
  visibleBuckets: number;
  visibleTriangles: number;
}

const stats = (): ChunkStats => {
  const byLevel = [0, 0, 0, 0];
  let buckets = 0;
  let visibleBuckets = 0;
  let visibleTriangles = 0;
  let castingTriangles = 0;

  for (const source of sources) {
    for (const level of source.levels) {
      byLevel[level + 1] += 1;
    }

    for (const bucket of allBuckets(source)) {
      buckets += 1;

      if (bucket.visible) {
        const triangles = triangleCount(bucket.geometry) * bucket.count;
        visibleBuckets += 1;
        visibleTriangles += triangles;
        castingTriangles += bucket.castShadow ? triangles : 0;
      }
    }
  }

  return {
    buckets,
    castingTriangles,
    instancesByLevel: {
      culled: byLevel[0],
      lod0: byLevel[1],
      lod1: byLevel[2],
      lod2: byLevel[3],
    },
    lodsLoaded: lodTable !== null,
    sources: sources.length,
    sourcesWithLods: sources.filter((s) => s.lods.length > 0).length,
    visibleBuckets,
    visibleTriangles,
  };
};

declare global {
  interface Window {
    /** Dev: LOD / culling stats and A/B overrides for the instanced props. */
    __chunks?: {
      forceLevel: (level: number | null) => void;
      setBias: (bias: number | null) => void;
      stats: () => ChunkStats;
    };
  }
}

if (DEV_HOOKS && typeof window !== "undefined") {
  window.__chunks = {
    forceLevel: (level) => {
      forcedLevel = level;
      forceRefresh = true;
    },
    setBias: (bias) => {
      biasOverride = bias;
      forceRefresh = true;
    },
    stats,
  };
}
