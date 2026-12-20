import {
  BufferAttribute,
  MeshDepthMaterial,
  Uniform,
  Vector2,
  Vector4,
} from "three";
import type {
  BufferGeometry,
  Material,
  Mesh,
  WebGLProgramParametersWithUniforms,
  InterleavedBufferAttribute,
} from "three";

// Vertex wind for vegetation and cloth. One set of shared uniforms drives
// every patched material (toon and realistic) and the matching shadow depth
// materials, so a swaying crown and its shadow always move together.
//
// Each patched geometry gets a per-vertex `windLever` (metres): how far the
// vertex is from the part that holds still. Trees measure height above the
// tree origin, bushes and grass the height above the lowest point of their
// clump, cloth the drop below the highest point (where it is tied on).
// A geometry without the attribute reads 0 and never moves.

/** Integrated wind clock: advances faster in stronger wind, never jumps. */
export const windTime = new Uniform(0);

/** Unit direction the wind blows toward (x, z). */
export const windDirection = new Uniform(new Vector2(0.8, -0.6));

/** 0..1 steady strength. */
export const windStrength = new Uniform(0.3);

/** 0..1 gust on top. */
export const windGust = new Uniform(0);

/** Centre (x, z) of the swaying area: the player in Explore. */
export const windFocus = new Uniform(new Vector2(0, 0));

/** (full-effect radius, zero-effect radius) m around the focus. */
export const windCullRange = new Uniform(new Vector2(1e6, 1e6 + 1));

export type WindKind =
  | "tree"
  | "smallTree"
  | "smallTrunk"
  | "canopy"
  | "palm"
  | "bush"
  | "grass"
  | "cloth"
  | "awning"
  | "dapple";

// Per-kind response, sent as one vec4 uniform per material so every kind
// shares a single shader program: (family, reach m, amplitude m, flutter).
// Families: 1 tree bend, 2 bush / grass, 3 cloth, 4 ground dapple.
const FAMILY_TREE = 1;
const FAMILY_BUSH = 2;
const FAMILY_CLOTH = 3;
const FAMILY_DAPPLE = 4;

const KIND_RESPONSE: Record<
  WindKind,
  readonly [number, number, number, number]
> = {
  awning: [FAMILY_CLOTH, 1, 0.035, 0.018],
  bush: [FAMILY_BUSH, 1.4, 0.07, 0.012],
  canopy: [FAMILY_TREE, 10, 0.26, 1],
  cloth: [FAMILY_CLOTH, 1, 0.12, 0.05],
  dapple: [FAMILY_DAPPLE, 1, 0.07, 0],
  grass: [FAMILY_BUSH, 0.9, 0.11, 0.012],
  // Palm fronds bend exactly like the palm trunk (same reach and
  // amplitude) so the hub never lifts off; only the flutter differs.
  palm: [FAMILY_TREE, 10, 0.26, 2.2],
  // Low avenue planting peaks at ~3.3 m: a short reach so it visibly moves.
  smallTree: [FAMILY_TREE, 4.5, 0.26, 1],
  smallTrunk: [FAMILY_TREE, 4.5, 0.26, 0],
  tree: [FAMILY_TREE, 10, 0.26, 0],
};

// People's clothes (street_cloth_*, constr_cloth_*), signs, posters and
// logos never move: brand marks must not warp.
const NO_WIND =
  /^(?:img_|decal_)|logo|sign|neon|board|street_cloth|constr_cloth|mokobara/u;

// Merged meshes hold many plants under one origin, so their phase must come
// from the vertex position instead of the node / instance origin.
const MERGED = /^avenue_|fr_bush|ax_shrub/u;

// Material names (GLB) → wind behaviour. First match wins.
const WIND_RULES: readonly (readonly [RegExp, WindKind])[] = [
  [/palm_leaf/u, "palm"],
  [/avenue_trunk/u, "smallTrunk"],
  [/^avenue_leaf_[a-d]$/u, "smallTree"],
  [/dr_bark_vc|palm_bark/u, "tree"],
  [/avenue_(?:tabebuia|gulmohar|rain|tall)_leaf|tree_leaf_cards/u, "canopy"],
  [/avenue_dapple|dapple_shade/u, "dapple"],
  [/avenue_bloom|^reed$|fern|avenue_leaf_dry/u, "grass"],
  [/fr_bush|ax_shrub|shrub_|bougainvillea|snake_plant/u, "bush"],
  [/fr_awn|awning|umb_/u, "awning"],
  [/^cloth_\d$|tarp|constr_net|marigold|jasmine|kinara_leaf|flag/u, "cloth"],
];

export const windKindFor = (materialName: string): WindKind | null => {
  if (NO_WIND.test(materialName)) {
    return null;
  }

  for (const [pattern, kind] of WIND_RULES) {
    if (pattern.test(materialName)) {
      return kind;
    }
  }

  return null;
};

// Amplitudes in metres. Gentle: a 10 m crown leans ~5 cm in the steady
// breeze and ~25 cm in a strong gust (peak to peak roughly double that).
// Timing: the clock runs ~0.85-1.3 per second, so crowns sway at ~0.35-0.5 Hz,
// branches at ~1 Hz and leaf flutter at ~2-3 Hz.
// GLSL
const WIND_GLSL = `
uniform float windTime;
uniform vec2 windDirection;
uniform float windStrength;
uniform float windGust;
uniform vec4 windResponse;
uniform float windMerged;
uniform vec2 windFocus;
uniform vec2 windCullRange;
attribute float windLever;

float windHash( vec2 p ) {
  return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 );
}

// Smooth value noise: continuous phase across merged meshes, no tearing.
float windNoise( vec2 p ) {
  vec2 i = floor( p );
  vec2 f = fract( p );
  f = f * f * ( 3.0 - 2.0 * f );
  return mix(
    mix( windHash( i ), windHash( i + vec2( 1.0, 0.0 ) ), f.x ),
    mix( windHash( i + vec2( 0.0, 1.0 ) ), windHash( i + vec2( 1.0, 1.0 ) ), f.x ),
    f.y
  );
}

vec3 windOffset( vec3 world, vec3 root, float lever ) {
  // Far from the player nothing is visibly moving: skip the work.
  float fade = 1.0 - smoothstep( windCullRange.x, windCullRange.y, distance( world.xz, windFocus ) );
  if ( fade <= 0.0 || lever <= 0.0 ) {
    return vec3( 0.0 );
  }
  float family = windResponse.x;
  float reach = windResponse.y;
  float amp = windResponse.z;
  float flutter = windResponse.w;
  vec2 dir = windDirection;
  vec2 across = vec2( -dir.y, dir.x );
  float along = dot( world.xz, dir );
  float side = dot( world.xz, across );
  // Per-plant phase: instances and node-placed plants hash their origin;
  // merged meshes use smooth noise of the vertex position (~9 m patches for
  // trees, ~3 m for hedges) so neighbours never move in lockstep.
  float phase = windMerged > 0.5
    ? windNoise( world.xz * ( family < 1.5 ? 0.11 : 0.33 ) ) * 9.4
    : windHash( floor( root.xz * 0.37 ) + 0.5 ) * 6.2831;
  phase += sin( side * 0.11 ) * 0.9;
  float t = windTime;
  // Gust fronts drift across the district at walking-wind pace, a soft
  // modulation instead of a pumping on/off.
  float front = 0.7 + 0.3 * sin( along * 0.05 - t * 0.3 + sin( side * 0.07 ) );
  float push = windStrength * 0.6 + windGust * front;
  float wave = along * 0.045 - t * 2.4 + phase;
  float sway = sin( wave ) * 0.55 + sin( wave * 2.37 + 1.3 ) * 0.2;
  float swirl = sin( wave * 1.31 + 2.1 ) * 0.35;
  vec3 offset = vec3( 0.0 );
  if ( family < 1.5 ) {
    // Trees: whole-plant bend, quadratic in height then linear (tall crowns
    // keep bending without running away); leaves flutter on top.
    float b = lever / reach;
    float bend = min( b < 1.0 ? b * b : 2.0 * b - 1.0, 3.2 );
    float lean = push * 0.7 + sway * ( 0.25 + 0.35 * push );
    offset.xz = ( dir * lean + across * swirl * ( 0.2 + 0.3 * push ) ) * amp * bend;
    offset.y = -0.5 * dot( offset.xz, offset.xz ) / max( lever, 1.0 );
    if ( flutter > 0.0 ) {
      float flutterW = clamp( lever / 4.0, 0.0, 1.0 ) * ( 0.35 + push ) * flutter;
      vec3 fp = world * vec3( 4.3, 3.7, 5.1 );
      offset += vec3(
        sin( t * 15.0 + fp.x + fp.y ),
        sin( t * 12.5 + fp.y + fp.z ) * 0.6,
        sin( t * 17.0 + fp.z + fp.x )
      ) * 0.05 * flutterW;
    }
  } else if ( family < 2.5 ) {
    // Bushes and grass: short levers, quicker and springier.
    float bend = clamp( lever / reach, 0.0, 1.6 );
    bend *= bend;
    float quick = sin( wave * 1.9 + t * 3.0 ) * 0.4;
    float lean = push * 0.6 + ( sway + quick ) * ( 0.3 + 0.4 * push );
    offset.xz = ( dir * lean + across * swirl * 0.4 ) * amp * bend;
    vec3 fp = world * vec3( 3.1, 2.3, 2.7 );
    offset += vec3( sin( t * 13.0 + fp.x + fp.y ), 0.0, sin( t * 11.0 + fp.z + fp.y ) )
      * flutter * bend * ( 0.4 + push );
  } else if ( family < 3.5 ) {
    // Cloth hangs from its highest point: the free edge billows downwind
    // and flaps; awnings are stretched, so only their valance ripples.
    float w = clamp( lever, 0.0, 1.5 );
    float ripple = sin( t * 6.3 - lever * 4.0 + along * 1.7 + phase )
      + 0.5 * sin( t * 9.1 - lever * 6.5 + side * 2.3 );
    offset.xz = dir * ( push * 0.8 + sway * 0.4 ) * amp * w;
    offset += vec3( dir.x, 0.7, dir.y ) * ripple * flutter * w * ( 0.35 + push );
  } else {
    // Baked canopy dapple on the ground drifts with the crowns overhead.
    offset.xz = dir * ( push * 0.5 + sway * 0.6 ) * amp * lever;
  }
  return offset * fade;
}
`;

// GLSL
const WIND_APPLY = `#include <begin_vertex>
{
  mat4 windModel = modelMatrix;
  #ifdef USE_INSTANCING
    windModel = modelMatrix * instanceMatrix;
  #endif
  mat3 windBasis = mat3( windModel );
  float windScale2 = max( dot( windBasis[ 0 ], windBasis[ 0 ] ), 1e-8 );
  vec3 windWorld = ( windModel * vec4( transformed, 1.0 ) ).xyz;
  vec3 windRoot = windModel[ 3 ].xyz;
  vec3 windShift = windOffset( windWorld, windRoot, windLever * sqrt( windScale2 ) );
  // World offset back to object space (rotation + uniform scale).
  transformed += transpose( windBasis ) * windShift / windScale2;
}`;

const responseUniform = (kind: WindKind) =>
  new Uniform(new Vector4(...KIND_RESPONSE[kind]));

const mergedUniform = (merged: boolean) => new Uniform(merged ? 1 : 0);

interface WindUniforms {
  response: Uniform<Vector4>;
  merged: Uniform<number>;
}

const makeUniforms = (kind: WindKind, materialName: string): WindUniforms => ({
  merged: mergedUniform(MERGED.test(materialName)),
  response: responseUniform(kind),
});

/** Patches a shader's vertex stage with the wind displacement. */
const injectWind = (
  shader: WebGLProgramParametersWithUniforms,
  { response, merged }: WindUniforms
) => {
  shader.uniforms.windTime = windTime;
  shader.uniforms.windDirection = windDirection;
  shader.uniforms.windStrength = windStrength;
  shader.uniforms.windGust = windGust;
  shader.uniforms.windResponse = response;
  shader.uniforms.windMerged = merged;
  shader.uniforms.windFocus = windFocus;
  shader.uniforms.windCullRange = windCullRange;
  shader.vertexShader = shader.vertexShader
    .replace("#include <common>", `#include <common>\n${WIND_GLSL}`)
    .replace("#include <begin_vertex>", WIND_APPLY);
};

// Dev switches for A/B tests, set before load: `__windDisabled` turns all
// wind off; `__windShaderDisabled` / `__windParticlesDisabled` one half.
declare global {
  interface Window {
    __windDisabled?: boolean;
    __windShaderDisabled?: boolean;
    __windParticlesDisabled?: boolean;
  }
}

export const windEnabled = (): boolean =>
  typeof window === "undefined" || window.__windDisabled !== true;

const windShaderEnabled = (): boolean =>
  windEnabled() &&
  (typeof window === "undefined" || window.__windShaderDisabled !== true);

export const windParticlesEnabled = (): boolean =>
  windEnabled() &&
  (typeof window === "undefined" || window.__windParticlesDisabled !== true);

// --- geometry levers -------------------------------------------------------

const TREE_KINDS = new Set<WindKind>([
  "tree",
  "smallTree",
  "smallTrunk",
  "canopy",
  "palm",
]);

const HANGING_KINDS = new Set<WindKind>(["cloth", "awning"]);
const BUSH_CELL = 1.6;
const CLOTH_CELL = 1.2;

type PositionAttribute = BufferAttribute | InterleavedBufferAttribute;

const cellKey = (cx: number, cz: number) => `${cx},${cz}`;

// Cell anchors (highest / lowest y per cell) are blended bilinearly between
// cell centres, so hang depth varies smoothly and never steps at a grid line.
const cellLevers = (
  position: PositionAttribute,
  cell: number,
  hanging: boolean
): Float32Array => {
  const { count } = position;
  const extreme = new Map<string, number>();

  for (let i = 0; i < count; i += 1) {
    const key = cellKey(
      Math.floor(position.getX(i) / cell),
      Math.floor(position.getZ(i) / cell)
    );

    const y = position.getY(i);
    const current = extreme.get(key);

    if (current === undefined || (hanging ? y > current : y < current)) {
      extreme.set(key, y);
    }
  }

  const levers = new Float32Array(count);

  for (let i = 0; i < count; i += 1) {
    const y = position.getY(i);
    // Position relative to cell centres.
    const gx = position.getX(i) / cell - 0.5;
    const gz = position.getZ(i) / cell - 0.5;
    const x0 = Math.floor(gx);
    const z0 = Math.floor(gz);
    const fx = gx - x0;
    const fz = gz - z0;
    let sum = 0;
    let weight = 0;

    for (let corner = 0; corner < 4; corner += 1) {
      const dx = corner % 2;
      const dz = Math.floor(corner / 2);
      const w = (dx ? fx : 1 - fx) * (dz ? fz : 1 - fz);
      const found = extreme.get(cellKey(x0 + dx, z0 + dz));

      if (found !== undefined && w > 0) {
        sum += found * w;
        weight += w;
      }
    }

    const anchor = weight > 0 ? sum / weight : y;
    levers[i] = Math.max(0, hanging ? anchor - y : y - anchor);
  }

  return levers;
};

const leversFor = (geometry: BufferGeometry, kind: WindKind) => {
  if (!geometry.hasAttribute("position")) {
    return null;
  }

  const position: PositionAttribute = geometry.getAttribute("position");
  const { count } = position;

  if (kind === "dapple") {
    return new Float32Array(count).fill(1);
  }

  if (TREE_KINDS.has(kind)) {
    // Trees are modelled with their origin at the foot of the trunk.
    // Crown cards modelled below the origin (tree_leaf_cards reaches
    // -1.4 m) are lifted so they bend with their neighbours.
    let minY = 0;

    if (kind === "canopy") {
      for (let i = 0; i < count; i += 1) {
        minY = Math.min(minY, position.getY(i));
      }
    }

    const levers = new Float32Array(count);

    for (let i = 0; i < count; i += 1) {
      levers[i] = Math.max(0, position.getY(i) - minY);
    }

    return levers;
  }

  const hanging = HANGING_KINDS.has(kind);

  return cellLevers(position, hanging ? CLOTH_CELL : BUSH_CELL, hanging);
};

const leveredGeometries = new WeakSet<BufferGeometry>();

export const ensureWindLevers = (geometry: BufferGeometry, kind: WindKind) => {
  if (leveredGeometries.has(geometry)) {
    return;
  }

  leveredGeometries.add(geometry);
  const levers = leversFor(geometry, kind);

  if (levers) {
    geometry.setAttribute("windLever", new BufferAttribute(levers, 1));
  }
};

// --- materials -------------------------------------------------------------

const patchedMaterials = new WeakSet<Material>();

/** Adds wind to a lit material (idempotent, chains any existing hook). */
export const patchWindMaterial = (material: Material, kind: WindKind) => {
  if (patchedMaterials.has(material)) {
    return;
  }

  patchedMaterials.add(material);
  const previous = material.onBeforeCompile.bind(material);
  const previousKey = material.customProgramCacheKey.bind(material);
  const uniforms = makeUniforms(kind, material.name);
  material.userData.windKind = kind;
  material.onBeforeCompile = (shader, renderer) => {
    previous(shader, renderer);
    injectWind(shader, uniforms);
  };

  // Every kind shares one program; the response uniform differs per material.
  material.customProgramCacheKey = () => `${previousKey()}|wind`;
  material.needsUpdate = true;
};

// Shadow casters need a depth material with the same displacement, or the
// shadow stays put while the crown moves. three copies map / alphaTest /
// side / clipping from the lit material each frame; one depth material per
// lit material keeps those uniforms from being shared between meshes.
const depthMaterials = new WeakMap<Material, MeshDepthMaterial>();

const windDepthMaterial = (material: Material, kind: WindKind) => {
  const cached = depthMaterials.get(material);

  if (cached) {
    return cached;
  }

  const depth = new MeshDepthMaterial();
  depth.name = `${material.name}~wind-depth`;
  const uniforms = makeUniforms(kind, material.name);
  depth.onBeforeCompile = (shader) => injectWind(shader, uniforms);
  depth.customProgramCacheKey = () => "wind-depth";
  depthMaterials.set(material, depth);

  return depth;
};

const windKindOfMesh = (mesh: Mesh): WindKind | null => {
  const material = Array.isArray(mesh.material)
    ? mesh.material[0]
    : mesh.material;

  return material ? windKindFor(material.name) : null;
};

/**
 * Gives a mesh wind: levers on its geometry, patched material(s) and a
 * matching shadow depth material. Safe to call on every style change.
 */
export const applyWind = (mesh: Mesh) => {
  if (!windShaderEnabled()) {
    return;
  }

  const kind = windKindOfMesh(mesh);

  if (!kind) {
    return;
  }

  ensureWindLevers(mesh.geometry, kind);

  const materials = Array.isArray(mesh.material)
    ? mesh.material
    : [mesh.material];

  for (const material of materials) {
    patchWindMaterial(material, kind);
  }

  const [first] = materials;

  if (first && mesh.castShadow !== false) {
    mesh.customDepthMaterial = windDepthMaterial(first, kind);
  }
};
