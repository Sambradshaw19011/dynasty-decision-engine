import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";

test("fixture season outlook, strategy and paired trades at desktop and mobile widths", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_LIVE === "1", "This scenario uses the explicit Phase 5 fixture.");
  await mkdir("test-results/screenshots", { recursive: true });
  await page.goto("/outlook");
  await expect(page.getByRole("heading", { name: "Season outlook" })).toBeVisible();
  await page.getByLabel("Trials", { exact: true }).fill("100");
  await page.getByLabel("Playoff bracket").selectOption("fixed");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await page.getByLabel("Sort teams").selectOption("championship");
  await expect(page.getByText("Playoff source is confirmed scenario", { exact: false })).toBeVisible();
  await page.getByText("Final record and seed distributions").click();
  await expect(page.getByRole("columnheader", { name: "Seed", exact: true })).toBeVisible();
  await page.getByLabel("Trade partner").selectOption("2");
  await page.getByLabel("Fairness tolerance (%)").fill("25");
  await page.getByRole("button", { name: "Find trade suggestions" }).click();
  await expect(page.getByText("eligible packages", { exact: false })).toBeVisible();
  await page.locator("details").filter({ hasText: /for Fixture|for 202/ }).first().locator("summary").click();
  await expect(page.getByRole("columnheader", { name: "Weekly points change" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: "test-results/screenshots/phase5-outlook-desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { name: "Team strategy" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: "test-results/screenshots/phase5-outlook-mobile.png", fullPage: true });
  await page.getByLabel("Playoff bracket").selectOption("unconfirmed");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText("Bracket rules require confirmation", { exact: false })).toBeVisible();
});

test("fixture injury risk and rookie slot valuation controls", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_LIVE === "1", "This scenario uses the explicit Phase 5 fixture.");
  await page.goto("/asset/00000000-0000-0000-0000-000000000001");
  await expect(page.getByText("Injury report questionable", { exact: false })).toBeVisible();
  await page.goto("/picks");
  await page.getByLabel("Pick valuation method").selectOption("heuristic");
  await expect(page.getByRole("columnheader", { name: "Slot value range" })).toBeVisible();
  await page.getByLabel("Estimate", { exact: true }).selectOption("early");
  await expect(page.getByText("2027 R1 early", { exact: true })).toBeVisible();
});

test("configured league season outlook and trade recommendations", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_PHASE5_LIVE !== "1", "Requires the configured live Phase 5 league.");
  await page.goto("/outlook");
  await expect(page.getByLabel("Sleeper league ID")).toHaveValue(/^\d+$/);
  await page.getByLabel("Trials", { exact: true }).fill("5000");
  await page.getByLabel("Playoff bracket").selectOption("fixed");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible({ timeout: 45000 });
  await expect(page.getByText("Playoff source is confirmed scenario", { exact: false })).toBeVisible();
  await page.getByLabel("Trade partner").selectOption({ index: 1 });
  await page.getByLabel("Fairness tolerance (%)").fill("25");
  await page.getByRole("button", { name: "Find trade suggestions" }).click();
  await expect(page.getByText("eligible packages", { exact: false })).toBeVisible({ timeout: 45000 });
});
