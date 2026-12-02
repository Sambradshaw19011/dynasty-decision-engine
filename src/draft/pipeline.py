"""Ingest Sleeper history, train a draft-capital proxy, or publish cached pick values."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os

import pandas as pd
from supabase import create_client

from src.draft.model import evaluate, format_for, observations, price, replacement
from src.draft.sleeper import map_picks, pages, read_history

METHOD = "nfl_draft_capital_proxy"
SOURCE = "sleeper"


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()


def config(client, scoring_id=None):
    query = client.table("fact_league_scoring_settings").select(
        "scoring_settings_id,fantasy_league_id,settings").eq("is_current",True)
    if scoring_id:
        query = query.eq("scoring_settings_id",scoring_id)
    rows = query.execute().data
    if len(rows)!=1:
        raise ValueError("Specify one current scoring configuration")
    settings = rows[0]
    league = client.table("dim_fantasy_league").select(
        "platform,external_league_id,total_teams,roster_positions").eq(
        "fantasy_league_id",settings["fantasy_league_id"]).single().execute().data
    if league["platform"] != SOURCE:
        raise ValueError("This source currently supports Sleeper leagues")
    return settings,league


def ingest(client, settings, league):
    source_league, drafts, picks, audit=read_history(league["external_league_id"])
    rounds=int(source_league["settings"]["draft_rounds"])
    source_format=format_for({"roster_positions":source_league["roster_positions"],
                              "total_teams":source_league["total_rosters"]},source_league["scoring_settings"],rounds)
    if (source_format!=format_for(league,settings["settings"],rounds)
            or source_league["scoring_settings"] != settings["settings"]):
        raise ValueError("Sleeper format differs from the current warehouse scoring configuration")
    league_id=settings["fantasy_league_id"]
    bridges={}
    def fetch(start,end):
        return (client.table("bridge_player_ids").select("source_player_id,player_id")
                .eq("source_system",SOURCE).eq("is_primary",True).eq("review_status","matched")
                .eq("identifier_type","sleeper_player_id").order("mapping_id").range(start,end).execute().data)
    wanted={pick["source_player_id"] for pick in picks}
    for row in pages(fetch):
        key=row["source_player_id"]
        if key in wanted:
            if key in bridges and bridges[key]!=row["player_id"]:
                raise ValueError("Conflicting canonical crosswalk")
            if row["player_id"]:
                bridges[key]=row["player_id"]
    picks=map_picks(picks,bridges)
    audit.update(draft_years=sorted({draft["draft_year"] for draft in drafts}),drafts=len(drafts),
        selections=len(picks),mapped=sum(p["mapping_status"]=="mapped" for p in picks),
        unique_prospects=len(wanted), mapped_unique=len(set(bridges.values())),
        by_draft={d["draft_id"]:{"year":d["draft_year"],"teams":d["teams"],"rounds":d["rounds"],
                                "superflex":"SUPER_FLEX" in (d["lineup"] or []),
                                "selections_by_round":{str(r):sum(p["draft_id"]==d["draft_id"] and p["round_number"]==r
                                                                 for p in picks) for r in range(1,d["rounds"]+1)}}
                  for d in drafts},
        profile=format_for(league,settings["settings"],rounds))
    if drafts:
        client.table("fact_fantasy_rookie_draft").upsert([
            dict(row,fantasy_league_id=league_id,retrieved_at=audit["retrieved_at"]) for row in drafts]).execute()
    if picks:
        client.table("fact_fantasy_rookie_selection").upsert(picks).execute()
    client.table("fact_draft_source_coverage").upsert(
        {"fantasy_league_id":league_id,"source":SOURCE,"audit":audit}).execute()
    print(json.dumps({k:v for k,v in audit.items() if k!="by_draft"},sort_keys=True),flush=True)


def profile(client, settings, league):
    row=client.table("fact_draft_source_coverage").select("audit").eq(
        "fantasy_league_id",settings["fantasy_league_id"]).eq("source",SOURCE).single().execute().data
    audit=row["audit"]
    expected=format_for(league,settings["settings"],audit["profile"]["rounds"])
    if expected != audit["profile"]:
        raise ValueError("Re-ingest after the league format changes")
    return audit,expected


def player_publication(client, settings):
    setting=settings["scoring_settings_id"]
    return client.table("current_projection_publication").select(
        "run_id,fact_projection_run!inner(season_id,cutoff_week,assumptions)").eq(
        "scoring_settings_id",setting).single().execute().data


def train(client, settings, league):
    audit,fmt=profile(client,settings,league)
    publication=player_publication(client,settings)
    through=publication["fact_projection_run"]["season_id"]-1
    setting=settings["scoring_settings_id"]
    annual={}
    for year in range(2005,through+1):
        def fetch(start,end):
            return client.rpc("draft_player_season_outcomes",{"p_season":year,"p_settings":setting}).order(
                "player_id").range(start,end).execute().data
        table=pd.DataFrame(list(pages(fetch,1000)))
        if table.empty or table.player_id.duplicated().any():
            raise ValueError(f"Incomplete or ambiguous annual player data for {year}")
        table["points"]=pd.to_numeric(table.points)
        levels=replacement(table,fmt)
        annual[year]=(table.set_index("player_id"),levels)
        print(f"Validated {year}: {len(table)} canonical annual outcomes",flush=True)

    prospects=[]
    for year in range(2005,through+1):
        prospects.extend(client.table("dim_player").select("player_id,position,draft_pick,draft_year").eq(
            "draft_year",year).gt("draft_pick",0).in_("position",["QB","RB","WR","TE","K"]).order(
            "draft_pick").execute().data)
    prospective=pd.DataFrame(prospects)
    draft_ids=list(audit["by_draft"])
    empirical=[]
    if draft_ids:
        for draft_id in draft_ids:
            draft=audit["by_draft"][draft_id]
            selections=list(pages(lambda start,end:client.table("fact_fantasy_rookie_selection").select(
                "overall_pick,player_id").eq("draft_id",draft_id).order("overall_pick").range(start,end).execute().data))
            empirical.extend(dict(player_id=row["player_id"],draft_year=draft["year"],rank=row["overall_pick"],
                                  position=None) for row in selections)
    if empirical:
        unique=pd.DataFrame(empirical)
        unknown=unique.player_id.isna()
        mapped=(unique[~unknown].groupby(["player_id","draft_year"],as_index=False)
                .agg(rank=("rank","mean"),position=("position","first")))
        unique=pd.concat([mapped,unique[unknown]],ignore_index=True)
        actual,actual_audit=observations(unique,annual,through,fmt,ranks_are_proxy=False)
        # Preserve selection provenance and count missing or censored seasons separately.
        actual_audit["observed_outcomes"]=len(actual)
        actual_audit["distinct_mapped_prospects"]=len(mapped)
    else:
        actual_audit={"observed_outcomes":0,"distinct_mapped_prospects":0}
    data,quality=observations(prospective,annual,through,fmt)
    mode,metrics=evaluate(data,through,fmt)
    if data.empty:
        raise ValueError("No defensible draft-capital proxy observations")
    manifest=dict(method=METHOD,scoring_settings_id=setting,training_through=through,format=fmt,
        source="dim_player NFL draft capital + canonical completed regular-season scoring",
        feature_definition="Order fantasy-relevant players by actual NFL draft capital within year",
        dependencies={name:version(name) for name in ("numpy","pandas","scipy")},
        selected=mode,metrics=metrics,cohorts=dict(quality,prospects=len(prospective),
            observation_rows=len(data),fantasy_drafts=audit["drafts"],fantasy_outcomes=actual_audit,
            zero_game_rows=int(data.games.eq(0).sum()),starter_rows=int(data.starter.sum()),
            elite_rows=int(data.elite.sum()),bust_rows=int(data.bust.sum())),
        observations=data[["player_id","draft_year","age","rank","position","points"]].to_dict("records"))
    method_version=digest(manifest)
    client.table("dim_draft_pick_method").upsert(dict(method_version=method_version,method=METHOD,
        training_through=through,scoring_settings_id=setting,manifest=manifest),
        on_conflict="method_version",ignore_duplicates=True).execute()
    print(json.dumps({"method_version":method_version,"selected":mode,"cohorts":manifest["cohorts"],"metrics":metrics}),flush=True)


def publish(client,settings,league,expected_run=None):
    _,fmt=profile(client,settings,league)
    current=player_publication(client,settings)
    run=current["run_id"]
    if expected_run and run!=expected_run:
        raise ValueError("A different player publication is current")
    meta=current["fact_projection_run"]
    year=meta["season_id"]
    discount=float(meta["assumptions"]["discount"])
    player_slots = format_for({"total_teams":meta["assumptions"]["teams"],"roster_positions":meta["assumptions"]["slots"]},
                              settings["settings"],fmt["rounds"])
    if player_slots!=fmt:
        raise ValueError("Player and pick lineup configurations differ")
    setting=settings["scoring_settings_id"]
    rows=client.table("dim_draft_pick_method").select("method_version,manifest").eq("scoring_settings_id",setting).eq(
        "training_through",year-1).order("created_at",desc=True).execute().data
    row=next((row for row in rows if row["manifest"]["format"]==fmt),None)
    if not row or digest(row["manifest"])!=row["method_version"]:
        raise ValueError("Validated draft pick method missing or checksum mismatch")
    def fetch(start,end):
        return client.table("v_current_fantasy_asset_projections").select(
            "asset_id,position,target_season_id,replacement_points,trade_eligible").eq("run_id",run).gt(
            "horizon",0).order("asset_id").order("target_season_id").range(start,end).execute().data
    levels={}
    for item in pages(fetch,1000):
        if item["trade_eligible"] and item["replacement_points"] is not None:
            target=levels.setdefault(item["target_season_id"],{})
            pos=item["position"]
            value=float(item["replacement_points"])
            if pos in target and target[pos]!=value:
                raise ValueError("Inconsistent Phase 3 positional replacement levels")
            target[pos]=value
    if set(levels)!=set(range(year+1,year+4)):
        raise ValueError("Player forecast calendar is incomplete")
    values=price(row["manifest"],year,levels,discount)
    body=dict(p_player_run=run,p_settings=setting,p_method=row["method_version"],p_teams=fmt["teams"],
        p_rounds=fmt["rounds"],p_format=fmt,p_assumptions={"first_draft_year":year+1,"discount":discount,
            "slot_distribution":"uniform","horizon":"first_three_rookie_years_within_player_calendar"},p_values=values)
    body["p_key"]=digest(body)
    run_id=client.rpc("publish_draft_pick_values",body).execute().data
    actual=client.table("v_current_draft_pick_valuations").select("pick_run_id",count="exact").eq(
        "pick_run_id",run_id).eq("player_run_id",run).eq("is_stale",False).limit(1).execute().count
    if actual!=len(values):
        raise ValueError(f"Published {actual} visible rows; expected {len(values)}")
    print(f"Published {run_id}: {actual} picks linked to {run}",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=["ingest","train","publish"])
    parser.add_argument("--scoring-settings-id")
    parser.add_argument("--expected-player-run")
    args=parser.parse_args()
    client=create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    settings,league=config(client,args.scoring_settings_id)
    if args.operation=="ingest":
        ingest(client,settings,league)
    elif args.operation=="train":
        train(client,settings,league)
    else:
        publish(client,settings,league,args.expected_player_run)


if __name__=="__main__":
    main()
