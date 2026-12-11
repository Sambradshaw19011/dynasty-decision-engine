import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const live = process.env.PLAYWRIGHT_LIVE === "1";

test("live overview shows classifications and the roster prices Daniel Jones", async ({ page }) => {
  test.skip(!live || process.env.PLAYWRIGHT_PHASE7_LEAGUE !== "1312103420571705344",
    "Requires the authorized launch league");
  await page.goto("/");
  const overview = page.getByRole("heading", {name:"League comparison",exact:true}).locator("..");
  await expect(overview.getByRole("columnheader", {name:"Classification",exact:true})).toBeVisible();
  await expect(overview.locator("tbody tr")).toHaveCount(12);
  await expect(overview.getByText("Unfilled lineup",{exact:true})).toHaveCount(0);
  await expect(overview.getByText("Rank unavailable",{exact:true})).toHaveCount(0);
  await expect(overview.getByText("Unavailable",{exact:true})).toHaveCount(0);
  await page.goto("/roster");
  await page.getByRole("combobox", { name: "Roster", exact: true }).selectOption("3");
  const player = page.getByRole("row", { name: /Daniel Jones/ });
  await expect(player).toBeVisible();
  await expect(player.getByText("QB", { exact: true })).toBeVisible();
  await expect(player.getByRole("link", {name:"Daniel Jones"})).toBeVisible();
  await player.getByRole("link", {name:"Daniel Jones"}).click();
  await expect(page.getByRole("heading", {name:"Daniel Jones"})).toBeVisible();
  await expect(page.getByText("Comparable free-agent outcomes", {exact:true})).toBeVisible();
  const screenshots = process.env.PLAYWRIGHT_PHASE7_SCREENSHOTS;
  if (screenshots) {
    mkdirSync(screenshots, { recursive: true });
    await page.goto("/");
    await expect(page.getByText(/Cutoff week \d+.*Published/)).toBeVisible();
    await expect(page.getByText("Loading publication…", {exact:true})).toHaveCount(0);
    await page.screenshot({ path: screenshots + "/dashboard.png", fullPage: true });
    await page.getByRole("link", { name: "Rankings", exact: true }).click();
    await page.getByLabel("Position").selectOption("QB");
    await page.locator("tbody tr").first().getByRole("link").click();
    await expect(page.getByRole("heading", {name:"Usage and efficiency"})).toBeVisible();
    await expect(page.getByText("Targets per game", {exact:true})).toBeVisible();
    await page.getByText("Historical forecast error", {exact:true}).click();
    await expect(page.getByRole("columnheader",{name:"MAE"})).toBeVisible();
    await expect(page.getByText("Loading publication…", {exact:true})).toHaveCount(0);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: screenshots + "/player-profile.png", fullPage: true });
  }
});

test("saved scoring profile and unavailable roster projections", async ({ page }) => {
  test.skip(live, "Uses the separate test league with a projection gap");
  await page.addInitScript(() => localStorage.setItem("dde.selected-league", "101"));
  await page.goto("/settings");
  const profile = page.getByLabel("Published scoring profile");
  await expect(profile.locator("option")).toHaveCount(2);
  await profile.selectOption({ index: 1 });
  const selected = await profile.inputValue();
  await page.getByRole("button", { name: "Save scoring profile" }).click();
  await expect(profile).toHaveValue(selected);
  await page.goto("/roster");
  const member = page.getByRole("row", { name: /Fixture Reserve QB/ });
  await expect(member).toContainText("No validated NFL mapping");
  await expect(member.getByRole("link")).toHaveCount(0);
  await expect(page.getByText("1 active assets without projections", {exact: false})).toBeVisible();
});

test("publication, rankings, history and pick curve", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "League Overview" }),
  ).toBeVisible();
  await expect(page.getByText(/Cutoff week \d+.*Published/)).toBeVisible();
  const comparison = page.getByRole("heading", { name: "League comparison", exact: true }).locator("..");
  await expect(comparison.getByRole("columnheader", { name: "Classification" })).toBeVisible();
  await expect(comparison.getByRole("cell", { name: /^(Contender|Retooling|Rebuilder)/ }).first()).toBeVisible();
  const strategy = page.getByRole("heading", { name: "Team strategy", exact: true }).locator("..");
  await expect(strategy.getByRole("columnheader", { name: "Why this classification?" })).toBeVisible();
  await expect(strategy.getByText(/factor coverage|Competitiveness factors/i)).toHaveCount(0);
  await strategy.getByRole("link", {name:"Strategy model details",exact:true}).click();
  await expect(page.getByRole("heading", {name:"Strategy model details"})).toBeVisible();
  await page.getByText("Competitiveness factors", {exact:true}).click();
  await expect(page.getByRole("columnheader", {name:"Weight",exact:true}).first()).toBeVisible();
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
    page.getByText(/Formula-based rookie slot curve/),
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
  await expect(page.locator("main").getByRole("status")).toHaveText("Scoring settings saved in this browser.");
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
  await expect(page.locator("main .notice").filter({ hasText: "Compatible with the published valuation profile" })).toHaveCount(0);
  await page.getByRole("combobox", { name: "Year", exact: true }).selectOption({ index: 1 });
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
  const partner = page.getByRole("combobox", { name: "Trade partner" });
  await expect(page.getByRole("button", { name: /Swap teams and packages/ })).toHaveCount(0);
  const contexts = page.locator(".trade-context h2");
  await expect(contexts).toHaveCount(2);
  const labels = await contexts.allTextContents();
  expect(new Set(labels).size).toBe(2);
  await partner.selectOption("0");
  await expect(contexts).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /roster impact/ })).toHaveCount(0);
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
  await expect(page.getByRole("heading", { name: "Team Assets" })).toBeVisible();
  const assets = page.getByRole("heading", { name: "Team Assets" }).locator("..");
  const actual = assets.getByRole("table").first();
  await expect(actual.locator("tbody tr").nth(1)).toContainText("K");
  await expect(actual.locator("tbody tr").nth(2)).toContainText("DEF");
  await expect(assets.getByRole("cell", { name: "Empty", exact: true })).toHaveCount(0);
  await expect(assets.getByRole("heading", { name: "Bench" })).toBeVisible();
  await actual.getByRole("button", { name: "Asset", exact: true }).click();
  await page.getByRole("button", { name: "Reset to league order" }).click();
  await expect(actual.locator("tbody tr").nth(1)).toContainText("K");
  await expect(page.locator(".capacity-summary li").filter({ hasText: "Active roster" })).toContainText("3/4");
  await expect(page.getByRole("columnheader", { name: "Points per game" })).toBeVisible();
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Active analytical publication" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Imported Sleeper league" })).toBeVisible();
});

test("publication and successful connection toasts dismiss without hiding settings", async ({ page }) => {
  await page.clock.install();
  await page.goto("/");
  const summary = page.getByRole("status", { name: "Publication summary" });
  const compat = page.getByRole("status", { name: "League compatibility" });
  await expect(summary).toBeVisible();
  await expect(compat).toBeVisible();
  await page.getByRole("button", { name: "Dismiss publication summary" }).click();
  await expect(summary).toHaveCount(0);
  const dismiss = page.getByRole("button", { name: "Dismiss league compatibility" });
  await dismiss.focus();
  await page.clock.fastForward(6000);
  await expect(compat).toBeVisible();
  await page.getByRole("link", { name: "Settings & Sources", exact: true }).focus();
  await compat.hover();
  await page.clock.fastForward(6000);
  await expect(compat).toBeVisible();
  await page.mouse.move(0, 0);
  await page.clock.fastForward(6000);
  await expect(compat).toHaveCount(0);
  await page.getByRole("link", { name: "Settings & Sources" }).click();
  await expect(page.getByText("Published fantasy assets", { exact: true })).toBeVisible();
  await expect(compat).toHaveCount(0);
});

test("year selector follows a non-2026 publication", async ({ page }) => {
  test.skip(live, "Overrides publication metadata for a deterministic future-year fixture.");
  await page.route("**/api/profile", async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.profile.season_id = 2031;
    await route.fulfill({ response, json: data });
  });
  await page.route("**/api/leagues/*/analysis?*", async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.profile.season_id = 2031;
    await route.fulfill({ response, json: data });
  });
  await page.goto("/roster");
  const year = page.getByRole("combobox", { name: "Year", exact: true });
  await expect(year).toHaveValue("2031");
  await year.selectOption("2034");
  await expect(page.getByText(/2034 projected points/)).toBeVisible();
});

test("team assets retain unpriced players and picks and roster panels adapt to viewport", async ({ page }) => {
  test.skip(live, "Overrides fixture roster coverage.");
  await page.route("**/api/leagues/*/analysis?*", async route => {
    const response = await route.fetch();
    const data = await response.json();
    const team = data.league.teams[0];
    team.layout.bench.push("unknown-bench");
    team.members.push({ source_id: "unknown-bench", name: "Unpriced bench player", mapping: "unmapped", position: "WR", status: "Bench", trade_value: null });
    team.picks.push({ id: "unpriced-pick", year: 2032, round: 2, slot: null, original_roster_id: team.id, trade_value: null });
    await route.fulfill({ response, json: data });
  });
  await page.goto("/roster");
  const strategy = page.getByRole("heading", { name: "Team strategy" }).locator("..");
  const depth = page.getByRole("heading", { name: "Positional depth" }).locator("..");
  const lineup = page.getByRole("heading", { name: "Optimized lineup" }).locator("..");
  await expect(strategy.getByText(/factor coverage|Competitiveness factors/i)).toHaveCount(0);
  await expect(page.getByText("Reasons and coverage", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("row", { name: /Unpriced bench player/ })).toContainText("—");
  await expect(page.getByRole("row", { name: /2032 2 Undetermined/ })).toContainText("—");
  const desktop = await Promise.all([strategy.boundingBox(), depth.boundingBox(), lineup.boundingBox()]);
  expect(desktop[0]!.y).toBeCloseTo(desktop[1]!.y, 0);
  expect(desktop[2]!.width).toBeGreaterThan(desktop[0]!.width + desktop[1]!.width);
  await page.setViewportSize({ width: 390, height: 844 });
  const mobile = await Promise.all([strategy.boundingBox(), depth.boundingBox(), lineup.boundingBox()]);
  expect(mobile[0]!.y).toBeLessThan(mobile[1]!.y);
  expect(mobile[1]!.y).toBeLessThan(mobile[2]!.y);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("roster loads with a server that predates starting capacity metadata", async ({ page }) => {
  test.skip(live, "Uses fixture starter and bench counts.");
  await page.route("**/api/leagues/*/analysis?*", async route => {
    const response = await route.fetch();
    const data = await response.json();
    for (const team of data.league.teams) delete team.layout.capacity.starting;
    await route.fulfill({ response, json: data });
  });
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/roster");
  await expect(page.getByRole("heading", { name: "Team Assets" })).toBeVisible();
  const capacity = page.locator(".capacity-summary");
  await expect(capacity.getByText("Active roster").locator("..")).toContainText("3/4 used");
  await expect(capacity.getByText("Bench").locator("..")).toContainText("1/1 used");
  expect(errors).toEqual([]);
});
