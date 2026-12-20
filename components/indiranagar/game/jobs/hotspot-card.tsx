"use client";

import type { ReactNode } from "react";
import { useId } from "react";

import hotspotData from "@/data/jobs/hotspots.json";

import { useGameState } from "../game-store";
import { AutoClose, CloseButton, GameDialog } from "./game-dialog";

interface HotspotInfo {
  name: string;
  category: string;
  blurb: string;
  order: readonly { item: string; detail: string }[];
  hours: string;
  address: string;
  phone: string | null;
  mapsUrl: string;
  website: string | null;
  sources: readonly string[];
}

const HOTSPOTS: Record<string, HotspotInfo> = hotspotData.hotspots;

// Manifest ids use hyphens ("paper-and-pie"); the data file does not.
const lookup = (id: string): HotspotInfo | undefined =>
  HOTSPOTS[id.replaceAll("-", "")];

const focusRing =
  "focus-visible:ring-marker-hotspot focus-visible:ring-2 focus-visible:outline-none";

const phoneHref = (phone: string): string => `tel:${phone.replaceAll(" ", "")}`;

const Fact = ({ label, children }: { label: string; children: ReactNode }) => (
  <div>
    <dt className="text-background/60 text-xs font-semibold tracking-widest uppercase">
      {label}
    </dt>
    <dd className="text-background mt-0.5 text-sm leading-6">{children}</dd>
  </div>
);

const Card = ({ info }: { info: HotspotInfo }) => {
  const titleId = useId();

  return (
    <GameDialog
      className="text-background m-auto max-h-[min(90dvh,44rem)] w-[min(94vw,30rem)] overflow-hidden rounded-3xl border-0 bg-transparent p-0 shadow-2xl"
      labelId={titleId}
    >
      <div className="border-muted bg-foreground flex max-h-[min(90dvh,44rem)] flex-col rounded-3xl border-4">
        <div
          aria-hidden="true"
          className="bg-background/10 flex items-center justify-between px-5 py-2 text-xs font-bold tracking-widest uppercase"
        >
          <span className="text-marker-hotspot">Local spot</span>
          <span className="text-background/60">Indiranagar</span>
        </div>
        <div className="space-y-5 overflow-y-auto p-5 outline-none">
          <header>
            <p className="text-marker-hotspot text-xs font-semibold tracking-widest uppercase">
              {info.category}
            </p>
            <h2
              className="mt-1 text-2xl font-black tracking-tight outline-none"
              data-autofocus=""
              id={titleId}
              tabIndex={-1}
            >
              {info.name}
            </h2>
            <p className="text-background/80 mt-1 text-sm leading-6">
              {info.blurb}
            </p>
          </header>

          <div className="flex flex-wrap gap-2">
            <a
              className={`bg-marker-hotspot text-foreground rounded-full px-4 py-2 text-sm font-semibold hover:brightness-110 ${focusRing}`}
              href={info.mapsUrl}
              rel="noopener noreferrer"
              target="_blank"
            >
              Open in Google Maps
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
            {info.website ? (
              <a
                className={`bg-background/10 hover:bg-background/20 rounded-full px-4 py-2 text-sm font-semibold ${focusRing}`}
                href={info.website}
                rel="noopener noreferrer"
                target="_blank"
              >
                Website
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            ) : null}
          </div>

          <section>
            <h3 className="text-background/60 mb-2 text-xs font-semibold tracking-widest uppercase">
              What to order
            </h3>
            <ul className="space-y-2">
              {info.order.map((entry) => (
                <li
                  className="bg-background/5 rounded-xl px-4 py-2.5"
                  key={entry.item}
                >
                  <span className="block font-semibold">{entry.item}</span>
                  <span className="text-background/80 block text-sm">
                    {entry.detail}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <dl className="space-y-3">
            <Fact label="Hours">{info.hours}</Fact>
            <Fact label="Address">{info.address}</Fact>
            {info.phone ? (
              <Fact label="Phone">
                <a
                  className={`underline underline-offset-2 ${focusRing}`}
                  href={phoneHref(info.phone)}
                >
                  {info.phone}
                </a>
              </Fact>
            ) : null}
          </dl>

          <details className="text-background/60 text-xs">
            <summary className={`cursor-pointer rounded ${focusRing}`}>
              Sources
            </summary>
            <ul className="mt-2 list-disc space-y-1 pl-5 break-all">
              {info.sources.map((source) => (
                <li key={source}>
                  <a
                    className={`underline ${focusRing}`}
                    href={source}
                    rel="noopener noreferrer"
                    target="_blank"
                  >
                    {source}
                  </a>
                </li>
              ))}
            </ul>
          </details>
        </div>
        <footer className="border-background/15 bg-foreground flex items-center justify-between gap-3 border-t px-5 py-3">
          <p className="text-background/60 text-xs [@media(pointer:coarse)]:hidden">
            <kbd className="bg-background/10 text-background rounded px-1.5 py-0.5 font-mono">
              E
            </kbd>{" "}
            or{" "}
            <kbd className="bg-background/10 text-background rounded px-1.5 py-0.5 font-mono">
              Esc
            </kbd>{" "}
            to go back to the street
          </p>
          <CloseButton
            className={`bg-background/10 hover:bg-background/20 rounded-full px-4 py-2 text-sm font-semibold ${focusRing}`}
          />
        </footer>
      </div>
    </GameDialog>
  );
};

// DOM overlay: card for the food hotspot in gameStore interaction
// { kind: "hotspot" } once interactionOpen is true.
export const HotspotCard = () => {
  const { interaction, interactionOpen } = useGameState();

  if (!(interactionOpen && interaction?.kind === "hotspot")) {
    return null;
  }

  const info = lookup(interaction.id);

  return info ? (
    <Card info={info} key={interaction.id} />
  ) : (
    <AutoClose key={interaction.id} />
  );
};
