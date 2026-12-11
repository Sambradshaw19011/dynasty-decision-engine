# Mandatory Sleeper roster projection coverage

## Week 13 diagnosis

Read-only verification on December 11, 2026 used the configured Sleeper league, the live warehouse and the API's own roster resolver. The application pointed to player run `b925597b-671c-4dc8-941d-2cd9129c3667` at the completed Week 13 cutoff and to the correctly linked pick run `8f3f11ff-cf6a-4e31-8253-897b2fc9e4d0`. The configured scoring profile matched the league. The player run had 766 standard assets, 3,064 standard forecast rows and 480 historical cohort estimates.

Each exception below had a reviewed Sleeper bridge and canonical NFL identity. All 12 were first-year players, had no Week 13 NFLverse assignment under their GSIS ID, and were absent from both standard and run-scoped cohort forecasts. The standard snapshots require a supported NFL roster assignment at the exact cutoff. The historical fallback's candidate selection required an exact-cutoff assignment, a prior-season scored outcome, or a verified cut, leaving these players outside the fallback population as well. Eleven had some 2026 warehouse observations. Week 14 feed assignments existed for all 12, but Week 14 was incomplete. Moving the cutoff to use those assignments would change the publication's scoring lineage.

| Owner | Player | Sleeper | Canonical player | GSIS | Position | Slot | 2026 observed games |
|---|---|---|---|---|---|---|---:|
| Sambo861 | Ja'Kobi Lane | 13293 | bb20e491-8484-4390-8ad2-36c8efcaf684 | 00-0040870 | WR | Bench | 6 |
| Sambo861 | Cade Klubnik | 13303 | 3e34c739-793a-4c14-962f-b40ef38d2e55 | 00-0041056 | QB | Taxi | 1 |
| jakej55 | Matt Hibner | 13324 | b9810110-abd0-4926-8cfa-d0a768571138 | 00-0040879 | TE | Taxi | 8 |
| JWasham01 | Seth McGowan | 13424 | 6ab0dded-5547-4f07-b0c5-30c16f851725 | 00-0041125 | RB | Bench | 11 |
| Npatton25 | Deion Burks | 13333 | 8bd2488f-7a65-4b07-8647-e2589bc94a8a | 00-0041132 | WR | Taxi | 10 |
| BigSmoke2 | Mike Washington Jr. | 13305 | d7be3a05-8a08-4cca-9873-a5181caeb15d | 00-0040878 | RB | Starter | 12 |
| cadeonstott | Elijah Sarratt | 13268 | 2e5a69f5-7fcc-4eff-9059-6acf8fbc6057 | 00-0040876 | WR | Taxi | 1 |
| cadeonstott | Omar Cooper Jr. | 13276 | 6c0db939-1036-4187-9f5b-197dc55bbf61 | 00-0041511 | WR | Taxi | 4 |
| cadeonstott | Adam Randall | 13302 | 650faa19-6019-4fa6-8e18-ce69b1ad4e0b | 00-0040888 | RB | Bench | 0 |
| mgwasham | Kenyon Sadiq | 13330 | 571f5140-2d05-4e54-9f14-85b910080b6a | 00-0041032 | TE | Bench | 12 |
| GraceeHenrie | Fernando Mendoza | 13269 | 6ff57254-5c66-4d8c-8360-641ce60209d0 | 00-0041562 | QB | Bench | 4 |
| GraceeHenrie | Malik Benson | 13329 | 4559e1ab-ecff-4007-9b54-e9b95ff0edcb | 00-0040894 | WR | Taxi | 8 |

## Read-only candidate results

The candidate resolved all 314 unique assets over 12 rosters, including bench, IR and taxi. Coverage means four finite forecasts plus finite raw and normalized trade values. Current picks remained at 144 with zero stale rows, and all 32 published defenses had four horizons and a valuation.

| Position | Current coverage | Candidate coverage |
|---|---:|---:|
| QB | 46/48 | 48/48 |
| RB | 72/75 | 75/75 |
| WR | 109/114 | 114/114 |
| TE | 43/45 | 45/45 |
| K | 15/15 | 15/15 |
| D/ST | 17/17 | 17/17 |
| Total | 302/314 | 314/314 |

| Owner | Current coverage | Candidate coverage |
|---|---:|---:|
| BigSmoke2 | 25/26 | 26/26 |
| BuckeyeCoug | 23/23 | 23/23 |
| GraceeHenrie | 23/25 | 25/25 |
| JWasham01 | 29/30 | 30/30 |
| MAYEDIT | 23/23 | 23/23 |
| Npatton25 | 23/24 | 24/24 |
| Sambo861 | 26/28 | 28/28 |
| Wolfstromn | 25/25 | 25/25 |
| cadeonstott | 25/28 | 28/28 |
| jacoble22 | 25/25 | 25/25 |
| jakej55 | 27/28 | 28/28 |
| mgwasham | 28/29 | 29/29 |

The candidate roster analysis reported zero missing horizon entries. A 100-trial simulation completed with 314 weekly profiles, 42 of which used the remaining-season cohort rate for assets without a verified NFL assignment. A local browser running the unchanged frontend with the candidate reported zero missing-projection warnings in League Overview at all four horizons and opened the previously missing Mike Washington Jr. profile. The full validation-only publisher verified 3,064 standard forecast rows and the live 314-asset roster manifest at Week 13. Fixture tests additionally exercised rankings, player details, a trade, an added kicker, a second compatible league, later canonical mapping, and incompatible league behavior.

## Publication and live reconciliation

Standard forecasts and the existing validated player-specific cut and return estimates take precedence. When they lack a rostered player, the publisher and live application use completed historical outcomes from the same regular-season cutoff and scoring profile. A draft-round group can refine the limited-history cohort when at least 12 distinct peers exist. Otherwise it uses the position's limited-history, assigned or unassigned group, with broader positional evidence for thin samples. Kicker cohorts stay positional and D/ST uses the existing franchise models. H0 uses only points after the comparable cutoff. H1–H3 use the three completed seasons that follow. The value is the cohort mean of discounted above-replacement outcomes on the existing player/pick anchor. A cohort zero represents observed outcomes under the warehouse's completed scoring coverage.

Review-approved bridges take precedence, with a unique authoritative GSIS match used when there is no bridge record. A known supported Sleeper identity without a verified canonical match receives a deterministic source-scoped asset UUID and cannot borrow another player's history. A later verified bridge replaces that UUID in the reconciled roster. A canonical- or source-scoped fallback belongs to the selected run and scoring profile. Live reconciliation reads current membership through the existing short-lived Sleeper request cache and resolves any changes using precomputed run evidence, with no per-request historical cohort scans. League-specific ranking and asset endpoints accept an optional `league_id` alongside the existing scoring selection. The unchanged generic rankings UI uses its existing default publication league context.

The scheduled publisher validates the primary Sleeper league and any additional comma-separated IDs in the `PROJECTION_COVERAGE_LEAGUES` GitHub Actions variable before calling the write RPC. A required missing asset or unavailable historical evidence stops publication before the RPC. Migration 011 checks the coverage manifest and lineage before delegating to the existing transactional six-position publisher. Standard player scores, trained bundles, replacement levels, discount, linked pick calculations and weekly D/ST validation remain on their existing paths.

## Reproduction and rollout

```sh
python -m scripts.audit_phase7_coverage
python -m src.ml.cut_return --output /tmp/mandatory-roster-coverage-evidence.json
python -m scripts.audit_phase7_coverage --candidate-evidence /tmp/mandatory-roster-coverage-evidence.json
python -m src.ml.asset_inference publish --validate-only
python -m pytest -q
git diff 44084a3 --exit-code -- frontend
```

The cohort and audit commands make read-only warehouse and Sleeper requests. Use the existing fixture workflows for database and browser verification. The validation-only publisher additionally verifies the current model bundles, forecasts and exact outbound manifest without calling the publication RPC.

The launch owner's other current-season Sleeper league differed in team count, starter slots and scoring. The second compatible league is covered by fixtures. Verification with a second real compatible league requires an ID with a matching profile.

After owner approval, coordinate the backend release and migration 011 with the weekly job idle, run the existing player publication and linked pick publication steps, then rerun the roster audit and browser checks against the new pointer. Check the queued refresh's completed-week and D/ST safety results and verify zero stale picks. The live deployment and warning removal remain release acceptance checks.
