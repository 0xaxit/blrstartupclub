// What the follow camera must not pass through, beyond the district ground
// mesh and the 2D colliders: the avenue's facades and the office / hotspot
// GLBs ("solids", snapped against like walls). Instanced street props (tree
// trunks, poles, parked vehicles) are deliberately not indexed: pulling the
// arm in for each one made the view pump along the footpath. Canopies,
// decals, litter, cables and other see-through dressing are ignored.
//
// Scenes are indexed a little at a time (a few ms per task) so the first
// frames of Explore never stall on BVH builds.

import { Box3, DoubleSide, InstancedMesh, Mesh, Ray, Vector3 } from "three";
import type { BufferGeometry, Matrix4, Object3D } from "three";
import { MeshBVH } from "three-mesh-bvh";

const MAX_LEAF_TRIS = 16;

// Solids narrower than this (world footprint, metres, both axes) are poles
// and posts the camera ignores.
const THIN_SOLID = 0.4;

// Per-task indexing budget, ms.
const INDEX_BUDGET_MS = 4;

// Dressing the camera should see through or never bump into.
const SEE_THROUGH =
  /leaf|shrub|decal|debris|reed|litter|trash|cable|wire|flat_|grass|bloom|oil|mark_|flag|bunting|glow|light_cone|shadow/iu;

// Shared by every BVH user in Explore; survives leaving and re-entering.
const bvhCache = new WeakMap<BufferGeometry, MeshBVH>();

export const bvhFor = (geometry: BufferGeometry): MeshBVH => {
  let bvh = bvhCache.get(geometry);

  if (!bvh) {
    bvh = new MeshBVH(geometry, { targetLeafSize: MAX_LEAF_TRIS });
    bvhCache.set(geometry, bvh);
  }

  return bvh;
};

export interface SolidMesh {
  bvh: MeshBVH;
  box: Box3;
  inverse: Matrix4;
  world: Matrix4;
  /** The GLB scene it came from; ignored while that scene is unmounted. */
  root: Object3D;
}

export interface CameraObstacles {
  solids: SolidMesh[];
  /** Scene roots already queued, with a disposer for their jobs. */
  roots: Map<Object3D, () => void>;
}

export const createCameraObstacles = (): CameraObstacles => ({
  roots: new Map(),
  solids: [],
});

const seeThrough = (mesh: Mesh) =>
  SEE_THROUGH.test(mesh.name) ||
  [mesh.material]
    .flat()
    .some(
      (material) => SEE_THROUGH.test(material.name) || material.alphaTest > 0
    );

const indexSolid = (mesh: Mesh, root: Object3D): SolidMesh => {
  mesh.updateWorldMatrix(true, false);
  const { geometry } = mesh;
  geometry.computeBoundingBox();
  const box = (geometry.boundingBox ?? new Box3()).clone();
  box.applyMatrix4(mesh.matrixWorld);

  return {
    box,
    bvh: bvhFor(geometry),
    inverse: mesh.matrixWorld.clone().invert(),
    root,
    world: mesh.matrixWorld.clone(),
  };
};

/**
 * Queues a GLB scene for indexing. Returns a disposer that stops the queue
 * and drops everything it added.
 */
export const indexScene = (
  obstacles: CameraObstacles,
  root: Object3D
): (() => void) => {
  const existing = obstacles.roots.get(root);

  if (existing) {
    return existing;
  }

  const queue: Mesh[] = [];
  root.traverse((object) => {
    const wanted =
      object instanceof Mesh &&
      !(object instanceof InstancedMesh) &&
      object.geometry.attributes.position &&
      !seeThrough(object);

    if (wanted) {
      queue.push(object);
    }
  });
  let cancelled = false;
  let timer = 0;

  const step = () => {
    const started = performance.now();

    while (queue.length > 0 && performance.now() - started < INDEX_BUDGET_MS) {
      const mesh = queue.shift();

      if (!mesh) {
        break;
      }

      const solid = indexSolid(mesh, root);
      const { min, max } = solid.box;
      // Poles, posts and sign stems never block the camera, as in GTA.
      const thin = max.x - min.x < THIN_SOLID && max.z - min.z < THIN_SOLID;

      if (!thin) {
        obstacles.solids.push(solid);
      }
    }

    if (!cancelled && queue.length > 0) {
      timer = window.setTimeout(step, 0);
    }
  };

  timer = window.setTimeout(step, 0);

  const dispose = () => {
    cancelled = true;
    window.clearTimeout(timer);
    obstacles.solids = obstacles.solids.filter((s) => s.root !== root);
    obstacles.roots.delete(root);
  };

  obstacles.roots.set(root, dispose);

  return dispose;
};

const ray = new Ray();
const localRay = new Ray();
const boxPoint = new Vector3();
const hitPoint = new Vector3();

const isMounted = (root: Object3D) => {
  let node: Object3D | null = root;

  while (node) {
    if (!node.visible) {
      return false;
    }

    if (!node.parent) {
      // Only the R3F scene root has no parent once mounted.
      return node.type === "Scene";
    }

    node = node.parent;
  }

  return false;
};

/** Distance along a ray to the first solid surface, capped at `max`. */
export const solidDistance = (
  solids: readonly SolidMesh[],
  origin: Vector3,
  direction: Vector3,
  max: number
): number => {
  ray.origin.copy(origin);
  ray.direction.copy(direction);
  let best = max;
  let lastRoot: Object3D | null = null;
  let lastMounted = false;

  for (const solid of solids) {
    const entry = ray.intersectBox(solid.box, boxPoint);

    if (!entry || entry.distanceTo(origin) > best) {
      continue;
    }

    if (solid.root !== lastRoot) {
      lastRoot = solid.root;
      lastMounted = isMounted(solid.root);
    }

    if (!lastMounted) {
      continue;
    }

    localRay.copy(ray).applyMatrix4(solid.inverse);
    const hit = solid.bvh.raycastFirst(localRay, DoubleSide);

    if (!hit) {
      continue;
    }

    hitPoint.copy(hit.point).applyMatrix4(solid.world);
    best = Math.min(best, hitPoint.distanceTo(origin));
  }

  return best;
};
