"use client";

import { useRef } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

import type { ExploreStore } from "./explore-store";

// Phone controls: drag anywhere to look, a thumb joystick bottom-left to
// walk (push to the rim to run), and a jump button bottom-right.

const LOOK_SENSITIVITY = 0.0055;
const STICK_RADIUS = 52;

export const TouchLook = ({ store }: { store: ExploreStore }) => {
  const last = useRef<{ id: number; x: number; y: number } | null>(null);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (last.current) {
      return;
    }

    event.currentTarget.setPointerCapture(event.pointerId);
    last.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const previous = last.current;

    if (previous?.id !== event.pointerId) {
      return;
    }

    store.input.lookYaw -= (event.clientX - previous.x) * LOOK_SENSITIVITY;
    store.input.lookPitch -= (event.clientY - previous.y) * LOOK_SENSITIVITY;
    last.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
  };

  const onPointerEnd = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (last.current?.id === event.pointerId) {
      last.current = null;
    }
  };

  return (
    <div
      aria-hidden="true"
      className="absolute inset-0 z-20 touch-none"
      onPointerCancel={onPointerEnd}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
    />
  );
};

export const TouchJoystick = ({ store }: { store: ExploreStore }) => {
  const knobRef = useRef<HTMLSpanElement>(null);

  const setKnob = ({ x, y }: { x: number; y: number }) => {
    knobRef.current?.style.setProperty("--knob-x", `${x}px`);
    knobRef.current?.style.setProperty("--knob-y", `${y}px`);
  };

  const pointer = useRef<number | null>(null);
  const centre = useRef({ x: 0, y: 0 });

  const move = (clientX: number, clientY: number) => {
    let dx = clientX - centre.current.x;
    let dy = clientY - centre.current.y;
    const length = Math.hypot(dx, dy);

    if (length > STICK_RADIUS) {
      dx = (dx / length) * STICK_RADIUS;
      dy = (dy / length) * STICK_RADIUS;
    }

    store.input.stickX = dx / STICK_RADIUS;
    store.input.stickY = -dy / STICK_RADIUS;
    setKnob({ x: dx, y: dy });
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    centre.current = {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    };
    pointer.current = event.pointerId;
    event.currentTarget.setPointerCapture(event.pointerId);
    move(event.clientX, event.clientY);
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (pointer.current === event.pointerId) {
      move(event.clientX, event.clientY);
    }
  };

  const onPointerEnd = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (pointer.current !== event.pointerId) {
      return;
    }

    pointer.current = null;
    store.input.stickX = 0;
    store.input.stickY = 0;
    setKnob({ x: 0, y: 0 });
  };

  return (
    <div
      aria-label="Move joystick"
      className="bg-chip/60 absolute bottom-8 left-6 z-30 size-32 touch-none rounded-full shadow-sm ring-1 ring-white/60 backdrop-blur"
      onPointerCancel={onPointerEnd}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      role="application"
    >
      <span
        className="bg-foreground/80 pointer-events-none absolute top-1/2 left-1/2 size-12 translate-x-[calc(-50%+var(--knob-x,0px))] translate-y-[calc(-50%+var(--knob-y,0px))] rounded-full shadow"
        ref={knobRef}
      />
    </div>
  );
};

export const TouchJump = ({ store }: { store: ExploreStore }) => (
  <button
    className="bg-chip text-foreground absolute right-6 bottom-10 z-30 size-16 touch-none rounded-full text-xs font-semibold shadow-sm backdrop-blur active:scale-95"
    onPointerDown={() => {
      store.input.jump = true;
    }}
    type="button"
  >
    Jump
  </button>
);
