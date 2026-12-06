# SRS v1.2 requirements verification

The CSE 499 addendum in the supplied SRS v1.2 controls core/stretch priority where it differs from the earlier functional catalog. The table reports technical evidence. Stakeholder sign-off remains outstanding.

| ID | Priority | Requirement | Implementation | Evidence | Status | Explanation |
| --- | --- | --- | --- | --- | --- | --- |
| FR-001 | Core | Historical ingestion | src/ingestion, weekly NFLverse workflow | Warehouse counts and existing ingestion records | PASS | Live evidence establishes loaded history. No historical reload. |
| FR-002 | Core | Play-by-play ingestion | src/ingestion/nflverse, weekly DST refresh | Archive manifests and DST safety suite | PASS | Tracked archival manifests and read-only tooling. |
| FR-003 | Core | Participation ingestion | src/features, feature_sources | Phase 2 feature-source tests and warehouse guide | PASS | Archived participation used for eligible historical years. |
| FR-004 | Core | Identity mapping | bridge_player_ids; application/data.py | Roster API and bridge audit | PASS | Coverage is partial and surfaced. |
| FR-005 | Core | Normalized storage | database/migrations/001–005 | Live warehouse audit and SQL fixture | PASS | Season/week records and canonical relationships. |
| FR-006 | Core | Save supported scoring configuration | application/data.py; frontend Settings | Save and reopen browser regression, incompatible league warning | FAIL | Browser-local coefficients persist. They do not configure the active analytical publication. Dynamic scoring is deferred to Phase 7. |
| FR-007 | Core | Fantasy scoring | migration 003; scoring tables | 378 comparable player references and 33 team defenses | FAIL | Player and kicker comparisons passed. One D/ST special-teams recovery rule disagreed with the Sleeper reference. |
| FR-008 | Core | Usage and performance features | src/features | Phase 2/3 feature tests | PASS | Cutoff and missing-data fixtures. |
| FR-009 | Core | Model training and evaluation | src/ml/weekly_forecasts.py | Registry evidence and chronological fold tests | PASS | Existing registered metrics and tested training code. Full refresh execution remains open. |
| FR-010 | Core | Forecast plus uncertainty | application/risk.py; asset pages | Phase 5 risk tests and browser | PASS | Observed-game baseline coverage scope. |
| FR-011 | Core | Player valuation | src/ml/valuation.py | Six-position rank endpoints and replacement tests | PASS | League-scoped output. |
| FR-012 | Stretch | Roster analysis | application/analysis.py | Shared import, Roster view and live roster API | PASS | All twelve rosters resolve in the configured league. Incompatible imports show raw roster information. |
| FR-013 | Stretch | Positional depth | application/analysis.py; advanced.py | League and season strategy fixture | PASS | Coverage indicators visible. |
| FR-014 | Stretch | Historical and forward draft analysis | src/draft; application/pick_scenarios.py | Pick publications and browser | FAIL | Future estimates work. Historical fantasy pick outcomes are unavailable. |
| FR-015 | Stretch | Proposed trades | application/analysis.py | Trade Analyzer receives-to-sends browser assertion and live API | PASS | Multiple assets, duplicate checks and owned-asset selection. |
| FR-016 | Stretch | Before/after trade analysis | application/analysis.py | Roster browser trade comparison | PASS | Four horizons and roster effects. |
| FR-017 | Core | Explain principal factors | asset and settings pages; advanced.py | Desktop browser and strategy fixtures | PASS | Valuation, replacement and strategy context. |
| FR-018 | Core | Visualization | frontend Chart and outlook | Desktop/mobile browser | PASS | History and probability outputs. |
| FR-019 | Core | Backend API | application/api.py | Live smoke, schema and upstream tests | PASS | Structured validation and dependency errors. |
| FR-020 | Core | External data validation | src/ingestion, scripts/validate_phase6.py | Ingestion tests and audit | PASS | Coverage and missing data surfaced. |
| FR-021 | Core | Reproducible calculations | application/season.py | Identical live seed 42 and publication | PASS | Outcome replay ignores generation timestamp. |
| FR-022 | Stretch | Monte Carlo outcomes | application/season.py | League Overview and Trade Analyzer browser checks, 5,000-trial live smoke | PASS | Single-season scenarios, shared simulation and record/seed distributions. |
| FR-023 | Stretch | Future-pick distribution | application/pick_scenarios.py | Browser and pick fixture | PASS | Slot assumption ranges. Empirical rookie outcomes unavailable. |
| FR-024 | Stretch | Automated suggestions | application/recommendations.py | Fixture and live browser workflow | PASS | Paired trials and candidate constraints. |
| FR-025 | Stretch | Multi-season simulation | application/season.py | Season outlook and multi-horizon forecasts | FAIL | Simulation spans one season. |
| NFR-001 | Core | Usability | frontend | Desktop/mobile flows | PASS | Technical browser validation. Stakeholder review open. |
| NFR-002 | Core | Latency | application | Live timings and fixture benchmark | PASS | Measured 5,000-trial requests under ten seconds on the sampled league. |
| NFR-003 | Core | Failure detection | workflows and application/data.py | Retry tests and audit | PASS | Operators can inspect failures and stale output. |
| NFR-004 | Core | Separation | src/application, src/ml, frontend, database | Architecture and integration checks | PASS | Distinct layers. |
| NFR-005 | Core | Reproducibility | application/season.py | Live seed replay | PASS | Same publication and inputs. |
| NFR-006 | Core | Season extensibility | database and warehouse builders | Historical coverage and folds | PASS | Season/scoring namespaces. |
| NFR-007 | Core | Credentials | Docker context and server configuration | Build and audit checks | PASS | Server-side runtime access. |
| NFR-008 | Core | Database integrity | database/migrations | Disposable publication and grants contract | PASS | Live integrity review remains bounded. |
| NFR-009 | Core | Visible assumptions | frontend and risk | Browser fixture | PASS | Sampling and model limits documented. |
| NFR-010 | Core | Documentation | README and this folder | Completion report links | PASS | Operator, user and course materials. |

The [final UI checklist](ui-refinement.md#final-ui-checklist) adds evidence for FR-012/013 through slot-order and capacity metadata, FR-015/016 and FR-024 through package switching and stale-request tests, FR-022 through relocated distributions and methodology, and NFR-001/009 through sorting and responsive browser checks. These checks preserve the existing analytical scopes and acceptance statuses. [Pending functional review](functional-review-pending.md)

The [final presentation pass](ui-refinement.md#final-presentation-pass) adds evidence for roster capacity and owned asset visibility (FR-012/013), both teams' context and roster impact (FR-015/016), recommendation detail preservation (FR-024), and keyboard, mobile and publication feedback workflows (NFR-001/009). Existing requirement statuses remain in effect. [Pending functional review](functional-review-pending.md)

The approved functional correction pass adds live and fixture evidence for FR-012/013 (roster fidelity), FR-015/016 (shared pick values and before/after comparisons), FR-017 (strategy factors and coverage), FR-021/022 (ordinary Sleeper playoff rules and independent championship availability), and FR-023/024 (formula-priced pick scenarios and recommendation reload). FR-006 and FR-007 retain their scoring limitations, FR-014 retains its historical fantasy rookie outcomes gap, and FR-025 remains single-season. Ranking eligibility and forecast coverage are explicitly deferred under Issue 02. [Functional corrections report](functional-corrections-report.md)
