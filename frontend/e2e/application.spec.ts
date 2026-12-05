import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const live = process.env.PLAYWRIGHT_LIVE === "1";

test("publication, rankings, history and pick curve", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "League Overview" }),
  ).toBeVisible();
  await expect(page.getByText(/Cutoff week \d+.*Published/)).toBeVisible();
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
  await page.getByRole("link", { name: "Draft Picks", exact: true }).click();
  await expect(
    page.getByText(/Provisional NFL draft-capital proxy/),
  ).toBeVisible();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await expect(page.getByRole("cell", { name: "Round average", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Early", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Exact slot", exact: true }).first()).toBeVisible();
  if (live)
    await page.screenshot({
      path: "test-results/screenshots/draft-picks.png",
      fullPage: true,
    });
  await page.getByRole("link", { name: "Settings & Sources" }).click();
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
  await page.getByRole("combobox", { name: "A search" }).fill("olave");
  await expect(page.getByRole("option", { name: /Chris Olave/ })).toBeVisible();
  await page.getByRole("combobox", { name: "A search" }).press("ArrowDown");
  await page.getByRole("combobox", { name: "A search" }).press("Enter");
  await expect(page.getByRole("button", { name: /Remove Chris Olave/ })).toBeVisible();
  await page.getByLabel("A search").fill("zzzzzzzzzzzz");
  await expect(page.getByText("No eligible assets match.")).toBeVisible();

  await page.goto("/roster");
  await expect(page.getByRole("combobox", { name: "Roster", exact: true }).locator("option")).toHaveCount(12);
  await page.getByRole("link", { name: "League Overview" }).click();
  const table = page.getByRole("table").filter({ has: page.getByRole("columnheader", { name: "Division" }) });
  for (const division of ["East", "North", "West"]) {
    await expect(table.getByRole("cell", { name: division, exact: true })).toHaveCount(4);
  }
});

test("a prior-season Sleeper import retains rosters and blocks incompatible analytics", async ({ page }) => {
  test.skip(!live || process.env.PLAYWRIGHT_PHASE5_LIVE !== "1", "Requires the configured live league.");
  const { profile } = await (await page.request.get("/api/profile")).json();
  const source = await page.request.get("https://api.sleeper.app/v1/league/" + profile.league_id);
  expect(source.ok()).toBeTruthy();
  const previous: string | undefined = (await source.json()).previous_league_id;
  test.skip(!previous || previous === "0", "The live league has no prior-season link.");
  await page.goto("/");
  await page.getByLabel("League ID", { exact: true }).fill(previous!);
  await page.getByRole("button", { name: "Find league" }).click();
  await page.getByRole("button", { name: /^Select / }).click();
  await expect(page.getByText(/League season differs from the published season/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Run simulation" })).toHaveCount(0);
  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Roster", exact: true }).locator("option").first()).toBeAttached();
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await expect(page.getByText(/League season differs from the published season/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Analyze trade" })).toBeDisabled();
});

test("one imported league and roster persist across pages, reload and disconnect", async ({ page }) => {
  test.skip(live, "Uses two mocked Sleeper import choices.");
  const profile = (await (await page.request.get("/api/profile")).json()).profile;
  const fixture = await (await page.request.get("/api/leagues/" + profile.league_id + "/analysis")).json();
  await page.route("**/api/leagues/import", route => route.fulfill({ json: { items: [
    { id: "101", name: "First league", season: "2026" },
    { id: "102", name: "Second league", season: "2025" },
  ] } }));
  let releaseOld!: () => void;
  const oldResponse = new Promise<void>(resolve => { releaseOld = resolve; });
  let markStarted!: () => void;
  const oldStarted = new Promise<void>(resolve => { markStarted = resolve; });
  await page.route("**/api/leagues/101/analysis?*", async route => {
    markStarted();
    await oldResponse;
    await route.fulfill({ json: { ...fixture, league: { ...fixture.league, id: "101", name: "First league" } } }).catch(() => {});
  });
  await page.route("**/api/leagues/102/analysis?*", route => route.fulfill({ json: {
    ...fixture,
    league: { ...fixture.league, id: "102", name: "Second league", season: 2025, compatible: false,
      differences: ["League season differs from the published season"], scoring_settings: { rec: 0.5 } },
    analysis: { status: "incompatible", teams: [] },
  } }));
  await page.goto("/");
  await page.getByText("Advanced simulation settings", { exact: true }).click();
  await page.getByLabel("Trials", { exact: true }).fill("100");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toBeVisible();
  await page.getByLabel("Import by").selectOption("username");
  await page.getByLabel("Sleeper username").fill("fixture");
  await page.getByRole("button", { name: "Find league" }).click();
  await expect(page.getByRole("button", { name: /Select First league/ })).toBeVisible();
  await page.getByRole("button", { name: /Select First league/ }).click();
  await oldStarted;
  await page.getByRole("button", { name: "Find league" }).click();
  await page.getByRole("button", { name: /Select Second league/ }).click();
  await expect(page.getByText("League season differs from the published season")).toBeVisible();
  releaseOld();
  await expect(page.getByRole("link", { name: "Second league" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Standings and probabilities" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Run simulation" })).toHaveCount(0);
  await page.getByText("Imported Sleeper scoring rules").click();
  await expect(page.getByRole("cell", { name: "0.5" })).toBeVisible();
  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Second league" })).toBeVisible();
  await expect(page.getByLabel("League ID", { exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  await expect(page.getByText("League season differs from the published season")).toBeVisible();
  await expect(page.getByRole("button", { name: "Analyze trade" })).toBeDisabled();
  await page.reload();
  await expect(page.getByRole("link", { name: "Second league" })).toBeVisible();
  await page.getByRole("link", { name: "League Overview" }).click();
  await page.getByRole("button", { name: "Disconnect league" }).click();
  await page.reload();
  await expect(page.getByText("Connect a league to see its rosters")).toBeVisible();
  await page.getByRole("button", { name: "Connect publication league" }).click();
  await page.getByRole("link", { name: "Roster", exact: true }).click();
  await page.getByRole("combobox", { name: "Roster", exact: true }).selectOption("2");
  await page.goto("/trade?mode=rosters");
  await expect(page.getByRole("combobox", { name: "Your team", exact: true })).toHaveValue("2");
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Your team", exact: true })).toHaveValue("2");
});

test("legacy analysis URLs remain usable", async ({ page }) => {
  await page.goto("/league");
  await expect(page).toHaveURL(/\/roster$/);
  await expect(page.getByRole("heading", { name: "Roster", exact: true })).toBeVisible();
  await page.goto("/outlook");
  await expect(page.getByRole("heading", { name: "League Overview" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Season outlook", exact: true })).toHaveCount(0);
});

test("read-only launch roster and multi-asset trade", async ({ page }) => {
  await page.goto("/league");
  await expect(page.getByRole("heading", { name: "Optimized lineup" })).toBeVisible();
  await expect(page.getByText("Compatible with the published valuation profile")).toHaveCount(0);
  await page.getByLabel("Forecast horizon").selectOption("1");
  await expect(page.getByRole("heading", { name: "Positional depth" })).toBeVisible();
  await page.getByRole("link", { name: "Trade Analyzer" }).click();
  const searchA = page.getByRole("combobox", { name: "A search" });
  const searchB = page.getByRole("combobox", { name: "B search" });
  const optionsA = page.getByRole("listbox", { name: "A search results" }).getByRole("option");
  const optionsB = page.getByRole("listbox", { name: "B search results" }).getByRole("option");
  await searchA.fill("DST");
  await expect(optionsA.filter({ hasText: /D\/ST/ }).first()).toBeVisible();
  await optionsA.filter({ hasText: /D\/ST/ }).first().click();
  await searchB.fill("2027 9th");
  await expect(page.getByText("No eligible assets match.")).toBeVisible();
  await searchB.fill("2027 1st");
  await optionsB.filter({ hasText: /2027/ }).first().click();
  await page.getByRole("button", { name: "Analyze trade" }).click();
  await expect(
    page.getByText("Absolute value difference", { exact: true }),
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
    page.getByRole("button", { name: "Analyze trade" }),
  ).toBeDisabled();
  const owner = page.getByRole("combobox", { name: "Your team", exact: true });
  const other = page.getByRole("combobox", { name: "Trade partner" });
  await owner.selectOption({ index: 1 });
  await searchA.fill("2027");
  await expect(optionsA.filter({ hasText: /2027/ }).first()).toBeVisible();
  await optionsA.filter({ hasText: /2027/ }).first().click();
  await searchB.fill("2028");
  const ownedPick = optionsB.filter({ hasText: /2028/ }).first();
  const ownedId = await ownedPick.getAttribute("data-asset-id");
  await ownedPick.click();
  const partial = page.waitForRequest(request => request.url().endsWith("/api/trades/evaluate"));
  await page.getByRole("button", { name: "Analyze trade" }).click();
  const partialBody = (await partial).postDataJSON();
  expect(partialBody.league_id).toBeUndefined();
  expect(partialBody.side_a[0].id).not.toBe(ownedId);
  await expect(page.getByText("Absolute value difference", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Reset package" }).click();
  await other.selectOption({ index: 1 });
  const profile = (await (await page.request.get("/api/profile")).json()).profile;
  const league = (await (await page.request.get("/api/leagues/" + profile.league_id)).json()).league;
  const ownerId = Number(await owner.inputValue());
  const otherId = Number(await other.inputValue());
  const owns = (id: number, asset: string) => league.teams.find((team: { id: number }) => team.id === id).members
    .some((member: { asset_id: string }) => member.asset_id === asset);
  await searchA.click();
  const aPlayers = optionsA.filter({ hasText: "Player / D/ST" });
  const incomingA = (await aPlayers.first().getAttribute("data-asset-id"))!;
  expect(owns(otherId, incomingA)).toBeTruthy();
  await aPlayers.first().click();
  await searchA.click();
  await aPlayers.first().click();
  await expect(page.getByRole("alert")).toHaveText("That asset is already selected.");
  await searchA.click();
  await aPlayers.nth(1).click();
  await searchB.click();
  const bPlayers = optionsB.filter({ hasText: "Player / D/ST" });
  const incomingB = (await bPlayers.first().getAttribute("data-asset-id"))!;
  expect(owns(ownerId, incomingB)).toBeTruthy();
  await bPlayers.first().click();
  const sent = page.waitForRequest(request => request.url().endsWith("/api/trades/evaluate"));
  await page.getByRole("button", { name: "Analyze trade" }).click();
  const body = (await sent).postDataJSON();
  expect(body.side_a[0].id).toBe(incomingB);
  expect(body.side_b[0].id).toBe(incomingA);
  expect(body.side_b).toHaveLength(2);
  await expect(
    page.getByRole("heading", { name: /roster impact/ }),
  ).toHaveCount(2);
  const team = page.getByRole("combobox", { name: "Your team", exact: true });
  const partner = page.getByRole("combobox", { name: "Trade partner" });
  const originalTeam = await team.inputValue();
  const originalPartner = await partner.inputValue();
  await page.getByRole("button", { name: "Swap teams and packages" }).click();
  await expect(team).toHaveValue(originalPartner);
  await expect(partner).toHaveValue(originalTeam);
  await expect(page.getByRole("heading", { name: /roster impact/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Analyze trade" })).toBeEnabled();
  await page.getByRole("combobox", { name: "Trade partner" }).selectOption("0");
  await expect(page.getByRole("heading", { name: /roster impact/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Analyze trade" })).toBeDisabled();
});

test("zero published values show a zero preview without dividing by zero", async ({ page }) => {
  test.skip(live, "Uses synthetic zero-price assets.");
  const source = await (await page.request.get("/api/assets?limit=2")).json();
  await page.route("**/api/assets?eligible=true**", route => route.fulfill({ json: {
    ...source,
    items: source.items.map((asset: object) => ({ ...asset, trade_value: 0 })),
  } }));
  await page.goto("/trade");
  await page.getByRole("combobox", { name: "A search" }).click();
  await page.getByRole("listbox", { name: "A search results" }).getByRole("option").filter({ hasText: "Player / D/ST" }).first().click();
  await page.getByRole("combobox", { name: "B search" }).click();
  await page.getByRole("listbox", { name: "B search results" }).getByRole("option").filter({ hasText: "Player / D/ST" }).nth(1).click();
  await expect(page.getByText("0.00 preview", { exact: true })).toHaveCount(2);
  await expect(page.getByText("No positive model value on either side.")).toBeVisible();
  await expect(page.locator("meter")).toHaveCount(0);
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

test("sortable rankings, ordered Sleeper slots and split settings", async ({ page }) => {
  test.skip(live, "Checks deterministic fixture starter order and explicit empty slot.");
  const response = await (await page.request.get("/api/profile")).json();
  const year = response.profile.season_id;
  await page.goto("/rankings");
  const season = page.getByRole("button", { name: String(year + 3), exact: true });
  await expect(season).toBeVisible();
  await season.click();
  await expect(page.getByRole("columnheader", { name: String(year + 3), exact: true })).toHaveAttribute("aria-sort", "descending");
  const first = page.locator("tbody tr").first();
  await expect(first).toContainText("Fixture QB 01");
  await season.click();
  await expect(page.getByRole("columnheader", { name: String(year + 3), exact: true })).toHaveAttribute("aria-sort", "ascending");
  await expect(first).toContainText("Fixture D/ST 30");
  await page.getByText("Advanced filters", { exact: true }).click();
  await page.getByLabel("Eligibility").selectOption("false");
  await expect(page.getByText("No assets match your filters.")).toBeVisible();
  await page.goto("/roster");
  const actual = page.getByRole("table").filter({ has: page.getByRole("columnheader", { name: "Lineup slot" }) });
  await expect(actual.locator("tbody tr").nth(1)).toContainText("SUPER_FLEX");
  await expect(actual.locator("tbody tr").nth(1)).toContainText("Empty");
  await expect(actual.locator("tbody tr").nth(3)).toContainText("DEF");
  await expect(actual.locator("tbody tr").nth(4)).toContainText("BN");
  await actual.getByRole("button", { name: "Asset", exact: true }).click();
  await page.getByRole("button", { name: "Reset to league order" }).click();
  await expect(actual.locator("tbody tr").nth(1)).toContainText("SUPER_FLEX");
  await expect(page.getByText("0/0 used; 0 available", { exact: false })).toHaveCount(2);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Active analytical publication" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Imported Sleeper league" })).toBeVisible();
});
