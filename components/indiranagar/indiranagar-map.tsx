"use client";

import { Suspense, useEffect, useMemo, useState } from "react";

import { buildAvenueRoute } from "./explore-avenue";
import { requestColliders } from "./explore-colliders";
import type { CollisionWorld } from "./explore-colliders";
import { ExploreHud } from "./explore-hud";
import { createExploreStore, useExploreState } from "./explore-store";
import type { ExploreStore } from "./explore-store";
import { warmPickedCharacter } from "./game/characters/character-assets";
import { GameOverlayLayer, GameProvider } from "./game/game-mounts";
import { gameStore } from "./game/game-store";
import {
  runStaticDetection,
  takeDetectionMessage,
} from "./graphics/graphics-detect";
import { getGraphics, notifyGraphics } from "./graphics/graphics-settings";
import { GraphicsToast } from "./graphics/graphics-toast";
import { IndiranagarScene } from "./indiranagar-scene";
import { LandmarkPanel } from "./landmark-panel";
import type { LandmarkView } from "./landmark-panel";
import type { Manifest } from "./manifest";
import { MapNotice } from "./map-notice";
import { DEFAULT_MAP_STYLE } from "./map-style";
import type { MapStyle } from "./map-style";
import { MapCredit } from "./map-ui/map-credit";
import { buildMapItems } from "./map-ui/map-items";
import { MapOverlay } from "./map-ui/map-overlay";
import { TopBar } from "./map-ui/top-bar";
import type { ViewMode } from "./map-ui/top-bar";
import { useEscapeToClose } from "./map-ui/use-escape-to-close";
import { useModelQueue } from "./map-ui/use-model-queue";
import { useManifest } from "./use-manifest";

const isCoarsePointer = () => window.matchMedia("(pointer: coarse)").matches;

/** Wait after mount before warming the picker's character, ms. */
const CHARACTER_WARM_DELAY_MS = 6000;
const CHARACTER_WARM_IDLE_TIMEOUT_MS = 4000;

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
  const items = useMemo(() => buildMapItems(manifest), [manifest]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<LandmarkView>("live");
  const [mapStyle, setMapStyle] = useState<MapStyle>(DEFAULT_MAP_STYLE);
  const [painterly, setPainterly] = useState(true);
  const { loadedIds, requestLandmark } = useModelQueue();

  // Once the map has had time to stream in, fetch the character the picker
  // will open on, so Explore shows the model instead of a loading stage.
  // Low skips this (hovering Explore still warms it).
  useEffect(() => {
    if (!getGraphics().profile.preloadCharacters) {
      return;
    }

    let idle: number | undefined;

    const timer = window.setTimeout(() => {
      // Safari has no requestIdleCallback: warm straight away there.
      if (!("requestIdleCallback" in window)) {
        warmPickedCharacter();

        return;
      }

      idle = window.requestIdleCallback(warmPickedCharacter, {
        timeout: CHARACTER_WARM_IDLE_TIMEOUT_MS,
      });
    }, CHARACTER_WARM_DELAY_MS);

    return () => {
      window.clearTimeout(timer);

      if (idle !== undefined) {
        window.cancelIdleCallback(idle);
      }
    };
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

  const visitInExplore = async (id: string) => {
    requestLandmark(id, true);
    setSelectedId(id);
    setView("live");
    await enterExplore();
    // Spawns at the entrance (offices: in front of the door); applied once the
    // player has mounted.
    exploreStore.teleport(id);
  };

  const exploring = mode === "explore";
  const exploreReady = exploring && world !== undefined;
  const showPanel = !exploring || !(exploreStore.touch || phase === "playing");

  const exploreConfig = exploreReady
    ? { spawnId: selectedId, store: exploreStore, world: world ?? null }
    : null;

  useEscapeToClose(view === "live", () => setSelectedId(null));

  const selected = items.find(({ id }) => id === selectedId) ?? null;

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
      <TopBar mode={mode} onChange={changeMode} />
      {exploring ? null : (
        <MapOverlay
          onClose={showOverview}
          onPainterlyChange={setPainterly}
          onStyleChange={setMapStyle}
          onVisit={visitInExplore}
          onViewChange={setView}
          mapStyle={mapStyle}
          painterly={painterly}
          placeholder={manifest.placeholder === true}
          selected={selected}
          view={view}
        />
      )}
      {showPanel ? (
        <LandmarkPanel
          exploring={exploring}
          items={items}
          onPreload={requestLandmark}
          onSelect={exploring ? teleportFromPanel : selectLandmark}
          selectedId={exploring ? null : selectedId}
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
      <MapCredit />
      <GameOverlayLayer />
      <GraphicsToast />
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
