create table if not exists public.fact_fantasy_rookie_draft (
    draft_id text primary key,
    source text not null,
    external_league_id text not null,
    fantasy_league_id uuid not null references public.dim_fantasy_league,
    draft_year integer not null,
    draft_type text not null check (draft_type='rookie'),
    teams integer not null check (teams>0),
    rounds integer not null check (rounds>0),
    lineup jsonb, scoring jsonb, source_settings jsonb not null,
    retrieved_at timestamptz not null
);
create table if not exists public.fact_fantasy_rookie_selection (
    draft_id text not null references public.fact_fantasy_rookie_draft,
    overall_pick integer not null check (overall_pick>0),
    round_number integer not null check (round_number>0),
    slot integer not null check (slot>0),
    source_player_id text not null,
    player_id uuid references public.dim_player,
    mapping_status text not null check (mapping_status in ('mapped','unmapped')),
    check ((mapping_status='mapped') = (player_id is not null)),
    primary key(draft_id,overall_pick)
);
create index if not exists rookie_selection_player on public.fact_fantasy_rookie_selection(player_id);
create table if not exists public.fact_draft_source_coverage (
    fantasy_league_id uuid not null references public.dim_fantasy_league,
    source text not null,
    audit jsonb not null,
    primary key(fantasy_league_id,source)
);
create table if not exists public.dim_draft_pick_method (
    method_version text primary key check (method_version ~ '^[0-9a-f]{64}$'),
    scoring_settings_id uuid not null references public.fact_league_scoring_settings,
    training_through integer not null references public.dim_season,
    method text not null check (method in ('nfl_draft_capital_proxy','empirical')),
    manifest jsonb not null,
    created_at timestamptz not null default now(),
    unique(method_version,scoring_settings_id)
);
create table if not exists public.fact_draft_pick_run (
    pick_run_id uuid primary key default gen_random_uuid(),
    run_key text not null unique check (run_key ~ '^[0-9a-f]{64}$'),
    player_run_id uuid not null,
    scoring_settings_id uuid not null,
    fantasy_league_id uuid not null references public.dim_fantasy_league,
    method_version text not null,
    teams integer not null check (teams>0),
    rounds integer not null check (rounds>0),
    format jsonb not null,
    anchor double precision not null check (anchor>0 and anchor<'Infinity'::float8),
    assumptions jsonb not null,
    created_at timestamptz not null default now(),
    foreign key(scoring_settings_id,player_run_id) references public.fact_projection_run(scoring_settings_id,run_id),
    foreign key(method_version,scoring_settings_id) references public.dim_draft_pick_method(method_version,scoring_settings_id),
    unique(scoring_settings_id,pick_run_id)
);
create table if not exists public.fact_draft_pick_valuation (
    pick_run_id uuid not null references public.fact_draft_pick_run,
    draft_year integer not null,
    round_number integer not null check(round_number>0),
    slot integer not null check(slot>=0),
    estimate text not null check (estimate in ('exact','round','early','mid','late')),
    check ((estimate='exact') = (slot>0)),
    slot_distribution jsonb not null check(jsonb_typeof(slot_distribution)='array' and jsonb_array_length(slot_distribution)>0),
    seasons_valued integer not null check(seasons_valued between 1 and 3),
    expected_points double precision not null check(expected_points>'-Infinity'::float8 and expected_points<'Infinity'::float8),
    raw_value double precision not null check(raw_value>=0 and raw_value<'Infinity'::float8),
    trade_value double precision not null check(trade_value>=0 and trade_value<'Infinity'::float8),
    sample_count integer not null check(sample_count>0),
    primary key(pick_run_id,draft_year,round_number,slot,estimate)
);
create table if not exists public.current_draft_pick_publication (
    scoring_settings_id uuid primary key,
    pick_run_id uuid not null,
    foreign key(scoring_settings_id,pick_run_id) references public.fact_draft_pick_run(scoring_settings_id,pick_run_id)
);
do $$ declare r text;
begin
    foreach r in array array['fact_fantasy_rookie_draft','fact_fantasy_rookie_selection','fact_draft_source_coverage',
        'dim_draft_pick_method','fact_draft_pick_run','fact_draft_pick_valuation','current_draft_pick_publication'] loop
        execute format('alter table public.%I enable row level security',r);
        execute format('revoke all on public.%I from public,anon,authenticated,service_role',r);
        execute format('grant select,insert on public.%I to service_role',r);
    end loop;
end $$;
grant update on public.fact_fantasy_rookie_draft,public.fact_fantasy_rookie_selection,
    public.fact_draft_source_coverage,public.current_draft_pick_publication to service_role;

create or replace view public.v_current_draft_pick_valuations with (security_invoker=true) as
select v.*,r.player_run_id,r.scoring_settings_id,r.fantasy_league_id,r.teams,r.rounds,r.format,
       r.anchor,r.method_version,m.method,r.assumptions,r.created_at,
       p.run_id is distinct from r.player_run_id as is_stale
from public.current_draft_pick_publication c join public.fact_draft_pick_run r using(pick_run_id,scoring_settings_id)
join public.fact_draft_pick_valuation v using(pick_run_id)
join public.dim_draft_pick_method m using(method_version,scoring_settings_id)
left join public.current_projection_publication p using(scoring_settings_id);
revoke all on public.v_current_draft_pick_valuations from public,anon,authenticated;
grant select on public.v_current_draft_pick_valuations to service_role;

create or replace function public.publish_draft_pick_values(
    p_key text,p_player_run uuid,p_settings uuid,p_method text,p_teams integer,p_rounds integer,
    p_format jsonb,p_assumptions jsonb,p_values jsonb
) returns uuid language plpgsql set search_path='' as $$
declare result uuid; anchor float8; league uuid; player_season integer; expected integer;
begin
    perform pg_advisory_xact_lock(hashtextextended(p_settings::text,0));
    select r.season_id,s.fantasy_league_id into player_season,league
    from public.current_projection_publication c join public.fact_projection_run r using(run_id,scoring_settings_id)
    join public.fact_league_scoring_settings s using(scoring_settings_id)
    where c.scoring_settings_id=p_settings and c.run_id=p_player_run and s.is_current;
    if not found then raise exception 'Player publication is stale or mismatched'; end if;
    select max(value) into anchor from public.fact_fantasy_asset_valuation where run_id=p_player_run;
    if anchor is null or anchor<=0 then raise exception 'Player normalization anchor unavailable'; end if;
    select pick_run_id into result from public.fact_draft_pick_run where run_key=p_key
        and scoring_settings_id=p_settings and player_run_id=p_player_run;
    if found then
        if exists(select 1 from public.current_draft_pick_publication where scoring_settings_id=p_settings and pick_run_id=result)
        then return result; end if;
        raise exception 'Cannot republish a superseded pick run';
    end if;
    if not exists(select 1 from public.dim_draft_pick_method where method_version=p_method
        and scoring_settings_id=p_settings and training_through=player_season-1)
    then raise exception 'Method scoring or training cutoff mismatch'; end if;
    if not exists(select 1 from public.dim_fantasy_league where fantasy_league_id=league
        and total_teams=p_teams) or p_teams<3 or p_rounds<1
    then raise exception 'Invalid league draft dimensions'; end if;
    expected := (player_season+4-(p_assumptions->>'first_draft_year')::int)*p_rounds*(p_teams+4);
    if expected is null or expected<=0 or jsonb_array_length(p_values)<>expected
    then raise exception 'Incomplete pick coverage'; end if;
    insert into public.fact_draft_pick_run(run_key,player_run_id,scoring_settings_id,fantasy_league_id,method_version,
        teams,rounds,format,anchor,assumptions) values(p_key,p_player_run,p_settings,league,p_method,
        p_teams,p_rounds,p_format,anchor,p_assumptions) returning pick_run_id into result;
    insert into public.fact_draft_pick_valuation
    select result,draft_year,round_number,slot,estimate,slot_distribution,seasons_valued,expected_points,
        raw_value,100*(raw_value/anchor),sample_count
    from jsonb_to_recordset(p_values) as v(draft_year int,round_number int,slot int,estimate text,slot_distribution jsonb,
        seasons_valued int,expected_points float8,raw_value float8,sample_count int);
    if exists(select 1 from public.fact_draft_pick_valuation where pick_run_id=result and
        (draft_year not between (p_assumptions->>'first_draft_year')::int and player_season+3
         or round_number>p_rounds or slot>p_teams or seasons_valued<>least(3,player_season+4-draft_year)))
    then raise exception 'Pick lies outside the supported calendar or slot range'; end if;
    insert into public.current_draft_pick_publication values(p_settings,result)
    on conflict(scoring_settings_id) do update set pick_run_id=excluded.pick_run_id;
    return result;
end $$;
revoke all on function public.publish_draft_pick_values(text,uuid,uuid,text,integer,integer,jsonb,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.publish_draft_pick_values(text,uuid,uuid,text,integer,integer,jsonb,jsonb,jsonb) to service_role;
notify pgrst,'reload schema';

create or replace function public.draft_player_season_outcomes(p_season integer,p_settings uuid)
returns table(player_id uuid,"position" text,games bigint,points numeric)
language plpgsql stable set search_path='' as $$
declare n integer; scored integer;
begin
    select count(*) into n from public.dim_game
    where season_id=p_season and season_type='REG' and home_score is not null and away_score is not null;
    select count(distinct game_id) into scored from public.v_current_player_weekly_scores
    where season_id=p_season and season_type='REG' and scoring_settings_id=p_settings;
    if n <> (case when p_season < 2021 then 256 when p_season=2022 then 271 else 272 end) or scored<>n
    then raise exception 'Incomplete canonical season %',p_season; end if;
    return query
    with scores as materialized (
        select s.player_id,s.game_id,s.calculated_points from public.v_current_player_weekly_scores s
        where s.season_id=p_season and s.season_type='REG' and s.scoring_settings_id=p_settings
    ), stats as (
        select distinct w.player_id,w.game_id from public.fact_player_weekly_stats w
        join public.dim_game g using(game_id)
        where w.season_id=p_season and w.season_type='REG' and g.home_score is not null and g.away_score is not null
    )
    select t.player_id,d.position,count(*),sum(coalesce(s.calculated_points,0))
    from stats t join public.dim_player d on d.player_id=t.player_id
    left join scores s on s.player_id=t.player_id and s.game_id=t.game_id
    where d.position in ('QB','RB','WR','TE','K')
    group by t.player_id,d.position;
end $$;
revoke all on function public.draft_player_season_outcomes(integer,uuid) from public,anon,authenticated;
grant execute on function public.draft_player_season_outcomes(integer,uuid) to service_role;
grant select(platform,external_league_id) on public.dim_fantasy_league to service_role;
notify pgrst,'reload schema';
