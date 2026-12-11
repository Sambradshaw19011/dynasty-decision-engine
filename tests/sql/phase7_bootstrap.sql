-- Run only on an empty database with anon, authenticated and service_role present.
\set ON_ERROR_STOP on
\ir ../../database/migrations/001_create_core_tables.sql
\ir ../../database/migrations/002_create_nflverse_weekly_stats.sql
\ir ../../database/schema.sql
\ir ../../database/migrations/003_phase1_scoring_integrity.sql
\ir ../../database/migrations/004_phase2_features.sql
\ir ../../database/migrations/005_phase25_injuries.sql
\ir ../../database/migrations/006_phase3_publication.sql
\ir ../../database/migrations/007_phase3_source_access.sql
\ir ../../database/migrations/008_phase3_special_teams.sql
\ir ../../database/migrations/009_phase4_draft_pick_valuation.sql
\ir ../../database/migrations/010_phase4_draft_pick_invariants.sql
\ir ../../database/migrations/011_mandatory_roster_projection_coverage.sql
\ir ../../sql/weekly_stats_season_pagination_index.sql
