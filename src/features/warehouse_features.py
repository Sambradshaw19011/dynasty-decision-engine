"""Season-bounded warehouse feature extraction; raw data stays in storage."""
import argparse
import io
import json
import os
import time
from pathlib import Path
import numpy as np
import pandas as pd
from supabase import create_client
from src.features.enrich_usage import load_snapshot,fetch_dim_players,historical_roster,cleaned_name,normalize_team
from src.features.export_training import fetch_season
from src.features.context_features import competition, injuries

VOLUME="""sacks_suffered sack_yards_lost sack_fumbles sack_fumbles_lost passing_air_yards passing_yards_after_catch passing_first_downs passing_2pt_conversions passing_10 passing_16 passing_20 passing_40 rushing_fumbles rushing_fumbles_lost rushing_first_downs rushing_2pt_conversions rushing_10 rushing_12 rushing_20 rushing_40 receiving_fumbles receiving_fumbles_lost receiving_first_downs receiving_2pt_conversions receiving_10 receiving_16 receiving_20 receiving_40 fumbles_lost fumbles fumble_recovery_own fumble_recovery_yards_own fumble_recovery_opp fumble_recovery_yards_opp fumble_recovery_tds misc_yards penalties penalty_yards special_teams_tds punt_returns punt_return_yards kickoff_returns kickoff_return_yards""".split()
RATES="passing_cpoe pacr racr".split()
TREND="attempts passing_yards carries rushing_yards targets receptions receiving_yards target_share air_yards_share wopr".split()

def pages(client,table,columns,year,order,regular=True,*,player_ids=None):
    rows=[]
    offset = 0
    while offset < 1_000_000:
        q=client.table(table).select(",".join(columns)).eq("season_id",year)
        if regular:q=q.eq("season_type","REG")
        if player_ids is not None:
            q = q.in_("player_id", player_ids)
        for key in order:q=q.order(key)
        for attempt in range(4):
            try:
                batch=q.range(offset,offset+999).execute().data
                break
            except Exception as exc:
                if "57014" not in str(exc) or attempt==3:
                    raise
                seconds=2**(attempt+1)
                print(f"Timeout retrieving {table} season {year}, offset {offset}; retry {attempt+1}/3 after {seconds}s",flush=True)
                time.sleep(seconds)
        rows.extend(batch)
        if not batch:
            return pd.DataFrame(rows, columns=columns)
        offset += len(batch)
    raise ValueError("Pagination limit exceeded")

def weekly_features(w):
    w=w.copy()
    for c in VOLUME+RATES+TREND:w[c]=pd.to_numeric(w[c],errors="raise")
    g=w.groupby(["player_id","week"],as_index=False)
    a=g[VOLUME+TREND].sum(min_count=1)
    rates=g[RATES].mean()
    a=a.merge(rates,on=["player_id","week"],validate="one_to_one")
    by=a.groupby("player_id")
    result=by[VOLUME].sum(min_count=1).add_prefix("extra_sum_")
    result=result.join(by[RATES].mean().add_prefix("extra_mean_"))
    for c in TREND:
        result["trend_std_"+c]=by[c].std()
        result["trend_last4_"+c]=by[c].apply(lambda x:x.tail(4).mean())
        result["trend_change_"+c]=by[c].apply(lambda x:x.tail(4).mean()-x.head(4).mean() if len(x)>=8 else np.nan)
    result["context_teams"]=w.groupby("player_id").team_code.nunique()
    return result

def game_context(w,games):
    games=games.dropna(subset=["home_score","away_score"]).copy()
    home=games[["game_id","home_team_code","away_team_code","home_score","away_score"]].copy()
    home.columns=["game_id","team_code","opponent","points_for","points_against"]
    away=games[["game_id","away_team_code","home_team_code","away_score","home_score"]].copy()
    away.columns=home.columns
    home["home"]=1;away["home"]=0
    t=pd.concat([home,away],ignore_index=True)
    t[["points_for","points_against"]]=t[["points_for","points_against"]].apply(pd.to_numeric)
    strength=t.groupby("team_code").points_against.mean()
    t["opponent_points_allowed"]=t.opponent.map(strength)
    x=w[["player_id","game_id","team_code"]].drop_duplicates().merge(t,on=["game_id","team_code"],validate="many_to_one")
    return x.groupby("player_id")[["points_for","points_against","home","opponent_points_allowed"]].mean().add_prefix("context_")

def pbp_features(raw,mapping,valid):
    records=[]
    for game,body in raw[["game_id","raw_play_data"]].itertuples(index=False,name=None):
        if game not in valid:continue
        p=json.loads(body) if isinstance(body,str) else body
        if not isinstance(p,dict) or p.get("play_type") not in ("run","pass"):continue
        for role in ("passer","rusher","receiver"):
            player=mapping.get(p.get(role+"_player_id"))
            if player is None:continue
            records.append((player,role,p.get("down"),p.get("ydstogo"),p.get("yardline_100"),p.get("epa"),p.get("success"),p.get("yards_gained")))
    x=pd.DataFrame(records,columns=["player_id","role","down","distance","yardline","epa","success","yards"])
    if x.empty:raise ValueError("No mapped PBP opportunities")
    for c in ["down","distance","yardline","epa","success","yards"]:x[c]=pd.to_numeric(x[c],errors="coerce")
    x["third_fourth"]=x.down.isin([3,4]).astype(float).where(x.down.notna())
    x["explosive"]=x.yards.ge(20).astype(float).where(x.yards.notna())
    frames=[]
    for role in ("passer","rusher","receiver"):
        g=x[x.role.eq(role)].groupby("player_id")
        frames.append(g[["distance","yardline","epa","success","yards","third_fourth","explosive"]].mean().add_prefix("pbp_"+role+"_"))
    return pd.concat(frames,axis=1)

def run(data,start=None,end=None,output=None):
    client=create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    bucket=client.storage.from_("nflverse-data")
    mapping=fetch_dim_players(client)
    path=data/"player_season_features.csv"
    if path.is_file():
        base=pd.read_csv(path)
    else:
        if start is None or end is None:
            raise ValueError("Explicit start/end required without a baseline feature export")
        base=pd.concat([fetch_season(client,y) for y in range(start,end+1)],ignore_index=True)
    if start is not None:base=base.loc[base.season_id.ge(start)]
    if end is not None:base=base.loc[base.season_id.le(end)]
    if base.empty or base.duplicated(["player_id","season_id","scoring_settings_id"]).any():
        raise ValueError("Invalid requested player-season cohort")
    frames=[]
    for year,cohort in base.groupby("season_id"):
        year=int(year)
        w=pages(client,"fact_player_weekly_stats",["weekly_stat_id","player_id","game_id","week","team_code"]+VOLUME+RATES+TREND,year,["week","weekly_stat_id"])
        games=pages(client,"dim_game",["game_id","home_team_code","away_team_code","home_score","away_score"],year,["game_id"])
        valid=set(games.dropna(subset=["home_score","away_score"]).game_id)
        w=w[w.game_id.isin(valid)]
        if w.empty:raise ValueError(f"No weekly stats {year}")
        raw=pd.read_parquet(io.BytesIO(bucket.download(f"play_by_play/{year}.parquet")),columns=["game_id","raw_play_data"])
        pieces=[weekly_features(w),game_context(w,games),pbp_features(raw,mapping,valid),competition(w)]
        if year>=2009:
            reports=pages(client,"fact_player_weekly_injuries",["player_id","week","source_player_id","team_code","report_hash","report_status","practice_status","report_primary_injury"],year,["week","source_player_id","team_code","report_hash"])
            if not reports.empty:pieces.append(injuries(reports))
        roster=load_snapshot(bucket,"weekly_rosters",year)
        snaps=load_snapshot(bucket,"snap_counts",year)
        if roster is not None and snaps is not None:
            cross,_=historical_roster(roster,mapping,year)
            s=snaps[snaps.game_id.isin(valid)].copy()
            s["_name"]=cleaned_name(s.player);s["_team"]=normalize_team(s.team)
            s=s.merge(cross,on=["_name","_team"],validate="many_to_one")
            s["player_id"]=s.gsis_id.map(mapping)
            s["offense_pct"]=pd.to_numeric(s.offense_pct,errors="coerce")
            pieces.append(s.groupby("player_id").offense_pct.agg(["mean","std","max"]).add_prefix("snap_share_"))
        for p in pieces:cohort=cohort.merge(p.reset_index(),on="player_id",how="left",validate="one_to_one")
        frames.append(cohort)
        print(f"Warehouse {year}: {len(cohort)} players; {len(w)} weekly rows; {len(raw)} PBP rows",flush=True)
    result=pd.concat(frames,ignore_index=True)
    extra=sorted(set(result.columns)-set(base.columns))
    destination=output or data/"warehouse"
    destination.mkdir(parents=True,exist_ok=True)
    # Do not overwrite validated Phase 2 features or chronological training labels.
    result.to_parquet(destination/"warehouse_features.parquet",index=False)
    result.groupby("season_id")[extra].count().to_csv(destination/"warehouse_feature_coverage.csv")
    groups={
        "weekly_extra":[c for c in extra if c.startswith("extra_")],
        "weekly_trends":[c for c in extra if c.startswith("trend_")],
        "team_context":[c for c in extra if c.startswith("context_")],
        "play_by_play":[c for c in extra if c.startswith("pbp_")],
        "snap_share":[c for c in extra if c.startswith("snap_share_")],
        "injury_extra":[c for c in extra if c.startswith("injury_extra_")],
    }
    if sorted(sum(groups.values(),[]))!=extra:
        raise ValueError("Unassigned warehouse feature group")
    (destination/"feature_groups.json").write_text(json.dumps(groups,indent=2))
    non_null=result[extra].notna().sum()
    if not non_null.any():raise ValueError("All expanded features missing")
    print(f"Warehouse extra features: {len(extra)}, non-null cells: {int(non_null.sum())}",flush=True)
    return result,groups

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=Path("data/processed/phase2"))
    parser.add_argument("--start",type=int)
    parser.add_argument("--end",type=int)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if (args.start is None)!=(args.end is None) or (args.start is not None and args.start>args.end):
        parser.error("Specify both --start and --end in ascending order")
    run(args.data,args.start,args.end,args.output)
