"use client";

// glTF extras are read at the load boundary, so runtime narrowing is the parse step.
/* oxlint-disable anti-slop/no-runtime-typeof, anti-slop/no-unsafe-dictionary-type */

import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import type { ReactNode } from "react";
import {
  AnimationMixer,
  BackSide,
  DoubleSide,
  LoopOnce,
  LoopRepeat,
  Mesh,
  MeshStandardMaterial,
  MeshToonMaterial,
  SkinnedMesh,
} from "three";
import type {
  AnimationAction,
  AnimationClip,
  Material,
  Object3D,
  WebGLProgramParametersWithUniforms,
} from "three";
import { clone as cloneSkinned } from "three/examples/jsm/utils/SkeletonUtils.js";

import { getGraphics } from "../../graphics/graphics-settings";
import { applyMapStyle } from "../../toon-materials";
import { gameStore } from "../game-store";
import type { CharacterAnimation } from "../game-store";
import { CHARACTER_DRACO_PATH } from "./character-assets";
import { characterById, characterModelUrl } from "./roster";

// In-canvas character body: feet at the local origin, facing -z, 1.6-1.8 m.
// Loads public/indiranagar/characters/<id>.glb (skinned, Draco), plays the
// idle/walk/run/jump clips with crossfades and draws in the map's toon look.
// The player rig (and NPCs, the select screen) place it with a parent group.

export interface CharacterModelProps {
  characterId: string;
  animation: CharacterAnimation;
  /** Horizontal speed, m/s, for stride-matched walk/run playback. */
  speed?: number;
  /** Hide from the camera but keep casting shadows (first-person). */
  shadowOnly?: boolean;
  /** Show a capsule while the GLB streams in (default). Off: show nothing. */
  placeholder?: boolean;
  /** Called once the GLB has loaded and the model is on screen. */
  onReady?: () => void;
  children?: ReactNode;
}

const ALPHA_CUTOFF = 0.5;
const FADE_SECONDS = 0.22;
const JUMP_FADE_SECONDS = 0.1;

// Stride-matching limits: never play walk/run slower or faster than this.
const MIN_TIME_SCALE = 0.6;
const MAX_TIME_SCALE = 2.2;

// Time-scale smoothing, 1/s.
const TIME_SCALE_RESPONSE = 6;

// Clip names a character GLB may carry. `jog` is optional (upgraded GLBs):
// walk/run requests play whichever locomotion clip best matches the ground
// speed, so a 4.6 m/s "walk" jogs instead of sliding a stroll's feet.
type ClipName = CharacterAnimation | "jog";

// Ground speeds the clips were captured at (m/s), used when the GLB has no
// `clip_speeds` extras.
const DEFAULT_CLIP_SPEED: Record<ClipName, number> = {
  idle: 0,
  jog: 0,
  jump: 0,
  run: 3.1,
  walk: 1.3,
};

const CLIP_NAMES: readonly ClipName[] = ["idle", "walk", "jog", "run", "jump"];
const LOCOMOTION: readonly ClipName[] = ["walk", "jog", "run"];

// A better-matching locomotion clip must beat the playing one by this factor
// (in stride-ratio terms) before it takes over, so speed jitter cannot flicker.
const LOCOMOTION_HYSTERESIS = 1.15;

// glTF faces +z; the contract says the body faces -z.
const FACE_MINUS_Z = Math.PI;

const BODY_RADIUS = 0.28;

// Opaque draw order: after the street and the player's contact shadows
// (player-avatar draws those at render order 1), so a shadow never lands
// on the shoes.
const CHARACTER_RENDER_ORDER = 2;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const speedsFrom = (
  parsed: Record<string, unknown>
): Partial<Record<ClipName, number>> => {
  const out: Partial<Record<ClipName, number>> = {};

  for (const key of CLIP_NAMES) {
    const value = parsed[key];

    if (typeof value === "number" && Number.isFinite(value) && value > 0) {
      out[key] = value;
    }
  }

  return out;
};

const parseSpeeds = (text: string): Partial<Record<ClipName, number>> => {
  try {
    const parsed = JSON.parse(text);

    return isRecord(parsed) ? speedsFrom(parsed) : {};
  } catch {
    return {};
  }
};

const readClipSpeeds = (root: Object3D): Record<ClipName, number> => {
  const speeds = { ...DEFAULT_CLIP_SPEED };
  root.traverse((object) => {
    const raw = object.userData.clip_speeds;

    if (typeof raw === "string") {
      Object.assign(speeds, parseSpeeds(raw));
    }
  });

  return speeds;
};

/** Alpha-blended hair and lashes become alpha-tested so they sort cleanly. */
const prepareMaterial = (material: Material) => {
  if (!(material instanceof MeshStandardMaterial)) {
    return;
  }

  if (material.transparent && material.opacity >= 1) {
    material.transparent = false;
    material.alphaTest = ALPHA_CUTOFF;
    material.depthWrite = true;
  }
};

// Character skin under the map's cel shader: a wider terminator (form reads
// as soft volume, not a plastic cutout) and a warm red scatter where light
// turns to shade on skin-coloured texels (a cheap subsurface look), plus a
// gentler albedo lift so brown skin keeps its saturation. Cloth keeps the
// map's bands apart from the softer edge.
const CHARACTER_TOON_SOFT = 0.2;
const CHARACTER_SCATTER = 0.1;
const CHARACTER_ALBEDO_GAMMA = 0.8;
const MAP_TERMINATOR = "float soft = fwidth( light ) * 0.75 + 0.012;";

const MAP_DIRECT_DIFFUSE =
  "reflectedLight.directDiffuse += band * toonSunRadiance * BRDF_Lambert( material.diffuseColor );";

const MAP_ALBEDO_LIFT = "vec3( 0.800 )";

// Sunlit skin under the cel bands reads toy-orange (critics, every round):
// pull skin-coloured albedo part-way to its luminance.
const CHARACTER_SKIN_DESATURATE = 0.22;
const MAP_COLOR_FRAGMENT = "#ifdef TOON_LIFT";

const CHARACTER_COLOR_FRAGMENT = `{
  vec3 c = diffuseColor.rgb;
  float skinTone = smoothstep( 0.04, 0.12, c.r - c.b ) * step( c.g, c.r ) * step( c.b, c.g );
  float lum = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
  diffuseColor.rgb = mix( c, vec3( lum ), ${CHARACTER_SKIN_DESATURATE.toFixed(3)} * skinTone );
}
#ifdef TOON_LIFT`;

const CHARACTER_TERMINATOR = `float soft = fwidth( light ) * 0.75 + ${(0.012 + CHARACTER_TOON_SOFT).toFixed(3)};`;

// The map's two cel bands flatten a body into cut-out shapes (critics: "toy",
// "flat toon shading"), worst in cast shade where N·L × shadow is 0 and every
// face lands on one band. Characters blend the bands toward a wrapped
// Lambert so the terminator is a gradient, and keep a dim directional fill
// in cast shade (sky and bounce from the sun side) so form still reads there.
const CHARACTER_SMOOTH = 0.55;
const CHARACTER_WRAP = 0.35;
const CHARACTER_SHADE_FILL = 0.3;

const CHARACTER_DIRECT_DIFFUSE = `{
  float wrapNL = saturate( ( dotNL + ${CHARACTER_WRAP.toFixed(3)} ) / ${(1 + CHARACTER_WRAP).toFixed(3)} );
  float smoothLit = wrapNL * wrapNL * shadow;
  float shadeFill = ${CHARACTER_SHADE_FILL.toFixed(3)} * wrapNL * ( 1.0 - shadow );
  float lit = mix( band, smoothLit, ${CHARACTER_SMOOTH.toFixed(3)} ) + shadeFill;
  reflectedLight.directDiffuse += lit * toonSunRadiance * BRDF_Lambert( material.diffuseColor );
}
  vec3 skinAlbedo = material.diffuseColor;
  float skinness = smoothstep( 0.04, 0.12, skinAlbedo.r - skinAlbedo.b ) * step( skinAlbedo.g, skinAlbedo.r );
  float scatter = smoothstep( -0.3, 0.06, light ) * ( 1.0 - band ) * skinness;
  reflectedLight.directDiffuse += scatter * ${CHARACTER_SCATTER.toFixed(3)} * toonSunRadiance * BRDF_Lambert( skinAlbedo * vec3( 1.0, 0.42, 0.28 ) );`;

// Soft sky rim on silhouettes (reads as outdoor bounce, lifts the dark
// hair/hoodie masses off the street in the third-person view).
const CHARACTER_RIM = 0.22;
const MAP_OUTPUT = "#include <opaque_fragment>";

// Light cloth needs no separation and read as a pale fringe (uncle's
// mundu), so the rim fades out on bright albedo.
const CHARACTER_OUTPUT = `{
  float rimFacing = 1.0 - saturate( dot( normalize( normal ), normalize( vViewPosition ) ) );
  float rimDark = 1.0 - smoothstep( 0.3, 0.7, dot( diffuseColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) ) );
  outgoingLight += ${CHARACTER_RIM.toFixed(3)} * rimDark * pow( rimFacing, 3.0 ) * toonSunRadiance * diffuseColor.rgb;
}
#include <opaque_fragment>`;

// Sharper textures at the grazing third-person angle (cheap on every GPU).
const CHARACTER_ANISOTROPY = 8;
const characterToons = new WeakSet<Material>();

// Ambient shaping. The map's hemisphere fill is nearly as bright from the
// ground as from the sky, so in shade a body lit only by it reads as a flat
// cut-out. Characters darken down-facing normals (sky occlusion) and fade
// ambient toward the feet (bind-pose height, feet at y = 0), so the form
// turns and the shins and shoes sit in the street.
const CHARACTER_FOOT_AO = 0.55;
const CHARACTER_AO_HEIGHT = 0.5;
const CHARACTER_UNDERSIDE = 0.6;
const MAP_AO_FRAGMENT = "#include <aomap_fragment>";

const CHARACTER_AO_FRAGMENT = `#include <aomap_fragment>
{
  vec3 upView = normalize( ( viewMatrix * vec4( 0.0, 1.0, 0.0, 0.0 ) ).xyz );
  float skyFacing = 0.5 + 0.5 * dot( normal, upView );
  float groundAo = mix( ${CHARACTER_FOOT_AO.toFixed(3)}, 1.0, smoothstep( 0.0, ${CHARACTER_AO_HEIGHT.toFixed(3)}, vCharacterHeight ) );
  reflectedLight.indirectDiffuse *= groundAo * mix( ${CHARACTER_UNDERSIDE.toFixed(3)}, 1.0, skyFacing );
}`;

const HEIGHT_VARYING = "varying float vCharacterHeight;\n";
const VERTEX_MAIN = "void main() {";

const patchCharacterShader = (shader: WebGLProgramParametersWithUniforms) => {
  shader.vertexShader = `${HEIGHT_VARYING}${shader.vertexShader.replace(
    VERTEX_MAIN,
    `${VERTEX_MAIN}\n\tvCharacterHeight = position.y;`
  )}`;
  shader.fragmentShader = `${HEIGHT_VARYING}${shader.fragmentShader}`
    .replace(MAP_AO_FRAGMENT, CHARACTER_AO_FRAGMENT)
    .replace(MAP_TERMINATOR, CHARACTER_TERMINATOR)
    .replace(MAP_DIRECT_DIFFUSE, CHARACTER_DIRECT_DIFFUSE)
    .replace(MAP_ALBEDO_LIFT, `vec3( ${CHARACTER_ALBEDO_GAMMA.toFixed(3)} )`)
    .replace(MAP_OUTPUT, CHARACTER_OUTPUT)
    .replace(MAP_COLOR_FRAGMENT, CHARACTER_COLOR_FRAGMENT);
};

/** Softer, warmer cel shading for a character's (unique) toon materials. */
const softenCharacterToon = (material: Material) => {
  if (!(material instanceof MeshToonMaterial) || characterToons.has(material)) {
    return;
  }

  characterToons.add(material);

  // Double-sided opaque bodies (uncle's mundu) cast from both faces, so the
  // lit side shadows itself: dot speckle and a ragged pale fringe in game.
  // Opaque parts cast from their back faces only; alpha-tested hair cards
  // keep casting from both.
  if (material.side === DoubleSide && material.alphaTest === 0) {
    material.shadowSide = BackSide;
  }

  for (const texture of [material.map, material.normalMap]) {
    if (texture) {
      texture.anisotropy = CHARACTER_ANISOTROPY;
      texture.needsUpdate = true;
    }
  }

  const mapCompile = material.onBeforeCompile.bind(material);
  const mapKey = material.customProgramCacheKey();
  material.onBeforeCompile = (shader, renderer) => {
    mapCompile(shader, renderer);
    patchCharacterShader(shader);
  };

  material.customProgramCacheKey = () => `${mapKey}-character`;
  material.needsUpdate = true;
};

const shadowOnlyMaterial = (material: Material): Material => {
  const copy = material.clone();
  copy.colorWrite = false;
  copy.depthWrite = false;

  return copy;
};

const materialList = (object: Mesh): Material[] =>
  Array.isArray(object.material) ? object.material : [object.material];

/** Characters keep their authored look through the map's toon conversion:
 * the baked normal map (cloth folds, facial form survive the cel bands) and
 * the base colour (the map repaints dark "*glass*" materials window-blue,
 * which turned a green beer bottle teal). */
const keepSourceLook = (source: Material[], toon: Material[]) => {
  for (const [index, material] of toon.entries()) {
    const original = source[index];

    if (
      !(material instanceof MeshToonMaterial) ||
      !(original instanceof MeshStandardMaterial)
    ) {
      continue;
    }

    material.color.copy(original.color);

    if (original.normalMap && !material.normalMap) {
      material.normalMap = original.normalMap;
      material.normalScale.copy(original.normalScale);
      material.needsUpdate = true;
    }
  }
};

const prepareCharacter = (root: Object3D, shadowOnly: boolean) => {
  const sources = new Map<Mesh, Material[]>();
  root.traverse((object) => {
    if (object instanceof Mesh) {
      sources.set(object, [...materialList(object)]);
    }
  });
  root.traverse((object) => {
    if (!(object instanceof Mesh)) {
      return;
    }

    object.castShadow = true;
    object.receiveShadow = !shadowOnly;
    object.renderOrder = CHARACTER_RENDER_ORDER;

    // Skinned bounds come from the bind pose; animation can leave them.
    if (object instanceof SkinnedMesh) {
      object.frustumCulled = false;
    }

    const materials: Material[] = Array.isArray(object.material)
      ? object.material
      : [object.material];

    for (const material of materials) {
      prepareMaterial(material);
    }
  });
  applyMapStyle(root, "ghibli");
  root.traverse((object) => {
    if (!(object instanceof Mesh)) {
      return;
    }

    const materials = materialList(object);
    keepSourceLook(sources.get(object) ?? [], materials);

    for (const material of materials) {
      softenCharacterToon(material);
    }
  });

  if (!shadowOnly) {
    return;
  }

  root.traverse((object) => {
    if (!(object instanceof Mesh)) {
      return;
    }

    object.material = Array.isArray(object.material)
      ? object.material.map(shadowOnlyMaterial)
      : shadowOnlyMaterial(object.material);
  });
};

const findClip = (
  clips: AnimationClip[],
  name: ClipName
): AnimationClip | undefined => clips.find((clip) => clip.name === name);

/** How far a clip's stride is from the ground speed (0 = exact). */
const strideMismatch = (groundSpeed: number, clipSpeed: number) =>
  Math.abs(Math.log(groundSpeed / clipSpeed));

/** The clip to play for a request: walk/run pick the best-matched stride. */
const resolveClip = (
  animation: CharacterAnimation,
  groundSpeed: number,
  speeds: Record<ClipName, number>,
  clips: AnimationClip[],
  playing: ClipName | null
): ClipName => {
  const isLocomotion = animation === "walk" || animation === "run";

  if (!isLocomotion || groundSpeed <= 0) {
    return animation;
  }

  const options = LOCOMOTION.filter(
    (name) => speeds[name] > 0 && findClip(clips, name)
  );

  if (options.length < 2) {
    return animation;
  }

  let [best] = options;

  for (const name of options) {
    if (
      strideMismatch(groundSpeed, speeds[name]) <
      strideMismatch(groundSpeed, speeds[best])
    ) {
      best = name;
    }
  }

  const keepPlaying =
    playing !== null &&
    playing !== best &&
    options.includes(playing) &&
    strideMismatch(groundSpeed, speeds[playing]) -
      strideMismatch(groundSpeed, speeds[best]) <
      Math.log(LOCOMOTION_HYSTERESIS);

  return keepPlaying && playing ? playing : best;
};

const LoadedCharacter = ({
  characterId,
  animation,
  speed = 0,
  shadowOnly = false,
  onReady,
}: Omit<CharacterModelProps, "children" | "placeholder">) => {
  const gltf = useGLTF(characterModelUrl(characterId), CHARACTER_DRACO_PATH);
  const scene = useMemo(() => cloneSkinned(gltf.scene), [gltf.scene]);
  const clipSpeeds = useMemo(() => readClipSpeeds(gltf.scene), [gltf.scene]);
  const mixer = useMemo(() => new AnimationMixer(scene), [scene]);
  const current = useRef<AnimationAction | null>(null);
  const currentName = useRef<ClipName | null>(null);
  const timeScale = useRef(1);
  const speedRef = useRef(speed);
  const animationRef = useRef(animation);
  const animationLod = useRef({ frame: 0, time: 0 });

  useEffect(() => {
    speedRef.current = speed;
  }, [speed]);

  useLayoutEffect(() => {
    prepareCharacter(scene, shadowOnly);
  }, [scene, shadowOnly]);

  useEffect(() => {
    onReady?.();
  }, [onReady, scene]);

  useEffect(
    () => () => {
      mixer.stopAllAction();
      mixer.uncacheRoot(scene);
    },
    [mixer, scene]
  );

  // In game, the unrounded live ground speed beats the (bucketed) prop.
  const groundSpeedFor = (requested: CharacterAnimation) => {
    const isLocomotion = requested === "walk" || requested === "run";
    const liveSpeed = gameStore.player.speed;

    return isLocomotion && liveSpeed > 0 ? liveSpeed : speedRef.current;
  };

  const play = (name: ClipName) => {
    const clip =
      findClip(gltf.animations, name) ?? findClip(gltf.animations, "idle");

    if (!clip) {
      return;
    }

    const next = mixer.clipAction(clip);
    const previous = current.current;

    if (next === previous) {
      return;
    }

    const isJump = name === "jump";
    next.reset();
    next.setLoop(isJump ? LoopOnce : LoopRepeat, Number.POSITIVE_INFINITY);
    next.clampWhenFinished = isJump;
    next.enabled = true;
    next.setEffectiveWeight(1);
    next.play();

    if (previous) {
      previous.crossFadeTo(
        next,
        isJump ? JUMP_FADE_SECONDS : FADE_SECONDS,
        false
      );
    }

    current.current = next;
    currentName.current = name;

    // Pose the first frame now: never show the bind (A) pose on the select
    // screen or at spawn while the first mixer tick is pending.
    if (!previous) {
      mixer.update(0);
    }
  };

  const sync = () => {
    const requested = animationRef.current;

    const name = resolveClip(
      requested,
      groundSpeedFor(requested),
      clipSpeeds,
      gltf.animations,
      currentName.current
    );

    if (name !== currentName.current) {
      play(name);
    }
  };

  useEffect(() => {
    animationRef.current = animation;
    sync();
  });

  useFrame((_, delta) => {
    sync();
    const action = current.current;
    const name = currentName.current;

    if (action && name) {
      const clipSpeed = clipSpeeds[name];
      const groundSpeed = groundSpeedFor(animationRef.current);
      let target = 1;

      if (clipSpeed > 0 && groundSpeed > 0) {
        target = Math.min(
          MAX_TIME_SCALE,
          Math.max(MIN_TIME_SCALE, groundSpeed / clipSpeed)
        );
      }

      const blend = 1 - Math.exp(-TIME_SCALE_RESPONSE * delta);
      timeScale.current += (target - timeScale.current) * blend;
      action.timeScale = timeScale.current;
    }

    // Low quality animates every Nth frame with the time banked since.
    const lod = animationLod.current;
    lod.time += delta;
    lod.frame += 1;

    if (lod.frame % getGraphics().profile.characterStep !== 0) {
      return;
    }

    mixer.update(lod.time);
    lod.time = 0;
  });

  return <primitive object={scene} rotation-y={FACE_MINUS_Z} />;
};

/** Capsule shown while the GLB streams in (or if it is missing). */
const CharacterFallback = ({
  characterId,
  shadowOnly = false,
}: Pick<CharacterModelProps, "characterId" | "shadowOnly">) => {
  const { colour, heightMetres } = characterById(characterId);
  const length = Math.max(heightMetres - BODY_RADIUS * 2, 0.4);

  return (
    <mesh
      castShadow
      position-y={length / 2 + BODY_RADIUS}
      visible={!shadowOnly}
    >
      <capsuleGeometry args={[BODY_RADIUS, length, 6, 12]} />
      <meshStandardMaterial color={colour} />
    </mesh>
  );
};

export const CharacterModel = ({
  characterId,
  animation,
  speed,
  shadowOnly = false,
  placeholder = true,
  onReady,
  children,
}: CharacterModelProps) => (
  <group>
    <Suspense
      fallback={
        placeholder ? (
          <CharacterFallback
            characterId={characterId}
            shadowOnly={shadowOnly}
          />
        ) : null
      }
    >
      <LoadedCharacter
        animation={animation}
        characterId={characterId}
        onReady={onReady}
        shadowOnly={shadowOnly}
        speed={speed}
      />
    </Suspense>
    {children}
  </group>
);
