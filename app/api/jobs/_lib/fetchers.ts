// Live fetchers, one per company. Each parses the remote payload with zod at
// the boundary and returns normalised jobs, or throws. Findings per company
// are recorded in data/jobs/sources.json.

import { z } from "zod";

import type {
  Job,
  JobCompanyId,
} from "@/components/indiranagar/game/jobs/job-types";
import {
  NOT_LISTED,
  regionOf,
} from "@/components/indiranagar/game/jobs/job-types";

const FETCH_TIMEOUT_MS = 5000;
const MS_PER_SECOND = 1000;

const BROWSER_UA =
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36";

export interface Fetched {
  jobs: Job[];
  note?: string;
  /** Rows the source returned before validation; used to spot format drift. */
  rawCount: number;
  /** True when zero jobs is a deliberate, explained answer. */
  expectEmpty?: boolean;
}

type Fetcher = () => Promise<Fetched>;

const requestJson = async (url: string, init: RequestInit = {}) => {
  const response = await fetch(url, {
    ...init,
    cache: "no-store",
    headers: { "user-agent": BROWSER_UA, ...init.headers },
    signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
  });

  if (!response.ok) {
    throw new Error(`${url} answered ${response.status}`);
  }

  return response.json();
};

const REMOTE = /\bremote\b/iu;

const makeJob = (
  partial: Omit<Job, "region" | "remote"> & { remote?: boolean }
): Job => ({
  ...partial,
  region: regionOf(partial.location),
  remote: partial.remote ?? REMOTE.test(partial.location),
});

/** An ISO string for a parseable date, otherwise undefined. */
const isoDate = (value: string | number | undefined): string | undefined => {
  if (value === undefined) {
    return undefined;
  }

  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
};

/** Parses each row on its own so one odd row never drops the whole list. */
const parseRows = <Row>(
  schema: z.ZodType<Row>,
  rows: readonly unknown[]
): Row[] => {
  const parsed: Row[] = [];

  for (const row of rows) {
    const result = schema.safeParse(row);

    if (result.success) {
      parsed.push(result.data);
    }
  }

  return parsed;
};

const text = z.string().trim();

/**
 * Postman's feed turns Workday's "Posted N days ago" into a timestamp with a
 * fixed late-evening UTC time, which reads a day late in IST. Only the day is
 * meaningful, so pin it to midday UTC (the same calendar day in every
 * timezone from UTC-11 to UTC+11).
 */
const postedDay = (value: string | undefined): string | undefined => {
  const iso = isoDate(value);

  return iso ? `${iso.slice(0, 10)}T12:00:00.000Z` : undefined;
};

const SALES_TITLE = /\bsales\b/iu;
const OPERATIONS_TITLE = /\b(?:operations|warehouse|supply chain)\b/iu;

/** The portal's list call has no department; the title names it plainly. */
const fosterTeam = (title: string): string => {
  if (SALES_TITLE.test(title)) {
    return "Sales";
  }

  return OPERATIONS_TITLE.test(title) ? "Operations" : NOT_LISTED;
};

// Postman: public JSON feed behind careers/open-positions (Workday urls).
const postmanFeed = z.object({ jobs: z.array(z.unknown()) });

const postmanRow = z.object({
  department: text.optional(),
  id: text.optional(),
  location: text.optional(),
  title: text.min(1),
  updated_at: z.string().optional(),
  url: z.url(),
});

const postman: Fetcher = async () => {
  const feed = postmanFeed.parse(
    await requestJson(
      "https://www.postman.com/_mk-www-next/api-cache/careers-jobs.json"
    )
  );

  return {
    jobs: parseRows(postmanRow, feed.jobs).map((row) =>
      makeJob({
        id: row.id || row.url,
        location: row.location || NOT_LISTED,
        postedAt: postedDay(row.updated_at),
        team: row.department || NOT_LISTED,
        title: row.title,
        type: NOT_LISTED,
        url: row.url,
      })
    ),
    rawCount: feed.jobs.length,
  };
};

// Pixxel: Darwinbox. Cloudflare usually rejects non-browser clients (403), in
// which case the caller falls back to the snapshot.
const PIXXEL_BASE = "https://pixxel.darwinbox.in/ms/candidate";

const pixxelFeed = z.object({
  message: z.object({ jobs: z.array(z.unknown()) }),
});

const pixxelRow = z.object({
  created_on: z.string().optional(),
  department: text.optional(),
  emp_type: text.optional(),
  id: text.min(1),
  job_posting_on: z.number().optional(),
  officelocation_show_arr: text.optional(),
  title: text.min(1),
});

const pixxel: Fetcher = async () => {
  const feed = pixxelFeed.parse(
    await requestJson(
      "https://pixxel.darwinbox.in/ms/candidateapi/job?page=1&limit=100",
      {
        headers: {
          accept: "application/json, text/plain, */*",
          "accept-language": "en",
          referer: `${PIXXEL_BASE}/careers`,
        },
      }
    )
  );

  return {
    jobs: parseRows(pixxelRow, feed.message.jobs).map((row) =>
      makeJob({
        id: row.id,
        location: row.officelocation_show_arr || NOT_LISTED,
        postedAt: isoDate(
          row.job_posting_on === undefined
            ? row.created_on
            : row.job_posting_on * MS_PER_SECOND
        ),
        team: row.department || NOT_LISTED,
        title: row.title,
        type: row.emp_type || NOT_LISTED,
        url: `${PIXXEL_BASE}/careers/${row.id}`,
      })
    ),
    rawCount: feed.message.jobs.length,
  };
};

// Devfolio: a public Notion database. Rows whose Type is "Not actively
// hiring" are listed on the page but are not openings.
const NOTION_API = "https://devfolio.notion.site/api/v3/queryCollection";
const DEVFOLIO_COLLECTION = "7131036e-12ce-435d-8da1-5f662686570c";
const DEVFOLIO_VIEW = "a279bdbe-4514-4a5e-86aa-1eca73093e7f";
const DEVFOLIO_SPACE = "5bc094c8-987c-4274-938f-8a9d3fad1a04";
const NOT_HIRING = "Not actively hiring";
const TEMPLATE_ROW = "Name your role";
const NOTION_LIMIT = 100;

/** Notion wraps records as { value: { value: T } } or { value: T }. */
const wrapped = <Entity>(inner: z.ZodType<Entity>): z.ZodType<Entity> =>
  z.union([
    z
      .object({ value: z.object({ value: inner }) })
      .transform((entry) => entry.value.value),
    z.object({ value: inner }).transform((entry) => entry.value),
  ]);

const notionBlock = z.object({
  alive: z.boolean().optional(),
  id: z.string(),
  parent_id: z.string().optional(),
  properties: z.record(z.string(), z.array(z.array(z.unknown()))).optional(),
});

const notionCollection = z.object({
  schema: z.record(z.string(), z.object({ name: z.string() })),
});

type NotionProps = NonNullable<z.infer<typeof notionBlock>["properties"]>;

const notionRecords = z.record(z.string(), z.unknown());

type NotionRecords = z.infer<typeof notionRecords>;

const notionResponse = z.object({
  recordMap: z.object({
    block: notionRecords,
    collection: notionRecords,
  }),
});

const cellText = (props: NotionProps, key: string | undefined): string => {
  const parts = key ? (props[key] ?? []) : [];

  return parts
    .map((part) => {
      const cell = text.safeParse(part[0]);

      return cell.success ? cell.data : "";
    })
    .join("")
    .trim();
};

const spaced = (list: string): string => list.replaceAll(",", ", ");

const columnKeys = (collections: NotionRecords) => {
  const keys: Record<string, string> = {};

  for (const entry of Object.values(collections)) {
    const parsed = wrapped(notionCollection).safeParse(entry);

    if (!parsed.success) {
      continue;
    }

    for (const [key, column] of Object.entries(parsed.data.schema)) {
      keys[column.name] = key;
    }
  }

  return keys;
};

const devfolio: Fetcher = async () => {
  const body = notionResponse.parse(
    await requestJson(NOTION_API, {
      body: JSON.stringify({
        collection: { id: DEVFOLIO_COLLECTION, spaceId: DEVFOLIO_SPACE },
        collectionView: { id: DEVFOLIO_VIEW, spaceId: DEVFOLIO_SPACE },
        loader: {
          reducers: {
            collection_group_results: { limit: NOTION_LIMIT, type: "results" },
          },
          searchQuery: "",
          type: "reducer",
          userTimeZone: "Asia/Kolkata",
        },
      }),
      headers: { "content-type": "application/json" },
      method: "POST",
    })
  );

  const keys = columnKeys(body.recordMap.collection);

  if (!keys.Type) {
    throw new Error("Devfolio Notion schema changed: Type column is missing");
  }

  const jobs: Job[] = [];
  let paused = 0;
  let seen = 0;

  for (const entry of Object.values(body.recordMap.block)) {
    const parsed = wrapped(notionBlock).safeParse(entry);

    if (!parsed.success) {
      continue;
    }

    const block = parsed.data;

    if (block.parent_id !== DEVFOLIO_COLLECTION || block.alive === false) {
      continue;
    }

    const props = block.properties ?? {};
    const title = cellText(props, keys.Name ?? "title");
    const type = cellText(props, keys.Type);

    if (!title || title === TEMPLATE_ROW) {
      continue;
    }

    seen += 1;

    if (type.includes(NOT_HIRING)) {
      paused += 1;
      continue;
    }

    jobs.push(
      makeJob({
        id: block.id,
        location: spaced(cellText(props, keys.Location)) || NOT_LISTED,
        team: cellText(props, keys.Team) || NOT_LISTED,
        title,
        type: spaced(type) || NOT_LISTED,
        url: "https://devfolio.co/jobs",
      })
    );
  }

  const note =
    jobs.length === 0 && paused > 0
      ? `Devfolio lists ${paused} roles on its careers page but marks all of them "Not actively hiring" right now. Check back, or send a note via their careers page.`
      : undefined;

  return { expectEmpty: paused > 0, jobs, note, rawCount: seen - paused };
};

// Mokobara: FosterClub talent portal (public POST API).
const FOSTER_API =
  "https://talent.fosterclub.io/job/api/v1/enterprise/e1e488c8-ad21-4a20-b1b8-0443930741b1/job/career-page-list";

const FOSTER_PAGE_SIZE = 50;

const fosterFeed = z.object({
  payload: z.object({ jobs: z.object({ jobs: z.array(z.unknown()) }) }),
});

const fosterRow = z.object({
  city: z.object({ city_name: text }).optional(),
  created_at: z.string().optional(),
  employment_type: text.nullish(),
  is_fully_remote: z.number().optional(),
  job_title: text.min(1),
  job_uuid: text.min(1),
  state: z.object({ state_name: text }).optional(),
});

const mokobara: Fetcher = async () => {
  const feed = fosterFeed.parse(
    await requestJson(FOSTER_API, {
      body: JSON.stringify({
        pageNumber: 1,
        recordsPerPage: FOSTER_PAGE_SIZE,
        search: "{}",
        showAll: false,
        sortBy: "job_title",
      }),
      headers: { "content-type": "application/json" },
      method: "POST",
    })
  );

  return {
    jobs: parseRows(fosterRow, feed.payload.jobs.jobs).map((row) =>
      makeJob({
        id: row.job_uuid,
        location: [
          row.city?.city_name.replace(" Urban", ""),
          row.state?.state_name,
          "India",
        ]
          .filter(Boolean)
          .join(", "),
        postedAt: isoDate(row.created_at),
        remote: row.is_fully_remote === 1,
        team: fosterTeam(row.job_title),
        title: row.job_title,
        type: row.employment_type || NOT_LISTED,
        url: `https://mokobara.fosterclub.io/career-detail/${row.job_uuid}`,
      })
    ),
    rawCount: feed.payload.jobs.jobs.length,
  };
};

// Chumbak and Kinara Capital publish no readable feed (see sources.json).
const none: Fetcher = () => Promise.resolve({ jobs: [], rawCount: 0 });

export const FETCHERS: Record<JobCompanyId, Fetcher> = {
  chumbak: none,
  devfolio,
  kinara: none,
  mokobara,
  pixxel,
  postman,
};

/** Companies with no feed: an empty list is the honest, final answer. */
export const HAS_FEED: Record<JobCompanyId, boolean> = {
  chumbak: false,
  devfolio: true,
  kinara: false,
  mokobara: true,
  pixxel: true,
  postman: true,
};
