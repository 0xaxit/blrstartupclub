import {
  BufferAttribute,
  BufferGeometry,
  Color,
  InstancedMesh,
  Matrix3,
  Matrix4,
  Mesh,
  SkinnedMesh,
  Vector3,
  Vector4,
} from "three";
import type { Box3, Material, Object3D, TypedArray } from "three";

import { windKindFor } from "./game/wind/wind-shader";
import { colorlessSignature, isPlainStandard } from "./gltf-materials";
import { isInstanceChunk } from "./instance-chunks";
import { toonNameClass } from "./toon-materials";

// Static batching for the district, avenue, props and landmark GLBs.
//
// The exports keep one node per prop or facade part, so the map drew ~2,000
// plain meshes twice a frame (colour + sun shadow). Plain meshes in the same
// spatial cell are baked into one mesh in the GLB root's space, so each cell
// still frustum-culls on its own in Explore. Meshes merge when they share a
// material, or when their materials differ only in base colour: the colour
// then moves into a vertex colour on a white copy of the material, which
// shades identically in both styles (diffuse = colour x map x vertex colour).
//
// Left alone, because something else depends on them being separate:
//  - instanced meshes and their Explore cells (instance-chunks.ts, traffic)
//  - vegetation and cloth with wind (per-plant sway phase, levers in local
//    space, particle-sim's tree anchors)
//  - blended materials (per-object back-to-front sorting)
//  - thin posts and poles: the follow camera ignores solids narrower than
//    THIN_SOLID (game/player/camera-obstacles.ts), which a merged cell is not
//  - meshes with children, multi-material meshes, morph targets, custom draw
//    ranges and anything without an index

/** Edge of a batching cell (metres). Small enough to cull, big enough to merge. */
const CELL_SIZE = 100;

/** Matches camera-obstacles.ts THIN_SOLID: keep poles individually indexed. */
const THIN_SOLID = 0.4;

/**
 * Mirrors camera-obstacles.ts SEE_THROUGH, which tests mesh and material
 * names: matching meshes only merge with each other and keep a member's name.
 */
const SEE_THROUGH_NAME =
  /leaf|shrub|decal|debris|reed|litter|trash|cable|wire|flat_|grass|bloom|oil|mark_|flag|bunting|glow|light_cone|shadow/iu;

const MAX_UINT16_VERTICES = 65_535;
const BATCH_SUFFIX = "~batch";
const TRIANGLE = 3;
const RGB = 3;
const RGBA = 4;

type BatchMesh = Mesh<BufferGeometry, Material>;

const batchedRoots = new WeakSet<Object3D>();

/** Vertex colours only reach the shader when the material asks for them. */
const usedAttributes = (mesh: BatchMesh): string[] =>
  Object.keys(mesh.geometry.attributes)
    .filter((name) => name !== "color" || mesh.material.vertexColors)
    .toSorted();

/** Only called for attributes attributeSignature() saw as BufferAttributes. */
const bufferAttribute = (
  geometry: BufferGeometry,
  name: string
): BufferAttribute => {
  const attribute = geometry.getAttribute(name);

  if (!(attribute instanceof BufferAttribute)) {
    throw new TypeError(`Batching expects a plain "${name}" attribute`);
  }

  return attribute;
};

const attributeSignature = (mesh: BatchMesh): string | null => {
  const parts: string[] = [];

  for (const name of usedAttributes(mesh)) {
    const attribute = mesh.geometry.getAttribute(name);

    if (!(attribute instanceof BufferAttribute)) {
      // Interleaved attributes would need de-interleaving; none ship today.
      return null;
    }

    parts.push(
      `${name}:${attribute.itemSize}:${attribute.array.constructor.name}:${attribute.normalized}`
    );
  }

  return parts.join(",");
};

const isDefaultDrawRange = (geometry: BufferGeometry) =>
  geometry.drawRange.start === 0 &&
  geometry.drawRange.count === Number.POSITIVE_INFINITY;

const isMergeable = (object: Object3D): object is BatchMesh => {
  if (
    !(object instanceof Mesh) ||
    object instanceof InstancedMesh ||
    object instanceof SkinnedMesh ||
    isInstanceChunk(object)
  ) {
    return false;
  }

  const { geometry, material } = object;

  if (
    Array.isArray(material) ||
    material.transparent ||
    !object.visible ||
    object.children.length > 0 ||
    geometry.index === null ||
    Object.keys(geometry.morphAttributes).length > 0 ||
    !isDefaultDrawRange(geometry) ||
    Object.hasOwn(object, "onBeforeRender") ||
    object.userData.noBatch === true
  ) {
    return false;
  }

  return windKindFor(material.name) === null;
};

/**
 * Materials that may trade their colour for vertex colours: untouched
 * standard materials whose name carries no colour rule of its own.
 */
const colorClass = (material: Material): string | null => {
  if (!isPlainStandard(material)) {
    return null;
  }

  const nameClass = toonNameClass(material.name);

  if (nameClass === null) {
    return null;
  }

  return `${nameClass}|${SEE_THROUGH_NAME.test(material.name)}|${colorlessSignature(material)}`;
};

interface Candidate {
  mesh: BatchMesh;
  relative: Matrix4;
}

interface Group {
  candidates: Candidate[];
  colorClass: string | null;
}

const groupKey = (
  mesh: BatchMesh,
  box: Box3,
  signature: string,
  shared: string
): string => {
  const cellX = Math.floor((box.min.x + box.max.x) / 2 / CELL_SIZE);
  const cellZ = Math.floor((box.min.z + box.max.z) / 2 / CELL_SIZE);

  return [
    shared,
    signature,
    cellX,
    cellZ,
    mesh.castShadow,
    mesh.receiveShadow,
    mesh.renderOrder,
    mesh.layers.mask,
    mesh.frustumCulled,
    SEE_THROUGH_NAME.test(mesh.name),
  ].join("|");
};

const vector = new Vector3();
const tangent = new Vector4();
const normalMatrix = new Matrix3();
const TRANSFORMED = new Set(["normal", "position", "tangent"]);

const writeTransformed = (
  source: BufferAttribute,
  target: BufferAttribute,
  offset: number,
  name: string,
  matrix: Matrix4,
  flipped: boolean
) => {
  const { count } = source;

  if (name === "position") {
    for (let i = 0; i < count; i += 1) {
      vector.fromBufferAttribute(source, i).applyMatrix4(matrix);
      target.setXYZ(offset + i, vector.x, vector.y, vector.z);
    }

    return;
  }

  if (name === "normal") {
    for (let i = 0; i < count; i += 1) {
      vector.fromBufferAttribute(source, i).applyNormalMatrix(normalMatrix);
      target.setXYZ(offset + i, vector.x, vector.y, vector.z);
    }

    return;
  }

  const handedness = flipped ? -1 : 1;

  for (let i = 0; i < count; i += 1) {
    tangent.fromBufferAttribute(source, i);
    vector.set(tangent.x, tangent.y, tangent.z).transformDirection(matrix);
    target.setXYZW(
      offset + i,
      vector.x,
      vector.y,
      vector.z,
      tangent.w * handedness
    );
  }
};

const copyVertices = (
  source: BufferAttribute,
  target: BufferAttribute,
  offset: number
) => {
  target.array.set(
    source.array.subarray(0, source.count * source.itemSize),
    offset * source.itemSize
  );
};

/** Base colour times any vertex colour the source already had. */
const writeBakedColor = (
  mesh: BatchMesh,
  target: BufferAttribute,
  offset: number
) => {
  const { material } = mesh;

  if (!isPlainStandard(material)) {
    return;
  }

  const { color, vertexColors } = material;
  const { count } = mesh.geometry.getAttribute("position");
  const source = vertexColors ? mesh.geometry.getAttribute("color") : null;

  for (let i = 0; i < count; i += 1) {
    const r = source ? source.getX(i) * color.r : color.r;
    const g = source ? source.getY(i) * color.g : color.g;
    const b = source ? source.getZ(i) * color.b : color.b;

    if (target.itemSize === RGBA) {
      target.setXYZW(offset + i, r, g, b, source ? source.getW(i) : 1);
    } else {
      target.setXYZ(offset + i, r, g, b);
    }
  }
};

const createTarget = (
  source: BufferAttribute,
  vertexCount: number,
  name: string
): BufferAttribute => {
  if (TRANSFORMED.has(name)) {
    return new BufferAttribute(
      new Float32Array(vertexCount * source.itemSize),
      source.itemSize
    );
  }

  // SAFETY: every BufferAttribute array is a typed array, whose constructor
  // takes a length.
  const ArrayType = source.array.constructor as new (
    length: number
  ) => TypedArray;

  return new BufferAttribute(
    new ArrayType(vertexCount * source.itemSize),
    source.itemSize,
    source.normalized
  );
};

const writeIndices = (
  source: ArrayLike<number>,
  index: Uint16Array | Uint32Array,
  indexOffset: number,
  vertexOffset: number,
  flipped: boolean
) => {
  for (let i = 0; i < source.length; i += TRIANGLE) {
    const b = source[i + 1] + vertexOffset;
    const c = source[i + 2] + vertexOffset;
    index[indexOffset + i] = source[i] + vertexOffset;
    // Mirrored nodes render with flipped front faces in three.js; once the
    // mirror is baked into the vertices the winding has to flip instead.
    index[indexOffset + i + 1] = flipped ? c : b;
    index[indexOffset + i + 2] = flipped ? b : c;
  }
};

const mergeCandidates = (
  candidates: Candidate[],
  bakeColor: boolean
): BufferGeometry => {
  let vertexCount = 0;
  let indexCount = 0;

  for (const { mesh } of candidates) {
    vertexCount += mesh.geometry.getAttribute("position").count;
    indexCount += mesh.geometry.index?.count ?? 0;
  }

  const [first] = candidates;
  const merged = new BufferGeometry();
  const targets = new Map<string, BufferAttribute>();

  for (const name of usedAttributes(first.mesh)) {
    if (bakeColor && name === "color") {
      continue;
    }

    const source = bufferAttribute(first.mesh.geometry, name);
    const target = createTarget(source, vertexCount, name);
    targets.set(name, target);
    merged.setAttribute(name, target);
  }

  let colors: BufferAttribute | null = null;

  if (bakeColor) {
    const existing = first.mesh.material.vertexColors
      ? first.mesh.geometry.getAttribute("color")
      : null;

    const itemSize = existing?.itemSize === RGBA ? RGBA : RGB;
    colors = new BufferAttribute(
      new Float32Array(vertexCount * itemSize),
      itemSize
    );
    merged.setAttribute("color", colors);
  }

  const index =
    vertexCount > MAX_UINT16_VERTICES
      ? new Uint32Array(indexCount)
      : new Uint16Array(indexCount);

  let vertexOffset = 0;
  let indexOffset = 0;

  for (const { mesh, relative } of candidates) {
    const { geometry } = mesh;
    const flipped = relative.determinant() < 0;
    normalMatrix.getNormalMatrix(relative);

    for (const [name, target] of targets) {
      const source = bufferAttribute(geometry, name);

      if (TRANSFORMED.has(name)) {
        writeTransformed(source, target, vertexOffset, name, relative, flipped);
      } else {
        // uv, colour, wind levers...: copied bit for bit.
        copyVertices(source, target, vertexOffset);
      }
    }

    if (colors) {
      writeBakedColor(mesh, colors, vertexOffset);
    }

    const source = geometry.index?.array ?? [];
    writeIndices(source, index, indexOffset, vertexOffset, flipped);
    vertexOffset += geometry.getAttribute("position").count;
    indexOffset += source.length;
  }

  merged.setIndex(new BufferAttribute(index, 1));
  merged.computeBoundingBox();
  merged.computeBoundingSphere();

  return merged;
};

// One white, vertex-coloured copy per colour class, shared by every batch.
const bakedMaterials = new Map<string, Material>();
const WHITE = new Color(1, 1, 1);

const bakedMaterial = (source: Material, colorKey: string): Material => {
  let material = bakedMaterials.get(colorKey);

  if (!material && isPlainStandard(source)) {
    const baked = source.clone();
    baked.color.copy(WHITE);
    baked.vertexColors = true;
    material = baked;
    bakedMaterials.set(colorKey, material);
  }

  return material ?? source;
};

export interface BatchStats {
  /** Plain meshes before batching. */
  meshes: number;
  /** Plain meshes folded into a batch. */
  merged: number;
  /** Batches created. */
  batches: number;
}

const collectGroups = (root: Object3D, stats: BatchStats) => {
  root.updateMatrixWorld(true);
  const rootInverse = root.matrixWorld.clone().invert();
  const groups = new Map<string, Group>();
  root.traverse((object) => {
    if (object instanceof Mesh && !(object instanceof InstancedMesh)) {
      stats.meshes += 1;
    }

    if (!isMergeable(object)) {
      return;
    }

    const { geometry } = object;

    if (!geometry.boundingBox) {
      geometry.computeBoundingBox();
    }

    const box = geometry.boundingBox?.clone().applyMatrix4(object.matrixWorld);
    const signature = attributeSignature(object);

    if (!(box && signature)) {
      return;
    }

    const thin =
      box.max.x - box.min.x < THIN_SOLID && box.max.z - box.min.z < THIN_SOLID;

    if (thin) {
      return;
    }

    const color = colorClass(object.material);
    const key = groupKey(object, box, signature, color ?? object.material.uuid);

    const candidate = {
      mesh: object,
      relative: new Matrix4().multiplyMatrices(rootInverse, object.matrixWorld),
    };

    const group = groups.get(key);

    if (group) {
      group.candidates.push(candidate);
    } else {
      groups.set(key, { candidates: [candidate], colorClass: color });
    }
  });

  return groups;
};

/**
 * Bakes plain meshes of a GLB scene into one mesh per material (or colour
 * class) per cell. Idempotent per root. Call once materials are final and
 * castShadow is decided, before per-mesh styling (toon, wind).
 */
export const batchStaticMeshes = (root: Object3D): BatchStats => {
  const stats: BatchStats = { batches: 0, merged: 0, meshes: 0 };

  if (batchedRoots.has(root)) {
    return stats;
  }

  batchedRoots.add(root);

  for (const { candidates, colorClass: color } of collectGroups(
    root,
    stats
  ).values()) {
    if (candidates.length < 2) {
      continue;
    }

    const [{ mesh: first }] = candidates;

    const bakeColor =
      color !== null &&
      candidates.some(({ mesh }) => mesh.material !== first.material);

    const material =
      bakeColor && color !== null
        ? bakedMaterial(first.material, color)
        : first.material;

    const batch = new Mesh(mergeCandidates(candidates, bakeColor), material);
    batch.name = `${first.name}${BATCH_SUFFIX}`;
    batch.castShadow = first.castShadow;
    batch.receiveShadow = first.receiveShadow;
    batch.renderOrder = first.renderOrder;
    batch.frustumCulled = first.frustumCulled;
    batch.layers.mask = first.layers.mask;
    batch.userData.batchedMeshes = candidates.length;
    root.add(batch);

    for (const { mesh } of candidates) {
      mesh.removeFromParent();
    }

    stats.batches += 1;
    stats.merged += candidates.length;
  }

  return stats;
};

/**
 * Static GLB content never moves: compute every matrix once and stop three
 * from recomposing and re-multiplying ~5,000 matrices each frame (the scene
 * root's own update would otherwise force every descendant). Objects added
 * later (instance cells, overlays) keep their own auto-update flags.
 */
export const freezeStaticMatrices = (root: Object3D) => {
  root.updateMatrixWorld(true);
  root.traverse((object) => {
    object.matrixAutoUpdate = false;
    object.matrixWorldAutoUpdate = false;
  });
};
