"use client";

import { useGLTF } from "@react-three/drei";
import { useLayoutEffect } from "react";
import {
  Box3,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
} from "three";
import type { Material, Object3D, Plane } from "three";

import { batchStaticMeshes, freezeStaticMatrices } from "./gltf-batching";
import {
  assignDepthMaterial,
  canonicalMaterial,
  clippedMaterial,
  crossesPlanes,
  programVariant,
} from "./gltf-materials";
import { chunkInstancedMeshes } from "./instance-chunks";
import type { MapStyle } from "./map-style";
import { applyMapStyle } from "./toon-materials";

const DRACO_DECODER_PATH = "/draco/";
const ALPHA_CUTOFF = 0.5;
const GROUND_DECAL = /dapple|kerbdirt|stains|verge|avenue_mark|crack|rangoli/u;
const DECAL_OFFSET_FACTOR = -1;
const DECAL_OFFSET_UNITS = -4;

// Shadow casting: anything lying flat on the ground (litter, mats, paint)
// or smaller than a shoebox throws a shadow too small to read from the
// street, but still costs a draw in the sun's pass.
const FLAT_CASTER_HEIGHT = 0.08;
const SMALL_CASTER_SIZE = 0.35;

const preparedMaterials = new WeakSet<Material>();
const preparedRoots = new WeakSet<Object3D>();

const isGroundDecal = (material: Material) =>
  material.transparent && GROUND_DECAL.test(material.name);

const prepareMaterial = (material: Material) => {
  if (preparedMaterials.has(material)) {
    return;
  }

  preparedMaterials.add(material);
  material.clippingPlanes = null;
  material.needsUpdate = true;

  if (!(material instanceof MeshStandardMaterial)) {
    return;
  }

  // Ground decals (baked leaf dapple, stains, kerb dirt, lane paint) are
  // soft alpha blends: alpha-testing them turns the dapple (alpha <= 0.5)
  // into black specks that pop in and out as the camera moves. Keep them
  // blended, pulled toward the camera, and out of the shadow map. They lie
  // flat, so one double-sided pass does what three's back-then-front pair
  // did (that pair also re-evaluated the program twice per draw).
  if (isGroundDecal(material)) {
    material.depthWrite = false;
    material.polygonOffset = true;
    material.polygonOffsetFactor = DECAL_OFFSET_FACTOR;
    material.polygonOffsetUnits = DECAL_OFFSET_UNITS;
    material.forceSinglePass = true;

    return;
  }

  // Foliage exports as alpha-blended cards; alpha-test them instead so
  // leaves sort correctly and cast leaf-shaped shadows.
  if (material.transparent) {
    material.transparent = false;
    material.alphaTest = ALPHA_CUTOFF;
    material.depthWrite = true;
  }
};

const instance = new Matrix4();

/** World bounds of a mesh; for instances, of every instance together. */
const meshWorldBox = (mesh: Mesh): Box3 => {
  if (mesh instanceof InstancedMesh) {
    mesh.computeBoundingBox();

    return (mesh.boundingBox ?? new Box3())
      .clone()
      .applyMatrix4(mesh.matrixWorld);
  }

  const { geometry } = mesh;
  geometry.computeBoundingBox();

  return (geometry.boundingBox ?? new Box3())
    .clone()
    .applyMatrix4(mesh.matrixWorld);
};

/** World bounds of one placed copy (a single instance for instanced props). */
const pieceWorldBox = (mesh: Mesh): Box3 => {
  if (!(mesh instanceof InstancedMesh) || mesh.count === 0) {
    return meshWorldBox(mesh);
  }

  const { geometry } = mesh;
  geometry.computeBoundingBox();
  mesh.getMatrixAt(0, instance);

  return (geometry.boundingBox ?? new Box3())
    .clone()
    .applyMatrix4(instance.premultiply(mesh.matrixWorld));
};

const castsShadow = (mesh: Mesh, material: Material): boolean => {
  if (isGroundDecal(material)) {
    return false;
  }

  const box = pieceWorldBox(mesh);

  if (box.isEmpty()) {
    return false;
  }

  const height = box.max.y - box.min.y;
  const size = Math.max(box.max.x - box.min.x, height, box.max.z - box.min.z);

  return height >= FLAT_CASTER_HEIGHT && size >= SMALL_CASTER_SIZE;
};

const forEachMesh = (root: Object3D, visit: (mesh: Mesh) => void) => {
  const meshes: Mesh[] = [];
  root.traverse((object) => {
    if (object instanceof Mesh) {
      meshes.push(object);
    }
  });

  for (const mesh of meshes) {
    visit(mesh);
  }
};

const prepareScene = (root: Object3D, clipPlanes: Plane[]) => {
  if (preparedRoots.has(root)) {
    return;
  }

  preparedRoots.add(root);
  root.updateMatrixWorld(true);
  // 1. Final materials and shadow policy per original node.
  forEachMesh(root, (mesh) => {
    mesh.receiveShadow = true;
    mesh.frustumCulled = true;
    const materials = [mesh.material].flat();

    for (const material of materials) {
      prepareMaterial(material);
    }

    mesh.material = Array.isArray(mesh.material)
      ? mesh.material.map(canonicalMaterial)
      : canonicalMaterial(mesh.material);

    // Instanced props (and their ~chunk buckets) get their shadow policy
    // from instance-chunks, which ran first; only plain meshes are sized up
    // here.
    if (!(mesh instanceof InstancedMesh)) {
      mesh.castShadow = materials.every((material) =>
        castsShadow(mesh, material)
      );
    }
  });
  // 2. Bake same-material neighbours together.
  batchStaticMeshes(root);
  // 3. One program per material (split where instanced and plain meshes
  //    shared one), clip planes only where the plate edge cuts through, and
  //    program-stable shadow depth materials.
  forEachMesh(root, (mesh) => {
    const crosses = crossesPlanes(meshWorldBox(mesh), clipPlanes);

    const finalMaterial = (material: Material) => {
      const variant = programVariant(mesh, material);

      return crosses ? clippedMaterial(variant, clipPlanes) : variant;
    };

    mesh.material = Array.isArray(mesh.material)
      ? mesh.material.map(finalMaterial)
      : finalMaterial(mesh.material);
    assignDepthMaterial(mesh);
  });
  freezeStaticMatrices(root);
};

/** A district layer, landmark or hotspot GLB, clipped to the plate and styled. */
export const GltfModel = ({
  url,
  clipPlanes,
  mapStyle,
}: {
  url: string;
  clipPlanes: Plane[];
  mapStyle: MapStyle;
}) => {
  const { scene } = useGLTF(url, DRACO_DECODER_PATH);

  useLayoutEffect(() => {
    chunkInstancedMeshes(scene);
    prepareScene(scene, clipPlanes);
  }, [scene, clipPlanes]);

  useLayoutEffect(() => {
    applyMapStyle(scene, mapStyle);
  }, [scene, mapStyle]);

  return <primitive object={scene} />;
};
