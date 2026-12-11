# Phase 7 acceptance report

**Assessment:** roster identity repair, application changes, clean application-schema bootstrap and local release build verified. Full SRS acceptance remains open for the draft-history amendment, independent stakeholder testing and release-host verification. Phase 6 was accepted by the project owner except for player coverage. Phase 7 made no production database writes and did not push, merge or deploy.

**Baseline:** Initial Phase 7 work started from `main` at `0b8e5f9` (Phase 5 merge). The working tree now incorporates the completed Phase 6 revision `8b0ad5e` and its application design alongside the Phase 7 changes. **Evidence date:** December 8, 2026. Local Windows runner, Python 3.11.7, Node 24.15.0, Chrome via Playwright, Docker 29.8.1 and PostgreSQL 16 in a disposable container. The Dockerfile uses Node 22 and Python 3.11.

## Requirement summary

| Priority | Verified | Implemented, unverified | Partial | Blocked | Deferred optional |
| --- | ---: | ---: | ---: | ---: | ---: |
| Functional Must, §18 | 15 | 3 | 4 | 0 | 0 |
| Functional Should | 0 | 0 | 1 | 0 | 0 |
| Functional Stretch | 1 | 0 | 0 | 0 | 1 |
| Nonfunctional, §19 | 7 | 1 | 1 | 1 | 0 |

See the [traceability matrix](phase-7-srs-traceability.md) for every ID, exact wording, priority overlap with §31, implementation and remaining evidence. No deviation has instructor approval on file.

## Verification

After incorporating the Phase 6 revision, the combined Python suite passed 153 tests and eight subtests. Frontend lint and build passed. Playwright passed 16 fixture tests with five mode-gated skips, then verified Daniel Jones and the reserve estimate in the restored roster design against the live read-only league. The dashboard and player screenshots below show the restored design. The table retains the earlier Phase 7 checks and identifies their environments.

The subsequent cut-player valuation update made 316 of 317 rostered assets priced through the normal application paths. Live API verification returned twelve rankings and twelve classifications, and an owned trade proposal accepted Daniel Jones at 0.702172. The earlier separate reserve-estimate evidence below describes the prior Phase 7 implementation.

| Command or check | Environment | Observed result |
| --- | --- | --- |
| `..venvScriptspython.exe -m pytest -q` | Local Python, repository fixtures and mocks | 134 passed and 8 subtests passed. Two dependency deprecation warnings. The initial `.venv-2` attempt failed collection due to missing FastAPI, PyArrow and ML extras; the repository's fitted `.venv` resolved it. |
| `npm.cmd --prefix frontend run lint`, `run typecheck`, `run build` | Local Node | Passed. Vite emitted two dependency-level React Router directive warnings. |
| `rg -l 'SUPABASE_SERVICE_ROLE_KEY|service_role' frontend/dist` | Built frontend | No matches. |
| `npm.cmd --prefix frontend run test:e2e` with local `PLAYWRIGHT_PYTHON`, `PLAYWRIGHT_CHROMIUM` and a free `PLAYWRIGHT_PORT` | Fixture backend and local Chrome | 6 passed, 2 live-only cases skipped. Verified scoring choice persistence, named unavailable asset, projections/history, draft curve, trades, mobile navigation, risk and seeded simulation. A parallel early run encountered an occupied local port; the configurable test port removed that conflict. |
| Same browser command with `PLAYWRIGHT_LIVE=1`, launch league ID in `PLAYWRIGHT_PHASE7_LEAGUE` and the exact-run `APP_CUT_SCENARIO_FILE` | Local server and browser; live read-only Sleeper and warehouse | 4 passed, 4 mode-gated skips. Verified Jones’s name, QB position and separate reserve estimate; completed launch rankings, history, picks, roster and trade. |
| `npm.cmd --prefix frontend run test:e2e -- --grep 'configured league season outlook'` with `PLAYWRIGHT_LIVE=1` and `PLAYWRIGHT_PHASE5_LIVE=1` | Local application and live read-only league | 1 passed. 5,000-trial season outlook and paired recommendation workflow. |
| `psql -v ON_ERROR_STOP=1 -f tests/sql/phase4_draft_fixture.sql -f database/migrations/009_phase4_draft_pick_valuation.sql -f database/migrations/010_phase4_draft_pick_invariants.sql -f tests/sql/phase4_draft_publication.sql` | Disposable PostgreSQL 16 fixture | Passed. Checks publication ancestry, stale behavior, pick distribution and read permissions. |
| `psql -v ON_ERROR_STOP=1 -f tests/sql/phase7_bootstrap.sql -f tests/sql/phase7_scoring.sql` | Empty disposable PostgreSQL 16 | Passed migrations 001–010, known-stat scores for two configurations and privilege assertions. The initial migration-only probe failed at 003 because the legacy scoring tables had never been checked in. The repaired clean bootstrap uses the reviewed schema-only extraction of those objects and the existing scoring functions. |
| `PYTHONPATH=. python tests/live_application.py` with `PHASE7_LAUNCH_AUDIT=1` | Local ASGI TestClient, live read-only services | Passed readiness, six positions, roster reconciliation, players, usage/model evidence, 144 pick values, a free trade and a roster-aware trade. |
| `python -m scripts.audit_phase7_coverage --owner JWasham01 --source-id 5870 --universe` | Live read-only warehouse and public APIs | Reconciled 317 unique assets across 12 rosters and all 12,229 source records. 314 regular valuations and three unavailable. See the [coverage evidence](phase-7-player-coverage.md). |
| `python -m src.ml.cut_return --output <private-file>` | Read-only published scoring, historical outcomes and NFLverse roster feed | Produced 148 current-cutoff reserve estimates. Daniel Jones was present with the empirical return and valuation evidence described below. |
| Download stored offensive, kicker and D/ST models; compare SHA-256 and invoke `load_bundle` | Live read-only storage with pinned local ML dependencies | All three checksums and loaders passed. Models trained through 2025, with 16, 4 and 4 position/horizon holdout entries respectively. No retraining performed. |
| Inspect managed warehouse season IDs and private archive object prefixes | Live read-only catalog and storage listing | 2005–2026 canonical season IDs and PBP keys, 2005–2025 weekly rosters and red-zone aggregates, 2013–2025 snaps, and 2016–2025 participation. Inventory verifies presence, while full re-ingestion and every source row count remain pending. |
| `docker build -t dynasty-app-phase7-local .` and disposable image `TestClient` smoke of `/` and `/api/health` | Local Docker, no service secrets passed for packaging check | Passed. This is local container readiness evidence. |

In the live 12-team superflex, full-PPR, one-point TE-premium profile, T.J. Hockenson’s 2026 week-12 stat line had 5 receptions, 73 receiving yards and 1 receiving TD. Manual scoring gives `5 × (1 + 1) + 73 × 0.1 + 1 × 6 = 23.3`. The canonical score and receiving breakdown both returned 23.3. Disposable SQL verified 23.3 for the same TE line under TE premium, 15.8 under half-PPR, and 26.0 for a QB passing, rushing and turnover line under both. The alternate application fixture verified profile isolation and incompatible-league handling. The launch warehouse has one trained live configuration.

## Performance

Local TestClient with the real configured warehouse and public Sleeper, no concurrent application load. One cold readiness request took 7.937 s. Four launch league-analysis reads took 2.053, 1.785, 1.621 and 1.691 s, median 1.738 s. Single player usage and projection-evaluation samples were 0.218 s and 0.203 s. A separate synthetic engine benchmark, `python -m scripts.benchmark_phase5`, used 12 teams, 288 assets and 5,000 trials for three runs. Results were 1.504, 1.605 and 1.524 s, median 1.524 s. Timing excludes network for the engine benchmark. The SRS does not specify a numeric response target. Hosted percentiles and concurrent workload remain unmeasured.

## Use case results

| SRS use case | Result |
| --- | --- |
| UC-001 Configure league | Saved and reloaded a supported profile in the fixture browser. A mismatch blocked roster valuation. Confirmed one live publication and manually reconciled an actual scoring result. |
| UC-002 Analyze player | Verified live history, usage, four forecasts, holdout error and valuation. Weekly risk and unavailable data are covered by fixture evidence. |
| UC-003 Analyze roster | Verified 12 rosters and all identities live. Existing lineup, positional depth, age, pick ownership and standings are available. Partial starter totals are labeled. |
| UC-004 Analyze draft pick | Tested draft year/round/slot and scenario selection. The proxy and heuristic produce linked trade-scale values. Empirical outcome acceptance remains partial pending the amendment. |
| UC-005 Analyze trade | Verified free and roster-aware proposals live, with ownership and stale/invalid request tests. The interaction returned before/after outputs without roster mutation. |

The [dashboard](phase-7-screenshots/dashboard.png) and [player profile](phase-7-screenshots/player-profile.png) were captured from the locally served application using the live configured publication. They supply the final screen evidence for §31.9.

## Open release and acceptance items

1. Obtain instructor disposition on the proposed rookie-draft and physical-storage amendment. The rookie class has 60 selections and no complete outcomes at the model cutoff. The current valuation formula is preserved.
2. Schedule a dynasty stakeholder’s independent walkthrough and capture feedback. Automated desktop/mobile browser checks do not satisfy the human acceptance criterion.
3. Confirm the authorized release target. Clean application-schema provisioning is tested. Configure the managed data sources, secrets, and existing D/ST safety operations before enabling any scheduled staging refresh.
4. Run the next authorized coordinated weekly refresh, verify the publication and picks pointers, deploy the reviewed image over HTTPS, and run hosted readiness/browser acceptance. The local reserve estimate is scoped to one immutable run. The current production publication was not rewritten.
5. Retain source validation and season coverage evidence on future ingestion. Review provider-specific raw redistribution terms for the intended deployment audience.

See the [release checklist](phase-7-release-checklist.md), [source register](data_sources.md) and [proposed amendment](phase-7-srs-amendment.md) for operational details.
