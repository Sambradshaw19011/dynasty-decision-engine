create table if not exists public.dim_projection_model_version (
    model_version text primary key check (model_version ~ '^[0-9a-f]{64}$'),
    scoring_settings_id uuid not null references public.fact_league_scoring_settings(scoring_settings_id),
    training_through integer not null references public.dim_season(season_id),
    artifact_path text not null unique,
    manifest jsonb not null,
    created_at timestamptz not null default now(),
    unique (model_version, scoring_settings_id),
    check ((manifest->>'sha256' = model_version and manifest->>'model_version' = model_version
            and (manifest->>'training_through')::integer = training_through
            and (manifest->>'scoring_settings_id')::uuid = scoring_settings_id) is true)
);

create index if not exists projection_model_lookup
on public.dim_projection_model_version (scoring_settings_id, training_through, created_at desc);

create table if not exists public.fact_projection_run (
    run_id uuid primary key default gen_random_uuid(),
    run_key text not null unique check (run_key ~ '^[0-9a-f]{64}$'),
    model_version text not null,
    scoring_settings_id uuid not null,
    season_id integer not null references public.dim_season(season_id),
    cutoff_week integer not null check (cutoff_week between 1 and 18),
    assumptions jsonb not null,
    published_at timestamptz not null default now(),
    foreign key (model_version, scoring_settings_id)
        references public.dim_projection_model_version (model_version, scoring_settings_id),
    unique (scoring_settings_id, run_id)
);
create index if not exists projection_run_model on public.fact_projection_run (model_version, scoring_settings_id);

create table if not exists public.fact_player_dynasty_valuation (
    run_id uuid not null references public.fact_projection_run(run_id),
    player_id uuid not null references public.dim_player(player_id),
    position text not null check (position in ('QB','RB','WR','TE')),
    value double precision not null check (value >= 0 and value < 'Infinity'::double precision),
    trade_value double precision not null check (trade_value between 0 and 100),
    overall_rank integer not null check (overall_rank > 0),
    position_rank integer not null check (position_rank > 0),
    primary key (run_id, player_id),
    unique (run_id, player_id, position),
    unique (run_id, overall_rank),
    unique (run_id, position, position_rank)
);

create index if not exists dynasty_valuation_player on public.fact_player_dynasty_valuation (player_id);

create table if not exists public.fact_player_projection (
    run_id uuid not null,
    player_id uuid not null,
    position text not null,
    horizon integer not null check (horizon between 0 and 3),
    player_group text not null check (player_group in ('current_stats','returning','limited_history')),
    projected_points double precision not null check (projected_points >= 0 and projected_points < 'Infinity'::double precision),
    replacement_points double precision not null check (replacement_points >= 0 and replacement_points < 'Infinity'::double precision),
    primary key (run_id, player_id, horizon),
    foreign key (run_id, player_id, position) references public.fact_player_dynasty_valuation (run_id, player_id, position)
);

create table if not exists public.current_projection_publication (
    scoring_settings_id uuid primary key,
    run_id uuid not null,
    foreign key (scoring_settings_id, run_id) references public.fact_projection_run(scoring_settings_id, run_id)
);

alter table public.dim_projection_model_version enable row level security;
alter table public.fact_projection_run enable row level security;
alter table public.fact_player_projection enable row level security;
alter table public.fact_player_dynasty_valuation enable row level security;
alter table public.current_projection_publication enable row level security;

revoke all on public.dim_projection_model_version, public.fact_projection_run, public.fact_player_projection,
    public.fact_player_dynasty_valuation, public.current_projection_publication from public, anon, authenticated, service_role;
grant select, insert on public.dim_projection_model_version, public.fact_projection_run,
    public.fact_player_projection, public.fact_player_dynasty_valuation to service_role;
grant select, insert, update on public.current_projection_publication to service_role;

create or replace view public.v_current_player_projections with (security_invoker = true) as
select p.*, r.scoring_settings_id, r.model_version, r.season_id, r.cutoff_week,
       r.season_id + p.horizon as target_season_id, r.published_at
from public.current_projection_publication c
join public.fact_projection_run r using (run_id, scoring_settings_id)
join public.fact_player_projection p using (run_id);

create or replace view public.v_current_player_dynasty_valuations with (security_invoker = true) as
select v.*, r.scoring_settings_id, r.model_version, r.season_id, r.cutoff_week,
       r.assumptions, r.published_at
from public.current_projection_publication c
join public.fact_projection_run r using (run_id, scoring_settings_id)
join public.fact_player_dynasty_valuation v using (run_id);

revoke all on public.v_current_player_projections, public.v_current_player_dynasty_valuations
from public, anon, authenticated, service_role;
grant select on public.v_current_player_projections, public.v_current_player_dynasty_valuations to service_role;

create or replace function public.publish_weekly_projections(
    p_model_version text, p_scoring_settings_id uuid, p_season integer, p_cutoff_week integer,
    p_assumptions jsonb, p_projections jsonb, p_values jsonb, p_run_key text
) returns uuid
language plpgsql
set search_path = ''
as $$
declare
    published_id uuid;
begin
    perform pg_advisory_xact_lock(hashtextextended(p_scoring_settings_id::text, 0));
    select run_id into published_id from public.fact_projection_run
    where run_key = p_run_key and scoring_settings_id = p_scoring_settings_id;
    if found then
        return published_id;
    end if;
    if not exists (
        select 1 from public.dim_projection_model_version m
        join public.fact_league_scoring_settings s using (scoring_settings_id)
        where m.model_version = p_model_version and m.scoring_settings_id = p_scoring_settings_id
          and m.training_through = p_season - 1 and s.is_current
    ) then
        raise exception 'Model is invalid for the scoring configuration and season';
    end if;
    if exists (
        select 1 from public.current_projection_publication c
        join public.fact_projection_run r using (run_id, scoring_settings_id)
        where c.scoring_settings_id = p_scoring_settings_id
          and (r.season_id, r.cutoff_week) > (p_season, p_cutoff_week)
    ) then
        raise exception 'Publication would regress the current cutoff';
    end if;
    if jsonb_array_length(p_values) = 0
       or jsonb_array_length(p_projections) <> 4 * jsonb_array_length(p_values) then
        raise exception 'Expected a complete four-horizon player population';
    end if;

    insert into public.fact_projection_run
        (run_key, model_version, scoring_settings_id, season_id, cutoff_week, assumptions)
    values (p_run_key, p_model_version, p_scoring_settings_id, p_season, p_cutoff_week, p_assumptions)
    returning run_id into published_id;

    insert into public.fact_player_dynasty_valuation
        (run_id, player_id, position, value, trade_value, overall_rank, position_rank)
    select published_id, player_id, position, value, trade_value, overall_rank, position_rank
    from jsonb_to_recordset(p_values) as v(player_id uuid, position text, value double precision,
        trade_value double precision, overall_rank integer, position_rank integer);

    insert into public.fact_player_projection
        (run_id, player_id, position, horizon, player_group, projected_points, replacement_points)
    select published_id, player_id, position, horizon, player_group, projected_points, replacement_points
    from jsonb_to_recordset(p_projections) as p(player_id uuid, position text, horizon integer,
        player_group text, projected_points double precision, replacement_points double precision);

    -- The row count, horizon bounds, primary key, and valuation FK together
    -- guarantee four horizons for every valuation player.
    if (select count(distinct position) from public.fact_player_dynasty_valuation
        where run_id = published_id) <> 4 or exists (
        select 1 from (
            select overall_rank, position_rank,
                   row_number() over (order by value desc, player_id) expected_overall,
                   row_number() over (partition by position order by value desc, player_id) expected_position
            from public.fact_player_dynasty_valuation where run_id = published_id
        ) ranks where overall_rank <> expected_overall or position_rank <> expected_position
    ) then
        raise exception 'Invalid population or valuation rankings';
    end if;

    insert into public.current_projection_publication (scoring_settings_id, run_id)
    values (p_scoring_settings_id, published_id)
    on conflict (scoring_settings_id) do update set run_id = excluded.run_id;
    return published_id;
end;
$$;

revoke all on function public.publish_weekly_projections(text, uuid, integer, integer, jsonb, jsonb, jsonb, text)
from public, anon, authenticated, service_role;
grant execute on function public.publish_weekly_projections(text, uuid, integer, integer, jsonb, jsonb, jsonb, text)
to service_role;
