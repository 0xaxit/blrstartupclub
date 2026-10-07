"use client";

import { Html } from "@react-three/drei";

import type { Landmark } from "./manifest";

const PIN_CLEARANCE = 8;
// Keep pins under the panel (z-30) and dialogs; drei's default is huge.
const PIN_Z_RANGE = [20, 0];

interface LandmarkPinProps {
  landmark: Landmark;
  selected: boolean;
  onSelect: (id: string) => void;
  onPreload: (id: string) => void;
}

export const LandmarkPin = ({
  landmark,
  selected,
  onSelect,
  onPreload,
}: LandmarkPinProps) => {
  const { id, name, x, z, height } = landmark;
  const preload = () => onPreload(id);

  return (
    <Html
      center
      position={[x, height + PIN_CLEARANCE, z]}
      zIndexRange={PIN_Z_RANGE}
    >
      <button
        aria-label={`Fly to ${name}`}
        aria-pressed={selected}
        className={`focus-visible:ring-ochre flex items-center gap-2 rounded-full py-1.5 pr-3 pl-2 text-xs font-medium whitespace-nowrap shadow-sm backdrop-blur transition-colors focus-visible:ring-2 focus-visible:outline-none ${
          selected
            ? "bg-foreground text-background"
            : "bg-chip text-foreground hover:bg-chip-hover"
        }`}
        onClick={() => onSelect(id)}
        onFocus={preload}
        onPointerEnter={preload}
        type="button"
      >
        <span
          aria-hidden="true"
          className={`size-2 rounded-full ${selected ? "bg-ochre" : "bg-ochre/80"}`}
        />
        {name}
      </button>
    </Html>
  );
};
