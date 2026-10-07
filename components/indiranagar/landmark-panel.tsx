"use client";

import { useState } from "react";

import type { Landmark } from "./manifest";

export type LandmarkView = "live" | "render";

const VIEWS: { id: LandmarkView; label: string }[] = [
  { id: "live", label: "Live 3D" },
  { id: "render", label: "Cycles render" },
];

const LIST_ID = "landmark-list";

interface LandmarkPanelProps {
  landmarks: Landmark[];
  selected: Landmark | null;
  view: LandmarkView;
  onSelect: (id: string) => void;
  onOverview: () => void;
  onPreload: (id: string) => void;
  onViewChange: (view: LandmarkView) => void;
  /** Explore mode: rows teleport the walker instead of flying the camera. */
  exploring?: boolean;
}

const SelectedLandmark = ({
  landmark,
  view,
  onOverview,
  onViewChange,
}: {
  landmark: Landmark;
  view: LandmarkView;
  onOverview: () => void;
  onViewChange: (view: LandmarkView) => void;
}) => (
  <section
    aria-live="polite"
    className="border-chip-hover border-b px-4 pt-4 pb-4"
  >
    <p className="text-ochre text-xs font-semibold tracking-widest uppercase">
      Landmark
    </p>
    <h2 className="mt-1 text-2xl font-black tracking-tight">{landmark.name}</h2>
    {landmark.tagline ? (
      <p className="text-muted mt-1.5 text-sm leading-6">{landmark.tagline}</p>
    ) : null}
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <div
        aria-label="Landmark view"
        className="bg-background flex gap-1 rounded-full p-1"
        role="group"
      >
        {VIEWS.map(({ id, label }) => {
          const unavailable = id === "render" && !landmark.render;
          return (
            <button
              aria-pressed={view === id}
              className={`rounded-full px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                view === id
                  ? "bg-foreground text-background"
                  : "text-foreground hover:bg-chip-hover"
              }`}
              disabled={unavailable}
              key={id}
              onClick={() => onViewChange(id)}
              title={unavailable ? "No Cycles render yet" : undefined}
              type="button"
            >
              {label}
            </button>
          );
        })}
      </div>
      <button
        className="text-muted hover:text-foreground ml-auto rounded-full px-2 py-1.5 text-xs font-medium underline-offset-4 hover:underline"
        onClick={onOverview}
        type="button"
      >
        Back to map
      </button>
    </div>
  </section>
);

export const LandmarkPanel = ({
  landmarks,
  selected,
  view,
  onSelect,
  onOverview,
  onPreload,
  onViewChange,
  exploring = false,
}: LandmarkPanelProps) => {
  // Collapsed by default on phones so the map stays visible; always open on sm+.
  const [expanded, setExpanded] = useState(false);

  const select = (id: string) => {
    onSelect(id);
    setExpanded(false);
  };

  return (
    <aside
      aria-label="Landmarks"
      className={`bg-chip absolute inset-x-3 bottom-3 max-h-[70dvh] ${exploring ? "z-[45]" : "z-30"} overflow-y-auto rounded-2xl shadow-sm backdrop-blur sm:inset-x-auto sm:top-6 sm:right-6 sm:bottom-auto sm:w-80`}
    >
      {selected ? (
        <SelectedLandmark
          landmark={selected}
          onOverview={onOverview}
          onViewChange={onViewChange}
          view={view}
        />
      ) : null}
      <button
        aria-controls={LIST_ID}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-4 py-3 text-sm font-semibold sm:hidden"
        onClick={() => setExpanded((open) => !open)}
        type="button"
      >
        <span>Landmarks · {landmarks.length}</span>
        <span aria-hidden="true" className="text-muted">
          {expanded ? "−" : "+"}
        </span>
      </button>
      <div className={expanded ? "block" : "hidden sm:block"} id={LIST_ID}>
        <h2 className="text-muted hidden px-4 pt-4 text-xs font-medium tracking-widest uppercase sm:block">
          {exploring ? "Teleport to" : "Landmarks"} · {landmarks.length}
        </h2>
        <ol className="flex flex-col gap-0.5 p-2">
          {landmarks.map(({ id, name }, index) => {
            const isSelected = selected?.id === id;
            return (
              <li key={id}>
                <button
                  aria-current={isSelected ? "true" : undefined}
                  className={`flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left text-sm transition-colors ${
                    isSelected
                      ? "bg-foreground text-background"
                      : "hover:bg-chip-hover"
                  }`}
                  onClick={() => select(id)}
                  onFocus={() => onPreload(id)}
                  onPointerEnter={() => onPreload(id)}
                  type="button"
                >
                  <span
                    aria-hidden="true"
                    className={`w-5 text-right font-mono text-xs tabular-nums ${
                      isSelected ? "text-ochre" : "text-muted"
                    }`}
                  >
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="font-medium">{name}</span>
                  {exploring ? (
                    <span
                      aria-hidden="true"
                      className="text-muted ml-auto text-xs"
                    >
                      Teleport
                    </span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </aside>
  );
};
