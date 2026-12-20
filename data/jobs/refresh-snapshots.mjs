// Regenerates the fallback snapshots data/jobs/<company>.json from real, current data.
// Run on m071 from the repo root with the dev server up:
//   NODE_PATH=~/indiranagar/flicker/node_modules node data/jobs/refresh-snapshots.mjs [port]
// postman, devfolio, mokobara: taken from the live API route (?fresh=1).
// pixxel: Darwinbox blocks non-browser clients, so headless Chromium reads it.
// Playwright is not a dependency of this repo; it resolves through NODE_PATH
// (m071 has it in ~/indiranagar/flicker/node_modules). An empty or blocked
// answer aborts before anything is written, so a good snapshot is never lost.
// To keep snapshots fresh, schedule this on m071, e.g. weekly:
//   0 3 * * 1  cd ~/indiranagar/web && NODE_PATH=~/indiranagar/flicker/node_modules node data/jobs/refresh-snapshots.mjs
import { writeFile } from "node:fs/promises";
import { createRequire } from "node:module";

const NOT_LISTED = "Not listed";
const MIN_PIXXEL_JOBS = 3;

const port = process.argv[2] ?? "3106";
const dir = new URL("./", import.meta.url);

const save = (company, value) =>
  writeFile(
    new URL(`${company}.json`, dir),
    `${JSON.stringify(value, null, 2)}\n`
  );

const fromRoute = async (company) => {
  const response = await fetch(
    `http://localhost:${port}/api/jobs/${company}?fresh=1`
  );

  const body = await response.json();

  if (body.status !== "live") {
    throw new Error(`${company}: expected live data, got ${body.status}`);
  }

  await save(company, body);
  process.stdout.write(`${company}: ${body.jobs.length} jobs\n`);
};

await Promise.all(["postman", "devfolio", "mokobara"].map(fromRoute));

const { chromium } = createRequire(import.meta.url)("playwright");
const base = "https://pixxel.darwinbox.in/ms/candidate";
const browser = await chromium.launch();

const page = await browser.newPage({
  userAgent:
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
});

await page.goto(`${base}/careers`, { waitUntil: "networkidle" });

const data = await page.evaluate(async () => {
  const r = await fetch("/ms/candidateapi/job?page=1&limit=100");

  return r.ok ? r.json() : null;
});

await browser.close();

const rows = data?.message?.jobs;

if (!Array.isArray(rows) || rows.length < MIN_PIXXEL_JOBS) {
  throw new Error(
    `pixxel: blocked or empty answer (${rows?.length ?? "no"} rows); snapshot kept`
  );
}

const india = /india/iu;
const blr = /bengaluru|bangalore/iu;

const regionOf = (location) => {
  if (blr.test(location)) {
    return "bengaluru";
  }

  return india.test(location) ? "india" : "other";
};

const jobs = rows.map((row) => {
  const location = row.officelocation_show_arr || NOT_LISTED;

  return {
    id: row.id,
    location,
    postedAt: new Date(row.job_posting_on * 1000).toISOString(),
    region: regionOf(location),
    remote: /remote/iu.test(location),
    team: row.department || NOT_LISTED,
    title: row.title,
    type: row.emp_type || NOT_LISTED,
    url: `${base}/careers/${row.id}`,
  };
});

await save("pixxel", {
  careersUrl: `${base}/careers`,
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
