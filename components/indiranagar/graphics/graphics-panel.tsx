"use client";

import { useId } from "react";

import {
  DISTANCE_IDS,
  DISTANCE_LABELS,
  QUALITY_IDS,
  QUALITY_LABELS,
  presetDpr,
  setDistance,
  setQuality,
  useGraphics,
} from "./graphics-settings";

// Quality preset and render distance as two radio groups. Native radios give
// arrow-key navigation and screen-reader semantics for free; the labels are
// styled as a segmented control.

interface SegmentedProps<T extends string> {
  legend: string;
  hint: string;
  name: string;
  options: readonly T[];
  labels: Record<T, string>;
  value: T;
  onChange: (value: T) => void;
}

const Segmented = <T extends string>({
  legend,
  hint,
  name,
  options,
  labels,
  value,
  onChange,
}: SegmentedProps<T>) => {
  const hintId = useId();

  return (
    <fieldset aria-describedby={hintId} className="min-w-0 border-0 p-0">
      <legend className="text-foreground mb-1 text-xs font-semibold">
        {legend}
      </legend>
      <div className="bg-background flex gap-0.5 rounded-full p-0.5">
        {options.map((option) => (
          <label className="relative flex-1" key={option}>
            <input
              checked={value === option}
              className="peer sr-only"
              name={name}
              onChange={() => onChange(option)}
              type="radio"
              value={option}
            />
            <span className="text-foreground hover:bg-chip-hover peer-checked:bg-foreground peer-checked:text-background peer-focus-visible:ring-ochre block cursor-pointer rounded-full px-2 py-1.5 text-center text-xs font-medium transition-colors peer-focus-visible:ring-2">
              {labels[option]}
            </span>
          </label>
        ))}
      </div>
      <p className="text-muted mt-1 text-xs leading-4" id={hintId}>
        {hint}
      </p>
    </fieldset>
  );
};

const PERCENT = 100;

/** One line on what the governor is doing right now, or null when idle. */
const tuningLine = ({
  quality,
  source,
  tuning,
}: ReturnType<typeof useGraphics>): string | null => {
  const parts: string[] = [];

  if (source === "safety") {
    parts.push(`lowered to ${QUALITY_LABELS[quality]} for this session`);
  }

  if (tuning.dpr !== null) {
    const share = Math.round((tuning.dpr / presetDpr(quality)) * PERCENT);
    parts.push(`resolution ${share}%`);
  }

  if (tuning.shed > 0) {
    parts.push("lighter traffic and effects");
  }

  return parts.length ? `Keeping it smooth: ${parts.join(", ")}.` : null;
};

export const GraphicsPanel = () => {
  const graphics = useGraphics();
  const { quality, distance, note } = graphics;
  const status = tuningLine(graphics);
  const id = useId();

  return (
    <section aria-label="Graphics settings" className="flex flex-col gap-3">
      <Segmented
        hint="Shadows, effects and sharpness. Lower it if the game stutters."
        labels={QUALITY_LABELS}
        legend="Quality"
        name={`${id}-quality`}
        onChange={setQuality}
        options={QUALITY_IDS}
        value={quality}
      />
      <Segmented
        hint="How far away the world stays drawn and alive."
        labels={DISTANCE_LABELS}
        legend="Render distance"
        name={`${id}-distance`}
        onChange={setDistance}
        options={DISTANCE_IDS}
        value={distance}
      />
      {note ? <p className="text-muted text-xs leading-4">{note}</p> : null}
      {status ? (
        <p aria-live="polite" className="text-muted text-xs leading-4">
          {status}
        </p>
      ) : null}
    </section>
  );
};
