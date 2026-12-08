# Phase 6 approved functional corrections

Issues 01, 03, 04 and 05 were implemented on PR #16. Issue 02 remains deferred by owner decision. The frontend, API, and configured publication were exercised locally. Production deployment and stakeholder acceptance remain separate.

## Issue 01 · Sleeper playoff rules

The API exposes the raw Sleeper settings, normalized mode and rule source. Supported leagues use the imported mode automatically. Qualification uses record, points for, higher points against, and division-winner priority under the standard Sleeper rules. Final exact ties use a seeded random draw. The league-median result applies only with a confirmed median-game setting. Conservative record bounds identify clinches and eliminations when they can be proven before the last game. The observed playoff field and settled championship override projections when a valid bracket is available. An incomplete or unsupported bracket can leave qualification available and championship unavailable. Supported in-progress fixed brackets use the published winner links.

The configured league returned six playoff teams, Week 15 start, three divisions, no median game, seed code 0 and round code 0. Its public bracket supplied fixed winner links and one-week rounds were selected by the round configuration. The 5,000-trial season simulation at seed 42 included remaining regular-season Weeks 13 and 14. Two repeated results matched by team. Qualification probabilities summed to six and championship probabilities summed to one.

The official documentation describes [bracket winner links](https://docs.sleeper.com/#getting-the-playoff-bracket), [division and qualification rules](https://support.sleeper.com/en/articles/2203518-how-do-playoff-teams-get-determined), and [fixed and reseeded behavior](https://sleeper.com/blog/how-do-fantasy-playoffs-work/). The [Sleeper web settings client](https://sleepercdn.com/js/bundle-ef4180582fbcd936f6f0db2076975fee.js?vsn=d) confirms seeding code 0 is Default and 1 is Re-seed. It also confirms round code 0 is one week per round, 1 is a two-week final, and 2 is two weeks per round. Fixture evidence covers both seeding modes. Unknown modes, unsupported playoff durations and prospective five- and seven-team championships receive explicit limitations. Qualification remains available where the field and qualification rules are known. The next live check for these boundaries is a compatible reseeded league or a commissioner-verified export.

## Issue 03 · One competitiveness policy

| Current factor | Weight | Future factor | Weight |
| --- | ---: | --- | ---: |
| Current optimized lineup strength | 35% | Next-season optimized lineup strength | 35% |
| Playoff qualification | 25% | Year-two optimized lineup strength | 25% |
| Championship | 20% | Year-three optimized lineup strength | 15% |
| Positional depth | 15% | Future draft capital | 15% |
| Lineup completeness | 5% | Long-term positional depth | 10% |

`competitiveness-v1` converts eligible lineup strength to the share of comparable league peers beaten plus half the share tied. One covered team cannot establish a percentile. Two tied teams and constant distributions score 0.50. Current depth sums positive best-player-over-replacement gaps and ranks the resulting value against covered peers. Long-term depth averages those sums across the three future projections. Draft capital ranks the sum of formula values against comparable covered teams, including zero when a roster verifiably owns zero picks. Probabilities and the fraction of filled projected lineup slots are used directly. Existing ranking eligibility and age-informed forecasts are inputs.

An axis needs a comparable lineup rank and 60% of its original weight. Available weights are renormalized and itemized when coverage is sufficient. Unknown odds contribute no weight. A reported zero probability contributes its original weight. The current axis is unavailable when no regular-season games remain. A high future score alone can support a provisional Retooling label. A proven eliminated team cannot receive a current-season contender label.

Both scores at or above 0.65 yield Contender. Current at or above 0.65 with future below 0.65 yields Contender — Win Now. Low current with high future yields Retooling. Two scores at or below 0.25 yield Rebuilder. Other scored cases are Retooling. For example, current 0.65 and future 0.64 yields Win Now at the default thresholds. Raising the high threshold to 0.66 changes that example to Retooling. Current 0.25 and future 0.25 yields Rebuilder at the default, while lowering the rebuild threshold to 0.24 changes it to Retooling. The connected league example near 0.65 changes classification with a one-point threshold adjustment. The weights and thresholds are provisional, with empirical calibration pending.

League Overview, Roster and both Trade Analyzer contexts use the same policy and selected simulation. Recommendations use that same policy and baseline inputs, with their existing trade objective weights. Recommendation before/after comparisons can use matched simulation inputs as well. Manual comparisons use the same policy with projections and draft inputs, with coverage disclosed. The live classifications and report values are recorded in the verification section.

## Issue 04 · Actual Sleeper roster fidelity

Team Assets uses the native order of `roster_positions` and each starter-array index, including repeated RB/WR slots, flex, superflex, K and DEF. Empty assignments remain in the API. The UI lists occupied slots and owned assets with capacity and coverage warnings. Duplicate or conflicting starter assignments are surfaced. Bench, IR, Taxi and Draft Picks retain their separate categories. The independent optimizer retains its canonical scoring slots and projects into original display order.

A live comparison against the public Sleeper roster endpoint matched all 12 starter arrays and all owned player/DST identities across the displayed categories. The first roster showed 11/11 starters, 9/9 bench, 3/4 IR, and 5/6 Taxi. The roster and draft APIs reconciled all 108 owned picks with Sleeper traded-pick ownership and the corresponding formula rows.

## Issue 05 · Formula-based draft values

`heuristic-v1` is the one pricing policy across Draft Picks, owned picks, roster totals, competitiveness, trade preview/evaluation, tier scenarios and automated recommendations. The active pick publication still supplies its identity and slot/estimate coverage, including stale-publication protections. The formula on the trade scale is:

```text
50 × 0.55^(round − 1) × 0.85^(draft year − publication season)
   × (1 − 0.4 × (slot − 1) / (team count − 1))
```

An undetermined owned slot uses the published round support with uniform weighting. Early, middle and late scenarios average the exact values over their respective supported slots. A scenario selected for a manual trade changes that leg’s assumed value. Roster capital continues to use the owned pick’s standard valuation unless the slot is known. Invalid formats and years produce no quote. Existing `published` and `heuristic` API method fields are accepted as compatibility aliases for the same production formula. Historical NFL draft-capital proxy code and publication artifacts remain available for research. The proxy and formula have no empirical validation against historical fantasy rookie draft outcomes.

The 2027 1.01 quote was 42.50 in Draft Picks and a live trade. All 144 live draft estimates were reconciled against owned picks and team totals, and all five recommendations for the sampled pair returned identical package totals after reloading through the evaluator.

## Verification and scope

The [SRS matrix](requirements-verification.md) retains FR-006, FR-007, FR-014 and FR-025 limitations. The next analytical implementation is Issue 02 after owner approval. Player mapping, model and forecast eligibility, roster ranking eligibility and ML publishing were outside this pass. Phase 7 remains separate.

| Live Sleeper roster ID | Classification | Current | Future |
| ---: | --- | ---: | ---: |
| 1 | Contender | 85.69% | 75.62% |
| 2 | Contender | 72.76% | 86.48% |
| 3 | Insufficient coverage | — | — |
| 4 | Retooling | 19.37% | 31.42% |
| 5 | Contender | 65.66% | 77.39% |
| 6 | Insufficient coverage | — | — |
| 7 | Retooling | 64.87% | 43.86% |
| 8 | Insufficient coverage | — | — |
| 9 | Retooling | 57.09% | 58.58% |
| 10 | Retooling | 11.25% | 31.02% |
| 11 | Rebuilder | 21.88% | 24.72% |
| 12 | Rebuilder | 23.36% | 9.32% |

Live results use 5,000 trials and seed 42. The nine scored teams had full current and future factor coverage. Three teams had 50% current and 15% future weight coverage and no eligible lineup percentile. Win Now is covered by the threshold fixtures.

### Browser screenshots

| Page | Desktop | Mobile |
| --- | --- | --- |
| League Overview | [Desktop](screenshots/functional-corrections/league-overview-desktop.png) | [Mobile](screenshots/functional-corrections/league-overview-mobile.png) |
| Roster | [Desktop](screenshots/functional-corrections/roster-desktop.png) | [Mobile](screenshots/functional-corrections/roster-mobile.png) |
| Draft Picks | [Desktop](screenshots/functional-corrections/draft-picks-desktop.png) | [Mobile](screenshots/functional-corrections/draft-picks-mobile.png) |
| Trade Analyzer | [Desktop](screenshots/functional-corrections/trade-populated-desktop.png) | [Mobile](screenshots/functional-corrections/trade-populated-mobile.png) |

The captures use deterministic fixtures. Live verification used the configured publication and Sleeper league through read-only requests.

### Test results

| Command | Result |
| --- | --- |
| `python -m pytest -q` | Baseline 133 passed with eight subtests. Final 148 passed with eight subtests. |
| `npm --prefix frontend run lint` and `npm --prefix frontend run typecheck` | Passed. |
| `npm --prefix frontend run build` | Passed with the existing React Router bundler warnings. |
| `npm --prefix frontend run test:e2e` with `PLAYWRIGHT_CAPTURE_UI=1` | 15 passed, three live-only skips. |
| `npm --prefix frontend run test:e2e` with `PLAYWRIGHT_LIVE=1` and `PLAYWRIGHT_PHASE5_LIVE=1` | Nine passed, nine fixture-only skips. |
| `python -m tests.live_application` | Read-only API integration passed. The configured publication returned 858 assets and 144 draft estimates. |
| `python -m scripts.smoke_phase6 http://127.0.0.1:8177 --live` | Read-only release smoke and seeded probability replay passed. |

To run from the repository root on Windows PowerShell with the configured virtual environment and `.env`:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn src.application.api:app --host 127.0.0.1 --port 8177
```

Open `http://127.0.0.1:8177`. Restart any earlier API instance before using its port with the revised frontend.
