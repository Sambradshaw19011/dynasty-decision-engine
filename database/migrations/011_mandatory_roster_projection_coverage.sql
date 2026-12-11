-- Keep the existing expanded publication transaction and put the roster
-- contract in front of it, before the pointer or any fact rows can change.
begin;

alter function public.publish_fantasy_asset_projections(
    text,uuid,integer,integer,jsonb,jsonb,jsonb,text
) rename to publish_fantasy_asset_projections_validated_models;

revoke all on function public.publish_fantasy_asset_projections_validated_models(
    text,uuid,integer,integer,jsonb,jsonb,jsonb,text
) from public, anon, authenticated, service_role;

revoke execute on function public.publish_weekly_projections(
    text,uuid,integer,integer,jsonb,jsonb,jsonb,text
) from service_role;
revoke insert, update on public.current_projection_publication from service_role;

create function public.publish_fantasy_asset_projections(
    p_model_version text, p_scoring_settings_id uuid, p_season integer, p_cutoff_week integer,
    p_assumptions jsonb, p_projections jsonb, p_values jsonb, p_run_key text
) returns uuid language plpgsql security definer set search_path = '' as $$
declare
    rosters jsonb := p_assumptions->'required_rosters';
    evidence jsonb := p_assumptions->'cut_return';
    member record;
    scenario jsonb;
    fallback jsonb;
    primary_league text;
begin
    select l.external_league_id into primary_league
    from public.fact_league_scoring_settings s
    join public.dim_fantasy_league l using (fantasy_league_id)
    where s.scoring_settings_id=p_scoring_settings_id;
    if primary_league is null or jsonb_typeof(rosters) is distinct from 'object'
        or not rosters ? primary_league
        or evidence->>'scoring_settings_id' is distinct from p_scoring_settings_id::text
        or evidence->>'season_id' is distinct from p_season::text
        or evidence->>'cutoff_week' is distinct from p_cutoff_week::text
        or evidence->>'status' is distinct from 'ready'
        or evidence->>'method' is distinct from 'historical_player_cohort_v3' then
        raise exception 'Missing mandatory roster coverage manifest or scoring lineage';
    end if;
    if exists (select 1 from jsonb_each(rosters) r where jsonb_typeof(r.value) <> 'object' or r.value='{}') then
        raise exception 'Empty or invalid mandatory roster coverage manifest';
    end if;
    if exists (
        select 1 from jsonb_each(rosters) r cross join lateral jsonb_each_text(r.value) m
        group by r.key,m.value having count(*)>1
    ) then
        raise exception 'Duplicate mandatory roster asset';
    end if;
    for member in
        select distinct m.key as source_id,m.value as asset_id from jsonb_each(rosters) r
        cross join lateral jsonb_each_text(r.value) m
    loop
        if exists (
            select 1 from jsonb_array_elements(p_values) v
            where v->>'asset_id'=member.asset_id and v->'trade_eligible'='true'
              and jsonb_typeof(v->'value')='number' and jsonb_typeof(v->'trade_value')='number'
        ) and (
            select array_agg((p->>'horizon')::integer order by (p->>'horizon')::integer)
            from jsonb_array_elements(p_projections) p where p->>'asset_id'=member.asset_id
                and jsonb_typeof(p->'projected_points')='number'
                and jsonb_typeof(p->'replacement_points')='number'
        ) = array[0,1,2,3] then
            continue;
        end if;
        fallback := coalesce(evidence->'estimates'->member.asset_id,
                             evidence->'source_estimates'->member.asset_id);
        scenario := fallback->'scenario';
        if coalesce(fallback->>'position','') not in ('QB','RB','WR','TE','K')
            or fallback->>'status' is distinct from 'estimated'
            or scenario->>'method' is distinct from 'historical_player_cohort_v3'
            or jsonb_typeof(scenario->'expected_trade_scale_value') is distinct from 'number'
            or jsonb_typeof(scenario->'projected_points') is distinct from 'array'
            or jsonb_typeof(scenario->'replacement_points') is distinct from 'array' then
            raise exception 'Uncovered mandatory roster asset % (%)',member.source_id,member.asset_id;
        end if;
        if jsonb_array_length(scenario->'projected_points')<>4
            or jsonb_array_length(scenario->'replacement_points')<>4
            or exists (select 1 from jsonb_array_elements(
                (scenario->'projected_points') || (scenario->'replacement_points')
            ) p where jsonb_typeof(p)<>'number') then
            raise exception 'Invalid mandatory roster horizons for % (%)',member.source_id,member.asset_id;
        end if;
        -- Out-of-range JSON numerics fail before the underlying publication.
        perform (scenario->>'expected_trade_scale_value')::double precision;
        perform p::double precision from jsonb_array_elements_text(
            (scenario->'projected_points') || (scenario->'replacement_points')
        ) p;
    end loop;
    return public.publish_fantasy_asset_projections_validated_models(p_model_version,p_scoring_settings_id,
        p_season,p_cutoff_week,p_assumptions,p_projections,p_values,p_run_key);
end;
$$;

revoke all on function public.publish_fantasy_asset_projections(
    text,uuid,integer,integer,jsonb,jsonb,jsonb,text
) from public, anon, authenticated;
grant execute on function public.publish_fantasy_asset_projections(
    text,uuid,integer,integer,jsonb,jsonb,jsonb,text
) to service_role;

notify pgrst, 'reload schema';
commit;
