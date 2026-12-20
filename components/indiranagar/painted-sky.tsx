"use client";

import { CameraControlsImpl } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useState } from "react";
import {
  CanvasTexture,
  LinearFilter,
  MirroredRepeatWrapping,
  ShaderMaterial,
  SRGBColorSpace,
  Uniform,
  Vector2,
} from "three";

// A hand-painted backdrop in the manner of a Ghibli matte: deep cerulean
// overhead fading to a pale horizon, with sparse soft clouds. The camera always
// looks down at the plate, so a real sky dome would only ever show its lower
// half; instead the painting sits behind the map in screen space and drifts a
// little with orbit and tilt for parallax.
const SKY_WIDTH = 2048;
const SKY_HEIGHT = 1152;

const SKY_STOPS: [number, string][] = [
  [0, "#639bc9"],
  [0.35, "#8bb8d8"],
  [0.7, "#bfd6e2"],
  [1, "#e6ece9"],
];

const CLOUD_SHADE = "#c7d8e8";
const CLOUD_BASE_SHADE = "#b8cddd";
const CLOUD_BODY = "#fbfaf6";
const CLOUD_LIGHT = "#fffbef";
const CLOUD_SEED = 11;

// Puff edges stay solid to this fraction of the radius, then feather out.
const PUFF_CORE = 0.55;

// Soft cut along each cloud's flat base, as a fraction of its width.
const BASE_FADE = 0.045;

// Fraction of the screen the painting overscans so the parallax never shows
// its edge; mirrored wrapping covers a full orbit.
const SKY_OVERSCAN = 1.12;
const AZIMUTH_PARALLAX = 0.08;
const POLAR_PARALLAX = 0.12;
const REST_POLAR = 0.64;

interface CloudSpec {
  // Centre x and flat base y as fractions of the painting; width likewise.
  x: number;
  base: number;
  width: number;
  // Height relative to width: tall towers vs. flat fair-weather puffs.
  tower: number;
  puffs: number;
}

const CLOUDS: CloudSpec[] = [
  { base: 0.28, puffs: 18, tower: 0.22, width: 0.31, x: 0.04 },
  { base: 0.17, puffs: 9, tower: 0.16, width: 0.15, x: 0.73 },
  { base: 0.63, puffs: 14, tower: 0.12, width: 0.24, x: 1.04 },
  { base: 0.92, puffs: 13, tower: 0.15, width: 0.23, x: 0.2 },
  { base: 0.84, puffs: 7, tower: 0.1, width: 0.12, x: 0.79 },
];

// Deterministic hash-based PRNG so the painting is the same on every load.
const seededRandom = (seed: number) => {
  let counter = 0;

  return () => {
    counter += 1;
    const x = Math.sin(counter * 12.9898 + seed * 78.233) * 43_758.5453;

    return x - Math.floor(x);
  };
};

interface Puff {
  x: number;
  y: number;
  r: number;
}

const cloudPuffs = (spec: CloudSpec, random: () => number): Puff[] => {
  const width = spec.width * SKY_WIDTH;
  const baseY = spec.base * SKY_HEIGHT;
  const cx = spec.x * SKY_WIDTH;
  const puffs: Puff[] = [];

  for (let index = 0; index < spec.puffs; index += 1) {
    const along = random() * 2 - 1;
    // Taller in the middle, tapering to the ends like a cumulus dome.
    const dome = Math.sqrt(Math.max(0, 1 - along * along));
    const r = width * (0.09 + random() * 0.1) * (0.5 + dome * 0.7);
    const lift = dome * spec.tower * width * (0.2 + random() * 0.8) * 0.7;
    puffs.push({ r, x: cx + (along * width) / 2, y: baseY - r * 0.35 - lift });
  }

  // Lower puffs first, so the higher crowns overlap them like real towers.
  return puffs.toSorted((a, b) => b.y - a.y);
};

const drawPuff = (
  context: CanvasRenderingContext2D,
  { x, y, r }: Puff,
  color: string
) => {
  const gradient = context.createRadialGradient(x, y, 0, x, y, r);
  gradient.addColorStop(0, color);
  gradient.addColorStop(PUFF_CORE, color);
  gradient.addColorStop(1, `${color}00`);
  context.fillStyle = gradient;
  context.beginPath();
  context.arc(x, y, r, 0, Math.PI * 2);
  context.fill();
};

// Each cloud is painted on its own layer: puffs with a lavender rim on the
// shaded (lower-right) side and a white body toward the sun, a soft base cut
// across the bottom, a cool band along that base, and a few warm crowns.
const drawCloud = (
  context: CanvasRenderingContext2D,
  layer: CanvasRenderingContext2D,
  spec: CloudSpec,
  random: () => number
) => {
  const puffs = cloudPuffs(spec, random);
  const width = spec.width * SKY_WIDTH;
  const baseY = spec.base * SKY_HEIGHT;
  layer.globalCompositeOperation = "source-over";
  layer.clearRect(0, 0, SKY_WIDTH, SKY_HEIGHT);

  for (const puff of puffs) {
    drawPuff(layer, puff, CLOUD_SHADE);
    drawPuff(
      layer,
      { r: puff.r * 0.92, x: puff.x - puff.r * 0.08, y: puff.y - puff.r * 0.1 },
      CLOUD_BODY
    );
  }

  const fade = width * BASE_FADE;
  layer.globalCompositeOperation = "destination-out";
  const cut = layer.createLinearGradient(0, baseY - fade, 0, baseY + fade);
  cut.addColorStop(0, "#00000000");
  cut.addColorStop(1, "#000000");
  layer.fillStyle = cut;
  layer.fillRect(0, baseY - fade, SKY_WIDTH, SKY_HEIGHT);

  layer.globalCompositeOperation = "source-atop";

  const underside = layer.createLinearGradient(
    0,
    baseY - width * 0.16,
    0,
    baseY
  );

  underside.addColorStop(0, `${CLOUD_BASE_SHADE}00`);
  underside.addColorStop(0.55, `${CLOUD_BASE_SHADE}b0`);
  underside.addColorStop(1, CLOUD_BASE_SHADE);
  layer.fillStyle = underside;
  layer.fillRect(0, baseY - width * 0.16, SKY_WIDTH, width * 0.16);
  const crowns = puffs.slice(-Math.ceil(puffs.length / 3));

  for (const puff of crowns) {
    drawPuff(
      layer,
      {
        r: puff.r * 0.45,
        x: puff.x - puff.r * 0.32,
        y: puff.y - puff.r * 0.36,
      },
      CLOUD_LIGHT
    );
  }

  context.save();
  context.globalAlpha = 0.48;
  context.drawImage(layer.canvas, 0, 0);
  context.restore();
};

const paintSky = (): CanvasTexture => {
  const canvas = document.createElement("canvas");
  canvas.width = SKY_WIDTH;
  canvas.height = SKY_HEIGHT;
  const context = canvas.getContext("2d");
  const layerCanvas = document.createElement("canvas");
  layerCanvas.width = SKY_WIDTH;
  layerCanvas.height = SKY_HEIGHT;
  const layer = layerCanvas.getContext("2d");

  if (context && layer) {
    const gradient = context.createLinearGradient(0, 0, 0, SKY_HEIGHT);

    for (const [stop, color] of SKY_STOPS) {
      gradient.addColorStop(stop, color);
    }

    context.fillStyle = gradient;
    context.fillRect(0, 0, SKY_WIDTH, SKY_HEIGHT);
    const random = seededRandom(CLOUD_SEED);

    for (const spec of CLOUDS) {
      drawCloud(context, layer, spec, random);
    }
  }

  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = MirroredRepeatWrapping;
  texture.wrapT = MirroredRepeatWrapping;
  texture.minFilter = LinearFilter;
  texture.generateMipmaps = false;

  return texture;
};

const SKY_VERTEX = `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4( position.xy, 1.0, 1.0 );
}
`;

const SKY_FRAGMENT = `
uniform sampler2D painting;
uniform float screenAspect;
uniform float paintingAspect;
uniform vec2 offset;
varying vec2 vUv;

void main() {
  // "cover" fit: scale the painting so it fills the screen at any aspect.
  vec2 scale = screenAspect > paintingAspect
    ? vec2( 1.0, paintingAspect / screenAspect )
    : vec2( screenAspect / paintingAspect, 1.0 );
  vec2 uv = ( vUv - 0.5 ) * scale / ${SKY_OVERSCAN.toFixed(3)} + 0.5 + offset;
  gl_FragColor = vec4( texture2D( painting, uv ).rgb, 1.0 );
}
`;

const useCameraControls = (): CameraControlsImpl | null =>
  useThree(({ controls }) =>
    controls instanceof CameraControlsImpl ? controls : null
  );

export const PaintedSky = () => {
  const controls = useCameraControls();
  const aspect = useThree(({ size }) => size.width / Math.max(size.height, 1));

  const [material] = useState(() => {
    const painting = paintSky();

    return new ShaderMaterial({
      depthTest: false,
      depthWrite: false,
      fragmentShader: SKY_FRAGMENT,
      toneMapped: false,
      uniforms: {
        offset: new Uniform(new Vector2()),
        painting: new Uniform(painting),
        paintingAspect: new Uniform(SKY_WIDTH / SKY_HEIGHT),
        screenAspect: new Uniform(1),
      },
      vertexShader: SKY_VERTEX,
    });
  });

  useEffect(
    () => () => {
      material.uniforms.painting.value.dispose();
      material.dispose();
    },
    [material]
  );

  useFrame(() => {
    material.uniforms.screenAspect.value = aspect;

    if (controls) {
      material.uniforms.offset.value.set(
        -controls.azimuthAngle * AZIMUTH_PARALLAX,
        (controls.polarAngle - REST_POLAR) * POLAR_PARALLAX
      );
    }
  });

  return (
    <mesh frustumCulled={false} material={material} renderOrder={-1000}>
      <planeGeometry args={[2, 2]} />
    </mesh>
  );
};
