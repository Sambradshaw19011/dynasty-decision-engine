-- Supports season/type-filtered inference ordered by weekly_stat_id.
CREATE INDEX IF NOT EXISTS ix_fact_player_weekly_season_type_stat_id
    ON public.fact_player_weekly_stats (season_id, season_type, weekly_stat_id);
