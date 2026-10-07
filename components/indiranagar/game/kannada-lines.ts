// Lines Bengaluru drivers shout when someone is in their way. Colloquial
// Bengaluru Kannada, cheeky but never abusive. The audio agent records or
// synthesises one clip per id as `shout_kn_<id>` (see audio-bus.ts); traffic
// picks a line by speaker and plays it at the vehicle's position.

export type KannadaSpeaker = "auto" | "car" | "bike" | "bus" | "any";

export interface KannadaLine {
  id: string;
  /** Kannada script, as a subtitle. */
  kannada: string;
  /** Roman transliteration, as spoken. */
  translit: string;
  english: string;
  /** Who typically says it; "any" fits every vehicle. */
  speaker: KannadaSpeaker;
}

export const KANNADA_LINES = [
  {
    english: "Hey, make way!",
    id: "side_kodi",
    kannada: "ಏ, ಸೈಡ್ ಕೊಡಿ!",
    speaker: "any",
    translit: "Ē, side kodi!",
  },
  {
    english: "Can't you see?",
    id: "kannu_kaanalva",
    kannada: "ಕಣ್ಣು ಕಾಣಲ್ವಾ?",
    speaker: "car",
    translit: "Kaṇṇu kāṇalvā?",
  },
  {
    english: "What, boss, did you say goodbye at home before stepping out?",
    id: "manelli_helbittu",
    kannada: "ಏನ್ ಗುರು, ಮನೇಲಿ ಹೇಳ್ಬಿಟ್ಟು ಬಂದಿದ್ಯಾ?",
    speaker: "auto",
    translit: "Ēn guru, manēli hēḷbiṭṭu bandidyā?",
  },
  {
    english: "Does your dad own the road?",
    id: "road_nimmappanda",
    kannada: "ರೋಡ್ ನಿಮ್ಮಪ್ಪಂದಾ?",
    speaker: "auto",
    translit: "Rōḍ nimmappandā?",
  },
  {
    english: "Go on, just go!",
    id: "hogappa_hogu",
    kannada: "ಹೋಗಪ್ಪ ಹೋಗು!",
    speaker: "bus",
    translit: "Hōgappa hōgu!",
  },
  {
    english: "Watch where you're going, sir.",
    id: "nodkond_hogi",
    kannada: "ಸ್ವಲ್ಪ ನೋಡ್ಕೊಂಡ್ ಹೋಗಿ ಸಾರ್",
    speaker: "car",
    translit: "Swalpa nōḍkoṇḍ hōgi sār",
  },
  {
    english: "Quick, quick, it's gone green!",
    id: "green_aaytu",
    kannada: "ಬೇಗ ಬೇಗ, ಗ್ರೀನ್ ಆಯ್ತು!",
    speaker: "bike",
    translit: "Bēga bēga, green āytu!",
  },
  {
    english: "Dude, what are you doing in the middle of the road?",
    id: "road_madhya",
    kannada: "ಮಗಾ, ರೋಡ್ ಮಧ್ಯ ಏನ್ ಮಾಡ್ತಿದ್ಯಾ?",
    speaker: "bike",
    translit: "Magā, rōḍ madhya ēn māḍtidyā?",
  },
  {
    english: "Hey boss, can't you hear the horn?",
    id: "horn_kelistilva",
    kannada: "ಏ ಬಾಸ್, ಹಾರ್ನ್ ಕೇಳಿಸ್ತಿಲ್ವಾ?",
    speaker: "car",
    translit: "Ē bās, hārn kēḷistilvā?",
  },
  {
    english: "Adjust a little, please.",
    id: "swalpa_adjust",
    kannada: "ಸ್ವಲ್ಪ ಅಡ್ಜಸ್ಟ್ ಮಾಡ್ಕೊಳ್ಳಿ",
    speaker: "bus",
    translit: "Swalpa adjust māḍkoḷḷi",
  },
] as const satisfies readonly KannadaLine[];

export type KannadaLineId = (typeof KANNADA_LINES)[number]["id"];

/** Lines a given vehicle kind may shout, speaker-specific ones first. */
export const linesFor = (speaker: KannadaSpeaker): readonly KannadaLine[] => [
  ...KANNADA_LINES.filter((line) => line.speaker === speaker),
  ...KANNADA_LINES.filter((line) => line.speaker === "any"),
];
