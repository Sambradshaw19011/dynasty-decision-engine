import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const live = process.env.PLAYWRIGHT_LIVE === "1";

test("publication, rankings, history and pick curve", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Dynasty overview" }),
  ).toBeVisible();
  await expect(page.getByText(/^Week \d+$/)).toBeVisible();
  await page.getByRole("link", { name: "Rankings", exact: true }).click();
  await page.getByLabel("Position").selectOption("D/ST");
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await expect(page.getByText("D/ST", { exact: true }).last()).toBeVisible();
  if (live) {
    mkdirSync("test-results/screenshots", { recursive: true });
    await page.screenshot({
      path: "test-results/screenshots/rankings.png",
      fullPage: true,
    });
  }
  await page.locator("tbody tr").first().getByRole("link").click();
  await expect(
    page.getByRole("heading", { name: "Historical fantasy scoring" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Projected fantasy points" }),
  ).toBeVisible();
  await page.goBack();
  await expect(page.getByLabel("Position")).toHaveValue("D/ST");
  await page.getByRole("link", { name: "Draft picks", exact: true }).click();
  await expect(
    page.getByText(/Provisional NFL draft-capital proxy/),
  ).toBeVisible();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await page.getByLabel("Estimate").selectOption("early");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByLabel("Estimate").selectOption("");
  await expect(page.locator("tbody tr").nth(1)).toBeVisible();
  if (live)
    await page.screenshot({
      path: "test-results/screenshots/draft-picks.png",
      fullPage: true,
    });
  await page.getByRole("link", { name: "Settings & sources" }).click();
  await expect(
    page.getByRole("heading", { name: "Publication lineage" }),
  ).toBeVisible();
});

test("scoring settings save and reopen in the same browser", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Passing touchdowns").fill("6");
  await page.getByLabel("Tight end reception premium").fill("0.75");
  await page.getByRole("button", { name: "Save scoring settings" }).click();
  await expect(page.getByRole("status")).toHaveText("Scoring settings saved in this browser.");
  await page.reload();
  await expect(page.getByLabel("Passing touchdowns")).toHaveValue("6");
  await expect(page.getByLabel("Tight end reception premium")).toHaveValue("0.75");
});

test("configured league shows live players, all rosters and its three divisions", async ({ page }) => {
  test.skip(!live || process.env.PLAYWRIGHT_PHASE5_LIVE !== "1", "Requires the configured live league.");
  await page.goto("/rankings");
  await page.getByLabel("Search assets").fill(" olave ");
  await expect(page.getByRole("link", { name: "Chris Olave", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Chris Olave", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Chris Olave" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Historical fantasy scoring" })).toBeVisible();

  await page.goto("/trade");
  await page.getByLabel("A search").fill("olave");
  await expect(page.getByLabel("A add asset").locator("option", { hasText: "Chris Olave" })).toHaveCount(1);
  await page.getByLabel("A search").fill("zzzzzzzzzzzz");
  await expect(page.getByText("No eligible assets match.")).toBeVisible();

  await page.goto("/league");
  await expect(page.getByRole("combobox", { name: "Roster", exact: true }).locator("option")).toHaveCount(12);
  const table = page.getByRole("table").filter({ has: page.getByRole("columnheader", { name: "Division" }) });
  for (const division of ["East", "North", "West"]) {
    await expect(table.getByRole("cell", { name: division, exact: true })).toHaveCount(4);
  }
});

test("league IDs can be cleared and replaced in simulation and roster-aware trade", async ({ page }) => {
  await page.route("**/api/leagues/1/**", (route) =>
    route.fulfill({ status: 404, json: { error: { detail: "Sleeper league ID 1 was unavailable." } } }),
  );
  await page.goto("/outlook");
  const id = page.getByLabel("Sleeper league ID");
  await expect(id).toHaveValue(/^\d+$/);
  await id.fill("");
  await expect(id).toHaveValue("");
  await id.fill("1");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("alert")).toHaveText(/league ID 1 was unavailable/);

  await page.goto("/trade");
  await page.getByLabel("Roster-aware comparison").check();
  await expect(id).toHaveValue(/^\d+$/);
  await id.fill("");
  await expect(id).toHaveValue("");
  await id.fill("1");
  await expect(page.getByRole("alert")).toHaveText(/league ID 1 was unavailable/);
});

test("read-only launch roster and multi-asset trade", async ({ page }) => {
  await page.goto("/league");
  await expect(
    page.getByText("Compatible with the published valuation profile"),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Optimized lineup" }),
  ).toBeVisible();
  await page.getByLabel("Forecast horizon").selectOption("1");
  await expect(
    page.getByRole("heading", { name: "League comparison" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Trade evaluator" }).click();
  await expect(
    page.getByLabel("A add asset").locator("option").nth(1),
  ).toBeAttached();
  await page.getByLabel("A add asset").selectOption({ index: 1 });
  await page.getByLabel("B asset type").selectOption("pick");
  await expect(
    page.getByLabel("B add asset").locator("option").nth(1),
  ).toBeAttached();
  await page.getByLabel("B add asset").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Evaluate packages" }).click();
  await expect(
    page.getByText("Difference (A − B)", { exact: true }),
  ).toBeVisible();
  if (live) {
    mkdirSync("test-results/screenshots", { recursive: true });
    await page.screenshot({
      path: "test-results/screenshots/trade.png",
      fullPage: true,
    });
  }
  await page
    .getByRole("button", { name: /Remove / })
    .first()
    .click();
  await expect(
    page.getByRole("button", { name: "Evaluate packages" }),
  ).toBeDisabled();
  await page.getByLabel("Roster-aware comparison").check();
  await expect(
    page.getByLabel("A roster").locator("option").nth(2),
  ).toBeAttached();
  await page.getByLabel("A roster").selectOption({ index: 1 });
  await page.getByLabel("B roster").selectOption({ index: 2 });
  await page.getByLabel("A add asset").selectOption({ index: 1 });
  await page.getByLabel("B add asset").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Evaluate packages" }).click();
  await expect(
    page.getByRole("heading", { name: /roster impact/ }),
  ).toHaveCount(2);
});

test("mobile navigation and keyboard focus", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/rankings");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await expect(
    page.getByRole("heading", { name: "Dynasty rankings" }),
  ).toBeVisible();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByLabel("Search assets").fill("zzzzzzzzzzzz");
  await expect(page.getByText("No assets match your filters.")).toBeVisible();
});
