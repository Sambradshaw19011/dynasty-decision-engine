-- Scoring and pipeline baseline for an empty warehouse.
-- Apply only after 001 and 002, before 003. Existing managed warehouses
-- already have these objects. This file contains schema and scoring logic only.
-- D/ST write protection and operational RPC setup are a separate release step.
BEGIN;

DO $$
BEGIN
    IF to_regclass('public.dim_fantasy_league') IS NOT NULL THEN
        RAISE EXCEPTION 'Managed scoring baseline already exists';
    END IF;
END;
$$;

CREATE TABLE public.fact_calculated_player_weekly_scores (
    calculated_player_score_id bigint NOT NULL,
    calculation_run_id uuid NOT NULL,
    scoring_settings_id uuid NOT NULL,
    player_id uuid NOT NULL,
    game_id text NOT NULL,
    season_id integer NOT NULL,
    week integer NOT NULL,
    season_type text NOT NULL,
    calculated_points numeric(10,4) NOT NULL,
    scoring_breakdown jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_weekly_stat_ids bigint[] DEFAULT '{}'::bigint[] NOT NULL,
    calculated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT fact_calculated_player_weekly_scores_season_type_check CHECK ((season_type = ANY (ARRAY['REG'::text, 'POST'::text, 'PRE'::text]))),
    CONSTRAINT fact_calculated_player_weekly_scores_week_check CHECK ((week > 0))
);

CREATE TABLE public.fact_league_scoring_settings (
    scoring_settings_id uuid DEFAULT gen_random_uuid() NOT NULL,
    fantasy_league_id uuid NOT NULL,
    settings jsonb NOT NULL,
    source_system text DEFAULT 'sleeper'::text NOT NULL,
    source_retrieved_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    configuration_version integer DEFAULT 1 NOT NULL,
    is_current boolean DEFAULT true NOT NULL,
    CONSTRAINT scoring_settings_must_be_object CHECK ((jsonb_typeof(settings) = 'object'::text))
);

CREATE TABLE public.fact_scoring_calculation_runs (
    calculation_run_id uuid DEFAULT gen_random_uuid() NOT NULL,
    scoring_settings_id uuid NOT NULL,
    season_id integer NOT NULL,
    week integer NOT NULL,
    season_type text NOT NULL,
    engine_version text DEFAULT '1.0.0'::text NOT NULL,
    run_status text DEFAULT 'running'::text NOT NULL,
    player_rows_written integer DEFAULT 0 NOT NULL,
    team_rows_written integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    completed_at timestamp with time zone,
    notes jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT fact_scoring_calculation_runs_run_status_check CHECK ((run_status = ANY (ARRAY['running'::text, 'succeeded'::text, 'partial'::text, 'failed'::text]))),
    CONSTRAINT fact_scoring_calculation_runs_season_type_check CHECK ((season_type = ANY (ARRAY['REG'::text, 'POST'::text, 'PRE'::text]))),
    CONSTRAINT fact_scoring_calculation_runs_week_check CHECK ((week > 0))
);

CREATE TABLE public.dim_fantasy_league (
    fantasy_league_id uuid DEFAULT gen_random_uuid() NOT NULL,
    platform text DEFAULT 'sleeper'::text NOT NULL,
    external_league_id text NOT NULL,
    league_name text NOT NULL,
    season_id integer NOT NULL,
    total_teams integer,
    roster_positions jsonb,
    roster_settings jsonb,
    source_retrieved_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

ALTER TABLE public.fact_calculated_player_weekly_scores ALTER COLUMN calculated_player_score_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fact_calculated_player_weekly_sc_calculated_player_score_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.fact_calculated_team_weekly_scores (
    calculated_team_score_id bigint NOT NULL,
    calculation_run_id uuid NOT NULL,
    scoring_settings_id uuid NOT NULL,
    team_code text NOT NULL,
    game_id text NOT NULL,
    season_id integer NOT NULL,
    week integer NOT NULL,
    season_type text NOT NULL,
    calculated_points numeric(10,4) NOT NULL,
    scoring_breakdown jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_weekly_stat_ids bigint[] DEFAULT '{}'::bigint[] NOT NULL,
    calculated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT fact_calculated_team_weekly_scores_season_type_check CHECK ((season_type = ANY (ARRAY['REG'::text, 'POST'::text, 'PRE'::text]))),
    CONSTRAINT fact_calculated_team_weekly_scores_week_check CHECK ((week > 0))
);

ALTER TABLE public.fact_calculated_team_weekly_scores ALTER COLUMN calculated_team_score_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fact_calculated_team_weekly_scores_calculated_team_score_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.fact_pbp_game_ingestion_status (
    game_id text NOT NULL,
    source_bucket text DEFAULT 'nflverse-data'::text NOT NULL,
    source_object_path text NOT NULL,
    source_object_fingerprint text,
    classifier_version text NOT NULL,
    status text NOT NULL,
    play_rows_seen integer DEFAULT 0 NOT NULL,
    fumble_events_written integer DEFAULT 0 NOT NULL,
    unknown_events integer DEFAULT 0 NOT NULL,
    processed_at timestamp with time zone DEFAULT now() NOT NULL,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT fact_pbp_game_ingestion_status_fumble_events_written_check CHECK ((fumble_events_written >= 0)),
    CONSTRAINT fact_pbp_game_ingestion_status_play_rows_seen_check CHECK ((play_rows_seen >= 0)),
    CONSTRAINT fact_pbp_game_ingestion_status_status_check CHECK ((status = ANY (ARRAY['complete'::text, 'incomplete'::text, 'failed'::text]))),
    CONSTRAINT fact_pbp_game_ingestion_status_unknown_events_check CHECK ((unknown_events >= 0))
);

CREATE TABLE public.fact_team_fumble_events (
    fumble_event_id bigint NOT NULL,
    game_id text NOT NULL,
    play_id text NOT NULL,
    recovery_sequence smallint NOT NULL,
    season_id integer NOT NULL,
    week integer NOT NULL,
    season_type text NOT NULL,
    fumbled_team_code text,
    recovering_team_code text,
    possession_team_code text,
    defensive_team_code text,
    play_type text,
    special_teams_play boolean,
    recovery_category text NOT NULL,
    classification_reason text NOT NULL,
    is_opponent_recovery boolean,
    source_bucket text DEFAULT 'nflverse-data'::text NOT NULL,
    source_object_path text NOT NULL,
    source_play_id text,
    source_row_hash text NOT NULL,
    source_retrieved_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    event_outcome text,
    possession_after_team_code text,
    is_safety boolean DEFAULT false NOT NULL,
    CONSTRAINT fact_team_fumble_events_event_outcome_check CHECK (((event_outcome IS NULL) OR (event_outcome = ANY (ARRAY['recovered'::text, 'out_of_bounds_retained'::text, 'touchback'::text, 'safety'::text, 'other_dead_ball'::text])))),
    CONSTRAINT fact_team_fumble_events_recovery_category_check CHECK ((recovery_category = ANY (ARRAY['offensive'::text, 'defensive'::text, 'special_teams'::text, 'unknown'::text]))),
    CONSTRAINT fact_team_fumble_events_recovery_sequence_check CHECK (((recovery_sequence >= 0) AND (recovery_sequence <= 9))),
    CONSTRAINT fact_team_fumble_events_season_type_check CHECK ((season_type = ANY (ARRAY['REG'::text, 'POST'::text, 'PRE'::text]))),
    CONSTRAINT fact_team_fumble_events_uncredited_outcome_check CHECK (((recovery_sequence <> 0) OR ((recovering_team_code IS NULL) AND (event_outcome IS NOT NULL)))),
    CONSTRAINT fact_team_fumble_events_week_check CHECK ((week > 0))
);

ALTER TABLE public.fact_team_fumble_events ALTER COLUMN fumble_event_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fact_team_fumble_events_fumble_event_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE VIEW public.v_team_fumble_recovery_counts WITH (security_invoker = true) AS
 SELECT s.game_id,
    g.season_id,
    g.week,
    g.season_type,
    t.nflverse_team_code AS team_code,
    (count(e.fumble_event_id) FILTER (WHERE ((e.recovery_category = 'defensive'::text) AND (e.is_opponent_recovery IS TRUE))))::integer AS defensive_recoveries,
    (count(e.fumble_event_id) FILTER (WHERE ((e.recovery_category = 'special_teams'::text) AND (e.is_opponent_recovery IS TRUE))))::integer AS special_teams_recoveries,
    (count(e.fumble_event_id) FILTER (WHERE (e.recovery_category = 'offensive'::text)))::integer AS offensive_recoveries,
    (count(e.fumble_event_id) FILTER (WHERE ((e.recovery_category = 'unknown'::text) OR (e.is_opponent_recovery IS NULL))))::integer AS unresolved_recoveries,
    s.status AS ingestion_status,
    s.classifier_version
   FROM (((public.fact_pbp_game_ingestion_status s
     JOIN public.dim_game g ON ((g.game_id = s.game_id)))
     JOIN public.dim_team t ON (((t.nflverse_team_code = g.home_team_code) OR (t.nflverse_team_code = g.away_team_code))))
     LEFT JOIN public.fact_team_fumble_events e ON (((e.game_id = s.game_id) AND (e.recovering_team_code = t.nflverse_team_code))))
  GROUP BY s.game_id, g.season_id, g.week, g.season_type, t.nflverse_team_code, s.status, s.classifier_version;

ALTER TABLE ONLY public.dim_fantasy_league
    ADD CONSTRAINT dim_fantasy_league_pkey PRIMARY KEY (fantasy_league_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_pkey PRIMARY KEY (calculated_player_score_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_pkey PRIMARY KEY (calculated_team_score_id);

ALTER TABLE ONLY public.fact_league_scoring_settings
    ADD CONSTRAINT fact_league_scoring_settings_pkey PRIMARY KEY (scoring_settings_id);

ALTER TABLE ONLY public.fact_pbp_game_ingestion_status
    ADD CONSTRAINT fact_pbp_game_ingestion_status_pkey PRIMARY KEY (game_id);

ALTER TABLE ONLY public.fact_scoring_calculation_runs
    ADD CONSTRAINT fact_scoring_calculation_runs_pkey PRIMARY KEY (calculation_run_id);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_game_id_play_id_recovery_sequence_key UNIQUE (game_id, play_id, recovery_sequence);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_pkey PRIMARY KEY (fumble_event_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT uq_calculated_player_score_per_run UNIQUE (calculation_run_id, player_id, game_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT uq_calculated_team_score_per_run UNIQUE (calculation_run_id, team_code, game_id);

ALTER TABLE ONLY public.dim_fantasy_league
    ADD CONSTRAINT uq_fantasy_league_platform_external_season UNIQUE (platform, external_league_id, season_id);

ALTER TABLE ONLY public.fact_league_scoring_settings
    ADD CONSTRAINT uq_league_scoring_version UNIQUE (fantasy_league_id, configuration_version);

CREATE INDEX idx_fantasy_league_season ON public.dim_fantasy_league USING btree (season_id);

CREATE INDEX idx_fantasy_scoring_league ON public.fact_league_scoring_settings USING btree (fantasy_league_id);

CREATE INDEX idx_fumble_events_game_team ON public.fact_team_fumble_events USING btree (game_id, recovering_team_code, recovery_category);

CREATE INDEX ix_calculated_player_score_player ON public.fact_calculated_player_weekly_scores USING btree (player_id, season_id, season_type, week);

CREATE INDEX ix_calculated_player_score_settings ON public.fact_calculated_player_weekly_scores USING btree (scoring_settings_id);

CREATE INDEX ix_calculated_team_score_settings ON public.fact_calculated_team_weekly_scores USING btree (scoring_settings_id);

CREATE INDEX ix_calculated_team_score_team ON public.fact_calculated_team_weekly_scores USING btree (team_code, season_id, season_type, week);

CREATE INDEX ix_scoring_runs_settings_week ON public.fact_scoring_calculation_runs USING btree (scoring_settings_id, season_id, season_type, week);

CREATE UNIQUE INDEX uq_current_scoring_configuration ON public.fact_league_scoring_settings USING btree (fantasy_league_id) WHERE (is_current = true);

CREATE UNIQUE INDEX uq_dst_scores_settings_game_team ON public.fact_calculated_team_weekly_scores USING btree (scoring_settings_id, game_id, team_code);

ALTER TABLE ONLY public.dim_fantasy_league
    ADD CONSTRAINT dim_fantasy_league_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.dim_season(season_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_calculation_run_id_fkey FOREIGN KEY (calculation_run_id) REFERENCES public.fact_scoring_calculation_runs(calculation_run_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_game_id_fkey FOREIGN KEY (game_id) REFERENCES public.dim_game(game_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.dim_player(player_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_scoring_settings_id_fkey FOREIGN KEY (scoring_settings_id) REFERENCES public.fact_league_scoring_settings(scoring_settings_id);

ALTER TABLE ONLY public.fact_calculated_player_weekly_scores
    ADD CONSTRAINT fact_calculated_player_weekly_scores_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.dim_season(season_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_calculation_run_id_fkey FOREIGN KEY (calculation_run_id) REFERENCES public.fact_scoring_calculation_runs(calculation_run_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_game_id_fkey FOREIGN KEY (game_id) REFERENCES public.dim_game(game_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_scoring_settings_id_fkey FOREIGN KEY (scoring_settings_id) REFERENCES public.fact_league_scoring_settings(scoring_settings_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.dim_season(season_id);

ALTER TABLE ONLY public.fact_calculated_team_weekly_scores
    ADD CONSTRAINT fact_calculated_team_weekly_scores_team_code_fkey FOREIGN KEY (team_code) REFERENCES public.dim_team(nflverse_team_code);

ALTER TABLE ONLY public.fact_league_scoring_settings
    ADD CONSTRAINT fact_league_scoring_settings_fantasy_league_id_fkey FOREIGN KEY (fantasy_league_id) REFERENCES public.dim_fantasy_league(fantasy_league_id);

ALTER TABLE ONLY public.fact_pbp_game_ingestion_status
    ADD CONSTRAINT fact_pbp_game_ingestion_status_game_id_fkey FOREIGN KEY (game_id) REFERENCES public.dim_game(game_id);

ALTER TABLE ONLY public.fact_scoring_calculation_runs
    ADD CONSTRAINT fact_scoring_calculation_runs_scoring_settings_id_fkey FOREIGN KEY (scoring_settings_id) REFERENCES public.fact_league_scoring_settings(scoring_settings_id);

ALTER TABLE ONLY public.fact_scoring_calculation_runs
    ADD CONSTRAINT fact_scoring_calculation_runs_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.dim_season(season_id);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_fumbled_team_code_fkey FOREIGN KEY (fumbled_team_code) REFERENCES public.dim_team(nflverse_team_code);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_game_id_fkey FOREIGN KEY (game_id) REFERENCES public.dim_game(game_id);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_recovering_team_code_fkey FOREIGN KEY (recovering_team_code) REFERENCES public.dim_team(nflverse_team_code);

ALTER TABLE ONLY public.fact_team_fumble_events
    ADD CONSTRAINT fact_team_fumble_events_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.dim_season(season_id);

ALTER TABLE public.dim_fantasy_league ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_calculated_player_weekly_scores ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_calculated_team_weekly_scores ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_league_scoring_settings ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_pbp_game_ingestion_status ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_scoring_calculation_runs ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.fact_team_fumble_events ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.pipeline_runs ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.calculate_player_weekly_scores(p_scoring_settings_id uuid, p_season integer, p_week integer, p_season_type text DEFAULT 'REG'::text, p_engine_version text DEFAULT '1.3.0'::text)
 RETURNS uuid
 LANGUAGE plpgsql
AS $function$
DECLARE
    v_run_id uuid;
    v_settings jsonb;
    v_season_id integer;
    v_rows integer;
BEGIN
    -- Validate inputs
    IF p_week < 1 THEN
        RAISE EXCEPTION 'Week must be greater than zero';
    END IF;

    IF p_season_type NOT IN ('REG', 'POST', 'PRE') THEN
        RAISE EXCEPTION 'Invalid season type: %', p_season_type;
    END IF;

    SELECT settings
    INTO v_settings
    FROM public.fact_league_scoring_settings
    WHERE scoring_settings_id = p_scoring_settings_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Scoring configuration % not found',
            p_scoring_settings_id;
    END IF;

    SELECT season_id
    INTO v_season_id
    FROM public.dim_season
    WHERE season_id = p_season;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Season % not found', p_season;
    END IF;

    -- Create calculation run
    INSERT INTO public.fact_scoring_calculation_runs (
        scoring_settings_id,
        season_id,
        week,
        season_type,
        engine_version
    )
    VALUES (
        p_scoring_settings_id,
        v_season_id,
        p_week,
        p_season_type,
        p_engine_version
    )
    RETURNING calculation_run_id INTO v_run_id;

    WITH source_stats AS (
        SELECT
            f.player_id,
            f.game_id,
            f.season_id,
            f.week,
            f.season_type,
            dp.position,

            ARRAY_AGG(
                f.weekly_stat_id
                ORDER BY f.weekly_stat_id
            ) AS source_weekly_stat_ids,

            -- Passing
            SUM(COALESCE(f.passing_yards, 0)) AS passing_yards,
            SUM(COALESCE(f.passing_tds, 0)) AS passing_tds,
            SUM(COALESCE(f.passing_interceptions, 0)) AS interceptions,
            SUM(COALESCE(f.passing_2pt_conversions, 0)) AS passing_2pt,

            -- Rushing
            SUM(COALESCE(f.rushing_yards, 0)) AS rushing_yards,
            SUM(COALESCE(f.rushing_tds, 0)) AS rushing_tds,
            SUM(COALESCE(f.rushing_2pt_conversions, 0)) AS rushing_2pt,

            -- Receiving
            SUM(COALESCE(f.receptions, 0)) AS receptions,
            SUM(COALESCE(f.receiving_yards, 0)) AS receiving_yards,
            SUM(COALESCE(f.receiving_tds, 0)) AS receiving_tds,
            SUM(COALESCE(f.receiving_2pt_conversions, 0)) AS receiving_2pt,
            SUM(COALESCE(f.special_teams_tds, 0)) AS special_teams_tds,

            -- Fumbles lost
            SUM(
                COALESCE(
                    NULLIF(
                        f.raw_extra_stats ->> 'fumbles_lost_total',
                        ''
                    )::numeric,
                    f.fumbles_lost,
                    0
                )
            ) AS fumbles_lost,

            -- Made field goals
            SUM(COALESCE(f.fg_made_0_19, 0)) AS fg_0_19,
            SUM(COALESCE(f.fg_made_20_29, 0)) AS fg_20_29,
            SUM(COALESCE(f.fg_made_30_39, 0)) AS fg_30_39,
            SUM(COALESCE(f.fg_made_40_49, 0)) AS fg_40_49,

            SUM(
                CASE
                    WHEN (f.raw_extra_stats ->> 'fg_made_50_59')
                        ~ '^-?[0-9]+(\.[0-9]+)?$'
                    THEN
                        (f.raw_extra_stats ->> 'fg_made_50_59')::numeric
                    ELSE 0
                END
            ) AS fg_50_59,

            SUM(
                CASE
                    WHEN (f.raw_extra_stats ->> 'fg_made_60_')
                        ~ '^-?[0-9]+(\.[0-9]+)?$'
                    THEN
                        (f.raw_extra_stats ->> 'fg_made_60_')::numeric
                    ELSE 0
                END
            ) AS fg_60_plus,

            -- Missed and blocked field goals
            SUM(COALESCE(f.fg_missed, 0)) AS fg_missed,
            SUM(COALESCE(f.fg_blocked, 0)) AS fg_blocked,

            -- Extra points
            SUM(COALESCE(f.pat_made, 0)) AS pat_made,
            SUM(COALESCE(f.pat_missed, 0)) AS pat_missed

        FROM public.fact_player_weekly_stats f
        JOIN public.dim_player dp
            ON dp.player_id = f.player_id

        WHERE f.season_id = v_season_id
          AND f.week = p_week
          AND f.season_type = p_season_type
          AND f.player_id IS NOT NULL
          AND f.game_id IS NOT NULL

        -- Intentionally no position restriction.
        -- A CB who records rushing or receiving stats must be scored.

        GROUP BY
            f.player_id,
            f.game_id,
            f.season_id,
            f.week,
            f.season_type,
            dp.position
    ),

    calculated AS (
        SELECT
            s.*,

            -- Passing
            (
                s.passing_yards *
                    COALESCE((v_settings ->> 'pass_yd')::numeric, 0)
                +
                s.passing_tds *
                    COALESCE((v_settings ->> 'pass_td')::numeric, 0)
                +
                s.interceptions *
                    COALESCE((v_settings ->> 'pass_int')::numeric, 0)
                +
                s.passing_2pt *
                    COALESCE((v_settings ->> 'pass_2pt')::numeric, 0)
            ) AS passing_points,

            -- Rushing
            (
                s.rushing_yards *
                    COALESCE((v_settings ->> 'rush_yd')::numeric, 0)
                +
                s.rushing_tds *
                    COALESCE((v_settings ->> 'rush_td')::numeric, 0)
                +
                s.rushing_2pt *
                    COALESCE((v_settings ->> 'rush_2pt')::numeric, 0)
            ) AS rushing_points,

            -- Receiving, including configurable TE premium
            (
                s.receptions *
                    (
                        COALESCE((v_settings ->> 'rec')::numeric, 0)
                        +
                        CASE
                            WHEN s.position = 'TE'
                            THEN COALESCE(
                                (v_settings ->> 'bonus_rec_te')::numeric,
                                0
                            )
                            ELSE 0
                        END
                    )
                +
                s.receiving_yards *
                    COALESCE((v_settings ->> 'rec_yd')::numeric, 0)
                +
                s.receiving_tds *
                    COALESCE((v_settings ->> 'rec_td')::numeric, 0)
                +
                s.receiving_2pt *
                    COALESCE((v_settings ->> 'rec_2pt')::numeric, 0)
            ) AS receiving_points,

            -- Fumbles lost
            (
                s.fumbles_lost *
                    COALESCE((v_settings ->> 'fum_lost')::numeric, 0)
            ) AS fumble_points,

            -- Field goals
            (
                s.fg_0_19 *
                    COALESCE((v_settings ->> 'fgm_0_19')::numeric, 0)
                +
                s.fg_20_29 *
                    COALESCE((v_settings ->> 'fgm_20_29')::numeric, 0)
                +
                s.fg_30_39 *
                    COALESCE((v_settings ->> 'fgm_30_39')::numeric, 0)
                +
                s.fg_40_49 *
                    COALESCE((v_settings ->> 'fgm_40_49')::numeric, 0)
                +
                s.fg_50_59 *
                    COALESCE((v_settings ->> 'fgm_50_59')::numeric, 0)
                +
                s.fg_60_plus *
                    COALESCE((v_settings ->> 'fgm_60p')::numeric, 0)
                +
                (s.fg_missed + s.fg_blocked) *
                    COALESCE((v_settings ->> 'fgmiss')::numeric, 0)
            ) AS field_goal_points,

            -- Extra points
            (
                s.pat_made *
                    COALESCE((v_settings ->> 'xpm')::numeric, 0)
                +
                s.pat_missed *
                    COALESCE((v_settings ->> 'xpmiss')::numeric, 0)
            ) AS extra_point_points,

            (s.special_teams_tds * COALESCE((v_settings ->> 'st_td')::numeric, 0)) AS special_teams_points

        FROM source_stats s
    ),

    totals AS (
        SELECT
            c.*,

            (
                c.passing_points
                + c.rushing_points
                + c.receiving_points
                + c.fumble_points
                + c.field_goal_points
                + c.extra_point_points + c.special_teams_points
            ) AS calculated_points

        FROM calculated c
    )

    INSERT INTO public.fact_calculated_player_weekly_scores (
        calculation_run_id,
        scoring_settings_id,
        player_id,
        game_id,
        season_id,
        week,
        season_type,
        calculated_points,
        scoring_breakdown,
        source_weekly_stat_ids
    )
    SELECT
        v_run_id,
        p_scoring_settings_id,
        t.player_id,
        t.game_id,
        t.season_id,
        t.week,
        t.season_type,
        t.calculated_points,

        jsonb_build_object(
            'passing', t.passing_points,
            'rushing', t.rushing_points,
            'receiving', t.receiving_points,
            'fumbles', t.fumble_points,
            'field_goals', t.field_goal_points,
            'extra_points', t.extra_point_points, 'special_teams', t.special_teams_points
        ),

        t.source_weekly_stat_ids

    FROM totals t

    -- Only write players with at least one relevant offensive
    -- or kicking statistic. Defensive-only stats belong in DST
    -- calculations, not this individual offensive score function.
    WHERE
        t.passing_yards <> 0
        OR t.passing_tds <> 0
        OR t.interceptions <> 0
        OR t.passing_2pt <> 0
        OR t.rushing_yards <> 0
        OR t.rushing_tds <> 0
        OR t.rushing_2pt <> 0
        OR t.receptions <> 0
        OR t.receiving_yards <> 0
        OR t.receiving_tds <> 0
        OR t.receiving_2pt <> 0
        OR t.fumbles_lost <> 0
        OR t.fg_0_19 <> 0
        OR t.fg_20_29 <> 0
        OR t.fg_30_39 <> 0
        OR t.fg_40_49 <> 0
        OR t.fg_50_59 <> 0
        OR t.fg_60_plus <> 0
        OR t.fg_missed <> 0
        OR t.fg_blocked <> 0
        OR t.pat_made <> 0
        OR t.pat_missed <> 0 OR t.special_teams_tds <> 0;

    GET DIAGNOSTICS v_rows = ROW_COUNT;

    UPDATE public.fact_scoring_calculation_runs
    SET
        player_rows_written = v_rows,
        run_status = 'succeeded',
        completed_at = now()
    WHERE calculation_run_id = v_run_id;

    RETURN v_run_id;

EXCEPTION WHEN OTHERS THEN
    IF v_run_id IS NOT NULL THEN
        UPDATE public.fact_scoring_calculation_runs
        SET
            run_status = 'failed',
            completed_at = now(),
            notes = jsonb_build_object('error', SQLERRM)
        WHERE calculation_run_id = v_run_id;
    END IF;

    RAISE;
END;
$function$;

CREATE OR REPLACE FUNCTION public.backfill_player_scores(p_season integer, p_season_type text DEFAULT 'REG'::text, p_engine_version text DEFAULT '1.3.0'::text)
 RETURNS TABLE(processed_week integer, calculation_run_id uuid, result text)
 LANGUAGE plpgsql
AS $function$
DECLARE
    v_week integer;
    v_run_id uuid;
    v_settings_id uuid :=
        '94c2c6c0-251b-4ca2-9086-af6927d5bdc6'::uuid;
BEGIN
    IF p_season_type NOT IN ('REG', 'POST') THEN
        RAISE EXCEPTION
            'Invalid season type: %', p_season_type;
    END IF;

    FOR v_week IN
        SELECT DISTINCT f.week
        FROM public.fact_player_weekly_stats f
        WHERE f.season_id = p_season
          AND f.season_type = p_season_type
        ORDER BY f.week
    LOOP
        processed_week := v_week;

        SELECT r.calculation_run_id
        INTO v_run_id
        FROM public.fact_scoring_calculation_runs r
        WHERE r.scoring_settings_id = v_settings_id
          AND r.season_id = p_season
          AND r.week = v_week
          AND r.season_type = p_season_type
          AND r.engine_version = p_engine_version
          AND r.run_status = 'succeeded'
        ORDER BY r.completed_at DESC NULLS LAST
        LIMIT 1;

        IF FOUND THEN
            calculation_run_id := v_run_id;
            result := 'skipped_existing';
        ELSE
            v_run_id :=
                public.calculate_player_weekly_scores(
                    v_settings_id,
                    p_season,
                    v_week,
                    p_season_type,
                    p_engine_version
                );

            calculation_run_id := v_run_id;
            result := 'calculated';
        END IF;

        RETURN NEXT;
    END LOOP;
END;
$function$;

CREATE OR REPLACE FUNCTION public.calculate_def_recovery_points(p_def_recoveries numeric, p_st_recoveries numeric, p_scoring_settings jsonb)
 RETURNS numeric
 LANGUAGE sql
 IMMUTABLE
AS $function$
    SELECT
        COALESCE(p_def_recoveries, 0)
            * COALESCE(
                (p_scoring_settings ->> 'fum_rec')::numeric,
                0
            )
        +
        COALESCE(p_st_recoveries, 0)
            * COALESCE(
                (p_scoring_settings ->> 'def_st_fum_rec')::numeric,
                0
            );
$function$;

CREATE OR REPLACE FUNCTION public.calculate_team_weekly_scores_core(p_scoring_settings_id uuid, p_season integer, p_week integer, p_season_type text DEFAULT 'REG'::text, p_engine_version text DEFAULT 'def-1.4.0'::text)
 RETURNS uuid
 LANGUAGE plpgsql
AS $function$
DECLARE
    v_run_id uuid;
    v_settings jsonb;
    v_rows integer;
BEGIN
    SELECT settings
    INTO v_settings
    FROM public.fact_league_scoring_settings
    WHERE scoring_settings_id = p_scoring_settings_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'Scoring configuration not found: %',
            p_scoring_settings_id;
    END IF;

    IF p_season IS NULL
       OR p_week IS NULL
       OR p_week < 1 THEN
        RAISE EXCEPTION 'Invalid season or week';
    END IF;

    -- Fail closed if this season has not had its
    -- PBP fumble events imported.
    IF NOT EXISTS (
        SELECT 1
        FROM public.fact_team_fumble_events
        WHERE season_id = p_season
          AND season_type = p_season_type
    ) THEN
        RAISE EXCEPTION
            'No PBP fumble events imported for season % (%)',
            p_season, p_season_type;
    END IF;

    INSERT INTO public.fact_scoring_calculation_runs (
        scoring_settings_id,
        season_id,
        week,
        season_type,
        engine_version,
        run_status
    )
    VALUES (
        p_scoring_settings_id,
        p_season,
        p_week,
        p_season_type,
        p_engine_version,
        'running'
    )
    RETURNING calculation_run_id INTO v_run_id;

    WITH games AS (
        SELECT *
        FROM public.dim_game
        WHERE season_id = p_season
          AND week = p_week
          AND season_type = p_season_type
          AND UPPER(game_status) = 'FINAL'
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
    ),

    game_teams AS (
        SELECT
            game_id,
            season_id,
            week,
            season_type,
            CASE
                WHEN home_team_code = 'LA'
                    THEN 'LAR'
                ELSE home_team_code
            END AS team_code,
            away_score AS points_allowed,
            CASE
                WHEN away_team_code = 'LA'
                    THEN 'LAR'
                ELSE away_team_code
            END AS opponent_code
        FROM games

        UNION ALL

        SELECT
            game_id,
            season_id,
            week,
            season_type,
            CASE
                WHEN away_team_code = 'LA'
                    THEN 'LAR'
                ELSE away_team_code
            END AS team_code,
            home_score AS points_allowed,
            CASE
                WHEN home_team_code = 'LA'
                    THEN 'LAR'
                ELSE home_team_code
            END AS opponent_code
        FROM games
    ),

    team_stats AS (
        SELECT
            p.game_id,
            CASE
                WHEN p.team_code = 'LA'
                    THEN 'LAR'
                ELSE p.team_code
            END AS team_code,

            SUM(COALESCE(p.def_sacks, 0))
                AS sacks,

            SUM(COALESCE(p.def_interceptions, 0))
                AS interceptions,

            SUM(COALESCE(p.def_fumbles_forced, 0))
                AS forced_fumbles,

            SUM(COALESCE(p.fumble_recovery_tds, 0))
                AS recovery_touchdowns,

            SUM(COALESCE(p.def_tds, 0))
                AS defensive_tds,

            SUM(COALESCE(p.special_teams_tds, 0))
                AS special_teams_tds,

            SUM(COALESCE(p.def_safeties, 0))
                AS safeties,

            SUM(
                COALESCE(p.def_punt_blocks, 0)
                + COALESCE(p.def_pat_blocks, 0)
                + COALESCE(p.def_fg_blocks, 0)
            ) AS blocked_kicks,

            ARRAY_AGG(p.weekly_stat_id)
                AS source_ids

        FROM public.fact_player_weekly_stats p
        JOIN games g
          ON g.game_id = p.game_id

        WHERE p.season_id = p_season
          AND p.week = p_week
          AND p.season_type = p_season_type

        GROUP BY
            p.game_id,
            CASE
                WHEN p.team_code = 'LA'
                    THEN 'LAR'
                ELSE p.team_code
            END
    ),

    -- Event-level recoveries from NFLverse PBP.
    -- No manual corrections or weekly recovery totals.
    pbp_recoveries AS (
        SELECT
            e.game_id,

            CASE
                WHEN e.recovering_team_code = 'LA'
                    THEN 'LAR'
                ELSE e.recovering_team_code
            END AS team_code,

            COUNT(*) FILTER (
                WHERE e.recovery_category = 'defensive'
                  AND e.is_opponent_recovery = true
            ) AS defensive_recoveries,

            COUNT(*) FILTER (
                WHERE e.recovery_category = 'special_teams'
                  AND e.is_opponent_recovery = true
            ) AS special_teams_recoveries

        FROM public.fact_team_fumble_events e
        JOIN games g
          ON g.game_id = e.game_id

        WHERE e.season_id = p_season
          AND e.week = p_week
          AND e.season_type = p_season_type
          AND e.event_outcome = 'recovered'

        GROUP BY
            e.game_id,
            CASE
                WHEN e.recovering_team_code = 'LA'
                    THEN 'LAR'
                ELSE e.recovering_team_code
            END
    ),

    base AS (
        SELECT
            gt.*,

            COALESCE(ts.sacks, 0)
                AS sacks,

            COALESCE(ts.interceptions, 0)
                AS interceptions,

            COALESCE(ts.forced_fumbles, 0)
                AS forced_fumbles,

            COALESCE(pbp.defensive_recoveries, 0)
                + COALESCE(pbp.special_teams_recoveries, 0)
                AS total_opponent_recoveries,

            COALESCE(pbp.defensive_recoveries, 0)
                AS defensive_recoveries,

            COALESCE(pbp.special_teams_recoveries, 0)
                AS special_teams_recoveries,

            COALESCE(ts.recovery_touchdowns, 0)
                AS recovery_touchdowns,

            COALESCE(ts.defensive_tds, 0)
                AS defensive_tds,

            COALESCE(ts.special_teams_tds, 0)
                AS special_teams_tds,

            COALESCE(ts.safeties, 0)
                AS safeties,

            COALESCE(ts.blocked_kicks, 0)
                AS blocked_kicks,

            gt.points_allowed
                AS raw_points_allowed,


            COALESCE(opp.defensive_tds, 0)
                + COALESCE(opp.recovery_touchdowns, 0)
                AS opponent_defensive_tds,

            COALESCE(opp.safeties, 0)
                AS opponent_safeties,

            COALESCE(opp.safeties, 0) * 2
                AS opponent_safety_deduction,


            (
                COALESCE(opp.defensive_tds, 0)
                + COALESCE(opp.recovery_touchdowns, 0)
            ) * 6
                AS opponent_defensive_td_deduction,

            GREATEST(
                gt.points_allowed
                - (
                    COALESCE(opp.defensive_tds, 0)
                    + COALESCE(opp.recovery_touchdowns, 0)
                ) * 6
                - COALESCE(opp.safeties, 0) * 2,
                0
            ) AS final_points_allowed,



            COALESCE(ts.source_ids, '{}'::bigint[])
                AS source_ids,

            (ts.game_id IS NOT NULL)
                AS has_team_stats

        FROM game_teams gt

        LEFT JOIN team_stats ts
          ON ts.game_id = gt.game_id
         AND ts.team_code = gt.team_code

        LEFT JOIN team_stats opp
          ON opp.game_id = gt.game_id
         AND opp.team_code = gt.opponent_code

        LEFT JOIN pbp_recoveries pbp
          ON pbp.game_id = gt.game_id
         AND pbp.team_code = gt.team_code
    ),

    components AS (
        SELECT
            b.*,

            CASE
                WHEN final_points_allowed = 0
                    THEN COALESCE(
                        (v_settings->>'pts_allow_0')::numeric, 0
                    )
                WHEN final_points_allowed BETWEEN 1 AND 6
                    THEN COALESCE(
                        (v_settings->>'pts_allow_1_6')::numeric, 0
                    )
                WHEN final_points_allowed BETWEEN 7 AND 13
                    THEN COALESCE(
                        (v_settings->>'pts_allow_7_13')::numeric, 0
                    )
                WHEN final_points_allowed BETWEEN 14 AND 20
                    THEN COALESCE(
                        (v_settings->>'pts_allow_14_20')::numeric, 0
                    )
                WHEN final_points_allowed BETWEEN 21 AND 27
                    THEN COALESCE(
                        (v_settings->>'pts_allow_21_27')::numeric, 0
                    )
                WHEN final_points_allowed BETWEEN 28 AND 34
                    THEN COALESCE(
                        (v_settings->>'pts_allow_28_34')::numeric, 0
                    )
                WHEN final_points_allowed >= 35
                    THEN COALESCE(
                        (v_settings->>'pts_allow_35p')::numeric, 0
                    )
                ELSE 0
            END AS points_allowed_points,

            sacks
                * COALESCE(
                    (v_settings->>'sack')::numeric, 0
                ) AS sack_points,

            interceptions
                * COALESCE(
                    (v_settings->>'int')::numeric, 0
                ) AS interception_points,

            forced_fumbles
                * COALESCE(
                    (v_settings->>'ff')::numeric, 0
                ) AS forced_fumble_points,

            defensive_recoveries
                * COALESCE(
                    (v_settings->>'fum_rec')::numeric, 0
                ) AS defensive_recovery_points,

            special_teams_recoveries
                * COALESCE(
                    (v_settings->>'def_st_fum_rec')::numeric, 0
                ) AS special_recovery_points,

            recovery_touchdowns
                * COALESCE(
                    (v_settings->>'fum_rec_td')::numeric, 0
                ) AS recovery_td_points,

            defensive_tds
                * COALESCE(
                    (v_settings->>'def_td')::numeric, 0
                ) AS defensive_td_points,

            special_teams_tds
                * COALESCE(
                    (v_settings->>'def_st_td')::numeric, 0
                ) AS special_teams_td_points,

            safeties
                * COALESCE(
                    (v_settings->>'safe')::numeric, 0
                ) AS safety_points,

            blocked_kicks
                * COALESCE(
                    (v_settings->>'blk_kick')::numeric, 0
                ) AS blocked_kick_points

        FROM base b
    ),

    final_scores AS (
        SELECT
            *,
            (
                points_allowed_points
                + sack_points
                + interception_points
                + forced_fumble_points
                + defensive_recovery_points
                + special_recovery_points
                + recovery_td_points
                + defensive_td_points
                + special_teams_td_points
                + safety_points
                + blocked_kick_points
            ) AS fantasy_points
        FROM components
    )

    INSERT INTO public.fact_calculated_team_weekly_scores (
        calculation_run_id,
        scoring_settings_id,
        team_code,
        game_id,
        season_id,
        week,
        season_type,
        calculated_points,
        scoring_breakdown,
        source_weekly_stat_ids
    )
    SELECT
        v_run_id,
        p_scoring_settings_id,
        team_code,
        game_id,
        season_id,
        week,
        season_type,
        fantasy_points,

        jsonb_build_object(
            'sacks', sacks,
            'interceptions', interceptions,
            'forced_fumbles', forced_fumbles,
            'total_opponent_recoveries',
                total_opponent_recoveries,
            'defensive_recoveries', defensive_recoveries,
            'special_teams_recoveries',
                special_teams_recoveries,
            'recovery_touchdowns', recovery_touchdowns,
            'defensive_tds', defensive_tds,
            'special_teams_tds', special_teams_tds,
            'safeties', safeties,
            'blocked_kicks', blocked_kicks,
            'points_allowed', final_points_allowed,
            'raw_points_allowed', raw_points_allowed,
            'opponent_defensive_tds',
                opponent_defensive_tds,
            'opponent_defensive_td_deduction',
                opponent_defensive_td_deduction,
            'adjusted_points_allowed',
                final_points_allowed,
            'points_allowed_provisional', true,
            'has_team_stats', has_team_stats,
            'points_allowed_points',
                points_allowed_points,
            'sack_points', sack_points,
            'interception_points',
                interception_points,
            'forced_fumble_points',
                forced_fumble_points,
            'defensive_recovery_points',
                defensive_recovery_points,
            'special_recovery_points',
                special_recovery_points,
            'recovery_td_points',
                recovery_td_points,
            'defensive_td_points',
                defensive_td_points,
            'special_teams_td_points',
                special_teams_td_points,
            'safety_points', safety_points,
            'blocked_kick_points',
                blocked_kick_points,
            'engine_version', p_engine_version,
            'fumble_source', 'nflverse_pbp'
        ),

        source_ids

    FROM final_scores

    ON CONFLICT (
        scoring_settings_id,
        game_id,
        team_code
    )
    DO UPDATE SET
    calculation_run_id = EXCLUDED.calculation_run_id,
    season_id = EXCLUDED.season_id,
    week = EXCLUDED.week,
    season_type = EXCLUDED.season_type,
    calculated_points = EXCLUDED.calculated_points,
    scoring_breakdown = EXCLUDED.scoring_breakdown,
    source_weekly_stat_ids = EXCLUDED.source_weekly_stat_ids;

    GET DIAGNOSTICS v_rows = ROW_COUNT;

    UPDATE public.fact_scoring_calculation_runs
    SET
        run_status = 'succeeded',
        team_rows_written = v_rows,
        completed_at = NOW(),
        notes = jsonb_build_object(
            'scoring_type', 'team_defense',
            'fumble_source', 'nflverse_pbp',
            'fumble_classifier_version',
                'pbp-fumble-outcome-1.1.4',
            'points_allowed_provisional', true,
            'engine_version', p_engine_version
        )
    WHERE calculation_run_id = v_run_id;

    RETURN v_run_id;
END;
$function$;

-- Retain private access to raw and canonical objects on Supabase.
ALTER TABLE public.dim_player ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dim_team ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dim_stadium ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dim_season ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dim_game ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dim_sleeper_player ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.bridge_player_ids ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fact_player_weekly_stats ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.dim_player, public.dim_team, public.dim_stadium, public.dim_season, public.dim_game,
    public.dim_sleeper_player, public.bridge_player_ids, public.fact_player_weekly_stats,
    public.dim_fantasy_league, public.fact_league_scoring_settings, public.fact_scoring_calculation_runs,
    public.fact_calculated_player_weekly_scores, public.fact_calculated_team_weekly_scores,
    public.fact_team_fumble_events, public.fact_pbp_game_ingestion_status, public.pipeline_runs,
    public.v_team_fumble_recovery_counts FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE ON public.dim_player, public.dim_team, public.dim_stadium, public.dim_season,
    public.dim_game, public.dim_sleeper_player, public.bridge_player_ids, public.fact_player_weekly_stats,
    public.dim_fantasy_league, public.fact_league_scoring_settings, public.pipeline_runs TO service_role;
GRANT SELECT ON public.fact_calculated_team_weekly_scores, public.fact_team_fumble_events,
    public.fact_pbp_game_ingestion_status, public.v_team_fumble_recovery_counts TO service_role;

REVOKE ALL ON FUNCTION public.calculate_player_weekly_scores(uuid,integer,integer,text,text),
    public.backfill_player_scores(integer,text,text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.calculate_player_weekly_scores(uuid,integer,integer,text,text),
    public.backfill_player_scores(integer,text,text) TO service_role;
REVOKE ALL ON FUNCTION public.calculate_def_recovery_points(numeric,numeric,jsonb),
    public.calculate_team_weekly_scores_core(uuid,integer,integer,text,text)
    FROM PUBLIC, anon, authenticated, service_role;

COMMIT;
