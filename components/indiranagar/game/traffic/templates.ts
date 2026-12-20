// Vehicle / walker templates from public/indiranagar/vehicles.glb, turned into
// instanced draw sets. Each template root (veh_*, walker_*, dog_*, cow_*) has
// body meshes plus `wheel_<i>` / `leg_<i>` nodes whose origin is the axle or
// hip. Everything of one template that shares a material is merged into one
// InstancedMesh; a per-vertex `aPivot` (xyz pivot, w = wheel radius or
// -(leg + 1)) and a per-instance `aAnim` (distance rolled, gait phase) let the
// vertex shader spin wheels and swing legs with no extra draw calls.

import {
  Box3,
  BufferAttribute,
  CanvasTexture,
  DoubleSide,
  DynamicDrawUsage,
  Group,
  InstancedBufferAttribute,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  PlaneGeometry,
  Vector3,
} from "three";
import type { BufferGeometry, Material, Object3D } from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { assetUrl } from "../../asset-url";

export const VEHICLES_URL = assetUrl("/indiranagar/vehicles.glb");

export type TemplateKind =
  | "auto"
  | "car"
  | "scooter"
  | "bike"
  | "bus"
  | "walker"
  | "dog"
  | "cow";

const KIND_PREFIX: [RegExp, TemplateKind][] = [
  [/^veh_auto/u, "auto"],
  [/^veh_car/u, "car"],
  [/^veh_scooter/u, "scooter"],
  [/^veh_bike/u, "bike"],
  [/^veh_bus/u, "bus"],
  [/^walker_/u, "walker"],
  [/^dog_/u, "dog"],
  [/^cow_/u, "cow"],
];

const PART_NAME = /^(?:wheel|leg)_\d/u;

const CAPACITY: Record<TemplateKind, number> = {
  auto: 40,
  bike: 24,
  bus: 8,
  car: 24,
  cow: 2,
  dog: 3,
  scooter: 24,
  walker: 6,
};

export interface Template {
  name: string;
  kind: TemplateKind;
  index: number;
  length: number;
  width: number;
  height: number;
  capacity: number;
  /** Instances in use this frame. */
  count: number;
  matrices: InstancedBufferAttribute;
  anim: InstancedBufferAttribute;
  meshes: InstancedMesh[];
}

/** Leg swing amplitude (radians, < 2) per template kind. */
const LEG_SWING: Record<TemplateKind, number> = {
  auto: 0,
  bike: 0,
  bus: 0,
  car: 0,
  cow: 0.28,
  dog: 0.55,
  scooter: 0,
  walker: 0.42,
};

const PIVOT_PATCH_KEY = "trafficPivot";

const PIVOT_HEAD = `attribute vec4 aPivot;
attribute vec2 aAnim;
float trafficAngle() {
  if ( aPivot.w > 0.0 ) {
    return aAnim.x / aPivot.w;
  }
  if ( aPivot.w < -0.5 ) {
    // w = -(leg + 1 + amplitude / 2): integer part is the leg, fraction the swing.
    float code = -aPivot.w;
    float leg = floor( code ) - 1.0;
    float amplitude = fract( code ) * 2.0;
    float phase = ( leg == 1.0 || leg == 2.0 ) ? 3.14159 : 0.0;
    return sin( aAnim.y + phase ) * amplitude;
  }
  return 0.0;
}
vec3 trafficRotate( vec3 v, float angle ) {
  float c = cos( angle );
  float s = sin( angle );
  return vec3( v.x, c * v.y - s * v.z, s * v.y + c * v.z );
}
`;

/** Adds the wheel-spin / leg-swing vertex code on top of whatever the material already does. */
export const patchPivotMaterial = (material: Material) => {
  // Transparent double-sided vehicle parts (plates, glass, bus livery) are
  // thin shells: three's back-then-front pair re-evaluates the program twice
  // per draw for no visible gain, so draw them in one pass.
  if (material.transparent && material.side === DoubleSide) {
    material.forceSinglePass = true;
  }

  if (material.userData[PIVOT_PATCH_KEY]) {
    return;
  }

  material.userData[PIVOT_PATCH_KEY] = true;
  const previous = material.onBeforeCompile.bind(material);
  const previousKey = material.customProgramCacheKey.bind(material);
  material.onBeforeCompile = (shader, renderer) => {
    previous(shader, renderer);
    shader.vertexShader = `${PIVOT_HEAD}${shader.vertexShader}`
      .replace(
        "#include <beginnormal_vertex>",
        `#include <beginnormal_vertex>
float trafficA = trafficAngle();
objectNormal = trafficRotate( objectNormal, trafficA );`
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
transformed = aPivot.xyz + trafficRotate( transformed - aPivot.xyz, trafficAngle() );`
      );
  };

  material.customProgramCacheKey = () => `${previousKey()}-traffic-pivot`;
  material.needsUpdate = true;
};

const kindOf = (name: string): TemplateKind | null => {
  for (const [re, kind] of KIND_PREFIX) {
    if (re.test(name)) {
      return kind;
    }
  }

  return null;
};

const partOf = (object: Object3D, root: Object3D): Object3D | null => {
  let node: Object3D | null = object;

  while (node && node !== root) {
    if (PART_NAME.test(node.name)) {
      return node;
    }

    node = node.parent;
  }

  return null;
};

// Merge needs identical attribute sets: keep what every piece has, make
// colour 4-wide, and give colourless pieces white.
const normaliseAttributes = (geometries: BufferGeometry[]) => {
  const common = new Set(Object.keys(geometries[0].attributes));

  for (const g of geometries) {
    for (const name of common) {
      if (!(name in g.attributes)) {
        common.delete(name);
      }
    }
  }

  for (const g of geometries) {
    for (const name of Object.keys(g.attributes)) {
      if (!common.has(name) && name !== "color") {
        g.deleteAttribute(name);
      }
    }

    const color = g.getAttribute("color");
    const { count } = g.getAttribute("position");
    const rgba = new Float32Array(count * 4);

    for (let i = 0; i < count; i += 1) {
      rgba[i * 4] = color ? color.getX(i) : 1;
      rgba[i * 4 + 1] = color ? color.getY(i) : 1;
      rgba[i * 4 + 2] = color ? color.getZ(i) : 1;
      rgba[i * 4 + 3] = color && color.itemSize === 4 ? color.getW(i) : 1;
    }

    g.setAttribute("color", new BufferAttribute(rgba, 4));
  }
};

// Vertex-coloured materials that look alike under the painted (toon) grade
// fold into one draw: lamps into matte, gloss and chrome into paint.
const FOLD_INTO = new Map([
  ["pv_gloss", "pv_paint"],
  ["pv_lamp", "pv_matte"],
  ["pv_metal", "pv_paint"],
]);

const foldMaterials = (byMaterial: Map<Material, BufferGeometry[]>) => {
  const byName = new Map<string, Material>();

  for (const material of byMaterial.keys()) {
    byName.set(material.name, material);
  }

  for (const [material, list] of byMaterial) {
    const target = byName.get(FOLD_INTO.get(material.name) ?? "");

    if (!target) {
      continue;
    }

    byMaterial.get(target)?.push(...list);
    byMaterial.delete(material);
  }
};

const box = new Box3();
const size = new Vector3();
const origin = new Vector3();

const buildTemplate = (
  root: Object3D,
  kind: TemplateKind,
  index: number
): Template | null => {
  root.updateMatrixWorld(true);
  const inverseRoot = new Matrix4().copy(root.matrixWorld).invert();
  const byMaterial = new Map<Material, BufferGeometry[]>();
  const bounds = new Box3();
  root.traverse((object) => {
    if (!(object instanceof Mesh) || Array.isArray(object.material)) {
      return;
    }

    const relative = new Matrix4().multiplyMatrices(
      inverseRoot,
      object.matrixWorld
    );

    const geometry = object.geometry.clone().applyMatrix4(relative);
    const flat = geometry.index ? geometry.toNonIndexed() : geometry;
    const { count } = flat.getAttribute("position");
    const pivot = new Float32Array(count * 4);
    const part = partOf(object, root);

    if (part) {
      const wheel = part.name.startsWith("wheel");
      const which = Number(part.name.charAt(wheel ? 6 : 4));

      const partMatrix = new Matrix4().multiplyMatrices(
        inverseRoot,
        part.matrixWorld
      );

      origin.setFromMatrixPosition(partMatrix);
      let w = -(Number(which) + 1 + LEG_SWING[kind] / 2);

      if (wheel) {
        flat.computeBoundingBox();
        box.copy(flat.boundingBox ?? box.makeEmpty());
        box.getSize(size);
        w = Math.max(size.y / 2, 0.05);
      }

      for (let i = 0; i < count; i += 1) {
        pivot[i * 4] = origin.x;
        pivot[i * 4 + 1] = origin.y;
        pivot[i * 4 + 2] = origin.z;
        pivot[i * 4 + 3] = w;
      }
    }

    flat.setAttribute("aPivot", new BufferAttribute(pivot, 4));
    flat.computeBoundingBox();

    if (flat.boundingBox) {
      bounds.union(flat.boundingBox);
    }

    const list = byMaterial.get(object.material) ?? [];
    list.push(flat);
    byMaterial.set(object.material, list);
  });
  foldMaterials(byMaterial);

  if (byMaterial.size === 0) {
    return null;
  }

  const capacity = CAPACITY[kind];

  const matrices = new InstancedBufferAttribute(
    new Float32Array(capacity * 16),
    16
  );

  matrices.setUsage(DynamicDrawUsage);
  const anim = new InstancedBufferAttribute(new Float32Array(capacity * 2), 2);
  anim.setUsage(DynamicDrawUsage);
  const meshes: InstancedMesh[] = [];

  for (const [material, list] of byMaterial) {
    normaliseAttributes(list);
    const merged = mergeGeometries(list, false);

    if (!merged) {
      continue;
    }

    merged.setAttribute("aAnim", anim);
    patchPivotMaterial(material);
    const mesh = new InstancedMesh(merged, material, capacity);
    mesh.instanceMatrix = matrices;
    mesh.count = 0;
    mesh.frustumCulled = false;
    // Shadow-map casting cost ~15 fps with 100+ movers; soft blob shadows
    // (createBlobShadows) ground them instead.
    mesh.castShadow = false;
    mesh.receiveShadow = true;
    mesh.name = `traffic.${root.name}.${material.name}`;
    meshes.push(mesh);
  }

  bounds.getSize(size);

  return {
    anim,
    capacity,
    count: 0,
    height: size.y,
    index,
    kind,
    length: size.z,
    matrices,
    meshes,
    name: root.name,
    width: size.x,
  };
};

export interface BlobShadows {
  mesh: InstancedMesh;
  count: number;
  capacity: number;
}

export interface TemplateSet {
  group: Group;
  templates: Template[];
  byKind: Map<TemplateKind, Template[]>;
  blobs: BlobShadows;
}

const BLOB_CAPACITY = 320;
const BLOB_TEXTURE_SIZE = 64;
const BLOB_OPACITY = 0.5;

/** Soft contact shadow under every mover: one instanced, depth-sorted-free quad. */
const createBlobShadows = (): BlobShadows => {
  const canvas = document.createElement("canvas");
  canvas.width = BLOB_TEXTURE_SIZE;
  canvas.height = BLOB_TEXTURE_SIZE;
  const context = canvas.getContext("2d");

  if (context) {
    const half = BLOB_TEXTURE_SIZE / 2;

    const gradient = context.createRadialGradient(
      half,
      half,
      0,
      half,
      half,
      half
    );

    gradient.addColorStop(0, "rgba(26,20,38,1)");
    gradient.addColorStop(0.55, "rgba(26,20,38,0.75)");
    gradient.addColorStop(1, "rgba(26,20,38,0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, BLOB_TEXTURE_SIZE, BLOB_TEXTURE_SIZE);
  }

  const geometry = new PlaneGeometry(1, 1).rotateX(-Math.PI / 2);

  const material = new MeshBasicMaterial({
    depthWrite: false,
    map: new CanvasTexture(canvas),
    opacity: BLOB_OPACITY,
    polygonOffset: true,
    polygonOffsetFactor: -2,
    transparent: true,
  });

  const mesh = new InstancedMesh(geometry, material, BLOB_CAPACITY);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.count = 0;
  mesh.frustumCulled = false;
  mesh.name = "traffic.blob-shadows";
  mesh.renderOrder = 1;

  return { capacity: BLOB_CAPACITY, count: 0, mesh };
};

export const buildTemplates = (scene: Object3D): TemplateSet => {
  const group = new Group();
  group.name = "traffic";
  const templates: Template[] = [];
  const roots = [...scene.children];

  for (const root of roots) {
    const kind = kindOf(root.name);

    if (!kind) {
      continue;
    }

    const template = buildTemplate(root, kind, templates.length);

    if (template) {
      templates.push(template);

      for (const mesh of template.meshes) {
        group.add(mesh);
      }
    }
  }

  const byKind = new Map<TemplateKind, Template[]>();

  for (const template of templates) {
    const list = byKind.get(template.kind) ?? [];
    list.push(template);
    byKind.set(template.kind, list);
  }

  const blobs = createBlobShadows();
  group.add(blobs.mesh);

  return { blobs, byKind, group, templates };
};

/** Pushes this frame's instance counts and buffers to the GPU. */
export const flushTemplates = (set: TemplateSet) => {
  set.blobs.mesh.count = set.blobs.count;
  set.blobs.mesh.instanceMatrix.needsUpdate = true;

  for (const template of set.templates) {
    template.matrices.needsUpdate = true;
    template.anim.needsUpdate = true;

    for (const mesh of template.meshes) {
      mesh.count = template.count;
      mesh.visible = template.count > 0;
    }
  }
};
