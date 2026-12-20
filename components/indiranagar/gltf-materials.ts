import { InstancedMesh, MeshDepthMaterial } from "three";
import type {
  Box3,
  Material,
  MeshStandardMaterial,
  Plane,
  Texture,
  Mesh,
} from "three";

// Material bookkeeping for the GLB layers: identical materials collapse into
// one, the plate's clip planes go only where geometry crosses the plate edge,
// and shadow casters get depth materials that never change program between
// draws.

// --- dedupe ------------------------------------------------------------------

const TEXTURE_SLOTS = [
  "alphaMap",
  "aoMap",
  "bumpMap",
  "displacementMap",
  "emissiveMap",
  "lightMap",
  "map",
  "metalnessMap",
  "normalMap",
  "roughnessMap",
] as const;

const textureIds = new WeakMap<Texture, number>();
let nextTextureId = 0;

const textureId = (texture: Texture | null): number => {
  if (!texture) {
    return -1;
  }

  let id = textureIds.get(texture);

  if (id === undefined) {
    nextTextureId += 1;
    id = nextTextureId;
    textureIds.set(texture, id);
  }

  return id;
};

// Everything three reads from a MeshStandardMaterial when styling or
// rendering it, except its name and base colour.
const standardParameters = (material: MeshStandardMaterial): unknown[] => [
  material.emissive.getHex(),
  material.emissiveIntensity,
  material.roughness,
  material.metalness,
  material.opacity,
  material.transparent,
  material.alphaTest,
  material.alphaToCoverage,
  material.side,
  material.shadowSide,
  material.vertexColors,
  material.depthWrite,
  material.depthTest,
  material.depthFunc,
  material.blending,
  material.flatShading,
  material.fog,
  material.polygonOffset,
  material.polygonOffsetFactor,
  material.polygonOffsetUnits,
  material.toneMapped,
  material.visible,
  material.colorWrite,
  material.forceSinglePass,
  material.premultipliedAlpha,
  material.dithering,
  material.wireframe,
  material.aoMapIntensity,
  material.envMapIntensity,
  material.normalScale.toArray(),
  material.normalMapType,
  material.bumpScale,
  material.displacementScale,
  material.displacementBias,
  material.lightMapIntensity,
  material.envMap ? textureId(material.envMap) : -1,
  TEXTURE_SLOTS.map((slot) => textureId(material[slot])),
  JSON.stringify(material.userData),
  Object.keys(material.defines ?? {}).length,
  material.clippingPlanes?.length ?? 0,
];

/** A plain glTF MeshStandardMaterial nothing has patched yet. */
export const isPlainStandard = (
  material: Material
): material is MeshStandardMaterial =>
  material.type === "MeshStandardMaterial" &&
  !Object.hasOwn(material, "onBeforeCompile") &&
  !Object.hasOwn(material, "customProgramCacheKey");

/**
 * Parameters shared by materials that differ only in base colour (and name):
 * such materials draw identically once the colour moves into the vertices.
 */
export const colorlessSignature = (material: MeshStandardMaterial): string =>
  JSON.stringify(standardParameters(material));

// The name stays in: toon, wind, decal and camera rules key off names.
const standardSignature = (material: MeshStandardMaterial): string =>
  JSON.stringify([
    material.name,
    material.color.getHex(),
    ...standardParameters(material),
  ]);

const canonicalMaterials = new Map<string, Material>();

/**
 * Returns the first material seen with identical parameters (and name).
 * Only plain MeshStandardMaterials without shader hooks qualify, so every
 * GLB shares, for example, one "ac_grey".
 */
export const canonicalMaterial = (material: Material): Material => {
  if (!isPlainStandard(material)) {
    return material;
  }

  const key = standardSignature(material);
  const found = canonicalMaterials.get(key);

  if (found) {
    return found;
  }

  canonicalMaterials.set(key, material);

  return material;
};

// --- plate clipping ----------------------------------------------------------

const clipVariants = new WeakMap<Material, Material>();

/** True when part of `box` lies on the negative (clipped) side of a plane. */
export const crossesPlanes = (box: Box3, planes: readonly Plane[]): boolean =>
  planes.some(({ normal, constant }) => {
    // The box corner furthest along -normal has the smallest signed distance.
    const x = normal.x >= 0 ? box.min.x : box.max.x;
    const y = normal.y >= 0 ? box.min.y : box.max.y;
    const z = normal.z >= 0 ? box.min.z : box.max.z;

    return normal.x * x + normal.y * y + normal.z * z + constant < 0;
  });

/**
 * The clipped twin of a material. Clip planes add a program variant and
 * per-draw plane uniforms, so only meshes that reach past the plate get it.
 */
export const clippedMaterial = (
  material: Material,
  planes: Plane[]
): Material => {
  let clipped = clipVariants.get(material);

  if (!clipped) {
    clipped = material.clone();
    clipped.clippingPlanes = planes;
    clipVariants.set(material, clipped);
  }

  return clipped;
};

// --- program variants ---------------------------------------------------------

// three keeps one current program per material. When one material is drawn by
// meshes that need different programs (instanced or not, instance colours,
// RGBA vertex colours, tangents), every switch between them re-runs
// WebGLPrograms.getParameters. Each such combination gets its own clone.
const RGBA = 4;
const variantOwners = new WeakMap<Material, string>();
const variants = new WeakMap<Material, Map<string, Material>>();

const programSignature = (mesh: Mesh, material: Material): string => {
  const { attributes } = mesh.geometry;
  const normalMap = "normalMap" in material ? material.normalMap : null;
  const instanced = mesh instanceof InstancedMesh;

  return [
    instanced,
    instanced && mesh.instanceColor !== null,
    material.vertexColors && attributes.color?.itemSize === RGBA,
    Boolean(attributes.tangent && normalMap),
  ].join("");
};

/** The material this mesh should draw with so its program never flips. */
export const programVariant = (mesh: Mesh, material: Material): Material => {
  const signature = programSignature(mesh, material);
  const owner = variantOwners.get(material);

  if (owner === undefined) {
    variantOwners.set(material, signature);

    return material;
  }

  if (owner === signature) {
    return material;
  }

  let bySignature = variants.get(material);

  if (!bySignature) {
    bySignature = new Map();
    variants.set(material, bySignature);
  }

  let variant = bySignature.get(signature);

  if (!variant) {
    variant = material.clone();
    bySignature.set(signature, variant);
  }

  return variant;
};

// --- sun shadow depth materials ----------------------------------------------

// three renders every caster without its own depth material through one
// shared MeshDepthMaterial. Instanced and plain casters (and instances with
// or without colours) need different programs, so that single material was
// re-evaluated (WebGLPrograms.getParameters) every time the shadow pass
// alternated between them: ~190 times a frame. One depth material per kind
// of caster keeps each on a stable program. Alpha-tested casters get one per
// lit material and kind, as three would build itself.
type CasterKind = "instanced" | "instancedColor" | "plain";

const sharedDepth = new Map<CasterKind, MeshDepthMaterial>();
const alphaDepth = new WeakMap<Material, Map<CasterKind, MeshDepthMaterial>>();

const casterKind = (mesh: Mesh): CasterKind => {
  if (!(mesh instanceof InstancedMesh)) {
    return "plain";
  }

  return mesh.instanceColor ? "instancedColor" : "instanced";
};

// three copies alphaTest onto the depth material before each draw, and the
// alphaTest setter bumps the material version whenever it crosses zero, so
// sharing one depth material between cut-out and solid casters recompiles
// its parameters on every switch.
const needsOwnDepth = (material: Material): boolean =>
  material.alphaTest > 0 || material.alphaToCoverage;

const depthMaterialFor = (
  mesh: Mesh,
  material: Material
): MeshDepthMaterial | null => {
  const displaced =
    "displacementMap" in material ? material.displacementMap : null;

  if (displaced || material.clipShadows) {
    return null;
  }

  const kind = casterKind(mesh);

  if (!needsOwnDepth(material)) {
    let depth = sharedDepth.get(kind);

    if (!depth) {
      depth = new MeshDepthMaterial();
      depth.name = `gltf-depth-${kind}`;
      sharedDepth.set(kind, depth);
    }

    return depth;
  }

  let byKind = alphaDepth.get(material);

  if (!byKind) {
    byKind = new Map();
    alphaDepth.set(material, byKind);
  }

  let depth = byKind.get(kind);

  if (!depth) {
    depth = new MeshDepthMaterial();
    depth.name = `gltf-depth-${kind}-alpha`;
    byKind.set(kind, depth);
  }

  return depth;
};

/**
 * Gives a shadow caster a depth material matched to its kind. Wind
 * vegetation replaces it with its own swaying one later (applyWind).
 */
export const assignDepthMaterial = (mesh: Mesh) => {
  const { material } = mesh;

  // A depth material applies to every group of a multi-material mesh.
  if (!mesh.castShadow || mesh.customDepthMaterial || Array.isArray(material)) {
    return;
  }

  const depth = depthMaterialFor(mesh, material);

  if (depth) {
    mesh.customDepthMaterial = depth;
  }
};
