"use client";

import Image from "next/image";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { useGameContext } from "../game-context";
import { useGameState } from "../game-store";
import { AutoClose, CloseButton, GameDialog } from "./game-dialog";
import { jobsResponseSchema } from "./job-schema";
import type { Job, JobCompanyId, JobRegion, JobsResponse } from "./job-types";
import {
  CAREERS_URLS,
  isArchivedJob,
  isJobCompanyId,
  NOT_LISTED,
  REGIONS,
} from "./job-types";

const LOGOS: Record<
  JobCompanyId,
  { src: string; width: number; height: number; dark?: boolean }
> = {
  chumbak: { height: 52, src: "/indiranagar/jobs/chumbak.png", width: 400 },
  devfolio: {
    dark: true,
    height: 129,
    src: "/indiranagar/jobs/devfolio.svg",
    width: 619,
  },
  kinara: { height: 44, src: "/indiranagar/jobs/kinara.svg", width: 117 },
  mokobara: { height: 26, src: "/indiranagar/jobs/mokobara.svg", width: 114 },
  pixxel: { height: 940, src: "/indiranagar/jobs/pixxel.png", width: 2471 },
  postman: { height: 40, src: "/indiranagar/jobs/postman.svg", width: 160 },
};

const REGION_LABEL: Record<JobRegion, string> = {
  bengaluru: "In Bengaluru",
  india: "Elsewhere in India",
  other: "Outside India",
};

const ALL = "all";

const dateFormat = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
});

type LoadState =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "ready"; data: JobsResponse };

// Listings survive closing and reopening the board within a session.
const sessionCache = new Map<JobCompanyId, JobsResponse>();

const useJobs = (company: JobCompanyId, attempt: number): LoadState => {
  const [state, setState] = useState<LoadState>(() => {
    const cached = sessionCache.get(company);

    return cached ? { data: cached, kind: "ready" } : { kind: "loading" };
  });

  useEffect(() => {
    if (attempt === 0 && sessionCache.has(company)) {
      return;
    }

    const controller = new AbortController();
    let ignore = false;
    setState({ kind: "loading" });

    const run = async () => {
      try {
        const response = await fetch(`/api/jobs/${company}`, {
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error("listings unavailable");
        }

        const data = jobsResponseSchema.parse(await response.json());
        sessionCache.set(company, data);

        if (!ignore) {
          setState({ data, kind: "ready" });
        }
      } catch {
        if (!ignore) {
          setState({ kind: "error" });
        }
      }
    };

    run();

    return () => {
      ignore = true;
      controller.abort();
    };
  }, [company, attempt]);

  return state;
};

const focusRing =
  "focus-visible:ring-marker-office focus-visible:ring-2 focus-visible:outline-none";

const Skeleton = () => (
  <ul aria-hidden="true" className="space-y-2">
    {[0, 1, 2, 3, 4].map((row) => (
      <li
        className="bg-background/10 h-16 animate-pulse rounded-xl"
        key={row}
      />
    ))}
  </ul>
);

const formatPosted = (iso: string | undefined): string | null => {
  if (!iso) {
    return null;
  }

  const date = new Date(iso);

  return Number.isNaN(date.getTime()) ? null : dateFormat.format(date);
};

const JobRow = ({
  archived = false,
  job,
}: {
  archived?: boolean;
  job: Job;
}) => {
  const posted = formatPosted(job.postedAt);
  const updated = formatPosted(job.updatedAt);
  const meta = [job.team, job.type].filter((part) => part !== NOT_LISTED);
  const place = job.location === NOT_LISTED ? [] : [job.location];

  if (posted) {
    place.push(`posted ${posted}`);
  } else if (updated) {
    place.push(`updated ${updated}`);
  }

  if (job.remote) {
    place.push("remote");
  }

  const content = (
    <>
      <span className="min-w-0">
        <span className="text-background block font-semibold">
          {job.title}
          {archived ? null : (
            <span className="sr-only"> (opens in a new tab)</span>
          )}
        </span>
        {meta.length > 0 ? (
          <span className="text-background/80 mt-0.5 block text-sm">
            {meta.join(" · ")}
          </span>
        ) : null}
        <span className="text-background/60 mt-1 block text-xs">
          {place.join(" · ")}
        </span>
      </span>
      {archived ? null : (
        <span
          aria-hidden="true"
          className="text-marker-office mt-1 shrink-0 text-lg transition-transform group-hover:translate-x-0.5"
        >
          ↗
        </span>
      )}
    </>
  );

  return (
    <li>
      {archived ? (
        <div className="bg-background/5 flex items-start justify-between gap-3 rounded-xl px-4 py-3">
          {content}
        </div>
      ) : (
        <a
          className={`group bg-background/5 hover:bg-background/10 flex items-start justify-between gap-3 rounded-xl px-4 py-3 transition-colors ${focusRing}`}
          href={job.url}
          rel="noopener noreferrer"
          target="_blank"
        >
          {content}
        </a>
      )}
    </li>
  );
};

const selectClass = `w-full rounded-lg border border-background/20 bg-foreground px-3 py-2 text-sm text-background ${focusRing}`;

const Filters = ({
  teams,
  regions,
  team,
  region,
  onTeam,
  onRegion,
}: {
  teams: readonly { name: string; count: number }[];
  regions: readonly { region: JobRegion; count: number }[];
  team: string;
  region: string;
  onTeam: (value: string) => void;
  onRegion: (value: string) => void;
}) => {
  const teamId = useId();
  const regionId = useId();

  return (
    <div
      className={`grid gap-3 ${teams.length > 0 ? "grid-cols-1 min-[30rem]:grid-cols-2" : "grid-cols-1"}`}
    >
      {teams.length > 0 ? (
        <div>
          <label
            className="text-background/60 mb-1 block text-xs font-medium tracking-wide uppercase"
            htmlFor={teamId}
          >
            Team
          </label>
          <select
            className={selectClass}
            id={teamId}
            onChange={(event) => onTeam(event.target.value)}
            value={team}
          >
            <option value={ALL}>All teams</option>
            {teams.map(({ name, count }) => (
              <option key={name} value={name}>
                {name} ({count})
              </option>
            ))}
          </select>
        </div>
      ) : null}
      <div>
        <label
          className="text-background/60 mb-1 block text-xs font-medium tracking-wide uppercase"
          htmlFor={regionId}
        >
          Location
        </label>
        <select
          className={selectClass}
          id={regionId}
          onChange={(event) => onRegion(event.target.value)}
          value={region}
        >
          <option value={ALL}>Anywhere</option>
          {regions.map(({ region: value, count }) => (
            <option key={value} value={value}>
              {REGION_LABEL[value]} ({count})
            </option>
          ))}
        </select>
      </div>
    </div>
  );
};

const CareersLink = ({ href, name }: { href: string; name: string }) => (
  <a
    className={`bg-marker-office text-foreground inline-block rounded-full px-4 py-2 text-sm font-semibold hover:brightness-110 ${focusRing}`}
    href={href}
    rel="noopener noreferrer"
    target="_blank"
  >
    Open {name} careers page
    <span className="sr-only"> (opens in a new tab)</span>
  </a>
);

const groupByRegion = (jobs: readonly Job[]) => {
  const groups: { region: JobRegion; jobs: Job[] }[] = [];

  for (const job of jobs) {
    const last = groups.at(-1);

    if (last?.region === job.region) {
      last.jobs.push(job);
    } else {
      groups.push({ jobs: [job], region: job.region });
    }
  }

  return groups;
};

const countBy = <Key extends string>(
  jobs: readonly Job[],
  keyOf: (job: Job) => Key
): Map<Key, number> => {
  const counts = new Map<Key, number>();

  for (const job of jobs) {
    const key = keyOf(job);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }

  return counts;
};

const NoFeedPanel = ({ data }: { data: JobsResponse }) => (
  <div className="bg-background/5 space-y-4 rounded-xl p-5">
    <p className="text-background font-semibold">
      {data.name}&rsquo;s openings can&rsquo;t be shown here.
    </p>
    <p className="text-background/80 text-sm leading-6">
      {data.note} This says nothing about whether they are hiring.
    </p>
    <CareersLink href={data.careersUrl} name={data.name} />
  </div>
);

const Archive = ({ jobs, name }: { jobs: readonly Job[]; name: string }) => (
  <details className="bg-background/5 rounded-xl">
    <summary
      className={`text-background/80 cursor-pointer rounded-xl px-4 py-3 text-sm font-semibold ${focusRing}`}
    >
      {jobs.length} older {jobs.length === 1 ? "listing" : "listings"} from{" "}
      {name}&rsquo;s portal (over a year old, probably closed)
    </summary>
    <ul className="space-y-2 p-2">
      {jobs.map((job) => (
        <JobRow archived job={job} key={job.id} />
      ))}
    </ul>
  </details>
);

const Listings = ({ data }: { data: JobsResponse }) => {
  const { recent, archived } = useMemo(() => {
    const old: Job[] = [];
    const fresh: Job[] = [];

    for (const job of data.jobs) {
      (isArchivedJob(job) ? old : fresh).push(job);
    }

    return { archived: old, recent: fresh };
  }, [data.jobs]);

  // These are offices in Bengaluru, so start there when they have roles.
  const hasBengaluru = recent.some((job) => job.region === "bengaluru");
  const [team, setTeam] = useState(ALL);

  const [region, setRegion] = useState<string>(
    hasBengaluru ? "bengaluru" : ALL
  );

  // Each filter's options reflect the other, so a pick never yields nothing.
  const teams = useMemo(() => {
    const inRegion = recent.filter(
      (job) => region === ALL || job.region === region
    );

    const counts = countBy(inRegion, (job) => job.team);
    counts.delete(NOT_LISTED);

    return [...counts]
      .map(([name, count]) => ({ count, name }))
      .toSorted((x, y) => x.name.localeCompare(y.name));
  }, [recent, region]);

  const regions = useMemo(() => {
    const inTeam = recent.filter((job) => team === ALL || job.team === team);
    const counts = countBy(inTeam, (job) => job.region);
    const present: { region: JobRegion; count: number }[] = [];

    for (const value of REGIONS) {
      const count = counts.get(value);

      if (count) {
        present.push({ count, region: value });
      }
    }

    return present;
  }, [recent, team]);

  const activeTeam = teams.some((entry) => entry.name === team) ? team : ALL;

  const visible = recent.filter(
    (job) =>
      (activeTeam === ALL || job.team === activeTeam) &&
      (region === ALL || job.region === region)
  );

  if (data.status === "no-feed") {
    return <NoFeedPanel data={data} />;
  }

  if (recent.length === 0) {
    return (
      <div className="space-y-4">
        <div className="bg-background/5 space-y-4 rounded-xl p-5">
          <p className="text-background font-semibold">
            {archived.length > 0
              ? "No recent openings listed."
              : "No open roles listed right now."}
          </p>
          {data.note ? (
            <p className="text-background/80 text-sm leading-6">{data.note}</p>
          ) : null}
          <CareersLink href={data.careersUrl} name={data.name} />
        </div>
        {archived.length > 0 ? (
          <Archive jobs={archived} name={data.name} />
        ) : null}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {data.note ? (
        <p className="bg-background/5 text-background/80 rounded-lg px-3 py-2 text-xs leading-5">
          {data.note}
        </p>
      ) : null}
      <div className="bg-foreground sticky -top-5 z-10 -mx-5 space-y-2 px-5 pt-5 pb-2">
        <Filters
          onRegion={setRegion}
          onTeam={setTeam}
          region={region}
          regions={regions}
          team={activeTeam}
          teams={teams}
        />
        <p aria-live="polite" className="text-background/60 text-xs">
          Showing {visible.length} of {recent.length} openings
        </p>
      </div>
      {visible.length === 0 ? (
        <p className="bg-background/5 text-background/80 rounded-xl p-4 text-sm">
          Nothing matches those filters. Try another team or location.
        </p>
      ) : (
        groupByRegion(visible).map((group) => (
          <section key={group.region}>
            <h3 className="text-background/60 mb-2 text-xs font-semibold tracking-widest uppercase">
              {REGION_LABEL[group.region]}
            </h3>
            <ul className="space-y-2">
              {group.jobs.map((job) => (
                <JobRow job={job} key={job.id} />
              ))}
            </ul>
          </section>
        ))
      )}
      {archived.length > 0 ? (
        <Archive jobs={archived} name={data.name} />
      ) : null}
    </div>
  );
};

const statusText = (data: JobsResponse): string => {
  if (data.status === "no-feed") {
    return "Live listings unavailable here";
  }

  const current = data.jobs.filter((job) => !isArchivedJob(job)).length;
  const noun = current === 1 ? "opening" : "openings";
  const when = formatPosted(data.fetchedAt) ?? "";

  if (data.status === "historical") {
    return `Historical listings · 0 current openings · via ${data.source}`;
  }

  if (data.stale) {
    return `Possibly outdated · ${current} ${noun} · via ${data.source}`;
  }

  if (data.status === "live") {
    return `Live · ${current} ${noun} · via ${data.source}`;
  }

  return `Saved copy from ${when} · ${current} ${noun} · via ${data.source}`;
};

const Header = ({
  company,
  name,
  tagline,
  state,
  titleId,
}: {
  company: JobCompanyId;
  name: string;
  tagline: string;
  state: LoadState;
  titleId: string;
}) => {
  const logo = LOGOS[company];

  const isLive =
    state.kind === "ready" && state.data.status === "live" && !state.data.stale;

  return (
    <header className="flex flex-col gap-3 min-[30rem]:flex-row min-[30rem]:items-center min-[30rem]:gap-4">
      <div
        className={`flex h-14 w-32 shrink-0 items-center justify-center rounded-xl p-2.5 ${logo.dark ? "bg-foreground ring-background/20 ring-1" : "bg-background"}`}
      >
        <Image
          alt={`${name} logo`}
          className="max-h-full w-auto object-contain"
          height={logo.height}
          src={logo.src}
          unoptimized
          width={logo.width}
        />
      </div>
      <div className="min-w-0">
        <h2
          className="text-background text-xl leading-tight font-black tracking-tight outline-none"
          data-autofocus=""
          id={titleId}
          tabIndex={-1}
        >
          {name} careers
        </h2>
        <p className="text-background/80 text-sm">{tagline}</p>
        <p
          aria-live="polite"
          className="text-marker-office mt-0.5 flex items-start gap-1.5 text-xs font-medium"
        >
          <span
            aria-hidden="true"
            className={`mt-1 inline-block size-2 shrink-0 rounded-full ${isLive ? "bg-marker-hotspot" : "bg-muted"}`}
          />
          {state.kind === "loading" ? "Checking their careers site…" : null}
          {state.kind === "error" ? "Could not load listings" : null}
          {state.kind === "ready" ? statusText(state.data) : null}
        </p>
      </div>
    </header>
  );
};

const BoardBody = ({
  company,
  name,
  tagline,
}: {
  company: JobCompanyId;
  name: string;
  tagline: string;
}) => {
  const titleId = useId();
  const [attempt, setAttempt] = useState(0);
  const state = useJobs(company, attempt);
  const headingRef = useRef<HTMLDivElement>(null);

  // Retrying unmounts the button that held focus; put it on the panel body
  // so keyboard and screen reader users stay inside the dialog.
  const retry = () => {
    setAttempt((value) => value + 1);
    headingRef.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
  };

  return (
    <GameDialog
      className="text-background m-auto max-h-[min(88dvh,50rem)] w-[min(94vw,40rem)] overflow-hidden rounded-3xl border-0 bg-transparent p-0 shadow-2xl"
      labelId={titleId}
    >
      <div className="border-muted bg-foreground flex h-[min(88dvh,46rem)] flex-col rounded-3xl border-4">
        <div
          aria-hidden="true"
          className="bg-background/10 flex items-center justify-between px-5 py-2 text-xs font-bold tracking-widest uppercase"
        >
          <span className="text-marker-office">Job board</span>
          <span className="text-background/60">Indiranagar</span>
        </div>
        <div
          className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5"
          ref={headingRef}
        >
          <Header
            company={company}
            name={name}
            state={state}
            tagline={tagline}
            titleId={titleId}
          />
          {state.kind === "loading" ? <Skeleton /> : null}
          {state.kind === "error" ? (
            <div
              className="bg-background/5 space-y-3 rounded-xl p-5"
              role="alert"
            >
              <p className="font-semibold">
                We could not reach the listings just now.
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  className={`bg-background/10 hover:bg-background/20 rounded-full px-4 py-2 text-sm font-semibold ${focusRing}`}
                  onClick={retry}
                  type="button"
                >
                  Try again
                </button>
                <CareersLink href={CAREERS_URLS[company]} name={name} />
              </div>
            </div>
          ) : null}
          {state.kind === "ready" ? <Listings data={state.data} /> : null}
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

// DOM overlay: live job listings for the office in gameStore interaction
// { kind: "office" } once interactionOpen is true (data: app/api/jobs/**).
export const JobBoard = () => {
  const { interaction, interactionOpen } = useGameState();
  const { interactables } = useGameContext();

  if (!(interactionOpen && interaction?.kind === "office")) {
    return null;
  }

  if (!isJobCompanyId(interaction.id)) {
    return <AutoClose key={interaction.id} />;
  }

  const office = interactables.find(
    (item) => item.kind === "office" && item.id === interaction.id
  );

  return (
    <BoardBody
      company={interaction.id}
      key={interaction.id}
      name={office?.name ?? interaction.id}
      tagline={office?.tagline ?? ""}
    />
  );
};
