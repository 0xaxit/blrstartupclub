// Walkers, street dogs and the cow on the footpath walks of lanes.json. They
// step round the player and kerb-parked vehicles, wait at the kerb for a gap
// in traffic before crossing, hurry across, and never stop in a carriageway.

import { pointOn } from "./lanes";
import type { LaneNet, LanePoint, Walk } from "./lanes";
import { forCirclesNear } from "./network";
import type { CircleGrid } from "./network";
import type { TemplateCatalog, TemplateInfo } from "./template-info";

export type PedKind = "walker" | "dog" | "cow";

type PedActivity = "walking" | "browsing" | "talking";

interface PedParams {
  speedLo: number;
  speedHi: number;
  /** Leg-swing radians per metre walked. */
  gait: number;
  /** Chance per second of stopping to sniff / stand (never on a road). */
  pauseRate: number;
  pauseLo: number;
  pauseHi: number;
  /** Walking bob height, metres. */
  bob: number;
  /** Body radius for avoidance, metres. */
  radius: number;
}

const PED_PARAMS = {
  cow: {
    bob: 0,
    gait: 7.8,
    pauseHi: 20,
    pauseLo: 6,
    pauseRate: 0.08,
    radius: 0.85,
    speedHi: 0.45,
    speedLo: 0.3,
  },
  dog: {
    bob: 0,
    gait: 7.8,
    pauseHi: 7,
    pauseLo: 2,
    pauseRate: 0.12,
    radius: 0.35,
    speedHi: 2.1,
    speedLo: 1.5,
  },
  walker: {
    bob: 0.025,
    gait: 4.4,
    pauseHi: 7,
    pauseLo: 3,
    pauseRate: 0.025,
    radius: 0.3,
    speedHi: 1.5,
    speedLo: 1.05,
  },
} as const satisfies Record<PedKind, PedParams>;

const PLAYER_RADIUS = 0.4;

/** Largest sidestep off the walk line, metres. */
const MAX_OFFSET = 1.7;
const OFFSET_SPEED = 1.1;
const AVOID_AHEAD = [0.7, 1.5, 2.4] as const;
const CLEARANCE = 0.12;

/** Blocked this long (player / parked car in the way, no room) -> turn back. */
const TURN_BACK = 2.5;

/** Waiting at the kerb this long -> cross anyway (vehicles brake). */
const KERB_PATIENCE = 12;
const CROSS_HURRY = 1.35;
const KERB_LOOK = 1.6;
const TALK_DISTANCE = 2.1;
const TALK_RATE = 0.22;
const MAX_TALK_PAIRS = 3;

interface Mover {
  x: number;
  z: number;
  yaw: number;
  v: number;
  length: number;
  halfWidth: number;
}

/** Vehicles closer than this are stepped round like any other obstacle, metres. */
const MOVER_AVOID = 9;

export interface Pedestrian {
  /** Stable for the pedestrian's life (snapshot interpolation keys on it). */
  id: number;
  activity: PedActivity;
  template: TemplateInfo;
  kind: PedKind;
  walk: Walk;
  s: number;
  dir: number;
  speed: number;
  pause: number;
  gait: number;
  /** Sidestep off the walk line (+ = walk-left), current and wanted. */
  off: number;
  offTarget: number;
  /** Seconds blocked (turn back) / waiting at the kerb. */
  blocked: number;
  kerbWait: number;
  radius: number;
  x: number;
  y: number;
  z: number;
  yaw: number;
  /** Side of the footpath this person looks toward during a shop stop. */
  browseSide: number;
}

interface CrowdFocus {
  playing: boolean;
  x: number;
  z: number;
}

const rand = (lo: number, hi: number) => lo + Math.random() * (hi - lo);

const pick = <T>(items: readonly T[]): T =>
  items[Math.floor(Math.random() * items.length)];

const roadAt = (walk: Walk, s: number) => {
  const i = Math.round(s / walk.step);

  return i >= 0 && i < walk.road.length && walk.road[i] === 1;
};

export interface Crowd {
  peds: Pedestrian[];
  /** Adds / removes pedestrians toward `want`; `place` picks a hidden spot. */
  sync: (
    want: Record<PedKind, number>,
    place: (x: number, z: number) => boolean
  ) => void;
  step: (
    dt: number,
    focus: CrowdFocus,
    movers: readonly Mover[],
    grid: CircleGrid,
    respawn: (ped: Pedestrian) => boolean
  ) => void;
  /** Picks a spot on a walk for `ped` accepted by `place`. */
  placeOn: (
    ped: Pedestrian,
    place: (x: number, z: number) => boolean
  ) => boolean;
}

export const createCrowd = (
  net: LaneNet,
  set: TemplateCatalog,
  live: Map<TemplateInfo, number>
): Crowd => {
  const peds: Pedestrian[] = [];
  let nextId = 1;
  const point: LanePoint = { tx: 0, tz: 1, x: 0, z: 0 };

  const placeOn = (
    ped: Pedestrian,
    place: (x: number, z: number) => boolean
  ) => {
    for (let attempt = 0; attempt < 24; attempt += 1) {
      const walk = pick(net.walks);
      const s = rand(0, walk.length);

      if (roadAt(walk, s)) {
        continue;
      }

      pointOn(walk, s, point);

      if (place(point.x, point.z)) {
        ped.walk = walk;
        ped.s = s;
        ped.off = 0;
        ped.offTarget = 0;
        ped.blocked = 0;
        ped.kerbWait = 0;
        ped.activity = "walking";
        ped.pause = 0;
        ped.x = point.x;
        ped.z = point.z;

        return true;
      }
    }

    return false;
  };

  const sync: Crowd["sync"] = (want, place) => {
    for (const kind of ["walker", "dog", "cow"] as const) {
      let have = peds.filter((p) => p.kind === kind).length;

      while (have > want[kind]) {
        const index = peds.findIndex((p) => p.kind === kind);
        const [gone] = peds.splice(index, 1);
        live.set(gone.template, (live.get(gone.template) ?? 1) - 1);
        have -= 1;
      }

      const templates = set.byKind.get(kind) ?? [];

      while (
        have < want[kind] &&
        templates.length > 0 &&
        net.walks.length > 0
      ) {
        const options = templates.filter(
          (t) => (live.get(t) ?? 0) < t.capacity
        );

        if (options.length === 0) {
          break;
        }

        const template = pick(options);
        const params = PED_PARAMS[kind];

        const ped: Pedestrian = {
          activity: "walking",
          blocked: 0,
          browseSide: Math.random() < 0.5 ? -1 : 1,
          dir: Math.random() < 0.5 ? 1 : -1,
          gait: rand(0, 6),
          id: nextId,
          kerbWait: 0,
          kind,
          off: 0,
          offTarget: 0,
          pause: 0,
          radius: params.radius,
          s: 0,
          speed: rand(params.speedLo, params.speedHi),
          template,
          walk: net.walks[0],
          x: 0,
          y: 0,
          yaw: 0,
          z: 0,
        };

        if (!placeOn(ped, place)) {
          break;
        }

        live.set(template, (live.get(template) ?? 0) + 1);
        nextId += 1;
        peds.push(ped);
        have += 1;
      }
    }
  };

  /** A vehicle will reach the crossing soon: wait at the kerb. */
  const trafficComing = (ped: Pedestrian, movers: readonly Mover[]) => {
    for (const m of movers) {
      const dx = ped.x - m.x;
      const dz = ped.z - m.z;

      if (dx * dx + dz * dz > 45 * 45 || m.v < 0.8) {
        continue;
      }

      const fx = Math.sin(m.yaw);
      const fz = Math.cos(m.yaw);
      const along = dx * fx + dz * fz;
      const side = Math.abs(dx * fz - dz * fx);

      if (along > -1.5 && along < 5 + m.v * 2.6 && side < 11) {
        return true;
      }
    }

    return false;
  };

  interface Avoid {
    blocked: boolean;
    /** Something is right in front on the current line: sidestep before walking on. */
    stall: boolean;
    target: number;
  }

  const avoid: Avoid = { blocked: false, stall: false, target: 0 };

  /**
   * Picks a sidestep that clears every obstacle a little way ahead, preferring
   * the smallest change; `blocked` when nothing within reach clears.
   */
  const planOffset = (
    ped: Pedestrian,
    focus: CrowdFocus,
    grid: CircleGrid,
    movers: readonly Mover[]
  ): Avoid => {
    const circles: { lat: number; along: number; r: number }[] = [];
    pointOn(ped.walk, ped.s, point);
    const tx = point.tx * ped.dir;
    const tz = point.tz * ped.dir;

    const add = (x: number, z: number, r: number) => {
      const dx = x - point.x;
      const dz = z - point.z;
      const along = dx * tx + dz * tz;

      if (along < -0.3 || along > AVOID_AHEAD[2] + r) {
        return;
      }

      // Walk-left positive, the same convention as the lane frame.
      circles.push({
        along,
        lat: dx * point.tz - dz * point.tx,
        r: r + ped.radius + CLEARANCE,
      });
    };

    if (focus.playing) {
      add(focus.x, focus.z, PLAYER_RADIUS);
    }

    forCirclesNear(grid, point.x, point.z, 4, (c) => add(c.x, c.z, c.r));

    for (const m of movers) {
      if (
        Math.abs(m.x - point.x) > MOVER_AVOID ||
        Math.abs(m.z - point.z) > MOVER_AVOID
      ) {
        continue;
      }

      // A vehicle as a row of circles along its length.
      const r = m.halfWidth + 0.1;
      const count = Math.max(1, Math.ceil(m.length / (2 * r)));
      const fx = Math.sin(m.yaw);
      const fz = Math.cos(m.yaw);

      for (let k = 0; k < count; k += 1) {
        const t =
          count === 1 ? 0 : (k / (count - 1) - 0.5) * (m.length - 2 * r);

        add(m.x + fx * t, m.z + fz * t, r);
      }
    }

    avoid.blocked = false;
    avoid.stall = circles.some(
      (c) => c.along < 0.9 && Math.abs(c.lat - ped.off) < c.r
    );
    avoid.target = 0;

    if (circles.length === 0) {
      avoid.target = 0;

      return avoid;
    }

    const hits = (off: number) =>
      circles.some((c) => Math.abs(c.lat - off) < c.r);

    let best = hits(ped.off) ? Number.NaN : 0;

    if (Number.isNaN(best) || hits(0)) {
      best = Number.NaN;
      // Candidate lines just outside each obstacle, closest to where we are.
      const candidates: number[] = [0];

      for (const c of circles) {
        candidates.push(c.lat - c.r - 0.02, c.lat + c.r + 0.02);
      }

      candidates.sort((a, b) => Math.abs(a - ped.off) - Math.abs(b - ped.off));

      for (const off of candidates) {
        if (Math.abs(off) <= MAX_OFFSET && !hits(off)) {
          best = off;
          break;
        }
      }
    }

    if (Number.isNaN(best)) {
      avoid.blocked = true;
      avoid.target = ped.off;

      return avoid;
    }

    avoid.target = best;

    return avoid;
  };

  /** Walks one pedestrian forward (or waits / sidesteps); true when it moved. */
  const advance = (
    ped: Pedestrian,
    dt: number,
    focus: CrowdFocus,
    movers: readonly Mover[],
    grid: CircleGrid
  ) => {
    const params = PED_PARAMS[ped.kind];
    const onRoad = roadAt(ped.walk, ped.s);

    if (ped.pause > 0 && !onRoad) {
      ped.pause -= dt;

      if (ped.pause <= 0) {
        ped.activity = "walking";
      }

      return false;
    }

    ped.pause = 0;
    ped.activity = "walking";
    const plan = planOffset(ped, focus, grid, movers);
    ped.offTarget = plan.target;
    const atKerb = !onRoad && roadAt(ped.walk, ped.s + ped.dir * KERB_LOOK);

    if (!atKerb) {
      ped.kerbWait = 0;
    }

    if (atKerb && ped.kerbWait < KERB_PATIENCE && trafficComing(ped, movers)) {
      ped.kerbWait += dt;

      return false;
    }

    if (plan.blocked || plan.stall) {
      ped.blocked += plan.blocked ? dt : dt * 0.5;

      if (ped.blocked > TURN_BACK) {
        ped.dir = -ped.dir;
        ped.blocked = 0;
      }

      return false;
    }

    ped.blocked = 0;
    const sidestepping = Math.abs(ped.offTarget - ped.off) > 0.25;
    const pace = (onRoad ? CROSS_HURRY : 1) * (sidestepping ? 0.45 : 1);
    const ds = ped.speed * dt * pace;
    ped.s += ds * ped.dir;
    ped.gait += ds * params.gait;

    if (!onRoad && Math.random() < dt * params.pauseRate) {
      ped.pause = rand(params.pauseLo, params.pauseHi);

      if (ped.kind === "walker") {
        ped.activity = "browsing";
      }
    }

    return true;
  };

  const step: Crowd["step"] = (dt, focus, movers, grid, respawn) => {
    let talkPairs = 0;

    for (const ped of peds) {
      if (ped.activity === "talking" && ped.pause > 0) {
        talkPairs += 1;
      }
    }

    talkPairs = Math.floor(talkPairs / 2);

    if (talkPairs < MAX_TALK_PAIRS) {
      for (const ped of peds) {
        if (
          ped.kind !== "walker" ||
          ped.pause > 0 ||
          roadAt(ped.walk, ped.s) ||
          Math.random() >= dt * TALK_RATE
        ) {
          continue;
        }

        const partner = peds.find(
          (other) =>
            other !== ped &&
            other.kind === "walker" &&
            other.pause <= 0 &&
            !roadAt(other.walk, other.s) &&
            Math.hypot(other.x - ped.x, other.z - ped.z) > 0.9 &&
            Math.hypot(other.x - ped.x, other.z - ped.z) < TALK_DISTANCE
        );

        if (!partner) {
          continue;
        }

        const duration = rand(4, 8);
        ped.pause = duration;
        partner.pause = duration;
        ped.activity = "talking";
        partner.activity = "talking";
        talkPairs += 1;

        if (talkPairs >= MAX_TALK_PAIRS) {
          break;
        }
      }
    }

    for (const ped of peds) {
      const moving = advance(ped, dt, focus, movers, grid);

      if (ped.s < 0 || ped.s > ped.walk.length) {
        ped.dir = -ped.dir;
        ped.s = Math.min(Math.max(ped.s, 0), ped.walk.length);
      }

      const shift = Math.min(
        Math.max(ped.offTarget - ped.off, -OFFSET_SPEED * dt),
        OFFSET_SPEED * dt
      );

      ped.off += shift;
      pointOn(ped.walk, ped.s, point);
      ped.x = point.x + point.tz * ped.off;
      ped.z = point.z - point.tx * ped.off;
      const latSpeed = moving ? (shift / Math.max(dt, 1e-3)) * 0.6 : 0;
      ped.yaw = Math.atan2(
        point.tx * ped.dir * ped.speed + point.tz * latSpeed,
        point.tz * ped.dir * ped.speed - point.tx * latSpeed
      );

      if (ped.activity === "browsing") {
        ped.yaw += (ped.browseSide * Math.PI) / 2;
      } else if (ped.activity === "talking") {
        const partner = peds.find(
          (other) =>
            other !== ped &&
            other.activity === "talking" &&
            Math.abs(other.pause - ped.pause) < 0.2 &&
            Math.hypot(other.x - ped.x, other.z - ped.z) < TALK_DISTANCE
        );

        if (partner) {
          ped.yaw = Math.atan2(partner.x - ped.x, partner.z - ped.z);
        }
      }

      const { bob } = PED_PARAMS[ped.kind];
      ped.y = ped.walk.y + (moving ? Math.abs(Math.sin(ped.gait)) * bob : 0);
      respawn(ped);
    }
  };

  return { peds, placeOn, step, sync };
};
