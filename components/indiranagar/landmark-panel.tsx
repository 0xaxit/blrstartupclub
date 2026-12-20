"use client";

import { useState } from "react";

import { LogoChip } from "./map-ui/logo-chip";
import type { MapItem, MapItemKind } from "./map-ui/map-items";
import { setHover } from "./map-ui/map-store";

export type LandmarkView = "live" | "render";

const LIST_ID = "landmark-list";

const GROUPS: { kind: MapItemKind; label: string }[] = [
  { kind: "office", label: "Offices" },
  { kind: "hotspot", label: "Food spots" },
];

interface LandmarkPanelProps {
  items: MapItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onPreload: (id: string) => void;
  /** Explore mode: rows teleport the walker instead of flying the camera. */
  exploring?: boolean;
}

const Row = ({
  item,
  selected,
  exploring,
  onPick,
  onPreload,
}: {
  item: MapItem;
  selected: boolean;
  exploring: boolean;
  onPick: (id: string) => void;
  onPreload: (id: string) => void;
}) => (
  <li>
    <button
      aria-current={selected ? "true" : undefined}
      className={`focus-visible:ring-ochre flex w-full items-center gap-2.5 rounded-xl px-1.5 py-1 text-left text-sm transition-colors focus-visible:ring-2 focus-visible:outline-none ${
        selected ? "bg-foreground text-background" : "hover:bg-chip-hover"
      }`}
      onBlur={() => setHover(null)}
      onClick={() => onPick(item.id)}
      onFocus={() => {
        onPreload(item.id);
        setHover(item.id);
      }}
      onPointerEnter={() => {
        onPreload(item.id);
        setHover(item.id);
      }}
      onPointerLeave={() => setHover(null)}
      type="button"
    >
      <LogoChip item={item} size="sm" />
      <span className="min-w-0 flex-1 truncate font-medium">{item.name}</span>
      {exploring ? (
        <span
          aria-hidden="true"
          className={`text-xs ${selected ? "text-background/70" : "text-muted"}`}
        >
          Teleport
        </span>
      ) : null}
    </button>
  </li>
);

export const LandmarkPanel = ({
  items,
  selectedId,
  onSelect,
  onPreload,
  exploring = false,
}: LandmarkPanelProps) => {
  // Collapsed by default on phones so the map stays visible; open on sm+.
  const [expanded, setExpanded] = useState(false);
  const [desktopOpen, setDesktopOpen] = useState(true);

  const pick = (id: string) => {
    onSelect(id);
    setExpanded(false);
  };

  return (
    <aside
      aria-label="Landmarks"
      className={`bg-chip absolute inset-x-3 bottom-5 max-h-[70dvh] ${exploring ? "z-[45]" : "z-[32]"} overflow-y-auto rounded-2xl shadow-sm backdrop-blur sm:inset-x-auto sm:top-6 sm:right-6 sm:bottom-auto sm:max-h-[calc(100dvh-3rem)] sm:w-60`}
    >
      <button
        aria-controls={LIST_ID}
        aria-expanded={expanded}
        className="focus-visible:ring-ochre flex w-full items-center justify-between rounded-2xl px-4 py-3 text-sm font-semibold focus-visible:ring-2 focus-visible:outline-none sm:hidden"
        onClick={() => setExpanded((open) => !open)}
        type="button"
      >
        <span>
          {exploring ? "Teleport to" : "Landmarks"} · {items.length}
        </span>
        <span aria-hidden="true" className="text-muted">
          {expanded ? "−" : "+"}
        </span>
      </button>
      <button
        aria-controls={LIST_ID}
        aria-expanded={desktopOpen}
        className="text-muted hover:text-foreground focus-visible:ring-ochre hidden w-full items-center justify-between rounded-2xl px-4 py-3 text-xs font-medium tracking-widest uppercase focus-visible:ring-2 focus-visible:outline-none sm:flex"
        onClick={() => setDesktopOpen((open) => !open)}
        type="button"
      >
        <span>
          {exploring ? "Teleport to" : "Landmarks"} · {items.length}
        </span>
        <span aria-hidden="true">{desktopOpen ? "−" : "+"}</span>
      </button>
      <div
        className={`${expanded ? "block" : "hidden"} ${desktopOpen ? "sm:block" : "sm:hidden"} px-2 pb-2`}
        id={LIST_ID}
      >
        {GROUPS.map(({ kind, label }) => {
          const group = items.filter((item) => item.kind === kind);

          if (group.length === 0) {
            return null;
          }

          return (
            <section key={kind}>
              <h2 className="text-muted px-2 pt-2 pb-1 text-xs font-semibold tracking-widest uppercase">
                {label} · {group.length}
              </h2>
              <ol className="flex flex-col gap-0.5">
                {group.map((item) => (
                  <Row
                    exploring={exploring}
                    item={item}
                    key={item.id}
                    onPick={pick}
                    onPreload={onPreload}
                    selected={item.id === selectedId}
                  />
                ))}
              </ol>
            </section>
          );
        })}
      </div>
    </aside>
  );
};
