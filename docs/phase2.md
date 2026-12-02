# Phase 2 — Historical feature engineering and exploratory analysis

## Scope and data lineage

This phase **does not recompute fantasy scoring**. The prior phase's canonical
player-week and D/ST scores are assumed correct once they have been loaded.
Annual regular-season source statistics and scores are retrieved from the
season-scoped `player_season_features` Supabase RPC.

NFLverse usage datasets are archived as immutable, content-addressed Parquet
files in Supabase Storage (`nflverse-data/feature_sources/`):

- `weekly_rosters/{season}/{sha256}.parquet`: historical player identity,
  team and position context;
- `snap_counts/{season}/{sha256}.parquet`: PFR snap observations (when the
  source returns rows);
- `participation/{season}/{sha256}.parquet`: on-field participant lists;
- `red_zone_player_games/{season}/{sha256}.parquet`: derived from the existing
  `play_by_play/{season}.parquet` canonical source, not a second PBP import.

### Opportunity definitions

A red-zone carry or target requires an eligible regular-season run/pass play
with `1 <= yardline_100 <= 20`; goal-line means `1 <= yardline_100 <= 5`.
Individual rusher and targeted receiver IDs are extracted from the
`raw_play_data` field already retained inside canonical Parquet. Recorded
eligible player/game counts are aggregated across each complete season.

Offensive play participation counts a GSIS ID listed in the offensive
participants for a play in a regular-season game. **This is not a route-run
measurement.** Participation is filtered against known regular-season
`dim_game` identifiers; duplicate (game, play, player) entries are ignored.

The PFR snap feed has PFR IDs, not canonical GSIS IDs. The join only accepts a
full-name/team/season association identifying one GSIS ID in that season's
weekly roster. Ambiguous or unmatched names are excluded and reported. Do not
fill absent player matches with invented snaps. The season-level report gives
the number of players with verified matches; it does not assert complete
player coverage.

Archived red-zone opportunities map by unique GSIS ID. For a season with a
complete derived archive, players not named in an opportunity record receive
zero carries/targets; **if the entire source archive is missing, export fails**.
For missing seasonal snap or participation archives, corresponding columns
remain `NULL` (missing coverage, not observed zero). Historical position is
kept separate from the current `dim_player.position`.

## Reproducible pipeline

From the project root with `SUPABASE_URL` and
`SUPABASE_SERVICE_ROLE_KEY` available to the trusted CLI/Actions runner:

```bash
python -m pytest tests/test_phase2_features.py -q
python -m src.ingestion.nflverse.archive_feature_sources --start 2005 --end 2025 --current-season 2026
python -m src.features.export_training --start 2005 --last-complete 2025
```

The `Phase 2 Feature Source Audit` GitHub Action runs these same steps and
uploads training CSVs, coverage reports, and charts as a build artifact.
The source loader records empty *optional* source years explicitly rather
than throwing or silently equating missing history with zero. A missing
required historical roster or red-zone source still fails.

Outputs in `data/processed/phase2`:

- `player_season_features.csv`, `training.csv`;
- `source_coverage.csv`: per-year source presence and mapped coverage;
- `train_2005_2020.csv`, `validation_2021_2022.csv`,
  `test_2023_2024.csv`: chronological, nonoverlapping feature-year splits;
- `model_feature_columns.json`: explicit input allowlist and target;
- `eda_by_season_position.csv`, `age_curve_cohorts.csv`,
  `feature_missingness_by_season_pct.csv`,
  `year_to_year_retention.csv`,
  `train_period_feature_correlations.csv`;
- `historical_points_by_position.png`, `age_production_curves.png`,
  `feature_missingness.png`.

Features from season `t` predict fantasy production in complete season
`t + 1`. No feature season from incomplete 2026 is included in training;
the latest feature year is 2024 with a 2025 target. Missing next-season
production is labeled zero as an assumption that historical source coverage
is complete. `next_season_observed`, player IDs, scoring configuration ID
and `target_season` must not enter the model input vector. Correlation
diagnostics are restricted to the training period (through 2020) to avoid
choosing predictors using held-out cohorts.

## Known modeling limitations

- The DB's annual observed-game count comes from weekly source stat rows;
  it is not an independently verified count of games played.
- Player-season position from the historical roster is a more appropriate
  modeling input than the *current* dimension's position. Unavailable
  historical positions use the dimension as a documented fallback.
- Name/team matching of snap data is conservative and incomplete by design;
  missing players/years remain distinguishable from observed zeros.
- Offensive on-field participation cannot be interpreted as pass routes.
- The age curves are descriptive and subject to survivorship/selection
  effects; historical correlation is not evidence of causation.
- Red-zone and goal-line events do not themselves imply touchdowns or
  fantasy scoring credits.
- Feature engineering and EDA do not constitute a fitted, evaluated ML model.
  Training and evaluation are Phase 3.

After Phase 2, separately assess whether representative Sleeper rookie-draft
ADP or pick-frequency data can improve draft valuation without storing
individual league drafts in Postgres: see issue #6.
