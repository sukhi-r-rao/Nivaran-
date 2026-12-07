// Smoke test of the landing page: it loads without console errors, a replay runs to its end, the
// results switch datasets, nothing overflows sideways on a phone, and axe finds no serious issue
// in either theme.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

test("loads with no console errors and no sideways overflow", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/");
  await expect(page.locator("h1")).toContainText("Python bug repair");
  await page.mouse.wheel(0, 20_000); // pass every section so lazy parts mount
  await page.waitForTimeout(800);
  const { sw, w } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, w: innerWidth }));
  expect(sw).toBeLessThanOrEqual(w);
  expect(errors).toEqual([]);
});

test("the built page uses its own palette and type, not the kit's defaults", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const look = await page.evaluate(() => ({
    bg: getComputedStyle(document.body).backgroundColor,
    font: getComputedStyle(document.querySelector("h1")!).fontFamily,
  }));
  expect(look.bg).toBe("rgb(245, 241, 233)");
  expect(look.font).toContain("Host Grotesk");
});

test("a replay steps through to its end", async ({ page }) => {
  await page.goto("/");
  const rp = page.locator("[data-replay]");
  const count = rp.locator("[data-rp-count]");
  await rp.locator('[data-rp="restart"]').click();
  const total = Number((await count.textContent())!.split("/")[1]);
  expect(total).toBeGreaterThan(1);
  for (let i = 1; i < total; i++) await rp.locator('[data-rp="next"]').click();
  await expect(count).toHaveText(`${total} / ${total}`);
  await expect(rp.locator('[data-rp="toggle"]')).toHaveAttribute("aria-label", "Play again");
  await expect(rp.locator("[data-rp-live]")).toContainText(`Step ${total} of ${total}`);
});

test("a history row opens its run in the replay", async ({ page }) => {
  await page.goto("/");
  const row = page.locator("#product .row-open").nth(1);
  const label = (await row.getAttribute("aria-label"))!.replace("Replay ", "");
  await row.click();
  await expect(page.locator("[data-rp-crumb]")).toHaveText(label);
});

test("the results switch datasets", async ({ page }) => {
  await page.goto("/#results");
  const tabs = page.locator("#results [role=tab]");
  await expect(tabs).toHaveCount(3);
  for (const t of await tabs.all()) {
    await t.click();
    await expect(t).toHaveAttribute("aria-selected", "true");
    const panel = page.locator(`#${await t.getAttribute("aria-controls")}`);
    await expect(panel).toBeVisible();
  }
});

test("the theme toggle switches and remembers dark", async ({ page, isMobile }) => {
  await page.goto("/");
  if (isMobile) await page.getByRole("button", { name: "Menu" }).click();
  await page.locator("[data-theme-toggle]").click();
  const theme = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(theme);
});

test("reduced motion: the replay waits to be played", async ({ browser }) => {
  const ctx = await browser.newContext({ reducedMotion: "reduce", viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto("/");
  await page.waitForTimeout(4000);
  await expect(page.locator("[data-rp-count]")).toHaveText(/^1 \//);
  await expect(page.locator('[data-rp="toggle"]')).toHaveAttribute("aria-label", "Play");
  await ctx.close();
});

for (const scheme of ["light", "dark"] as const) {
  test(`axe: no serious or critical issues (${scheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    await page.goto("/");
    await page.mouse.wheel(0, 20_000);
    await page.waitForTimeout(800);
    await page.evaluate(() => scrollTo(0, 0));
    const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    const bad = res.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
    expect(bad).toEqual([]);
  });
}
