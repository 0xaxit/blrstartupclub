"use client";

import { useFrame } from "@react-three/fiber";
import { Component, Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import type { Group, Mesh, Object3D } from "three";
import {
  Bone,
  CanvasTexture,
  CustomBlending,
  MathUtils,
  MeshBasicMaterial,
  OneFactor,
  OneMinusSrcAlphaFactor,
  PlaneGeometry,
  SrcAlphaFactor,
  Vector3,
  ZeroFactor,
} from "three";

import { CharacterModel } from "../characters/character-model";
import { DEFAULT_CHARACTER_ID } from "../characters/roster";
import { gameStore, useGameState } from "../game-store";
import type { CharacterAnimation } from "../game-store";

// The player's body in the world: the selected character, a soft ambient
// blob that stays on the ground under it (it shrinks and fades during a
// jump) and a tight contact shadow under each foot that follows the foot
// bone and fades as the foot lifts, so the body reads planted on the street
// while walking. ExplorePlayer moves the body and blob refs in the same frame
// it moves the camera, so the body never lags the view.

const BLOB_SIZE = 1.1;
const SHADOW_TEXTURE_PX = 128;
const BLOB_OPACITY = 0.5;

// Shadow tint: near-black, a touch cool like the map's lavender shade.
const SHADOW_COLOR = "#120e16";

// Foot contacts: an ellipse (width x length, m) under each ankle, nudged
// toward the toes (-z is forward in the body's frame).
const FOOT_BONES = ["foot_l", "foot_r"] as const;
const FOOT_WIDTH = 0.3;
const FOOT_LENGTH = 0.46;
const FOOT_FORWARD = 0.06;
const FOOT_OPACITY = 0.78;

// Ankle heights (m above the feet) over which the contact fades out.
const FOOT_PLANTED = 0.17;
const FOOT_LIFTED = 0.38;
const FOOT_LIFT = 0.01;

// Re-render the model at most when speed crosses a half m/s step.
const SPEED_STEP = 0.5;

// The drawn street sits a few cm above the collision ground (paving bevels,
// tree pits, kerbs), which hid the old blob entirely. The decals draw in the
// opaque pass after the street (render order) but before the character
// (CHARACTER_RENDER_ORDER in character-model), with their depth pulled this
// far (m) toward the camera, so the street no longer hides them and they
// still never draw over the feet.
const DECAL_RENDER_ORDER = 1;
const DECAL_DEPTH_PULL = 0.25;

const DECAL_VERTEX = `#include <project_vertex>
{
  vec4 pulledClip = projectionMatrix * vec4( mvPosition.xyz * max( 0.0, 1.0 - ${DECAL_DEPTH_PULL.toFixed(3)} / length( mvPosition.xyz ) ), 1.0 );
  gl_Position.z = pulledClip.z / pulledClip.w * gl_Position.w;
}`;

// Radial alpha falloffs [radius 0..1, alpha]: the blob is a soft ambient
// pool, the foot contact a dense core that shows around the sole.
type Falloff = readonly (readonly [number, number])[];

const BLOB_FALLOFF: Falloff = [
  [0, 1],
  [0.35, 0.78],
  [0.65, 0.26],
  [0.85, 0.06],
  [1, 0],
];

const FOOT_FALLOFF: Falloff = [
  [0, 1],
  [0.45, 0.92],
  [0.75, 0.38],
  [1, 0],
];

const createShadowTexture = (falloff: Falloff): CanvasTexture => {
  const canvas = document.createElement("canvas");
  canvas.width = SHADOW_TEXTURE_PX;
  canvas.height = SHADOW_TEXTURE_PX;
  const ctx = canvas.getContext("2d");

  if (ctx) {
    const half = SHADOW_TEXTURE_PX / 2;
    const gradient = ctx.createRadialGradient(half, half, 0, half, half, half);

    for (const [radius, alpha] of falloff) {
      gradient.addColorStop(radius, `rgba(255, 255, 255, ${alpha})`);
    }

    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, SHADOW_TEXTURE_PX, SHADOW_TEXTURE_PX);
  }

  return new CanvasTexture(canvas);
};

/** Alpha-blended ground shadow that sorts with the opaque pass. */
const createDecalMaterial = (
  texture: CanvasTexture,
  opacity: number
): MeshBasicMaterial => {
  // Colour blends; the frame's alpha stays opaque (a blended alpha let the
  // light page show through the canvas as a pale halo around the feet).
  const material = new MeshBasicMaterial({
    blendDst: OneMinusSrcAlphaFactor,
    blendDstAlpha: OneFactor,
    blendSrc: SrcAlphaFactor,
    blendSrcAlpha: ZeroFactor,
    blending: CustomBlending,
    color: SHADOW_COLOR,
    depthWrite: false,
    map: texture,
    opacity,
    toneMapped: false,
  });

  material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader.replace(
      "#include <project_vertex>",
      DECAL_VERTEX
    );
  };

  material.customProgramCacheKey = () => "player-contact-decal";

  return material;
};

const findFeet = (root: Object3D): Bone[] => {
  const feet: Bone[] = [];

  for (const name of FOOT_BONES) {
    const bone = root.getObjectByName(name);

    if (bone instanceof Bone) {
      feet.push(bone);
    }
  }

  return feet;
};

const isAttached = (object: Object3D, root: Object3D): boolean => {
  let node: Object3D | null = object;

  while (node) {
    if (node === root) {
      return true;
    }

    node = node.parent;
  }

  return false;
};

const footPoint = new Vector3();

/** Per-foot contact shadows, in the body group's frame (ground at y = 0). */
const FootContacts = ({ bodyRef }: { bodyRef: RefObject<Group | null> }) => {
  const contacts = useRef<(Mesh | null)[]>([]);
  const feet = useRef<Bone[]>([]);
  const [texture] = useState(() => createShadowTexture(FOOT_FALLOFF));

  const [materials] = useState(() =>
    FOOT_BONES.map(() => createDecalMaterial(texture, 0))
  );

  const [geometry] = useState(() => new PlaneGeometry(FOOT_WIDTH, FOOT_LENGTH));

  useEffect(
    () => () => {
      geometry.dispose();
      texture.dispose();

      for (const material of materials) {
        material.dispose();
      }
    },
    [geometry, materials, texture]
  );

  useFrame(() => {
    const body = bodyRef.current;

    if (!body) {
      return;
    }

    if (
      feet.current.length !== FOOT_BONES.length ||
      !feet.current.every((bone) => isAttached(bone, body))
    ) {
      feet.current = findFeet(body);
    }

    const planted = gameStore.player.grounded;

    for (const [index, mesh] of contacts.current.entries()) {
      const bone = feet.current[index];
      const material = materials[index];

      if (!(mesh && material)) {
        continue;
      }

      if (!(bone && planted)) {
        mesh.visible = false;
        continue;
      }

      body.worldToLocal(bone.getWorldPosition(footPoint));

      const contact =
        1 - MathUtils.smoothstep(footPoint.y, FOOT_PLANTED, FOOT_LIFTED);

      mesh.visible = contact > 0.01;
      mesh.position.set(footPoint.x, FOOT_LIFT, footPoint.z - FOOT_FORWARD);
      material.opacity = FOOT_OPACITY * contact;
    }
  });

  return (
    <>
      {FOOT_BONES.map((name, index) => (
        <mesh
          geometry={geometry}
          key={name}
          material={materials[index]}
          ref={(mesh) => {
            contacts.current[index] = mesh;
          }}
          renderOrder={DECAL_RENDER_ORDER}
          rotation-x={-Math.PI / 2}
          visible={false}
        />
      ))}
    </>
  );
};

const FALLBACK_RADIUS = 0.28;
const FALLBACK_LENGTH = 1.15;
const FALLBACK_COLOR = "#e0a33a";

// Stand-in body while the character GLB loads, or if it fails to: a capsule
// with a nose so facing still reads. Feet at the origin, facing -z.
const FallbackBody = ({ shadowOnly }: { shadowOnly: boolean }) => (
  <group visible={!shadowOnly}>
    <mesh castShadow position-y={FALLBACK_LENGTH / 2 + FALLBACK_RADIUS}>
      <capsuleGeometry args={[FALLBACK_RADIUS, FALLBACK_LENGTH, 4, 12]} />
      <meshStandardMaterial color={FALLBACK_COLOR} roughness={0.7} />
    </mesh>
    <mesh position={[0, 1.5, -FALLBACK_RADIUS]}>
      <boxGeometry args={[0.12, 0.08, 0.16]} />
      <meshStandardMaterial color={FALLBACK_COLOR} roughness={0.7} />
    </mesh>
  </group>
);

interface GuardProps {
  fallback: ReactNode;
  children: ReactNode;
  resetKey: string;
}

// A missing or broken character GLB must not take the whole canvas down
// (React has no hook for error boundaries, hence the class).
class ModelGuard extends Component<GuardProps, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override componentDidUpdate(previous: GuardProps) {
    if (previous.resetKey !== this.props.resetKey && this.state.failed) {
      this.setState({ failed: false });
    }
  }

  override render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

interface Motion {
  animation: CharacterAnimation;
  speed: number;
}

interface PlayerAvatarProps {
  bodyRef: RefObject<Group | null>;
  blobRef: RefObject<Mesh | null>;
  /** First-person view: keep the body's shadow, hide the body. */
  shadowOnly: boolean;
}

export const PlayerAvatar = ({
  bodyRef,
  blobRef,
  shadowOnly,
}: PlayerAvatarProps) => {
  const { characterId } = useGameState();
  const [texture] = useState(() => createShadowTexture(BLOB_FALLOFF));

  const [blobGeometry] = useState(
    () => new PlaneGeometry(BLOB_SIZE, BLOB_SIZE)
  );

  const [blobMaterial] = useState(() =>
    createDecalMaterial(texture, BLOB_OPACITY)
  );

  const [motion, setMotion] = useState<Motion>({
    animation: "idle",
    speed: 0,
  });

  useEffect(() => () => texture.dispose(), [texture]);
  useEffect(
    () => () => {
      blobGeometry.dispose();
      blobMaterial.dispose();
    },
    [blobGeometry, blobMaterial]
  );

  useFrame(() => {
    const { animation, speed } = gameStore.player;
    const bucket = Math.round(speed / SPEED_STEP) * SPEED_STEP;

    if (animation !== motion.animation || bucket !== motion.speed) {
      setMotion({ animation, speed: bucket });
    }
  });

  return (
    <>
      <group ref={bodyRef}>
        <ModelGuard
          fallback={<FallbackBody shadowOnly={shadowOnly} />}
          resetKey={characterId ?? DEFAULT_CHARACTER_ID}
        >
          <Suspense fallback={<FallbackBody shadowOnly={shadowOnly} />}>
            <CharacterModel
              animation={motion.animation}
              characterId={characterId ?? DEFAULT_CHARACTER_ID}
              shadowOnly={shadowOnly}
              speed={motion.speed}
            />
          </Suspense>
        </ModelGuard>
        <FootContacts bodyRef={bodyRef} />
      </group>
      <mesh
        geometry={blobGeometry}
        material={blobMaterial}
        ref={blobRef}
        renderOrder={DECAL_RENDER_ORDER}
        rotation-x={-Math.PI / 2}
      />
    </>
  );
};
