// Decides what the world sounds like from where the player stands: mixes the
// ambience beds by zone, schedules random one-shots (birds, temple bells,
// vendor calls, a pressure cooker, the metro), and steps footsteps and wind
// off the shared game state. It only talks to the engine; geometry lives in
// audio-zones.ts.

import { shoutSoundId } from "../audio-bus";
import type { SoundPosition } from "../audio-bus";
import type { GameStore } from "../game-store";
import { KANNADA_LINES } from "../kannada-lines";
import type { WebAudioEngine } from "./audio-engine";
import type { WorldAudioGeometry, ZoneMix } from "./audio-zones";
import { computeMix, viaductLine } from "./audio-zones";

const MIX_INTERVAL = 0.12;
const MAP_LEVEL = 0.8;
const WALK_STRIDE = 0.78;
const RUN_STRIDE = 1.2;
const RUN_SPEED = 3.4;
const MIN_STEP_SPEED = 0.6;
const FULL_SPEED = 7;
const LANDING_SPEED = 2.5;

/** Teleports report absurd speeds for a frame; walking never exceeds this. */
const MAX_STEP_SPEED = 10;
const MIN_STEP_GAP = 0.2;
const GUST_ON = 0.5;
const GUST_COOLDOWN = 9;
const TEMPLE_HEARING = 130;

/** The temple's own atmosphere loop is only heard right at the compound. */
const TEMPLE_LOOP_HEARING = 42;
const TEMPLE_LOOP_LEVEL = 0.95;
const STATION_HUM_LEVEL = 0.95;

/** The avenue bed gives way to a nearby temple compound / station hum. */
const LOCAL_BED_DUCK = 0.45;
const PARK_GRASS = 0.75;
const PARK_GRASS_AVENUE_MAX = 0.3;
const MAP_HONK_REACH = 160;
const AVENUE_PARK_DAMP = 0.78;
const MAP_EVENT_VOLUME = 0.6;
const MAP_EAR_HEIGHT = 30;
const STATION_HEARING = 80;

// No train is rendered, so a pass is only plausible close to a station.
const METRO_HEARING = 110;
const METRO_PASS_SECONDS = 16;
const FIRST_EVENT_DELAY = 9;

/** Birds are fetched on unlock (prefetchNear); the first crow waits for them. */
const FIRST_BIRD_DELAY = 14;
const VENDOR_PASS_SECONDS = 4;
const VENDOR_PASS_MIN = 30;
const VENDOR_PASS_MAX = 55;
const VENDOR_MAX_AVENUE = 0.6;

/** Fetch a zone's one-shots this many times its hearing distance out. */
const PREFETCH_MARGIN = 1.5;
const BIRD_GREEN = 0.3;

/** Heard anywhere on foot: fetched once the player is walking. */
const STREET_SOUNDS: readonly string[] = [
  ...KANNADA_LINES.map(({ id }) => shoutSoundId(id)),
  "bus_brake",
  "tyre_skid",
  "door_open",
  "ui_open",
  "ui_close",
  "wind_gust",
];

type EventKind = "bird" | "bell" | "vendor" | "cooker" | "metro" | "honk";

const EVENT_KINDS = [
  "bird",
  "bell",
  "vendor",
  "cooker",
  "metro",
  "honk",
] as const;

const EVENT_RANGE: Readonly<Record<EventKind, readonly [number, number]>> = {
  bell: [26, 55],
  bird: [5, 22],
  cooker: [50, 110],
  honk: [5, 12],
  metro: [180, 340],
  vendor: [70, 140],
};

const randomBetween = (min: number, max: number): number =>
  min + Math.random() * (max - min);

const clamp01 = (value: number): number => Math.min(1, Math.max(0, value));

const around = (
  frame: ListenerFrame,
  min: number,
  max: number,
  y: number
): SoundPosition => {
  const angle = Math.random() * Math.PI * 2;
  const radius = randomBetween(min, max);

  return {
    x: frame.focus.x + Math.cos(angle) * radius,
    y,
    z: frame.focus.z + Math.sin(angle) * radius,
  };
};

export interface ListenerFrame {
  /** Ears (the camera). */
  ear: SoundPosition;
  fx: number;
  fy: number;
  fz: number;
  /** Where the zone mix is sampled (feet in Explore, ground point in Map). */
  focus: { x: number; z: number };
  mapMode: boolean;
}

export class AmbienceDirector {
  private readonly engine: WebAudioEngine;
  private readonly geo: WorldAudioGeometry;
  private readonly store: GameStore;
  private mixClock = 0;
  private mix: ZoneMix | null = null;
  private readonly timers: Record<EventKind, number>;
  private stepDistance = 0;
  private sinceStep = 0;
  private wasGrounded = true;
  private lastVy = 0;
  private lastGust = 0;
  private gustCooldown = 0;

  constructor(
    engine: WebAudioEngine,
    geo: WorldAudioGeometry,
    store: GameStore
  ) {
    this.engine = engine;
    this.geo = geo;
    this.store = store;
    this.timers = {
      bell: FIRST_EVENT_DELAY + 3,
      bird: FIRST_BIRD_DELAY,
      cooker: 30,
      honk: 3,
      metro: FIRST_EVENT_DELAY + 60,
      vendor: FIRST_EVENT_DELAY + 2,
    };
  }

  update(dt: number, frame: ListenerFrame): void {
    const { engine } = this;

    // Map mode hovers over the district: ears sit just above the ground point
    // being looked at, so positional sounds stay in range of the miniature.
    const ear = frame.mapMode
      ? { x: frame.focus.x, y: MAP_EAR_HEIGHT, z: frame.focus.z }
      : frame.ear;

    engine.setListener(ear, frame.fx, frame.fy, frame.fz);

    if (engine.isMapMode !== frame.mapMode) {
      engine.setMapMode(frame.mapMode);
    }

    this.mixClock -= dt;

    if (this.mixClock <= 0 || !this.mix) {
      this.mixClock = MIX_INTERVAL;
      this.mix = computeMix(frame.focus.x, frame.focus.z, this.geo);
      this.applyBeds(this.mix, frame.mapMode);
      this.prefetchNear(this.mix, frame.mapMode);
    }

    if (!engine.running) {
      return;
    }

    this.tickEvents(dt, frame);

    if (frame.mapMode) {
      return;
    }

    this.tickFootsteps(dt);
    this.tickWind(dt);
  }

  // -- proximity loading ---------------------------------------------------

  /**
   * Lazy one-shots are fetched as the listener nears what plays them, a
   * little before it is in earshot, instead of all at once after unlock.
   * (Loops need nothing here: setLoop fetches a bed the first time its zone
   * asks for it at a non-zero level.)
   */
  private prefetchNear(mix: ZoneMix, mapMode: boolean): void {
    const { engine } = this;

    if (!engine.running) {
      return;
    }

    engine.prefetch("bird_crow");

    if (mix.green > BIRD_GREEN) {
      engine.prefetch("bird_koel");
      engine.prefetch("bird_myna");
    }

    if (mix.templeDistance < TEMPLE_HEARING * PREFETCH_MARGIN) {
      engine.prefetch("temple_bell");
    }

    if (mix.metroDistance < METRO_HEARING * PREFETCH_MARGIN) {
      engine.prefetch("metro_pass");
    }

    if (mapMode) {
      return;
    }

    // On foot: the street (shouts, brakes, doors) and side-street calls.
    for (const id of STREET_SOUNDS) {
      engine.prefetch(id);
    }

    if (mix.avenue < VENDOR_MAX_AVENUE) {
      engine.prefetch("vendor_call");
      engine.prefetch("cooker_whistle");
    }
  }

  // -- beds ----------------------------------------------------------------

  private applyBeds(mix: ZoneMix, mapMode: boolean): void {
    const { engine } = this;
    const level = mapMode ? MAP_LEVEL : 1;
    const { temple } = mix;

    const templeLoop =
      temple && mix.templeDistance < TEMPLE_LOOP_HEARING
        ? clamp01(1 - (mix.templeDistance - 8) / TEMPLE_LOOP_HEARING) *
          TEMPLE_LOOP_LEVEL
        : 0;

    const { station } = mix;

    const hum =
      station && mix.stationDistance < STATION_HEARING
        ? clamp01(1 - mix.stationDistance / STATION_HEARING) * STATION_HUM_LEVEL
        : 0;

    const local = mapMode ? 0 : Math.max(templeLoop, hum);
    const avenue = mix.avenue * level * (1 - LOCAL_BED_DUCK * local);

    const residential =
      (0.25 + 0.55 * (1 - mix.avenue)) * (1 - 0.45 * mix.green) * level;

    // Birds thin out beside the avenue: its traffic masks them and the park
    // recording is countryside, so it must not play over the kerb.
    const kerb = clamp01((mix.avenue - 0.1) / 0.9);
    const park = mix.green * 0.95 * (1 - AVENUE_PARK_DAMP * kerb) * level;
    engine.setLoop("ambient_avenue", { volume: avenue });
    engine.setLoop("ambient_residential", { volume: residential });
    engine.setLoop("ambient_park", { volume: park });

    engine.setLoopById(
      "ambient_temple",
      {
        position: temple ? { x: temple.x, y: 5, z: temple.z } : undefined,
        volume: mapMode ? 0 : templeLoop,
      },
      "temple"
    );
    engine.setLoop(
      "ambient_metro",
      {
        position: station ? { x: station.x, y: 8, z: station.z } : undefined,
        volume: mapMode ? 0 : hum,
      },
      "metro-hum"
    );

    if (mapMode) {
      engine.setLoopById("wind_leaves", { volume: 0 });
    } else {
      const rustle =
        (0.12 + 0.88 * mix.trees) * (0.2 + 0.8 * this.store.wind.strength);

      engine.setLoopById("wind_leaves", {
        volume: clamp01(rustle * 0.85 + this.store.wind.gust * 0.3),
      });
    }
  }

  // -- scheduled one-shots -------------------------------------------------

  private schedule(kind: EventKind, scale = 1): void {
    const [min, max] = EVENT_RANGE[kind];
    this.timers[kind] = randomBetween(min, max) * scale;
  }

  private tickEvents(dt: number, frame: ListenerFrame): void {
    const { mix } = this;

    if (!mix) {
      return;
    }

    for (const kind of EVENT_KINDS) {
      this.timers[kind] -= dt;

      if (this.timers[kind] <= 0) {
        this.fire(kind, mix, frame);
      }
    }
  }

  private fire(kind: EventKind, mix: ZoneMix, frame: ListenerFrame): void {
    switch (kind) {
      case "bird": {
        this.fireBird(mix, frame);
        break;
      }

      case "bell": {
        this.fireBell(mix, frame);
        break;
      }

      case "vendor": {
        this.fireVendor(mix, frame);
        break;
      }

      case "cooker": {
        this.fireCooker(mix, frame);
        break;
      }

      case "metro": {
        this.fireMetro(mix, frame);
        break;
      }

      case "honk": {
        this.fireMapHonk(frame);
        break;
      }

      default: {
        break;
      }
    }
  }

  private fireBird(mix: ZoneMix, frame: ListenerFrame): void {
    const scale = 2 - 1.5 * mix.green;
    this.schedule("bird", Math.max(0.5, scale) * (frame.mapMode ? 2.5 : 1));
    const roll = Math.random();
    let id = "bird_crow";

    if (mix.green > 0.3 && roll < 0.35) {
      id = "bird_koel";
    } else if (mix.green > 0.3 && roll < 0.6) {
      id = "bird_myna";
    }

    this.engine.playSound(id, {
      position: around(frame, 10, 32, randomBetween(6, 14)),
      volume:
        (0.45 + 0.55 * mix.green) * (frame.mapMode ? MAP_EVENT_VOLUME : 1),
    });
  }

  private fireBell(mix: ZoneMix, frame: ListenerFrame): void {
    this.schedule("bell");
    const { temple } = mix;

    if (!temple || mix.templeDistance > TEMPLE_HEARING) {
      return;
    }

    this.engine.playSound("temple_bell", {
      position: { x: temple.x, y: 8, z: temple.z },
      volume:
        (0.7 + 0.3 * clamp01(1 - mix.templeDistance / TEMPLE_HEARING)) *
        (frame.mapMode ? MAP_EVENT_VOLUME : 1),
    });
  }

  /** A scrap-paper vendor walking a side street: only heard away from the avenue. */
  private fireVendor(mix: ZoneMix, frame: ListenerFrame): void {
    const { timers } = this;
    timers.vendor = randomBetween(VENDOR_PASS_MIN, VENDOR_PASS_MAX) * 2;

    if (frame.mapMode || mix.avenue > VENDOR_MAX_AVENUE) {
      return;
    }

    this.engine.playMoving(
      "vendor_call",
      around(frame, 30, 48, 1.7),
      around(frame, 30, 48, 1.7),
      VENDOR_PASS_SECONDS,
      0.8
    );
  }

  private fireCooker(mix: ZoneMix, frame: ListenerFrame): void {
    this.schedule("cooker");

    if (frame.mapMode || mix.avenue > 0.45) {
      return;
    }

    this.engine.playSound("cooker_whistle", {
      position: around(frame, 18, 38, 5),
      volume: 0.7,
    });
  }

  private fireMetro(mix: ZoneMix, frame: ListenerFrame): void {
    this.schedule("metro");
    const line = viaductLine(this.geo.stations);

    if (!line || mix.metroDistance > METRO_HEARING) {
      return;
    }

    const half = 340;
    const sign = Math.random() < 0.5 ? 1 : -1;
    this.engine.playMoving(
      "metro_pass",
      {
        x: line.mid.x - line.dir.x * half * sign,
        y: 9,
        z: line.mid.z - line.dir.z * half * sign,
      },
      {
        x: line.mid.x + line.dir.x * half * sign,
        y: 9,
        z: line.mid.z + line.dir.z * half * sign,
      },
      METRO_PASS_SECONDS,
      frame.mapMode ? MAP_EVENT_VOLUME : 1
    );
  }

  /** Map mode has no vehicles, so the avenue honks now and then from above. */
  private fireMapHonk(frame: ListenerFrame): void {
    this.schedule("honk");

    if (!frame.mapMode) {
      return;
    }

    const near = this.geo.avenue.filter(
      ([x, z]) =>
        Math.hypot(x - frame.focus.x, z - frame.focus.z) < MAP_HONK_REACH
    );

    if (near.length === 0) {
      return;
    }

    const [x, z] = near[Math.floor(Math.random() * near.length)];
    const kinds = ["honk_car", "honk_auto", "honk_bike", "honk_bus"] as const;
    this.engine.playSound(kinds[Math.floor(Math.random() * kinds.length)], {
      position: { x, y: 1.2, z },
      volume: MAP_EVENT_VOLUME * 0.7,
    });
  }

  // -- player-driven -------------------------------------------------------

  private tickFootsteps(dt: number): void {
    const { player } = this.store;
    const { engine } = this;

    const walking =
      player.grounded &&
      player.speed > MIN_STEP_SPEED &&
      (player.animation === "walk" || player.animation === "run");

    if (walking) {
      const speed = Math.min(player.speed, MAX_STEP_SPEED);
      const stride = speed > RUN_SPEED ? RUN_STRIDE : WALK_STRIDE;
      this.stepDistance = Math.min(
        this.stepDistance + speed * dt,
        stride * 1.5
      );
      this.sinceStep += dt;

      if (this.stepDistance >= stride && this.sinceStep >= MIN_STEP_GAP) {
        this.stepDistance -= stride;
        this.sinceStep = 0;

        const inPark =
          (this.mix?.green ?? 0) > PARK_GRASS &&
          (this.mix?.avenue ?? 1) < PARK_GRASS_AVENUE_MAX;

        const surface =
          inPark && player.surface !== "gravel" ? "grass" : player.surface;

        engine.playOneShot(`footstep_${surface}`, {
          volume: 0.7 + 0.3 * clamp01(player.speed / FULL_SPEED),
        });
      }
    } else {
      // First step lands almost immediately after starting to move.
      this.stepDistance = WALK_STRIDE * 0.7;
    }

    if (player.grounded && !this.wasGrounded && this.lastVy < -LANDING_SPEED) {
      engine.playSound("land_thump", {
        volume: clamp01(0.45 + Math.abs(this.lastVy) / 12),
      });
    }

    this.wasGrounded = player.grounded;
    this.lastVy = player.vy;
  }

  private tickWind(dt: number): void {
    const { gust } = this.store.wind;
    this.gustCooldown -= dt;

    if (gust > GUST_ON && this.lastGust <= GUST_ON && this.gustCooldown <= 0) {
      this.gustCooldown = GUST_COOLDOWN;
      this.engine.playOneShot("wind_gust", { volume: 0.5 + 0.5 * gust });
    }

    this.lastGust = gust;
  }
}
