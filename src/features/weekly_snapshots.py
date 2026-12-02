"""Research snapshots at completed regular-season week boundaries."""
import argparse
import os
from pathlib import Path
import numpy as np
import pandas as pd
from supabase import create_client
from src.features.warehouse_features import pages

KEY = ["player_id", "game_id"]
USAGE = ["attempts", "carries", "targets", "passing_yards", "rushing_yards", "receiving_yards", "receptions", "completions", "passing_tds", "passing_interceptions", "rushing_tds", "receiving_tds", "passing_epa", "rushing_epa", "receiving_epa", "target_share", "air_yards_share", "wopr"]
POSITIONS = ["QB", "RB", "WR", "TE"]

def snapshots(scores, stats, games, players, season, complete, injuries=None):
    games = games.copy()
    if games.game_id.duplicated().any() or scores.duplicated(KEY).any():
        raise ValueError("Duplicate canonical game or score keys")
    games["final"] = games.home_score.notna() & games.away_score.notna()
    coverage = games.groupby("week", sort=True).final.all()
    cutoff = 0
    for week, final in coverage.items():
        if week != cutoff + 1 or not final:
            break
        cutoff = int(week)
    if not cutoff or (complete and cutoff != int(games.week.max())):
        raise ValueError(f"Incomplete schedule {season}")
    valid = games[games.week.le(cutoff)]
    if set(valid.game_id) - set(scores.game_id):
        raise ValueError(f"Missing scored games {season}")
    # The scoring function intentionally omits some zero-point player-games.
    # Follow the canonical annual feature function: eligible weekly stats
    # define the cohort; absent canonical scores are observed zeros.
    stats = stats[stats.game_id.isin(valid.game_id)].copy()
    stats[USAGE] = stats[USAGE].apply(pd.to_numeric, errors="raise")
    u = stats.groupby(KEY)[USAGE].sum(min_count=1).reset_index()
    s = u.merge(valid[["game_id","week"]],on="game_id",validate="many_to_one")
    s = s.merge(players[["player_id","position","birth_date","rookie_season"]],
                on="player_id",validate="many_to_one")
    for col in ("draft_round", "draft_pick"):
        s[col] = s.player_id.map(players.set_index("player_id")[col]) if col in players else np.nan
    s = s[s.position.isin(POSITIONS)].copy()
    observed = scores[scores.game_id.isin(valid.game_id)]
    if observed.duplicated(KEY).any():
        raise ValueError("Duplicate canonical scoring rows")
    if set(map(tuple, observed[KEY].to_numpy())) - set(map(tuple, u[KEY].to_numpy())):
        raise ValueError(f"Canonical scores missing supporting weekly stats in {season}")
    s = s.merge(observed[KEY+["calculated_points"]],on=KEY,how="left",validate="one_to_one")
    s["calculated_points"] = pd.to_numeric(s.calculated_points, errors="raise").fillna(0)
    if not np.isfinite(s.calculated_points).all():
        raise ValueError("Nonfinite score")
    s = s.sort_values(["week","game_id"])
    frames=[]
    for week in range(1,cutoff+1):
        past=s[s.week.le(week)]
        g=past.groupby("player_id")
        f=g.calculated_points.agg(points_to_date="sum",ppg="mean",observed_games="size",ppg_std="std")
        for n in (3,5,8):
            f[f"last{n}_ppg"]=g.calculated_points.apply(lambda x:x.tail(n).mean())
        for c in USAGE:
            f[c+"_per_game"]=g[c].mean()
            f[c+"_recent3"]=g[c].apply(lambda x:x.tail(3).mean())
        for numerator, denominator, name in [("passing_yards","attempts","yards_per_attempt"),("rushing_yards","carries","yards_per_carry"),("receiving_yards","targets","yards_per_target"),("receptions","targets","catch_rate")]:
            f[name]=g[numerator].sum(min_count=1)/g[denominator].sum(min_count=1).replace(0,np.nan)
        f["weeks_since_score"]=week-g.week.max()
        f=f.join(g[["position","birth_date","rookie_season","draft_round","draft_pick"]].first())
        f["age"]=(pd.Timestamp(season,9,1)-pd.to_datetime(f.pop("birth_date"),errors="coerce")).dt.days/365.25
        f["experience"]=season-pd.to_numeric(f.pop("rookie_season"),errors="coerce")
        f.loc[f.experience.lt(0),"experience"]=np.nan
        if injuries is not None:
            reports=injuries[injuries.week.le(week)].copy()
            counts=reports.groupby("player_id").week.nunique()
            out=reports[reports.report_status.fillna("").str.lower().eq("out")].groupby("player_id").week.nunique()
            f["injury_report_weeks"]=counts.reindex(f.index).fillna(0) if not reports.empty else np.nan
            f["reported_out_weeks"]=out.reindex(f.index).fillna(0) if not reports.empty else np.nan
        f["season_id"]=season
        f["cutoff_week"]=week
        # Calendar weeks are an approximation for player opportunities, not team games.
        f["remaining_weeks"]=int(games.week.max())-week
        if complete:
            future=s[s.week.gt(week)].groupby("player_id").calculated_points.sum()
            f["remaining_points"]=future.reindex(f.index).fillna(0)
        frames.append(f.reset_index())
    return pd.concat(frames,ignore_index=True),cutoff

def run(client,start,last_complete,current,output):
    settings=client.table("fact_league_scoring_settings").select("scoring_settings_id").eq("is_current",True).execute().data
    if len(settings)!=1:
        raise ValueError("Expected exactly one current scoring configuration")
    setting=settings[0]["scoring_settings_id"]
    players=[]
    for offset in range(0,1000000,1000):
        batch=client.table("dim_player").select("player_id,position,birth_date,rookie_season,draft_round,draft_pick").order("player_id").range(offset,offset+999).execute().data
        players.extend(batch)
        if len(batch)<1000:break
    players=pd.DataFrame(players)
    frames=[]
    for year in range(start,current+1):
        games=pages(client,"dim_game",["game_id","week","home_score","away_score"],year,["game_id"])
        scores=pages(client,"v_current_player_weekly_scores",["calculated_player_score_id","scoring_settings_id","player_id","game_id","week","calculated_points"],year,["calculated_player_score_id"])
        scores=scores[scores.scoring_settings_id.eq(setting)]
        if scores.empty:
            raise ValueError(f"No canonical scores for {year}")
        stats=pages(client,"fact_player_weekly_stats",["weekly_stat_id","player_id","game_id"]+USAGE,year,["weekly_stat_id"])
        injuries=pages(client,"fact_player_weekly_injuries",["player_id","week","report_status","report_hash","source_player_id"],year,["week","source_player_id","report_hash"])
        frame,cutoff=snapshots(scores,stats,games,players,year,year<=last_complete,injuries)
        frame["scoring_settings_id"]=setting
        frames.append(frame)
        print(f"{year}: cutoff {cutoff}; {len(frame)} snapshots",flush=True)
    data=pd.concat(frames,ignore_index=True)
    output.mkdir(parents=True,exist_ok=True)
    data.to_parquet(output/"weekly_snapshots.parquet",index=False)
    return data

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=int,default=2005)
    p.add_argument("--last-complete",type=int,required=True)
    p.add_argument("--current",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.current!=a.last_complete+1 or a.start>=a.last_complete:p.error("Invalid chronological range")
    run(create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"]),a.start,a.last_complete,a.current,a.output)
