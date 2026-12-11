# Phase 6 UI refinement

## Feature relocation

| Original page | Current location | Capability |
| --- | --- | --- |
| Overview | League Overview | Imports by public Sleeper username or ID, selection, connection management, publication metrics |
| Top dynasty assets | Rankings | Searchable full rankings and player links. The duplicate teaser was removed. |
| Launch league outlook | League Overview | Full league comparison and explicit simulation. The duplicate teaser was removed. |
| Season Outlook | League Overview | Trial, seed and bracket controls, actual record, projected wins, postseason odds, chart, timing and coverage, strategy summary, team record and seed distributions |
| Season Outlook | Trade Analyzer | Shared team and partner, strategy factors, starter ranks and age coverage, positional depth, volatility and paired recommendations |
| League & Roster | Roster | Roster and horizon selectors, optimized starters, positional depth, member status and player links, age and picks |
| League & Roster | League Overview | League comparison with divisions, H0–H3 optimization, rank, filled slots, roster value and draft capital |
| Trade evaluator | Trade Analyzer | Generic and ownership-aware package building, multi-asset player/pick selection, pricing, fairness and before/after analysis |
| Rankings, player profiles, Draft Picks, Settings & Sources | Existing routes | Search, projections, weekly risk, history, pick estimates and model/scoring provenance |

## Shared state and valuation

The app owns a single league provider. It restores a valid public ID and a roster choice from browser storage, with the configured publication league as the initial default. Changing or disconnecting a league discards its simulation and roster selection. Results and requests are scoped to the league and publication; obsolete fetches are aborted and ignored. Simulation settings and the last run survive tab navigation in memory. Old `/league`, `/outlook` and league-bound trade links route into the shared workflow.

The imported Sleeper scoring and lineup settings are shown separately when incompatible. Published projections, values and draft estimates still use the configured warehouse scoring profile. The application can display incompatible rosters, and it blocks unsupported ownership-aware pricing and simulations. Generic comparison remains available.

The builder uses **receives** labels. Team 1's displayed assets become outgoing Side B in the API and Team 2's become outgoing Side A. Each ownership-aware picker is scoped to the opposite roster. Swapping in roster-aware mode moves both teams with their packages so the same assets remain with the same owners. Preview values use available published prices. The authoritative API calculates the final values and handles pick assumptions, ownership, duplicate assets and capacity limits where applicable. Recommendations use the existing heuristic pick and paired simulation logic. Loading a recommendation fills the builder for review.

Each side uses a single autocomplete for the player, defense and pick pool. Selecting one roster narrows only the opposite receiving panel. Selecting both enables roster impact. Selecting a result adds it directly. For a value-only comparison with one roster selected, an owned pick is submitted using its published scenario ID, while a two-roster comparison uses its ownership ID.

## SRS and remaining work

Navigation and layout changes preserve the applicable roster, player, pick, projection, trade, simulation, API and transparency requirements. See the [SRS matrix](requirements-verification.md). FR-007 still has an unresolved one-point D/ST discrepancy. Full historical fantasy draft outcomes and multi-season simulation remain limited. Production deployment, stakeholder review, full-data retraining and independent interval calibration replay retain their previous status.

[Phase 7 roadmap](../phase-7-roadmap.md) records the separate work for dynamic scoring, scoring-specific forecasting, publication caching and valuation. Browser-local scoring preferences do not drive analytical recalc.

## Verification

The pre-change baseline passed 129 Python tests and eight subtests, frontend lint and typecheck, and seven fixture browser checks with two live-only skips.

| Check | Final outcome |
| --- | --- |
| Python regression | 129 passed and eight subtests passed in 10.68 seconds. Two dependency deprecation warnings. |
| Frontend | ESLint, TypeScript and production bundle passed. The build emitted the two existing React Router directive warnings. JS was 279.01 kB, 88.45 kB gzip. |
| Fixture browser | 10 passed, three live-only skips, zero failures in 18.9 seconds. |
| Live browser | 8 passed, five fixture-only skips, zero failures in 34.3 seconds. Checked real player search, 12 rosters and three divisions, a prior-season incompatibility, live roster trades and package swapping, a 5,000-trial simulation and automated recommendations. |
| Integration | Read-only live API smoke returned 858 assets and 144 pick valuations. Disposable PostgreSQL publication and grants tests, Docker build and HTTP smoke passed. |
| Security | No server credential markers in the built JavaScript. npm audit and pip-audit reported zero known advisories. |
| Live performance | Two 5,000-trial fixed-seed requests produced identical outcomes in 3.606 and 3.394 seconds. Engine times were 0.280 and 0.301 seconds. Three ranking requests took 0.008–0.010 seconds and league loads took 0.657–1.286 seconds. |

Run `python -m pytest -q`, `npm --prefix frontend run lint`, `npm --prefix frontend run typecheck`, `npm --prefix frontend run build`, and `python -m tests.live_application` as applicable. See [README](../../README.md) for installation and the [completion report](completion-report.md) for warehouse and container smoke commands.

Run `npm --prefix frontend run test:e2e` for fixture mode. Set `PLAYWRIGHT_CAPTURE_UI=1` to capture the fixture screens. Set `PLAYWRIGHT_LIVE=1` and `PLAYWRIGHT_PHASE5_LIVE=1` for the live mode with an authorized configured league. Use `$env:NAME='1'` in PowerShell and `export NAME=1` in macOS/Linux shells. Set `PLAYWRIGHT_PYTHON` to the virtual environment interpreter if needed. Use a different test port via `PLAYWRIGHT_PORT` if the default 18774 is occupied.

The screenshot suite verifies layout widths of 1440, 768 and 390 pixels and captures desktop and mobile views from synthetic fixtures. Navigation wraps at narrow widths so all destinations stay visible.

The unified trade search follow-up passed the Python suite (129 tests and eight subtests), frontend lint/typecheck/build, 10 fixture browser checks and eight live browser checks. Trade regressions cover D/ST, draft-round searches, keyboard selection, partial and complete roster selections, correct outgoing assets and live roster impact.

## Screenshots

| Screen | Desktop | Mobile |
| --- | --- | --- |
| League Overview | [Desktop](screenshots/ui-refinement/league-overview-desktop.png) | [Mobile](screenshots/ui-refinement/league-overview-mobile.png) |
| Roster | [Desktop](screenshots/ui-refinement/roster-desktop.png) | [Mobile](screenshots/ui-refinement/roster-mobile.png) |
| Trade Analyzer, empty | [Desktop](screenshots/ui-refinement/trade-empty-desktop.png) | [Mobile](screenshots/ui-refinement/trade-empty-mobile.png) |
| Trade Analyzer, unified search | [Desktop](screenshots/ui-refinement/trade-search-desktop.png) | [Mobile](screenshots/ui-refinement/trade-search-mobile.png) |
| Trade Analyzer, evaluated package | [Desktop](screenshots/ui-refinement/trade-populated-desktop.png) | [Mobile](screenshots/ui-refinement/trade-populated-mobile.png) |
| Rankings | [Desktop](screenshots/ui-refinement/rankings-desktop.png) | [Mobile](screenshots/ui-refinement/rankings-mobile.png) |
| Player detail | [Desktop](screenshots/ui-refinement/player-detail-desktop.png) | [Mobile](screenshots/ui-refinement/player-detail-mobile.png) |
| Draft Picks | [Desktop](screenshots/ui-refinement/draft-picks-desktop.png) | [Mobile](screenshots/ui-refinement/draft-picks-mobile.png) |
| Settings & Sources | [Desktop](screenshots/ui-refinement/settings-desktop.png) | [Mobile](screenshots/ui-refinement/settings-mobile.png) |

## Final UI checklist

- [x] Shared navigation, league context, player details and legacy routes remain functional. Reusable sortable headers announce their direction. Local sort is stable with unavailable values last.
- [x] **League Overview:** Compact publication asset and draft coverage summaries use published counts, years, rounds and slot coverage. Freshness uses the actual timestamp and cutoff.
- [x] **League Overview:** Run or refresh the season simulation with 5,000 trials and seed 42 by default. Advanced inputs, manual bracket confirmation, methodology, coverage warnings and intervals remain available.
- [x] **League Overview:** Sort standings, league comparison and strategy by headers. Review actual records, projected wins, playoff and championship odds, lineup gaps and incomplete-rank reasons. Team record and seed distributions live here. Strategy displays Retooling.
- [x] **Rankings:** Default to trade-eligible assets. Advanced filters expose all or ineligible assets. Rank, asset, position, value and H0–H3 sort on the server before pagination, with query-state directions and offset reset.
- [x] **Roster:** Distinguish complete and partial values, projected starter fill and advanced strategy. Show actual active, bench, IR and taxi usage and capacity. Mark missing capacity, incomplete assignments and over-capacity.
- [x] **Roster:** Display optimized assignments in original slot occurrence order and real Sleeper assignments by original array index, including empty starters and open capacity. Sort asset rows or reset to league order. Preserve player links, depth, age coverage and pick ownership warnings.
- [x] **Draft Picks:** Show round average, early, middle, late and exact slots together when published. Expose historical draft-capital proxy and formula-based pricing with their limitations. Keep current policies.
- [x] **Trade Analyzer:** Keep generic and owned-asset search. Generate recommendations above the receiving panels, select one to populate both sides and invoke analysis, and switch recommendations without regenerating the list. Ignore obsolete requests and retain selected-package risk and paired outcome details. Record and seed distributions are on Overview.
- [x] **Settings & Sources:** Separate imported league settings from the active analytical publication. Keep scoring preferences, data provenance, model lineage and limitations.

[Analytical review items awaiting approval](functional-review-pending.md) · [SRS v1.2 verification](requirements-verification.md)

### Final verification commands

Run from the repository root with the configured virtual environment. PowerShell uses `npm.cmd` and `$env:NAME='value'` for the browser flags. macOS/Linux uses `npm` and `export NAME=value`.

```sh
python -m pytest -q
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run test:e2e
python -m tests.live_application
python -m scripts.smoke_phase6 http://127.0.0.1:8174 --live
```

Use `PLAYWRIGHT_CAPTURE_UI=1` for fixture captures. For authorized live browsers set `PLAYWRIGHT_LIVE=1` and `PLAYWRIGHT_PHASE5_LIVE=1`. Run the two modes separately. Set `PLAYWRIGHT_PYTHON` to the virtual environment interpreter on Windows. Browser verification used Chrome on Windows, isolated loopback ports and the existing FastAPI build.

Baseline at `ae2bbdd` passed 129 Python tests and eight subtests, lint/typecheck and nine fixture browser checks with four opt-in skips. Final Python regression passed 131 tests and eight subtests. Live API verified 858 assets and 144 pick estimates against the same publication. Twelve rosters returned display metadata, including the original QB, repeated RB and WR, TE, FLEX, SUPER_FLEX, K and DEF slot order. The read-only live smoke reproduced the same two fixed-seed 5,000-trial outcomes in 3.804 and 3.463 seconds.

The browser tests verify chronological pick ranges, sortable headers, positional empty markers, roster capacity, imported scoring compatibility, recommendation switching, and rejection of an obsolete analysis response. The fixtures use published-like synthetic slots and prices for screenshots. [Sleeper roster source](https://docs.sleeper.com/#getting-rosters-in-a-league)

Final Playwright results were 11 passed with three live-only skips in fixture mode (22.0 s) and eight passed with six fixture-only skips in live mode (34.6 s). Lint, typecheck and production build passed. The two existing React Router directive warnings remain. The new JavaScript bundle measured 288.76 kB (92.01 kB gzip). The local Docker build and HTTP smoke passed with the existing startup retry. The screenshot index lists 18 refreshed fixture images.

## Final presentation pass

| Page | Acceptance coverage |
| --- | --- |
| League Overview | Publication and successful league compatibility are dismissible, nonmodal notifications. They expire after five seconds of idle time and pause on pointer hover or keyboard focus. Incompatible leagues retain persistent warnings. The Year selector uses publication years, and the current-year caption explains remaining-season points. |
| Rankings, player details and trade comparisons | Forecast labels use the calendar years derived from the active publication. Existing ranking, valuation and forecasting calculations are preserved. |
| Roster | Active roster counts distinct occupied Sleeper starting assignments. Bench, IR and Taxi have separate capacity indicators. Team strategy and depth are adjacent on desktop and stack on small screens. Optimized lineup spans the content width. |
| Roster assets | Team Assets contains occupied starters in Sleeper order, then Bench, IR, Taxi and Draft Picks. Sorting can be reset. Unpriced and unmapped assets stay visible, and unknown pick slots read Undetermined. |
| Trade Analyzer | Both selected teams have named strategy, depth and coverage panels. Independent selection and receiving-side ownership remain in the builder. Before/after roster impact contains the existing team results. Paired outcomes and asset risk moved into a disclosure in recommendation analysis. The swap control was removed. |
| Settings & Sources | Publication counts and draft coverage remain available after the Overview notification expires. The imported league and analytical publication retain separate settings. |

Optimized lineup displays a published expected points-per-game rate when supplied, or divides that year's projected total by a positive projected games count from the same projection. The active publication's season projection contract currently supplies totals only. The UI displays a dash and explains the missing coverage. Synthetic fixtures verify both supported rate sources, the remaining-season and future-season cases, special teams, and missing or zero games.

The [screenshot index](#screenshots) links the 18 refreshed desktop and mobile fixture captures. The [SRS matrix](requirements-verification.md) records the affected requirements, and the [functional review](functional-review-pending.md) tracks the analytical decisions still pending.

The final pass returned 133 Python tests and eight subtests passing. Frontend lint, type checking and the production build passed. Playwright passed 14 fixture tests with three live-only skips and nine live tests with eight fixture-only skips. The read-only live API test covered 858 published assets, 144 pick estimates and the configured league's lineup and trade analysis. The final bundle measured 290.77 kB (92.55 kB gzip) with the existing React Router directive warnings.
