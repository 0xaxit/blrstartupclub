import {
  CanvasTexture,
  Color,
  DoubleSide,
  IcosahedronGeometry,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshLambertMaterial,
  PlaneGeometry,
  SRGBColorSpace,
} from "three";

// Meshes for the wind particles: leaf and petal cards, soft dust wisps and
// one crumpled plastic bag. Textures are drawn on small canvases (no assets
// to download). Nothing casts or receives shadows.

export const LEAF_COUNT = 56;
export const PETAL_COUNT = 96;
export const DUST_COUNT = 8;
export const BAG_RADIUS = 0.17;
const DUST_OPACITY = 0.22;
const TEXTURE_SIZE = 64;

export const HIDDEN = new Matrix4().makeScale(0, 0, 0);

const LEAF_TONES = ["#6f8f3a", "#8aa24a", "#b59a45", "#a8773a", "#5f7d33"];
const PETAL_TONES = ["#d65aa8", "#e27bbd", "#c84a9c", "#f0a0cf", "#b8408f"];
export const BAG_TONES = ["#f4f2ec", "#9fc3e6", "#f0b5c8", "#e8e4d4"];

const drawTexture = (draw: (context: CanvasRenderingContext2D) => void) => {
  const canvas = document.createElement("canvas");
  canvas.width = TEXTURE_SIZE;
  canvas.height = TEXTURE_SIZE;
  const context = canvas.getContext("2d");

  if (context) {
    draw(context);
  }

  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;

  return texture;
};

const leafTexture = () =>
  drawTexture((context) => {
    context.fillStyle = "#ffffff";
    context.beginPath();
    context.moveTo(32, 3);
    context.bezierCurveTo(56, 18, 54, 46, 32, 61);
    context.bezierCurveTo(10, 46, 8, 18, 32, 3);
    context.fill();
    context.strokeStyle = "#c9c9c9";
    context.lineWidth = 2;
    context.beginPath();
    context.moveTo(32, 6);
    context.lineTo(32, 58);
    context.stroke();
  });

const petalTexture = () =>
  drawTexture((context) => {
    context.fillStyle = "#ffffff";
    context.beginPath();
    context.ellipse(32, 36, 22, 25, 0, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = "#f5e6ee";
    context.beginPath();
    context.ellipse(32, 44, 8, 10, 0, 0, Math.PI * 2);
    context.fill();
  });

const dustTexture = () =>
  drawTexture((context) => {
    const gradient = context.createRadialGradient(32, 32, 2, 32, 32, 31);
    gradient.addColorStop(0, "rgba(255,255,255,0.9)");
    gradient.addColorStop(0.5, "rgba(255,255,255,0.35)");
    gradient.addColorStop(1, "rgba(255,255,255,0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, TEXTURE_SIZE, TEXTURE_SIZE);
  });

// A crumpled carry bag: a jittered icosphere, deterministic.
const bagGeometry = () => {
  const geometry = new IcosahedronGeometry(BAG_RADIUS, 1);
  const position = geometry.getAttribute("position");

  for (let i = 0; i < position.count; i += 1) {
    const jitter = 0.7 + 0.5 * Math.abs(Math.sin(i * 12.989 + 4.1));
    position.setXYZ(
      i,
      position.getX(i) * jitter,
      position.getY(i) * jitter * 0.8,
      position.getZ(i) * jitter
    );
  }

  geometry.computeVertexNormals();

  return geometry;
};

const cardMaterial = (map: CanvasTexture) =>
  new MeshLambertMaterial({ alphaTest: 0.5, map, side: DoubleSide });

// Per-wisp fade rides in the instance colour's red channel.
const dustMaterial = (map: CanvasTexture) => {
  const material = new MeshBasicMaterial({
    color: "#d9c7a4",
    depthWrite: false,
    map,
    opacity: DUST_OPACITY,
    transparent: true,
  });

  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <color_fragment>",
      "#if defined( USE_COLOR ) || defined( USE_INSTANCING_COLOR )\n  diffuseColor.a *= vColor.r;\n#endif"
    );
  };

  material.customProgramCacheKey = () => "wind-dust";

  return material;
};

const tint = (mesh: InstancedMesh, tones: readonly string[] | null) => {
  const color = new Color();

  for (let i = 0; i < mesh.count; i += 1) {
    if (tones) {
      color.set(tones[i % tones.length]);
    } else {
      color.setRGB(0, 0, 0);
    }

    mesh.setColorAt(i, color);
    mesh.setMatrixAt(i, HIDDEN);
  }
};

export interface ParticleAssets {
  leaves: InstancedMesh;
  petals: InstancedMesh;
  dust: InstancedMesh;
  bag: Mesh<IcosahedronGeometry, MeshLambertMaterial>;
  dispose: () => void;
}

export const createParticleAssets = (): ParticleAssets => {
  const maps = [leafTexture(), petalTexture(), dustTexture()];
  const [leafMap, petalMap, dustMap] = maps;
  const quad = new PlaneGeometry(1, 1);

  const materials = [
    cardMaterial(leafMap),
    cardMaterial(petalMap),
    dustMaterial(dustMap),
    new MeshLambertMaterial({ color: BAG_TONES[0] }),
  ] as const;

  const [leafMaterial, petalMaterial, wispMaterial, bagMaterial] = materials;
  const leaves = new InstancedMesh(quad, leafMaterial, LEAF_COUNT);
  const petals = new InstancedMesh(quad, petalMaterial, PETAL_COUNT);
  const dust = new InstancedMesh(quad, wispMaterial, DUST_COUNT);
  const bag = new Mesh(bagGeometry(), bagMaterial);
  tint(leaves, LEAF_TONES);
  tint(petals, PETAL_TONES);
  tint(dust, null);

  for (const mesh of [leaves, petals, dust, bag]) {
    // Instances move every frame; a stale bounding sphere would cull them.
    mesh.frustumCulled = false;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    mesh.name = "wind-particles";
  }

  bag.visible = false;
  dust.renderOrder = 2;

  return {
    bag,
    dispose: () => {
      for (const texture of maps) {
        texture.dispose();
      }

      for (const material of materials) {
        material.dispose();
      }

      quad.dispose();
      bag.geometry.dispose();
      leaves.dispose();
      petals.dispose();
      dust.dispose();
    },
    dust,
    leaves,
    petals,
  };
};
