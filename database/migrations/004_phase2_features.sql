CREATE OR REPLACE VIEW public.v_player_season_features WITH (security_invoker=true) AS WITH weekly AS (
         SELECT f.player_id,
            f.season_id,
            f.game_id,
            f.week,
            sum(COALESCE(f.attempts, 0)) AS attempts,
            sum(COALESCE(f.completions, 0)) AS completions,
            sum(COALESCE(f.passing_yards, 0::numeric)) AS passing_yards,
            sum(COALESCE(f.passing_tds, 0)) AS passing_tds,
            sum(COALESCE(f.passing_interceptions, 0)) AS interceptions,
            sum(COALESCE(f.carries, 0)) AS carries,
            sum(COALESCE(f.rushing_yards, 0::numeric)) AS rushing_yards,
            sum(COALESCE(f.rushing_tds, 0)) AS rushing_tds,
            sum(COALESCE(f.targets, 0)) AS targets,
            sum(COALESCE(f.receptions, 0)) AS receptions,
            sum(COALESCE(f.receiving_yards, 0::numeric)) AS receiving_yards,
            sum(COALESCE(f.receiving_tds, 0)) AS receiving_tds,
            sum(f.receiving_air_yards) AS receiving_air_yards,
            sum(f.receiving_yards_after_catch) AS yac,
            sum(f.passing_epa) AS passing_epa,
            sum(f.rushing_epa) AS rushing_epa,
            sum(f.receiving_epa) AS receiving_epa,
            avg(f.target_share) AS target_share,
            avg(f.air_yards_share) AS air_yards_share,
            avg(f.wopr) AS wopr,
            avg(
                CASE
                    WHEN f.team_code = g.home_team_code THEN g.home_score
                    WHEN f.team_code = g.away_team_code THEN g.away_score
                    ELSE NULL::integer
                END) AS team_points
           FROM fact_player_weekly_stats f
             JOIN dim_game g USING (game_id)
          WHERE f.season_type = 'REG'::text AND g.season_type = 'REG'::text AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
          GROUP BY f.player_id, f.season_id, f.game_id, f.week
        ), scored AS (
         SELECT w.player_id,
            w.season_id,
            w.game_id,
            w.week,
            w.attempts,
            w.completions,
            w.passing_yards,
            w.passing_tds,
            w.interceptions,
            w.carries,
            w.rushing_yards,
            w.rushing_tds,
            w.targets,
            w.receptions,
            w.receiving_yards,
            w.receiving_tds,
            w.receiving_air_yards,
            w.yac,
            w.passing_epa,
            w.rushing_epa,
            w.receiving_epa,
            w.target_share,
            w.air_yards_share,
            w.wopr,
            w.team_points,
            c.scoring_settings_id,
            COALESCE(s.calculated_points, 0::numeric) AS fantasy_points,
            row_number() OVER (PARTITION BY w.player_id, w.season_id, c.scoring_settings_id ORDER BY w.week DESC, w.game_id DESC) AS recent_rank
           FROM weekly w
             CROSS JOIN fact_league_scoring_settings c
             LEFT JOIN v_current_player_weekly_scores s ON s.player_id = w.player_id AND s.game_id = w.game_id AND s.scoring_settings_id = c.scoring_settings_id
          WHERE c.is_current
        ), annual AS (
         SELECT scored.player_id,
            scored.season_id,
            scored.scoring_settings_id,
            count(*) AS observed_games,
            sum(scored.fantasy_points) AS fantasy_points,
            avg(scored.fantasy_points) AS fantasy_ppg,
            stddev_pop(scored.fantasy_points) AS fantasy_ppg_std,
            avg(scored.fantasy_points) FILTER (WHERE scored.recent_rank <= 4) AS recent_four_ppg,
            sum(scored.attempts) AS attempts,
            sum(scored.completions) AS completions,
            sum(scored.passing_yards) AS passing_yards,
            sum(scored.passing_tds) AS passing_tds,
            sum(scored.interceptions) AS interceptions,
            sum(scored.carries) AS carries,
            sum(scored.rushing_yards) AS rushing_yards,
            sum(scored.rushing_tds) AS rushing_tds,
            sum(scored.targets) AS targets,
            sum(scored.receptions) AS receptions,
            sum(scored.receiving_yards) AS receiving_yards,
            sum(scored.receiving_tds) AS receiving_tds,
            sum(scored.receiving_air_yards) AS receiving_air_yards,
            sum(scored.yac) AS yac,
            sum(scored.passing_epa) AS passing_epa,
            sum(scored.rushing_epa) AS rushing_epa,
            sum(scored.receiving_epa) AS receiving_epa,
            avg(scored.target_share) AS avg_weekly_target_share,
            avg(scored.air_yards_share) AS avg_weekly_air_yards_share,
            avg(scored.wopr) AS avg_weekly_wopr,
            avg(scored.team_points) AS avg_team_points
           FROM scored
          GROUP BY scored.player_id, scored.season_id, scored.scoring_settings_id
        )
 SELECT a.player_id,
    a.season_id,
    a.scoring_settings_id,
    a.observed_games,
    a.fantasy_points,
    a.fantasy_ppg,
    a.fantasy_ppg_std,
    a.recent_four_ppg,
    a.attempts,
    a.completions,
    a.passing_yards,
    a.passing_tds,
    a.interceptions,
    a.carries,
    a.rushing_yards,
    a.rushing_tds,
    a.targets,
    a.receptions,
    a.receiving_yards,
    a.receiving_tds,
    a.receiving_air_yards,
    a.yac,
    a.passing_epa,
    a.rushing_epa,
    a.receiving_epa,
    a.avg_weekly_target_share,
    a.avg_weekly_air_yards_share,
    a.avg_weekly_wopr,
    a.avg_team_points,
    p."position",
    EXTRACT(year FROM age(make_date(a.season_id, 9, 1)::timestamp with time zone, p.birth_date::timestamp with time zone))::integer AS age_sept1,
        CASE
            WHEN p.rookie_season <= a.season_id THEN a.season_id - p.rookie_season
            ELSE NULL::integer
        END AS seasons_since_rookie,
        CASE
            WHEN p.draft_year <= a.season_id THEN p.draft_round
            ELSE NULL::integer
        END AS draft_round,
        CASE
            WHEN p.draft_year <= a.season_id THEN p.draft_pick
            ELSE NULL::integer
        END AS draft_pick,
    a.carries / a.observed_games::numeric AS carries_per_observed_game,
    a.targets / a.observed_games::numeric AS targets_per_observed_game,
    a.passing_yards / NULLIF(a.attempts, 0::numeric) AS yards_per_attempt,
    a.rushing_yards / NULLIF(a.carries, 0::numeric) AS yards_per_carry,
    a.receiving_yards / NULLIF(a.targets, 0::numeric) AS yards_per_target,
    a.receptions / NULLIF(a.targets, 0::numeric) AS catch_rate
   FROM annual a
     JOIN dim_player p USING (player_id)
  WHERE p."position" = ANY (ARRAY['QB'::text, 'RB'::text, 'WR'::text, 'TE'::text]);
REVOKE ALL ON public.v_player_season_features FROM PUBLIC,anon,authenticated;
GRANT SELECT ON public.v_player_season_features TO service_role;
CREATE OR REPLACE VIEW public.v_player_season_training WITH (security_invoker=true) AS SELECT a.player_id,
    a.season_id,
    a.scoring_settings_id,
    a.observed_games,
    a.fantasy_points,
    a.fantasy_ppg,
    a.fantasy_ppg_std,
    a.recent_four_ppg,
    a.attempts,
    a.completions,
    a.passing_yards,
    a.passing_tds,
    a.interceptions,
    a.carries,
    a.rushing_yards,
    a.rushing_tds,
    a.targets,
    a.receptions,
    a.receiving_yards,
    a.receiving_tds,
    a.receiving_air_yards,
    a.yac,
    a.passing_epa,
    a.rushing_epa,
    a.receiving_epa,
    a.avg_weekly_target_share,
    a.avg_weekly_air_yards_share,
    a.avg_weekly_wopr,
    a.avg_team_points,
    a."position",
    a.age_sept1,
    a.seasons_since_rookie,
    a.draft_round,
    a.draft_pick,
    a.carries_per_observed_game,
    a.targets_per_observed_game,
    a.yards_per_attempt,
    a.yards_per_carry,
    a.yards_per_target,
    a.catch_rate,
    a.season_id + 1 AS target_season,
    prev.fantasy_points AS previous_season_points,
    prev.fantasy_ppg AS previous_season_ppg,
    a.fantasy_ppg - prev.fantasy_ppg AS ppg_change,
    COALESCE(n.fantasy_points, 0::numeric) AS next_season_fantasy_points,
    n.player_id IS NOT NULL AS next_season_observed
   FROM v_player_season_features a
     LEFT JOIN v_player_season_features prev ON prev.player_id = a.player_id AND prev.scoring_settings_id = a.scoring_settings_id AND prev.season_id = (a.season_id - 1)
     LEFT JOIN v_player_season_features n ON n.player_id = a.player_id AND n.scoring_settings_id = a.scoring_settings_id AND n.season_id = (a.season_id + 1)
  WHERE a.season_id < (( SELECT min(dim_season.season_id) - 1
           FROM dim_season
          WHERE dim_season.is_current));
REVOKE ALL ON public.v_player_season_training FROM PUBLIC,anon,authenticated;
GRANT SELECT ON public.v_player_season_training TO service_role;
CREATE OR REPLACE FUNCTION public.player_season_features(p_season integer)
 RETURNS SETOF v_player_season_features
 LANGUAGE sql
 STABLE
 SET search_path TO 'public', 'pg_catalog'
AS $function$  WITH weekly AS (
         SELECT f.player_id,
            f.season_id,
            f.game_id,
            f.week,
            sum(COALESCE(f.attempts, 0)) AS attempts,
            sum(COALESCE(f.completions, 0)) AS completions,
            sum(COALESCE(f.passing_yards, 0::numeric)) AS passing_yards,
            sum(COALESCE(f.passing_tds, 0)) AS passing_tds,
            sum(COALESCE(f.passing_interceptions, 0)) AS interceptions,
            sum(COALESCE(f.carries, 0)) AS carries,
            sum(COALESCE(f.rushing_yards, 0::numeric)) AS rushing_yards,
            sum(COALESCE(f.rushing_tds, 0)) AS rushing_tds,
            sum(COALESCE(f.targets, 0)) AS targets,
            sum(COALESCE(f.receptions, 0)) AS receptions,
            sum(COALESCE(f.receiving_yards, 0::numeric)) AS receiving_yards,
            sum(COALESCE(f.receiving_tds, 0)) AS receiving_tds,
            sum(f.receiving_air_yards) AS receiving_air_yards,
            sum(f.receiving_yards_after_catch) AS yac,
            sum(f.passing_epa) AS passing_epa,
            sum(f.rushing_epa) AS rushing_epa,
            sum(f.receiving_epa) AS receiving_epa,
            avg(f.target_share) AS target_share,
            avg(f.air_yards_share) AS air_yards_share,
            avg(f.wopr) AS wopr,
            avg(
                CASE
                    WHEN f.team_code = g.home_team_code THEN g.home_score
                    WHEN f.team_code = g.away_team_code THEN g.away_score
                    ELSE NULL::integer
                END) AS team_points
           FROM fact_player_weekly_stats f
             JOIN dim_game g USING (game_id)
          WHERE f.season_id = p_season AND f.season_type = 'REG'::text AND g.season_type = 'REG'::text AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
          GROUP BY f.player_id, f.season_id, f.game_id, f.week
        ), scored AS (
         SELECT w.player_id,
            w.season_id,
            w.game_id,
            w.week,
            w.attempts,
            w.completions,
            w.passing_yards,
            w.passing_tds,
            w.interceptions,
            w.carries,
            w.rushing_yards,
            w.rushing_tds,
            w.targets,
            w.receptions,
            w.receiving_yards,
            w.receiving_tds,
            w.receiving_air_yards,
            w.yac,
            w.passing_epa,
            w.rushing_epa,
            w.receiving_epa,
            w.target_share,
            w.air_yards_share,
            w.wopr,
            w.team_points,
            c.scoring_settings_id,
            COALESCE(s.calculated_points, 0::numeric) AS fantasy_points,
            row_number() OVER (PARTITION BY w.player_id, w.season_id, c.scoring_settings_id ORDER BY w.week DESC, w.game_id DESC) AS recent_rank
           FROM weekly w
             CROSS JOIN fact_league_scoring_settings c
             LEFT JOIN v_current_player_weekly_scores s ON s.player_id = w.player_id AND s.game_id = w.game_id AND s.scoring_settings_id = c.scoring_settings_id AND s.season_id=p_season
          WHERE c.is_current
        ), annual AS (
         SELECT scored.player_id,
            scored.season_id,
            scored.scoring_settings_id,
            count(*) AS observed_games,
            sum(scored.fantasy_points) AS fantasy_points,
            avg(scored.fantasy_points) AS fantasy_ppg,
            stddev_pop(scored.fantasy_points) AS fantasy_ppg_std,
            avg(scored.fantasy_points) FILTER (WHERE scored.recent_rank <= 4) AS recent_four_ppg,
            sum(scored.attempts) AS attempts,
            sum(scored.completions) AS completions,
            sum(scored.passing_yards) AS passing_yards,
            sum(scored.passing_tds) AS passing_tds,
            sum(scored.interceptions) AS interceptions,
            sum(scored.carries) AS carries,
            sum(scored.rushing_yards) AS rushing_yards,
            sum(scored.rushing_tds) AS rushing_tds,
            sum(scored.targets) AS targets,
            sum(scored.receptions) AS receptions,
            sum(scored.receiving_yards) AS receiving_yards,
            sum(scored.receiving_tds) AS receiving_tds,
            sum(scored.receiving_air_yards) AS receiving_air_yards,
            sum(scored.yac) AS yac,
            sum(scored.passing_epa) AS passing_epa,
            sum(scored.rushing_epa) AS rushing_epa,
            sum(scored.receiving_epa) AS receiving_epa,
            avg(scored.target_share) AS avg_weekly_target_share,
            avg(scored.air_yards_share) AS avg_weekly_air_yards_share,
            avg(scored.wopr) AS avg_weekly_wopr,
            avg(scored.team_points) AS avg_team_points
           FROM scored
          GROUP BY scored.player_id, scored.season_id, scored.scoring_settings_id
        )
 SELECT a.player_id,
    a.season_id,
    a.scoring_settings_id,
    a.observed_games,
    a.fantasy_points,
    a.fantasy_ppg,
    a.fantasy_ppg_std,
    a.recent_four_ppg,
    a.attempts,
    a.completions,
    a.passing_yards,
    a.passing_tds,
    a.interceptions,
    a.carries,
    a.rushing_yards,
    a.rushing_tds,
    a.targets,
    a.receptions,
    a.receiving_yards,
    a.receiving_tds,
    a.receiving_air_yards,
    a.yac,
    a.passing_epa,
    a.rushing_epa,
    a.receiving_epa,
    a.avg_weekly_target_share,
    a.avg_weekly_air_yards_share,
    a.avg_weekly_wopr,
    a.avg_team_points,
    p."position",
    EXTRACT(year FROM age(make_date(a.season_id, 9, 1)::timestamp with time zone, p.birth_date::timestamp with time zone))::integer AS age_sept1,
        CASE
            WHEN p.rookie_season <= a.season_id THEN a.season_id - p.rookie_season
            ELSE NULL::integer
        END AS seasons_since_rookie,
        CASE
            WHEN p.draft_year <= a.season_id THEN p.draft_round
            ELSE NULL::integer
        END AS draft_round,
        CASE
            WHEN p.draft_year <= a.season_id THEN p.draft_pick
            ELSE NULL::integer
        END AS draft_pick,
    a.carries / a.observed_games::numeric AS carries_per_observed_game,
    a.targets / a.observed_games::numeric AS targets_per_observed_game,
    a.passing_yards / NULLIF(a.attempts, 0::numeric) AS yards_per_attempt,
    a.rushing_yards / NULLIF(a.carries, 0::numeric) AS yards_per_carry,
    a.receiving_yards / NULLIF(a.targets, 0::numeric) AS yards_per_target,
    a.receptions / NULLIF(a.targets, 0::numeric) AS catch_rate
   FROM annual a
     JOIN dim_player p USING (player_id)
  WHERE p."position" = ANY (ARRAY['QB'::text, 'RB'::text, 'WR'::text, 'TE'::text]); $function$;
REVOKE ALL ON FUNCTION public.player_season_features(integer) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.player_season_features(integer) TO service_role;
