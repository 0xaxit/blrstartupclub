// Links the traffic-light props baked into avenue.glb (dr_signal) to the
// simulation's signal phases: the baked, always-red lens is hidden and a lit
// lens is drawn in the red, amber or green slot of every head to match what
// the approaching traffic obeys. Junctions without a signal prop become
// unsignalled (vehicles yield by conflict instead of stopping at invisible
// reds).

import {
  Box3,
  CircleGeometry,
  Color,
  InstancedMesh,
  Matrix4,
  MeshBasicMaterial,
  Quaternion,
  Vector3,
} from "three";
import type { BufferGeometry, Object3D } from "three";

import type { SignalLight } from "./signal-phase";
import type { SignalLane } from "./traffic-protocol";

export type { SignalLight } from "./signal-phase";

/** The part of the lane graph the lamps need (the worker owns the rest). */
interface SignalNet {
  junctions: readonly (
    | { id: number; x: number; z: number; signal: boolean }
    | undefined
  )[];
  lanes: readonly (SignalLane | undefined)[];
}

const RED_LENS = /dr_signal__dr_sig_red$/u;
const OFF_LENS = /dr_signal__dr_sig_off$/u;

/** A pole belongs to the nearest signalled junction within this, metres. */
const JUNCTION_REACH = 45;

/** Lens vertices further apart than this in local x belong to different heads. */
const HEAD_GAP = 0.2;
const LENS_FORWARD = 0.012;
const MAX_HEADS = 64;

const LIGHT_COLOR: Record<SignalLight, Color> = {
  amber: new Color(3.2, 1.6, 0.1),
  green: new Color(0.2, 3, 1),
  red: new Color(3.4, 0.25, 0.15),
};

interface HeadSlot {
  /** Local lens centres in the prop frame. */
  red: Vector3;
  amber: Vector3;
  green: Vector3;
  radius: number;
  z: number;
}

interface SignalHead {
  junction: number;
  group: number;
  matrix: Matrix4;
  slot: HeadSlot;
  /** World position of the red lens and the direction the lenses face (tests). */
  lens: { x: number; y: number; z: number };
  facing: { x: number; z: number };
}

export interface SignalLamps {
  mesh: InstancedMesh;
  heads: SignalHead[];
  update: (state: (junction: number, group: number) => SignalLight) => void;
}

/** Splits lens vertices into one box per signal head (gaps in local x). */
const headBoxes = (geometry: BufferGeometry) => {
  const position = geometry.getAttribute("position");
  const xs: number[] = [];

  for (let i = 0; i < position.count; i += 1) {
    xs.push(position.getX(i));
  }

  xs.sort((a, b) => a - b);
  const ranges: [number, number][] = [];

  for (const x of xs) {
    const last = ranges.at(-1);

    if (last && x - last[1] < HEAD_GAP) {
      last[1] = x;
    } else {
      ranges.push([x, x]);
    }
  }

  const boxes = ranges.map(() => new Box3());
  const v = new Vector3();

  for (let i = 0; i < position.count; i += 1) {
    v.fromBufferAttribute(position, i);
    const k = ranges.findIndex(([lo, hi]) => v.x >= lo && v.x <= hi);

    if (k !== -1) {
      boxes[k].expandByPoint(v);
    }
  }

  return boxes;
};

/** Lens slots of one prop (pole head + arm head) from the lens geometry. */
const headSlots = (red: BufferGeometry, off: BufferGeometry): HeadSlot[] => {
  const redBoxes = headBoxes(red);
  const offBoxes = headBoxes(off);
  const slots: HeadSlot[] = [];

  for (const redBox of redBoxes) {
    // The dark lenses of the same head sit directly below its red one.
    const offBox =
      offBoxes.find(
        (box) =>
          box.max.x >= redBox.min.x - 0.05 && box.min.x <= redBox.max.x + 0.05
      ) ?? new Box3();

    if (redBox.isEmpty() || offBox.isEmpty()) {
      continue;
    }

    const redCentre = redBox.getCenter(new Vector3());
    const size = redBox.getSize(new Vector3());
    const lens = Math.max(size.y, 0.05);

    // The dark lenses below red: amber on top, green at the bottom.
    const green = new Vector3(
      redCentre.x,
      offBox.min.y + lens / 2,
      redCentre.z
    );

    const amber = new Vector3(
      redCentre.x,
      offBox.max.y - lens / 2,
      redCentre.z
    );

    slots.push({
      amber,
      green,
      radius: Math.min(size.x, size.y) * 0.42,
      red: redCentre,
      z: redBox.max.z + LENS_FORWARD,
    });
  }

  return slots;
};

const nearestSignalJunction = (net: SignalNet, x: number, z: number) => {
  let best = -1;
  let bestD = JUNCTION_REACH;

  for (const junction of net.junctions) {
    if (!junction?.signal) {
      continue;
    }

    const d = Math.hypot(junction.x - x, junction.z - z);

    if (d < bestD) {
      bestD = d;
      best = junction.id;
    }
  }

  return best;
};

/** Signal group of the approach a head facing `facing` controls (-1 if none). */
const approachGroup = (
  net: SignalNet,
  junction: number,
  x: number,
  z: number,
  facing: Vector3
) => {
  let best = -1;
  let bestD = Number.POSITIVE_INFINITY;

  for (const lane of net.lanes) {
    if (
      !lane ||
      lane.connector ||
      lane.junction !== junction ||
      lane.group < 0
    ) {
      continue;
    }

    const n = lane.xs.length;
    const ex = lane.xs[n - 1];
    const ez = lane.zs[n - 1];
    const len = Math.hypot(ex - lane.xs[n - 2], ez - lane.zs[n - 2]) || 1;
    const tx = (ex - lane.xs[n - 2]) / len;
    const tz = (ez - lane.zs[n - 2]) / len;

    // The lens faces oncoming traffic: opposite to the lane's direction.
    if (tx * facing.x + tz * facing.z > -0.6) {
      continue;
    }

    const d = Math.hypot(ex - x, ez - z);

    if (d < bestD) {
      bestD = d;
      best = lane.group;
    }
  }

  return best;
};

interface FoundLenses {
  red?: InstancedMesh;
  off?: InstancedMesh;
}

/**
 * Finds the dr_signal props under `root`, links each head to a junction
 * approach and builds the lit-lens overlay. Returns null when no props are
 * loaded yet.
 */
export const linkSignals = (
  root: Object3D,
  net: SignalNet
): SignalLamps | null => {
  const found: FoundLenses = {};
  root.traverse((object) => {
    if (object instanceof InstancedMesh) {
      if (RED_LENS.test(object.name)) {
        found.red = object;
      } else if (OFF_LENS.test(object.name)) {
        found.off = object;
      }
    }
  });
  const { red: redMesh, off: offMesh } = found;

  if (!(redMesh && offMesh)) {
    return null;
  }

  redMesh.updateWorldMatrix(true, false);
  const slots = headSlots(redMesh.geometry, offMesh.geometry);
  const heads: SignalHead[] = [];
  const instance = new Matrix4();
  const world = new Matrix4();
  const position = new Vector3();
  const facing = new Vector3();
  const used = new Set<number>();

  for (let i = 0; i < redMesh.count; i += 1) {
    redMesh.getMatrixAt(i, instance);
    world.multiplyMatrices(redMesh.matrixWorld, instance);
    position.setFromMatrixPosition(world);
    facing.set(0, 0, 1).transformDirection(world);
    const junction = nearestSignalJunction(net, position.x, position.z);

    if (junction < 0) {
      continue;
    }

    const group = approachGroup(net, junction, position.x, position.z, facing);

    if (group < 0) {
      continue;
    }

    used.add(junction);

    for (const slot of slots) {
      const lens = slot.red.clone().applyMatrix4(world);
      heads.push({
        facing: { x: facing.x, z: facing.z },
        group,
        junction,
        lens: { x: lens.x, y: lens.y, z: lens.z },
        matrix: world.clone(),
        slot,
      });
    }
  }

  if (heads.length === 0) {
    return null;
  }

  // Only junctions with a visible signal keep their phases.
  for (const junction of net.junctions) {
    if (junction?.signal && !used.has(junction.id)) {
      junction.signal = false;
    }
  }

  // Hide the baked always-red lenses; the overlay draws the live one.
  const zero = new Matrix4().makeScale(0, 0, 0);

  for (let i = 0; i < redMesh.count; i += 1) {
    redMesh.setMatrixAt(i, zero);
  }

  redMesh.instanceMatrix.needsUpdate = true;

  const count = Math.min(heads.length, MAX_HEADS);
  const material = new MeshBasicMaterial({ toneMapped: false });
  const mesh = new InstancedMesh(new CircleGeometry(1, 20), material, count);
  mesh.name = "traffic.signal-lamps";
  mesh.frustumCulled = false;
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  const local = new Matrix4();
  const lens = new Vector3();
  const scale = new Vector3();
  const identity = new Quaternion();
  const out = new Matrix4();
  const lights: SignalLight[] = [];

  const update: SignalLamps["update"] = (state) => {
    for (let i = 0; i < count; i += 1) {
      const head = heads[i];
      const light = state(head.junction, head.group);

      if (lights[i] === light) {
        continue;
      }

      lights[i] = light;
      const centre = head.slot[light];
      lens.set(centre.x, centre.y, head.slot.z);
      scale.setScalar(head.slot.radius);
      local.compose(lens, identity, scale);
      out.multiplyMatrices(head.matrix, local);
      mesh.setMatrixAt(i, out);
      mesh.instanceMatrix.needsUpdate = true;
      mesh.setColorAt(i, LIGHT_COLOR[light]);

      if (mesh.instanceColor) {
        mesh.instanceColor.needsUpdate = true;
      }
    }
  };

  return { heads, mesh, update };
};
