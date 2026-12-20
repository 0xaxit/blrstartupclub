import { useGLTF } from "@react-three/drei";

import { CHARACTERS, DEFAULT_CHARACTER_ID, characterModelUrl } from "./roster";

export const CHARACTER_DRACO_PATH = "/draco/";

/** localStorage key holding the last character the player picked. */
export const CHARACTER_STORAGE_KEY = "indiranagar.character";

/** Warm the GLB cache (e.g. while the select screen is open). */
export const preloadCharacter = (characterId: string) => {
  useGLTF.preload(characterModelUrl(characterId), CHARACTER_DRACO_PATH);
};

/** The player's last pick, if it is still on the roster. */
export const storedCharacterId = (): string | null => {
  try {
    const stored = window.localStorage.getItem(CHARACTER_STORAGE_KEY);

    return CHARACTERS.some((character) => character.id === stored)
      ? stored
      : null;
  } catch {
    return null;
  }
};

let warmed = false;

/**
 * Start fetching the character the picker will open on (the last pick, else
 * the default) before Explore is entered, so the turntable rarely waits.
 * Safe to call repeatedly; only the first call does anything.
 */
export const warmPickedCharacter = () => {
  if (warmed) {
    return;
  }

  warmed = true;
  preloadCharacter(storedCharacterId() ?? DEFAULT_CHARACTER_ID);
};
