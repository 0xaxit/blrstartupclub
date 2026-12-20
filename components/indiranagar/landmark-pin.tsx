"use client";

import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Mesh, MeshBasicMaterial } from "three";
import { DoubleSide, MathUtils, Vector3 } from "three";

import { LogoChip } from "./map-ui/logo-chip";
import type { MapItem } from "./map-ui/map-items";
import { setHover, useHoveredId } from "./map-ui/map-store";

const PIN_CLEARANCE = 6;

// Keep pins under the panel (z-30) and dialogs; drei's default is huge.
const PIN_Z_RANGE = [20, 0];

// Camera distance (as a fraction of the plate span) where the pins change
// shape. The Map zooms from 100 m to ~1.5 km (outskirts build, 1280x800):
// the widest ~third of that is dots, logo chips below ~1 km, names from the
// landmark fly-to framing (200-420 m) inward.
const NEAR_PER_SPAN = 0.55;
const MID_PER_SPAN = 1.3;
const SCALE_NEAR = 1;
const SCALE_FAR = 0.72;
const RING_BASE = 11;
const RING_PER_HEIGHT = 0.18;
const RING_MAX = 26;
const RING_Y = 0.4;
const RING_OPACITY = 0.7;
const PULSE_HZ = 3;
const PULSE_DEPTH = 0.18;
const RING_FLICKER = 0.12;
const OFFICE_COLOUR = "#ffcc33";
const HOTSPOT_COLOUR = "#38e1ff";

type Tier = "far" | "mid" | "near";

const tierOf = (distance: number, span: number): Tier => {
  if (distance > span * MID_PER_SPAN) {
    return "far";
  }

  return distance > span * NEAR_PER_SPAN ? "mid" : "near";
};

const colourOf = (item: MapItem) =>
  item.kind === "office" ? OFFICE_COLOUR : HOTSPOT_COLOUR;

interface HighlightProps {
  item: MapItem;
  active: boolean;
}

// Ground ring under the building: the map's "this one" cue for hover / select.
const Highlight = ({ item, active }: HighlightProps) => {
  const mesh = useRef<Mesh>(null);
  const material = useRef<MeshBasicMaterial>(null);

  const radius = Math.min(
    RING_MAX,
    RING_BASE + Math.max(0, item.height) * RING_PER_HEIGHT
  );

  useFrame(({ clock }) => {
    const target = mesh.current;

    if (!target) {
      return;
    }

    target.visible = active;

    if (active) {
      const pulse =
        1 + Math.sin(clock.elapsedTime * PULSE_HZ) * PULSE_DEPTH * 0.25;

      target.scale.setScalar(pulse);

      if (material.current) {
        material.current.opacity =
          RING_OPACITY - Math.sin(clock.elapsedTime * PULSE_HZ) * RING_FLICKER;
      }
    }
  });

  return (
    <mesh
      position={[item.x, RING_Y, item.z]}
      ref={mesh}
      renderOrder={10}
      rotation={[-Math.PI / 2, 0, 0]}
      visible={false}
    >
      <ringGeometry args={[radius * 0.86, radius, 64]} />
      <meshBasicMaterial
        color={colourOf(item)}
        depthTest={false}
        depthWrite={false}
        opacity={RING_OPACITY}
        ref={material}
        side={DoubleSide}
        toneMapped={false}
        transparent
      />
    </mesh>
  );
};

interface LandmarkPinProps {
  item: MapItem;
  span: number;
  selected: boolean;
  onSelect: (id: string) => void;
  onPreload: (id: string) => void;
}

const probe = new Vector3();

const Pin = ({
  item,
  span,
  selected,
  onSelect,
  onPreload,
}: LandmarkPinProps) => {
  const { id, name, x, z, height, kind } = item;
  const hovered = useHoveredId() === id;
  const wrapper = useRef<HTMLDivElement>(null);
  const position: [number, number, number] = [x, height + PIN_CLEARANCE, z];

  useFrame(({ camera }) => {
    const node = wrapper.current;

    if (!node) {
      return;
    }

    const distance = camera.position.distanceTo(
      probe.set(x, height + PIN_CLEARANCE, z)
    );

    const tier = tierOf(distance, span);

    if (node.dataset.tier !== tier) {
      node.dataset.tier = tier;
    }

    const t = MathUtils.clamp(
      (span * MID_PER_SPAN - distance) / (span * MID_PER_SPAN - span * 0.08),
      0,
      1
    );

    node.style.setProperty(
      "--pin-scale",
      String(MathUtils.lerp(SCALE_FAR, SCALE_NEAR, t))
    );
  });

  const accentDot =
    kind === "office"
      ? "bg-marker-office border-white/90"
      : "bg-marker-hotspot border-white/90";

  const showLabel = selected || hovered;
  const raise = selected || hovered;

  return (
    <>
      <Highlight active={selected || hovered} item={item} />
      <Html position={position} zIndexRange={PIN_Z_RANGE}>
        <div
          className="group/pin pointer-events-none origin-bottom -translate-x-1/2 -translate-y-full scale-(--pin-scale)"
          data-tier="mid"
          ref={wrapper}
        >
          <button
            aria-label={`${name}, ${kind === "office" ? "office" : "food spot"}`}
            aria-pressed={selected}
            className={`pointer-events-auto relative flex flex-col items-center focus-visible:outline-none ${raise ? "z-10" : ""}`}
            onBlur={() => setHover(null)}
            onClick={() => onSelect(id)}
            onFocus={() => {
              onPreload(id);
              setHover(id);
            }}
            onPointerEnter={() => {
              onPreload(id);
              setHover(id);
            }}
            onPointerLeave={() => setHover(null)}
            type="button"
          >
            {/* far: bare dot */}
            <span
              aria-hidden="true"
              className={`${accentDot} hidden size-3.5 rounded-full border-2 shadow-md group-has-[:focus-visible]/pin:ring-2 group-data-[tier=far]/pin:block`}
            />
            {/* mid / near: logo chip, plus the label when close, hovered or selected */}
            <span
              className={`flex items-center gap-1.5 rounded-full bg-white/95 p-0.5 shadow-lg transition-transform group-has-[:focus-visible]/pin:ring-2 group-has-[:focus-visible]/pin:ring-black group-data-[tier=far]/pin:hidden ${
                selected ? "scale-110" : ""
              }`}
            >
              <LogoChip item={item} size="md" />
              <span
                className={`pr-2.5 text-xs font-bold whitespace-nowrap text-black ${
                  showLabel
                    ? "inline"
                    : "hidden group-data-[tier=near]/pin:inline"
                }`}
              >
                {name}
              </span>
            </span>
            <span
              aria-hidden="true"
              className={`${accentDot} -mt-1.5 size-2.5 rotate-45 border-0 group-data-[tier=far]/pin:hidden`}
            />
          </button>
        </div>
      </Html>
    </>
  );
};

export const MapPins = ({
  items,
  span,
  selectedId,
  onSelect,
  onPreload,
}: {
  items: MapItem[];
  span: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onPreload: (id: string) => void;
}) =>
  items.map((item) => (
    <Pin
      item={item}
      key={item.id}
      onPreload={onPreload}
      onSelect={onSelect}
      selected={item.id === selectedId}
      span={span}
    />
  ));
