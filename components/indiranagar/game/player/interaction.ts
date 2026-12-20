// Opening / closing the job board or hotspot card the player stands at.
// Shared by the E key (PlayerRig), the tappable HUD prompt and the Esc
// fallback. The panel owners (jobs) close their own panels the same way:
// gameStore.update({ interactionOpen: false, phase: "playing" }) and
// explore.play().

import type { ExploreStore } from "../../explore-store";
import { playOneShot } from "../audio-bus";
import { gameStore } from "../game-store";

/** Opens the panel for the current interaction; false if there is none. */
export const openInteraction = (explore: ExploreStore): boolean => {
  const { interaction, phase } = gameStore.getState();

  if (!interaction || phase !== "playing") {
    return false;
  }

  explore.input.keys.clear();
  explore.input.stickX = 0;
  explore.input.stickY = 0;
  // Board first, so the pointer-lock release below is not read as a pause.
  explore.update({ phase: "board" });
  gameStore.update({ interactionOpen: true, phase: "board" });
  explore.release();
  playOneShot("ui_open");

  return true;
};

/** Closes the open panel and resumes play (call from a user gesture). */
export const closeInteraction = (explore: ExploreStore) => {
  if (gameStore.getState().phase !== "board") {
    return;
  }

  gameStore.update({ interactionOpen: false, phase: "playing" });
  playOneShot("ui_close");
  explore.play();
};
