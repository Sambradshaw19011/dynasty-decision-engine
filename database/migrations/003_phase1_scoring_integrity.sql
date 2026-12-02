-- Phase 1 scoring integrity / weekly automation. Applied in production Dec 2, 2026.
-- This file documents production schema changes and can be applied to fresh databases.
-- Do NOT sum historical scoring runs: use the canonical latest-run view.
CREATE OR REPLACE VIEW public.v_current_player_weekly_scores WITH (security_invoker=true) AS
WITH latest AS (
         SELECT DISTINCT ON (fact_scoring_calculation_runs.scoring_settings_id, fact_scoring_calculation_runs.season_id, fact_scoring_calculation_runs.week, fact_scoring_calculation_runs.season_type) fact_scoring_calculation_runs.calculation_run_id,
            fact_scoring_calculation_runs.scoring_settings_id,
            fact_scoring_calculation_runs.season_id,
            fact_scoring_calculation_runs.week,
            fact_scoring_calculation_runs.season_type
           FROM fact_scoring_calculation_runs
          WHERE fact_scoring_calculation_runs.run_status = 'succeeded'::text AND fact_scoring_calculation_runs.player_rows_written > 0
          ORDER BY fact_scoring_calculation_runs.scoring_settings_id, fact_scoring_calculation_runs.season_id, fact_scoring_calculation_runs.week, fact_scoring_calculation_runs.season_type, fact_scoring_calculation_runs.completed_at DESC NULLS LAST, fact_scoring_calculation_runs.started_at DESC NULLS LAST, fact_scoring_calculation_runs.calculation_run_id DESC
        )
 SELECT s.calculated_player_score_id,
    s.calculation_run_id,
    s.scoring_settings_id,
    s.player_id,
    s.game_id,
    s.season_id,
    s.week,
    s.season_type,
    s.calculated_points,
    s.scoring_breakdown,
    s.source_weekly_stat_ids,
    s.calculated_at
   FROM fact_calculated_player_weekly_scores s
     JOIN latest r USING (calculation_run_id, scoring_settings_id, season_id, week, season_type);
REVOKE ALL ON public.v_current_player_weekly_scores FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.v_current_player_weekly_scores TO service_role;
COMMENT ON VIEW public.v_current_player_weekly_scores IS
'Latest successful nonempty player scoring run per configuration and week; preserves run history. Does not certify source completeness.';

CREATE OR REPLACE FUNCTION public.refresh_recent_player_scores(p_recent_weeks integer DEFAULT 5, p_engine_version text DEFAULT '1.3.0'::text, p_dry_run boolean DEFAULT true)
 RETURNS TABLE(week_number integer, outcome text, calculation_run_id uuid, message text)
 LANGUAGE plpgsql
 SET search_path TO 'pg_catalog', 'public'
AS $function$
DECLARE
    v_season_id integer;
    v_season_count integer;
    v_scoring_settings_id uuid;
    v_settings_count integer;
    v_latest_completed_week integer;
    v_week integer;
    v_games integer;
    v_final_games integer;
    v_stat_games integer;
    v_source_updated timestamptz;
    v_previous_run_id uuid;
    v_previous_completed timestamptz;
    v_scored_games integer;
BEGIN
    IF p_recent_weeks IS NULL OR p_recent_weeks < 1 OR p_recent_weeks > 18 THEN
        RAISE EXCEPTION 'p_recent_weeks must be between 1 and 18';
    END IF;
    IF p_engine_version IS NULL OR btrim(p_engine_version) = '' THEN
        RAISE EXCEPTION 'p_engine_version must be nonempty';
    END IF;

    SELECT count(*), min(s.season_id)
    INTO v_season_count, v_season_id
    FROM public.dim_season s
    WHERE s.is_current IS TRUE;
    IF v_season_count <> 1 THEN
        RAISE EXCEPTION 'Expected one current season, found %', v_season_count;
    END IF;

    SELECT count(*), (array_agg(c.scoring_settings_id))[1]
    INTO v_settings_count, v_scoring_settings_id
    FROM public.fact_league_scoring_settings c
    WHERE c.is_current IS TRUE;
    IF v_settings_count <> 1 THEN
        RAISE EXCEPTION 'Expected one current scoring configuration, found %', v_settings_count;
    END IF;

    SELECT max(g.week) INTO v_latest_completed_week
    FROM public.dim_game g
    WHERE g.season_id = v_season_id
      AND g.season_type = 'REG'
      AND g.game_status = 'FINAL';

    IF v_latest_completed_week IS NULL THEN
        RETURN;
    END IF;

    FOR v_week IN
        SELECT DISTINCT g.week
        FROM public.dim_game g
        WHERE g.season_id = v_season_id
          AND g.season_type = 'REG'
          AND g.week BETWEEN greatest(1, v_latest_completed_week - p_recent_weeks + 1)
                         AND v_latest_completed_week
        ORDER BY g.week
    LOOP
        week_number := v_week;
        calculation_run_id := NULL;

        SELECT count(*), count(*) FILTER (WHERE g.game_status = 'FINAL')
        INTO v_games, v_final_games
        FROM public.dim_game g
        WHERE g.season_id = v_season_id
          AND g.season_type = 'REG'
          AND g.week = v_week;

        IF v_games = 0 OR v_final_games <> v_games THEN
            outcome := 'skipped_incomplete_games';
            message := format('%s/%s completed games', v_final_games, v_games);
            RETURN NEXT;
            CONTINUE;
        END IF;

        SELECT count(DISTINCT f.game_id), max(f.updated_at)
        INTO v_stat_games, v_source_updated
        FROM public.fact_player_weekly_stats f
        WHERE f.season_id = v_season_id
          AND f.season_type = 'REG'
          AND f.week = v_week
          AND f.game_id IN (
              SELECT g.game_id FROM public.dim_game g
              WHERE g.season_id = v_season_id AND g.week = v_week AND g.season_type = 'REG'
          );

        IF v_stat_games <> v_games THEN
            RAISE EXCEPTION
                'Refusing to score season %, week %: weekly stats cover % of % final games',
                v_season_id, v_week, v_stat_games, v_games;
        END IF;

        v_previous_run_id := NULL;
        v_previous_completed := NULL;
        SELECT r.calculation_run_id, r.completed_at
        INTO v_previous_run_id, v_previous_completed
        FROM public.fact_scoring_calculation_runs r
        WHERE r.scoring_settings_id = v_scoring_settings_id
          AND r.season_id = v_season_id
          AND r.week = v_week
          AND r.season_type = 'REG'
          AND r.engine_version = p_engine_version
          AND r.run_status = 'succeeded'
          AND r.player_rows_written > 0
          AND r.completed_at IS NOT NULL
        ORDER BY r.completed_at DESC, r.calculation_run_id DESC
        LIMIT 1;

        v_scored_games := 0;
        IF v_previous_run_id IS NOT NULL THEN
            SELECT count(DISTINCT sc.game_id) INTO v_scored_games
            FROM public.fact_calculated_player_weekly_scores sc
            WHERE sc.calculation_run_id = v_previous_run_id;
        END IF;

        IF v_previous_run_id IS NULL
           OR v_scored_games <> v_games
           OR v_source_updated IS NULL
           OR v_previous_completed < v_source_updated
        THEN
            IF p_dry_run THEN
                outcome := 'would_refresh';
                calculation_run_id := v_previous_run_id;
            ELSE
                calculation_run_id := public.calculate_player_weekly_scores(
                    v_scoring_settings_id, v_season_id, v_week, 'REG', p_engine_version
                );
                outcome := 'refreshed';
            END IF;
            message := format('%s final games, %s scored in previous run', v_games, v_scored_games);
        ELSE
            outcome := 'unchanged';
            calculation_run_id := v_previous_run_id;
            message := format('%s completed games; current engine and source', v_games);
        END IF;
        RETURN NEXT;
    END LOOP;
END;
$function$;

REVOKE ALL ON FUNCTION public.refresh_recent_player_scores(integer,text,boolean)
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.refresh_recent_player_scores(integer,text,boolean)
TO service_role;
COMMENT ON FUNCTION public.refresh_recent_player_scores(integer,text,boolean) IS
'Non-destructive idempotent rolling regular-season offensive scoring refresh. Defaults to dry-run; service_role only.';

-- Only the backend service role can read the league configuration and write
-- append-only calculation results. No anon/authenticated/public grants.
GRANT SELECT ON TABLE public.fact_league_scoring_settings TO service_role;
GRANT SELECT, INSERT, UPDATE ON TABLE public.fact_scoring_calculation_runs TO service_role;
GRANT SELECT, INSERT ON TABLE public.fact_calculated_player_weekly_scores TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.fact_calculated_player_weekly_sc_calculated_player_score_id_seq TO service_role;
