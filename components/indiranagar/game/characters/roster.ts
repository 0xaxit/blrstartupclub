// Playable characters. Models are built on m071 by blender/characters/build.py
// (MakeHuman CC0 bodies) or blender/characters2/build2.py (AI-generated mesh,
// provider rig renamed to the same bone names), both with the shared CMU
// mocap clips, and installed to public/indiranagar/characters/<id>.glb with a
// <id>.webp portrait.

import { assetUrl } from "../../asset-url";

export interface CharacterInfo {
  id: string;
  name: string;
  /** One-line bio for the select screen. */
  blurb: string;
  /** Short role tag shown above the name. */
  role: string;
  /** Accent colour for the select card and fallback capsule. */
  colour: string;
  /** Kept for the capsule fallback while the GLB loads. */
  heightMetres: number;
}

export const CHARACTER_MODEL_DIR = assetUrl("/indiranagar/characters");

export const characterModelUrl = (id: string): string =>
  `${CHARACTER_MODEL_DIR}/${id}.glb`;

export const characterPortraitUrl = (id: string): string =>
  `${CHARACTER_MODEL_DIR}/${id}.webp`;

export const CHARACTERS: readonly CharacterInfo[] = [
  {
    blurb:
      "Ships on Friday, demos on Saturday. Oversized Devfolio hoodie, AirPods in, laptop always slung.",
    colour: "#3770ff",
    heightMetres: 1.72,
    id: "techie",
    name: "Arjun",
    role: "Startup techie",
  },
  {
    blurb:
      "Runs the quarterly review from the Metro. Striped trousers, heels, tote and the ID lanyard.",
    colour: "#c2566b",
    heightMetres: 1.68,
    id: "corporate",
    name: "Priya",
    role: "Corporate lead",
  },
  {
    blurb:
      "Final-year, first in line at every gig on 12th Main. Block-print kurti, jhumkas, glass of red.",
    colour: "#d59a2c",
    heightMetres: 1.66,
    id: "collegegirl",
    name: "Meera",
    role: "College student",
  },
  {
    blurb:
      "Attendance shortage, zero regrets. Backpack on both shoulders and a cold Kingfisher in hand.",
    colour: "#2f8f4a",
    heightMetres: 1.72,
    id: "collegeguy",
    name: "Karthik",
    role: "College student",
  },
  {
    blurb:
      "Knows every shortcut from Defence Colony to Domlur. Orange Swiggy tee, insulated bag, always on time.",
    colour: "#fc8019",
    heightMetres: 1.7,
    id: "swiggy",
    name: "Manju",
    role: "Swiggy delivery partner",
  },
  {
    blurb:
      "Has walked 100 Feet Road since it was a mud track. Mundu, half-sleeve shirt, steel tumbler of filter coffee.",
    colour: "#b08a3e",
    heightMetres: 1.68,
    id: "uncle",
    name: "Ramesh Uncle",
    role: "Bengaluru uncle",
  },
];

export const DEFAULT_CHARACTER_ID = "techie";

export const characterById = (id: string | null): CharacterInfo =>
  CHARACTERS.find((character) => character.id === id) ?? CHARACTERS[0];
