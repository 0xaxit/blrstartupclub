// Render temple textures: node temple.mjs (CHROME=<path>, playwright must resolve from ./node_modules; see blender/README.md).
import { chromium } from "playwright";

const browser = await chromium.launch({
  executablePath: process.env.CHROME,
  headless: true,
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: 3200, width: 2100 },
});

await page.goto(`file://${process.cwd()}/temple.html`);

await page.waitForTimeout(300);

await page.locator("#atlas").screenshot({ path: "temple_atlas.png" });

await page
  .locator("#rangoli")
  .screenshot({ omitBackground: true, path: "temple_rangoli.png" });

await browser.close();
