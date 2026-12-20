// Shared by the API route (server) and the JobBoard (client).

export const JOB_COMPANY_IDS = [
  "chumbak",
  "pixxel",
  "mokobara",
  "postman",
  "kinara",
  "devfolio",
] as const;

export type JobCompanyId = (typeof JOB_COMPANY_IDS)[number];

export const CAREERS_URLS: Record<JobCompanyId, string> = {
  chumbak: "https://www.chumbak.com/pages/careers",
  devfolio: "https://devfolio.co/jobs",
  kinara: "https://kinaracapital.com/careers/",
  mokobara: "https://careers.mokobara.com/",
  pixxel: "https://pixxel.darwinbox.in/ms/candidate/careers",
  postman: "https://www.postman.com/company/careers/open-positions/",
};

export type JobRegion = "bengaluru" | "india" | "other";

export interface Job {
  id: string;
  title: string;
  team: string;
  location: string;
  type: string;
  remote: boolean;
  /** ISO date when the source gives one. */
  postedAt?: string;
  /** ISO date of the last edit, for sources that only give that. */
  updatedAt?: string;
  url: string;
  region: JobRegion;
}

export interface JobsResponse {
  company: JobCompanyId;
  name: string;
  careersUrl: string;
  /** Where the listings come from, e.g. "Darwinbox". */
  source: string;
  /** ISO time the listings were fetched (live) or captured (snapshot). */
  fetchedAt: string;
  /** live: current feed; historical: feed has only archived roles. */
  status: "live" | "historical" | "snapshot" | "no-feed";
  /** Why the snapshot was used, or other context worth showing. */
  note?: string;
  /** True when the newest listing is old enough that roles may be closed. */
  stale?: boolean;
  jobs: Job[];
}

export const isJobCompanyId = (value: string): value is JobCompanyId =>
  JOB_COMPANY_IDS.some((id) => id === value);

const BENGALURU = /\b(?:bengaluru|bangalore|blr)\b/iu;

const INDIA =
  /\b(?:india|mumbai|pune|delhi|hyderabad|chennai|kolkata|gurgaon|gurugram|noida|ahmedabad|karnataka)\b/iu;

export const regionOf = (location: string): JobRegion => {
  if (BENGALURU.test(location)) {
    return "bengaluru";
  }

  return INDIA.test(location) ? "india" : "other";
};

export const REGIONS: readonly JobRegion[] = ["bengaluru", "india", "other"];

const REGION_ORDER: Record<JobRegion, number> = {
  bengaluru: 0,
  india: 1,
  other: 2,
};

/** Bengaluru first, then the rest of India, then abroad; newest first within. */
export const sortJobs = (jobs: readonly Job[]): Job[] =>
  jobs.toSorted((a, b) => {
    const byRegion = REGION_ORDER[a.region] - REGION_ORDER[b.region];

    if (byRegion !== 0) {
      return byRegion;
    }

    return (b.postedAt ?? b.updatedAt ?? "").localeCompare(
      a.postedAt ?? a.updatedAt ?? ""
    );
  });

/** Placeholder for a field the source does not provide; hidden in the UI. */
export const NOT_LISTED = "Not listed";

const ARCHIVE_AFTER_MS = 365 * 24 * 60 * 60 * 1000;

export const isArchivedJob = (job: Job): boolean => {
  const posted = Date.parse(job.postedAt ?? "");

  return Number.isFinite(posted) && Date.now() - posted > ARCHIVE_AFTER_MS;
};
