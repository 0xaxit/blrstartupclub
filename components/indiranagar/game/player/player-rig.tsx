"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useRef } from "react";

import type { ExplorePhase } from "../../explore-store";
import { useGameContext } from "../game-context";
import { gameStore, sameInteraction } from "../game-store";
import type { GamePhase } from "../game-store";
import type { Interactable } from "../interactables";
import { closeInteraction, openInteraction } from "./interaction";
import { InteractionMarkers } from "./interaction-markers";

// In-canvas game rig, mounted only in Explore. The body, camera and the
// per-frame player/listener fields are driven by ExplorePlayer (same frame
// as the camera, so nothing lags). This rig owns the game layer on top:
// which interactable the player stands at, the E key, the entrance coronas,
// and keeping the explore phase (pointer lock, pause cards) and the game
// phase in step.

const INTERACTION_INTERVAL = 0.2;

// The prompt shows within this distance of an entrance (or the item's own
// radius, if smaller) and stays until the player is EXIT_MARGIN further
// out, so it neither lingers once the entrance is behind you nor flickers
// at the edge.
const ENTER_RADIUS = 9;
const EXIT_MARGIN = 2;

const triggerRadius = (item: Interactable) =>
  Math.min(item.radius, ENTER_RADIUS);

const entranceGap = (item: Interactable, x: number, z: number) =>
  Math.hypot(item.entrance.x - x, item.entrance.z - z);

/** Interactable the player is at, with hysteresis on the current one. */
const pickInteractable = (
  list: readonly Interactable[],
  currentId: string | null,
  x: number,
  z: number
): Interactable | null => {
  const current = list.find(({ id }) => id === currentId);

  if (
    current &&
    entranceGap(current, x, z) <= triggerRadius(current) + EXIT_MARGIN
  ) {
    return current;
  }

  let best: Interactable | null = null;
  let bestGap = Infinity;

  for (const item of list) {
    const gap = entranceGap(item, x, z);

    if (gap <= triggerRadius(item) && gap < bestGap) {
      best = item;
      bestGap = gap;
    }
  }

  return best;
};

const GAME_PHASE_FOR: Record<ExplorePhase, GamePhase | null> = {
  board: "board",
  menu: "paused",
  paused: "paused",
  playing: "playing",
  start: null,
};

const hasOpenDialog = () =>
  document.querySelector('dialog[open], [role="dialog"]') !== null;

// explore phase <-> game phase.
const usePhaseSync = () => {
  const { explore } = useGameContext();

  useEffect(() => {
    const fromExplore = () => {
      const game = gameStore.getState();
      const wanted = GAME_PHASE_FOR[explore.getState().phase];
      const picking = game.phase === "select" || game.phase === "idle";

      if (!wanted || picking || wanted === game.phase) {
        return;
      }

      // Leaving a board any other way than its close button still closes it.
      gameStore.update(
        wanted === "board"
          ? { phase: wanted }
          : { interactionOpen: false, phase: wanted }
      );
    };

    const fromGame = () => {
      const { phase } = gameStore.getState();
      const explorePhase = explore.getState().phase;

      if (phase === "board" && explorePhase !== "board") {
        explore.update({ phase: "board" });
        explore.release();
      } else if (phase === "playing" && explorePhase === "board") {
        // The panel's close handler asks for pointer lock; play on
        // optimistically (a refused lock falls back to the pause card, and
        // a click on the view re-locks).
        explore.update({ phase: "playing" });
      }
    };

    const offExplore = explore.subscribe(fromExplore);
    const offGame = gameStore.subscribe(fromGame);

    return () => {
      offExplore();
      offGame();
    };
  }, [explore]);
};

// E opens the panel at the player's interactable. Esc closes it when no
// panel of its own is mounted to handle it (placeholder jobs module).
const useInteractKeys = () => {
  const { explore } = useGameContext();

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.repeat) {
        return;
      }

      const { phase } = gameStore.getState();

      if (event.code === "KeyE" && phase === "playing") {
        if (
          explore.getState().phase === "playing" &&
          openInteraction(explore)
        ) {
          event.preventDefault();
        }

        return;
      }

      if (event.code === "Escape" && phase === "board" && !hasOpenDialog()) {
        closeInteraction(explore);
      }
    };

    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);
  }, [explore]);
};

export const PlayerRig = () => {
  const { interactables } = useGameContext();
  const timer = useRef(INTERACTION_INTERVAL);
  usePhaseSync();
  useInteractKeys();

  useEffect(
    () => () => {
      gameStore.update({ interaction: null, interactionOpen: false });
    },
    []
  );

  useFrame((_, delta) => {
    timer.current += delta;

    if (timer.current < INTERACTION_INTERVAL) {
      return;
    }

    timer.current = 0;
    const state = gameStore.getState();

    // Keep the open panel's target while it is up.
    if (state.phase === "board") {
      return;
    }

    const { x, z } = gameStore.player;

    const at = pickInteractable(
      interactables,
      state.interaction?.id ?? null,
      x,
      z
    );

    const interaction = at ? { id: at.id, kind: at.kind } : null;

    if (!sameInteraction(state.interaction, interaction)) {
      gameStore.update({ interaction, interactionOpen: false });
    }
  });

  return <InteractionMarkers />;
};
