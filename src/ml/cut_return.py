"""Project players outside the standard publication from comparable NFL outcomes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
from time import sleep

import numpy as np
import pandas as pd
from postgrest.exceptions import APIError
from supabase import create_client

from src.application.coverage import draft_band
from src.application.data import CUT_RETURN_METHOD as METHOD
from src.draft.sleeper import pages
from src.features.weekly_snapshots import POSITIONS, download_roster

MIN_SAMPLE = 12
MAX_SAMPLE = 24
PLAYER_POSITIONS = (*POSITIONS, "K")


def cut_events(roster, cutoff=None):
    rows = roster.loc[roster.game_type.eq("REG") & roster.position.isin(PLAYER_POSITIONS)
                      & roster.gsis_id.notna(), ["gsis_id", "week", "status", "position"]].copy()
    if cutoff is not None:
        rows = rows[rows.week.le(cutoff)]
    rows["cut"] = rows.status.eq("CUT")
    # A confirmed assignment supersedes a same-week cut reported by the old team.
    rows = rows.sort_values(["gsis_id", "week", "cut", "position"],
                            ascending=[True, True, False, True])
    if cutoff is not None:
        rows = rows.drop_duplicates("gsis_id",keep="last")
    else:
        rows = rows.drop_duplicates(["gsis_id","week"],keep="last")
    return rows[rows.cut]


def comparable_players(events, annual, player_id, position, cutoff, season):
    prior_games, prior_points = annual[season-1].get(player_id, (0, 0.))
    candidates = []
    for year, week, peer_id, peer_position in events:
        if peer_position != position or abs(week-cutoff)>4 or peer_id==player_id:
            continue
        games, points = annual[year-1].get(peer_id, (0, 0.))
        distance = (abs(math.asinh(prior_points/25)-math.asinh(points/25))
                    + abs(prior_games-games)/17 + abs(week-cutoff)/4)
        candidates.append((distance, -year, week, peer_id))
    cohort = {}
    for _, negative_year, week, peer_id in sorted(candidates):
        cohort.setdefault(peer_id, (-negative_year, week))
        if len(cohort) == MAX_SAMPLE:
            break
    return cohort


def estimate(events, annual, player_id, position, cutoff, season, replacement, discount, anchor,
             weekly=None, as_of=None, cohort=None):
    if cohort is None:
        cohort = comparable_players(events,annual,player_id,position,cutoff,season)
    if len(cohort) < MIN_SAMPLE:
        return None
    prior_games, prior_points = annual[season-1].get(player_id, (0, 0.))
    paths = [[annual[year+h].get(peer_id,(0,0.)) for h in (1,2,3)]
             for peer_id,(year,_) in cohort.items()]
    offsets = [sum(points for week,points in weekly.get((year,peer_id),[])
                   if week > cut_week + max(0,as_of-cutoff))
               for peer_id,(year,cut_week) in cohort.items()] if weekly is not None else None
    values = [sum(max(0., points-replacement[h])*discount**h for h,(_,points) in enumerate(path,1))
              for path in paths]
    if offsets is not None:
        values = [value + max(0.,points-replacement[0]) for value,points in zip(values,offsets)]
    values = [value*100./anchor for value in values]
    projections = [float(np.mean(offsets)) if offsets is not None else None] + [
        float(np.mean([path[h][1] for path in paths])) for h in range(3)]
    return {
        "method":METHOD, "sample_size":len(paths), "cut_week":int(cutoff),
        "expected_trade_scale_value":round(float(np.mean(values)),6),
        "historical_value_range_80":[round(float(x),6) for x in np.quantile(values,[.1,.9])],
        "historical_positive_value_count":sum(value>0 for value in values),
        "historical_return_rate":round(sum(any(games>0 for games,_ in path) for path in paths)/len(paths),6),
        "years_used":sorted({year for year,_ in cohort.values()}),
        "projected_points":projections,
        "replacement_points":[replacement.get(h) for h in range(4)],
        "prior_season_games":int(prior_games), "prior_season_points":round(float(prior_points),6),
    }


def roster_assignments(roster, canonical, cutoff):
    active = roster.loc[roster.game_type.eq("REG") & roster.week.eq(cutoff)
                        & roster.position.isin(PLAYER_POSITIONS)
                        & roster.status.isin(["ACT","DEV","INA","RES","SUS","PUP","NFI"])]
    if not (roster.game_type.eq("REG") & roster.week.eq(cutoff)).any():
        raise ValueError(f"Missing regular-season roster source for week {cutoff}")
    assignments = {}
    for row in active.itertuples():
        if row.gsis_id in canonical:
            assignments.setdefault(canonical[row.gsis_id],set()).add(row.team)
    return {pid:next(iter(teams)) if len(teams)==1 and all(isinstance(team,str) for team in teams)
            else None for pid,teams in assignments.items()}


def build(client, season, cutoff, scoring, values, projections, discount):
    start = max(2016, season-10)
    history = list(range(start, season-3))
    staged = os.getenv("PHASE3_ROSTER_DIR")
    current = pd.read_parquet(Path(staged)/f"{season}.parquet") if staged else download_roster(season)
    cuts = cut_events(current,cutoff)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rosters = dict(zip(history, pool.map(download_roster,history)))
    historical = {year:cut_events(roster) for year,roster in rosters.items()}
    def identities(lo,hi):
        return (client.table("dim_player").select("player_id,gsis_id,position,rookie_season,draft_year,draft_round")
                .in_("position",list(PLAYER_POSITIONS)).order("player_id").range(lo,hi).execute().data)
    canonical = {}
    position_by_id = {}
    metadata = {}
    for row in pages(identities,1000):
        position_by_id[row["player_id"]] = row["position"]
        metadata[row["player_id"]] = row
        if row["gsis_id"]:
            if row["gsis_id"] in canonical:
                raise ValueError("Conflicting canonical GSIS mappings in projection cohorts")
            canonical[row["gsis_id"]] = row["player_id"]
    events = [(year,row.week,canonical[row.gsis_id],row.position)
              for year,frame in historical.items() for row in frame.itertuples() if row.gsis_id in canonical]
    label_years = {year+h for year in history for h in (-1,0,1,2,3)} | {season-1,season-2,season-3}
    annual = {}
    for year in sorted(label_years):
        def fetch(lo,hi):
            return client.rpc("draft_player_season_outcomes",{"p_season":year,"p_settings":scoring}).order(
                "player_id").range(lo,hi).execute().data
        rows = list(pages(fetch,1000))
        if not rows or len({row["player_id"] for row in rows})!=len(rows):
            raise ValueError(f"Missing or duplicate canonical outcome rows for {year}")
        annual[year] = {row["player_id"]:(int(row["games"]),float(row["points"]))
                        for row in rows if row["player_id"] in position_by_id}
    assigned = {year:roster_assignments(roster,canonical,cutoff) for year,roster in rosters.items()}
    current_assignment = roster_assignments(current,canonical,cutoff)
    targets = current_assignment.keys() | set().union(*(annual[season-lag] for lag in (1,2,3)))
    targets -= set(values.player_id)
    recently_cut = {canonical[row.gsis_id]:int(row.week) for row in cuts.itertuples() if row.gsis_id in canonical}
    targets.update(recently_cut.keys() - set(values.player_id))
    alternatives = {
        "off_roster":[(year,cutoff,pid,position_by_id[pid]) for year in history
                       for pid in annual[year-1].keys() - assigned[year].keys()],
        "on_roster":[(year,cutoff,pid,position_by_id[pid]) for year in history for pid in assigned[year]],
    }
    plans = {}
    templates = {}
    peers_by_year = {year:set() for year in history}
    levels = projections.groupby(["position","horizon"]).replacement_points.max()
    for pid in sorted(targets):
        pos = position_by_id[pid]
        replacement = {h:float(levels.get((pos,h),np.nan)) for h in range(4)}
        if not all(math.isfinite(v) for v in replacement.values()):
            continue
        week = recently_cut.get(pid,cutoff)
        kind = "cut" if pid in recently_cut else "on_roster" if pid in current_assignment else "off_roster"
        cohort = comparable_players(events if kind=="cut" else alternatives[kind],annual,pid,pos,week,season)
        if kind=="cut" and len(cohort)<MIN_SAMPLE:
            kind,week = "off_roster",cutoff
            cohort = comparable_players(alternatives[kind],annual,pid,pos,week,season)
        if len(cohort)<MIN_SAMPLE:
            continue
        plans[pid] = (pos,kind,week,replacement,cohort)
        for peer,(year,_) in cohort.items():
            peers_by_year[year].add(peer)

    # Each estimate compares peers at the same completed regular-season cutoff.
    # Include first-year assignments even if the player never scored.
    all_assignments = alternatives["on_roster"] + alternatives["off_roster"]
    no_prior = [row for row in alternatives["on_roster"]
                if metadata[row[2]]["rookie_season"] == row[0] or (
                    all(row[0]-lag in annual for lag in (1, 2, 3))
                    and not any(row[2] in annual[row[0]-lag] for lag in (1, 2, 3)))]
    by_draft = {band:[row for row in no_prior if metadata[row[2]]["draft_year"] == row[0]
                      and draft_band(metadata[row[2]]["draft_round"]) == band]
                for band in ("early_draft","middle_draft","late_draft")}
    for pos in PLAYER_POSITIONS:
        replacement = {h:float(levels.get((pos,h),np.nan)) for h in range(4)}
        if not all(math.isfinite(v) for v in replacement.values()):
            continue
        for kind, population in (("limited_history", no_prior),
                                 ("off_roster", alternatives["off_roster"]),
                                 ("on_roster", alternatives["on_roster"]), *by_draft.items()):
            cohort = comparable_players(population,annual,None,pos,cutoff,season)
            basis = kind
            if len(cohort)<MIN_SAMPLE and kind not in by_draft:
                basis = "position"
                cohort = comparable_players(all_assignments,annual,None,pos,cutoff,season)
            if len(cohort)<MIN_SAMPLE:
                continue
            templates[pos,kind] = (replacement,cohort,basis)
            for peer,(year,_) in cohort.items():
                peers_by_year[year].add(peer)

    def scores_for_year(year):
        scores={}
        peers=sorted(peers_by_year[year])
        for start in range(0,len(peers),25):
            def fetch(lo,hi):
                for attempt in range(3):
                    try:
                        return (client.table("v_current_player_weekly_scores").select("player_id,week,calculated_points")
                                .eq("season_id",year).eq("season_type","REG").eq("scoring_settings_id",scoring)
                                .gt("week",max(0,cutoff-4)).in_("player_id",peers[start:start+25])
                                .order("calculated_player_score_id").range(lo,hi).execute().data)
                    except APIError as error:
                        if attempt==2 or (error.code not in ("429","502","503","504") and
                                          "cloudflare" not in str(error.details).lower()):
                            raise
                        sleep(.25*2**attempt)
            for row in pages(fetch,1000):
                scores.setdefault((year,row["player_id"]),[]).append((row["week"],float(row["calculated_points"])))
        return scores

    weekly={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for scores in pool.map(scores_for_year,history):
            weekly.update(scores)
    anchor = float(values.value.max())
    if not math.isfinite(anchor) or anchor<=0:
        raise ValueError("No valid player trade-value anchor")
    estimates = {}
    for pid,(pos,kind,week,replacement,cohort) in plans.items():
        scenario = estimate((),annual,pid,pos,week,season,replacement,discount,anchor,
                            weekly=weekly,as_of=cutoff,cohort=cohort)
        estimates[pid] = dict(position=pos,cut_week=recently_cut.get(pid),cohort_kind=kind,
                              team=current_assignment.get(pid) if kind=="on_roster" else None,
                              status="estimated",scenario=scenario)
    positional = {}
    for (pos,kind),(replacement,cohort,basis) in templates.items():
        scenario = estimate((),annual,None,pos,cutoff,season,replacement,discount,anchor,
                            weekly=weekly,as_of=cutoff,cohort=cohort)
        positional.setdefault(pos,{})[kind] = dict(position=pos,cut_week=None,cohort_kind=basis,
                                                   team=None,status="estimated",scenario=scenario)
    return {"method":METHOD,"status":"ready","estimates":estimates,
            "positional":positional,"scoring_settings_id":scoring,"season_id":season,"cutoff_week":cutoff}


def main():
    from src.application.data import Warehouse, settings

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    warehouse = Warehouse()
    snapshot = warehouse.snapshot()
    profile = snapshot["profile"]
    assets = [row for row in snapshot["assets"].values() if not row.get("cut_return")]
    values = pd.DataFrame([dict(player_id=row["player_id"] or row["asset_id"],value=row["value"]) for row in assets])
    projections = pd.DataFrame([dict(forecast,position=row["position"])
                                for row in assets for forecast in row["projections"]])
    url, secret, _ = settings()
    client = create_client(url, secret)
    result = build(client,profile["season_id"],profile["cutoff_week"],profile["scoring_settings_id"],values,
                   projections,float(profile["assumptions"]["discount"]))
    result.update({key:profile[key] for key in ("player_run_id","scoring_settings_id","season_id","cutoff_week")})
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(f"{len(result['estimates'])} canonical cut-player estimates written to {args.output}")


if __name__ == "__main__":
    main()
