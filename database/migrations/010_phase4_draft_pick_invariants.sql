create or replace function public.validate_draft_pick_distribution()
returns trigger language plpgsql set search_path='' as $$
declare n integer; base integer; extras integer; early_end integer; mid_end integer;
        lo integer; hi integer; actual integer; unique_slots integer; invalid integer;
begin
    select teams into strict n from public.fact_draft_pick_run where pick_run_id=new.pick_run_id;
    base := n/3;
    extras := n%3;
    early_end := base+least(1,extras);
    mid_end := 2*base+least(2,extras);
    lo := case new.estimate when 'exact' then new.slot when 'mid' then early_end+1
          when 'late' then mid_end+1 else 1 end;
    hi := case new.estimate when 'exact' then new.slot when 'early' then early_end
          when 'mid' then mid_end else n end;
    if lo<1 or hi>n or lo>hi then raise exception 'Invalid pick slot support'; end if;
    select count(*),count(distinct slot),count(*) filter(where slot is null or slot not between lo and hi
        or probability is null or abs(probability-1.0/(hi-lo+1))>1e-10)
    into actual,unique_slots,invalid
    from jsonb_to_recordset(new.slot_distribution) d(slot integer,probability float8);
    if actual<>hi-lo+1 or unique_slots<>actual or invalid<>0 then
        raise exception 'Invalid uniform probability distribution';
    end if;
    return new;
end $$;

drop trigger if exists draft_pick_distribution_guard on public.fact_draft_pick_valuation;
create trigger draft_pick_distribution_guard before insert on public.fact_draft_pick_valuation
for each row execute function public.validate_draft_pick_distribution();

create or replace function public.validate_draft_pick_run()
returns trigger language plpgsql set search_path='' as $$
declare expected_year integer; player_discount float8;
begin
    select season_id+1,(assumptions->>'discount')::float8 into strict expected_year,player_discount
    from public.fact_projection_run where run_id=new.player_run_id;
    if (new.assumptions->>'first_draft_year')::integer is distinct from expected_year
        or (new.assumptions->>'discount')::float8 is distinct from player_discount
        or (new.format->>'teams')::integer is distinct from new.teams
        or (new.format->>'rounds')::integer is distinct from new.rounds
    then raise exception 'Pick assumptions differ from the linked player publication'; end if;
    return new;
end $$;
drop trigger if exists draft_pick_run_guard on public.fact_draft_pick_run;
create trigger draft_pick_run_guard before insert on public.fact_draft_pick_run
for each row execute function public.validate_draft_pick_run();

revoke all on function public.validate_draft_pick_distribution(),public.validate_draft_pick_run() from public,anon,authenticated;
