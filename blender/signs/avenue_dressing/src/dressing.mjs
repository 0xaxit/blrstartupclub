// Render avenue-dressing textures: cd blender/signs/avenue_dressing/src && CHROME=... node dressing.mjs
import { chromium } from "playwright";

const exe = process.env.CHROME;
const browser = await chromium.launch({ executablePath: exe, headless: true });

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 1400, width: 2800 },
});

await page.goto(`file://${process.cwd()}/dressing.html`);

await page.evaluate(() => document.fonts.ready);

await page.waitForTimeout(500);

const ids = [
  "gantry_a",
  "gantry_b",
  "gantry_head",
  "shelter_band",
  "ad_kaapi",
  "ad_silks",
  "route_panel",
  "poster_pg",
  "poster_tuition",
  "poster_tolet",
];

for (const id of ids) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `../${id}.png` });
}

await browser.close();
