# Data dictionary

| Object | Grain and important fields |
| --- | --- |
| dim_player | Canonical NFL player UUID. GSIS/NFLverse IDs, display name, birth date, position, latest team and football draft capital. |
| dim_team, dim_game, dim_season | Stable football dimensions. Game ID joins the season, week, teams and finalized scores. |
| dim_sleeper_player | Sleeper ID. Platform name, position, status, source retrieval timestamp and original source record. |
| bridge_player_ids | Source system, identifier type and source ID. Canonical player UUID, review status, match evidence and primary flag. |
| fact_player_weekly_stats | Source weekly stat record with canonical player and game relationships, regular/postseason classification, workload, yards and efficiency fields. |
| fact_player_weekly_injuries | Source player, season/week and report identity. A report records reported status and retrieval time. |
| v_current_player_weekly_scores | Latest successful nonempty scoring run for a scoring profile, season, week and season type; points per player and game. |
| fact_calculated_team_weekly_scores | Scoring profile and team/game. D/ST points and component breakdown. |
| v_player_season_features, v_player_season_training | Scoring-scoped annual aggregates and temporally aligned model labels. A missing stat and observed zero have different meanings. |
| dim_fantasy_league, fact_league_scoring_settings | External league identifier, team count, roster settings and canonical scoring rules. Current scoring profile binds each application publication. |
| dim_projection_model_version | Version, scoring profile, training cutoff, private artifact location, checksum and holdout metrics. |
| fact_projection_run, current_projection_publication | Run key, scoring profile, publication status, season, cutoff and assumptions. |
| v_current_fantasy_asset_projections | Active asset, scoring profile, run and horizon. H0 is rest of season, H1–H3 are full future seasons. Points and replacement use the same units. |
| v_current_fantasy_asset_valuations | Active asset and run. Canonical player or D/ST team, positional replacement eligibility, discounted value and scaled trade value. |
| fact_fantasy_rookie_draft, fact_fantasy_rookie_selection | Draft ID and selection number, with format, date, source player, mapping and attribution. |
| v_current_draft_pick_valuations | Pick run, player run, profile, calendar year, round, slot or scenario. Value, method, sample size and slot-weight vector. |
| pipeline_runs, dst_refresh_operations | Pipeline/run identifiers, timestamps, step results, quality counts and recovery scope. |
| Versioned Parquet | Play or participation records partitioned by season, optionally joined by game/play ID, with object checksum and source provenance. |
| League API roster member | Sleeper source ID, asset type, identity, lineup status, optional canonical player and publication IDs, and coverage reason. A null value means unavailable. |

Replacement means the best eligible unassigned player at the position after filling all modeled starter slots. Dynasty value is the sum of discounted positive points above replacement. Trade value is 100 times raw value divided by the highest published raw player value for the same run. See [Phase 3](phase3-warehouse.md) for model features and [Phase 4 draft picks](phase4-draft-picks.md) for the pick formula.
