"use client";

import { useEffect, useRef } from "react";

import { LogoChip } from "./logo-chip";
import type { MapItem } from "./map-items";
import { useOfficeJobs } from "./use-office-jobs";
import type { OfficeJobs } from "./use-office-jobs";

const focusRing =
  "focus-visible:ring-ochre focus-visible:ring-2 focus-visible:outline-none";

const JobsRow = ({ jobs }: { jobs: OfficeJobs }) => {
  let text = "Checking open roles…";

  if (jobs.status === "unavailable") {
    text = "Open roles unavailable right now";
  } else if (jobs.status === "ready") {
    const { count, bengaluru } = jobs;
    const roles = count === 1 ? "1 open role" : `${count} open roles`;
    text = bengaluru > 0 ? `${roles} · ${bengaluru} in Bengaluru` : roles;
  }

  return (
    <p
      aria-live="polite"
      className="bg-foreground/5 mt-3 flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold"
    >
      <span
        aria-hidden="true"
        className="bg-marker-office size-2.5 rounded-full"
      />
      {text}
      {jobs.status === "ready" ? (
        <a
          className={`text-muted hover:text-foreground ml-auto text-xs font-medium underline underline-offset-4 ${focusRing}`}
          href={jobs.careersUrl}
          rel="noopener noreferrer"
          target="_blank"
        >
          Careers
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
      ) : null}
    </p>
  );
};

const OrderList = ({ order }: { order: MapItem["order"] }) =>
  order.length > 0 ? (
    <section className="mt-3">
      <h3 className="text-muted text-xs font-semibold tracking-widest uppercase">
        What to order
      </h3>
      <ul className="mt-1.5 flex flex-col gap-1">
        {order.map(({ item, detail }) => (
          <li className="bg-foreground/5 rounded-xl px-3 py-1.5" key={item}>
            <span className="block text-sm font-semibold">{item}</span>
            <span className="text-muted block text-xs leading-4">{detail}</span>
          </li>
        ))}
      </ul>
    </section>
  ) : null;

interface InfoCardProps {
  item: MapItem;
  onClose: () => void;
  onVisit: (id: string) => void;
  onViewRender: () => void;
}

const Body = ({ item }: { item: MapItem }) => {
  const jobs = useOfficeJobs(item.jobsId);

  return (
    <>
      {jobs ? <JobsRow jobs={jobs} /> : null}
      <OrderList order={item.order} />
    </>
  );
};

/** Clash-of-Clans style card for the selected office / food spot. */
export const InfoCard = ({
  item,
  onClose,
  onVisit,
  onViewRender,
}: InfoCardProps) => {
  const titleRef = useRef<HTMLHeadingElement>(null);
  const isOffice = item.kind === "office";
  const accent = isOffice ? "bg-marker-office" : "bg-marker-hotspot";

  // Keep the heading the first stop for screen readers when the card changes.
  useEffect(() => {
    titleRef.current?.setAttribute("tabindex", "-1");
  }, [item.id]);

  return (
    <section
      aria-labelledby="map-card-title"
      className="bg-background text-foreground border-foreground/80 absolute inset-x-3 bottom-[3.75rem] z-[31] max-h-[58dvh] overflow-y-auto rounded-3xl border-4 shadow-2xl sm:inset-x-auto sm:bottom-6 sm:left-1/2 sm:max-h-[70dvh] sm:w-[26rem] sm:-translate-x-1/2"
      key={item.id}
    >
      <div
        className={`${accent} text-foreground flex items-center justify-between px-4 py-1.5 text-xs font-black tracking-widest uppercase`}
      >
        <span>
          {isOffice ? "Startup office" : item.category || "Local spot"}
        </span>
        <button
          aria-label="Close"
          className={`hover:bg-foreground/10 -mr-2 flex size-7 items-center justify-center rounded-full text-base leading-none ${focusRing}`}
          onClick={onClose}
          type="button"
        >
          <span aria-hidden="true">✕</span>
        </button>
      </div>
      <div className="p-4">
        <div className="flex items-center gap-3">
          <LogoChip item={item} size="lg" />
          <div className="min-w-0">
            <h2
              className="text-xl leading-6 font-black tracking-tight outline-none"
              id="map-card-title"
              ref={titleRef}
            >
              {item.name}
            </h2>
            {item.tagline ? (
              <p className="text-muted mt-0.5 text-sm leading-5">
                {item.tagline}
              </p>
            ) : null}
          </div>
        </div>
        <Body item={item} />
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            className={`bg-foreground text-background hover:bg-foreground/85 flex-1 rounded-full px-4 py-2.5 text-sm font-bold whitespace-nowrap ${focusRing}`}
            onClick={() => onVisit(item.id)}
            type="button"
          >
            Visit in Explore
          </button>
          <button
            className={`bg-chip-hover hover:bg-foreground/15 rounded-full px-4 py-2.5 text-sm font-bold whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-40 ${focusRing}`}
            disabled={!item.render}
            onClick={onViewRender}
            title={item.render ? undefined : "No Cycles render yet"}
            type="button"
          >
            View render
          </button>
        </div>
      </div>
    </section>
  );
};
