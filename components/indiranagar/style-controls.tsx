"use client";

import { GraphicsMenu } from "./graphics/graphics-menu";
import type { MapStyle } from "./map-style";

const STYLES: { id: MapStyle; label: string }[] = [
  { id: "ghibli", label: "Ghibli" },
  { id: "realistic", label: "Realistic" },
];

interface StyleControlsProps {
  mapStyle: MapStyle;
  painterly: boolean;
  onStyleChange: (style: MapStyle) => void;
  onPainterlyChange: (painterly: boolean) => void;
}

export const StyleControls = ({
  mapStyle,
  painterly,
  onStyleChange,
  onPainterlyChange,
}: StyleControlsProps) => (
  <div className="absolute right-3 bottom-[4.25rem] z-20 flex flex-col items-end gap-2 sm:right-6 sm:bottom-6 sm:flex-row sm:items-center">
    <GraphicsMenu />
    {mapStyle === "ghibli" ? (
      <button
        aria-pressed={painterly}
        className="bg-chip text-foreground hover:bg-chip-hover focus-visible:ring-ochre rounded-full px-3 py-1.5 text-xs font-medium shadow-sm backdrop-blur transition-colors focus-visible:ring-2 focus-visible:outline-none"
        onClick={() => onPainterlyChange(!painterly)}
        title="Brush-stroke filter; turn off on slower machines"
        type="button"
      >
        Painterly {painterly ? "on" : "off"}
      </button>
    ) : null}
    <div
      aria-label="Map style"
      className="bg-chip flex gap-1 rounded-full p-1 shadow-sm backdrop-blur"
      role="group"
    >
      {STYLES.map(({ id, label }) => (
        <button
          aria-pressed={mapStyle === id}
          className={`focus-visible:ring-ochre rounded-full px-3 py-1.5 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none ${
            mapStyle === id
              ? "bg-foreground text-background"
              : "text-foreground hover:bg-chip-hover"
          }`}
          key={id}
          onClick={() => onStyleChange(id)}
          type="button"
        >
          {label}
        </button>
      ))}
    </div>
  </div>
);
