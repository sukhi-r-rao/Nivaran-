// Screenshots of every landing-page section at 390 and 1440, light and dark, from the built page
// served by `npx vite preview --host 127.0.0.1 --port 4174` (or SHOTS_URL). Writes test-results/shots/.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const url = process.env.SHOTS_URL ?? "http://127.0.0.1:4174/";
const out = "test-results/shots";
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "chrome" });
try {
  for (const [w, h] of [[390, 844], [1440, 900]]) {
    for (const scheme of ["light", "dark"]) {
      const page = await browser.newPage({ viewport: { width: w, height: h }, colorScheme: scheme, reducedMotion: "reduce" });
      await page.goto(url, { waitUntil: "networkidle" });
      await page.mouse.wheel(0, 30_000);
      await page.waitForTimeout(1200);
      const ids = await page.$$eval("main > section, footer", (els) => els.map((e, i) => e.id || (e.tagName === "FOOTER" ? "footer" : `s${i}`)));
      for (const [i, id] of ids.entries()) {
        const el = page.locator(id.startsWith("s") && /^s\d+$/.test(id) ? `main > section >> nth=${i}` : id === "footer" ? "footer" : `#${id}`).first();
        // the fixed header would cover each section's top; it shows only with the hero
        await page.evaluate((show) => (document.querySelector("header.nav").style.visibility = show ? "" : "hidden"), i === 0);
        await el.scrollIntoViewIfNeeded();
        await page.waitForTimeout(250);
        await el.screenshot({ path: `${out}/${w}-${scheme}-${String(i).padStart(2, "0")}-${id}.png` });
      }
      await page.close();
    }
  }
  console.log(`wrote ${out}`);
} finally {
  await browser.close();
}
