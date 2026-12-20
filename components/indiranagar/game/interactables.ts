// Everything the player can walk up to and open: the six offices (job
// boards) and the food hotspots. Built once from the manifest (+ the
// collision world's plot entrances when loaded). Readers must tolerate an
// empty hotspot list: older manifests have none.

import type { CollisionWorld } from "../explore-colliders";
import type { Manifest } from "../manifest";
import type { InteractionKind } from "./game-store";

export interface Interactable {
  id: string;
  kind: InteractionKind;
  name: string;
  tagline: string;
  /** Building anchor, world metres (x east, z = -north). */
  position: { x: number; z: number };
  /** Door / counter point the player stands at. */
  entrance: { x: number; z: number };
  /** Interaction radius around `entrance`, metres. */
  radius: number;
}

export const OFFICE_RADIUS = 12;
export const HOTSPOT_RADIUS = 8;

export const buildInteractables = (
  manifest: Manifest,
  world: CollisionWorld | null
): Interactable[] => {
  const offices = manifest.landmarks.map((landmark): Interactable => {
    const plot = world?.landmarks.find(({ id }) => id === landmark.id);
    const [ex, ez] = plot?.entrance ?? [landmark.x, landmark.z];

    return {
      entrance: { x: ex, z: ez },
      id: landmark.id,
      kind: "office",
      name: landmark.name,
      position: { x: landmark.x, z: landmark.z },
      radius: OFFICE_RADIUS,
      tagline: landmark.tagline,
    };
  });

  const hotspots = manifest.hotspots.map((hotspot): Interactable => {
    const [ex, ez] = hotspot.entrance ?? [hotspot.x, hotspot.z];

    return {
      entrance: { x: ex, z: ez },
      id: hotspot.id,
      kind: "hotspot",
      name: hotspot.name,
      position: { x: hotspot.x, z: hotspot.z },
      radius: hotspot.radius ?? HOTSPOT_RADIUS,
      tagline: hotspot.tagline,
    };
  });

  return [...offices, ...hotspots];
};

/** Closest interactable whose radius contains (x, z), or null. */
export const interactableAt = (
  interactables: readonly Interactable[],
  x: number,
  z: number
): Interactable | null => {
  let best: Interactable | null = null;
  let bestDistance = Number.POSITIVE_INFINITY;

  for (const item of interactables) {
    const distance = Math.hypot(x - item.entrance.x, z - item.entrance.z);

    if (distance <= item.radius && distance < bestDistance) {
      best = item;
      bestDistance = distance;
    }
  }

  return best;
};
