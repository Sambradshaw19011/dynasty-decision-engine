-- Run after migrations 001–010 with the empty-warehouse baseline.
BEGIN;

INSERT INTO public.dim_season (season_id, is_current) VALUES (2099, true);
INSERT INTO public.dim_team (nflverse_team_code) VALUES ('AAA'), ('BBB');
INSERT INTO public.dim_game (game_id, season_id, season_type, week, home_team_code, away_team_code,
                             home_score, away_score)
VALUES ('2099_01_AAA_BBB', 2099, 'REG', 1, 'BBB', 'AAA', 21, 14);
INSERT INTO public.dim_player (player_id, nflverse_player_id, display_name, position)
VALUES ('00000000-0000-0000-0000-000000000071', 'fixture-te', 'Fixture TE', 'TE'),
       ('00000000-0000-0000-0000-000000000072', 'fixture-qb', 'Fixture QB', 'QB');
INSERT INTO public.dim_fantasy_league (fantasy_league_id, platform, external_league_id, season_id,
                                      league_name, total_teams, roster_positions)
VALUES ('00000000-0000-0000-0000-000000000073', 'sleeper', '73', 2099, 'Full PPR fixture', 12, '["QB","TE"]'),
       ('00000000-0000-0000-0000-000000000074', 'sleeper', '74', 2099, 'Half PPR fixture', 12, '["QB","TE"]');
INSERT INTO public.fact_league_scoring_settings (scoring_settings_id, fantasy_league_id, settings, is_current)
VALUES ('00000000-0000-0000-0000-000000000075', '00000000-0000-0000-0000-000000000073',
        '{"rec":1,"bonus_rec_te":1,"rec_yd":0.1,"rec_td":6,"pass_yd":0.04,"pass_td":4,"pass_int":-2,"rush_yd":0.1,"rush_td":6}', true),
       ('00000000-0000-0000-0000-000000000076', '00000000-0000-0000-0000-000000000074',
        '{"rec":0.5,"rec_yd":0.1,"rec_td":6,"pass_yd":0.04,"pass_td":4,"pass_int":-2,"rush_yd":0.1,"rush_td":6}', true);
INSERT INTO public.fact_player_weekly_stats
    (player_id,source_player_id,game_id,season_id,week,season_type,team_code,opponent_team_code,
     receptions,receiving_yards,receiving_tds,passing_yards,passing_tds,passing_interceptions,rushing_yards,rushing_tds)
VALUES ('00000000-0000-0000-0000-000000000071','fixture-te','2099_01_AAA_BBB',2099,1,'REG','AAA','BBB',5,73,1,0,0,0,0,0),
       ('00000000-0000-0000-0000-000000000072','fixture-qb','2099_01_AAA_BBB',2099,1,'REG','BBB','AAA',0,0,0,250,2,1,40,1);

SET LOCAL ROLE service_role;
SELECT public.calculate_player_weekly_scores('00000000-0000-0000-0000-000000000075',2099,1);
SELECT public.calculate_player_weekly_scores('00000000-0000-0000-0000-000000000076',2099,1);

DO $$
BEGIN
    IF (SELECT count(*) FROM public.v_current_player_weekly_scores WHERE season_id = 2099) <> 4
        OR EXISTS (
            SELECT 1 FROM public.v_current_player_weekly_scores
            WHERE season_id = 2099 AND calculated_points IS DISTINCT FROM
                CASE
                    WHEN player_id = '00000000-0000-0000-0000-000000000072' THEN 26.0
                    WHEN scoring_settings_id = '00000000-0000-0000-0000-000000000075' THEN 23.3
                    ELSE 15.8
                END
        ) THEN
        RAISE EXCEPTION 'Known-stat fixture differs from manual scoring';
    END IF;
END;
$$;

RESET ROLE;
DO $$
BEGIN
    IF has_table_privilege('anon','public.fact_league_scoring_settings','SELECT')
        OR has_function_privilege('anon','public.calculate_player_weekly_scores(uuid,integer,integer,text,text)','EXECUTE')
        OR has_function_privilege('service_role','public.calculate_team_weekly_scores_core(uuid,integer,integer,text,text)','EXECUTE') THEN
        RAISE EXCEPTION 'Bootstrap gave access to private scoring objects';
    END IF;
END;
$$;

ROLLBACK;
