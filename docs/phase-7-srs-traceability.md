# Phase 7 SRS v1.2 traceability

The baseline is the attached *Dynasty Decision Engine Software Requirements Specification*, CSE 499, v1.2, November 6, 2026. The separately attached AGENTS.md directs the Phase 7 work and deliverables. The source SRS remains unchanged.

Section 18 labels FR-012 through FR-016 and FR-022 Must. The grading addendum in §31.3 groups those IDs as Stretch. The table records both and Phase 7 uses the §18 priority. Section 19 supplies modal language in the requirement text and no separate priority field. Verified refers to the cited functional evidence in its stated environment.

## Functional requirements (§18)

| ID | Exact requirement | Priority | Status | Implementation and evidence | Remaining action |
| --- | --- | --- | --- | --- | --- |
| FR-001 | Ingest historical NFL data. | Must | implemented-unverified | NFLverse loader modules and historical Phase 3 run | Repeat authorized full ingestion and compare source and loaded counts. |
| FR-002 | Ingest play-by-play data. | Must | implemented-unverified | PBP synchronization, archive and versioned manifests | Confirm full source-to-archive counts in the target environment. |
| FR-003 | Ingest player participation data. | Must | implemented-unverified | Participation source archives, enrich_usage.py, participation unit test | Replay historical archives. Current-season participation arrives after postseason. |
| FR-004 | Maintain player ID mappings. | Must | verified | Sleeper directory, bridge uniqueness and reviewed mappings, live reconciliation and Phase 7 API tests | Monitor upstream ambiguities and keep unresolved mappings out of analytics. |
| FR-005 | Store normalized NFL data. | Must | partial | Migrations 001–010 and their recovered baseline pass an empty PostgreSQL bootstrap. Normalized PostgreSQL records, views and object-storage Parquet cover current application needs. | Obtain instructor disposition on §8 physical table and persistence differences. |
| FR-006 | Configure league scoring. | Must | verified | Settings, browser-persisted published profile, X-Scoring-Profile, alternate half-PPR fixture | Launch has one live profile. Publish a separately scored and trained model to add another. |
| FR-007 | Calculate fantasy scoring. | Must | verified | Canonical scoring views, live TE-premium check, and disposable SQL known-stat fixtures for full PPR with TE premium and half PPR | Repeat known-stat replay before publishing another live scoring profile. |
| FR-008 | Engineer player usage/performance features. | Must | verified | src/features and prep/backtesting tests; prior historical feature extraction | Availability depends on source, season and player position. |
| FR-009 | Train and evaluate an ML model for future fantasy production. | Must | verified | Chronological baseline/holdout evaluation, published holdout evidence, model tests and successful checksum and dependency validation of all three stored artifacts | Preserve validated artifacts. Fresh production training was unnecessary for this phase. |
| FR-010 | Produce an expected future-production estimate and uncertainty information. | Must | verified | Four expected output horizons, position/horizon-specific published holdout error, and the supported weekly interval | Individual season intervals are unavailable; cohort error measures historical accuracy. |
| FR-011 | Calculate dynasty player valuation. | Must | verified | src/ml/valuation.py, replacement/discount explanations and published values | Keep the publication scope and model-based scale visible. |
| FR-012 | Analyze a dynasty roster. | Must §18 / Stretch §31.3 | verified | league_data and roster_report; 317 live identities over 12 teams | Three roster assets lack week-12 forecasts and values. |
| FR-013 | Analyze positional depth. | Must §18 / Stretch §31.3 | verified | Roster positional depth and starting-strength optimizer; exhaustive fixture comparison | Depth distinguishes known assets from modeled assets. |
| FR-014 | Analyze draft picks. | Must §18 / Stretch §31.3 | partial | Draft analyzer, source audit and project-owner-requested formula retained; draft fixture SQL | Empirical fantasy rookie outcomes await instructor amendment or matured outcomes. |
| FR-015 | Analyze proposed trades. | Must §18 / Stretch §31.3 | verified | Trades endpoint, ownership/duplicates/stale-publication regression and browser workflow | Trades remain hypothetical. |
| FR-016 | Show before/after trade analysis. | Must §18 / Stretch §31.3 | verified | Before/after production, depth, age, priced draft capital and coverage | Suppress incomplete starter deltas. Weekly and pick risk have different horizons. |
| FR-017 | Explain major analytical factors. | Must | verified | Player value formula, holdout error, contribution and draft provenance, trade factors | Keep evidence and limitations visible in demonstrations. |
| FR-018 | Provide data visualizations. | Must | partial | Historical scoring, usage, weekly ranges, roster depth and trade comparisons in React | Empirical fantasy draft outcomes are unavailable. Slot charts display modeled values. |
| FR-019 | Expose core functionality through a backend API. | Must | verified | FastAPI validation, structured errors, TestClient and browser workflows | Repeat targeted smoke on release host. |
| FR-020 | Validate external data. | Must | partial | Pipeline ingestion checks, canonical key constraints, database bootstrap and writer-fence tests | Full source-quality replay remains pending. |
| FR-021 | Produce reproducible calculations. | Must | verified | Stable keys, chronological inputs, artifact checksums and seeded simulation | Retain input versions, seed, profile and cutoff. |
| FR-022 | Use a manageable Monte Carlo/uncertainty component. | Must §18 / Stretch §31.3 | verified | src/application/season.py, capped trials and reproducibility tests | Simulation shows missing coverage and documented assumptions. |
| FR-023 | Support future-pick distribution modeling. | Should §18 / Stretch §31.3 | partial | Current uniform slot support and heuristic slot-value scenarios | Empirical future outcome distribution awaits amendment. |
| FR-024 | Support automated trade suggestions. | Stretch | verified | Bounded recommendation engine and season-outlook workflows | Support follows existing bracket and roster constraints. |
| FR-025 | Support advanced multi-season simulation. | Stretch | deferred optional | Rest-of-season team scenarios and four separate valuation horizons | Advanced multi-season team simulation remains future work. |

## Nonfunctional requirements (§19)

| ID | Exact requirement | Priority | Status | Implementation and evidence | Remaining action |
| --- | --- | --- | --- | --- | --- |
| NFR-001 | The application should be understandable to a non-technical dynasty manager. | Unclassified in §19 | blocked | Automated browser tests, keyboard navigation and user-facing status | Independent stakeholder usability and sign-off require a participant. |
| NFR-002 | Normal analysis requests should return within a reasonable time. | Unclassified in §19 | partial | Cold/warm application and synthetic engine performance in acceptance report | Repeat on release host. The SRS supplies no numeric threshold. |
| NFR-003 | Data-processing failures should be detected and reported. | Unclassified in §19 | verified | Pipeline journals, D/ST safety suite and structured upstream errors | Monitor deployed jobs. |
| NFR-004 | Frontend, API, business logic, analytics, and database responsibilities should remain separated. | Unclassified in §19 | verified | React, FastAPI, business logic, PostgreSQL, storage and offline model jobs | Maintain server-side database credentials. |
| NFR-005 | The same documented inputs and model version should produce reproducible results. | Unclassified in §19 | verified | See FR-021 and deterministic benchmark/seeded tests | Retain model, input versions and cutoff. |
| NFR-006 | Additional seasons should be addable without redesigning the full database. | Unclassified in §19 | implemented-unverified | Season-keyed tables and archive partitions; historical onboard evidence | Verify onboarding the next complete season. |
| NFR-007 | Secrets and credentials shall not be stored directly in source code. | Unclassified in §19 | verified | Ignored .env, backend secrets, build scan and server-only adapter | Confirm release environment permissions. |
| NFR-008 | Important database relationships shall be validated. | Unclassified in §19 | verified | Empty database bootstrap, canonical key constraints, scoring and draft publication SQL contracts, and pipeline checks | The existing Python writer-concurrency suite uses mocks. Stage coordinated load tests before enabling a new deployment. |
| NFR-009 | Major assumptions and uncertainty shall be visible to users. | Unclassified in §19 | verified | Coverage labels, modeling provenance, limits and draft/simulation assumptions | Retain transparent labels where evidence is absent. |
| NFR-010 | Architecture, data, models, testing, and limitations shall be documented. | Unclassified in §19 | verified | README, architecture, model notes, source inventory, dictionary and Phase 7 docs | Record target hosting and retrieval evidence as it becomes available. |

## Acceptance criteria (§27)

| Exact criterion | Evidence and status trace |
| --- | --- |
| The system can ingest and normalize required historical NFL data. | FR-001–005 |
| PBP and participation data can be transformed into player-level features. | FR-002–003, FR-008 |
| Player IDs are consistently matched across required datasets. | FR-004 |
| League scoring affects fantasy calculations. | FR-006–007 |
| An ML model produces a reproducible future-production estimate. | FR-009–010, FR-021 |
| The ML model is evaluated against a documented baseline. | FR-009 |
| The application communicates uncertainty around future outcomes. | FR-010, FR-022 |
| Player dynasty valuation incorporates ML output and league context. | FR-011 |
| A complete dynasty roster can be analyzed. | FR-012 |
| Positional depth can be analyzed. | FR-013 |
| A draft pick can be analyzed using historical outcomes. | FR-014, FR-023 |
| A proposed trade can be analyzed. | FR-015 |
| Trade analysis provides before/after comparisons. | FR-016 |
| Major factors contributing to analysis are displayed. | FR-017 |
| The frontend communicates with the backend API. | FR-019 |
| The backend communicates with the database and analytics layer. | FR-019, NFR-004 |
| The complete system can be demonstrated from data input through final analysis. | §31.10§31.11, release checklist |
| At least one stakeholder can use the application without the developer manually calculating the result. | NFR-001, stakeholder session pending |
| Project documentation explains data sources, assumptions, model evaluation, and limitations. | NFR-010 |

## Detailed requirements and demonstrations

| SRS section | Required behavior and demonstration | Evidence or remaining gap |
| --- | --- | --- |
| §§5, 17, 28, 31.5–31.8 | Frontend, API validation, business logic, analytics and data tier. JSON across the browser/server boundary and HTTPS when deployed. | FastAPI serves the React bundle and the application adapter exclusively makes warehouse requests. API paths vary from the examples in §17 as permitted. See the release checklist for the HTTPS gate. |
| §§6–7, 31.2 | Approved sources, roster/snap/schedule/draft context, 2016-onward participation target, schema/types/nulls/duplicates/dimension integrity, exact counts and replay. | Phase 2–3 records and updated source inventory give observed coverage. Fresh full ingestion and warehouse replay remain open. |
| §8 | Named dimensions and facts, stable keys, foreign keys, separated staging and derived field documentation. | Physical crosswalk below. Release SQL tests cover the draft publication relationships. |
| §§9–10 | Seasonal future production, chronological evaluation, candidate and baseline comparison, MAE/RMSE/R² and positional errors, uncertainty, Monte Carlo and contextual dynasty value. | Four production horizons with registry holdout evidence, positional replacement, week-level intervals and rest-of-season Monte Carlo. Real age/usage features influence model output. Replacement, age, recent usage and evaluation context surface in the profile. Individual annual intervals remain unsupported. |
| §§11, 31.10 | Save scoring and roster configuration and apply known passing, rushing, receiving, turnover, bonus, bench, taxi, IR and FLEX/SUPER_FLEX settings. Verify each supported format using known stats. | Browser selection persists a published configuration and API requests carry the profile UUID. Live imported league settings include bench, IR and taxi capacity. An unmatched scoring or lineup receives no roster valuation. Known format replay remains open. |
| §12 | Search by name or supported ID; identity, age, position, scoring history, usage, efficiency, trends, projected production, uncertainty and dynasty value. | Rankings and profile routes, canonical asset/player ID search, historical weekly scoring and usage, efficiency, model holdout error and risk. Roster-only unpublished assets keep identity and roster status. |
| §13 | Group roster, starting strength, positional depth, age, current/projected production, draft capital and explanatory factors. | League API and roster screen display separate priced counts, real recorded standings points, lineup forecasts and identified depth. Model and reserve scenario coverage are exposed separately. |
| §14 | Historical draft positions and associated outcomes, expected fantasy outcomes, ranges/scoring/position and small sample limitations. | Actual draft positions are ingested. Mature same-format outcomes are insufficient. Proxy and heuristic are disclosed and documented for amendment. |
| §§15–16 | Two-sided asset selection, hypothetical before/after and differences in depth, production, age and draft capital, uncertainty and explanations. Dashboard, search, profile, roster, trade, pick and settings screens. | Fixture and local browser flows, scoring isolation and ownership tests. League teams and picks remain read-only. Trade uses point estimates. |
| §16.1 | Historical production, usage trends, projected production ranges, roster depth, draft outcomes and trade visual comparisons. | Player week score and workload charts, weekly uncertainty chart, roster depth chart, draft slot curve and before/after change chart. Draft empirical outcome visualization remains open. |
| §§21–22 | Unit, database, API, pipeline, integration, end-to-end, stakeholder testing and source terms/attribution. | Acceptance report and data source register. Provider-specific raw redistribution approvals and stakeholder sign-off are pending. |
| §§25–26, 31.13 | Weekly increments and final December 12 target with December 16 course deadline. | Historical milestones are preserved as SRS schedule baseline. Remaining conditions are recorded in acceptance and release docs. |
| §§31.9–31.11 | Dashboard/profile GUI, observable success/failure and end-to-end final demonstration with data quality and model evidence. | Browser suite checks dashboard and profiles. Use the release checklist for the final walkthrough and independently observed stakeholder session. |

### Physical data crosswalk (§8)

| SRS objects | Current physical implementation |
| --- | --- |
| dim_player, dim_team, dim_season, dim_game | Same-name PostgreSQL dimensions |
| dim_position, dim_league, dim_scoring_settings, dim_draft | Position codes and controlled eligibility mappings; dim_fantasy_league; fact_league_scoring_settings; fact_fantasy_rookie_draft |
| fact_play, fact_player_participation, fact_snap_count | Versioned Parquet with normalized game/play IDs and derived player aggregates |
| fact_player_game, fact_player_season, fact_fantasy_player_game, fact_fantasy_player_season | fact_player_weekly_stats, v_player_season_features, canonical weekly scoring view, scoring-scoped annual aggregates |
| fact_draft_pick, fact_player_valuation | fact_fantasy_rookie_selection and draft valuation publications; current asset valuation view |
| fact_roster, fact_trade, fact_roster_analysis, fact_trade_analysis | Live public Sleeper ownership and calculated JSON analysis, with no persisted hypothetical transactions or reports |

### Primary use cases (§20)

| ID | Exact goal | Workflow and evidence |
| --- | --- | --- |
| UC-001 | Configure league-specific scoring and roster rules. | Open Settings, select and save a supported published configuration, then reload and inspect its rules and publication. Fixture browser verifies persistence; alternate scoring fixture rejects cross-profile league comparisons. |
| UC-002 | Understand current and projected player value. | Search, open profile, inspect history and usage, then see forecasts, evaluation and trade scale. Browser and read-only production API evidence. |
| UC-003 | Understand roster strengths and weaknesses. | Select a roster, inspect positional depth and starter production and check priced/missing coverage. Browser fixtures and live launch data. |
| UC-004 | Understand the historical and estimated value of a draft pick. | Choose year, round and slot. Inspect proxy/value scenarios and sample limits. Empirical historical outcome and distribution acceptance remains partial. |
| UC-005 | Compare the potential impact of a proposed trade. | Select two sides, submit, inspect ownership validation and see before/after production, depth, age and capital. Browser and API evidence. |

See [Phase 3 warehouse](phase3-warehouse.md), [Phase 7 player coverage](phase-7-player-coverage.md), [Phase 7 acceptance](phase-7-acceptance-report.md) and [Phase 7 proposed amendment](phase-7-srs-amendment.md).

## Original grading and verification wording

### 31.2 Section 2a — Must Have Functional Requirements

| Requirement ID | Must Have requirement | Success measure | Demonstration |
| --- | --- | --- | --- |
| FR-001–005 | NFL data ingestion, validation, player identity mapping, and normalized storage | Supported NFLverse data loads into the database; required records pass validation; supported player identifiers resolve consistently; unmatched records are reported rather than silently discarded. | Run the documented ingestion workflow and show load results, validation summary, and matched/unmatched player counts. |
| FR-006 | Configure league scoring | A user can select and save a supported scoring configuration, including the supported passing, rushing, receiving, turnover, and position-specific rules. | Configure a league, save it, reopen the settings, and show the saved scoring values. |
| FR-007 | Calculate fantasy scoring | For a defined test player/stat line, calculated fantasy points match a manually calculated expected result for the selected scoring format. | Select a player and scoring format; display the fantasy score and compare it with the documented test case. |
| FR-008 | Engineer player usage and performance features | The feature workflow produces the documented required features for eligible player-season records, with missing or unavailable features identified. | Open a player analysis view or feature summary and show production, opportunity, usage, and efficiency metrics. |
| FR-009 | Train and evaluate a future-production ML model | A reproducible training run completes and reports evaluation metrics against a simple baseline using a documented historical validation approach. | Run or load the model evaluation workflow and display MAE, RMSE, and R-squared where appropriate, plus baseline comparison. |
| FR-010 | Estimate future production and communicate uncertainty | The system returns an expected future-production estimate and a documented range or uncertainty indicator; it does not present the estimate as guaranteed. | Open a supported player profile and show the projection, uncertainty presentation, and explanation of its meaning. |
| FR-011 | Calculate dynasty player valuation | The valuation output uses documented model output and dynasty-relevant inputs, including league context, age/role or usage context, and uncertainty where available. | Compare two supported player profiles and show their valuations and the major contributing factors. |
| FR-017 | Explain major analytical factors | The application displays the principal inputs or factors used in a player or asset evaluation in understandable language. | Open an analysis result and identify the displayed factors contributing to the result. |
| FR-018 | Provide data visualizations | The application displays relevant historical production, usage, projection, or analysis visualizations with labeled axes/units where applicable. | Open a player profile and demonstrate at least one historical or projected chart with readable labels. |
| FR-019 | Expose core functionality through a backend API | The running frontend retrieves supported player and analytical results through the backend API; invalid requests return an appropriate error response. | Demonstrate a frontend request and a valid/invalid API request using the documented API interface. |
| FR-020–021 | Validate external data and produce reproducible calculations | The pipeline reports defined data-quality failures; repeating a calculation with the same documented inputs and model version produces the same result within the documented numerical tolerance. | Run the validation checks and repeat a scoring or valuation calculation using identical inputs. |

### 31.3 Section 2b — Stretch Functional Requirements

| Requirement ID | Stretch requirement | Success measure | Demonstration |
| --- | --- | --- | --- |
| FR-012–013 | Roster and positional-depth analysis | A configured roster can be displayed by position with starting strength, depth, age profile, and projected production where data is available. | Load or select a roster and display its positional groups and depth analysis. |
| FR-014, FR-023 | Historical draft-pick analysis and future-pick outcome distributions | A selected historical draft position returns relevant historical outcomes; supported future-pick estimates show an outcome range/distribution and disclose sample-size limitations. | Select a draft year/round/pick and display historical outcomes and the estimated distribution where supported. |
| FR-015–016 | Proposed trade and before/after analysis | A user can select assets on both sides; the system compares asset values and, when roster data is configured, displays before/after changes in projected production, positional depth, age profile, and draft capital. | Submit a sample trade and display both sides, valuation totals, and before/after roster comparison. |
| FR-022 | Manageable Monte Carlo uncertainty simulation | The system runs a documented simulation using model or historical uncertainty assumptions and produces a repeatable outcome distribution for a supported analysis. | Run the simulation for a supported player or asset and display the distribution and assumptions. |
| FR-024 | Automated trade suggestions | Where implemented, the system can generate candidate trade suggestions from available player/asset values and configured roster context; suggestions are clearly labeled as analytical candidates, not instructions. | Run the suggestion workflow on a sample roster and display the candidate suggestions and factors. |
| FR-025 | Advanced multi-season simulation | Where implemented, the system can simulate a documented multi-season scenario and display its assumptions and resulting range of outcomes. | Run a sample multi-season scenario and display the resulting output and assumptions. |

### 31.10 Section 4 — Verification and Testing

| Area | Verification procedure | Acceptance / failure criteria |
| --- | --- | --- |
| Data ingestion and mapping | Run ingestion on the documented dataset; compare source and loaded counts; inspect validation summary and player match/unmatched counts. | Required datasets load; no unexplained duplicate keys; unmatched records are reported; required joins pass. |
| League configuration | Save supported scoring and roster settings, navigate away, and reload the configuration. | Saved settings are returned accurately and used by subsequent scoring. |
| Fantasy scoring | Run a known-stat test case for each supported scoring format. | Calculated score equals the manually computed expected score within the documented precision. |
| Feature engineering | Generate features for a sample of eligible player-seasons and inspect output. | Required features are present or explicitly flagged unavailable; values match documented formulas. |
| ML training and evaluation | Run training/backtesting with a fixed data split and recorded model version. | Metrics are produced, baseline comparison is shown, and the run can be reproduced. |
| Projection and uncertainty | Retrieve a projection for a supported player. | Expected value and uncertainty/range are displayed with explanatory labels. |
| Dynasty valuation | Evaluate sample players with known inputs and change a supported league setting. | Valuation is returned, major factors are displayed, and relevant league context affects the result. |
| Roster analysis | Load a sample roster and request positional analysis. | Players are grouped by position and supported depth/age/projected-production results display. |
| Draft analysis | Select a historical draft position and request outcomes. | Historical outcome results display; unsupported or low-sample estimates are identified. |
| Trade analysis | Submit a sample trade with assets on both sides. | Both sides are valued and supported before/after changes are displayed. |
| API and integration | Call valid and invalid endpoints; use the frontend to retrieve results. | Valid requests return structured results; invalid requests return appropriate errors; frontend and API agree. |
| End-to-end demonstration | Complete the workflow from league configuration through player analysis and a team decision. | A stakeholder can complete the demonstrated workflow without the developer manually calculating the result. |
