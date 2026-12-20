import {
  Euler,
  InstancedMesh,
  Matrix4,
  Mesh,
  Quaternion,
  Vector3,
} from "three";
import type { Camera, Object3D } from "three";

import { isSpotFree } from "../../explore-colliders";
import type { CollisionWorld } from "../../explore-colliders";
import { isInstanceChunk } from "../../instance-chunks";
import type { PlayerPose, WindState } from "../game-store";
import {
  BAG_RADIUS,
  BAG_TONES,
  DUST_COUNT,
  HIDDEN,
  LEAF_COUNT,
  PETAL_COUNT,
} from "./particle-assets";
import type { ParticleAssets } from "./particle-assets";
import { createRandom } from "./wind-field";
import { windKindFor } from "./wind-shader";

// Seeded so particle runs repeat in tests.
const random = createRandom(11);

// CPU simulation for the wind particles. Leaves and petals fall from the
// crowns of nearby trees and drift downwind, rest on the ground, then
// shrink away; dust wisps lift off the road in gusts; a plastic bag
// occasionally tumbles past. Everything lives within LIVE_RADIUS of the
// player and fades by scaling, so nothing pops.

const LIVE_RADIUS = 48;
const TREE_RADIUS = 30;

/**
 * Graphics settings: `radius` scales the live and tree radii (render
 * distance), `density` the spawn rates and how often the scene is rescanned
 * for trees (quality preset). 1 = the tuned defaults.
 */
export const windTuning = { density: 1, radius: 1 };
const NEAR_CANDIDATES = 3;

// Share of flakes that start airborne upwind of the player.
const CARRIED_SHARE = 0.45;
const TREE_LEVEL_TOLERANCE = 4;

// Trees are static; rescans only pick up lazily loaded landmark GLBs.
const TREE_RESCAN = 10;
const NEARBY_REFRESH = 0.5;
const LEAF_SIZE = 0.22;
const PETAL_SIZE = 0.2;
const LEAF_FALL = 0.85;
const PETAL_FALL = 0.6;
const LEAF_DRIFT = 0.32;
const PETAL_DRIFT = 0.38;
const REST_TIME = 6;
const FADE_TIME = 1.2;
const MAX_FLIGHT = 40;
const GROW_TIME = 0.3;

// Particles shrink away inside these distances from the camera and player,
// so nothing renders as a giant flat blob across the view.
const CAMERA_FADE_NEAR = 1.2;
const CAMERA_FADE_FAR = 3.2;
const PLAYER_CLEARANCE = 0.9;
const PLAYER_CLEARANCE_FAR = 1.5;
const PLAYER_CHEST = 1;
const DUST_CAMERA_FADE = 7;
const SKITTER_GUST = 0.55;
const DUST_LIFE = 3.6;
const DUST_GUST = 0.3;
const BAG_INTERVAL = 38;
const BAG_SPAWN_DISTANCE = 22;
const BAG_DESPAWN_DISTANCE = 34;
const BAG_MAX_AGE = 30;
const TAU = Math.PI * 2;

// Pink Tabebuia blossom and magenta bougainvillea bracts both shed.
const PINK_TREE = /tabebuia|bougain/u;

export interface TreeAnchor {
  x: number;
  z: number;
  base: number;
  low: number;
  top: number;
  spread: number;
  pink: boolean;
}

interface Flake {
  alive: boolean;
  age: number;
  rest: number;
  position: Vector3;
  velocity: Vector3;
  spin: Vector3;
  angle: Vector3;
  phase: number;
  scale: number;
  ground: number;
}

interface Wisp {
  alive: boolean;
  age: number;
  position: Vector3;
  scale: number;
}

interface Bag {
  alive: boolean;
  age: number;
  position: Vector3;
  velocity: Vector3;
  spin: Vector3;
  ground: number;
  fade: number;
  wait: number;
}

export interface ParticleState {
  leaves: Flake[];
  petals: Flake[];
  dust: Wisp[];
  bag: Bag;
  trees: TreeAnchor[];
  nearby: TreeAnchor[];
  pink: TreeAnchor[];
  scanAge: number;
  nearbyAge: number;
  leafCarry: number;
  petalCarry: number;
  wispCarry: number;
  euler: Euler;
  matrix: Matrix4;
  quaternion: Quaternion;
  scale: Vector3;
  up: Vector3;
}

export interface ParticleFrame {
  delta: number;
  player: PlayerPose;
  wind: WindState;
  world: CollisionWorld | null;
  camera: Camera;
  scene: Object3D;
  assets: ParticleAssets;
}

const makeFlake = (): Flake => ({
  age: 0,
  alive: false,
  angle: new Vector3(),
  ground: 0,
  phase: 0,
  position: new Vector3(),
  rest: 0,
  scale: 1,
  spin: new Vector3(),
  velocity: new Vector3(),
});

export const createParticleState = (): ParticleState => ({
  bag: {
    age: 0,
    alive: false,
    fade: 0,
    ground: 0,
    position: new Vector3(),
    spin: new Vector3(),
    velocity: new Vector3(),
    wait: 12,
  },
  dust: Array.from({ length: DUST_COUNT }, () => ({
    age: 0,
    alive: false,
    position: new Vector3(),
    scale: 1,
  })),
  euler: new Euler(),
  leafCarry: 0,
  leaves: Array.from({ length: LEAF_COUNT }, makeFlake),
  matrix: new Matrix4(),
  nearby: [],
  nearbyAge: Number.POSITIVE_INFINITY,
  petalCarry: 0,
  petals: Array.from({ length: PETAL_COUNT }, makeFlake),
  pink: [],
  quaternion: new Quaternion(),
  scale: new Vector3(),
  scanAge: Number.POSITIVE_INFINITY,
  trees: [],
  up: new Vector3(0, 1, 0),
  wispCarry: 0,
});

// --- trees -----------------------------------------------------------------

const scanTrees = (scene: Object3D): TreeAnchor[] => {
  const anchors: TreeAnchor[] = [];
  const instance = new Matrix4();
  const combined = new Matrix4();
  const origin = new Vector3();
  const scale = new Vector3();
  const rotation = new Quaternion();
  scene.traverse((object) => {
    if (!(object instanceof Mesh) || isInstanceChunk(object)) {
      return;
    }

    const [material] = [object.material].flat();
    const name: string = material?.name ?? "";
    const kind = windKindFor(name);

    if (kind !== "canopy" && kind !== "palm") {
      return;
    }

    const { geometry } = object;

    if (!geometry.boundingBox) {
      geometry.computeBoundingBox();
    }

    const box = geometry.boundingBox;

    if (!box) {
      return;
    }

    const pink = PINK_TREE.test(name) || PINK_TREE.test(object.name);

    const add = (matrix: Matrix4) => {
      matrix.decompose(origin, rotation, scale);

      // Merged meshes (origin at the world origin) have no single tree.
      if (Math.abs(origin.x) + Math.abs(origin.z) < 1) {
        return;
      }

      const s = scale.y;
      anchors.push({
        base: origin.y,
        low: origin.y + box.min.y * s,
        pink,
        spread:
          Math.max(box.max.x - box.min.x, box.max.z - box.min.z) * 0.3 * s,
        top: origin.y + box.max.y * s,
        x: origin.x,
        z: origin.z,
      });
    };

    object.updateWorldMatrix(true, false);

    if (object instanceof InstancedMesh) {
      for (let i = 0; i < object.count; i += 1) {
        object.getMatrixAt(i, instance);
        add(combined.multiplyMatrices(object.matrixWorld, instance));
      }
    } else {
      add(object.matrixWorld);
    }
  });

  return anchors;
};

const refreshTrees = (state: ParticleState, frame: ParticleFrame) => {
  const { delta, player, scene } = frame;
  state.scanAge += delta;

  if (state.scanAge > TREE_RESCAN / Math.max(windTuning.density, 0.1)) {
    state.scanAge = 0;
    state.trees = scanTrees(scene);
    state.nearbyAge = Number.POSITIVE_INFINITY;
  }

  state.nearbyAge += delta;

  if (state.nearbyAge <= NEARBY_REFRESH) {
    return;
  }

  state.nearbyAge = 0;
  state.nearby = state.trees.filter(
    (tree) =>
      Math.abs(tree.x - player.x) < TREE_RADIUS * windTuning.radius &&
      Math.abs(tree.z - player.z) < TREE_RADIUS * windTuning.radius &&
      Math.abs(tree.base - player.y) < TREE_LEVEL_TOLERANCE
  );
  state.pink = state.nearby.filter((tree) => tree.pink);
};

// --- leaves and petals -----------------------------------------------------

const pick = <T>(list: readonly T[]): T =>
  list[Math.min(list.length - 1, Math.floor(random() * list.length))];

const spotFree = (world: CollisionWorld | null, x: number, z: number) =>
  !world || isSpotFree(world, x, z, 0.1);

const spread = (range: number) => (random() - 0.5) * range;

// Of a few random candidates, the tree nearest the player: spawns cluster
// where they are seen instead of spreading thin over the whole radius.
const nearTree = (trees: readonly TreeAnchor[], player: PlayerPose) => {
  let best = pick(trees);
  let bestDistance = Number.POSITIVE_INFINITY;

  for (let i = 0; i < NEAR_CANDIDATES; i += 1) {
    const tree = pick(trees);
    const distance = Math.hypot(tree.x - player.x, tree.z - player.z);

    if (distance < bestDistance) {
      best = tree;
      bestDistance = distance;
    }
  }

  return best;
};

// Where a new flake starts: under a crown, or already airborne upwind of
// the player so the breeze carries it across the view.
const flakeOrigin = (
  trees: readonly TreeAnchor[],
  frame: ParticleFrame,
  out: Vector3
) => {
  const { player, wind } = frame;
  const tree = nearTree(trees, player);

  if (random() < CARRIED_SHARE) {
    const distance = 6 + random() * 8;
    const lateral = spread(12);
    out.set(
      player.x - wind.dirX * distance - wind.dirZ * lateral,
      player.y + 1.5 + random() * (tree.top - player.y) * 0.6,
      player.z - wind.dirZ * distance + wind.dirX * lateral
    );

    return;
  }

  const angle = random() * TAU;
  const radius = Math.sqrt(random()) * tree.spread;
  out.set(
    tree.x + Math.cos(angle) * radius,
    tree.low + random() * (tree.top - tree.low) * 0.8,
    tree.z + Math.sin(angle) * radius
  );
};

const spawnFlake = (
  pool: Flake[],
  trees: readonly TreeAnchor[],
  fall: number,
  frame: ParticleFrame
) => {
  const flake = pool.find((candidate) => !candidate.alive);

  if (!flake || trees.length === 0) {
    return;
  }

  flakeOrigin(trees, frame, flake.position);

  if (!spotFree(frame.world, flake.position.x, flake.position.z)) {
    return;
  }

  flake.alive = true;
  flake.age = 0;
  flake.rest = 0;
  flake.ground = frame.player.y + 0.03 + random() * 0.02;
  flake.velocity.set(0, -fall, 0);
  flake.spin.set(spread(5), spread(3), spread(5));
  flake.angle.set(random() * TAU, random() * TAU, random() * TAU);
  flake.phase = random() * TAU;
  flake.scale = 0.75 + random() * 0.5;
};

const windSpeedOf = (wind: WindState) =>
  0.8 + 2.2 * wind.strength + 3.5 * wind.gust;

const restFlake = (flake: Flake, frame: ParticleFrame) => {
  const { delta, wind } = frame;
  flake.rest += delta;
  // A strong gust skitters resting leaves along the ground.
  const skitter = Math.max(0, wind.gust - SKITTER_GUST) * 2.5 * delta;
  flake.position.x += wind.dirX * skitter;
  flake.position.z += wind.dirZ * skitter;

  if (flake.rest > REST_TIME + FADE_TIME) {
    flake.alive = false;
  }
};

const flyFlake = (
  flake: Flake,
  fall: number,
  drift: number,
  frame: ParticleFrame
) => {
  const { delta, wind, player } = frame;
  const push = wind.strength * 0.6 + wind.gust;
  const height = Math.max(0, flake.position.y - flake.ground);
  const carry = windSpeedOf(wind) * drift * Math.min(1, 0.35 + height / 6);
  const flutter = Math.sin(flake.age * 3.1 + flake.phase) * 0.5;
  const ease = Math.min(1, delta * 1.5);
  const { velocity, position } = flake;
  velocity.x += (wind.dirX * carry - wind.dirZ * flutter - velocity.x) * ease;
  velocity.z += (wind.dirZ * carry + wind.dirX * flutter - velocity.z) * ease;
  velocity.y =
    -fall * (0.8 + 0.4 * Math.sin(flake.age * 2.3 + flake.phase)) +
    push * 0.25 * Math.max(0, Math.sin(flake.age * 0.9 + flake.phase));
  position.addScaledVector(velocity, delta);
  flake.angle.addScaledVector(flake.spin, delta);

  if (position.y <= flake.ground) {
    position.y = flake.ground;
    flake.rest = delta;
  }

  const far =
    Math.abs(position.x - player.x) > LIVE_RADIUS * windTuning.radius ||
    Math.abs(position.z - player.z) > LIVE_RADIUS * windTuning.radius;

  if (far || flake.age > MAX_FLIGHT) {
    flake.alive = false;
  }
};

const stepFlakes = (
  pool: Flake[],
  fall: number,
  drift: number,
  frame: ParticleFrame
) => {
  for (const flake of pool) {
    if (!flake.alive) {
      continue;
    }

    flake.age += frame.delta;

    if (flake.rest > 0) {
      restFlake(flake, frame);
    } else {
      flyFlake(flake, fall, drift, frame);
    }
  }
};

const smoothstep = (edge0: number, edge1: number, value: number) => {
  const u = Math.max(0, Math.min(1, (value - edge0) / (edge1 - edge0)));

  return u * u * (3 - 2 * u);
};

// 0 at the camera or inside the player's body, 1 once clear of both.
const nearFade = (position: Vector3, frame: ParticleFrame) => {
  const { camera, player } = frame;
  const fromCamera = position.distanceTo(camera.position);

  const fromPlayer = Math.hypot(
    position.x - player.x,
    position.y - (player.y + PLAYER_CHEST),
    position.z - player.z
  );

  return (
    smoothstep(CAMERA_FADE_NEAR, CAMERA_FADE_FAR, fromCamera) *
    smoothstep(PLAYER_CLEARANCE, PLAYER_CLEARANCE_FAR, fromPlayer)
  );
};

const writeFlakes = (
  mesh: InstancedMesh,
  pool: readonly Flake[],
  size: number,
  state: ParticleState,
  frame: ParticleFrame
) => {
  const { euler, matrix, quaternion, scale } = state;

  for (const [index, flake] of pool.entries()) {
    if (!flake.alive) {
      mesh.setMatrixAt(index, HIDDEN);
      continue;
    }

    const resting = flake.rest > 0;

    const fade = Math.max(
      0,
      Math.min(1, 1 - (flake.rest - REST_TIME) / FADE_TIME)
    );

    const grow = Math.min(1, flake.age / GROW_TIME);
    // Resting leaves lie nearly flat.
    euler.set(
      resting ? -Math.PI / 2 + flake.angle.x * 0.15 : flake.angle.x,
      flake.angle.y,
      resting ? flake.angle.z * 0.15 : flake.angle.z
    );
    quaternion.setFromEuler(euler);
    scale.setScalar(
      size * flake.scale * fade * grow * nearFade(flake.position, frame)
    );
    matrix.compose(flake.position, quaternion, scale);
    mesh.setMatrixAt(index, matrix);
  }

  mesh.instanceMatrix.needsUpdate = true;
};

const stepFalling = (state: ParticleState, frame: ParticleFrame) => {
  const { delta, wind, assets } = frame;
  const leafDensity = Math.min(1, state.nearby.length / 3);
  state.leafCarry +=
    delta * (0.8 + 3 * wind.gust) * leafDensity * windTuning.density;

  while (state.leafCarry >= 1) {
    state.leafCarry -= 1;
    spawnFlake(state.leaves, state.nearby, LEAF_FALL, frame);
  }

  const petalDensity = Math.min(1, state.pink.length / 2);
  state.petalCarry +=
    delta * (1.5 + 5 * wind.gust) * petalDensity * windTuning.density;

  while (state.petalCarry >= 1) {
    state.petalCarry -= 1;
    spawnFlake(state.petals, state.pink, PETAL_FALL, frame);
  }

  stepFlakes(state.leaves, LEAF_FALL, LEAF_DRIFT, frame);
  stepFlakes(state.petals, PETAL_FALL, PETAL_DRIFT, frame);
  writeFlakes(assets.leaves, state.leaves, LEAF_SIZE, state, frame);
  writeFlakes(assets.petals, state.petals, PETAL_SIZE, state, frame);
};

// --- dust ------------------------------------------------------------------

const spawnWisp = (state: ParticleState, frame: ParticleFrame) => {
  const { player, wind, world } = frame;
  const wisp = state.dust.find((candidate) => !candidate.alive);
  const distance = 4 + random() * 10;
  const lateral = spread(18);
  // Spawn upwind so the wisp blows past the player.
  const x = player.x - wind.dirX * distance - wind.dirZ * lateral;
  const z = player.z - wind.dirZ * distance + wind.dirX * lateral;

  if (wisp && spotFree(world, x, z)) {
    wisp.alive = true;
    wisp.age = 0;
    wisp.scale = 1.6 + random() * 1.4;
    wisp.position.set(x, player.y + 0.25, z);
  }
};

const stepDust = (state: ParticleState, frame: ParticleFrame) => {
  const { delta, wind, camera, assets } = frame;
  const { dust } = assets;
  state.wispCarry +=
    delta * Math.max(0, wind.gust - DUST_GUST) * 2.2 * windTuning.density;

  while (state.wispCarry >= 1) {
    state.wispCarry -= 1;
    spawnWisp(state, frame);
  }

  const speed = windSpeedOf(wind) * 0.9;
  const { matrix, quaternion, scale, up } = state;

  for (const [index, wisp] of state.dust.entries()) {
    wisp.age += delta;

    if (wisp.alive && wisp.age > DUST_LIFE) {
      wisp.alive = false;
    }

    if (!wisp.alive) {
      dust.setMatrixAt(index, HIDDEN);
      continue;
    }

    const life = wisp.age / DUST_LIFE;

    const alpha =
      Math.sin(Math.PI * life) *
      smoothstep(
        2,
        DUST_CAMERA_FADE,
        wisp.position.distanceTo(camera.position)
      );

    wisp.position.x += wind.dirX * speed * delta;
    wisp.position.z += wind.dirZ * speed * delta;
    wisp.position.y += 0.18 * delta;
    // Cylindrical billboard toward the camera.
    quaternion.setFromAxisAngle(
      up,
      Math.atan2(
        camera.position.x - wisp.position.x,
        camera.position.z - wisp.position.z
      )
    );
    scale.set(wisp.scale * (1 + life), wisp.scale * 0.35 * (1 + life * 0.6), 1);
    matrix.compose(wisp.position, quaternion, scale);
    dust.setMatrixAt(index, matrix);
    dust.instanceColor?.setXYZ(index, alpha, alpha, alpha);
  }

  dust.instanceMatrix.needsUpdate = true;

  if (dust.instanceColor) {
    dust.instanceColor.needsUpdate = true;
  }
};

// --- plastic bag -----------------------------------------------------------

const spawnBag = (bag: Bag, frame: ParticleFrame) => {
  const { player, wind, world, assets, delta } = frame;
  bag.wait -= delta * (0.5 + wind.strength * 0.6 + wind.gust);

  if (bag.wait > 0) {
    return;
  }

  bag.wait = BAG_INTERVAL * (0.6 + random() * 0.8);
  const lateral = spread(10);
  const x = player.x - wind.dirX * BAG_SPAWN_DISTANCE - wind.dirZ * lateral;
  const z = player.z - wind.dirZ * BAG_SPAWN_DISTANCE + wind.dirX * lateral;

  if (!spotFree(world, x, z)) {
    return;
  }

  bag.alive = true;
  bag.age = 0;
  bag.fade = 0;
  bag.ground = player.y + BAG_RADIUS * 0.6;
  bag.position.set(x, bag.ground, z);
  bag.velocity.set(0, 0, 0);
  bag.spin.set(random() * 3, random() * 2, random() * 3);
  assets.bag.material.color.set(pick(BAG_TONES));
};

const stepBag = (state: ParticleState, frame: ParticleFrame) => {
  const { bag } = state;
  const { delta, wind, player, world } = frame;
  const mesh = frame.assets.bag;

  if (!bag.alive) {
    spawnBag(bag, frame);
  }

  mesh.visible = bag.alive;

  if (!bag.alive) {
    return;
  }

  bag.age += delta;
  const push = wind.strength * 0.6 + wind.gust;
  const speed = windSpeedOf(wind) * 0.8;
  const ease = Math.min(1, delta * 1.2);
  bag.velocity.x += (wind.dirX * speed - bag.velocity.x) * ease;
  bag.velocity.z += (wind.dirZ * speed - bag.velocity.z) * ease;
  // Hops: the breeze lifts it, gravity brings it back.
  const lift = Math.max(0, Math.sin(bag.age * 2.4)) * (0.4 + push) * 0.9;
  bag.position.x += bag.velocity.x * delta;
  bag.position.z += bag.velocity.z * delta;
  bag.position.y = bag.ground + lift;
  mesh.rotation.x += bag.spin.x * speed * 0.4 * delta;
  mesh.rotation.y += bag.spin.y * delta;
  mesh.rotation.z += bag.spin.z * speed * 0.3 * delta;
  mesh.position.copy(bag.position);
  const blocked = !spotFree(world, bag.position.x, bag.position.z);

  const far =
    Math.hypot(bag.position.x - player.x, bag.position.z - player.z) >
    BAG_DESPAWN_DISTANCE;

  const leaving = blocked || far || bag.age > BAG_MAX_AGE;
  bag.fade = leaving
    ? Math.max(0, bag.fade - delta * 2)
    : Math.min(1, bag.fade + delta * 2);
  mesh.scale.setScalar(bag.fade * nearFade(bag.position, frame));

  if (bag.fade <= 0 && bag.age > GROW_TIME * 2) {
    bag.alive = false;
    mesh.visible = false;
  }
};

export const stepParticles = (state: ParticleState, frame: ParticleFrame) => {
  refreshTrees(state, frame);
  stepFalling(state, frame);
  stepDust(state, frame);
  stepBag(state, frame);
};

export const hideParticles = (assets: ParticleAssets) => {
  assets.leaves.visible = false;
  assets.petals.visible = false;
  assets.dust.visible = false;
  assets.bag.visible = false;
};

export const showParticles = (assets: ParticleAssets) => {
  assets.leaves.visible = true;
  assets.petals.visible = true;
  assets.dust.visible = true;
};
