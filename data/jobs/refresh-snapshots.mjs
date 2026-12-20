// Regenerates the fallback snapshots data/jobs/<company>.json from real, current data.
//
//   pnpm dev                                   # in one terminal
//   node data/jobs/refresh-snapshots.mjs       # in another, from the repo root
//
// Options (flag first, then environment variable, then default):
//   --base-url URL   JOBS_BASE_URL   running app to read the live API from
//                                    (default http://localhost:3000)
//   --port N         JOBS_PORT       shorthand for http://localhost:N
//
// postman, devfolio, mokobara: taken from the live API route (?fresh=1).
// pixxel: Darwinbox blocks non-browser clients, so headless Chromium reads it
// (devDependency `playwright`; run `pnpm exec playwright install chromium`
// once). An empty or blocked answer aborts before anything is written, so a
// good snapshot is never lost.
//
// To keep snapshots fresh, run this on a schedule (cron, CI) against a running
// instance of the app.
import { writeFile } from "node:fs/promises";

const NOT_LISTED = "Not listed";
const MIN_PIXXEL_JOBS = 3;
const DEFAULT_BASE_URL = "http://localhost:3000";
const MS_PER_SECOND = 1000;
const PIXXEL_BASE = "https://pixxel.darwinbox.in/ms/candidate";
const INDIA = /india/iu;
const BENGALURU = /bengaluru|bangalore/iu;
const REMOTE = /remote/iu;

const args = process.argv.slice(2);

const flag = (name) => {
  const index = args.indexOf(name);

  return index === -1 ? undefined : args[index + 1];
};

const port = flag("--port") ?? process.env.JOBS_PORT;

const baseUrl = (
  flag("--base-url") ??
  process.env.JOBS_BASE_URL ??
  (port ? `http://localhost:${port}` : DEFAULT_BASE_URL)
).replace(/\/+$/u, "");

const dir = new URL("./", import.meta.url);

const save = (company, value) =>
  writeFile(
    new URL(`${company}.json`, dir),
    `${JSON.stringify(value, null, 2)}\n`
  );

const fromRoute = async (company) => {
  const response = await fetch(`${baseUrl}/api/jobs/${company}?fresh=1`);

  if (!response.ok) {
    throw new Error(`${company}: ${baseUrl} answered HTTP ${response.status}`);
  }

  const body = await response.json();

  if (body.status !== "live") {
    throw new Error(`${company}: expected live data, got ${body.status}`);
  }

  await save(company, body);
  process.stdout.write(`${company}: ${body.jobs.length} jobs\n`);
};

const regionOf = (location) => {
  if (BENGALURU.test(location)) {
    return "bengaluru";
  }

  return INDIA.test(location) ? "india" : "other";
};

const readPixxel = async () => {
  const { chromium } = await import("playwright");
  const browser = await chromium.launch();

  try {
    const page = await browser.newPage({
      userAgent:
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    });

    await page.goto(`${PIXXEL_BASE}/careers`, { waitUntil: "networkidle" });

    return await page.evaluate(async () => {
      const r = await fetch("/ms/candidateapi/job?page=1&limit=100");

      return r.ok ? r.json() : null;
    });
  } finally {
    await browser.close();
  }
};

const fromPixxel = async () => {
  const data = await readPixxel();
  const rows = data?.message?.jobs;

  if (!Array.isArray(rows) || rows.length < MIN_PIXXEL_JOBS) {
    throw new Error(
      `pixxel: blocked or empty answer (${rows?.length ?? "no"} rows); snapshot kept`
    );
  }

  const jobs = rows.map((row) => {
    const location = row.officelocation_show_arr || NOT_LISTED;

    return {
      id: row.id,
      location,
      postedAt: new Date(row.job_posting_on * MS_PER_SECOND).toISOString(),
      region: regionOf(location),
      remote: REMOTE.test(location),
      team: row.department || NOT_LISTED,
      title: row.title,
      type: row.emp_type || NOT_LISTED,
      url: `${PIXXEL_BASE}/careers/${row.id}`,
    };
  });

  await save("pixxel", {
    careersUrl: `${PIXXEL_BASE}/careers`,
    company: "pixxel",
    fetchedAt: new Date().toISOString(),
    jobs,
    name: "Pixxel",
    source: "Darwinbox",
    status: "snapshot",
  });

  process.stdout.write(
    `pixxel: ${jobs.length} jobs (site reports ${data.message.jobscount})\n`
  );
};

await Promise.all(["postman", "devfolio", "mokobara"].map(fromRoute));

await fromPixxel();
