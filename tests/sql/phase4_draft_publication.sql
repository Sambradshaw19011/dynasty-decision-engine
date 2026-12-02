-- Apply migrations 009 and 010 after the disposable fixture, then run this file.
insert into public.dim_season values(2025);
insert into public.dim_fantasy_league values('00000000-0000-0000-0000-000000000001',3,'sleeper','test');
insert into public.fact_league_scoring_settings
values('00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000001',true);
insert into public.fact_projection_run values
('00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000002',2026,'{"discount":0.85}'),
('00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000002',2026,'{"discount":0.85}');
insert into public.fact_fantasy_asset_valuation values
('00000000-0000-0000-0000-000000000003',100),('00000000-0000-0000-0000-000000000004',110);
insert into public.current_projection_publication
values('00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000003');
insert into public.dim_draft_pick_method(method_version,scoring_settings_id,training_through,method,manifest)
values(repeat('a',64),'00000000-0000-0000-0000-000000000002',2025,'nfl_draft_capital_proxy','{}');

set role service_role;
do $$
declare
    setting uuid := '00000000-0000-0000-0000-000000000002';
    player_run uuid := '00000000-0000-0000-0000-000000000003';
    assumptions jsonb := '{"first_draft_year":2027,"discount":0.85}';
    league_format jsonb := '{"teams":3,"rounds":1}';
    payload jsonb;
    published uuid;
begin
    select jsonb_agg(jsonb_build_object(
        'draft_year',yr,'round_number',1,'slot',slot,'estimate',kind,'seasons_valued',2030-yr,
        'slot_distribution',distribution,'expected_points',200,'raw_value',120,'sample_count',15))
    into payload from generate_series(2027,2029) yr cross join (values
        (1,'exact','[{"slot":1,"probability":1}]'::jsonb),(2,'exact','[{"slot":2,"probability":1}]'),
        (3,'exact','[{"slot":3,"probability":1}]'),(0,'early','[{"slot":1,"probability":1}]'),
        (0,'mid','[{"slot":2,"probability":1}]'),(0,'late','[{"slot":3,"probability":1}]'),
        (0,'round','[{"slot":1,"probability":0.33333333333333},{"slot":2,"probability":0.33333333333333},{"slot":3,"probability":0.33333333333333}]')
    ) picks(slot,kind,distribution);
    published:=public.publish_draft_pick_values(repeat('1',64),player_run,setting,repeat('a',64),3,1,
        league_format,assumptions,payload);
    assert published=public.publish_draft_pick_values(repeat('1',64),player_run,setting,repeat('a',64),3,1,
        league_format,assumptions,payload);
    assert (select count(*) from public.v_current_draft_pick_valuations where trade_value=120 and not is_stale)=21;
    begin
        perform public.publish_draft_pick_values(repeat('2',64),player_run,setting,repeat('a',64),3,1,
            league_format,assumptions,payload-0);
        raise exception 'Expected incomplete publication failure';
    exception when others then
        if sqlerrm not like 'Incomplete pick coverage%' then raise; end if;
    end;
    begin
        perform public.publish_draft_pick_values(repeat('3',64),player_run,setting,repeat('a',64),3,1,
            league_format,assumptions,jsonb_set(payload,'{0,slot_distribution}','[{"slot":9,"probability":1}]'));
        raise exception 'Expected invalid probability failure';
    exception when others then
        if sqlerrm not like 'Invalid uniform probability distribution%' then raise; end if;
    end;
    assert (select count(*) from public.fact_draft_pick_run)=1;
    assert (select pick_run_id from public.current_draft_pick_publication)=published;
end $$;
reset role;

update public.current_projection_publication set run_id='00000000-0000-0000-0000-000000000004';
set role service_role;
do $$ begin
    assert (select bool_and(is_stale) from public.v_current_draft_pick_valuations);
    begin
        perform public.publish_draft_pick_values(repeat('1',64),'00000000-0000-0000-0000-000000000003',
            '00000000-0000-0000-0000-000000000002',repeat('a',64),3,1,'{}','{}','[]');
        raise exception 'Expected stale publication failure';
    exception when others then
        if sqlerrm not like 'Player publication is stale%' then raise; end if;
    end;
end $$;
reset role;
do $$ begin
    assert not has_table_privilege('authenticated','public.v_current_draft_pick_valuations','select');
    assert not has_table_privilege('anon','public.fact_fantasy_rookie_selection','select');
    assert not has_function_privilege('anon','public.publish_draft_pick_values(text,uuid,uuid,text,integer,integer,jsonb,jsonb,jsonb)','execute');
end $$;
