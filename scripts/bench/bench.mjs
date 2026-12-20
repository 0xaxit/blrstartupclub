#!/usr/bin/env node
/* oxlint-disable no-await-in-loop, no-console -- a sequential CLI benchmark: one browser at a time, progress on stdout */
// Repeatable frame-time benchmark of the production build.
//
//   pnpm build && pnpm bench                     every preset, both views, 1x and 4x CPU
//   pnpm bench --presets low,high --throttle 4   a subset
//   pnpm bench --url http://127.0.0.1:3121       against a server already running
//
// For each preset (low, medium, high, ultra), CPU throttle (1x and 4x, CDP
// Emulation.setCPUThrottlingRate) and view (Map overview with a slow orbit;
// Explore walking a fixed path down 100 Feet Road), it records frame-time
// percentiles, long tasks, JS heap, draw calls and triangles per frame
// (renderer.render wrapped to sum every pass), estimated texture memory,
// bytes downloaded by kind, and time to the first interactive frame. The
// page is opened with ?bench, which exposes the debug hooks
// (components/indiranagar/dev-hooks.ts) in the production build.
//
// Writes bench-results/<stamp>.json and .md (and latest.json / latest.md).
// Headless Chromium uses the real GPU through ANGLE Metal on macOS; the
// WebGL renderer string is recorded so a SwiftShader (software) run is
// obvious. Frames are vsync-capped at the display rate, so a fast preset
// reads ~16.7 ms at p50: compare the tails and render CPU time.
//
// Run one benchmark at a time; it takes the whole machine.
import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { parseArgs } from "node:util";

import { chromium } from "playwright";

import {
  initPage,
  installCollector,
  orbitMap,
  readGpu,
  readMarks,
  startRecording,
  stopRecording,
  waitFirstInteractiveFrame,
  waitQuiet,
  walkPath,
} from "./probe.mjs";
import { formatReport } from "./report.mjs";

const ROOT = path.join(import.meta.dirname, "..", "..");
const PRESETS = ["low", "medium", "high", "ultra"];

const DEFAULT_DISTANCE = {
  high: "far",
  low: "near",
  medium: "medium",
  ultra: "max",
};

const { values: args } = parseArgs({
  options: {
    distance: { type: "string" },
    duration: { default: "20", type: "string" },
    headed: { default: false, type: "boolean" },
    label: { default: "", type: "string" },
    out: { default: "bench-results", type: "string" },
    port: { default: "3121", type: "string" },
    presets: { default: PRESETS.join(","), type: "string" },
    throttle: { default: "1,4", type: "string" },
    url: { type: "string" },
    viewport: { default: "1366x768", type: "string" },
    views: { default: "map,explore", type: "string" },
  },
});

const GPU_ARGS = [
  "--use-angle=metal",
  "--enable-gpu",
  "--ignore-gpu-blocklist",
  "--enable-precise-memory-info",
  // Background throttling would stall rAF in a headless tab.
  "--disable-background-timer-throttling",
  "--disable-renderer-backgrounding",
];

const SECONDS = Number(args.duration);
const SETTLE_MS = 3000;
const LOAD_TIMEOUT_MS = 180_000;
const WALK_SPEED = 4.5;
const QUIET_MS = 3000;
const QUIET_MAX_MS = 45_000;
const [VIEW_W, VIEW_H] = args.viewport.split("x").map(Number);

const sleep = (ms) =>
  // oxlint-disable-next-line promise/avoid-new
  new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

const waitForServer = async (url) => {
  const deadline = Date.now() + 60_000;

  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);

      if (response.ok) {
        return;
      }
    } catch {
      // Not listening yet.
    }

    await sleep(500);
  }

  throw new Error(`server at ${url} did not come up`);
};

const startServer = async () => {
  const child = spawn(
    "pnpm",
    ["exec", "next", "start", "-p", args.port, "-H", "127.0.0.1"],
    { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] }
  );

  const url = `http://127.0.0.1:${args.port}`;
  await waitForServer(url);

  return { stop: () => child.kill("SIGTERM"), url };
};

const kindOf = (url, mime) => {
  if (/\.glb(?:\?|$)/u.test(url)) {
    return "glb";
  }

  if (/\.(?:mp3|ogg|m4a)(?:\?|$)/u.test(url) || mime.startsWith("audio/")) {
    return "audio";
  }

  if (/\.(?:hdr|exr|ktx2|png|jpe?g|webp|avif)(?:\?|$)/u.test(url)) {
    return "image";
  }

  if (mime.includes("javascript")) {
    return "js";
  }

  if (/\.json(?:\?|$)/u.test(url) || mime.includes("json")) {
    return "json";
  }

  return "other";
};

/** Sums encoded (over-the-wire) bytes per resource kind through CDP. */
const trackNetwork = async (cdp) => {
  await cdp.send("Network.enable");
  const requests = new Map();
  const totals = {};
  const audioUrls = [];
  cdp.on("Network.responseReceived", ({ requestId, response }) => {
    requests.set(requestId, kindOf(response.url, response.mimeType ?? ""));

    if (requests.get(requestId) === "audio") {
      audioUrls.push(response.url);
    }
  });
  cdp.on("Network.loadingFinished", ({ requestId, encodedDataLength }) => {
    const kind = requests.get(requestId) ?? "other";
    totals[kind] ??= { bytes: 0, count: 0 };
    totals[kind].bytes += encodedDataLength;
    totals[kind].count += 1;
  });

  return {
    snapshot: () => ({
      audioUrls: [...audioUrls],
      byKind: structuredClone(totals),
      totalMB:
        Object.values(totals).reduce((sum, t) => sum + t.bytes, 0) /
        1024 /
        1024,
    }),
  };
};

const heapMB = async (cdp) => {
  const { metrics } = await cdp.send("Performance.getMetrics");
  const get = (name) => metrics.find((m) => m.name === name)?.value ?? 0;

  return {
    heapUsedMB: get("JSHeapUsedSize") / 1024 / 1024,
    taskSeconds: get("TaskDuration"),
  };
};

/** Footpath line of 100 Feet Road from the manifest, ~120 m of it. */
const avenuePath = (manifest) => {
  const avenue = manifest?.avenue;

  if (!avenue?.polyline?.length) {
    return null;
  }

  const points = avenue.polyline;
  const offset = avenue.footCentre ?? 0;
  const out = [];
  let walked = 0;

  for (let i = 0; i < points.length && walked < 120; i += 1) {
    const [x, z] = points[i];
    const [nx, nz] = points[Math.min(i + 1, points.length - 1)];
    const [px, pz] = points[Math.max(i - 1, 0)];
    const dx = nx - px;
    const dz = nz - pz;
    const len = Math.hypot(dx, dz) || 1;
    // Left normal of the travel direction, onto the footpath.
    out.push([x - (dz / len) * offset, z + (dx / len) * offset]);

    if (i > 0) {
      const [ax, az] = points[i - 1];
      walked += Math.hypot(x - ax, z - az);
    }
  }

  return out.length >= 2 ? out : null;
};

const enterExplore = async (page) => {
  await page.getByRole("button", { exact: true, name: "Explore" }).click();
  // The character picker: confirm the default pick.
  const play = page.getByRole("button", { name: /^Play as /u });
  await play.waitFor({ timeout: LOAD_TIMEOUT_MS });
  await play.click();
  await page.waitForFunction(() => window.__explore?.state, null, {
    timeout: LOAD_TIMEOUT_MS,
  });
  // Pointer lock is refused headless; play() sets the phase directly.
  await page.evaluate(() => window.__explore.play());
};

const runOne = async ({ browser, url, preset, throttle, views }) => {
  const context = await browser.newContext({
    deviceScaleFactor: 1,
    viewport: { height: VIEW_H, width: VIEW_W },
  });

  const distance = args.distance ?? DEFAULT_DISTANCE[preset];
  await context.addInitScript(initPage, { distance, quality: preset });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Performance.enable");
  const network = await trackNetwork(cdp);

  if (throttle > 1) {
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: throttle });
  }

  let manifest = null;
  page.on("response", async (response) => {
    if (/manifest[^/]*\.json/u.test(response.url())) {
      manifest = await response.json().catch(() => null);
    }
  });

  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));

  const started = Date.now();
  await page.goto(`${url}/?bench`, { waitUntil: "load" });
  const gpu = await page.evaluate(readGpu);
  await page.waitForFunction(() => window.__perf?.gl, null, {
    timeout: LOAD_TIMEOUT_MS,
  });
  await page.evaluate(installCollector);
  await page.evaluate(waitFirstInteractiveFrame);
  await page
    .waitForFunction(
      () => performance.getEntriesByName("blr:layers-ready").length > 0,
      null,
      { timeout: LOAD_TIMEOUT_MS }
    )
    .catch(() => errors.push("layers-ready timed out"));
  const marks = await page.evaluate(readMarks);
  const firstLoad = network.snapshot();

  const quietWaitMs = await page.evaluate(waitQuiet, {
    maxMs: QUIET_MAX_MS,
    quietMs: QUIET_MS,
  });

  const result = {
    distance,
    errors,
    firstLoad,
    gpu,
    loadWallMs: Date.now() - started,
    marks,
    preset,
    quietWaitMs,
    throttle,
    views: {},
  };

  if (views.includes("map")) {
    await sleep(SETTLE_MS);
    const before = await heapMB(cdp);
    await page.evaluate(startRecording);
    await page.evaluate(orbitMap, { seconds: SECONDS });
    const stats = await page.evaluate(stopRecording);
    const after = await heapMB(cdp);
    result.views.map = {
      ...stats,
      heapUsedMB: after.heapUsedMB,
      mainThreadMsPerFrame:
        ((after.taskSeconds - before.taskSeconds) * 1000) /
        Math.max(1, stats.frames),
    };
  }

  if (views.includes("explore")) {
    const pathPoints = avenuePath(manifest);

    try {
      await enterExplore(page);
      await page.evaluate(() => window.__explore.teleport(-1));
      await sleep(SETTLE_MS * 2);
      const before = await heapMB(cdp);
      await page.evaluate(startRecording);

      const end = pathPoints
        ? await page.evaluate(walkPath, {
            path: pathPoints,
            seconds: SECONDS,
            speed: WALK_SPEED,
          })
        : await sleep(SECONDS * 1000);

      const stats = await page.evaluate(stopRecording);
      const after = await heapMB(cdp);

      // What the traffic worker was asked for and is running (density
      // reaches it through the graphics preset).
      const traffic = await page.evaluate(() => {
        const state = window.__traffic?.state?.();

        return state
          ? {
              pedestrians: state.pedestrians,
              target: state.target,
              vehicles: state.vehicles,
              workerMs: state.workerMs,
            }
          : null;
      });

      result.views.explore = {
        ...stats,
        endPose: end ? { x: end.x, z: end.z } : null,
        heapUsedMB: after.heapUsedMB,
        mainThreadMsPerFrame:
          ((after.taskSeconds - before.taskSeconds) * 1000) /
          Math.max(1, stats.frames),
        scripted: Boolean(pathPoints),
        traffic,
      };
    } catch (error) {
      errors.push(`explore: ${String(error)}`);
    }
  }

  result.network = network.snapshot();
  await context.close();

  return result;
};

const main = async () => {
  const presets = args.presets.split(",").filter((p) => PRESETS.includes(p));
  const throttles = args.throttle.split(",").map(Number);
  const views = args.views.split(",");
  const server = args.url ? { stop: () => null, url: args.url } : null;
  const live = server ?? (await startServer());

  const browser = await chromium.launch({
    args: GPU_ARGS,
    headless: !args.headed,
  });

  const runs = [];

  try {
    for (const throttle of throttles) {
      for (const preset of presets) {
        console.log(`bench: ${preset} at ${throttle}x CPU`);

        const run = await runOne({
          browser,
          preset,
          throttle,
          url: live.url,
          views,
        });

        runs.push(run);

        const summary = Object.entries(run.views)
          .map(
            ([view, s]) =>
              `${view} p50 ${s.frameMs.p50.toFixed(1)} p95 ${s.frameMs.p95.toFixed(1)} calls ${Math.round(s.calls.mean)}`
          )
          .join(" | ");

        console.log(
          `  ${summary}${run.errors.length ? ` errors: ${run.errors.join("; ")}` : ""}`
        );
      }
    }
  } finally {
    await browser.close();
    live.stop();
  }

  const report = {
    browser: browser.version(),
    durationSeconds: SECONDS,
    label: args.label,
    runs,
    startedAt: new Date().toISOString(),
    viewport: args.viewport,
  };

  const outDir = path.resolve(ROOT, args.out);
  await mkdir(outDir, { recursive: true });
  const stamp = report.startedAt.replaceAll(/[:.]/gu, "-");
  const name = args.label ? `${stamp}-${args.label}` : stamp;
  const markdown = formatReport(report);

  for (const base of [name, "latest"]) {
    await writeFile(
      path.join(outDir, `${base}.json`),
      `${JSON.stringify(report, null, 2)}\n`
    );
    await writeFile(path.join(outDir, `${base}.md`), markdown);
  }

  console.log(markdown);
  console.log(`bench: wrote ${path.join(outDir, `${name}.json`)}`);
};

await main();
