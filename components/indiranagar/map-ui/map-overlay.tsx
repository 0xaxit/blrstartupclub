"use client";

import type { LandmarkView } from "../landmark-panel";
import type { MapStyle } from "../map-style";
import { RenderDialog } from "../render-dialog";
import { StyleControls } from "../style-controls";
import { InfoCard } from "./info-card";
import type { MapItem } from "./map-items";

interface MapOverlayProps {
  selected: MapItem | null;
  view: LandmarkView;
  mapStyle: MapStyle;
  painterly: boolean;
  placeholder: boolean;
  onClose: () => void;
  onVisit: (id: string) => void;
  onViewChange: (view: LandmarkView) => void;
  onStyleChange: (style: MapStyle) => void;
  onPainterlyChange: (painterly: boolean) => void;
}

/** Everything Map mode draws over the canvas besides the top bar and the list. */
export const MapOverlay = ({
  selected,
  view,
  mapStyle,
  painterly,
  placeholder,
  onClose,
  onVisit,
  onViewChange,
  onStyleChange,
  onPainterlyChange,
}: MapOverlayProps) => (
  <>
    {/* Phones: the card takes the bottom, so the style controls step aside. */}
    <div className={selected ? "hidden sm:contents" : "contents"}>
      <StyleControls
        mapStyle={mapStyle}
        onPainterlyChange={onPainterlyChange}
        onStyleChange={onStyleChange}
        painterly={painterly}
      />
    </div>
    {selected ? (
      <InfoCard
        item={selected}
        onClose={onClose}
        onViewRender={() => onViewChange("render")}
        onVisit={onVisit}
      />
    ) : null}
    <p
      className={`text-muted pointer-events-none absolute bottom-6 left-6 z-20 hidden max-w-sm text-xs leading-5 ${selected ? "" : "sm:block"}`}
    >
      Drag to explore · Scroll/pinch to zoom · Tap a building
      {placeholder ? (
        <span className="block">
          Placeholder massing — the Blender export lands here soon.
        </span>
      ) : null}
    </p>
    {selected?.render && view === "render" ? (
      <RenderDialog
        landmark={selected}
        onClose={() => onViewChange("live")}
        src={selected.render}
      />
    ) : null}
  </>
);
