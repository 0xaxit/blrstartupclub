"use client";

import type { ReactNode } from "react";

import { AVENUE_TELEPORT_ID } from "./explore-avenue";
import type { CollisionWorld } from "./explore-colliders";
import { ExploreMinimap } from "./explore-minimap";
import { useExploreState } from "./explore-store";
import type { ExploreStore, ExploreView, StreetInfo } from "./explore-store";
import { TouchJoystick, TouchJump, TouchLook } from "./explore-touch";
import { useGameContext } from "./game/game-context";
import { useGameState } from "./game/game-store";
import type { Interactable } from "./game/interactables";
import { GraphicsPanel } from "./graphics/graphics-panel";
import type { Landmark } from "./manifest";

const MINIMAP_SIZE_DESKTOP = 156;
const MINIMAP_SIZE_TOUCH = 124;

/** Area line under the street name; the whole plate is Indiranagar. */
const AREA_NAME = "Indiranagar";

const Kbd = ({ children }: { children: ReactNode }) => (
  <kbd className="bg-background text-foreground rounded-md px-1.5 py-0.5 font-mono text-xs font-semibold shadow-sm">
    {children}
  </kbd>
);

const Card = ({ children, label }: { children: ReactNode; label: string }) => (
  <div className="bg-foreground/25 absolute inset-0 z-40 flex items-center justify-center p-4">
    <dialog
      aria-label={label}
      className="bg-chip text-foreground relative m-0 max-h-[calc(100dvh-2rem)] w-full max-w-sm overflow-y-auto rounded-2xl border-0 p-5 shadow-lg backdrop-blur"
      open
    >
      {children}
    </dialog>
  </div>
);

const primaryButton =
  "bg-foreground text-background focus-visible:ring-ochre w-full rounded-full px-4 py-2.5 text-sm font-semibold transition-opacity hover:opacity-90 focus-visible:ring-2 focus-visible:outline-none";

const secondaryButton =
  "bg-background text-foreground hover:bg-chip-hover focus-visible:ring-ochre w-full rounded-full px-4 py-2.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none";

const menuItem =
  "hover:bg-chip-hover focus-visible:ring-ochre flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left transition-colors focus-visible:ring-2 focus-visible:outline-none";

const DesktopControls = ({ store }: { store: ExploreStore }) => (
  <ul className="text-muted mt-3 flex flex-wrap gap-x-3 gap-y-2 text-xs">
    <li>
      <Kbd>W</Kbd> <Kbd>A</Kbd> <Kbd>S</Kbd> <Kbd>D</Kbd> walk
    </li>
    <li>Mouse camera</li>
    <li>
      <Kbd>Shift</Kbd> sprint
    </li>
    <li>
      <Kbd>Space</Kbd> jump
    </li>
    <li>
      <Kbd>E</Kbd> enter
    </li>
    <li>
      <Kbd>V</Kbd> camera view
    </li>
    <li>
      <Kbd>T</Kbd> teleport · <Kbd>1</Kbd>–<Kbd>6</Kbd> offices
      {store.avenue ? (
        <>
          {" "}
          · <Kbd>0</Kbd> {store.avenue.avenue.name}
        </>
      ) : null}
    </li>
    <li>
      <Kbd>Esc</Kbd> pause
    </li>
  </ul>
);

const StartCard = ({ store }: { store: ExploreStore }) => (
  <Card label="Explore Indiranagar">
    <p className="text-ochre text-xs font-semibold tracking-widest uppercase">
      Explore mode
    </p>
    <h2 className="mt-1 text-2xl font-black tracking-tight">
      Walk the startup mile
    </h2>
    {store.touch ? (
      <p className="text-muted mt-2 text-sm leading-6">
        Drag to turn the camera · left stick to walk, push to the rim to sprint
        · tap the prompt at a glowing marker to go in · Teleport to jump between
        offices
      </p>
    ) : (
      <DesktopControls store={store} />
    )}
    <button
      className={`${primaryButton} mt-4`}
      onClick={store.play}
      type="button"
    >
      {store.touch ? "Tap to play" : "Click to play"}
    </button>
    {store.avenue ? (
      <button
        className={`${secondaryButton} mt-2`}
        onClick={() => {
          store.teleport(AVENUE_TELEPORT_ID);
          store.play();
        }}
        type="button"
      >
        Walk {store.avenue.avenue.name}
        {store.touch ? null : (
          <>
            {" "}
            <Kbd>0</Kbd>
          </>
        )}
      </button>
    ) : null}
    <p className="text-muted mt-2 text-center text-xs">
      Walk into a glowing marker to see the jobs inside
    </p>
  </Card>
);

const PauseCard = ({
  store,
  onExit,
}: {
  store: ExploreStore;
  onExit: () => void;
}) => (
  <Card label="Paused">
    <p className="text-ochre text-xs font-semibold tracking-widest uppercase">
      Paused
    </p>
    <h2 className="mt-1 text-2xl font-black tracking-tight">Take a breather</h2>
    <div className="mt-4">
      <GraphicsPanel />
    </div>
    <div className="mt-4 flex flex-col gap-2">
      <button className={primaryButton} onClick={store.play} type="button">
        Resume
      </button>
      <button
        className={secondaryButton}
        onClick={() => store.update({ phase: "menu" })}
        type="button"
      >
        Teleport…
      </button>
      <button className={secondaryButton} onClick={onExit} type="button">
        Back to map
      </button>
    </div>
  </Card>
);

const TeleportMenu = ({
  store,
  landmarks,
  hotspots,
}: {
  store: ExploreStore;
  landmarks: Landmark[];
  hotspots: readonly Interactable[];
}) => {
  const go = (id: string) => {
    store.teleport(id);
    store.play();
  };

  return (
    <Card label="Teleport">
      <div className="flex items-baseline justify-between">
        <div>
          <p className="text-ochre text-xs font-semibold tracking-widest uppercase">
            Teleport
          </p>
          <h2 className="mt-1 text-2xl font-black tracking-tight">
            Pick a place
          </h2>
        </div>
        <button
          className="text-muted hover:text-foreground rounded-full px-2 py-1 text-xs font-medium"
          onClick={() => store.update({ phase: "paused" })}
          type="button"
        >
          Close
        </button>
      </div>
      <ol className="mt-3 flex max-h-[60vh] flex-col gap-0.5 overflow-y-auto">
        {store.avenue ? (
          <li>
            <button
              className={menuItem}
              onClick={() => go(AVENUE_TELEPORT_ID)}
              type="button"
            >
              {store.touch ? null : <Kbd>0</Kbd>}
              <span className="flex min-w-0 flex-col">
                <span className="text-sm font-semibold">
                  Walk {store.avenue.avenue.name}
                </span>
                <span className="text-muted truncate text-xs">
                  Start at the north end, facing south
                </span>
              </span>
            </button>
          </li>
        ) : null}
        {landmarks.map(({ id, name, tagline }, index) => (
          <li key={id}>
            <button className={menuItem} onClick={() => go(id)} type="button">
              {store.touch ? null : <Kbd>{index + 1}</Kbd>}
              <span className="flex min-w-0 flex-col">
                <span className="text-sm font-semibold">{name}</span>
                <span className="text-muted truncate text-xs">{tagline}</span>
              </span>
            </button>
          </li>
        ))}
        {hotspots.map(({ id, name, tagline }) => (
          <li key={id}>
            <button className={menuItem} onClick={() => go(id)} type="button">
              <span
                aria-hidden="true"
                className="bg-marker-hotspot size-2.5 shrink-0 rounded-full"
              />
              <span className="flex min-w-0 flex-col">
                <span className="text-sm font-semibold">{name}</span>
                <span className="text-muted truncate text-xs">{tagline}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </Card>
  );
};

// First person only: third person aims with the character, like GTA.
const Crosshair = () => (
  <div
    aria-hidden="true"
    className="pointer-events-none absolute top-1/2 left-1/2 z-30 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white/85 shadow-sm"
  />
);

// GTA-style location readout next to the radar: street, area, next office.
const LocationLabel = ({
  street,
  touch,
  showNext,
}: {
  street: StreetInfo | null;
  touch: boolean;
  /** Off while an E prompt is up, so the two never name different offices. */
  showNext: boolean;
}) => (
  <div
    aria-live="polite"
    className={`pointer-events-none absolute z-30 text-white text-shadow-md ${
      touch ? "top-[12.75rem] left-3" : "bottom-7 left-[12rem]"
    }`}
  >
    <p className="text-lg leading-6 font-extrabold tracking-tight italic sm:text-xl">
      {street?.name ?? AREA_NAME}
    </p>
    {street ? (
      <p className="text-xs font-semibold tracking-wide text-white/85 uppercase">
        {AREA_NAME}
      </p>
    ) : null}
    {showNext && street?.next && street.next.distance > 0 ? (
      <p className="mt-0.5 text-xs text-white/85">
        Next{" "}
        <span className="text-marker-office font-bold">{street.next.name}</span>{" "}
        <span className="font-mono tabular-nums">{street.next.distance} m</span>
      </p>
    ) : null}
  </div>
);

const ViewChip = ({ view }: { view: ExploreView }) => (
  <p className="bg-chip pointer-events-none absolute right-6 bottom-[4.25rem] z-30 hidden rounded-full px-3 py-1.5 text-xs font-medium shadow-sm backdrop-blur sm:block">
    <Kbd>V</Kbd> {view === "third" ? "First person" : "Third person"}
  </p>
);

const TouchButtons = ({ store }: { store: ExploreStore }) => (
  <>
    <TouchJoystick store={store} />
    <TouchJump store={store} />
    <div className="absolute top-16 right-3 z-30 flex gap-2">
      <button
        className="bg-chip rounded-full px-3 py-1.5 text-xs font-semibold shadow-sm backdrop-blur"
        onClick={() =>
          store.update({
            view: store.getState().view === "third" ? "first" : "third",
          })
        }
        type="button"
      >
        View
      </button>
      <button
        className="bg-chip rounded-full px-3 py-1.5 text-xs font-semibold shadow-sm backdrop-blur"
        onClick={() => store.update({ phase: "menu" })}
        type="button"
      >
        Teleport
      </button>
      <button
        aria-label="Pause"
        className="bg-chip rounded-full px-3 py-1.5 text-xs font-semibold shadow-sm backdrop-blur"
        onClick={() => store.update({ phase: "paused" })}
        type="button"
      >
        II
      </button>
    </div>
  </>
);

interface ExploreHudProps {
  store: ExploreStore;
  world: CollisionWorld | null;
  landmarks: Landmark[];
  onExit: () => void;
}

export const ExploreHud = ({
  store,
  world,
  landmarks,
  onExit,
}: ExploreHudProps) => {
  const { phase, fading, street, view } = useExploreState(store);
  const { interactables } = useGameContext();
  const game = useGameState();
  const playing = phase === "playing";
  const picking = game.phase === "select";
  const { touch } = store;
  const hotspots = interactables.filter(({ kind }) => kind === "hotspot");
  const showHud = !picking && phase !== "board";

  return (
    <>
      {touch && playing ? <TouchLook store={store} /> : null}
      {playing && view === "first" ? <Crosshair /> : null}

      {world && showHud ? (
        <div
          className={`absolute z-30 rounded-full shadow-lg ${
            // Touch: below the sound button that sits in the top-left.
            touch ? "top-16 left-3" : "bottom-5 left-5"
          }`}
        >
          <ExploreMinimap
            blips={interactables}
            size={touch ? MINIMAP_SIZE_TOUCH : MINIMAP_SIZE_DESKTOP}
            store={store}
            world={world}
          />
        </div>
      ) : null}
      {showHud ? (
        <LocationLabel
          showNext={game.interaction === null}
          street={street}
          touch={touch}
        />
      ) : null}
      {playing && !touch ? <ViewChip view={view} /> : null}

      {touch && playing ? <TouchButtons store={store} /> : null}

      {phase === "start" && !picking ? <StartCard store={store} /> : null}
      {phase === "paused" ? <PauseCard onExit={onExit} store={store} /> : null}
      {phase === "menu" ? (
        <TeleportMenu hotspots={hotspots} landmarks={landmarks} store={store} />
      ) : null}

      <div
        aria-hidden="true"
        className={`bg-foreground pointer-events-none absolute inset-0 z-50 transition-opacity duration-300 ${
          fading ? "opacity-100" : "opacity-0"
        }`}
      />
    </>
  );
};
