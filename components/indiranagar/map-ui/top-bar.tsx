"use client";

import { warmPickedCharacter } from "../game/characters/character-assets";

export type ViewMode = "map" | "explore";

const MODES: { id: ViewMode; label: string }[] = [
  { id: "map", label: "Map" },
  { id: "explore", label: "Explore" },
];

/** Minimal top bar: the Map / Explore switch, centred on desktop. */
export const TopBar = ({
  mode,
  onChange,
}: {
  mode: ViewMode;
  onChange: (mode: ViewMode) => void;
}) => (
  <div
    aria-label="View mode"
    className="bg-chip absolute top-3 right-3 z-[33] flex gap-1 rounded-full p-1 shadow-sm backdrop-blur sm:top-6 sm:right-auto sm:left-1/2 sm:-translate-x-1/2"
    role="group"
  >
    {MODES.map(({ id, label }) => (
      <button
        aria-pressed={mode === id}
        className={`focus-visible:ring-ochre rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors focus-visible:ring-2 focus-visible:outline-none ${
          mode === id
            ? "bg-foreground text-background"
            : "text-foreground hover:bg-chip-hover"
        }`}
        key={id}
        onClick={() => onChange(id)}
        // Start fetching the picker's character as soon as Explore looks likely.
        onFocus={id === "explore" ? warmPickedCharacter : undefined}
        onPointerEnter={id === "explore" ? warmPickedCharacter : undefined}
        type="button"
      >
        {label}
      </button>
    ))}
  </div>
);
