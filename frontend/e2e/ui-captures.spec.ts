import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";

test("capture the refined app in desktop and mobile viewports", async ({ page }) => {
  test.skip(process.env.PLAYWRIGHT_CAPTURE_UI !== "1" || process.env.PLAYWRIGHT_LIVE === "1",
    "Screenshot capture uses deterministic fixtures.");
  const directory = process.env.PLAYWRIGHT_CAPTURE_DIR || "test-results/ui-refinement";
  await mkdir(directory, { recursive: true });
  const capture = async (name: string) => {
    await page.setViewportSize({ width: 768, height: 900 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(768);
    for (const [width, height, suffix] of [[1440, 1000, "desktop"], [390, 844, "mobile"]] as const) {
      await page.setViewportSize({ width, height });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.screenshot({ path: `${directory}/${name}-${suffix}.png`, fullPage: true });
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
  };

  await page.goto("/");
  await page.getByText("Advanced simulation settings", { exact: true }).click();
  await page.getByLabel("Trials", { exact: true }).fill("100");
  await page.getByText("Advanced simulation settings", { exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Playoff bracket confirmation" })).toHaveCount(0);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await capture("league-overview");

  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Positional depth" })).toBeVisible();
  await capture("roster");

  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await expect(page.getByRole("combobox", { name: "A search" })).toBeVisible();
  await capture("trade-empty");
  await page.getByRole("combobox", { name: "A search" }).click();
  const searchResults = page.getByRole("listbox", { name: "A search results" });
  await expect(searchResults.getByRole("option").filter({ hasText: "Player / D/ST" }).first()).toBeVisible();
  await expect(searchResults.getByRole("option").filter({ hasText: "Pick" }).first()).toBeAttached();
  await capture("trade-search");
  await page.getByRole("combobox", { name: "Your team" }).selectOption({ index: 1 });
  await page.getByRole("combobox", { name: "Trade partner" }).selectOption({ index: 1 });
  await page.getByRole("combobox", { name: "A search" }).click();
  await page.getByRole("listbox", { name: "A search results" }).getByRole("option").first().click();
  await page.getByRole("combobox", { name: "B search" }).click();
  await page.getByRole("listbox", { name: "B search results" }).getByRole("option").first().click();
  await page.getByRole("button", { name: "Analyze trade" }).click();
  await expect(page.getByRole("heading", { name: /roster impact/ })).toHaveCount(2);
  await capture("trade-populated");

  await page.getByRole("link", { name: "Rankings", exact: true }).click();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await capture("rankings");
  await page.locator("tbody tr").first().getByRole("link").click();
  await expect(page.getByRole("heading", { name: "Weekly projection and risk" })).toBeVisible();
  await expect(page.getByText(/Injury report/)).toBeVisible();
  await capture("player-detail");

  await page.getByRole("link", { name: "Draft Picks", exact: true }).click();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await capture("draft-picks");
  await page.getByRole("link", { name: "Settings & Sources" }).click();
  await expect(page.getByRole("heading", { name: "Publication lineage" })).toBeVisible();
  await capture("settings");
});
