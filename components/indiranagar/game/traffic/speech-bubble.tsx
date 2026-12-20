"use client";

import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { Noto_Sans_Kannada } from "next/font/google";
import { useRef, useState } from "react";
import type { Group } from "three";

import type { Bubble } from "./sim";
import type { VehicleView } from "./traffic-client";

// GTA-style shout bubble over a vehicle: the driver's line in Kannada script
// with an English subtitle. Follows the vehicle every frame.

const kannadaFont = Noto_Sans_Kannada({
  display: "swap",
  preload: false,
  subsets: ["kannada", "latin"],
  weight: ["600", "800"],
});

const BUBBLE_LIFT = 0.9;

interface SpeechBubbleProps {
  bubble: Bubble;
  /** Interpolated vehicle poses (a stable array refreshed every frame). */
  vehicles: readonly VehicleView[];
}

export const SpeechBubble = ({ bubble, vehicles }: SpeechBubbleProps) => {
  const group = useRef<Group>(null);

  // Start where the vehicle is, so the first frame never shows the bubble at the origin.
  const [initial] = useState<[number, number, number]>(() => {
    const vehicle = vehicles.find(({ id }) => id === bubble.vehicle);

    return vehicle
      ? [vehicle.x, vehicle.y + vehicle.height + BUBBLE_LIFT, vehicle.z]
      : [0, -1000, 0];
  });

  useFrame(() => {
    const node = group.current;
    const vehicle = vehicles.find(({ id }) => id === bubble.vehicle);

    if (!(node && vehicle)) {
      return;
    }

    node.position.set(
      vehicle.x,
      vehicle.y + vehicle.height + BUBBLE_LIFT,
      vehicle.z
    );
  });

  return (
    <group position={initial} ref={group}>
      <Html center pointerEvents="none" zIndexRange={[40, 30]}>
        <div
          className={`${kannadaFont.className} pointer-events-none relative w-max max-w-72 rounded-2xl border-2 border-black bg-white px-3 py-1.5 text-center shadow-lg select-none`}
          role="status"
        >
          <p
            className="text-lg leading-snug font-extrabold text-black"
            lang="kn"
          >
            {bubble.kannada}
          </p>
          <p
            className="text-xs leading-tight font-semibold text-black/70 italic"
            lang="en"
          >
            {bubble.english}
          </p>
          <span
            aria-hidden="true"
            className="absolute -bottom-2 left-1/2 h-0 w-0 -translate-x-1/2 border-x-8 border-t-8 border-x-transparent border-t-black"
          />
          <span
            aria-hidden="true"
            className="absolute -bottom-1 left-1/2 h-0 w-0 -translate-x-1/2 border-x-4 border-t-4 border-x-transparent border-t-white"
          />
        </div>
      </Html>
    </group>
  );
};
