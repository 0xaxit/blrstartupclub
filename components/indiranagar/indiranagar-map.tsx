"use client";

import { useProgress } from "@react-three/drei";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";

import { buildAvenueRoute } from "./explore-avenue";
import { requestColliders } from "./explore-colliders";
import type { CollisionWorld } from "./explore-colliders";
import { ExploreHud } from "./explore-hud";
import { createExploreStore, useExploreState } from "./explore-store";
import type { ExploreStore } from "./explore-store";
import { GameOverlayLayer, GameProvider } from "./game/game-mounts";
import { gameStore } from "./game/game-store";
import {
  runStaticDetection,
  takeDetectionMessage,
} from "./graphics/graphics-detect";
import { notifyGraphics } from "./graphics/graphics-settings";
import { GraphicsToast } from "./graphics/graphics-toast";
import { IndiranagarScene } from "./indiranagar-scene";
import { LandmarkPanel } from "./landmark-panel";
import type { LandmarkView } from "./landmark-panel";
import type { Manifest } from "./manifest";
import { MapNotice } from "./map-notice";
import { DEFAULT_MAP_STYLE } from "./map-style";
import type { MapStyle } from "./map-style";
import { RenderDialog } from "./render-dialog";
import { StyleControls } from "./style-controls";
import { useManifest } from "./use-manifest";

type ViewMode = "map" | "explore";

const MODEL_QUEUE_INTERVAL_MS = 250;
const MODEL_START_GAP_MS = 800;
const MODEL_LOAD_PATIENCE_MS = 8000;

const MODES: { id: ViewMode; label: string }[] = [
  { id: "map", label: "Map" },
  { id: "explore", label: "Explore" },
];

const ModeToggle = ({
  mode,
  onChange,
}: {
  mode: ViewMode;
  onChange: (mode: ViewMode) => void;
}) => (
  <div
    aria-label="View mode"
    className="bg-chip absolute top-3 right-3 z-30 flex gap-1 rounded-full p-1 shadow-sm backdrop-blur sm:top-6 sm:right-auto sm:left-1/2 sm:-translate-x-1/2"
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
        type="button"
      >
        {label}
      </button>
    ))}
  </div>
);

const isCoarsePointer = () => window.matchMedia("(pointer: coarse)").matches;

const ExploreOverlay = ({
  ready,
  store,
  world,
  landmarks,
  onExit,
}: {
  ready: boolean;
  store: ExploreStore;
  world: CollisionWorld | null;
  landmarks: Manifest["landmarks"];
  onExit: () => void;
}) => {
  if (!ready) {
    return <MapNotice>Lacing up…</MapNotice>;
  }
  return (
    <>
      {/* Lets the page hide its title card while walking. */}
      <span data-explore="" hidden />
      <ExploreHud
        landmarks={landmarks}
        onExit={onExit}
        store={store}
        world={world}
      />
    </>
  );
};

const DistrictMap = ({ manifest }: { manifest: Manifest }) => {
  const [mode, setMode] = useState<ViewMode>("map");
  // Before the first canvas frame: pick a preset from the device, so a weak
  // machine never renders a heavy first frame.
  runStaticDetection();
  useEffect(() => {
    const message = takeDetectionMessage();
    if (message) {
      notifyGraphics(message);
    }
  }, []);
  const [exploreStore] = useState<ExploreStore>(() =>
    createExploreStore(isCoarsePointer(), buildAvenueRoute(manifest.avenue))
  );
  // undefined until colliders.json has been asked for and settled.
  const [world, setWorld] = useState<CollisionWorld | null | undefined>();
  const { phase } = useExploreState(exploreStore);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<LandmarkView>("live");
  const [mapStyle, setMapStyle] = useState<MapStyle>(DEFAULT_MAP_STYLE);
  const [painterly, setPainterly] = useState(true);
  const [loadedIds, setLoadedIds] = useState<ReadonlySet<string>>(
    () => new Set()
  );
  const modelQueue = useRef<string[]>([]);
  const mountedModels = useRef(new Set<string>());
  const lastModelStart = useRef(0);
  const loadingSince = useRef(0);

  // React can receive focus, hover and camera-proximity requests in the same
  // frame. Mount one GLB at a time so its parse and scene preparation get a
  // chance to finish before the next starts.
  useEffect(() => {
    const timer = window.setInterval(() => {
      const now = performance.now();
      const loading = useProgress.getState().active;
      if (loading) {
        loadingSince.current ||= now;
      } else {
        loadingSince.current = 0;
      }
      if (
        modelQueue.current.length === 0 ||
        now - lastModelStart.current < MODEL_START_GAP_MS ||
        (loading && now - loadingSince.current < MODEL_LOAD_PATIENCE_MS)
      ) {
        return;
      }
      const id = modelQueue.current.shift();
      if (!id || mountedModels.current.has(id)) {
        return;
      }
      mountedModels.current.add(id);
      lastModelStart.current = now;
      setLoadedIds((current) => new Set(current).add(id));
    }, MODEL_QUEUE_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, []);

  const requestLandmark = useCallback((id: string, urgent = false) => {
    if (mountedModels.current.has(id)) {
      return;
    }
    const queue = modelQueue.current;
    const previous = queue.indexOf(id);
    if (previous !== -1) {
      if (urgent && previous > 0) {
        queue.splice(previous, 1);
        queue.unshift(id);
      }
      return;
    }
    if (urgent) {
      queue.unshift(id);
    } else {
      queue.push(id);
    }
  }, []);

  const selectLandmark = (id: string) => {
    requestLandmark(id, true);
    setSelectedId(id);
    setView("live");
  };

  const showOverview = () => {
    setSelectedId(null);
    setView("live");
  };

  const enterExplore = async () => {
    // Offices and hotspots stream in by distance (LandmarkProximity), one at
    // a time, instead of all being parsed at once on entry.
    setView("live");
    exploreStore.update({
      fading: false,
      nearest: null,
      phase: "start",
      street: null,
    });
    setMode("explore");
    // The character picker opens first (it auto-picks while a placeholder).
    gameStore.update({
      interaction: null,
      interactionOpen: false,
      mode: "explore",
      phase: "select",
    });
    setWorld(await requestColliders());
  };

  const exitExplore = () => {
    exploreStore.release();
    exploreStore.update({ phase: "start" });
    gameStore.update({
      interaction: null,
      interactionOpen: false,
      mode: "map",
      phase: "idle",
    });
    setMode("map");
  };

  const changeMode = (next: ViewMode) => {
    if (next === mode) {
      return;
    }
    if (next === "explore") {
      enterExplore();
    } else {
      exitExplore();
    }
  };

  const teleportFromPanel = (id: string) => {
    requestLandmark(id, true);
    setSelectedId(id);
    exploreStore.teleport(id);
    exploreStore.play();
  };

  const exploring = mode === "explore";
  const exploreReady = exploring && world !== undefined;
  const showPanel = !exploring || !(exploreStore.touch || phase === "playing");
  const exploreConfig = exploreReady
    ? { spawnId: selectedId, store: exploreStore, world: world ?? null }
    : null;
  const hintClass = exploring ? "" : "sm:block";
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      // The render dialog handles its own Escape.
      if (event.key === "Escape" && view === "live") {
        setSelectedId(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [view]);

  const selected =
    manifest.landmarks.find(({ id }) => id === selectedId) ?? null;
  const renderSrc = selected?.render;

  return (
    <GameProvider
      explore={exploreStore}
      manifest={manifest}
      playing={exploreReady}
      world={world}
    >
      <IndiranagarScene
        loadedIds={loadedIds}
        manifest={manifest}
        mapStyle={mapStyle}
        onRequestLandmark={requestLandmark}
        explore={exploreConfig}
        onSelect={selectLandmark}
        painterly={painterly}
        selectedId={selectedId}
      />
      <ModeToggle mode={mode} onChange={changeMode} />
      {exploring ? null : (
        <StyleControls
          onPainterlyChange={setPainterly}
          onStyleChange={setMapStyle}
          mapStyle={mapStyle}
          painterly={painterly}
        />
      )}
      {showPanel ? (
        <LandmarkPanel
          exploring={exploring}
          landmarks={manifest.landmarks}
          onOverview={showOverview}
          onPreload={requestLandmark}
          onSelect={exploring ? teleportFromPanel : selectLandmark}
          onViewChange={setView}
          selected={exploring ? null : selected}
          view={view}
        />
      ) : null}
      {exploring ? (
        <ExploreOverlay
          landmarks={manifest.landmarks}
          onExit={exitExplore}
          ready={exploreReady}
          store={exploreStore}
          world={world ?? null}
        />
      ) : null}
      <GameOverlayLayer />
      <GraphicsToast />
      <p
        className={`text-muted pointer-events-none absolute bottom-6 left-6 z-20 hidden max-w-sm text-xs leading-5 ${hintClass}`}
      >
        Drag to pan · right-drag to orbit · scroll to zoom
        {manifest.placeholder ? (
          <span className="block">
            Placeholder massing — the Blender export lands here soon.
          </span>
        ) : null}
      </p>
      {selected && renderSrc && view === "render" ? (
        <RenderDialog
          landmark={selected}
          onClose={() => setView("live")}
          src={renderSrc}
        />
      ) : null}
    </GameProvider>
  );
};

const ManifestGate = () => {
  const result = useManifest();
  if (result.status === "error") {
    return <MapNotice>{result.message}</MapNotice>;
  }
  return <DistrictMap manifest={result.manifest} />;
};

export const IndiranagarMap = () => (
  <div className="relative h-full w-full touch-none overflow-hidden">
    <Suspense fallback={<MapNotice>Unfolding the map…</MapNotice>}>
      <ManifestGate />
    </Suspense>
  </div>
);
