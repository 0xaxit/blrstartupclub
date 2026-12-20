import { chromium } from "playwright";

const exe = process.env.CHROME;
const browser = await chromium.launch({ executablePath: exe, headless: true });
const page = await browser.newPage({ deviceScaleFactor: 1 });

await page.goto(`file://${process.cwd()}/signs.html`);

await page.evaluate(() => document.fonts.ready);

await page.waitForTimeout(500);

for (const id of ["kannada", "fold", "devfolio", "labs"]) {
  // oxlint-disable-next-line no-await-in-loop -- one page, screenshots must run in order
  await page
    .locator(`#${id}`)
    .screenshot({ omitBackground: true, path: `tex_sign_${id}.png` });
}

await browser.close();
