"use client";

import { useEffect } from "react";

import { useExploreState } from "../../explore-store";
import { useGameContext } from "../game-context";
import { useGameState } from "../game-store";
import type { Interactable } from "../interactables";
import { openInteraction } from "../player/interaction";
import { clearSubtitle, useSubtitle } from "./subtitles";

// Game HUD over the canvas in Explore: the GTA-style help box ("Press E to
// view jobs at Devfolio") and the subtitle line for Kannada shouts. On
// touch the prompt sits above the jump button, clear of the character. The
// minimap, street name and pause/teleport cards live in explore-hud.tsx.

const promptFor = (item: Interactable) =>
  item.kind === "office"
    ? { accent: "text-marker-office", action: "to view jobs at" }
    : { accent: "text-marker-hotspot", action: "to enter" };

const InteractPrompt = ({ item }: { item: Interactable }) => {
  const { explore } = useGameContext();
  const { action, accent } = promptFor(item);
  const { touch } = explore;

  return (
    <div
      aria-live="polite"
      className={`absolute z-30 ${
        touch
          ? "right-3 bottom-[13rem] max-w-[min(15rem,calc(100%-1.5rem))]"
          : "right-5 bottom-[7rem] max-w-[min(19rem,calc(100%-2.5rem))]"
      }`}
    >
      <button
        className="flex w-full items-center gap-3 rounded-md bg-black/70 px-3 py-2 text-left text-sm leading-5 text-white shadow-lg ring-1 ring-white/10 backdrop-blur-sm transition-colors hover:bg-black/85 focus-visible:ring-2 focus-visible:ring-white focus-visible:outline-none"
        onClick={() => openInteraction(explore)}
        type="button"
      >
        {touch ? (
          <span>
            Tap {action}{" "}
            <span className={`font-bold ${accent}`}>{item.name}</span>
          </span>
        ) : (
          <span>
            Press{" "}
            <kbd className="mx-0.5 inline-flex size-6 items-center justify-center rounded bg-white font-mono text-xs font-bold text-black">
              E
            </kbd>{" "}
            {action} <span className={`font-bold ${accent}`}>{item.name}</span>
          </span>
        )}
      </button>
      {item.tagline ? (
        <p className="mt-1 truncate rounded-md bg-black/60 px-3 py-1 text-xs text-white/75">
          {item.tagline}
        </p>
      ) : null}
    </div>
  );
};

const SubtitleLine = ({ touch }: { touch: boolean }) => {
  const subtitle = useSubtitle();
  useEffect(() => clearSubtitle, []);

  return (
    <div
      aria-live="polite"
      className={`pointer-events-none absolute left-1/2 z-30 w-[min(40rem,calc(100%-2rem))] -translate-x-1/2 text-center ${
        touch ? "top-[17rem]" : "bottom-24"
      }`}
    >
      {subtitle ? (
        <p className="inline-block rounded-md bg-black/70 px-4 py-2 text-white shadow-lg">
          {subtitle.speaker ? (
            <span className="text-marker-office mr-2 text-xs font-semibold tracking-wide uppercase">
              {subtitle.speaker}
            </span>
          ) : null}
          <span className="text-lg font-semibold" lang="kn">
            {subtitle.kannada}
          </span>
          <span className="block text-sm text-white/80">
            {subtitle.english}
          </span>
        </p>
      ) : null}
    </div>
  );
};

export const GameHud = () => {
  const { explore, interactables } = useGameContext();
  const { interaction, phase } = useGameState();
  const explorePhase = useExploreState(explore).phase;

  const item =
    interaction && phase === "playing" && explorePhase === "playing"
      ? (interactables.find(({ id }) => id === interaction.id) ?? null)
      : null;

  return (
    <>
      {item ? <InteractPrompt item={item} /> : null}
      <SubtitleLine touch={explore.touch} />
    </>
  );
};
