import { useGLTF } from "@react-three/drei";

import { characterModelUrl } from "./roster";

export const CHARACTER_DRACO_PATH = "/draco/";

/** Warm the GLB cache (e.g. while the select screen is open). */
export const preloadCharacter = (characterId: string) => {
  useGLTF.preload(characterModelUrl(characterId), CHARACTER_DRACO_PATH);
};
