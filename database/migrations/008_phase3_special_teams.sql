create table if not exists public.fact_fantasy_asset_valuation (
    run_id uuid not null references public.fact_projection_run(run_id),
    asset_id uuid not null,
    player_id uuid references public.dim_player(player_id),
    team_id uuid references public.dim_team(team_id),
    position text not null check (position in ('QB','RB','WR','TE','K','D/ST')),
    trade_eligible boolean not null,
    value double precision not null check (value >= 0 and value < 'Infinity'::float8),
    trade_value double precision not null check (trade_value between 0 and 100),
    overall_rank integer check (overall_rank > 0),
    position_rank integer not null check (position_rank > 0),
    check ((position = 'D/ST' and player_id is null and team_id is not null and team_id = asset_id)
        or (position <> 'D/ST' and team_id is null and player_id is not null and player_id = asset_id)),
    check ((trade_eligible and overall_rank is not null)
        or (not trade_eligible and overall_rank is null and value = 0 and trade_value = 0)),
    primary key (run_id, asset_id),
    unique (run_id, overall_rank),
    unique (run_id, position, position_rank)
);
create index if not exists fantasy_asset_valuation_player on public.fact_fantasy_asset_valuation(player_id);
create index if not exists fantasy_asset_valuation_team on public.fact_fantasy_asset_valuation(team_id);

create table if not exists public.fact_fantasy_asset_projection (
    run_id uuid not null,
    asset_id uuid not null,
    horizon integer not null check (horizon between 0 and 3),
    model_version text not null references public.dim_projection_model_version(model_version),
    player_group text not null check (player_group in ('current_stats','returning','limited_history')),
    projected_points double precision not null check (projected_points >= 0 and projected_points < 'Infinity'::float8),
    replacement_points double precision check (replacement_points >= 0 and replacement_points < 'Infinity'::float8),
    discounted_value double precision not null check (discounted_value >= 0 and discounted_value < 'Infinity'::float8),
    primary key (run_id,asset_id,horizon),
    foreign key (run_id,asset_id) references public.fact_fantasy_asset_valuation(run_id,asset_id)
);
create index if not exists fantasy_asset_projection_model on public.fact_fantasy_asset_projection(model_version);

alter table public.fact_fantasy_asset_valuation enable row level security;
alter table public.fact_fantasy_asset_projection enable row level security;
revoke all on public.fact_fantasy_asset_valuation, public.fact_fantasy_asset_projection from public, anon, authenticated, service_role;
grant select, insert on public.fact_fantasy_asset_valuation, public.fact_fantasy_asset_projection to service_role;

create or replace view public.v_current_fantasy_asset_valuations with (security_invoker=true) as
select v.*, r.scoring_settings_id, r.season_id, r.cutoff_week, r.published_at, r.assumptions
from public.current_projection_publication c join public.fact_projection_run r using(run_id,scoring_settings_id)
join public.fact_fantasy_asset_valuation v using(run_id);

create or replace view public.v_current_fantasy_asset_projections with (security_invoker=true) as
select p.*, v.player_id, v.team_id, v.position, v.trade_eligible, v.scoring_settings_id,
       v.season_id, v.season_id + p.horizon as target_season_id, v.cutoff_week, v.published_at
from public.v_current_fantasy_asset_valuations v join public.fact_fantasy_asset_projection p using(run_id,asset_id);

revoke all on public.v_current_fantasy_asset_valuations, public.v_current_fantasy_asset_projections from public, anon, authenticated;
grant select on public.v_current_fantasy_asset_valuations, public.v_current_fantasy_asset_projections to service_role;

create or replace function public.publish_fantasy_asset_projections(
    p_model_version text, p_scoring_settings_id uuid, p_season integer, p_cutoff_week integer,
    p_assumptions jsonb, p_projections jsonb, p_values jsonb, p_run_key text
) returns uuid language plpgsql set search_path = '' as $$
declare
    published uuid;
    legacy_projections jsonb;
    legacy_values jsonb;
begin
    if jsonb_array_length(p_values) = 0 or jsonb_array_length(p_projections) <> 4 * jsonb_array_length(p_values) then
        raise exception 'Expected four horizons for each asset';
    end if;
    select jsonb_agg(jsonb_build_object('player_id',p->>'asset_id','position',p->>'position',
        'horizon',p->'horizon','player_group',p->>'player_group','projected_points',p->'projected_points',
        'replacement_points',coalesce((p->>'replacement_points')::float8,0)))
    into legacy_projections from jsonb_array_elements(p_projections) p where p->>'position' in ('QB','RB','WR','TE');

    select jsonb_agg(to_jsonb(x)) into legacy_values from (
        select (v->>'asset_id')::uuid player_id, v->>'position' position, (v->>'value')::float8 value,
               (v->>'trade_value')::float8 trade_value,
               row_number() over (order by (v->>'value')::float8 desc,(v->>'asset_id')::uuid) overall_rank,
               (v->>'position_rank')::integer position_rank
        from jsonb_array_elements(p_values) v where v->>'position' in ('QB','RB','WR','TE')
    ) x;
    published := public.publish_weekly_projections(p_model_version,p_scoring_settings_id,p_season,p_cutoff_week,
        p_assumptions,legacy_projections,legacy_values,p_run_key);
    if exists (select 1 from public.fact_fantasy_asset_valuation where run_id=published) then
        return published;
    end if;

    insert into public.fact_fantasy_asset_valuation
    select published, asset_id, case when position <> 'D/ST' then asset_id end,
           case when position = 'D/ST' then asset_id end, position, trade_eligible, value, trade_value, overall_rank, position_rank
    from jsonb_to_recordset(p_values) as v(asset_id uuid, position text, trade_eligible boolean, value float8,
                                         trade_value float8, overall_rank integer, position_rank integer);

    insert into public.fact_fantasy_asset_projection
    select published, asset_id, horizon, model_version, player_group, projected_points, replacement_points, discounted_value
    from jsonb_to_recordset(p_projections) as p(asset_id uuid,horizon integer,model_version text,player_group text,
                                                projected_points float8,replacement_points float8,discounted_value float8);
    if (select count(distinct position) from public.fact_fantasy_asset_valuation where run_id=published) <> 6
       or (select count(*) from public.fact_fantasy_asset_valuation where run_id=published and position='D/ST') <> 32 then
        raise exception 'Incomplete six-position population';
    end if;
    if exists (
        with schedule_codes as (
            select home_team_code code from public.dim_game where season_id=p_season and season_type='REG'
            union
            select away_team_code from public.dim_game where season_id=p_season and season_type='REG'
        ), scheduled as (
            select team_id from schedule_codes s join public.dim_team t on t.nflverse_team_code =
            case s.code when 'LA' then 'LAR' when 'STL' then 'LAR' when 'OAK' then 'LV'
                when 'SD' then 'LAC' when 'WSH' then 'WAS' else s.code end
        )
        select 1 from (
            (select team_id from scheduled except
             select team_id from public.fact_fantasy_asset_valuation where run_id=published and position='D/ST')
            union all
            (select team_id from public.fact_fantasy_asset_valuation where run_id=published and position='D/ST'
             except select team_id from scheduled)
        ) mismatches
    ) then
        raise exception 'Team-defense population differs from the canonical schedule';
    end if;
    if exists (
        select 1 from public.fact_fantasy_asset_valuation v
        join public.fact_league_scoring_settings s on s.scoring_settings_id=p_scoring_settings_id
        join public.dim_fantasy_league l using(fantasy_league_id)
        where v.run_id=published and
        ((v.position='K' and v.trade_eligible <> (l.roster_positions ? 'K')) or
         (v.position='D/ST' and v.trade_eligible <> (l.roster_positions ?| array['DEF','DST','D/ST'])))
    ) then
        raise exception 'Special-teams trade eligibility differs from the league lineup';
    end if;
    if exists (
        select 1 from public.fact_fantasy_asset_projection p
        join public.fact_fantasy_asset_valuation v using(run_id,asset_id)
        join public.dim_projection_model_version m on m.model_version=p.model_version
        where p.run_id=published and (m.scoring_settings_id <> p_scoring_settings_id or m.training_through <> p_season-1
             or not (coalesce(m.manifest->'positions','["QB","RB","WR","TE"]'::jsonb) ? v.position)
             or (v.position in ('QB','RB','WR','TE') and p.model_version <> p_model_version)
             or (not v.trade_eligible and (p.replacement_points is not null or p.discounted_value <> 0)))
    ) then
        raise exception 'Forecast model lineage does not match asset and scoring configuration';
    end if;
    if exists (
        select 1 from (
            select *, row_number() over (partition by trade_eligible order by value desc,asset_id) expected_overall,
                row_number() over (partition by position order by value desc,asset_id) expected_position,
                max(value) over () max_value
            from public.fact_fantasy_asset_valuation where run_id=published
        ) ranked where (trade_eligible and overall_rank <> expected_overall)
            or position_rank <> expected_position
            or abs(trade_value - case when max_value>0 then 100*(value/max_value) else 0 end)>1e-8
    ) then
        raise exception 'Invalid unified ranks or trade-value normalization';
    end if;
    return published;
end;
$$;

revoke all on function public.publish_fantasy_asset_projections(text,uuid,integer,integer,jsonb,jsonb,jsonb,text) from public, anon, authenticated;
grant execute on function public.publish_fantasy_asset_projections(text,uuid,integer,integer,jsonb,jsonb,jsonb,text) to service_role;
