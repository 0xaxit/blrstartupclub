import {
  Color,
  Mesh,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  MeshToonMaterial,
  Uniform,
  Vector3,
  Vector4,
} from "three";
import type { Material, Object3D, Texture } from "three";

import { applyWind } from "./game/wind/wind-shader";
import type { MapStyle } from "./map-style";

// The sun's unshadowed radiance (colour × intensity, linear). The Sun writes
// it every frame; the toon shader divides the shadowed light colour by it to
// recover the shadow term, so cast shadows and N·L share one set of bands.
export const toonSunRadiance = new Uniform(new Color());

// Cel bands: faces below EDGE sit in the cool fill only, faces between EDGE
// and HIGH get MID of the sun, the rest get all of it.
const TOON_EDGE = 0.04;
const TOON_HIGH = 0.34;
const TOON_MID = 0.6;

// Signs and logos keep most of the sun even in shade so brand colours hold.
const TOON_FLAT_FLOOR = 0.72;

// Leaf cards have noisy normals; wrap the light (N·L remapped to 0–1) so a
// crown reads as one lit mass and only cast shadow carves it into tones.
const FOLIAGE_EDGE = 0.3;
const FOLIAGE_HIGH = 0.62;

// Painted albedos are never near-black: a gentle gamma lift in linear space
// opens up asphalt, glass and dark trim into readable, colourful darks.
const ALBEDO_GAMMA = 0.8;

const TOON_LIGHTS = `
varying vec3 vViewPosition;
uniform vec3 toonSunRadiance;

struct ToonMaterial {
  vec3 diffuseColor;
};

float toonLuma( const in vec3 color ) {
  return dot( color, vec3( 0.2126, 0.7152, 0.0722 ) );
}

void RE_Direct_Toon( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
  float unshadowed = max( toonLuma( toonSunRadiance ), 1e-4 );
  float shadow = clamp( toonLuma( directLight.color ) / unshadowed, 0.0, 1.0 );
  float dotNL = dot( geometryNormal, directLight.direction );
  #ifdef TOON_FOLIAGE
    float light = ( dotNL * 0.5 + 0.5 ) * shadow;
    float edge = ${FOLIAGE_EDGE.toFixed(3)};
    float high = ${FOLIAGE_HIGH.toFixed(3)};
  #else
    float light = dotNL * shadow;
    float edge = ${TOON_EDGE.toFixed(3)};
    float high = ${TOON_HIGH.toFixed(3)};
  #endif
  float soft = fwidth( light ) * 0.75 + 0.012;
  float band = ${TOON_MID.toFixed(3)} * smoothstep( edge - soft, edge + soft, light )
    + ${(1 - TOON_MID).toFixed(3)} * smoothstep( high - soft, high + soft, light );
  #ifdef TOON_FLAT
    band = mix( ${TOON_FLAT_FLOOR.toFixed(3)}, 1.0, band );
  #endif
  reflectedLight.directDiffuse += band * toonSunRadiance * BRDF_Lambert( material.diffuseColor );
}

void RE_IndirectDiffuse_Toon( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
  reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}

#define RE_Direct RE_Direct_Toon
#define RE_IndirectDiffuse RE_IndirectDiffuse_Toon
`;

const FLAT_NAME = /^img_|logo|sign|neon|board/u;

const FOLIAGE_NAME =
  /leaf|fern|shrub|calathea|orbifolia|hyacinth|reed|foliage|canopy/u;

type ToonKind = "flat" | "foliage" | "surface";

const toonKind = (name: string): ToonKind => {
  if (FLAT_NAME.test(name)) {
    return "flat";
  }

  return FOLIAGE_NAME.test(name) ? "foliage" : "surface";
};

const TOON_DEFINES: Record<ToonKind, Record<string, string>> = {
  flat: { TOON_FLAT: "" },
  foliage: { TOON_FOLIAGE: "", TOON_LIFT: "" },
  surface: { TOON_LIFT: "" },
};

const ALBEDO_LIFT = `#include <color_fragment>
#ifdef TOON_LIFT
  diffuseColor.rgb = pow( max( diffuseColor.rgb, 0.0 ), vec3( ${ALBEDO_GAMMA.toFixed(3)} ) );
#endif`;

const WATER_NAME = /^water$|puddle/u;
const GLASS_NAME = /glass|window|visor|solar/u;

// Painted stand-ins for surfaces that only read through reflections in PBR:
// toon shading has no environment map, so black glass and water go dead.
const WATER_COLOR = new Color("#3f8ea6");
const GLASS_COLOR = new Color("#46648c");
const GLASS_MIX = 0.55;

// Asphalt textures are near-black for PBR; painted streets are a soft
// lavender-grey, so the texture is brightened and cooled.
const ASPHALT_NAME = /asphalt/u;
const ASPHALT_GAIN = new Color(1.9, 1.85, 2.05);
const DARK_LUMA = 0.12;

const luma = ({ r, g, b }: Color) => r * 0.2126 + g * 0.7152 + b * 0.0722;

const paintedColor = (name: string, color: Color): Color => {
  if (WATER_NAME.test(name)) {
    return WATER_COLOR.clone();
  }

  if (ASPHALT_NAME.test(name)) {
    return color.clone().multiply(ASPHALT_GAIN);
  }

  if (GLASS_NAME.test(name) && luma(color) < DARK_LUMA) {
    return color.clone().lerp(GLASS_COLOR, GLASS_MIX);
  }

  return color.clone();
};

const createToonMaterial = (source: MeshStandardMaterial): MeshToonMaterial => {
  const kind = toonKind(source.name);

  const toon = new MeshToonMaterial({
    alphaMap: source.alphaMap,
    alphaTest: source.alphaTest,
    aoMap: source.aoMap,
    aoMapIntensity: source.aoMapIntensity,
    clippingPlanes: source.clippingPlanes,
    color: paintedColor(source.name, source.color),
    depthTest: source.depthTest,
    depthWrite: source.depthWrite,
    emissive: source.emissive.clone(),
    emissiveIntensity: source.emissiveIntensity,
    emissiveMap: source.emissiveMap,
    fog: source.fog,
    forceSinglePass: source.forceSinglePass,
    map: source.map,
    name: source.name,
    opacity: source.opacity,
    polygonOffset: source.polygonOffset,
    polygonOffsetFactor: source.polygonOffsetFactor,
    polygonOffsetUnits: source.polygonOffsetUnits,
    side: source.side,
    transparent: source.transparent,
    vertexColors: source.vertexColors,
  });

  toon.defines = { ...TOON_DEFINES[kind] };
  toon.onBeforeCompile = (shader) => {
    shader.uniforms.toonSunRadiance = toonSunRadiance;
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <lights_toon_pars_fragment>", TOON_LIGHTS)
      .replace("#include <color_fragment>", ALBEDO_LIFT);
  };

  toon.customProgramCacheKey = () => `indiranagar-toon-${kind}`;

  return toon;
};

// --- realistic (Map default) -------------------------------------------------

// The realistic style keeps the GLB's PBR materials but pushes them from a
// pastel diorama toward a sunlit aerial photograph: painted walls and roofs
// lose most of their chroma so they read as plaster, concrete and weathered
// tile; greens turn olive and dense; roads go neutral grey; glass and water
// turn glossy so they pick up the sky instead of sitting as flat paint.
//
// Every realistic material shares ONE shader program: the albedo grade is
// per-material uniforms, not defines. The Map is CPU bound (~1.6k draws), and
// each program switch costs; one program per kind cost ~4 ms a frame.

interface AlbedoGrade {
  /** Saturation kept on non-green colours. */
  saturation: number;
  /** Linear multiplier on non-green colours. */
  tint: [number, number, number];
  /** Greens (detected per pixel, so batched vertex colours work too). */
  greenSaturation: number;
  greenTint: [number, number, number];
  /**
   * Linear albedo added to near-black colours (fading out by twice this
   * luma), so black paint and granite keep some detail from the air.
   */
  blackLift: number;
  /**
   * Variation strengths: [building palette, green tones, unused]. Batching
   * merges whole blocks into one mesh, so the variation is keyed on the
   * colour the block was painted with (diffuse × vertex colour, constant per
   * building) plus a smooth world-space noise, never on per-mesh uniforms.
   */
  vary: [number, number, number];
}

const scaled = (
  [r, g, b]: [number, number, number],
  k: number
): [number, number, number] => [r * k, g * k, b * k];

const NEUTRAL: [number, number, number] = [1, 1, 1];
const NO_VARY: [number, number, number] = [0, 0, 0];

// Greens lean deep and slightly cool (G well above R): sunlit canopy from
// the air is dense and dark, never lime or olive-yellow.
const CANOPY_GREEN: [number, number, number] = [0.6, 0.8, 0.6];
const LAWN_GREEN: [number, number, number] = [0.6, 0.76, 0.5];

const BLACK_LIFT = 0.045;

const SURFACE_GRADE: AlbedoGrade = {
  blackLift: BLACK_LIFT,
  greenSaturation: 0.6,
  greenTint: scaled(CANOPY_GREEN, 0.9),
  saturation: 0.2,
  tint: NEUTRAL,
  vary: NO_VARY,
};

const WATER_GRADE: AlbedoGrade = {
  blackLift: 0,
  greenSaturation: 0.35,
  greenTint: [0.065, 0.095, 0.12],
  saturation: 0.35,
  tint: [0.065, 0.095, 0.12],
  vary: NO_VARY,
};

const ALBEDO_GRADES = {
  // Floating weed and reeds: dark mats that sit into the water instead of
  // bright lime specks on it.
  aquatic: {
    ...SURFACE_GRADE,
    greenSaturation: 0.5,
    greenTint: [0.3, 0.4, 0.3],
    vary: [0, 0.5, 0],
  },
  // Dense, deep canopy in two or three tones.
  canopy: {
    ...SURFACE_GRADE,
    greenSaturation: 0.95,
    greenTint: CANOPY_GREEN,
    vary: [0, 1, 0],
  },
  // Painted walls and flat concrete roofs: plaster and concrete in a
  // photographic spread (warm white, cream, concrete, grey, grey-blue)
  // instead of the Ghibli pastels. Mint and sage paint counts as green per
  // pixel, so greens get the same treatment as every other colour here.
  facade: {
    ...SURFACE_GRADE,
    greenSaturation: 0.08,
    greenTint: scaled(NEUTRAL, 1.04),
    saturation: 0.08,
    tint: scaled(NEUTRAL, 1.04),
    vary: [1, 0, 0],
  },
  // Logos, signs, glass: untouched.
  flat: {
    blackLift: 0,
    greenSaturation: 1,
    greenTint: NEUTRAL,
    saturation: 1,
    tint: NEUTRAL,
    vary: NO_VARY,
  },
  graded: SURFACE_GRADE,
  // Fresh mown green, a touch lighter than the canopy.
  lawn: {
    ...SURFACE_GRADE,
    greenSaturation: 0.72,
    greenTint: LAWN_GREEN,
    vary: [0, 0.5, 0],
  },
  // Kerbs, footpaths and markings: light, near-neutral concrete and crisp
  // white so the dark carriageway reads between them.
  paving: { ...SURFACE_GRADE, saturation: 0.1, tint: [1.06, 1.06, 1.07] },
  // Dark blue-grey asphalt.
  road: {
    blackLift: 0,
    greenSaturation: 0.08,
    greenTint: [0.4, 0.42, 0.47],
    saturation: 0.08,
    tint: [0.4, 0.42, 0.47],
    vary: NO_VARY,
  },
  // Clay tile and oxide roofs: weathered grey-brown, not coral.
  roof: {
    ...SURFACE_GRADE,
    greenSaturation: 0.14,
    greenTint: [0.86, 0.85, 0.86],
    saturation: 0.14,
    tint: [0.86, 0.85, 0.86],
    vary: [0.5, 0, 0],
  },
  // Mid concrete so the metro viaduct's form and shadows read.
  viaduct: { ...SURFACE_GRADE, saturation: 0.06, tint: [0.34, 0.34, 0.35] },
  // Deep blue-green; the sky reflection does the rest. The shallow bands
  // carry much lighter source colours, so they are pulled down to nearly
  // the same value and read as depth, not as a cyan ring.
  water: WATER_GRADE,
  waterMid: {
    ...WATER_GRADE,
    greenTint: scaled(WATER_GRADE.greenTint, 0.8),
    tint: scaled(WATER_GRADE.tint, 0.8),
  },
  waterShallow: {
    ...WATER_GRADE,
    greenTint: [0.042, 0.056, 0.062],
    tint: [0.042, 0.056, 0.062],
  },
} satisfies Record<string, AlbedoGrade>;

const REAL_LAWN_NAME = /grass|lawn|garden|verge|park_|yard/u;

// Name rules must agree within each group of materials that share a base
// texture: batching may merge such a group under its first member's name
// (asphalt patches go with the tar they share a texture with, flat roofs and
// plain walls share one concrete texture, the avenue frontages another).
const REAL_ROAD_NAME = /asphalt|avenue_road|side_road|avenue_tar|avenue_patch/u;

// Untextured kerbs and markings stay "graded": they may merge with any
// untextured prop, and that grade already keeps them light.
const REAL_PAVING_NAME =
  /^avenue_kerb|footpath|sidewalk|park_path|mark_white|pavers_grey|avenue_slab|avenue_ramp|avenue_drain|tactile/u;

const REAL_FACADE_NAME =
  /^facade_(?!shop)|^plain_|^cream_plaster|^concrete|^roof_(?:coat|slab|white|redoxide|warm|coral_flat)/u;

const REAL_ROOF_NAME = /^roof_coral$|^roof_teal|terracotta/u;
const REAL_AQUATIC_NAME = /hyacinth|reed|scum/u;

// How far G must lead R and B (linear) before a colour counts as green.
const REAL_GREEN_LEAD = 0.035;
const REAL_GLASS_ROUGHNESS = 0.06;
const REAL_GLASS_ENV = 1.1;
const REAL_GLASS_TINT = new Color("#22344a");
const REAL_WATER_ROUGHNESS = 0.05;
const REAL_WATER_ENV = 1.2;
const REAL_WATER_NAME = /^water|puddle/u;
const REAL_GLASS_NAME = /glass|window|win_dark|visor/u;

// Painted-on dirt and fake canopy shade: near-black cut-outs that read as
// holes in the frame once real shadows and AO carry the darkening, so the
// realistic style turns them into faint translucent overlays.
const REAL_OVERLAY_NAME = /dapple|grime|stains/u;
const REAL_OVERLAY_OPACITY = 0.28;

// Building palette noise wavelength and canopy tone patch size (metres).
const REAL_BLOCK_NOISE = 45;
const REAL_ROOF_NOISE = 13;
const REAL_CANOPY_NOISE = 16;

const REAL_VERTEX_PARS = `#include <common>
varying vec3 vRealWorld;`;

const REAL_VERTEX_WORLD = `#include <worldpos_vertex>
{
  vec4 realWorld = vec4( transformed, 1.0 );
  #ifdef USE_BATCHING
    realWorld = batchingMatrix * realWorld;
  #endif
  #ifdef USE_INSTANCING
    realWorld = instanceMatrix * realWorld;
  #endif
  vRealWorld = ( modelMatrix * realWorld ).xyz;
}`;

const REAL_PARS = `#include <color_pars_fragment>
uniform vec4 realBase;
uniform vec4 realGreen;
uniform float realLift;
uniform vec3 realVary;
varying vec3 vRealWorld;

float realHash( vec2 p ) {
  return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 );
}

float realNoise( vec2 p ) {
  vec2 i = floor( p );
  vec2 f = fract( p );
  f = f * f * ( 3.0 - 2.0 * f );
  return mix(
    mix( realHash( i ), realHash( i + vec2( 1.0, 0.0 ) ), f.x ),
    mix( realHash( i + vec2( 0.0, 1.0 ) ), realHash( i + vec2( 1.0, 1.0 ) ), f.x ),
    f.y );
}

// Cyclic, so fract() of a smooth input never makes a seam: warm white,
// cream, pale concrete, light grey, grey-blue (linear multipliers).
vec3 realPalette( float t ) {
  float s = fract( t ) * 5.0;
  vec3 a = vec3( 1.04, 1.0, 0.94 );
  vec3 b = vec3( 1.02, 0.95, 0.84 );
  vec3 c = vec3( 0.86, 0.84, 0.8 );
  vec3 d = vec3( 0.78, 0.79, 0.8 );
  vec3 e = vec3( 0.79, 0.84, 0.92 );
  if ( s < 1.0 ) return mix( a, b, s );
  if ( s < 2.0 ) return mix( b, c, s - 1.0 );
  if ( s < 3.0 ) return mix( c, d, s - 2.0 );
  if ( s < 4.0 ) return mix( d, e, s - 3.0 );
  return mix( e, a, s - 4.0 );
}

// Dark olive -> deep green -> fresh green.
vec3 realGreenTone( float t ) {
  vec3 dark = vec3( 0.66, 0.72, 0.56 );
  vec3 deep = vec3( 0.8, 0.95, 0.82 );
  vec3 fresh = vec3( 1.02, 1.18, 0.86 );
  return t < 0.5 ? mix( dark, deep, t * 2.0 ) : mix( deep, fresh, t * 2.0 - 1.0 );
}`;

const REAL_ALBEDO = `#include <color_fragment>
{
  float realLuma = dot( diffuseColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) );
  float realIsGreen = smoothstep( 0.0, ${REAL_GREEN_LEAD.toFixed(3)},
    diffuseColor.g - max( diffuseColor.r, diffuseColor.b ) );
  float realSaturation = mix( realBase.a, realGreen.a, realIsGreen );
  diffuseColor.rgb = max( mix( vec3( realLuma ), diffuseColor.rgb, realSaturation ), 0.0 );
  diffuseColor.rgb *= mix( realBase.rgb, realGreen.rgb, realIsGreen );
  if ( realVary.x + realVary.y > 0.0 ) {
    vec3 realKey = diffuse;
    #if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
      realKey *= vColor.rgb;
    #endif
    float realPick = realHash( realKey.rg * 91.7 + realKey.bb * 13.3 );
    float realBlock = realNoise( vRealWorld.xz / ${REAL_BLOCK_NOISE.toFixed(1)} );
    float realFine = realNoise( vRealWorld.xz / ${REAL_ROOF_NOISE.toFixed(1)} + 31.0 );
    vec3 realTone = realPalette( realPick + 0.7 * realBlock + 0.55 * realFine );
    // Kinds without green tones (buildings) vary every pixel, green or not.
    float realGate = realVary.y > 0.0 ? realIsGreen : 0.0;
    diffuseColor.rgb *= mix( vec3( 1.0 ), realTone, realVary.x * ( 1.0 - realGate ) );
    float realPatch = realNoise( vRealWorld.xz / ${REAL_CANOPY_NOISE.toFixed(1)} + realPick * 7.0 );
    float realGreenT = clamp( 0.6 * realPatch + 0.4 * realBlock, 0.0, 1.0 );
    diffuseColor.rgb *= mix( vec3( 1.0 ), realGreenTone( realGreenT ), realVary.y * realIsGreen );
  }
  float realDark = dot( diffuseColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) );
  diffuseColor.rgb += realLift * ( 1.0 - smoothstep( 0.0, 2.0 * realLift + 1e-4, realDark ) );
}`;

type RealKind = keyof typeof ALBEDO_GRADES | "glass" | "overlay";

const GRADE_BY_KIND: Record<RealKind, AlbedoGrade> = {
  ...ALBEDO_GRADES,
  glass: ALBEDO_GRADES.flat,
  overlay: ALBEDO_GRADES.graded,
};

// three ignores a material's envMapIntensity when it borrows
// scene.environment, so glass and water get the environment as their own
// envMap (setReflectionEnvironment) to reflect the sky harder than the
// diffuse fill the scene-wide intensity gives everything else.
const reflectiveMaterials = new Set<MeshStandardMaterial>();
let reflectionEnvironment: Texture | null = null;

export const setReflectionEnvironment = (texture: Texture | null) => {
  if (texture === reflectionEnvironment) {
    return;
  }

  reflectionEnvironment = texture;

  for (const material of reflectiveMaterials) {
    material.envMap = texture;
    material.needsUpdate = true;
  }
};

const makeReflective = (material: MeshStandardMaterial) => {
  reflectiveMaterials.add(material);
  material.envMap = reflectionEnvironment;
};

const waterKind = (name: string): RealKind => {
  if (name.startsWith("water_shallow")) {
    return "waterShallow";
  }

  return name.startsWith("water_mid") ? "waterMid" : "water";
};

const realKind = (name: string): RealKind => {
  if (REAL_WATER_NAME.test(name)) {
    return waterKind(name);
  }

  if (REAL_GLASS_NAME.test(name)) {
    return "glass";
  }

  if (REAL_OVERLAY_NAME.test(name)) {
    return "overlay";
  }

  if (REAL_ROAD_NAME.test(name)) {
    return "road";
  }

  if (REAL_AQUATIC_NAME.test(name)) {
    return "aquatic";
  }

  if (FOLIAGE_NAME.test(name)) {
    return "canopy";
  }

  if (REAL_PAVING_NAME.test(name)) {
    return "paving";
  }

  if (REAL_LAWN_NAME.test(name)) {
    return "lawn";
  }

  // Logos, signs and boards keep their exact brand colours.
  if (FLAT_NAME.test(name)) {
    return "flat";
  }

  if (name.startsWith("viaduct")) {
    return "viaduct";
  }

  if (REAL_ROOF_NAME.test(name)) {
    return "roof";
  }

  if (REAL_FACADE_NAME.test(name)) {
    return "facade";
  }

  return "graded";
};

// Kinds whose grade is far from their batch neighbours': they get their own
// batching class so a merged mesh never carries another kind's name.
const REAL_OWN_CLASS = new Set<RealKind>([
  "viaduct",
  "water",
  "waterMid",
  "waterShallow",
]);

/**
 * Everything the toon and realistic conversions read from a material *name*:
 * materials in the same class differ only in the colour and textures they
 * carry, so their colours can be baked into vertex colours (gltf-batching.ts).
 */
export const toonNameClass = (name: string): string | null => {
  const painted =
    WATER_NAME.test(name) || ASPHALT_NAME.test(name) || GLASS_NAME.test(name);

  if (painted) {
    return null;
  }

  const real = realKind(name);

  return REAL_OWN_CLASS.has(real)
    ? `${toonKind(name)}|${real}`
    : toonKind(name);
};

// The GLBs export MeshPhysicalMaterial almost everywhere (KHR specular, a
// little clearcoat); the physical model costs more per pixel and per draw.
// Only real coats (car paint) and transmission keep it; everything else
// drops to the standard model, which looks the same from the air.
const KEEP_PHYSICAL_CLEARCOAT = 0.3;

const standardCopy = (source: MeshStandardMaterial): MeshStandardMaterial => {
  const physical =
    source instanceof MeshPhysicalMaterial &&
    (source.transmission > 0 || source.clearcoat >= KEEP_PHYSICAL_CLEARCOAT);

  if (!(source instanceof MeshPhysicalMaterial) || physical) {
    return source.clone();
  }

  return new MeshStandardMaterial().copy(source);
};

const gradeAlbedo = (material: MeshStandardMaterial, kind: RealKind) => {
  const grade = GRADE_BY_KIND[kind];
  const base = new Uniform(new Vector4(...grade.tint, grade.saturation));

  const green = new Uniform(
    new Vector4(...grade.greenTint, grade.greenSaturation)
  );

  const lift = new Uniform(grade.blackLift);
  const vary = new Uniform(new Vector3(...grade.vary));
  material.onBeforeCompile = (shader) => {
    shader.uniforms.realBase = base;
    shader.uniforms.realGreen = green;
    shader.uniforms.realLift = lift;
    shader.uniforms.realVary = vary;
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", REAL_VERTEX_PARS)
      .replace("#include <worldpos_vertex>", REAL_VERTEX_WORLD);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <color_pars_fragment>", REAL_PARS)
      .replace("#include <color_fragment>", REAL_ALBEDO);
  };

  material.customProgramCacheKey = () => "indiranagar-real";
};

const createRealisticMaterial = (source: MeshStandardMaterial): Material => {
  const kind = realKind(source.name);
  const real = standardCopy(source);
  gradeAlbedo(real, kind);

  if (kind === "glass") {
    real.roughness = Math.min(real.roughness, REAL_GLASS_ROUGHNESS);
    real.envMapIntensity = REAL_GLASS_ENV;

    if (luma(real.color) < DARK_LUMA) {
      real.color.lerp(REAL_GLASS_TINT, GLASS_MIX);
    }

    makeReflective(real);
  } else if (kind.startsWith("water")) {
    real.roughness = REAL_WATER_ROUGHNESS;
    real.envMapIntensity = REAL_WATER_ENV;
    makeReflective(real);
  } else if (kind === "overlay") {
    real.transparent = true;
    real.depthWrite = false;
    real.opacity *= REAL_OVERLAY_OPACITY;
  }

  return real;
};

// Shared GLTF materials convert once; the originals are kept per mesh so
// either style can be restored without reloading anything.
const toonCache = new WeakMap<Material, Material>();
const realCache = new WeakMap<Material, Material>();
const realisticMaterials = new WeakMap<Mesh, Material | Material[]>();

const toRealistic = (material: Material): Material => {
  if (!(material instanceof MeshStandardMaterial)) {
    return material;
  }

  const cached = realCache.get(material);

  if (cached) {
    return cached;
  }

  const real = createRealisticMaterial(material);
  realCache.set(material, real);

  return real;
};

const toToon = (material: Material): Material => {
  if (!(material instanceof MeshStandardMaterial)) {
    return material;
  }

  const cached = toonCache.get(material);

  if (cached) {
    return cached;
  }

  const toon = createToonMaterial(material);
  toonCache.set(material, toon);

  return toon;
};

export const applyMapStyle = (root: Object3D, style: MapStyle) => {
  root.traverse((object) => {
    if (!(object instanceof Mesh)) {
      return;
    }

    const original = realisticMaterials.get(object) ?? object.material;
    realisticMaterials.set(object, original);

    if (style === "realistic") {
      object.material = Array.isArray(original)
        ? original.map(toRealistic)
        : toRealistic(original);
    } else {
      object.material = Array.isArray(original)
        ? original.map(toToon)
        : toToon(original);
    }

    // Vegetation sways and cloth flutters in both styles (game/wind).
    applyWind(object);
  });
};
