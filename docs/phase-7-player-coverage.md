# Phase 7 player coverage

## Daniel Jones trace

The read-only launch league is `1312103420571705344`. Sleeper returned 12 actual rosters and placed asset `5870` on JWasham01’s roster 3. The Sleeper directory identifies the asset as Daniel Jones, quarterback. The bridge and canonical NFLverse player resolve GSIS `00-0035710` to `44ff4766-cf7d-436e-b13d-d3cceaba3ed1`. The season feature endpoint recorded 11 observations at 8.2509 scoring-profile fantasy PPG through the current data slice and 13 at 17.4185 PPG in 2025.

The 2026 week-12 NFLverse roster source marked him CUT for IND. The production candidate filter excludes CUT from the standard active, developmental, injured and reserve cohort. Week 13 shows him DEV for ATL. The application was reading names and positions from the valuation publication. Daniel Jones had no week-12 forecasts or valuation and therefore lost his identity at that join. The same defect affected Aaron Rodgers and Tyreek Hill.

The application now resolves the Sleeper directory first, retains the reviewed canonical player ID independently, and joins available forecasts and valuations by canonical player ID or a validated defense code. The published analytical position is used for modeled assets and the platform’s position remains separately available. Ambiguous matches and duplicate ownership are quarantined. Genuinely unknown IDs retain the original source ID with a reason. Existing D/ST assets and picks keep their distinct franchise and selection identities.

## Live reconciliation

Publication `6067857b-46a0-4986-af97-48481674d0a4`, 2026 week 12, and pick run `eb10af06-99fe-4695-9526-3f220f9c185e`. All 317 unique current roster IDs were present in Sleeper and in the warehouse directory. All 300 non-defense IDs had validated mappings and 17 distinct roster D/ST assets resolved directly. Before the fix, 314 had display identities through the publication and 3 had no published identity. After the fix, 317/317 display identities and ownership are available, 314/317 have four standard projections and a trade valuation, and there are no unknown or ambiguous roster identities.

| Analytical position | Rostered | Regular priced | Missing standard output | Wider publication |
| --- | ---: | ---: | ---: | ---: |
| QB | 47 | 45 | 2 | 107 |
| RB | 76 | 76 | 0 | 188 |
| WR | 114 | 113 | 1 | 310 |
| TE | 47 | 47 | 0 | 183 |
| K | 16 | 16 | 0 | 38 |
| D/ST | 17 | 17 | 0 | 32 |
| Total | 317 | 314 | 3 | 858 |

The absent standard outputs are Daniel Jones (`5870`), Aaron Rodgers (`96`) and Tyreek Hill (`3321`). The first two were CUT in the published week; the current source has no qualifying week-12 roster row for Hill. The standard publication contains 3,432 projection rows for 858 assets. A dual-position example has DB in Sleeper and a published WR position, reflected in the table. Missing model output remains null. True model and scoring zeros remain numeric zero.

With the expanded historical cohort model enabled, all 317 rostered assets have four forecasts and a regular application valuation. The week-12 launch API returned filled-lineup ranks and strategy classifications for all 12 rosters. JWasham01 ranked seventh and was classified as Retooling before simulation.

### Wider universe

The public directory and warehouse directory each contained the same 12,229 IDs. The stored bridge had 8,863 matched records and two rejected records. The source catalog includes inactive/retired records, rookies, veterans, IDP and non-scoring positions. A directory entry or Sleeper's active flag alone does not establish membership in an NFL roster cohort. Catalog crosswalk counts are keyed by **source IDs**. The model snapshot table above is keyed by **canonical assets**, so the counts differ when more than one source ID maps to a canonical player or the sources assign different positions.

| Sleeper position | Directory IDs | No bridge | Matched with no standard publication | Linked to publication |
| --- | ---: | ---: | ---: | ---: |
| QB | 474 | 127 | 239 | 108 |
| RB | 936 | 234 | 526 | 176 |
| WR | 1,791 | 539 | 947 | 305 |
| TE | 842 | 211 | 452 | 179 |
| K | 192 | 57 | 97 | 38 |
| DEF | 32 | 0 | 0 | 32 |

The detailed reproducible export breaks down every source position and active flag and lists the roster exceptions. Invoke `python -m scripts.audit_phase7_coverage --owner JWasham01 --source-id 5870 --universe` with an authorized read-only connection. Source flags are identity metadata. The projection cutoff and NFLverse assignments govern standard model eligibility. Fixture coverage explicitly includes rookies without mappings, injured/inactive assets, duplicate names, validation errors, refresh promotion, kickers, defenses and genuinely unknown IDs.

## Projections outside the standard publication

A cut player remains a normal dynasty asset after losing an NFL roster spot. The cut cohort uses up to 24 distinct comparable cuts with at least 12 peers. Eligible peers have the same position, occurred within four weeks of the target cut, and have three subsequent completed NFL seasons. Peers are ranked by prior-season fantasy production, prior-season appearances and cut-week proximity. Only completed score-profile seasons accepted by the canonical scoring coverage procedure are used. After that validation, absent regular-season stat appearances are true zero realized production. One peer contributes one rest-of-season and three full-season outcome observations.

For each path, convert positive points above the current positional replacement baseline to the existing trade scale using the same future-year discount and player-run anchor. The means of the peer outcomes provide the four production forecasts. The mean of the peer values becomes the player's regular trade value and is included in roster totals and the trade analyzer. The historical 10th and 90th percentiles and the observed return rate appear on the player profile. These report the peer sample and do not guarantee future production. Weekly simulations require team assignment and a supported weekly forecast.

A read-only week-12 run produced 414 fallback forecasts across 147 cut and 267 unassigned players. The candidate population includes supported canonical players with an exact-cutoff assignment or an observed scoring history in the prior three seasons, plus verified cuts. For a player without a cut event, the nearest peers have the same position and historical NFL roster assignment status at the corresponding cutoff. Unassigned peers must have observed prior-season production. Completed scoring coverage is verified before calculating remaining-season and three future-season outcomes. A source ID with no validated mapping cannot be attached to another player's history.

Jones and Rodgers each have 0.70 trade-scale points from comparable cuts, with forecasts of 0.00, 1.55, 12.12 and 6.89 fantasy points. Tyreek Hill had no verified cut at the current cutoff. His unassigned-player cohort forecasts 2.35, 4.04, 4.84 and 4.93 points and yields 0.09 trade-scale points. A run-scoped backfill supplies these values without a warehouse write. Future weekly publications attach the forecasts to their scoring profile and run. Standard projections take precedence whenever they are available.

Starter ranks compare teams that fill every starter slot with projected points. Forecast gaps elsewhere on those rosters remain visible. The League Comparison table shows the Phase 6 labels Contender, Contender — Win Now, Retooling and Rebuilder. Before a simulation the labels use roster evidence. When a simulation is selected, the comparison table and strategy panel share the same playoff-informed classification.

Regular weekly Sleeper refresh now uses the existing source-ID upsert. It retains identities omitted from later feed responses. The application caches the live directory for one day as a fallback for IDs absent from the stored copy. Warehouse/run failures, incompatible scoring, incomplete coverage and insufficient sample size are visible. Phase 7 ran the lookup and reserve calculation read-only.
