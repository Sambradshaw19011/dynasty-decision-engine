# Phase 3: warehouse-wide ML feature inventory and validation

## What is actually covered

The canonical Supabase warehouse has 17 public application/pipeline tables.
Five immutable Parquet families in `nflverse-data` hold the historical bulk sources.
Training uses **completed** 2005–2025 seasons; the ongoing 2026 season is
not treated as a completed annual label. Backup, staging and recovery-test
copies are never added as training observations.

| Storage family | Seasons available | Current role |
| --- | --- | --- |
| `play_by_play/` | 22 (2005–2026) | Raw situational features; REG completed games only |
| `feature_sources/weekly_rosters/` | 21 (2005–2025) | Historical player positions and source identity mapping |
| `feature_sources/snap_counts/` | 13 (2013–2025) | Offensive snaps, snap share; unmatched values stay unknown |
| `feature_sources/participation/` | 10 (2016–2025) | Observed offensive play participation; not individual routes |
| `feature_sources/red_zone_player_games/` | 21 (2005–2025) | Rushing/receiving red-zone and goal-line opportunities |

### PostgreSQL table responsibilities

| Table | Contribution |
| --- | --- |
| `dim_player` | Canonical identity, age, draft capital, experience |
| `dim_sleeper_player` | Sleeper identity and current league integration; **not** future-known historical status |
| `bridge_player_ids` | Cross-system identities and ambiguous-match review |
| `dim_season` | Season cutoff and current/incomplete season flag |
| `dim_team` | Team identities and organization context |
| `dim_game` | REG game membership, venue, opponent, scores, final-game eligibility |
| `fact_player_weekly_stats` | Detailed weekly production, rates, volatility and trends |
| `fact_player_weekly_injuries` | Historical injury report frequencies; not proven games missed |
| `fact_calculated_player_weekly_scores` | League-specific fantasy scores, annual targets and baselines |
| `fact_calculated_team_weekly_scores` | D/ST scoring and opponent context for future modeling |
| `fact_team_fumble_events` | Canonical D/ST recovery classification, team ball-security context |
| `fact_league_scoring_settings` | Scoring configuration and interpretation of labels |
| `dim_fantasy_league` | League/roster context for personalized valuations |
| `fact_scoring_calculation_runs` | Scoring version and canonical-run lineage, not an ML predictor |
| `fact_pbp_game_ingestion_status` | Source-processing coverage and completeness, not an ML predictor |
| `pipeline_runs` | Refresh/provenance audit and failure detection, not an ML predictor |
| `dst_refresh_operations` | Defensive score recovery/backup audit, not an ML predictor |

**Database usefulness does not require placing IDs, pipeline timestamps, credentials,
ingestion diagnostics or current status into a historical prediction feature.**
Doing so could introduce identifiers with no predictive meaning, duplicated samples,
leakage or false historical information.

## Implemented training architecture

- `src/features/export_training.py` exports 52 explicitly allowlisted
  annual inputs and season-aligned 2005–2024 next-season labels.
- `src/ml/backtest.py` derives 32 additional exact-year historical features
  and compares 10 model baselines using rolling origins.
- `src/features/warehouse_features.py` derives 105 new columns, grouped as:
  **46 weekly statistics, 30 weekly trends, 5 team/context metrics,
  21 play-by-play situational metrics, and 3 snap-share metrics**.
- `src/features/apply_warehouse.py` insists on an exact player-season
  cohort match, writes isolated training datasets, and never overwrites
  existing validated Phase 2 exports.
- `src/ml/ablate_warehouse.py` compares each group and leave-one-out
  variants, tuning Ridge alpha on 2016–2021 rolling origins, with
  2022–2024 reported separately as previously inspected evaluation years.
- Direct 2026–2028 historical-season models and discounted valuations
  are **experimental research artifacts**; they are neither market trade
  prices nor current 2026 in-season rankings.

## Verified full run, December 2, 2026

[Complete warehouse workflow](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46867714347)
passed: unit tests, 21 annual source extracts, exact 11,713 player-season
joins, 157 base+warehouse inputs, 981,797 non-null new feature values,
group ablation, and experimental 2026–2028 horizon valuations.

The first Ridge group-selection run chose team context and alpha 20
based on 2016–2021 MAE (40.305 versus baseline alpha 50 at 40.378).
That is only about 0.18% lower error. Its 2022–2024 MAE 37.887 was
slightly *worse* than baseline 37.808. All 157 Ridge features were
also worse in that selection window. Additional data is available,
but the simple combined Ridge estimator has **not** demonstrated a
reliable accuracy gain from the expansion.

`extra_sum_fumbles` and `extra_sum_fumbles_lost` have zero non-null
values throughout the archived weekly-stat feature coverage: no fake
zero fills are made. Detailed offense participation is historical
2016+ only. Play-by-play role-specific fields are structurally
inapplicable for many other positions. Temporal eligibility requires
each feature to be known as of its feature-season end.

Promotion of a new model requires meaningful chronological improvement;
the current 1% relative selection MAE rule is a conservative project
engineering gate, **not** a statistical significance test or proof on a
new untouched test set. No production model/league settings/scoring
tables have been changed by this research.

## Open work beyond this PR

- Compare XGBoost/LightGBM/CatBoost and two-stage models on the expanded
  feature store; run positional starter and rank-specific ablations.
- Treat zero-observed-source columns as unavailable, inspect missingness
  by year/position, improve participation/route matching and opponent
  defensive context.
- Build league-configurable dynasty replacement ranks, superflex and
  TEP support, 2026 in-season models and rookies. Evaluate K/D/ST
  separately instead of relabeling offensive player models.
- Promote an ML model only after it wins a defensible out-of-time
  evaluation, then add production inference/API integration and refresh
  scheduling with source completeness/freshness gates.

## Weekly production forecasts

Weekly QB, RB, WR and TE snapshots use the corresponding NFLverse weekly
roster and finalized schedule. Roster eligibility includes reserve, inactive,
and developmental players with a canonical NFLverse ID or matched Sleeper mapping. Off-roster players
who recorded production during a completed season contribute to their annual
historical outcomes. A roster player without a stat line has missing production
features. An absent score on a recorded stat line represents zero points in the
canonical scoring pipeline. Source coverage counts are available in
`weekly_feature_coverage.csv`.

Training compares a production baseline, ridge, histogram gradient boosting,
and a two-stage observed-games and points-per-game model. Candidate selection
uses average chronological validation MAE by position and horizon. The policy
is separately evaluated by selecting from earlier folds whose target seasons
had completed before each evaluation fold. The annual full-warehouse backfill
also compares XGBoost, LightGBM, and CatBoost. Limited-history players receive
the historical position and cutoff-week cohort mean. No probability or
prediction interval is published.

The **Weekly D/ST Refresh** workflow runs source refresh, canonical offensive
scoring, completed-week validation, and projection publication in that order.
Register the season and scoring configuration’s offensive bundle using the
weekly snapshot, forecast and registry CLIs before running the workflow’s
manual `train-and-publish` operation. The manual `publish` operation retries inference with the
current registered bundle. Inference reads the active season and three prior
seasons and reuses the registered preprocessing and model pipelines. Scheduled publication uses the warehouse current season. Register a bundle
for that season before its first scheduled publication.

Apply database migrations 006 and 007 before first use. Model
artifacts live under `phase3/weekly-models/` in the private `nflverse-data`
bucket. The registry stores the checksum, feature names, training cutoff,
scoring configuration, dependency versions, selected candidates and holdout
metrics. Training verifies that loading a saved artifact reproduces the
current-season predictions.

Server-side consumers read `v_current_player_projections` and
`v_current_player_dynasty_valuations` scoped by `scoring_settings_id`. Horizon
0 is remaining current-season production. Horizons 1–3 are full subsequent
regular seasons. The publication pointer advances transactionally after
four-horizon, ranking, identifier and constraint checks. Repeating an identical
publication returns the existing run. If inference or publication fails, the
previous pointer stays in place. The views require a server-side service-role
connection.

Dynasty valuation fills the league's eligible starter slots, including flex and
superflex, to maximize projected points separately for each horizon. The best
unassigned player at each position defines replacement. Positive points above
replacement are discounted by `discount ** horizon` (default 0.85) and summed.
Ranks break ties by canonical player ID. The highest value is scaled to 100.
Team count and lineup slots come from the fantasy league dimension.

## Kicker and team-defense forecasts

The production workflow registers separate kicker and team-defense bundles
alongside the existing four-position offensive bundle. Historical snapshots
start in 2005. Kicker eligibility uses the season's weekly roster and the
canonical player crosswalk. Kicker features include field goal and extra point
volume, recorded distance bins, recent and prior accuracy, injury reports,
roster changes and schedule context. The warehouse has no reliable attempt
distance for every miss or blocked kick, so the distance-binned fields remain
counts rather than complete attempt denominators.

Defense snapshots use canonical calculated team scores and their scoring
breakdowns. Franchise aliases resolve to one canonical team UUID across
relocations. The current schedule determines the 32 eligible defenses.
Defensive performance fields are missing when team-stat coverage is absent.
Canonical points are retained for those games. Opponent features use production
available at the snapshot cutoff. Remaining schedule features use warehouse
regular-season fixtures, which reflect known schedule corrections in the
retrospective extract. The canonical score breakdown has no yards-allowed field.

Kicker and defense candidates include season-to-date, recent, prior-season,
and weighted multi-season production baselines, ridge, and histogram boosting.
Kicker training also evaluates a two-stage opportunity and scoring model.
The manifest records position, asset type, the chosen algorithm, comparative
validation metrics, and chronological holdout metrics. The private Storage
bundle can be reloaded for weekly inference. The manual workflow's
`train-and-publish` operation trains the two supplemental bundles. Its
`publish` operation reuses all three trained bundles.

Apply migration 008 before expanded publication. Query
`v_current_fantasy_asset_projections` and
`v_current_fantasy_asset_valuations` for the six-position dataset. A player
row has a canonical `player_id`, and a defense row has a canonical `team_id`.
The original player views continue to expose the four offensive positions.
A failed expanded publication leaves the previous pointer available to clients.

Kicker and defense slots consume only their own position. `DEF`, `DST`,
and `D/ST` all configure a team-defense starter slot. Assets without a
lineup slot receive zero trade value and have no overall trade rank.
Eligible assets share one 0–100 normalization scale and the same configurable
future-year discount.

### Supplemental model evaluation, trained through 2025

Selection minimized mean MAE across candidate validation seasons. The baseline
in the table is the season-to-date fantasy points per game extrapolation.
The independent policy columns use only folds where earlier evaluation
outcomes were available to select a model. They measure the selection policy
with the position-specific fallback in place. Rows per candidate fold range
from 620 to 661 for K and 528 to 558 for D/ST. Top-K overlap uses 12 starters.

| Position | Target | Selected model | Candidate MAE | Baseline MAE | Policy MAE | RMSE | R² | Spearman | Top-12 overlap | Starter MAE | Bias |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| K | Remaining | Histogram boosting | 17.21 | 24.60 | 17.45 | 25.04 | 0.648 | 0.485 | 0.450 | 21.36 | -0.31 |
| K | +1 season | Histogram boosting | 46.03 | 56.43 | 45.09 | 55.31 | 0.144 | 0.447 | 0.499 | 48.15 | 3.12 |
| K | +2 seasons | Two-stage | 50.18 | 62.06 | 52.10 | 60.95 | 0.123 | 0.347 | 0.495 | 64.92 | -4.47 |
| K | +3 seasons | Ridge | 56.32 | 69.83 | 54.06 | 63.59 | 0.113 | 0.376 | 0.442 | 75.06 | -2.54 |
| D/ST | Remaining | Ridge | 15.89 | 24.99 | 16.40 | 22.29 | 0.676 | 0.264 | 0.489 | 19.15 | 0.69 |
| D/ST | +1 season | Ridge | 26.45 | 42.60 | 26.20 | 32.78 | -0.043 | 0.234 | 0.479 | 25.35 | 4.54 |
| D/ST | +2 seasons | Ridge | 27.39 | 44.57 | 25.65 | 31.91 | -0.114 | 0.189 | 0.499 | 24.18 | 5.00 |
| D/ST | +3 seasons | Ridge | 26.88 | 44.87 | 26.12 | 32.38 | -0.094 | 0.090 | 0.455 | 26.39 | 3.79 |

Ridge had the lowest candidate MAE for every D/ST horizon. The negative
future-season D/ST holdout R² and low rank correlations show that long-range
defense projections have limited predictive power. Kicker starter MAE also
increases with the horizon. The system publishes point forecasts, and the
workflow’s `weekly-validation` artifact includes coverage counts and
fold-level comparisons by player and defense group.

[Training and evaluation run](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46949855831)

The first expanded production run used 2026 Week 12 and published 858 assets
and 3,432 projections. The data includes 38 kickers and all 32 scheduled
defenses. All 3,152 raw offensive forecast rows exactly matched the previous
publication. The successful publish-only workflow reused three registered
bundles. [Expanded publication run](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46951900844)
