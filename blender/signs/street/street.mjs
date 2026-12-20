// Render street-life / construction textures: cd blender/signs/street && CHROME=... node street.mjs
import { chromium } from "playwright";

const exe = process.env.CHROME;
const browser = await chromium.launch({ executablePath: exe, headless: true });

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 1200, width: 2600 },
});

await page.goto(`file://${process.cwd()}/street.html`);

await page.evaluate(() => document.fonts.ready);

await page.waitForTimeout(500);

const ids = [
  "bmtc_side",
  "bmtc_dest",
  "metro_board",
  "tea_board",
  "hazard",
  "snacks",
  "crack",
  "petals",
  "litter",
  "marigold",
];

for (const id of ids) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `${id}.png` });
}

await browser.close();
