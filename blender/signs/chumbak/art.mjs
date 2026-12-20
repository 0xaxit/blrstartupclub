// Render the Chumbak facade artwork (art.html) to PNGs in this folder.
// CHROME=<chrome binary> node art.mjs   (playwright must resolve: see blender/README.md)
import { chromium } from "playwright";

const exe = process.env.CHROME;
const browser = await chromium.launch({ executablePath: exe, headless: true });

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 1200, width: 2100 },
});

await page.goto(`file://${process.cwd()}/art.html`);

await page.waitForTimeout(300);

const ids = [
  "frieze",
  "ikat_pink_short",
  "ikat_teal",
  "floral_pink",
  "tulip_mustard",
  "medallion",
  "owl_belly",
];

for (const id of ids) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `art_${id}.png` });
}

await browser.close();
