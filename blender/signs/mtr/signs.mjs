// Render MTR sign faces (signs.html) to PNG with alpha. Run ON m071 from this folder:
//   ln -sfn ~/indiranagar/flicker/node_modules node_modules && node signs.mjs
// (CHROME=<path> optional; Playwright's bundled Chromium is used otherwise.)
import { chromium } from "playwright";

const IDS = [
  "kannada",
  "roofboard",
  "gstin",
  "before",
  "timings",
  "park",
  "menu",
  "blade",
];

const browser = await chromium.launch({
  executablePath: process.env.CHROME || undefined,
  headless: true,
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 1600, width: 2600 },
});

await page.goto(`file://${process.cwd()}/signs.html`);

await page.evaluate(() => document.fonts.ready);

await page.waitForTimeout(500);

for (const id of IDS) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `tex_${id}.png` });
}

await browser.close();
