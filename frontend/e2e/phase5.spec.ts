import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";

test("simulation and recommendations use the legacy server defaults when bracket is automatic", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_LIVE === "1", "Simulates the earlier API contract.");
  await page.route("**/api/leagues/*/analysis?*", async route => {
    const response = await route.fetch();
    const data = await response.json();
    delete data.league.playoff_rules;
    await route.fulfill({ response, json: data });
  });
  for (const endpoint of ["season-outlook", "trade-recommendations"]) {
    await page.route(`**/api/leagues/*/${endpoint}?*`, async route => {
      const bracket = new URL(route.request().url()).searchParams.get("bracket");
      if (bracket === "auto") {
        await route.fulfill({ status: 422, json: { error: { detail: "Check the request fields" } } });
      } else await route.continue();
    });
  }
  await page.goto("/");
  await expect(page.getByText(/Restart the API to import Sleeper playoff settings/)).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Playoff bracket confirmation" })).toHaveCount(0);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await page.getByRole("combobox", { name: "Your team" }).selectOption("1");
  await page.getByRole("combobox", { name: "Trade partner" }).selectOption("2");
  await page.getByText("Trade settings", { exact: true }).click();
  await page.getByLabel("Fairness tolerance (%)").fill("25");
  await page.getByRole("button", { name: "Generate recommendations" }).click();
  await expect(page.getByText("eligible packages", { exact: false })).toBeVisible();
});

test("fixture season outlook, strategy and paired trades at desktop and mobile widths", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_LIVE === "1", "This scenario uses the explicit Phase 5 fixture.");
  await mkdir("test-results/screenshots", { recursive: true });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "League Overview" })).toBeVisible();
  await page.getByText("Advanced simulation settings", { exact: true }).click();
  await page.getByLabel("Trials", { exact: true }).fill("100");
  await expect(page.getByRole("combobox", { name: "Playoff bracket confirmation" })).toHaveCount(0);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await page.getByRole("button", { name: "Championship", exact: true }).click();
  await expect(page.getByText("Playoff source: Sleeper league settings", { exact: false })).toBeVisible();
  await page.getByText("Final record and seed distributions").click();
  await expect(page.getByRole("columnheader", { name: "Seed", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await page.getByRole("combobox", { name: "Your team" }).selectOption({ index: 1 });
  await expect(page.getByText("Final record and seed distributions")).toHaveCount(0);
  await page.getByRole("combobox", { name: "Trade partner" }).selectOption("2");
  await page.getByText("Trade settings", { exact: true }).click();
  await page.getByLabel("Fairness tolerance (%)").fill("25");
  await page.getByRole("button", { name: "Generate recommendations" }).click();
  await expect(page.getByText("eligible packages", { exact: false })).toBeVisible();
  const options = page.locator(".recommendation-list button");
  await expect(options.nth(1)).toBeVisible();
  let release!: () => void;
  const hold = new Promise<void>(resolve => { release = resolve; });
  let intercepted!: () => void;
  const firstStarted = new Promise<void>(resolve => { intercepted = resolve; });
  let finishOld!: () => void;
  const firstFinished = new Promise<void>(resolve => { finishOld = resolve; });
  let firstRequest = true;
  await page.route("**/api/trades/evaluate", async route => {
    if (firstRequest) {
      firstRequest = false;
      const response = await route.fetch();
      const payload = await response.json();
      payload.result.explanation = "Obsolete analysis response";
      intercepted();
      await hold;
      await route.fulfill({ response, json: payload }).catch(() => {});
      finishOld();
    } else await route.continue();
  });
  await options.first().click();
  await firstStarted;
  const next = page.waitForRequest(request => request.url().endsWith("/api/trades/evaluate"));
  await options.nth(1).press("Enter");
  const payload = (await next).postDataJSON();
  expect(payload.roster_a).toBe(1);
  expect(payload.roster_b).toBe(2);
  expect(payload.side_a.length).toBeGreaterThan(0);
  await expect(options.nth(1)).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Selected recommendation projections")).toHaveCount(0);
  await page.getByText("Paired outcomes and asset risk", { exact: true }).click();
  await expect(page.getByRole("columnheader", { name: "Weekly points change" })).toBeVisible();
  release();
  await firstFinished;
  await expect(page.getByText("Obsolete analysis response")).toHaveCount(0);
  await expect(options.first()).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByRole("heading", { name: /roster impact/ })).toHaveCount(2);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: "test-results/screenshots/phase5-outlook-desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".trade-context h2")).toHaveCount(2);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: "test-results/screenshots/phase5-outlook-mobile.png", fullPage: true });
  await page.getByRole("link", { name: "League Overview" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await page.getByText("Advanced simulation settings", { exact: true }).click();
  await expect(page.getByLabel("Trials", { exact: true })).toHaveValue("100");
  await page.getByRole("button", { name: "Refresh simulation" }).click();
  await expect(page.getByText("Playoff source: Sleeper league settings", { exact: false })).toBeVisible();
});

test("fixture injury risk and rookie slot valuation controls", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_LIVE === "1", "This scenario uses the explicit Phase 5 fixture.");
  await page.goto("/asset/00000000-0000-0000-0000-000000000001");
  await expect(page.getByText("Injury report questionable", { exact: false })).toBeVisible();
  await page.goto("/picks");
  await expect(page.getByLabel("Pick valuation method")).toHaveCount(0);
  await expect(page.getByRole("columnheader", { name: "Slot value range" })).toBeVisible();
  await expect(page.getByLabel("Estimate", { exact: true })).toHaveCount(0);
  await expect(page.getByText("2027 R1 early", { exact: true })).toBeVisible();
});

test("configured league season outlook and trade recommendations", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_PHASE5_LIVE !== "1", "Requires the configured live Phase 5 league.");
  await page.goto("/");
  await expect(page.getByText("Compatible with the published valuation profile")).toBeVisible();
  await expect(page.getByLabel("Trials", { exact: true })).toBeHidden();
  await expect(page.getByRole("combobox", { name: "Playoff bracket confirmation" })).toHaveCount(0);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible({ timeout: 45000 });
  await expect(page.getByText("Playoff source: Sleeper league settings", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await page.getByRole("combobox", { name: "Your team" }).selectOption({ index: 1 });
  await page.getByRole("combobox", { name: "Trade partner" }).selectOption({ index: 1 });
  await page.getByText("Trade settings", { exact: true }).click();
  await page.getByLabel("Fairness tolerance (%)").fill("25");
  await page.getByRole("button", { name: "Generate recommendations" }).click();
  await expect(page.getByText("eligible packages", { exact: false })).toBeVisible({ timeout: 45000 });
});
