create table public.fact_player_weekly_injuries (
 season_id integer not null references public.dim_season(season_id),
 week integer not null check (week between 1 and 30),
 season_type text not null check (season_type in ('REG','POST')),
 source_player_id text not null,
 player_id uuid references public.dim_player(player_id),
 team_code text not null,
 report_hash text not null,
 report_primary_injury text,
 report_secondary_injury text,
 report_status text,
 practice_status text,
 source_report jsonb not null,
 retrieved_at timestamptz not null default now(),
 primary key(season_id,season_type,week,source_player_id,team_code,report_hash)
);
alter table public.fact_player_weekly_injuries enable row level security;
revoke all on public.fact_player_weekly_injuries from public,anon,authenticated;
grant select,insert,update on public.fact_player_weekly_injuries to service_role;
create index on public.fact_player_weekly_injuries(player_id,season_id,week);
create view public.v_player_season_injury_features with (security_invoker=true) as
select player_id,season_id,count(distinct week) as injury_report_weeks,
count(distinct week) filter(where lower(report_status)='out') as reported_out_weeks,
count(distinct week) filter(where lower(report_status)='questionable') as questionable_weeks,
count(distinct week) filter(where lower(practice_status) like '%did not participate%') as missed_practice_report_weeks
from public.fact_player_weekly_injuries where season_type='REG' and player_id is not null group by player_id,season_id;
revoke all on public.v_player_season_injury_features from public,anon,authenticated;
grant select on public.v_player_season_injury_features to service_role;