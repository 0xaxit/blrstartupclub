// Render mokobara sign faces to PNG with alpha. Run from this folder:
//   CHROME=... node signs.mjs   (playwright must resolve: see blender/README.md)
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROME,
  headless: true,
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 1600, width: 2600 },
});

await page.goto(`file://${process.cwd()}/signs.html`);

await page.evaluate(() => document.fonts.ready);

await page.waitForTimeout(500);

for (const id of ["kannada", "neon", "logo"]) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `tex_${id}.png` });
}

await browser.close();
