-- Run only in a disposable database before applying migrations 009 and 010.
create role anon;
create role authenticated;
create role service_role bypassrls;
create table public.dim_season(season_id integer primary key);
create table public.dim_player(player_id uuid primary key);
create table public.dim_fantasy_league(
    fantasy_league_id uuid primary key, total_teams integer, platform text, external_league_id text
);
create table public.fact_league_scoring_settings(
    scoring_settings_id uuid primary key, fantasy_league_id uuid references public.dim_fantasy_league, is_current boolean
);
create table public.fact_projection_run(
    run_id uuid primary key, scoring_settings_id uuid, season_id integer, assumptions jsonb,
    unique(scoring_settings_id,run_id)
);
create table public.current_projection_publication(scoring_settings_id uuid primary key,run_id uuid);
create table public.fact_fantasy_asset_valuation(run_id uuid,value float8);
grant select on public.dim_fantasy_league,public.fact_league_scoring_settings,public.fact_projection_run,
    public.current_projection_publication,public.fact_fantasy_asset_valuation to service_role;
