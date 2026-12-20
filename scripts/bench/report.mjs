// Markdown summary of a bench run (scripts/bench/bench.mjs).

const ms = (value) =>
  value === null || value === undefined ? "-" : value.toFixed(1);

const int = (value) => Math.round(value ?? 0).toLocaleString("en-US");
const mb = (value) => (value ?? 0).toFixed(1);

const VIEW_HEADER =
  "| preset | CPU | p50 ms | p95 ms | p99 ms | >50 ms frames | long tasks | main ms/frame | render CPU ms | draw calls | triangles | textures MB | heap MB |";

const VIEW_RULE =
  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |";

const viewRow = (run, stats) =>
  `| ${run.preset} | ${run.throttle}x | ${ms(stats.frameMs.p50)} | ${ms(stats.frameMs.p95)} | ${ms(stats.frameMs.p99)} | ${stats.jankFrames} | ${stats.longTasks.count} (${int(stats.longTasks.totalMs)} ms) | ${ms(stats.mainThreadMsPerFrame)} | ${ms(stats.renderCpuMs.mean)} | ${int(stats.calls.mean)} | ${int(stats.triangles.mean)} | ${mb(stats.textures.estimatedMB)} | ${mb(stats.heapUsedMB)} |`;

const loadRow = (run) => {
  const kinds = run.firstLoad.byKind;
  const size = (kind) => mb((kinds[kind]?.bytes ?? 0) / 1024 / 1024);

  return `| ${run.preset} | ${run.throttle}x | ${ms(run.marks.firstFrameAfterReady)} | ${ms(run.marks.layersReady)} | ${run.marks.loadLongTasks.count} (max ${int(run.marks.loadLongTasks.maxMs)} ms) | ${mb(run.firstLoad.totalMB)} | ${size("js")} | ${size("glb")} | ${size("image")} | ${run.firstLoad.audioUrls.length} |`;
};

export const formatReport = (report) => {
  const lines = [
    `# Bench ${report.label || ""} ${report.startedAt}`.trim(),
    "",
    `Chromium ${report.browser}, viewport ${report.viewport} at DPR 1, ${report.durationSeconds} s per view.`,
    `GPU: ${report.runs[0]?.gpu.renderer ?? "unknown"}`,
    "",
    "## Load",
    "",
    "First interactive frame: first frame after the district layer is in. Bytes are over the wire, up to layers-ready.",
    "",
    "| preset | CPU | first interactive frame ms | all layers ms | long tasks | MB total | JS MB | GLB MB | images MB | audio files |",
    "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ...report.runs.map(loadRow),
  ];

  for (const view of ["map", "explore"]) {
    const rows = report.runs.filter((run) => run.views[view]);

    if (rows.length === 0) {
      continue;
    }

    lines.push(
      "",
      `## ${view === "map" ? "Map overview (slow orbit)" : "Explore (scripted walk on 100 Feet Road)"}`,
      "",
      VIEW_HEADER,
      VIEW_RULE,
      ...rows.map((run) => viewRow(run, run.views[view]))
    );
  }

  const traffic = report.runs.filter((run) => run.views.explore?.traffic);

  if (traffic.length > 0) {
    lines.push(
      "",
      "## Traffic worker in Explore (end of walk)",
      "",
      "| preset | CPU | vehicle target | vehicles | pedestrians | worker ms/step |",
      "| --- | --- | ---: | ---: | ---: | ---: |",
      ...traffic.map((run) => {
        const t = run.views.explore.traffic;

        return `| ${run.preset} | ${run.throttle}x | ${t.target ?? "-"} | ${t.vehicles ?? "-"} | ${t.pedestrians ?? "-"} | ${ms(t.workerMs)} |`;
      })
    );
  }

  const errors = report.runs.flatMap((run) =>
    run.errors.map((error) => `- ${run.preset} ${run.throttle}x: ${error}`)
  );

  if (errors.length > 0) {
    lines.push("", "## Errors", "", ...errors);
  }

  return `${lines.join("\n")}\n`;
};
