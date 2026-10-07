import {
  Color,
  Mesh,
  MeshStandardMaterial,
  MeshToonMaterial,
  Uniform,
} from "three";
import type { Material, Object3D } from "three";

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

/**
 * Everything the toon conversion reads from a material *name*: materials in
 * the same class differ only in the colour and textures they carry, so their
 * colours can be baked into vertex colours (gltf-batching.ts).
 */
export const toonNameClass = (name: string): string | null => {
  const painted =
    WATER_NAME.test(name) || ASPHALT_NAME.test(name) || GLASS_NAME.test(name);
  return painted ? null : toonKind(name);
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

// Shared GLTF materials convert once; the originals are kept per mesh so the
// realistic style can be restored without reloading anything.
const toonCache = new WeakMap<Material, Material>();
const realisticMaterials = new WeakMap<Mesh, Material | Material[]>();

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
      object.material = original;
    } else {
      object.material = Array.isArray(original)
        ? original.map(toToon)
        : toToon(original);
    }
    // Vegetation sways and cloth flutters in both styles (game/wind).
    applyWind(object);
  });
};
