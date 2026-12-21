// The eager GLBs bake a frozen snapshot of traffic into the lanes. With live
// traffic those would be ghost obstacles, so instances standing on a
// carriageway are collapsed to zero scale; vehicles parked at the kerb stay
// and are returned as circles so moving traffic and pedestrians avoid them.
// Node names (three strips the dots from glTF names, so match both forms):
//   avenue.glb  inst.avenue.dr_{auto_N, car_N, bus, bus_1, bike_rN, scooter_rN}__*, inst.avenue.pv_plates,
//               and the buses' boards and livery, inst.avenue.decal_bmtc_{dest,side}[NNN]
//               (parked, always kept: inst.avenue.dr_pk2w_N__*, inst.avenue.dr_auto_parked__*)
//   props.glb   inst.props._src_sl.{auto_rickshaw, car.<paint>, bike, scooter, bmtc_bus}__*
// The integrator can drop the in-road ones from the build instead (see export_vehicles.py).

import { Box3, InstancedMesh, Matrix4, Vector3 } from "three";
import type { Object3D } from "three";

import { distanceToPolyline } from "./lanes";
import type { RoadLine } from "./lanes";
import type { Circle } from "./network";

const AVENUE_TRAFFIC =
  /^inst\.?avenue\.?(?:dr_(?:auto_\d|car_\d|bus(?:_1)?|bike_r\d|scooter_r\d)__|pv_plates|decal_bmtc_(?:dest|side))/u;

const STREET_TRAFFIC =
  /^inst\.?props\.?_src_sl\.?(?:auto_rickshaw|car\.?[a-z]+|bike|scooter|bmtc_bus)__/u;

const PARKED = /^inst\.?avenue\.?dr_(?:pk2w_\d|auto_parked)__/u;

// Plates and bus boards are flat quads: hidden with their vehicle, never an obstacle.
const PLATES = /pv_plates$|decal_bmtc_/u;

/** Avenue: parked on the shoulder when this close to the kerb (district.py rule). */
const AVENUE_SHOULDER = 2;

/** Side streets: kerb-parked vehicles sit within this of the carriageway edge. */
const STREET_SHOULDER = 1.4;
const CIRCLE_PAD = 0.05;

const handled = new WeakSet<InstancedMesh>();
const matrix = new Matrix4();
const world = new Matrix4();
const position = new Vector3();
const zero = new Matrix4().makeScale(0, 0, 0);
const box = new Box3();

interface RoadBox {
  minX: number;
  maxX: number;
  minZ: number;
  maxZ: number;
}

// Scanning every vehicle against every road polyline took ~0.35 s of main
// thread when vehicles.glb landed. A padded bounding box per road rejects
// almost all pairs, and the segment test stops at the first hit.
const roadBoxes = new WeakMap<RoadLine, RoadBox>();

const roadBox = (road: RoadLine): RoadBox => {
  const cached = roadBoxes.get(road);

  if (cached) {
    return cached;
  }

  const pad = road.width / 2;

  const next = {
    maxX: Number.NEGATIVE_INFINITY,
    maxZ: Number.NEGATIVE_INFINITY,
    minX: Number.POSITIVE_INFINITY,
    minZ: Number.POSITIVE_INFINITY,
  };

  for (let i = 0; i < road.pts.length; i += 2) {
    next.minX = Math.min(next.minX, road.pts[i] - pad);
    next.maxX = Math.max(next.maxX, road.pts[i] + pad);
    next.minZ = Math.min(next.minZ, road.pts[i + 1] - pad);
    next.maxZ = Math.max(next.maxZ, road.pts[i + 1] + pad);
  }

  roadBoxes.set(road, next);

  return next;
};

const inRoad = (roads: RoadLine[], x: number, z: number, avenue: boolean) => {
  for (const road of roads) {
    const isAvenue = road.median > 0;

    if (avenue !== isAvenue) {
      continue;
    }

    const bounds = roadBox(road);

    const outside =
      x < bounds.minX || x > bounds.maxX || z < bounds.minZ || z > bounds.maxZ;

    if (outside) {
      continue;
    }

    const shoulder = avenue ? AVENUE_SHOULDER : STREET_SHOULDER;

    if (distanceToPolyline(road.pts, x, z) < road.width / 2 - shoulder) {
      return true;
    }
  }

  return false;
};

/** Vehicle base name: the node name up to the material suffix. */
const baseName = (name: string) => {
  const cut = name.indexOf("__");

  return cut === -1 ? name : name.slice(0, cut);
};

interface Group {
  meshes: InstancedMesh[];
  avenue: boolean;
  parked: boolean;
}

/** Circles covering one kept vehicle (local bounds `bounds`, world `m`). */
const vehicleCircles = (bounds: Box3, m: Matrix4, out: Circle[]) => {
  const sx = bounds.max.x - bounds.min.x;
  const sz = bounds.max.z - bounds.min.z;
  const alongX = sx >= sz;
  const length = alongX ? sx : sz;
  const width = alongX ? sz : sx;
  const cx = (bounds.min.x + bounds.max.x) / 2;
  const cz = (bounds.min.z + bounds.max.z) / 2;
  const count = Math.max(1, Math.round(length / Math.max(width, 0.3)));
  const r = width / 2;
  const a = new Vector3();
  const b = new Vector3();
  // World radius from the transformed half-width (instances may be scaled).
  a.set(cx, 0, cz).applyMatrix4(m);
  b.set(alongX ? cx : cx + r, 0, alongX ? cz + r : cz).applyMatrix4(m);
  const worldR = Math.hypot(b.x - a.x, b.z - a.z) + CIRCLE_PAD;

  for (let k = 0; k < count; k += 1) {
    const t = count === 1 ? 0 : (k / (count - 1) - 0.5) * (length - width);
    const p = new Vector3(alongX ? cx + t : cx, 0, alongX ? cz : cz + t);
    p.applyMatrix4(m);
    out.push({ r: worldR, x: p.x, z: p.z });
  }
};

export interface StaticTrafficScan {
  /** Instances collapsed this pass. */
  hidden: number;
  /** Kerb-parked vehicles found this pass, as avoidance circles. */
  parked: Circle[];
}

/** Hides in-lane static vehicles under `root` and returns the parked ones it kept. */
export const hideStaticTraffic = (
  root: Object3D,
  roads: RoadLine[]
): StaticTrafficScan => {
  const groups = new Map<string, Group>();
  root.traverse((object) => {
    if (!(object instanceof InstancedMesh) || handled.has(object)) {
      return;
    }

    const parked = PARKED.test(object.name);
    const avenue = parked || AVENUE_TRAFFIC.test(object.name);

    if (!(avenue || STREET_TRAFFIC.test(object.name))) {
      return;
    }

    handled.add(object);
    const key = `${object.parent?.uuid ?? ""}:${baseName(object.name)}`;
    const group = groups.get(key) ?? { avenue, meshes: [], parked };
    group.meshes.push(object);
    groups.set(key, group);
  });
  const scan: StaticTrafficScan = { hidden: 0, parked: [] };

  for (const group of groups.values()) {
    const bounds = new Box3();
    let reference: InstancedMesh | null = null;

    for (const mesh of group.meshes) {
      if (PLATES.test(mesh.name)) {
        continue;
      }

      mesh.geometry.computeBoundingBox();

      if (mesh.geometry.boundingBox) {
        box.copy(mesh.geometry.boundingBox);
        bounds.union(box);
      }

      if (!reference || mesh.count > reference.count) {
        reference = mesh;
      }
    }

    for (const mesh of group.meshes) {
      mesh.updateWorldMatrix(true, false);
      let changed = false;

      for (let i = 0; i < mesh.count; i += 1) {
        mesh.getMatrixAt(i, matrix);
        world.multiplyMatrices(mesh.matrixWorld, matrix);
        position.setFromMatrixPosition(world);

        const moving =
          !group.parked && inRoad(roads, position.x, position.z, group.avenue);

        if (moving) {
          mesh.setMatrixAt(i, zero);
          scan.hidden += 1;
          changed = true;
        } else if (mesh === reference && !bounds.isEmpty()) {
          vehicleCircles(bounds, world, scan.parked);
        }
      }

      if (changed) {
        mesh.instanceMatrix.needsUpdate = true;
        mesh.computeBoundingSphere();
      }
    }
  }

  return scan;
};
