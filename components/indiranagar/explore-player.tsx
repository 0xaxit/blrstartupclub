"use client";

import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { RefObject } from "react";
import type { Camera, Group, Matrix4 } from "three";
import {
  Box3,
  DoubleSide,
  InstancedMesh,
  MathUtils,
  Mesh,
  PerspectiveCamera,
  Ray,
  Vector3,
} from "three";
import type { MeshBVH } from "three-mesh-bvh";

import { DEV_HOOKS } from "./dev-hooks";
import {
  AVENUE_TELEPORT_ID,
  avenueStartPose,
  locateOnAvenue,
  nextOfficeAhead,
} from "./explore-avenue";
import type { AvenueRoute } from "./explore-avenue";
import {
  clearFraction,
  entranceDistance,
  isSpotFree,
  pushCameraOut,
  resolveCollisions,
  teleportPose,
  yawTowards,
} from "./explore-colliders";
import type { CollisionWorld, Pose } from "./explore-colliders";
import { useExploreView } from "./explore-store";
import type {
  ExplorePose,
  ExploreStore,
  ExploreView,
  NearbyOffice,
  StreetInfo,
} from "./explore-store";
import { useGameContext } from "./game/game-context";
import { gameStore } from "./game/game-store";
import type { CharacterAnimation } from "./game/game-store";
import type { Interactable } from "./game/interactables";
import { CameraObstacleLoader } from "./game/player/camera-obstacle-loader";
import type { ObstacleSource } from "./game/player/camera-obstacle-loader";
import {
  bvhFor,
  createCameraObstacles,
  solidDistance,
} from "./game/player/camera-obstacles";
import type { CameraObstacles } from "./game/player/camera-obstacles";
import { PlayerAvatar } from "./game/player/player-avatar";
import { surfaceAt } from "./game/player/surface";
import { resolveTrafficCollisions } from "./game/traffic/collision";
import { isInstanceChunk } from "./instance-chunks";
import type { Landmark } from "./manifest";

// Explore is the third-person game: a character on the district surface with
// a GTA-style over-the-shoulder follow camera. Physics (BVH ground, 2D
// colliders, teleports) is unchanged from the first-person walk; V still
// switches to the old eye-level view.

const DRACO_DECODER_PATH = "/draco/";

// Body
const BODY_RADIUS = 0.35;
const WALK_SPEED = 4.6;
const RUN_SPEED = 8.5;
const GROUND_ACCEL = 10;
const AIR_ACCEL = 2.5;
const GRAVITY = 24;
const JUMP_SPEED = 7;

// Body turns toward where it walks, fast but not instantly.
const TURN_RATE = 12;

// Ground probe: cast from this far above the feet, so kerbs and stair
// treads are climbed while the viaduct deck overhead is never picked up.
const STEP_HEIGHT = 0.6;
const PROBE_LENGTH = 40;

// Stay glued to the ground walking down kerbs instead of hopping off them.
const SNAP_DOWN = 0.3;
const FALLBACK_GROUND = 0;

// The district plate ends at the collider bounds; the walker stays this far
// inside so turning round never shows the bare edge of the world up close.
const PLAY_AREA_MARGIN = 15;
const MAX_SUBSTEP = BODY_RADIUS * 0.7;

// Physics runs in steps of at most MAX_DELTA, so walking speed holds at low
// frame rates; a single hitch catches up at most MAX_CATCHUP seconds.
const MAX_DELTA = 1 / 30;
const MAX_CATCHUP = 0.25;

// Kerb snaps are eased so the view doesn't jolt; jumps are not.
const EYE_SMOOTHING = 18;

// Animation thresholds (m/s)
const WALK_THRESHOLD = 0.4;
const RUN_THRESHOLD = 6;
const JUMP_ANIMATION_VY = 0.5;

// Off the ground this long (a kerb drop) counts as a jump / fall.
const JUMP_ANIMATION_AIRTIME = 0.15;

// Look
const MOUSE_SENSITIVITY = 0.0022;
const MAX_MOUSE_STEP = 250;
const FP_MAX_PITCH = 1.45;

// Third person: positive pitch looks up (the camera drops toward the feet).
const TP_MIN_PITCH = -1.2;

// Capped so the head and shoulders stay at the bottom of the frame.
const TP_MAX_PITCH = 0.55;
const TP_SPAWN_PITCH = -0.16;

// Office teleports look a little up so the signage is in frame.
const TP_OFFICE_PITCH = 0.1;

// Looking up swings the view and drops the camera by this share of the
// angle (GTA-style, so the head and shoulders stay at the bottom of the
// frame), never below CAMERA_MIN_HEIGHT above the feet.
const LOOK_UP_DROP = 0.2;
const CAMERA_MIN_HEIGHT = 1.1;

// Follow camera: a spring arm back from chest height that snaps in against
// walls and eases back out, then pushed over the right shoulder. The shoulder
// offset puts the body about 40% across the screen, GTA-style; arm, pivot and
// FOV frame the walking body at ~45% of the frame height, feet at ~85%.
const PIVOT_HEIGHT = 1.35;
const SHOULDER = 0.65;
const ARM_LENGTH = 3.1;
const ARM_LENGTH_SPRINT = 3.7;
const ARM_EXTEND_RATE = 3.5;

// Clearance kept from walls; the near plane is 0.1 m.
const CAMERA_MARGIN = 0.2;
const CAMERA_GROUND_CLEARANCE = 0.35;
const SWEEP_STEP = 0.25;

// Pinned against a wall the arm stays level at head height (no swing up
// the wall) and the shoulder offset shrinks with it, so the body keeps its
// place on screen and the shot tightens over the shoulder; with no room at
// all the camera ends up at the head and the body hides.
const MIN_SHOULDER = 0.12;

// A GLB solid between camera and body (kiosk, sign, bus shelter) eases the
// arm in at this rate while the camera itself is clear of it.
const OCCLUDER_IN_RATE = 3;

// Surfaces closer together than this along the arm count as one.
const OCCLUDER_MIN_DEPTH = 0.1;
const SHOULDER_RESPONSE = 10;

// Hide the body when the camera is inside it (distance from its axis).
const HIDE_BODY_DISTANCE = 0.5;
const BODY_TOP = 1.9;
const SPRINT_RESPONSE = 4;
const SPRINT_FOV_KICK = 5;

// GTA-style auto-recentre: after a moment without mouse or drag input, the
// camera drifts in behind the direction of travel.
const RECENTRE_DELAY = 1.5;
const RECENTRE_RATE = 0.8;
const RECENTRE_MAX_ANGLE = 1.2;
const RECENTRE_MIN_SPEED = 1;

// Stick input with less sideways push than this still counts as "forward".
const FORWARD_ONLY_STRAFE = 0.2;

// First person: eye at 1.7 m with a subtle head bob.
const EYE_HEIGHT = 1.7;
const BOB_STRIDE = 1.7;
const BOB_HEIGHT = 0.035;
const BOB_SWAY = 0.02;
const BOB_RESPONSE = 8;

const EXPLORE_FOV = 64;

// Portrait phones: widen the vertical FOV until the horizontal view is at
// least this wide, up to MAX_FOV.
const MIN_HORIZONTAL_FOV = 60;
const MAX_FOV = 92;

// Landmark / hotspot GLBs within this range feed the camera obstacles.
const OBSTACLE_RANGE = 170;
const EXPLORE_NEAR = 0.1;
const EXPLORE_FAR = 1600;

// Blob shadow
const BLOB_LIFT = 0.03;
const BLOB_FADE_HEIGHT = 3;

const NEARBY_INTERVAL = 0.2;
const FRONT_PROMPT_DISTANCE = 25;
const FPS_WINDOW = 90;
const HOTSPOT_TELEPORT_DISTANCE = 7;

const MOVE_KEYS = new Set([
  "KeyW",
  "KeyA",
  "KeyS",
  "KeyD",
  "ArrowUp",
  "ArrowDown",
  "ArrowLeft",
  "ArrowRight",
  "Space",
  "ShiftLeft",
  "ShiftRight",
]);

const DIGIT_PREFIX = "Digit";
const NO_KEYS: ReadonlySet<string> = new Set();

// Joystick pushed to the rim runs.
const STICK_RUN = 0.95;

interface GroundMesh {
  bvh: MeshBVH;
  box: Box3;
  inverse: Matrix4;
  world: Matrix4;
}

const collectGroundMeshes = (
  root: Mesh["parent"],
  onMesh: (mesh: Mesh) => void
) => {
  root?.traverse((object) => {
    // Instanced props have no world placement on their base geometry;
    // the camera handles them separately (camera-obstacles.ts).
    if (
      object instanceof Mesh &&
      !(object instanceof InstancedMesh) &&
      object.geometry.attributes.position &&
      !isInstanceChunk(object)
    ) {
      onMesh(object);
    }
  });
};

// Builds one BVH per district mesh (ground, roads, water, buildings — no
// props) a mesh per task, so the main thread never stalls for long.
const useGroundBvh = (districtUrl: string): GroundMesh[] => {
  const { scene } = useGLTF(districtUrl, DRACO_DECODER_PATH);
  const [meshes] = useState<GroundMesh[]>(() => []);

  useEffect(() => {
    const queue: Mesh[] = [];
    collectGroundMeshes(scene, (mesh) => queue.push(mesh));
    scene.updateMatrixWorld(true);
    let cancelled = false;
    let timer = 0;

    const next = () => {
      const mesh = queue.shift();

      if (cancelled || !mesh) {
        return;
      }

      const { geometry } = mesh;
      const bvh = bvhFor(geometry);
      geometry.computeBoundingBox();
      const box = (geometry.boundingBox ?? new Box3()).clone();
      box.applyMatrix4(mesh.matrixWorld);
      meshes.push({
        box,
        bvh,
        inverse: mesh.matrixWorld.clone().invert(),
        world: mesh.matrixWorld.clone(),
      });
      timer = window.setTimeout(next, 0);
    };

    next();

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      meshes.length = 0;
    };
  }, [scene, meshes]);

  return meshes;
};

const worldRay = new Ray();
const localRay = new Ray();
const hitPoint = new Vector3();
const boxPoint = new Vector3();
const DOWN = new Vector3(0, -1, 0);

const groundHeight = (
  meshes: GroundMesh[],
  x: number,
  feetY: number,
  z: number
): number | null => {
  const originY = feetY + STEP_HEIGHT;
  worldRay.origin.set(x, originY, z);
  worldRay.direction.copy(DOWN);
  let best: number | null = null;

  for (const mesh of meshes) {
    const { box } = mesh;

    const outside =
      x < box.min.x ||
      x > box.max.x ||
      z < box.min.z ||
      z > box.max.z ||
      box.min.y > originY;

    if (outside) {
      continue;
    }

    localRay.copy(worldRay).applyMatrix4(mesh.inverse);
    const hit = mesh.bvh.raycastFirst(localRay, DoubleSide, 0, PROBE_LENGTH);

    if (!hit) {
      continue;
    }

    hitPoint.copy(hit.point).applyMatrix4(mesh.world);

    if (best === null || hitPoint.y > best) {
      best = hitPoint.y;
    }
  }

  return best;
};

/** Distance along a ray to the first district surface, capped at `max`. */
const rayDistance = (
  meshes: GroundMesh[],
  origin: Vector3,
  direction: Vector3,
  max: number
): number => {
  worldRay.origin.copy(origin);
  worldRay.direction.copy(direction);
  let best = max;

  for (const mesh of meshes) {
    const entry = worldRay.intersectBox(mesh.box, boxPoint);

    if (!entry || entry.distanceTo(origin) > best) {
      continue;
    }

    localRay.copy(worldRay).applyMatrix4(mesh.inverse);
    const hit = mesh.bvh.raycastFirst(localRay, DoubleSide);

    if (!hit) {
      continue;
    }

    hitPoint.copy(hit.point).applyMatrix4(mesh.world);
    best = Math.min(best, hitPoint.distanceTo(origin));
  }

  return best;
};

const sweepEnd = new Vector3();

/**
 * How far the camera can travel from `origin` along `direction` (unit)
 * before it would touch a wall, roof, ground or landmark plot, keeping
 * CAMERA_MARGIN clear. Never more than `max`.
 */
/** Like clearDistance, but walls, roofs and the ground only (no GLB solids). */
const wallDistance = (
  meshes: GroundMesh[],
  world: CollisionWorld | null,
  origin: Vector3,
  direction: Vector3,
  max: number
): number => {
  const reach = max + CAMERA_MARGIN;
  let free = rayDistance(meshes, origin, direction, reach);

  if (world) {
    sweepEnd.copy(origin).addScaledVector(direction, reach);
    free = Math.min(
      free,
      clearFraction(world, origin, sweepEnd, SWEEP_STEP) * reach
    );
  }

  return MathUtils.clamp(free - CAMERA_MARGIN, 0, max);
};

const clearDistance = (
  meshes: GroundMesh[],
  world: CollisionWorld | null,
  obstacles: CameraObstacles,
  origin: Vector3,
  direction: Vector3,
  max: number
): number => {
  const walls = wallDistance(meshes, world, origin, direction, max);

  const solid = solidDistance(
    obstacles.solids,
    origin,
    direction,
    walls + CAMERA_MARGIN
  );

  return MathUtils.clamp(solid - CAMERA_MARGIN, 0, max);
};

const isTyping = (event: KeyboardEvent) =>
  event.target instanceof HTMLElement &&
  (event.target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName));

const axis = (keys: ReadonlySet<string>, plus: string[], minus: string[]) =>
  (plus.some((code) => keys.has(code)) ? 1 : 0) -
  (minus.some((code) => keys.has(code)) ? 1 : 0);

const toggleView = (store: ExploreStore) => {
  const view: ExploreView =
    store.getState().view === "third" ? "first" : "third";

  store.update({ view });
};

// Digits teleport (0 = the avenue), T opens the teleport menu.
const handleTeleportKey = (
  store: ExploreStore,
  landmarks: Landmark[],
  code: string
): boolean => {
  const { phase } = store.getState();

  const digit = code.startsWith(DIGIT_PREFIX)
    ? Number(code.slice(DIGIT_PREFIX.length))
    : Number.NaN;

  if (digit === 0 && store.avenue) {
    store.teleport(AVENUE_TELEPORT_ID);

    if (phase === "menu") {
      store.play();
    }

    return true;
  }

  const landmark = landmarks[digit - 1];

  if (landmark) {
    store.teleport(landmark.id);

    if (phase === "menu") {
      store.play();
    }

    return true;
  }

  if (code === "KeyT") {
    if (phase === "menu") {
      store.update({ phase: "paused" });
    } else {
      store.release();
      store.update({ phase: "menu" });
    }

    return true;
  }

  return false;
};

// Keyboard, pointer lock and mouse look. Movement keys only count while
// playing; T, V, Esc and the number keys work outside a board.
const useExploreInput = (store: ExploreStore, landmarks: Landmark[]) => {
  const gl = useThree(({ gl: renderer }) => renderer);

  useEffect(() => {
    const canvas = gl.domElement;
    store.lockTarget = canvas;
    const { input } = store;

    const onKeyDown = (event: KeyboardEvent) => {
      const { phase } = store.getState();

      // A job board, hotspot card or the character picker owns the
      // keyboard while it is open.
      const blocked =
        phase === "board" || gameStore.getState().phase === "select";

      if (isTyping(event) || blocked) {
        return;
      }

      if (handleTeleportKey(store, landmarks, event.code)) {
        return;
      }

      if (event.code === "KeyV") {
        toggleView(store);

        return;
      }

      if (event.code === "Escape") {
        if (phase === "menu" || phase === "playing") {
          store.release();
          store.update({ phase: "paused" });
        }

        return;
      }

      if (phase === "playing" && MOVE_KEYS.has(event.code)) {
        event.preventDefault();
        input.keys.add(event.code);
      }
    };

    const onKeyUp = (event: KeyboardEvent) => {
      input.keys.delete(event.code);
    };

    const onBlur = () => input.keys.clear();

    const onLockChange = () => {
      const locked = document.pointerLockElement === canvas;
      const { phase } = store.getState();

      if (locked) {
        store.update({ phase: "playing" });
      } else if (phase === "playing") {
        input.keys.clear();
        store.update({ phase: "paused" });
      }
    };

    // Playing without the lock (after a board closed, or a refused re-lock):
    // a click on the view takes it back.
    const onCanvasClick = () => {
      const unlocked = document.pointerLockElement !== canvas;

      if (!store.touch && unlocked && store.getState().phase === "playing") {
        store.play();
      }
    };

    const onMouseMove = (event: MouseEvent) => {
      if (document.pointerLockElement !== canvas) {
        return;
      }

      const dx = MathUtils.clamp(
        event.movementX,
        -MAX_MOUSE_STEP,
        MAX_MOUSE_STEP
      );

      const dy = MathUtils.clamp(
        event.movementY,
        -MAX_MOUSE_STEP,
        MAX_MOUSE_STEP
      );

      input.lookYaw -= dx * MOUSE_SENSITIVITY;
      input.lookPitch -= dy * MOUSE_SENSITIVITY;
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", onBlur);
    canvas.addEventListener("click", onCanvasClick);
    document.addEventListener("pointerlockchange", onLockChange);
    document.addEventListener("mousemove", onMouseMove);

    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("blur", onBlur);
      canvas.removeEventListener("click", onCanvasClick);
      document.removeEventListener("pointerlockchange", onLockChange);
      document.removeEventListener("mousemove", onMouseMove);
      store.lockTarget = null;
      store.release();
    };
  }, [gl, store, landmarks]);
};

// Swaps the orbit lens for the game one and restores it on exit.
const useGameLens = (mapFov: number) => {
  const camera = useThree(({ camera: active }) => active);

  useEffect(() => {
    if (!(camera instanceof PerspectiveCamera)) {
      return;
    }

    camera.fov = EXPLORE_FOV;
    camera.near = EXPLORE_NEAR;
    camera.far = EXPLORE_FAR;
    camera.rotation.order = "YXZ";
    camera.updateProjectionMatrix();

    return () => {
      camera.fov = mapFov;
      camera.rotation.order = "XYZ";
      camera.updateProjectionMatrix();
    };
  }, [camera, mapFov]);
};

interface Body {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  heading: number;
  grounded: boolean;
  /** Feet height eased over kerbs, for the camera. */
  eyeFeet: number;
  bobPhase: number;
  bobAmount: number;
  jumpHeld: boolean;
  /** 0 walking .. 1 sprinting, eased; drives arm length and FOV kick. */
  sprint: number;
  /** Current spring-arm length. */
  arm: number;
  /** Current shoulder offset (shrinks when the arm is squeezed). */
  shoulder: number;
  /** Last frame's arm limits (walls only / everything), for the dev hook. */
  wallsFree: number;
  solidsFree: number;
  /** Seconds since the last mouse / drag look input. */
  lookIdle: number;
  /** Movement input is straight ahead (no strafe): recentring is safe. */
  forwardOnly: boolean;
  /** Seconds since leaving the ground. */
  airTime: number;
}

interface ExploreDebug {
  play: () => void;
  setPose: (x: number, z: number, yaw?: number, pitch?: number) => void;
  teleport: (index: number) => void;
  /** Adds to the camera orbit, radians (tests have no pointer lock). */
  look: (yaw: number, pitch?: number) => void;
  setView: (view: ExploreView) => void;
  state: () => Record<string, number | string | boolean>;
  /** Player body's screen box [left, top, right, bottom] in CSS px. */
  playerBox: () => number[] | null;
}

declare global {
  interface Window {
    __explore?: ExploreDebug;
  }
}

const applyLook = (
  { input, pose }: ExploreStore,
  view: ExploreView,
  b: Body,
  delta: number
) => {
  const [min, max] =
    view === "third"
      ? [TP_MIN_PITCH, TP_MAX_PITCH]
      : [-FP_MAX_PITCH, FP_MAX_PITCH];

  const looked = input.lookYaw !== 0 || input.lookPitch !== 0;
  b.lookIdle = looked ? 0 : b.lookIdle + delta;
  pose.yaw += input.lookYaw;
  pose.pitch = MathUtils.clamp(pose.pitch + input.lookPitch, min, max);
  input.lookYaw = 0;
  input.lookPitch = 0;
};

/** Shortest signed difference b - a between two angles. */
const angleDelta = (a: number, b: number) =>
  Math.atan2(Math.sin(b - a), Math.cos(b - a));

// Left alone while moving, the camera drifts in behind the body (never when
// the body runs toward the camera or strafes hard) and levels its pitch.
const recentre = (b: Body, pose: ExplorePose, delta: number) => {
  // Only while pushing straight ahead: with strafe held, the body faces off
  // the camera axis, and chasing it would turn the input with it, walking
  // the player in a circle (the "sticky wall slide").
  const moving = Math.hypot(b.vx, b.vz) > RECENTRE_MIN_SPEED;

  if (!(moving && b.forwardOnly) || b.lookIdle < RECENTRE_DELAY) {
    return;
  }

  const diff = angleDelta(pose.yaw, b.heading);

  if (Math.abs(diff) > RECENTRE_MAX_ANGLE) {
    return;
  }

  const blend = 1 - Math.exp(-RECENTRE_RATE * delta);
  pose.yaw += diff * blend;
  pose.pitch += (TP_SPAWN_PITCH - pose.pitch) * blend;
};

// Wish direction from keys + stick relative to the camera, eased into the
// body's velocity; the body turns toward it. Jump is edge-triggered so
// holding Space doesn't bunny-hop forever.
const steer = (
  b: Body,
  store: ExploreStore,
  view: ExploreView,
  delta: number
) => {
  const { input, pose } = store;
  const playing = store.getState().phase === "playing";
  const keys = playing ? input.keys : NO_KEYS;
  const stickX = playing ? input.stickX : 0;
  const stickY = playing ? input.stickY : 0;
  let forward = axis(keys, ["KeyW", "ArrowUp"], ["KeyS", "ArrowDown"]) + stickY;

  let strafe =
    axis(keys, ["KeyD", "ArrowRight"], ["KeyA", "ArrowLeft"]) + stickX;

  const wishLength = Math.hypot(forward, strafe);

  if (wishLength > 1) {
    forward /= wishLength;
    strafe /= wishLength;
  }

  b.forwardOnly = forward > 0 && Math.abs(strafe) < FORWARD_ONLY_STRAFE;
  const stickRun = Math.hypot(stickX, stickY) > STICK_RUN;

  const sprinting =
    (keys.has("ShiftLeft") || keys.has("ShiftRight") || stickRun) &&
    wishLength > 0;

  const speed = sprinting ? RUN_SPEED : WALK_SPEED;
  const sin = Math.sin(pose.yaw);
  const cos = Math.cos(pose.yaw);
  const wishX = (-sin * forward + cos * strafe) * speed;
  const wishZ = (-cos * forward - sin * strafe) * speed;
  const blend = 1 - Math.exp(-(b.grounded ? GROUND_ACCEL : AIR_ACCEL) * delta);
  b.vx += (wishX - b.vx) * blend;
  b.vz += (wishZ - b.vz) * blend;
  b.sprint = MathUtils.damp(
    b.sprint,
    sprinting ? 1 : 0,
    SPRINT_RESPONSE,
    delta
  );

  if (view === "first") {
    b.heading = pose.yaw;
  } else if (wishLength > 0) {
    const target = yawTowards(wishX, wishZ);
    const turn = 1 - Math.exp(-TURN_RATE * delta);
    b.heading += angleDelta(b.heading, target) * turn;
  }

  const jumpPressed = keys.has("Space") || input.jump;
  input.jump = false;

  if (jumpPressed && !b.jumpHeld && b.grounded) {
    b.vy = JUMP_SPEED;
    b.grounded = false;
  }

  b.jumpHeld = jumpPressed;
};

// People on the footpath are soft obstacles: the body slides round them
// rather than walking through (traffic publishes them in gameStore.crowd).
const CROWD_REACH = 3;

const pushOutOfCrowd = (point: { x: number; z: number }) => {
  for (const agent of gameStore.crowd) {
    const dx = point.x - agent.x;
    const dz = point.z - agent.z;

    if (Math.abs(dx) > CROWD_REACH || Math.abs(dz) > CROWD_REACH) {
      continue;
    }

    const min = agent.radius + BODY_RADIUS;
    const d = Math.hypot(dx, dz);

    if (d >= min || d < 1e-6) {
      continue;
    }

    point.x = agent.x + (dx / d) * min;
    point.z = agent.z + (dz / d) * min;
  }
};

const keepInPlayArea = (
  world: CollisionWorld,
  point: { x: number; z: number }
) => {
  const { minX, maxX, minZ, maxZ } = world.bounds;
  point.x = MathUtils.clamp(
    point.x,
    minX + PLAY_AREA_MARGIN,
    maxX - PLAY_AREA_MARGIN
  );
  point.z = MathUtils.clamp(
    point.z,
    minZ + PLAY_AREA_MARGIN,
    maxZ - PLAY_AREA_MARGIN
  );
};

// Small steps, each resolved against the colliders; velocity then follows
// what actually happened, so a wall removes only the into-wall component.
const moveHorizontally = (
  b: Body,
  world: CollisionWorld | null,
  delta: number
) => {
  const dx = b.vx * delta;
  const dz = b.vz * delta;
  const steps = Math.max(1, Math.ceil(Math.hypot(dx, dz) / MAX_SUBSTEP));
  const point = { x: b.x, z: b.z };

  for (let step = 0; step < steps; step += 1) {
    point.x += dx / steps;
    point.z += dz / steps;

    if (world) {
      resolveTrafficCollisions(point, BODY_RADIUS);
      pushOutOfCrowd(point);
      resolveCollisions(world, point, BODY_RADIUS, b.y);
      keepInPlayArea(world, point);
    }
  }

  if (delta > 0) {
    b.vx = (point.x - b.x) / delta;
    b.vz = (point.z - b.z) / delta;
  }

  b.x = point.x;
  b.z = point.z;
};

// Gravity, then land on / follow the district surface.
const moveVertically = (b: Body, ground: GroundMesh[], delta: number) => {
  b.vy -= GRAVITY * delta;
  b.y += b.vy * delta;

  const floor =
    groundHeight(ground, b.x, Math.max(b.y, b.eyeFeet), b.z) ?? FALLBACK_GROUND;

  const stickToGround = b.grounded && b.vy <= 0 && b.y - floor < SNAP_DOWN;

  if (b.y <= floor || stickToGround) {
    b.y = floor;
    b.vy = 0;
    b.grounded = true;
  } else {
    b.grounded = false;
  }

  b.airTime = b.grounded ? 0 : b.airTime + delta;
  b.eyeFeet = b.grounded
    ? MathUtils.damp(b.eyeFeet, b.y, EYE_SMOOTHING, delta)
    : b.y;
};

// Eye at 1.7 m with a subtle walking bob and sway.
const placeFirstPerson = (
  camera: Camera,
  b: Body,
  pose: ExplorePose,
  delta: number
) => {
  const horizontal = Math.hypot(b.vx, b.vz);
  const bobTarget = b.grounded ? Math.min(1, horizontal / WALK_SPEED) : 0;
  b.bobAmount = MathUtils.damp(b.bobAmount, bobTarget, BOB_RESPONSE, delta);
  b.bobPhase += (horizontal / BOB_STRIDE) * Math.PI * delta;
  const bobY = Math.abs(Math.sin(b.bobPhase)) * BOB_HEIGHT * b.bobAmount;
  const sway = Math.sin(b.bobPhase) * BOB_SWAY * b.bobAmount;
  const sin = Math.sin(pose.yaw);
  const cos = Math.cos(pose.yaw);
  camera.position.set(
    b.x + cos * sway,
    b.eyeFeet + EYE_HEIGHT + bobY,
    b.z - sin * sway
  );
  camera.rotation.set(pose.pitch, pose.yaw, 0, "YXZ");
  b.arm = 0;
};

const head = new Vector3();

/** End of the arm, before the shoulder offset. */
const pivot = new Vector3();
const right = new Vector3();
const back = new Vector3();

const armDirection = (out: Vector3, yaw: number, placePitch: number) => {
  const cosP = Math.cos(placePitch);

  return out.set(
    Math.sin(yaw) * cosP,
    -Math.sin(placePitch),
    Math.cos(yaw) * cosP
  );
};

const cameraPoint = { x: 0, z: 0 };
const armEnd = new Vector3();
const forwardDir = new Vector3();

/**
 * True when the camera at `arm` along `back` sits clear beyond a GLB solid
 * that starts `free` metres out: a ray cast back from the camera meets a
 * different surface (the object's far side) with room to spare. False when
 * the camera would be inside the object.
 */
const cameraBeyond = (
  obstacles: CameraObstacles,
  arm: number,
  free: number
): boolean => {
  armEnd.copy(head).addScaledVector(back, arm);
  forwardDir.copy(back).negate();
  const behind = solidDistance(obstacles.solids, armEnd, forwardDir, arm);
  const nearSide = free + CAMERA_MARGIN;

  return behind > CAMERA_MARGIN && nearSide + behind < arm - OCCLUDER_MIN_DEPTH;
};

// Over-the-shoulder spring arm: straight back from the head along the view
// direction as far as walls, roofs, the ground, the avenue facades and the
// office GLBs allow, then out to the right shoulder as far as there is room.
// Walls snap the arm in (the camera never clips one) and it eases back out;
// a kiosk or sign passing between camera and body eases it in instead.
// Street props (tree trunks, poles, parked vehicles) are ignored on purpose:
// pulling in for every trunk made the view pump along the footpath, which
// GTA never does. Backed against a wall, the arm stays level at head height
// and the shot tightens over the shoulder.
const placeThirdPerson = (
  camera: Camera,
  b: Body,
  pose: ExplorePose,
  ground: GroundMesh[],
  world: CollisionWorld | null,
  obstacles: CameraObstacles,
  delta: number
) => {
  head.set(b.x, b.eyeFeet + PIVOT_HEIGHT, b.z);
  right.set(Math.cos(pose.yaw), 0, -Math.sin(pose.yaw));
  const wanted = MathUtils.lerp(ARM_LENGTH, ARM_LENGTH_SPRINT, b.sprint);
  // Looking up swings the view but only lowers the camera a little.
  const placePitch = pose.pitch > 0 ? pose.pitch * LOOK_UP_DROP : pose.pitch;
  armDirection(back, pose.yaw, placePitch);
  // The arm runs straight back from the head; the shoulder offset is added
  // at its end. A kiosk or wall beside the camera then only slides it in
  // sideways (at most SHOULDER) instead of collapsing the whole arm.
  const walls = wallDistance(ground, world, head, back, wanted);
  const free = clearDistance(ground, world, obstacles, head, back, wanted);
  b.wallsFree = walls;
  b.solidsFree = free;

  if (free >= b.arm) {
    b.arm = MathUtils.damp(b.arm, free, ARM_EXTEND_RATE, delta);
  } else if (walls < b.arm || !cameraBeyond(obstacles, b.arm, free)) {
    // A wall, or the camera would sit inside the object: snap in.
    b.arm = free;
  } else {
    // Something (a kiosk, a sign) passes between the camera and the body
    // while the camera itself is clear of it: ease in instead of popping.
    b.arm = MathUtils.damp(b.arm, free, OCCLUDER_IN_RATE, delta);
  }

  pivot.copy(head).addScaledVector(back, b.arm);

  // Tighter to the head as the arm shortens, so the body keeps its place
  // on screen; with no arm at all the camera is at the head (body hidden).
  const shoulderFor = Math.min(
    MathUtils.clamp((b.arm / ARM_LENGTH) * SHOULDER, MIN_SHOULDER, SHOULDER),
    clearDistance(ground, world, obstacles, pivot, right, SHOULDER)
  );

  // Slide in at once, back out smoothly.
  b.shoulder =
    shoulderFor < b.shoulder
      ? shoulderFor
      : MathUtils.damp(b.shoulder, shoulderFor, SHOULDER_RESPONSE, delta);
  camera.position.copy(pivot).addScaledVector(right, b.shoulder);

  // A ray grazing a wall leaves the camera closer to it than the along-ray
  // margin; push it out sideways so the near plane never cuts the wall.
  if (world) {
    cameraPoint.x = camera.position.x;
    cameraPoint.z = camera.position.z;
    pushCameraOut(world, cameraPoint, CAMERA_MARGIN, camera.position.y);
    camera.position.x = cameraPoint.x;
    camera.position.z = cameraPoint.z;
  }

  let minY = b.eyeFeet + CAMERA_MIN_HEIGHT;

  const floor = groundHeight(
    ground,
    camera.position.x,
    camera.position.y,
    camera.position.z
  );

  if (floor !== null) {
    minY = Math.max(minY, floor + CAMERA_GROUND_CLEARANCE);
  }

  camera.position.y = Math.max(camera.position.y, minY);
  camera.rotation.set(pose.pitch, pose.yaw, 0, "YXZ");
};

/** Vertical FOV that keeps portrait phones from a letterbox-slit view. */
const baseFov = (aspect: number) => {
  const minVertical = MathUtils.radToDeg(
    2 *
      Math.atan(
        Math.tan(MathUtils.degToRad(MIN_HORIZONTAL_FOV) / 2) /
          Math.max(aspect, 0.1)
      )
  );

  return MathUtils.clamp(minVertical, EXPLORE_FOV, MAX_FOV);
};

const applyFov = (camera: Camera, b: Body) => {
  if (!(camera instanceof PerspectiveCamera)) {
    return;
  }

  const fov = baseFov(camera.aspect) + SPRINT_FOV_KICK * b.sprint;

  if (Math.abs(camera.fov - fov) > 0.01) {
    camera.fov = fov;
    camera.updateProjectionMatrix();
  }
};

/** True when the camera sits inside (or right against) the body. */
const cameraInsideBody = (camera: Camera, b: Body) => {
  const { x, y, z } = camera.position;

  return (
    Math.hypot(x - b.x, z - b.z) < HIDE_BODY_DISTANCE &&
    y > b.eyeFeet - HIDE_BODY_DISTANCE &&
    y < b.eyeFeet + BODY_TOP + HIDE_BODY_DISTANCE
  );
};

const animationOf = (b: Body, horizontal: number): CharacterAnimation => {
  const airborne =
    !b.grounded &&
    (b.vy > JUMP_ANIMATION_VY || b.airTime > JUMP_ANIMATION_AIRTIME);

  if (airborne) {
    return "jump";
  }

  if (horizontal > RUN_THRESHOLD) {
    return "run";
  }

  return horizontal > WALK_THRESHOLD ? "walk" : "idle";
};

const forward = new Vector3();

// Mirrors the body into the explore pose (HUD, minimap) and the shared game
// store (traffic, audio, characters), and the camera into the listener.
const publish = (b: Body, pose: ExplorePose, camera: Camera) => {
  const horizontal = Math.hypot(b.vx, b.vz);
  pose.x = b.x;
  pose.y = b.y;
  pose.z = b.z;
  pose.heading = b.heading;
  pose.speed = horizontal;
  const { player, listener } = gameStore;
  player.x = b.x;
  player.y = b.y;
  player.z = b.z;
  player.vx = b.vx;
  player.vy = b.vy;
  player.vz = b.vz;
  player.heading = b.heading;
  player.speed = horizontal;
  player.grounded = b.grounded;
  player.animation = animationOf(b, horizontal);
  camera.getWorldDirection(forward);
  listener.x = camera.position.x;
  listener.y = camera.position.y;
  listener.z = camera.position.z;
  listener.fx = forward.x;
  listener.fy = forward.y;
  listener.fz = forward.z;
};

const findNearest = (
  landmarks: Landmark[],
  world: CollisionWorld | null,
  x: number,
  z: number
): NearbyOffice | null => {
  let nearest: Landmark | null = null;
  let best = Infinity;

  for (const landmark of landmarks) {
    const distance = entranceDistance(landmark, world, x, z);

    if (distance < best) {
      best = distance;
      nearest = landmark;
    }
  }

  if (!nearest) {
    return null;
  }

  return {
    atFront: best < FRONT_PROMPT_DISTANCE,
    distance: Math.round(best),
    id: nearest.id,
    name: nearest.name,
    tagline: nearest.tagline,
  };
};

const sameStreet = (a: StreetInfo | null, b: StreetInfo | null) =>
  a?.name === b?.name &&
  a?.next?.id === b?.next?.id &&
  a?.next?.distance === b?.next?.distance;

const findStreet = (
  route: AvenueRoute | null,
  landmarks: Landmark[],
  x: number,
  z: number,
  yaw: number
): StreetInfo | null => {
  if (!route) {
    return null;
  }

  const fix = locateOnAvenue(route, x, z);

  if (!fix) {
    return null;
  }

  const ahead = nextOfficeAhead(route, fix, yaw);
  const landmark = ahead && landmarks.find(({ id }) => id === ahead.id);

  return {
    name: route.avenue.name,
    next:
      ahead && landmark
        ? { distance: ahead.distance, id: ahead.id, name: landmark.name }
        : null,
  };
};

const sameOffice = (a: NearbyOffice | null, b: NearbyOffice | null) =>
  a?.id === b?.id && a?.distance === b?.distance && a?.atFront === b?.atFront;

/**
 * Standing spot facing a hotspot's entrance: out from the building along
 * the building→entrance direction, nudged until the spot is free.
 */
const hotspotPose = (
  hotspot: Interactable,
  world: CollisionWorld | null
): Pose => {
  const { entrance, position } = hotspot;
  let dx = entrance.x - position.x;
  let dz = entrance.z - position.z;
  const length = Math.hypot(dx, dz);
  [dx, dz] = length > 0.01 ? [dx / length, dz / length] : [0, 1];
  let x = entrance.x + dx * HOTSPOT_TELEPORT_DISTANCE;
  let z = entrance.z + dz * HOTSPOT_TELEPORT_DISTANCE;

  if (world && !isSpotFree(world, x, z, BODY_RADIUS * 2)) {
    const probe = { x, z };
    resolveCollisions(world, probe, BODY_RADIUS * 2, 0);
    ({ x, z } = probe);
  }

  return {
    pitch: TP_SPAWN_PITCH,
    x,
    yaw: yawTowards(entrance.x - x, entrance.z - z),
    z,
  };
};

const FOOTPATH_STEP = 0.5;

// Once on the footpath, step this much further in, clear of the kerb.
const FOOTPATH_INSET = 1;
const FOOTPATH_CLEARANCE = 0.8;

/**
 * Third person stands the character on the footpath facing the office,
 * not on the carriageway where the eye-level spawn is authored: walk from
 * that spot toward the entrance until the ground is no longer asphalt.
 */
const footpathPose = (
  pose: Pose,
  landmark: Landmark,
  world: CollisionWorld | null,
  avenue: AvenueRoute | null
): Pose => {
  if (!world) {
    return pose;
  }

  const plot = world.landmarks.find(({ id }) => id === landmark.id);
  const [ex, ez] = plot?.entrance ?? [landmark.x, landmark.z];

  const standable = (x: number, z: number) =>
    surfaceAt(world, avenue, x, z) !== "asphalt" &&
    isSpotFree(world, x, z, FOOTPATH_CLEARANCE);

  const facing = (x: number, z: number): Pose => ({
    pitch: TP_OFFICE_PITCH,
    x,
    yaw: yawTowards(ex - x, ez - z),
    z,
  });

  if (standable(pose.x, pose.z)) {
    return facing(pose.x, pose.z);
  }

  const length = Math.hypot(ex - pose.x, ez - pose.z);
  const dx = (ex - pose.x) / Math.max(length, 1e-3);
  const dz = (ez - pose.z) / Math.max(length, 1e-3);

  for (let d = FOOTPATH_STEP; d < length - 1; d += FOOTPATH_STEP) {
    const x = pose.x + dx * d;
    const z = pose.z + dz * d;

    if (standable(x, z)) {
      const ix = x + dx * FOOTPATH_INSET;
      const iz = z + dz * FOOTPATH_INSET;

      return standable(ix, iz) ? facing(ix, iz) : facing(x, z);
    }
  }

  return pose;
};

interface ExplorePlayerProps {
  store: ExploreStore;
  world: CollisionWorld | null;
  landmarks: Landmark[];
  districtUrl: string;
  spawnId: string | null;
  mapFov: number;
}

const createBody = (): Body => ({
  airTime: 0,
  arm: ARM_LENGTH,
  bobAmount: 0,
  bobPhase: 0,
  eyeFeet: 0,
  forwardOnly: false,
  grounded: false,
  heading: 0,
  jumpHeld: false,
  lookIdle: 0,
  shoulder: SHOULDER,
  solidsFree: ARM_LENGTH,
  sprint: 0,
  vx: 0,
  vy: 0,
  vz: 0,
  wallsFree: ARM_LENGTH,
  x: 0,
  y: 0,
  z: 0,
});

interface ExploreDebugSources {
  body: RefObject<Body>;
  bodyRef: RefObject<Group | null>;
  frameTimes: number[];
  ground: GroundMesh[];
  landmarks: Landmark[];
  obstacles: CameraObstacles;
  placeAt: (pose: Pose, pitch?: number) => void;
  sceneCamera: Camera;
  sceneSize: { height: number; width: number };
  stepTimes: number[];
  store: ExploreStore;
}

// Publishes the `window.__explore` test handle (dev and profiling builds).
const useExploreDebugHook = ({
  body,
  bodyRef,
  frameTimes,
  ground,
  landmarks,
  obstacles,
  placeAt,
  sceneCamera,
  sceneSize,
  stepTimes,
  store,
}: ExploreDebugSources) => {
  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }

    window.__explore = {
      look: (yaw, pitch = 0) => {
        store.input.lookYaw += yaw;
        store.input.lookPitch += pitch;
      },
      play: () => store.update({ phase: "playing" }),
      playerBox: () => {
        const avatar = bodyRef.current;

        if (!avatar) {
          return null;
        }

        const box = new Box3().setFromObject(avatar, true);

        if (box.isEmpty()) {
          return null;
        }

        const { height, width } = sceneSize;
        const xs: number[] = [];
        const ys: number[] = [];

        for (const cx of [box.min.x, box.max.x]) {
          for (const cy of [box.min.y, box.max.y]) {
            for (const cz of [box.min.z, box.max.z]) {
              const point = new Vector3(cx, cy, cz).project(sceneCamera);
              xs.push(((point.x + 1) / 2) * width);
              ys.push(((1 - point.y) / 2) * height);
            }
          }
        }

        return [
          Math.min(...xs),
          Math.min(...ys),
          Math.max(...xs),
          Math.max(...ys),
        ];
      },
      setPose: (x, z, yaw, pitch) =>
        placeAt({
          pitch: pitch ?? store.pose.pitch,
          x,
          yaw: yaw ?? store.pose.yaw,
          z,
        }),
      setView: (next) => store.update({ view: next }),
      state: () => {
        const sorted = frameTimes.toSorted((a, b) => a - b);
        const median = sorted[Math.floor(sorted.length / 2)] ?? 0;
        const b = body.current;

        return {
          arm: b.arm,
          cameraX: sceneCamera.position.x,
          cameraY: sceneCamera.position.y,
          cameraZ: sceneCamera.position.z,
          fps: median > 0 ? Math.round(1 / median) : 0,
          groundMeshes: ground.length,
          grounded: b.grounded,
          heading: b.heading,
          obstacleSolids: obstacles.solids.length,
          phase: store.getState().phase,
          pitch: store.pose.pitch,
          shoulder: b.shoulder,
          solidsFree: b.solidsFree,
          speed: store.pose.speed,
          stepMs:
            stepTimes.reduce((sum, ms) => sum + ms, 0) /
            Math.max(1, stepTimes.length),
          view: store.getState().view,
          wallsFree: b.wallsFree,
          x: store.pose.x,
          y: store.pose.y,
          yaw: store.pose.yaw,
          z: store.pose.z,
        };
      },
      teleport: (index) => {
        if (index < 0) {
          store.teleport(AVENUE_TELEPORT_ID);

          return;
        }

        const landmark = landmarks[index];

        if (landmark) {
          store.teleport(landmark.id);
        }
      },
    };

    return () => {
      window.__explore = undefined;
    };
  });
};

export const ExplorePlayer = ({
  store,
  world,
  landmarks,
  districtUrl,
  spawnId,
  mapFov,
}: ExplorePlayerProps) => {
  const ground = useGroundBvh(districtUrl);
  const { interactables, manifest } = useGameContext();
  const [obstacles] = useState(createCameraObstacles);
  const sceneCamera = useThree(({ camera }) => camera);
  const sceneSize = useThree(({ size }) => size);
  // Office / hotspot GLBs near the player; the scene loads them anyway.
  const [nearbyUrls, setNearbyUrls] = useState("");

  const obstacleSources = useMemo((): ObstacleSource[] => {
    // The district's meshes are already in the ground BVH; unclipped layers
    // (the outskirts ring) lie beyond anywhere the player can walk.
    const sources: ObstacleSource[] = [];

    for (const { url, clip } of manifest.layers) {
      if (url !== districtUrl && clip) {
        sources.push({ url });
      }
    }

    for (const url of nearbyUrls ? nearbyUrls.split(" ") : []) {
      sources.push({ url });
    }

    return sources;
  }, [manifest.layers, districtUrl, nearbyUrls]);

  const view = useExploreView(store);
  useExploreInput(store, landmarks);
  useGameLens(mapFov);
  const [bodyState] = useState(createBody);
  const body = useRef<Body>(bodyState);
  const bodyRef = useRef<Group>(null);
  const blobRef = useRef<Mesh>(null);
  const nearbyTimer = useRef(NEARBY_INTERVAL);
  const [frameTimes] = useState<number[]>(() => []);
  // Milliseconds spent in this component's frame step, for the dev hook.
  const [stepTimes] = useState<number[]>(() => []);

  useEffect(() => {
    store.groundAt = (x, z) => groundHeight(ground, x, 2, z);

    return () => {
      store.groundAt = null;
    };
  }, [store, ground]);

  const placeAt = (pose: Pose, pitch = pose.pitch) => {
    const b = body.current;
    b.x = pose.x;
    b.z = pose.z;
    b.vx = 0;
    b.vz = 0;
    b.vy = 0;
    const floor = groundHeight(ground, pose.x, 2, pose.z) ?? FALLBACK_GROUND;
    b.y = floor;
    b.eyeFeet = floor;
    b.grounded = true;
    b.heading = pose.yaw;
    // Start at full length: the first frame snaps it in against any wall,
    // so a teleport never opens inside the character's head.
    b.arm = ARM_LENGTH;
    b.shoulder = SHOULDER;
    b.lookIdle = 0;
    store.pose.yaw = pose.yaw;
    store.pose.pitch = pitch;
    store.input.lookYaw = 0;
    store.input.lookPitch = 0;
  };

  // Teleport and spawn poses look up at the signage from eye level; the
  // follow camera wants a gentle downward look over the shoulder instead.
  const spawnPitch = (pose: Pose) =>
    store.getState().view === "third" ? TP_SPAWN_PITCH : pose.pitch;

  const placeAtOffice = (landmark: Landmark) => {
    const pose = teleportPose(landmark, world);

    if (store.getState().view === "third") {
      placeAt(footpathPose(pose, landmark, world, store.avenue));
    } else {
      placeAt(pose);
    }
  };

  const teleportTo = (id: string) => {
    if (id === AVENUE_TELEPORT_ID) {
      if (store.avenue) {
        const pose = avenueStartPose(store.avenue);
        placeAt(pose, spawnPitch(pose));
      }

      return;
    }

    const landmark = landmarks.find((candidate) => candidate.id === id);

    if (landmark) {
      placeAtOffice(landmark);

      return;
    }

    const hotspot = interactables.find(
      (item) => item.id === id && item.kind === "hotspot"
    );

    if (hotspot) {
      placeAt(hotspotPose(hotspot, world));
    }
  };

  // Spawn once, in front of the selected (or first) office.
  const spawned = useRef(false);
  useLayoutEffect(() => {
    if (spawned.current) {
      return;
    }

    spawned.current = true;

    const landmark =
      landmarks.find(({ id }) => id === spawnId) ?? landmarks[0] ?? null;

    if (landmark) {
      placeAtOffice(landmark);
    }
  });

  useExploreDebugHook({
    body,
    bodyRef,
    frameTimes,
    ground,
    landmarks,
    obstacles,
    placeAt,
    sceneCamera,
    sceneSize,
    stepTimes,
    store,
  });

  // Nearest office, street and footstep surface, a few times a second.
  const updateSurroundings = (b: Body) => {
    const nearest = findNearest(landmarks, world, b.x, b.z);

    if (!sameOffice(store.getState().nearest, nearest)) {
      store.update({ nearest });
    }

    const street = findStreet(
      store.avenue,
      landmarks,
      b.x,
      b.z,
      store.pose.yaw
    );

    if (!sameStreet(store.getState().street, street)) {
      store.update({ street });
    }

    gameStore.player.surface = surfaceAt(world, store.avenue, b.x, b.z);
    const urls: string[] = [];

    for (const { x, z, url } of [...landmarks, ...manifest.hotspots]) {
      if (url && Math.hypot(x - b.x, z - b.z) < OBSTACLE_RANGE) {
        urls.push(url);
      }
    }

    const near = urls.toSorted().join(" ");

    if (near !== nearbyUrls) {
      setNearbyUrls(near);
    }
  };

  useFrame(({ camera }, rawDelta) => {
    const started = performance.now();
    const delta = Math.min(rawDelta, MAX_DELTA);
    let remaining = Math.min(rawDelta, MAX_CATCHUP);
    frameTimes.push(rawDelta);

    if (frameTimes.length > FPS_WINDOW) {
      frameTimes.shift();
    }

    const b = body.current;

    if (store.pendingTeleport) {
      teleportTo(store.pendingTeleport);
      store.teleported();
    }

    applyLook(store, view, b, delta);

    // Fixed-size physics steps: speed in m/s holds even at 10 fps.
    while (remaining > 0) {
      const step = Math.min(remaining, MAX_DELTA);
      remaining -= step;
      steer(b, store, view, step);
      moveHorizontally(b, world, step);
      moveVertically(b, ground, step);
    }

    if (view === "third") {
      if (store.getState().phase === "playing") {
        recentre(b, store.pose, delta);
      }

      placeThirdPerson(camera, b, store.pose, ground, world, obstacles, delta);
    } else {
      placeFirstPerson(camera, b, store.pose, delta);
    }

    applyFov(camera, b);
    camera.updateMatrixWorld();
    publish(b, store.pose, camera);

    const avatar = bodyRef.current;

    if (avatar) {
      avatar.position.set(b.x, b.eyeFeet, b.z);
      avatar.rotation.set(0, b.heading, 0);
      avatar.visible = view === "first" || !cameraInsideBody(camera, b);
    }

    const blob = blobRef.current;

    if (blob) {
      const floor = b.grounded
        ? b.eyeFeet
        : (groundHeight(ground, b.x, b.y, b.z) ?? b.y);

      const lift = Math.min(1, Math.max(0, b.y - floor) / BLOB_FADE_HEIGHT);
      blob.position.set(b.x, floor + BLOB_LIFT, b.z);
      blob.scale.setScalar(1 - lift * 0.5);
    }

    nearbyTimer.current += rawDelta;

    if (nearbyTimer.current >= NEARBY_INTERVAL) {
      nearbyTimer.current = 0;
      updateSurroundings(b);
    }

    stepTimes.push(performance.now() - started);

    if (stepTimes.length > FPS_WINDOW) {
      stepTimes.shift();
    }
  });

  return (
    <>
      <PlayerAvatar
        blobRef={blobRef}
        bodyRef={bodyRef}
        shadowOnly={view === "first"}
      />
      <CameraObstacleLoader obstacles={obstacles} sources={obstacleSources} />
    </>
  );
};
