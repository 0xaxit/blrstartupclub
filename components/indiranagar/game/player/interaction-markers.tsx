"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useRef, useState } from "react";
import type { Group, Mesh } from "three";
import {
  AdditiveBlending,
  Color,
  ConeGeometry,
  CylinderGeometry,
  DoubleSide,
  MathUtils,
  MeshBasicMaterial,
  PlaneGeometry,
  ShaderMaterial,
} from "three";

import type { XZ } from "../../explore-avenue";
import type { CollisionWorld } from "../../explore-colliders";
import { useGameContext } from "../game-context";
import { gameStore } from "../game-store";
import type { Interactable } from "../interactables";

// GTA-style mission coronas at every office entrance (yellow) and hotspot
// (cyan): a glowing ring on the ground, a short light column, and a bobbing
// chevron. The one the player stands in brightens. Depth testing keeps the
// markers behind buildings.

export const OFFICE_MARKER_COLOR = "#ffcc33";
export const HOTSPOT_MARKER_COLOR = "#38e1ff";

const BEAM_HEIGHT = 4.5;
const BEAM_RADIUS = 0.55;
const RING_SIZE = 2.4;
const CHEVRON_HEIGHT = 1.9;
const CHEVRON_BOB = 0.1;
const CHEVRON_SPIN = 1.4;

// Keep the marker just outside the plot, on the forecourt / footpath.
const OFFICE_FRONT_OFFSET = 2;
const HOTSPOT_FRONT_OFFSET = 1.5;
const FALLBACK_Y = 0.2;
const IDLE_INTENSITY = 0.48;
const ACTIVE_INTENSITY = 0.9;
const INTENSITY_RESPONSE = 6;

// Column and chevron fade out as the camera closes in (horizontal metres),
// so neither tints nor fills the view when you walk into the marker.
const NEAR_FADE_START = 4;
const NEAR_FADE_END = 13;
const HIDDEN_OPACITY = 0.01;

// The outline pass draws edges of anything that writes depth, so the chevron
// is dropped outright well before it is fully transparent.
const CHEVRON_HIDE = 0.35;

const beamVertex = `
  varying float vHeight;
  varying float vRim;
  void main() {
    vHeight = uv.y;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vec3 normal = normalize(mat3(modelMatrix) * normal);
    vec3 toCamera = normalize(cameraPosition - world.xyz);
    vRim = 1.0 - abs(dot(normal, toCamera));
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const beamFragment = `
  uniform vec3 uColor;
  uniform float uIntensity;
  uniform float uTime;
  uniform float uNear;
  varying float vHeight;
  varying float vRim;
  void main() {
    float fade = pow(1.0 - vHeight, 1.4);
    float shimmer = 0.85 + 0.15 * sin(uTime * 3.0 - vHeight * 18.0);
    float alpha = fade * (0.12 + 0.38 * vRim * vRim) * shimmer * uIntensity * uNear;
    gl_FragColor = vec4(uColor * alpha, alpha);
  }
`;

const ringVertex = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const ringFragment = `
  uniform vec3 uColor;
  uniform float uIntensity;
  uniform float uTime;
  varying vec2 vUv;
  void main() {
    float d = length(vUv - 0.5) * 2.0;
    float ring = smoothstep(0.1, 0.0, abs(d - 0.72));
    float fill = smoothstep(0.72, 0.0, d) * 0.22;
    float wave = fract(uTime * 0.6);
    float ripple = smoothstep(0.06, 0.0, abs(d - wave)) * (1.0 - wave) * 0.8;
    float alpha = (ring + fill + ripple) * uIntensity * step(d, 1.0);
    gl_FragColor = vec4(uColor * alpha, alpha);
  }
`;

interface MarkerAssets {
  beam: CylinderGeometry;
  ring: PlaneGeometry;
  chevron: ConeGeometry;
}

const createAssets = (): MarkerAssets => {
  const beam = new CylinderGeometry(
    BEAM_RADIUS,
    BEAM_RADIUS,
    BEAM_HEIGHT,
    24,
    1,
    true
  );

  beam.translate(0, BEAM_HEIGHT / 2, 0);
  const ring = new PlaneGeometry(RING_SIZE, RING_SIZE);
  ring.rotateX(-Math.PI / 2);
  const chevron = new ConeGeometry(0.22, 0.38, 4);
  chevron.rotateX(Math.PI);

  return { beam, chevron, ring };
};

interface MarkerMaterials {
  beam: ShaderMaterial;
  ring: ShaderMaterial;
  chevron: MeshBasicMaterial;
}

const glowMaterial = (color: Color, vertexShader: string, fragment: string) =>
  new ShaderMaterial({
    blending: AdditiveBlending,
    depthWrite: false,
    fog: false,
    fragmentShader: fragment,
    side: DoubleSide,
    transparent: true,
    uniforms: {
      uColor: { value: color },
      uIntensity: { value: IDLE_INTENSITY },
      uNear: { value: 1 },
      uTime: { value: 0 },
    },
    vertexShader,
  });

const createMaterials = (hex: string): MarkerMaterials => {
  const color = new Color(hex);

  return {
    beam: glowMaterial(color, beamVertex, beamFragment),
    chevron: new MeshBasicMaterial({
      color,
      depthWrite: false,
      fog: false,
      toneMapped: false,
      transparent: true,
    }),
    ring: glowMaterial(color, ringVertex, ringFragment),
  };
};

/** Marker spot: the entrance, pushed a little out onto the street side. */
const markerSpot = (item: Interactable, world: CollisionWorld | null): XZ => {
  const { entrance, position } = item;

  if (item.kind === "office") {
    const plot = world?.landmarks.find(({ id }) => id === item.id);
    const [fx, fz] = plot?.front ?? [0, 0];

    return {
      x: entrance.x + fx * OFFICE_FRONT_OFFSET,
      z: entrance.z + fz * OFFICE_FRONT_OFFSET,
    };
  }

  const dx = entrance.x - position.x;
  const dz = entrance.z - position.z;
  const length = Math.hypot(dx, dz);

  if (length < 0.01) {
    return entrance;
  }

  return {
    x: entrance.x + (dx / length) * HOTSPOT_FRONT_OFFSET,
    z: entrance.z + (dz / length) * HOTSPOT_FRONT_OFFSET,
  };
};

const Marker = ({
  assets,
  item,
  world,
}: {
  assets: MarkerAssets;
  item: Interactable;
  world: CollisionWorld | null;
}) => {
  const { explore } = useGameContext();
  const groupRef = useRef<Group>(null);
  const beamRef = useRef<Mesh>(null);
  const chevronRef = useRef<Group>(null);
  const grounded = useRef(false);

  const [materials] = useState(() =>
    createMaterials(
      item.kind === "office" ? OFFICE_MARKER_COLOR : HOTSPOT_MARKER_COLOR
    )
  );

  const spot = markerSpot(item, world);

  useEffect(
    () => () => {
      materials.beam.dispose();
      materials.ring.dispose();
      materials.chevron.dispose();
    },
    [materials]
  );

  useFrame(({ camera, clock }, delta) => {
    const group = groupRef.current;

    if (!group) {
      return;
    }

    if (!grounded.current) {
      const y = explore.groundAt?.(spot.x, spot.z) ?? null;
      group.position.set(spot.x, y ?? FALLBACK_Y, spot.z);
      grounded.current = y !== null;
    }

    const time = clock.elapsedTime;
    const active = gameStore.getState().interaction?.id === item.id;
    const target = active ? ACTIVE_INTENSITY : IDLE_INTENSITY;
    const intensity = materials.ring.uniforms.uIntensity;
    intensity.value +=
      (target - intensity.value) * (1 - Math.exp(-INTENSITY_RESPONSE * delta));
    materials.beam.uniforms.uIntensity.value = intensity.value;
    materials.ring.uniforms.uTime.value = time;
    materials.beam.uniforms.uTime.value = time;

    const near = MathUtils.smoothstep(
      Math.hypot(camera.position.x - spot.x, camera.position.z - spot.z),
      NEAR_FADE_START,
      NEAR_FADE_END
    );

    materials.beam.uniforms.uNear.value = near;
    materials.chevron.opacity = near;
    const shown = near > HIDDEN_OPACITY;

    if (beamRef.current) {
      beamRef.current.visible = shown;
    }

    const chevron = chevronRef.current;

    if (chevron) {
      chevron.visible = near > CHEVRON_HIDE;
      chevron.position.y = CHEVRON_HEIGHT + Math.sin(time * 2.2) * CHEVRON_BOB;
      chevron.rotation.y = time * CHEVRON_SPIN;
    }
  });

  return (
    <group position={[spot.x, FALLBACK_Y, spot.z]} ref={groupRef}>
      <mesh
        frustumCulled={false}
        geometry={assets.ring}
        material={materials.ring}
        position-y={0.05}
        renderOrder={2}
      />
      <mesh
        geometry={assets.beam}
        material={materials.beam}
        ref={beamRef}
        renderOrder={3}
      />
      <group ref={chevronRef}>
        <mesh geometry={assets.chevron} material={materials.chevron} />
      </group>
    </group>
  );
};

export const InteractionMarkers = () => {
  const { interactables, world } = useGameContext();
  const [assets] = useState(createAssets);

  useEffect(
    () => () => {
      assets.beam.dispose();
      assets.ring.dispose();
      assets.chevron.dispose();
    },
    [assets]
  );

  return (
    <>
      {interactables.map((item) => (
        <Marker assets={assets} item={item} key={item.id} world={world} />
      ))}
    </>
  );
};
