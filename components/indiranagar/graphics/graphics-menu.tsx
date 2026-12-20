"use client";

import { useEffect, useId, useRef, useState } from "react";

import { GraphicsPanel } from "./graphics-panel";
import { QUALITY_LABELS, useGraphics } from "./graphics-settings";

// Map mode: a "Graphics: High" chip in the style controls that opens the
// settings panel above it. Escape closes it and returns focus to the chip.

export const GraphicsMenu = () => {
  const [open, setOpen] = useState(false);
  const { quality } = useGraphics();
  const panelId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };

    const onPointerDown = (event: PointerEvent) => {
      if (
        event.target instanceof Node &&
        !wrapRef.current?.contains(event.target)
      ) {
        setOpen(false);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);

    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open]);

  return (
    <div className="relative" ref={wrapRef}>
      {open ? (
        <div
          className="bg-chip absolute right-0 bottom-full mb-2 w-64 rounded-2xl p-3 shadow-lg backdrop-blur"
          id={panelId}
        >
          <GraphicsPanel />
        </div>
      ) : null}
      <button
        aria-controls={open ? panelId : undefined}
        aria-expanded={open}
        className="bg-chip text-foreground hover:bg-chip-hover focus-visible:ring-ochre rounded-full px-3 py-1.5 text-xs font-medium shadow-sm backdrop-blur transition-colors focus-visible:ring-2 focus-visible:outline-none"
        onClick={() => setOpen((value) => !value)}
        ref={buttonRef}
        title="Quality and render distance"
        type="button"
      >
        Graphics: {QUALITY_LABELS[quality]}
      </button>
    </div>
  );
};
