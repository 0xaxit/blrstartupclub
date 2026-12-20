import { MathUtils } from "three";

import type { ManifestBounds } from "../manifest";
import {
  angleDelta,
  clampAxis,
  createPose,
  createRange,
  groundAtNdc,
  hardRange,
  maxDistanceFor,
  MIN_DISTANCE,
  poseFor,
  polarForDistance,
  rubberAxis,
  rubberBand,
  softAxis,
} from "./map-view-math";
import type { GroundPoint, LensConfig, MapView } from "./map-view-math";

// Input + motion model for the Clash-of-Clans map camera. Plain TypeScript
// (no React) so the R3F rig stays thin: pointer, wheel and key handlers feed
// it, and `update(dt)` integrates drag, momentum, rubber-band springs, damped
// zoom-to-cursor, snap rotation and eased flights into one MapView per frame.

// --- Tuning -----------------------------------------------------------------

/**
 * Fixed azimuth: the camera sits south-south-west of its target looking
 * north-north-east, so 100 Feet Road (which runs ~10 deg west of north) crosses
 * the screen on a ~45 deg diagonal like the boulevards in the aerial art. The
 * hero signage is authored for a south-facing camera and turns edge-on past
 * ~30 deg, so this is as far round as the logos allow.
 */
export const BASE_AZIMUTH = -Math.PI / 6;
const QUARTER_TURN = Math.PI / 2;

/** Opening / overview zoom as a fraction of the widest allowed. */
const HOME_ZOOM = 0.92;

/** Release momentum half-life feel: velocity decays with this time constant. */
const MOMENTUM_TAU = 0.26;

/** Spring back from the rubber band to the soft edge. */
const SPRING_TAU = 0.11;

/** Velocity pushing further into the band dies this fast. */
const OUTWARD_BRAKE_TAU = 0.04;

/** Ignore a release whose last movement is older than this (finger stopped). */
const RELEASE_STALE_MS = 70;

/** Velocity is measured over this trailing window of the drag. */
const VELOCITY_WINDOW_MS = 90;
const VELOCITY_SAMPLES = 8;

/** Cap fling speed, in orbit distances per second. */
const MAX_FLING_PER_DISTANCE = 4;
const MIN_FLING_SPEED = 0.5;

/** A coasting map stops below this speed, in orbit distances per second. */
const STOP_SPEED_PER_DISTANCE = 0.012;

const ZOOM_TAU = 0.09;
const WHEEL_ZOOM_PER_PIXEL = 0.0018;

/** ctrl+wheel is a trackpad pinch on macOS: small deltas, so more gain. */
const PINCH_ZOOM_PER_PIXEL = 0.012;
const LINE_PIXELS = 16;
const PAGE_PIXELS = 100;
const KEY_ZOOM_STEP = 1.3;
const DOUBLE_TAP_ZOOM = 2.2;

const ROTATE_TAU = 0.16;

/** Snap the last sliver of a rotation (radians, ~0.1 deg). */
const ROTATE_SNAP = 0.002;
const POLAR_OFFSET_TAU = 0.3;

/** Keyboard pan speed, in orbit distances per second. */
const KEY_PAN_PER_DISTANCE = 0.5;
const KEY_PAN_TAU = 0.08;

const TAP_SLOP_MOUSE = 5;
const TAP_SLOP_TOUCH = 10;
const TAP_MAX_MS = 450;
const DOUBLE_TAP_MS = 320;
const DOUBLE_TAP_SLOP = 30;

const FLIGHT_MIN_S = 0.7;
const FLIGHT_MAX_S = 1.6;
const FLIGHT_BASE_S = 0.6;
const FLIGHT_PER_OCTAVE_S = 0.32;
const FLIGHT_PER_ZOOM_S = 0.12;
const FLIGHT_HOP_MAX = 0.55;

/** Within this many orbit distances a flight needs no hop. */
const FLIGHT_HOP_FREE = 0.6;

const MAX_STEP = 0.05;
const EPSILON = 1e-4;

// --- Helpers ----------------------------------------------------------------

const easeInOutCubic = (t: number) =>
  t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

const decay = (dt: number, tau: number) => Math.exp(-dt / tau);

const copyView = (from: MapView, to: MapView): MapView => {
  to.x = from.x;
  to.z = from.z;
  to.distance = from.distance;
  to.azimuth = from.azimuth;
  to.polarOffset = from.polarOffset;

  return to;
};

const createView = (): MapView => ({
  azimuth: BASE_AZIMUTH,
  distance: MIN_DISTANCE,
  polarOffset: 0,
  x: 0,
  z: 0,
});

const isEditable = (target: EventTarget | null): boolean => {
  if (!(target instanceof HTMLElement)) {
    return false;
  }

  return (
    target.isContentEditable ||
    target instanceof HTMLInputElement ||
    target instanceof HTMLTextAreaElement ||
    target instanceof HTMLSelectElement ||
    target.closest("dialog, [role='dialog']") !== null
  );
};

const preventDefault = (event: Event) => {
  event.preventDefault();
};

/** Screen [right, forward] direction per key. */
const PAN_KEYS = new Map<string, readonly [number, number]>([
  ["ArrowDown", [0, -1]],
  ["ArrowLeft", [-1, 0]],
  ["ArrowRight", [1, 0]],
  ["ArrowUp", [0, 1]],
  ["KeyA", [-1, 0]],
  ["KeyD", [1, 0]],
  ["KeyS", [0, -1]],
  ["KeyW", [0, 1]],
]);

const ZOOM_IN_KEYS = new Set(["Equal", "NumpadAdd"]);
const ZOOM_OUT_KEYS = new Set(["Minus", "NumpadSubtract"]);

interface Flight {
  from: MapView;
  to: MapView;
  elapsed: number;
  duration: number;
  hop: number;
  /** Fade the edge clamp in over the flight (the start pose is off-map). */
  easeClamp: boolean;
}

interface PointerState {
  x: number;
  y: number;
  type: string;
}

interface Sample {
  t: number;
  x: number;
  z: number;
}

export interface FlightGoal {
  x: number;
  z: number;
  distance: number;
  azimuth?: number;
}

export interface TapEvent {
  /** Canvas-relative pixels. */
  x: number;
  y: number;
}

export interface MapCameraCallbacks {
  /** A tap that was not a drag; return true if it hit something. */
  onTap: (tap: TapEvent) => boolean;
  /** Mouse hovering (null when it leaves the map or a drag starts). */
  onHover: (point: TapEvent | null) => void;
  /** A drag (pan or pinch) started or ended, for the cursor. */
  onDragChange: (dragging: boolean) => void;
}

// --- Controller -------------------------------------------------------------

export class MapCameraController {
  readonly view: MapView = createView();
  readonly lens: LensConfig = { aspect: 1.6, fov: 22 };
  readonly range = createRange();
  bounds: ManifestBounds;
  maxDistance = MIN_DISTANCE;
  /** Current pitch (polar angle from vertical) after the last update. */
  polar = 0;
  initialised = false;

  private callbacks: MapCameraCallbacks;
  private zoomGoal = MIN_DISTANCE;
  private azimuthGoal = BASE_AZIMUTH;
  private zoomAnchor: { nx: number; ny: number } | null = null;
  private vx = 0;
  private vz = 0;
  private keyVx = 0;
  private keyVz = 0;
  private flight: Flight | null = null;
  private readonly pointers = new Map<number, PointerState>();
  private dragging = false;
  private rawX = 0;
  private rawZ = 0;
  private downX = 0;
  private downY = 0;
  private downTime = 0;
  private moved = false;
  private pinchSpread = 0;
  private samples: Sample[] = [];
  private lastTapTime = 0;
  private lastTapX = 0;
  private lastTapY = 0;
  private lastTapHit = false;
  private readonly keys = new Set<string>();
  private element: HTMLElement | null = null;
  private maxKey = "";
  private readonly pose = createPose();
  private readonly pointA: GroundPoint = { x: 0, z: 0 };
  private readonly pointB: GroundPoint = { x: 0, z: 0 };
  private readonly scratch: MapView = createView();

  constructor(bounds: ManifestBounds, callbacks: MapCameraCallbacks) {
    this.bounds = bounds;
    this.callbacks = callbacks;
  }

  setCallbacks(callbacks: MapCameraCallbacks) {
    this.callbacks = callbacks;
  }

  // --- Framing ----------------------------------------------------------------

  /** Refresh the zoom limit for the current lens and azimuth. */
  private refreshLimits() {
    const key = `${this.lens.fov}|${this.lens.aspect.toFixed(4)}|${this.view.azimuth.toFixed(4)}`;

    if (key === this.maxKey) {
      return;
    }

    this.maxKey = key;
    this.maxDistance = Math.max(
      MIN_DISTANCE,
      maxDistanceFor(this.bounds, this.view.azimuth, this.lens)
    );
  }

  setLens(fov: number, aspect: number) {
    this.lens.fov = fov;
    this.lens.aspect = aspect;
    this.refreshLimits();
  }

  /** Clamp a goal to the zoom limits and the soft (rubber-free) edge range. */
  settle(goal: FlightGoal): MapView {
    const view = this.scratch;
    view.azimuth = goal.azimuth ?? this.azimuthGoal;

    const maxDistance = Math.max(
      MIN_DISTANCE,
      maxDistanceFor(this.bounds, view.azimuth, this.lens)
    );

    view.distance = MathUtils.clamp(goal.distance, MIN_DISTANCE, maxDistance);
    view.polarOffset = 0;
    const polar = polarForDistance(view.distance, maxDistance);
    const range = createRange();
    view.x = goal.x;
    view.z = goal.z;

    if (
      hardRange(
        this.bounds,
        view.distance,
        polar,
        view.azimuth,
        this.lens,
        range
      )
    ) {
      const band = rubberBand(view.distance);
      view.x = softAxis(goal.x, range.x, band);
      view.z = softAxis(goal.z, range.z, band);
    }

    return { ...view };
  }

  homeGoal(): FlightGoal {
    const { minX, maxX, minZ, maxZ } = this.bounds;

    return {
      azimuth: BASE_AZIMUTH,
      distance:
        maxDistanceFor(this.bounds, BASE_AZIMUTH, this.lens) * HOME_ZOOM,
      x: (minX + maxX) / 2,
      z: (minZ + maxZ) / 2,
    };
  }

  /** Jump without animation (first frame). */
  jumpTo(goal: FlightGoal) {
    const settled = this.settle(goal);
    copyView(settled, this.view);
    this.zoomGoal = settled.distance;
    this.azimuthGoal = settled.azimuth;
    this.flight = null;
    this.stopMotion();
    this.initialised = true;
  }

  /** Start from an arbitrary pose (coming back from Explore). */
  startFrom(view: MapView) {
    copyView(view, this.view);
    this.zoomGoal = view.distance;
    this.azimuthGoal = view.azimuth;
    this.initialised = true;
  }

  flyTo(goal: FlightGoal, easeClamp = false) {
    const to = this.settle(goal);
    const from = copyView(this.view, createView());
    to.azimuth = from.azimuth + angleDelta(from.azimuth, to.azimuth);
    const travel = Math.hypot(to.x - from.x, to.z - from.z);
    const scale = Math.max(from.distance, to.distance);
    const octaves = Math.log2(1 + travel / scale);
    const zoomOctaves = Math.abs(Math.log2(to.distance / from.distance));
    this.flight = {
      duration: MathUtils.clamp(
        FLIGHT_BASE_S +
          FLIGHT_PER_OCTAVE_S * octaves +
          FLIGHT_PER_ZOOM_S * zoomOctaves,
        FLIGHT_MIN_S,
        FLIGHT_MAX_S
      ),
      easeClamp,
      elapsed: 0,
      from,
      hop: MathUtils.clamp(
        (travel / scale - FLIGHT_HOP_FREE) * 0.25,
        0,
        FLIGHT_HOP_MAX
      ),
      to,
    };
    this.azimuthGoal = to.azimuth;
    this.zoomGoal = to.distance;
    this.zoomAnchor = null;
    this.stopMotion();
  }

  get flying(): boolean {
    return this.flight !== null;
  }

  private stopMotion() {
    this.vx = 0;
    this.vz = 0;
  }

  /** The user grabbed the map mid-flight: continue from the current pose. */
  private takeOver() {
    if (!this.flight) {
      return;
    }

    this.cancelFlight();
    this.rawX = this.view.x;
    this.rawZ = this.view.z;
  }

  private cancelFlight() {
    if (!this.flight) {
      return;
    }

    this.flight = null;
    this.zoomGoal = this.view.distance;
    this.azimuthGoal = this.view.azimuth;
  }

  // --- Geometry -------------------------------------------------------------

  private poseNow() {
    return poseFor(
      this.view,
      polarForDistance(this.view.distance, this.maxDistance) +
        this.view.polarOffset,
      this.lens,
      this.pose
    );
  }

  private ndc(clientX: number, clientY: number): [number, number] {
    const rect = this.element?.getBoundingClientRect();

    if (!rect || rect.width === 0 || rect.height === 0) {
      return [0, 0];
    }

    return [
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1,
    ];
  }

  /** Ground displacement that keeps the point under `from` under `to`. */
  private groundShift(
    fromX: number,
    fromY: number,
    toX: number,
    toY: number
  ): [number, number] | null {
    const pose = this.poseNow();
    const [ax, ay] = this.ndc(fromX, fromY);
    const [bx, by] = this.ndc(toX, toY);

    if (!(
      groundAtNdc(pose, ax, ay, this.pointA) &&
      groundAtNdc(pose, bx, by, this.pointB)
    )) {
      return null;
    }

    return [this.pointA.x - this.pointB.x, this.pointA.z - this.pointB.z];
  }

  /** Change the distance while the ground under (nx, ny) stays put. */
  private zoomAround(distance: number, nx: number, ny: number) {
    const before = groundAtNdc(this.poseNow(), nx, ny, this.pointA);
    this.view.distance = distance;
    const after = groundAtNdc(this.poseNow(), nx, ny, this.pointB);

    if (before && after) {
      this.view.x += this.pointA.x - this.pointB.x;
      this.view.z += this.pointA.z - this.pointB.z;
      this.rawX += this.pointA.x - this.pointB.x;
      this.rawZ += this.pointA.z - this.pointB.z;
    }
  }

  private clampZoom(distance: number) {
    return MathUtils.clamp(distance, MIN_DISTANCE, this.maxDistance);
  }

  // --- Input ----------------------------------------------------------------

  attach(element: HTMLElement, wheelTarget: HTMLElement): () => void {
    this.element = element;
    const abort = new AbortController();
    const { signal } = abort;
    const active = { passive: false, signal };
    element.addEventListener("pointerdown", this.onPointerDown, { signal });
    element.addEventListener("pointermove", this.onPointerMove, { signal });
    element.addEventListener("pointerup", this.onPointerUp, { signal });
    element.addEventListener("pointercancel", this.onPointerUp, { signal });
    element.addEventListener("pointerleave", this.onPointerLeave, { signal });
    // Right-drag no longer orbits; keep the browser menu off the map too.
    element.addEventListener("contextmenu", preventDefault, { signal });
    wheelTarget.addEventListener("wheel", this.onWheel, active);
    // Safari's trackpad pinch arrives as gesture events next to ctrl+wheel.
    wheelTarget.addEventListener("gesturestart", preventDefault, active);
    wheelTarget.addEventListener("gesturechange", preventDefault, active);
    window.addEventListener("keydown", this.onKeyDown, { signal });
    window.addEventListener("keyup", this.onKeyUp, { signal });
    window.addEventListener("blur", this.onBlur, { signal });

    return () => {
      abort.abort();
      this.pointers.clear();
      this.keys.clear();
      this.dragging = false;
      this.element = null;
    };
  }

  private readonly onBlur = () => {
    this.keys.clear();
  };

  private readonly onPointerDown = (event: PointerEvent) => {
    if (event.pointerType === "mouse" && event.button !== 0) {
      return;
    }

    this.element?.setPointerCapture(event.pointerId);
    this.pointers.set(event.pointerId, {
      type: event.pointerType,
      x: event.clientX,
      y: event.clientY,
    });
    // Touching stops a fling; a flight only yields once the finger moves, so
    // a double-click on a building does not cancel its own fly-to.
    this.stopMotion();

    if (this.pointers.size === 1) {
      this.dragging = true;
      this.moved = false;
      this.downX = event.clientX;
      this.downY = event.clientY;
      this.downTime = performance.now();
      this.rawX = this.view.x;
      this.rawZ = this.view.z;
      this.samples = [];
    } else if (this.pointers.size === 2) {
      this.takeOver();
      this.callbacks.onDragChange(true);
      this.moved = true;
      this.pinchSpread = this.spread();
      this.samples = [];
    }
  };

  private spread(): number {
    const [a, b] = [...this.pointers.values()];

    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  }

  private centre(): [number, number] {
    let x = 0;
    let y = 0;

    for (const pointer of this.pointers.values()) {
      x += pointer.x;
      y += pointer.y;
    }

    const count = Math.max(this.pointers.size, 1);

    return [x / count, y / count];
  }

  private readonly onPointerLeave = (event: PointerEvent) => {
    if (!this.pointers.has(event.pointerId)) {
      this.callbacks.onHover(null);
    }
  };

  private canvasPoint(clientX: number, clientY: number): TapEvent {
    const rect = this.element?.getBoundingClientRect();

    return { x: clientX - (rect?.left ?? 0), y: clientY - (rect?.top ?? 0) };
  }

  private readonly onPointerMove = (event: PointerEvent) => {
    const pointer = this.pointers.get(event.pointerId);

    if (!(pointer && this.dragging)) {
      if (event.pointerType === "mouse" && this.pointers.size === 0) {
        this.callbacks.onHover(this.canvasPoint(event.clientX, event.clientY));
      }

      return;
    }

    const [beforeX, beforeY] = this.centre();
    const beforeSpread = this.spread();
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    const [afterX, afterY] = this.centre();

    if (!this.moved) {
      const slop = pointer.type === "mouse" ? TAP_SLOP_MOUSE : TAP_SLOP_TOUCH;

      if (
        Math.hypot(event.clientX - this.downX, event.clientY - this.downY) <
        slop
      ) {
        return;
      }

      this.moved = true;
      this.takeOver();
      this.callbacks.onHover(null);
      this.callbacks.onDragChange(true);
    }

    const shift = this.groundShift(beforeX, beforeY, afterX, afterY);

    if (shift) {
      this.rawX += shift[0];
      this.rawZ += shift[1];
    }

    if (this.pointers.size >= 2 && beforeSpread > 0) {
      const spread = this.spread();
      const [nx, ny] = this.ndc(afterX, afterY);

      const distance = this.clampZoom(
        this.view.distance * (beforeSpread / Math.max(spread, 1))
      );

      this.zoomAround(distance, nx, ny);
      this.zoomGoal = distance;
    }

    this.applyRubber();
    this.samples.push({ t: event.timeStamp, x: this.rawX, z: this.rawZ });

    if (this.samples.length > VELOCITY_SAMPLES) {
      this.samples.shift();
    }
  };

  private readonly onPointerUp = (event: PointerEvent) => {
    if (!this.pointers.has(event.pointerId)) {
      return;
    }

    const wasSingle = this.pointers.size === 1;
    this.pointers.delete(event.pointerId);

    if (this.element?.hasPointerCapture(event.pointerId)) {
      this.element.releasePointerCapture(event.pointerId);
    }

    if (this.pointers.size === 1) {
      // Pinch to one finger: keep panning from where the finger is now.
      this.rawX = this.view.x;
      this.rawZ = this.view.z;
      this.samples = [];

      return;
    }

    if (this.pointers.size > 0) {
      return;
    }

    this.dragging = false;

    if (this.moved) {
      this.callbacks.onDragChange(false);
    }

    if (!wasSingle) {
      return;
    }

    if (this.moved) {
      this.fling(event.timeStamp);

      return;
    }

    if (
      event.type === "pointerup" &&
      performance.now() - this.downTime < TAP_MAX_MS
    ) {
      this.tap(event.clientX, event.clientY);
    }
  };

  private fling(now: number) {
    const last = this.samples.at(-1);

    if (!last || now - last.t > RELEASE_STALE_MS) {
      return;
    }

    const first =
      this.samples.find(({ t }) => last.t - t <= VELOCITY_WINDOW_MS) ?? last;

    const dt = (last.t - first.t) / 1000;

    if (dt <= 0) {
      return;
    }

    let vx = (last.x - first.x) / dt;
    let vz = (last.z - first.z) / dt;
    const speed = Math.hypot(vx, vz);
    const cap = this.view.distance * MAX_FLING_PER_DISTANCE;

    if (speed > cap) {
      vx *= cap / speed;
      vz *= cap / speed;
    }

    if (speed < MIN_FLING_SPEED) {
      return;
    }

    this.vx = vx;
    this.vz = vz;
  }

  private tap(clientX: number, clientY: number) {
    const now = performance.now();

    const isDouble =
      now - this.lastTapTime < DOUBLE_TAP_MS &&
      Math.hypot(clientX - this.lastTapX, clientY - this.lastTapY) <
        DOUBLE_TAP_SLOP;

    if (isDouble) {
      this.lastTapTime = 0;

      if (!this.lastTapHit) {
        this.zoomInAt(clientX, clientY);
      }

      return;
    }

    this.lastTapTime = now;
    this.lastTapX = clientX;
    this.lastTapY = clientY;
    this.lastTapHit = this.callbacks.onTap(this.canvasPoint(clientX, clientY));
  }

  private zoomInAt(clientX: number, clientY: number) {
    const [nx, ny] = this.ndc(clientX, clientY);

    if (!groundAtNdc(this.poseNow(), nx, ny, this.pointA)) {
      return;
    }

    this.flyTo({
      distance: this.view.distance / DOUBLE_TAP_ZOOM,
      x: this.pointA.x,
      z: this.pointA.z,
    });
  }

  private readonly onWheel = (event: WheelEvent) => {
    event.preventDefault();
    this.cancelFlight();
    let delta = event.deltaY;

    if (event.deltaMode === 1) {
      delta *= LINE_PIXELS;
    } else if (event.deltaMode === 2) {
      delta *= PAGE_PIXELS;
    }

    const gain = event.ctrlKey ? PINCH_ZOOM_PER_PIXEL : WHEEL_ZOOM_PER_PIXEL;
    this.zoomGoal = this.clampZoom(this.zoomGoal * Math.exp(delta * gain));
    const [nx, ny] = this.ndc(event.clientX, event.clientY);
    this.zoomAnchor = { nx, ny };
  };

  private readonly onKeyDown = (event: KeyboardEvent) => {
    if (
      event.defaultPrevented ||
      event.ctrlKey ||
      event.metaKey ||
      event.altKey ||
      isEditable(event.target)
    ) {
      return;
    }

    const { code } = event;

    if (PAN_KEYS.has(code)) {
      this.keys.add(code);
      this.cancelFlight();

      if (code.startsWith("Arrow")) {
        // Arrows would otherwise scroll the page or move list focus.
        event.preventDefault();
      }

      return;
    }

    if (ZOOM_IN_KEYS.has(code) || ZOOM_OUT_KEYS.has(code)) {
      this.cancelFlight();
      const factor = ZOOM_IN_KEYS.has(code) ? 1 / KEY_ZOOM_STEP : KEY_ZOOM_STEP;
      this.zoomGoal = this.clampZoom(this.zoomGoal * factor);
      this.zoomAnchor = { nx: 0, ny: 0 };
      event.preventDefault();

      return;
    }

    if ((code === "KeyQ" || code === "KeyE") && !event.repeat) {
      this.cancelFlight();
      this.azimuthGoal += code === "KeyQ" ? -QUARTER_TURN : QUARTER_TURN;
    }
  };

  private readonly onKeyUp = (event: KeyboardEvent) => {
    this.keys.delete(event.code);
  };

  private applyRubber() {
    const band = rubberBand(this.view.distance);
    this.view.x = rubberAxis(this.rawX, this.range.x, band);
    this.view.z = rubberAxis(this.rawZ, this.range.z, band);
  }

  // --- Integration ------------------------------------------------------------

  /** Slow motion for frame-strip captures (dev hook); 1 in normal use. */
  timeScale = 1;

  update(rawDt: number): MapView {
    const dt = Math.min(Math.max(rawDt, 0), MAX_STEP) * this.timeScale;
    const { view } = this;

    if (this.flight) {
      this.stepFlight(dt);

      return view;
    }

    this.stepRotation(dt);
    this.refreshLimits();
    this.zoomGoal = this.clampZoom(this.zoomGoal);
    this.stepZoom(dt);

    if (Math.abs(view.polarOffset) > EPSILON) {
      view.polarOffset *= decay(dt, POLAR_OFFSET_TAU);
    } else {
      view.polarOffset = 0;
    }

    const inRange = this.updateRange();

    if (this.dragging) {
      if (inRange) {
        this.applyRubber();
      }
    } else {
      this.stepKeys(dt);
      this.stepMomentum(dt, inRange);
    }

    if (inRange) {
      view.x = clampAxis(view.x, this.range.x);
      view.z = clampAxis(view.z, this.range.z);
    }

    return view;
  }

  private updateRange(): boolean {
    const { view } = this;
    this.polar =
      polarForDistance(view.distance, this.maxDistance) + view.polarOffset;

    return hardRange(
      this.bounds,
      view.distance,
      this.polar,
      view.azimuth,
      this.lens,
      this.range
    );
  }

  private stepRotation(dt: number) {
    const delta = angleDelta(this.view.azimuth, this.azimuthGoal);

    if (Math.abs(delta) < ROTATE_SNAP) {
      this.view.azimuth = this.azimuthGoal;

      return;
    }

    this.view.azimuth += delta * (1 - decay(dt, ROTATE_TAU));
  }

  private stepZoom(dt: number) {
    const { view } = this;
    const gap = this.zoomGoal - view.distance;

    if (Math.abs(gap) < view.distance * EPSILON) {
      view.distance = this.zoomGoal;
      this.zoomAnchor = null;

      return;
    }

    const next = this.zoomGoal - gap * decay(dt, ZOOM_TAU);
    const anchor = this.zoomAnchor ?? { nx: 0, ny: 0 };
    this.zoomAround(next, anchor.nx, anchor.ny);
  }

  private stepKeys(dt: number) {
    let right = 0;
    let forward = 0;

    for (const code of this.keys) {
      const direction = PAN_KEYS.get(code);

      if (direction) {
        right += direction[0];
        forward += direction[1];
      }
    }

    const length = Math.hypot(right, forward);

    const speed =
      length > 0 ? (this.view.distance * KEY_PAN_PER_DISTANCE) / length : 0;

    const sa = Math.sin(this.view.azimuth);
    const ca = Math.cos(this.view.azimuth);
    // Screen-right and screen-forward on the ground for this azimuth.
    const goalVx = (right * ca - forward * sa) * speed;
    const goalVz = (-right * sa - forward * ca) * speed;
    const blend = 1 - decay(dt, KEY_PAN_TAU);
    this.keyVx += (goalVx - this.keyVx) * blend;
    this.keyVz += (goalVz - this.keyVz) * blend;
    this.view.x += this.keyVx * dt;
    this.view.z += this.keyVz * dt;
  }

  private stepMomentum(dt: number, inRange: boolean) {
    const { view } = this;
    view.x += this.vx * dt;
    view.z += this.vz * dt;
    const keep = decay(dt, MOMENTUM_TAU);
    this.vx *= keep;
    this.vz *= keep;

    if (!inRange) {
      return;
    }

    const band = rubberBand(view.distance);
    const softX = softAxis(view.x, this.range.x, band);
    const softZ = softAxis(view.z, this.range.z, band);
    const pull = 1 - decay(dt, SPRING_TAU);
    const brake = decay(dt, OUTWARD_BRAKE_TAU);

    if (softX !== view.x) {
      if (Math.sign(view.x - softX) === Math.sign(this.vx)) {
        this.vx *= brake;
      }

      view.x += (softX - view.x) * pull;
    }

    if (softZ !== view.z) {
      if (Math.sign(view.z - softZ) === Math.sign(this.vz)) {
        this.vz *= brake;
      }

      view.z += (softZ - view.z) * pull;
    }

    if (
      Math.hypot(this.vx, this.vz) <
      Math.max(MIN_FLING_SPEED, view.distance * STOP_SPEED_PER_DISTANCE)
    ) {
      this.vx = 0;
      this.vz = 0;
    }
  }

  private stepFlight(dt: number) {
    const { flight } = this;

    if (!flight) {
      return;
    }

    const { from, to } = flight;
    const { view } = this;
    flight.elapsed += dt;
    const t = Math.min(1, flight.elapsed / flight.duration);
    const e = easeInOutCubic(t);
    view.azimuth = MathUtils.lerp(from.azimuth, to.azimuth, e);
    this.refreshLimits();
    view.distance = Math.min(
      Math.exp(
        MathUtils.lerp(Math.log(from.distance), Math.log(to.distance), e)
      ) *
        (1 + flight.hop * Math.sin(Math.PI * t)),
      Math.max(this.maxDistance, to.distance)
    );
    // Tilt up first, then back off: leaving the street-level Explore camera
    // the lens clears the rooftops before it swings out over the map.
    view.polarOffset = MathUtils.lerp(
      from.polarOffset,
      to.polarOffset,
      1 - (1 - t) ** 3
    );
    const x = MathUtils.lerp(from.x, to.x, e);
    const z = MathUtils.lerp(from.z, to.z, e);
    view.x = x;
    view.z = z;

    if (this.updateRange()) {
      const weight = flight.easeClamp ? e : 1;
      view.x = MathUtils.lerp(x, clampAxis(x, this.range.x), weight);
      view.z = MathUtils.lerp(z, clampAxis(z, this.range.z), weight);
    }

    if (t >= 1) {
      copyView(to, view);
      this.flight = null;
      this.zoomGoal = to.distance;
      this.azimuthGoal = to.azimuth;
      this.updateRange();
    }
  }
}
