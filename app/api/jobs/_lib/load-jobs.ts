import { readFile } from "node:fs/promises";
import path from "node:path";

import { jobsResponseSchema } from "@/components/indiranagar/game/jobs/job-schema";
import type {
  Job,
  JobCompanyId,
  JobsResponse,
} from "@/components/indiranagar/game/jobs/job-types";
import {
  CAREERS_URLS,
  isArchivedJob,
  sortJobs,
} from "@/components/indiranagar/game/jobs/job-types";

import type { Fetched } from "./fetchers";
import { FETCHERS, HAS_FEED } from "./fetchers";

const CACHE_TTL_MS = 60 * 60 * 1000;

// A saved copy is retried sooner than a live answer, but not on every open.
const SNAPSHOT_TTL_MS = 10 * 60 * 1000;
const MS_PER_DAY = 24 * 60 * 60 * 1000;

// Newest listing older than this: the roles may well be closed.
const STALE_LISTING_DAYS = 180;

// A saved copy older than this is flagged as possibly out of date.
const STALE_SNAPSHOT_DAYS = 30;
const MIN_PARSED_SHARE = 0.5;
const BLOCKED = /\b(?:401|403|429)\b/u;

interface CompanyMeta {
  name: string;
  source: string;
}

const COMPANIES: Record<JobCompanyId, CompanyMeta> = {
  chumbak: {
    name: "Chumbak",
    source: "Chumbak careers page",
  },
  devfolio: {
    name: "Devfolio",
    source: "Devfolio careers (Notion)",
  },
  kinara: {
    name: "Kinara Capital",
    source: "Kinara careers portal",
  },
  mokobara: {
    name: "Mokobara",
    source: "Mokobara talent portal",
  },
  pixxel: {
    name: "Pixxel",
    source: "Darwinbox",
  },
  postman: {
    name: "Postman",
    source: "Postman careers (Workday)",
  },
};

const cache = new Map<JobCompanyId, { at: number; value: JobsResponse }>();
const inflight = new Map<JobCompanyId, Promise<JobsResponse>>();

const readSnapshot = async (
  company: JobCompanyId
): Promise<JobsResponse | null> => {
  try {
    const file = path.join(process.cwd(), "data", "jobs", `${company}.json`);

    const parsed = jobsResponseSchema.parse(
      JSON.parse(await readFile(file, "utf-8"))
    );

    return {
      ...parsed,
      careersUrl: CAREERS_URLS[company],
      jobs: sortJobs(parsed.jobs),
      status: "snapshot",
    };
  } catch {
    return null;
  }
};

const NO_FEED_NOTE =
  "No public job feed could be read for this company. Check its careers page for the latest hiring information.";

const dayOf = (iso: string): string => iso.slice(0, 10);

const newestDate = (jobs: readonly Job[]): string | undefined => {
  let newest: string | undefined;

  for (const job of jobs) {
    const date = job.postedAt ?? job.updatedAt;

    if (date && (newest === undefined || date > newest)) {
      newest = date;
    }
  }

  return newest;
};

const ageInDays = (iso: string): number =>
  (Date.now() - new Date(iso).getTime()) / MS_PER_DAY;

/** Flags listings whose newest entry is old, with a plain-language note. */
const withStaleness = (value: JobsResponse): JobsResponse => {
  const historical =
    value.jobs.length > 0 && value.jobs.every((job) => isArchivedJob(job));

  const newest = newestDate(value.jobs);

  const listingsOld =
    newest !== undefined && ageInDays(newest) > STALE_LISTING_DAYS;

  const copyOld =
    value.status === "snapshot" &&
    ageInDays(value.fetchedAt) > STALE_SNAPSHOT_DAYS;

  if (!(listingsOld || copyOld || historical)) {
    return value;
  }

  const parts: string[] = [];

  if (value.note) {
    parts.push(value.note);
  }

  if (historical && newest) {
    parts.push(
      `All listings are more than a year old (newest: ${dayOf(newest)}). They are shown only as history; check ${value.name}'s careers page for current roles.`
    );
  } else if (listingsOld && newest) {
    parts.push(
      `The newest of these listings is from ${dayOf(newest)}, so some roles may already be closed. Check ${value.name}'s own careers page before applying.`
    );
  } else {
    parts.push(
      "This copy is more than a month old and may be out of date. Check the careers page for the latest."
    );
  }

  return {
    ...value,
    note: parts.join(" "),
    stale: true,
    status: historical ? "historical" : value.status,
  };
};

const snapshotNote = (
  name: string,
  reason: string,
  fetchedAt: string,
  original: string | undefined
): string => {
  const copy = `Showing a copy saved on ${dayOf(fetchedAt)}; the careers page has the latest.`;

  const why = BLOCKED.test(reason)
    ? `${name}'s careers site refuses automated requests, so the live list could not be read.`
    : `${name}'s careers site could not be read just now.`;

  // Keep what the saved copy itself explains (for example "all roles paused").
  return [original, why, copy].filter(Boolean).join(" ");
};

class EmptyFeedError extends Error {
  override name = "EmptyFeedError";
}

/** Throws when the feed answered but the result looks like format drift. */
const assertPlausible = ({ jobs, rawCount, expectEmpty }: Fetched): void => {
  if (rawCount > 0 && jobs.length < rawCount * MIN_PARSED_SHARE) {
    throw new Error(`only ${jobs.length} of ${rawCount} rows parsed`);
  }

  if (jobs.length === 0 && !expectEmpty) {
    throw new EmptyFeedError("feed returned no usable rows");
  }
};

const fromSource = async (company: JobCompanyId): Promise<JobsResponse> => {
  const meta = COMPANIES[company];
  const base = { ...meta, careersUrl: CAREERS_URLS[company], company };

  if (!HAS_FEED[company]) {
    return {
      ...base,
      fetchedAt: new Date().toISOString(),
      jobs: [],
      note: NO_FEED_NOTE,
      status: "no-feed",
    };
  }

  let live: JobsResponse | null = null;

  try {
    const fetched = await FETCHERS[company]();
    assertPlausible(fetched);

    return withStaleness({
      ...base,
      fetchedAt: new Date().toISOString(),
      jobs: sortJobs(fetched.jobs),
      note: fetched.note,
      status: "live",
    });
  } catch (error) {
    const snapshot = await readSnapshot(company);

    if (snapshot) {
      return withStaleness({
        ...snapshot,
        note: snapshotNote(
          meta.name,
          error instanceof Error ? error.message : "",
          snapshot.fetchedAt,
          snapshot.note
        ),
      });
    }

    if (!(error instanceof EmptyFeedError)) {
      throw error;
    }

    live = {
      ...base,
      fetchedAt: new Date().toISOString(),
      jobs: [],
      status: "live",
    };
  }

  return live;
};

const ttlFor = (value: JobsResponse): number =>
  value.status === "snapshot" ? SNAPSHOT_TTL_MS : CACHE_TTL_MS;

export const loadJobs = (
  company: JobCompanyId,
  fresh: boolean
): Promise<JobsResponse> => {
  const hit = cache.get(company);

  if (!fresh && hit && Date.now() - hit.at < ttlFor(hit.value)) {
    return Promise.resolve(hit.value);
  }

  // Concurrent opens share one upstream request.
  const pending = inflight.get(company);

  if (pending) {
    return pending;
  }

  const run = (async () => {
    try {
      const value = await fromSource(company);
      cache.set(company, { at: Date.now(), value });

      return value;
    } finally {
      inflight.delete(company);
    }
  })();

  inflight.set(company, run);

  return run;
};
