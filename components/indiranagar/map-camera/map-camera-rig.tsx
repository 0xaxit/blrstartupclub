"use client";

import { CameraControls } from "@react-three/drei";
import type { CameraControlsImpl } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef, useState } from "react";
import { MathUtils, PerspectiveCamera, Vector3 } from "three";
import type { Camera } from "three";

import { DEV_HOOKS } from "../dev-hooks";
import type { Hotspot, Landmark, ManifestBounds } from "../manifest";
import { setHover } from "../map-ui/map-store";
import { CAMERA_FOV } from "../scene-view";
import { BASE_AZIMUTH, MapCameraController } from "./map-camera-controller";
import type { FlightGoal, TapEvent } from "./map-camera-controller";
import { pickAt } from "./map-pick";
import type { Pickable } from "./map-pick";
import {
  createPose,
  MIN_DISTANCE,
  polarForDistance,
  poseFor,
} from "./map-view-math";
import type { MapView } from "./map-view-math";

// Clash-of-Clans style Map camera. A fixed-pitch, fixed-azimuth perspective
// lens: drag anywhere pans with the grabbed point under the finger, release
// keeps momentum, the edges rubber-band so the city's border never shows,
// wheel / pinch zooms toward the cursor, Q/E snap-rotate by 90 degrees, and
// tapping an office or hotspot flies to it.
//
// drei's CameraControls stays mounted as a passive state holder (all its own
// input disabled): the sun, fog, sky and post effects read `distance`,
// `getTarget`, `azimuthAngle` and `polarAngle` from the default controls, so
// the controller writes its pose there every frame instead of to the camera.

/** Run before drei's CameraControls update (priority -1). */
const RIG_PRIORITY = -2;

/** Frame a building so its mid-height sits at the screen centre. */
const FRAME_TARGET_HEIGHT = 0.45;
const FRAME_DISTANCE_PER_METRE = 5;
const FRAME_DISTANCE_MIN = 200;
const FRAME_DISTANCE_MAX = 420;

/** Sit the building a little above centre, clear of the info card below. */
const FRAME_SCREEN_Y = 0.14;
const DEG_TO_RAD = Math.PI / 180;

/** Portrait screens back off to fit the building's width. */
const portraitFactor = (aspect: number) => Math.max(1, 1.2 / aspect);

/** Below this the camera is the Explore third-person camera, not a map pose. */
const EXPLORE_CAMERA_MAX_Y = 80;

/** Ground point ahead of a level camera when its forward ray misses y = 0. */
const EXPLORE_LOOK_AHEAD = 40;

/** Map zoom to settle at when returning from Explore. */
const EXPLORE_RETURN_DISTANCE = 260;

interface Candidate extends Pickable {
  kind: "landmark" | "hotspot";
}

export interface MapCameraRigProps {
  bounds: ManifestBounds;
  /** Selected office; changing it flies there, clearing it flies home. */
  focus: Landmark | null;
  landmarks: readonly Landmark[];
  hotspots: readonly Hotspot[];
  onSelect: (id: string) => void;
}

declare global {
  interface Window {
    /** Dev-only handle for the Playwright camera checks. */
    __mapCamera?: {
      view: () => MapView & {
        maxDistance: number;
        minDistance: number;
        polar: number;
      };
      flyTo: (goal: FlightGoal) => void;
      jumpTo: (goal: FlightGoal) => void;
      flying: () => boolean;
      setTimeScale: (scale: number) => void;
    };
  }
}

const frameGoal = (
  place: Pickable,
  controller: MapCameraController,
  azimuth = controller.view.azimuth
): FlightGoal => {
  const { aspect, fov } = controller.lens;

  const distance = Math.min(
    MathUtils.clamp(
      place.height * FRAME_DISTANCE_PER_METRE,
      FRAME_DISTANCE_MIN,
      FRAME_DISTANCE_MAX
    ) * portraitFactor(aspect),
    controller.maxDistance
  );

  const polar = polarForDistance(distance, controller.maxDistance);
  // Slide the ground target along the view ray so the building's body, not
  // its foot, lands on screen; then back toward the camera so it sits a
  // touch above the centre.
  const along = place.height * FRAME_TARGET_HEIGHT * Math.tan(polar);

  const raise =
    (FRAME_SCREEN_Y * distance * Math.tan((fov * DEG_TO_RAD) / 2)) /
    Math.cos(polar);

  const shift = along - raise;

  return {
    azimuth,
    distance,
    x: place.x - Math.sin(azimuth) * shift,
    z: place.z - Math.cos(azimuth) * shift,
  };
};

const forward = new Vector3();

/** Map pose for whatever the camera is doing now (the Explore chase cam). */
const viewFromCamera = (camera: Camera): MapView => {
  camera.getWorldDirection(forward);
  const { x, y, z } = camera.position;
  let groundX: number;
  let groundZ: number;

  if (forward.y < -0.05) {
    const t = -y / forward.y;
    groundX = x + forward.x * t;
    groundZ = z + forward.z * t;
  } else {
    const length = Math.hypot(forward.x, forward.z) || 1;
    groundX = x + (forward.x / length) * EXPLORE_LOOK_AHEAD;
    groundZ = z + (forward.z / length) * EXPLORE_LOOK_AHEAD;
  }

  const distance = Math.max(
    1,
    Math.hypot(x - groundX, Math.max(y, 0.5), z - groundZ)
  );

  return {
    azimuth: Math.atan2(x - groundX, z - groundZ),
    distance,
    // Absolute polar for now; the rig turns it into an offset.
    polarOffset: Math.acos(MathUtils.clamp(Math.max(y, 0.5) / distance, -1, 1)),
    x: groundX,
    z: groundZ,
  };
};

const initialise = (
  controller: MapCameraController,
  camera: Camera,
  focus: Landmark | null
) => {
  if (camera.position.y < EXPLORE_CAMERA_MAX_Y) {
    // Back from Explore: rise out of the chase camera and settle over the
    // player's spot at a map zoom.
    const start = viewFromCamera(camera);
    controller.startFrom({ ...start, polarOffset: 0 });
    controller.update(0);
    controller.startFrom({
      ...start,
      polarOffset: start.polarOffset - controller.polar,
    });
    controller.flyTo(
      {
        // Always settle on the canonical map heading: the hero wordmarks face it.
        azimuth: BASE_AZIMUTH,
        distance: EXPLORE_RETURN_DISTANCE,
        x: start.x,
        z: start.z,
      },
      true
    );

    return;
  }

  if (focus) {
    controller.jumpTo(frameGoal(focus, controller, BASE_AZIMUTH));

    return;
  }

  controller.jumpTo(controller.homeGoal());
};

export const MapCameraRig = ({
  bounds,
  focus,
  landmarks,
  hotspots,
  onSelect,
}: MapCameraRigProps) => {
  const controlsRef = useRef<CameraControlsImpl>(null);
  const gl = useThree(({ gl: renderer }) => renderer);
  const camera = useThree(({ camera: active }) => active);
  const size = useThree(({ size: viewport }) => viewport);
  const candidates = useRef<Candidate[]>([]);
  const selected = useRef<string | null>(null);
  const hovered = useRef<string | null>(null);
  const select = useRef(onSelect);
  // null until the first focus has been seen (that one is a cut, not a flight).
  const lastFocus = useRef<{ id: string | null } | null>(null);
  const focusRef = useRef(focus);

  const [controller] = useState(
    () =>
      new MapCameraController(bounds, {
        onDragChange: () => null,
        onHover: () => null,
        onTap: () => false,
      })
  );

  const [scratchPose] = useState(createPose);

  controller.bounds = bounds;

  useEffect(() => {
    candidates.current = [
      ...landmarks.map(({ id, x, z, height }): Candidate => ({
        height,
        id,
        kind: "landmark",
        x,
        z,
      })),
      ...hotspots.map(({ id, x, z, height }): Candidate => ({
        height,
        id,
        kind: "hotspot",
        x,
        z,
      })),
    ];
  }, [landmarks, hotspots]);

  useEffect(() => {
    select.current = onSelect;
  }, [onSelect]);

  // Taps pick an office or hotspot in screen space.
  useEffect(() => {
    const onTap = ({ x, y }: TapEvent): boolean => {
      const hit = pickAt(
        candidates.current,
        camera,
        x,
        y,
        size.width,
        size.height
      );

      if (!hit) {
        return false;
      }

      if (hit.id !== selected.current) {
        // Selecting opens the card; the focus effect below does the flight.
        select.current(hit.id);

        return true;
      }

      // Already selected (the user panned away): fly back to it.
      controller.flyTo(frameGoal(hit, controller));

      return true;
    };

    // Hover highlights the building's pin and ring (shared map-ui store);
    // only clear what this canvas set, so list / pin hover is left alone.
    const onHover = (point: TapEvent | null) => {
      const hit = point
        ? pickAt(
            candidates.current,
            camera,
            point.x,
            point.y,
            size.width,
            size.height
          )
        : null;

      const id = hit?.id ?? null;

      if (id === hovered.current) {
        return;
      }

      hovered.current = id;
      setHover(id);
      gl.domElement.style.cursor = id ? "pointer" : "";
    };

    const onDragChange = (dragging: boolean) => {
      gl.domElement.style.cursor = dragging ? "grabbing" : "";
    };

    controller.setCallbacks({ onDragChange, onHover, onTap });
  }, [camera, controller, gl, size]);

  useEffect(() => {
    const canvas = gl.domElement;
    // camera-controls clears touch-action when disabled; panning needs none.
    canvas.style.touchAction = "none";
    const detach = controller.attach(canvas, canvas.parentElement ?? canvas);

    return () => {
      detach();

      if (hovered.current) {
        hovered.current = null;
        setHover(null);
      }

      canvas.style.cursor = "";
    };
  }, [controller, gl]);

  useEffect(() => {
    focusRef.current = focus;
  });

  // Landmark list, pins and taps all end up here through the focus id (the
  // scene rebuilds a hotspot's focus object every render, so key on the id).
  const focusId = focus?.id ?? null;
  useEffect(() => {
    const previous = lastFocus.current;
    lastFocus.current = { id: focusId };
    selected.current = focusId;
    const target = focusRef.current;

    if (previous === null || !controller.initialised) {
      // First mount: the frame loop decides between a cut and the Explore exit.
      return;
    }

    if (target) {
      controller.flyTo(frameGoal(target, controller));
    } else if (previous.id) {
      controller.flyTo(controller.homeGoal());
    }
  }, [controller, focusId]);

  useEffect(() => {
    if (!DEV_HOOKS) {
      return;
    }

    window.__mapCamera = {
      flyTo: (goal) => controller.flyTo(goal),
      flying: () => controller.flying,
      jumpTo: (goal) => controller.jumpTo(goal),
      setTimeScale: (scale) => {
        controller.timeScale = scale;
      },
      view: () => ({
        ...controller.view,
        maxDistance: controller.maxDistance,
        minDistance: MIN_DISTANCE,
        polar: controller.polar,
      }),
    };

    return () => {
      window.__mapCamera = undefined;
    };
  }, [controller]);

  useFrame((_, delta) => {
    const controls = controlsRef.current;

    if (!controls) {
      return;
    }

    const fov = camera instanceof PerspectiveCamera ? camera.fov : CAMERA_FOV;
    controller.setLens(fov, size.width / Math.max(size.height, 1));

    if (!controller.initialised) {
      initialise(controller, camera, focusRef.current);
    }

    const view = controller.update(delta);
    const pose = poseFor(view, controller.polar, controller.lens, scratchPose);
    controls.setLookAt(pose.px, pose.py, pose.pz, view.x, 0, view.z, false);
  }, RIG_PRIORITY);

  return <CameraControls enabled={false} makeDefault ref={controlsRef} />;
};
