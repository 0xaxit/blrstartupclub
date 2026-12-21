#!/usr/bin/env node
/* oxlint-disable no-await-in-loop -- one page renders one model at a time */
// Renders a square thumbnail of every GLB in scripts/assets.lock.json into
// public/asset-thumbs/<path>.webp for the /assets grid.
//
//   pnpm dev                      # in another terminal
//   node scripts/assets/render-thumbs.mjs [--base http://localhost:3000] [--only name]
//
// Rerun it after a model changes and commit the new .webp files.

import { mkdir } from "node:fs/promises";
import path from "node:path";
import { parseArgs } from "node:util";

import { chromium } from "playwright";
import sharp from "sharp";

import lock from "../assets.lock.json" with { type: "json" };

const { values } = parseArgs({
  options: {
    base: { default: "http://localhost:3000", type: "string" },
    only: { type: "string" },
  },
});

const OUT = path.resolve("public/asset-thumbs");
const SIZE = 384;
const SETTLE_MS = 600;
const LOAD_TIMEOUT_MS = 120_000;

const models = lock.files
  .map((file) => file.path)
  .filter((file) => file.endsWith(".glb"))
  .filter((file) => !values.only || file.includes(values.only));

const browser = await chromium.launch({
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"],
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 512, width: 512 },
});

let failed = 0;

for (const model of models) {
  const started = performance.now();

  try {
    await page.goto(
      `${values.base}/assets/render?path=${encodeURIComponent(model)}`
    );
    // The page background would be baked into the thumbnail.
    await page.addStyleTag({
      content: "html, body { background: transparent !important; }",
    });
    await page.waitForSelector("[data-ready=true]", {
      timeout: LOAD_TIMEOUT_MS,
    });
    await page.waitForTimeout(SETTLE_MS);

    const png = await page
      .locator("#thumb-stage")
      .screenshot({ omitBackground: true });

    const target = path.join(OUT, model.replace(/\.glb$/u, ".webp"));
    await mkdir(path.dirname(target), { recursive: true });

    const info = await sharp(png)
      .trim({ threshold: 1 })
      .resize(SIZE, SIZE, {
        background: { alpha: 0, b: 0, g: 0, r: 0 },
        fit: "contain",
      })
      .extend({
        background: { alpha: 0, b: 0, g: 0, r: 0 },
        bottom: 24,
        left: 24,
        right: 24,
        top: 24,
      })
      .webp({ alphaQuality: 90, quality: 82 })
      .toFile(target);

    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    console.log(`${model}  ${(info.size / 1024).toFixed(0)} KB  ${seconds}s`);
  } catch (error) {
    failed += 1;
    console.error(`${model}  FAILED: ${error.message.split("\n")[0]}`);
  }
}

await browser.close();

process.exitCode = failed > 0 ? 1 : 0;
