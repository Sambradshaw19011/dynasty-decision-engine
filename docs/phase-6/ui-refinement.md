# Phase 6 UI refinement

## Feature relocation

| Original page | Current location | Capability |
| --- | --- | --- |
| Overview | League Overview | Imports by public Sleeper username or ID, selection, connection management, publication metrics |
| Top dynasty assets | Rankings | Searchable full rankings and player links. The duplicate teaser was removed. |
| Launch league outlook | League Overview | Full league comparison and explicit simulation. The duplicate teaser was removed. |
| Season Outlook | League Overview | Trial, seed and bracket controls, actual record, projected wins, postseason odds, chart, timing and coverage, strategy summary |
| Season Outlook | Trade Analyzer | Shared team and partner, strategy factors, starter ranks and age coverage, positional depth, volatility, record and seed distributions, paired recommendations |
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
