# Phase 5 Advanced Dynasty Decision Engine

Phase 5 extends the Phase 4 FastAPI and React application. The baseline is
`d3f465e4981cdb71699ce9e3e4419da20f9b4e8b`, which merged Phase 4 in PR #14 and
matched `origin/main` when implementation began. The repository contains
architecture and schema documents and the Phase 4 application notes. The
attached Phase 5 specification supplies the acceptance criteria and roadmap.

## Run locally

From the repository root, with Python 3.11 and Node installed:

```sh
python -m pip install -c requirements-phase3.txt -r requirements.txt -r requirements-app.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn src.application.api:app --host 127.0.0.1 --port 8174
```

Open [the application](http://127.0.0.1:8174/outlook) and select **Run simulation**.
The league ID defaults to the selected publication's Sleeper league. Use 5,000
trials and seed 42 to reproduce a scenario. Choose the confirmed bracket only
after checking the league's rules. Season outlook includes the team comparison,
a record and seed breakdown, and trade recommendations for two selected
rosters. Player detail displays weekly risk. Draft Picks and the Trade Evaluator
both offer the heuristic rookie slot curve.

Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` for live reads.
`APP_SCORING_SETTINGS_ID` selects the published scoring profile if multiple
profiles exist. `APP_ALLOWED_ORIGINS` is optional for cross-origin development.
Keep service credentials in the backend environment. The publication is a
prerequisite, and must match the season, team count, starter slot types and the
normalized scoring settings of the selected league. The application still
serves its existing Phase 4 routes.

Phase 5 adds no schema changes. It reads the schedules in `dim_game`,
`v_current_player_weekly_scores`, `fact_calculated_team_weekly_scores`,
`fact_player_weekly_injuries`, and the player and pick publications introduced
by migrations 006–010. Prepare a disposable database with the existing
repository migration sequence and seed it with an authorized publication for
live local testing. The browser fixture works without a warehouse. No remote
migrations or data writes were performed.

## Data, assumptions and API

| Endpoint | Inputs and outputs |
| --- | --- |
| `GET /api/leagues/{id}/season-outlook` | `trials` 100–5,000, `seed` 0–4,294,967,295, `bracket` unconfirmed/fixed/reseed. Returns publication, input and engine timings, per-team outcomes and strategy explanations. |
| `GET /api/leagues/{id}/trade-recommendations` | `roster_a`, `roster_b`, `fairness` 0–0.5, `trials` 100–1,000, seed, bracket and optional `pick_method`. Returns ranked two-sided packages and paired outcome comparisons. |
| `GET /api/assets/{id}/risk` | Returns scoring-scoped next-week projection, sample sizes, availability status, interval and rolling-baseline evaluation. Risk can be null. |
| `GET /api/draft-picks` | Keeps the Phase 4 filters and adds `method=heuristic` with slot-value range and discount. |
| `POST /api/trades/evaluate` | Keeps existing request fields and adds optional `pick_method=heuristic`. Owned picks keep original and current owner IDs. |

An independent input request loads only the selected league's public Sleeper
settings, rosters and regular matchups. Scoring history is batched by canonical
identity, scoring profile and year. NFLverse game weeks determine byes.
Sleeper scores, including commissioner overrides, are held fixed for settled
weeks. When supplied, observed win/loss/tie counts must reconcile with the
matchups. Forecasts for an unfinished week represent the whole week's matchup.
The service reports missing schedules, stale publications, insufficient
coverage and unsupported rules using the existing structured API error
envelope. No private league token or user roster writes are involved. Phase 4's
public read access is preserved. Results use `Cache-Control: no-store`, and
simulation outputs are computed on demand. The shared upstream caches contain
warehouse publications or resource-scoped public Sleeper responses. The
process allows two simultaneous analytics requests.

### 5.1 and 5.2 Season and playoffs

Use the published rest-of-season points divided by the NFL games after the
publication cutoff when the publication precedes the predicted week and the NFL
schedule supplies a denominator. Otherwise use mean observed points across the
last six appearances from the current and preceding season. The weekly rate is
held constant within each simulation run. Roster planning uses the maximum
prospective expected score over compatible slots. It excludes IR, taxi, bye,
out and doubtful players. Scores preserve negative outcomes. Draws use an
independent normal distribution with empirical standard deviations when
available. NFL team, injury and model coverage are incomplete for some
rostered assets. Vacant starter slots and unknown injury reports are counted.

Availability is a scenario assumption of 0% for out/doubtful, 70% for
questionable, 98% for probable, 99% for full, and 95% for unknown. Reports apply
only to their week. Unanticipated scratches score zero under the prospective
lineup policy. Simulation does not use hindsight substitutions. No
out-of-sample evidence currently justifies a player correlation estimate.
Published weekly rates may already reflect some availability adjustments and
the scenario adjustment can be conservative.

Seeding uses record with half credit for ties, points for and higher points
against, followed by a seeded draw for exact standings ties. League-median
games award an independent win, loss or tie using the same weekly scores.
Supported division formats promote division winners before wild cards.
Confirmed standard formats cover 2, 4, 6 and 8 playoff teams. Six-team formats
give the top two seeds a bye. Confirmed reseeding matches the best remaining
seed to the worst. A verified fixed bracket in progress preserves completed
winners. A completed bracket reports observed qualification and championship
outcomes. Custom commissioner overrides, two-week rounds, best ball and
unsupported division rules need additional rules or evidence. Exact
probability totals are checked in tests. Reported Wilson 95% intervals describe
finite trials. Prediction uncertainty is substantially broader and depends on
the projection and simulation assumptions.

### 5.3 Team direction

The configurable default cutoffs are 0.65 for contender and 0.25 for
rebuilder. Intermediate scores are middle/retool. A team without a current
starter rank is marked insufficient coverage. Available components are
renormalized using weights of 0.27 for playoff probability, 0.08 for
championship probability, 0.35 for immediate relative starter rank, 0.12 for
starter coverage, 0.03 for direct-slot depth, 0.07 for next-season rank, 0.03 for
the under-25 share of known player ages, and 0.05 for covered draft capital.
The team view also shows position depth and points over replacement, age
coverage, reasons and weekly volatility. These are strategy heuristics.

### 5.4 Trade recommendations

Search considers up to ten priced active players and five verified picks per
roster. Results use one or two legs per side, capped total package search,
canonical identities, roster capacity, non-worsening next-week slot coverage,
and the requested relative dynasty value tolerance. Packages that exchange
equivalent picks from the same draft tier are skipped. Both directions use the
trade evaluator's additive value scale. First-pass fit favors immediate
weekly points for contenders and picks for rebuilders. Ranking combines both
sides' fit, the weaker side's fit and a fairness penalty. It evaluates up to
five shortlisted packages with the same player-week random numbers as the
baseline. For each before/after difference it reports the paired mean and
sample standard error. Long-term trade value, immediate points and simulated
wins or postseason effects are separate. All changes are in-memory scenarios.

### 5.5 Risk and validation

The residual baseline forecasts each observed game from up to six preceding
appearances and needs at least three. It splits residuals by calendar week
into an earlier calibration slice and a later held-out slice. Position groups
require 30 residuals and otherwise use the pooled group. An interval requires
at least 15 calibration errors. The interval adds the empirical 10th and 90th
percentile errors to the weekly projection. It excludes availability outcomes.
Uncertainty transferred to the published-rate adapter has no direct coverage
claim. If residuals are sparse, the simulated spread uses max(2 fantasy points,
45% of the absolute forecast), and the risk display omits the empirical
interval. Held-out MAE and coverage apply to observed-game baseline forecasts.
The live D/ST batch returned 262 held-out residuals, MAE 4.69 and empirical
80% interval coverage of 79.0% on the configured scoring profile.

### 5.6 Rookie pick valuation

The optional heuristic starts round one at 50% of the raw player anchor,
scales each following round by 0.55, and slopes linearly from 100% of the
round's starting value at the first slot to 60% at the last. It discounts by
the publication discount, default 0.85, raised to the number of years ahead.
Each unknown slot is uniformly distributed over the published round or
early/mid/late support. Estimates display the mean and minimum to maximum.
Pricing is conditional on the current compatible pick publication and
supported linear rookie drafts. It uses no historical fantasy rookie
outcomes or NFL draft position. The Phase 4 published proxy remains selectable.

## Verification checklist

| Requirement | Verification |
| --- | --- |
| 5.1 Completed scores, deterministic legal lineups, custom scoring and byes | Repeated seeded outcomes, injury/bye and negative-score unit tests, observed scoring and TE premium/superflex API integration, plus configured league verification |
| 5.2 Probability invariants, seeding, sample intervals | Tests cover 2/4/6/8 teams, both bracket modes, divisions, median games, completed and in-progress playoffs, and a browser fixture table and chart |
| 5.3 Strategy contrasts and missing coverage | Contrasting and incomplete rosters, team selectors, reasons and position table |
| 5.4 Leg ownership, fairness, packages and no mutation | Unit and API tests include paired draws, multi-asset packages, no picks, self-trades, no roster mutation and the desktop/mobile suggestion flow |
| 5.5 Intervals, sparse samples, injury uncertainty and special positions | Chronological residual tests, live D/ST verification, K risk and injury fixture checks, and player-detail browser flow |
| 5.6 Ordering, ownership and trade integration | Tests cover slot/round ordering, future discount, uniform slot support, transferred picks, and heuristic trade comparison |
| 5.7 Access, limits, performance and UX | Scoring filter assertions, structured bad-input and schedule errors, database role fixture, no-store headers, row and trial limits, CI frontend checks, and Playwright at 1440 and 390 pixels |

Reproduce Python and frontend checks with:

```sh
python -m pytest -q
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run test:e2e
python -m scripts.benchmark_phase5
```

Playwright starts the built FastAPI app at `http://127.0.0.1:8174` with the
explicit test-only fixture by default. Set `PLAYWRIGHT_PYTHON` for the local
interpreter and `PLAYWRIGHT_CHROMIUM` to use installed Chrome. To run the
configured Phase 5 live browser case, set `PLAYWRIGHT_LIVE=1` and
`PLAYWRIGHT_PHASE5_LIVE=1` and filter Playwright to `configured league season`.

### Measured results

Synthetic 12 teams, 288 assets, 14 regular weeks plus three playoff rounds,
5,000 trials, seed 42. Windows and Python 3.11.7 runs took 1.616, 1.488 and
1.655 seconds, median 1.616 seconds. The engine met the under-10-second target.

Live read-only fixture-independent verification used the configured 2026
12-team league. It read 313 projected assets, 12 settled weeks and two
remaining regular weeks. Summed postseason probabilities were 6.0 berths and
1.0 champion across 5,000 trials in the confirmed fixed-bracket scenario. The
two 5,000-trial API requests took 11.245 and 12.630 seconds server-side,
including publication and league reads. The instrumented repeat took 1.188
seconds in the engine and 5.277 seconds in context acquisition. Cold
end-to-end latency exceeded 10 seconds. The trade endpoint returned five
suggestions on both runs, with wall times of 5.419 and 13.460 seconds.
The D/ST risk and heuristic pick endpoints also returned data.

The PostgreSQL publication and role contract ran in a disposable
PostgreSQL 16.4 container and passed. Baseline Python verification reported
111 passes and eight subtests. Phase 5 Python verification reported 129
passes and eight subtests. Frontend lint, typecheck, and build passed.
Playwright reported five passing fixture tests and one opt-in live test
skipped in the fixture run. The opt-in live browser test passed separately.
The existing read-only live application regression script and local Docker
image health and frontend smoke checks passed.

Sleeper documents the [public matchup and bracket API](https://docs.sleeper.com/)
and the [default playoff seeding and tiebreakers](https://support.sleeper.com/en/articles/2203518-how-do-playoff-teams-get-determined).

The browser fixtures produced [desktop](phase-5-screenshots/phase5-outlook-desktop.png)
and [mobile](phase-5-screenshots/phase5-outlook-mobile.png) screenshots.

Phase 6 production deployment and project submission are separate.
