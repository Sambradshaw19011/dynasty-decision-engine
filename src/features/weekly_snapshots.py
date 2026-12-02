"""Research snapshots at completed regular-season week boundaries."""
import argparse
import os
from pathlib import Path
import numpy as np
import pandas as pd
from supabase import create_client
from src.features.warehouse_features import pages
from src.features.enrich_usage import BUCKET, load_snapshot, normalize_team

KEY = ["player_id", "game_id"]
USAGE = ["attempts", "carries", "targets", "passing_yards", "rushing_yards", "receiving_yards", "receptions", "completions", "passing_tds", "passing_interceptions", "rushing_tds", "receiving_tds", "passing_epa", "rushing_epa", "receiving_epa", "target_share", "air_yards_share", "wopr"]
KICKING = ["fg_att", "fg_made", "fg_missed", "fg_blocked", "pat_att", "pat_made", "pat_missed"] + [
    f"fg_{result}_{distance}" for result in ("made", "missed")
    for distance in ("0_19", "20_29", "30_39", "40_49", "50_plus")
]
POSITIONS = ["QB", "RB", "WR", "TE"]

def snapshots(scores, stats, games, players, season, complete, injuries=None, roster=None, latest_only=False, *, positions=POSITIONS, usage=USAGE):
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
    stats[usage] = stats[usage].apply(pd.to_numeric, errors="raise")
    u = stats.groupby(KEY)[usage].sum(min_count=1).reset_index()
    s = u.merge(valid[["game_id","week"]],on="game_id",validate="many_to_one")
    metadata = players.set_index("player_id").reindex(
        columns=["position", "birth_date", "rookie_season", "draft_year", "draft_round", "draft_pick"]
    )
    unknown = set(s.player_id) - set(metadata.index)
    if unknown:
        raise ValueError(f"Unknown player IDs in weekly stats: {len(unknown)}")
    observed = scores[scores.game_id.isin(valid.game_id)]
    if "fg_att" in usage and roster is not None:
        observed = observed[observed.player_id.isin(roster.player_id)]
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
    usage_columns = ["calculated_points", *usage]
    schedule = None
    if {"home_team_code", "away_team_code"}.issubset(games):
        schedule = pd.concat([
            games[["week", "home_team_code", "home_score"]].set_axis(["week", "team", "points"], axis=1),
            games[["week", "away_team_code", "away_score"]].set_axis(["week", "team", "points"], axis=1),
        ])
        schedule["team"] = normalize_team(schedule.team)
    for week in ([cutoff] if latest_only else range(1, cutoff + 1)):
        past=s[s.week.le(week)]
        g=past.groupby("player_id")
        f=g.calculated_points.agg(points_to_date="sum",ppg="mean",observed_games="size",ppg_std="std")
        for n in (3, 5, 8):
            recent = g.tail(n).groupby("player_id")[usage_columns].mean()
            f[f"last{n}_ppg"] = recent.calculated_points
            if n == 3:
                f = f.join(recent[usage].add_suffix("_recent3"))
        f = f.join(g[usage].mean().add_suffix("_per_game"))
        for numerator, denominator, name in [("passing_yards","attempts","yards_per_attempt"),("rushing_yards","carries","yards_per_carry"),("receiving_yards","targets","yards_per_target"),("receptions","targets","catch_rate")]:
            if numerator in usage and denominator in usage:
                f[name]=g[numerator].sum(min_count=1)/g[denominator].sum(min_count=1).replace(0,np.nan)
        if "fg_att" in usage:
            total = g[usage].sum(min_count=1)
            recent = g.tail(3).groupby("player_id")[usage].sum(min_count=1)
            for prefix, summary in [("season", total), ("recent3", recent)]:
                for kind in ("fg", "pat"):
                    f[f"{prefix}_{kind}_accuracy"] = summary[f"{kind}_made"] / summary[f"{kind}_att"].replace(0, np.nan)
        f["weeks_since_score"]=week-g.week.max()
        if roster is not None:
            population = roster[roster.week.eq(week)].set_index("player_id")
            if population.empty:
                raise ValueError(f"Missing eligible roster for {season} week {week}")
            if complete and week == cutoff:
                # Preserve realized production from players who left the roster midseason.
                departed = f.index.difference(population.index)
                last_roster = (roster[roster.week.le(week)].sort_values("week")
                               .drop_duplicates("player_id", keep="last").set_index("player_id"))
                population = pd.concat([population, last_roster.reindex(departed).dropna(subset=["position"])])
            f = f.reindex(population.index)
            f["position"] = population.position
            f["roster_available"] = population.status.eq("ACT").astype(float)
            if schedule is not None:
                f["team_points_per_game"] = population.team.map(
                    schedule[schedule.week.le(week)].groupby("team").points.mean()
                )
                f["remaining_team_games"] = population.team.map(
                    schedule[schedule.week.gt(week)].groupby("team").size()
                ).fillna(0).where(population.team.isin(schedule.team))
            f["position_competitors"] = population.groupby(["team", "position"], dropna=False).team.transform("size") - 1
            if "fg_att" in usage:
                roster_so_far = roster[roster.week.le(week)]
                f["teams_rostered_to_date"] = roster_so_far.groupby("player_id").team.nunique()
                if schedule is not None:
                    offensive_points = schedule[schedule.week.le(week)].groupby("team").points.mean()
                    # Infer the scheduled opponent from the other side of the same game.
                    matchups = games[["week", "home_team_code", "away_team_code"]]
                    opponents = pd.concat([
                        matchups.set_axis(["week", "team", "opponent"], axis=1),
                        matchups.set_axis(["week", "opponent", "team"], axis=1),
                    ])
                    for col in ("team", "opponent"):
                        opponents[col] = normalize_team(opponents[col])
                    upcoming = opponents[opponents.week.gt(week)].copy()
                    upcoming["opponent_points"] = upcoming.opponent.map(offensive_points)
                    f["remaining_opponent_ppg"] = population.team.map(
                        upcoming.groupby("team").opponent_points.mean())
        else:
            f["position"] = metadata.position
        f = f[f.position.isin(positions)].join(metadata.drop(columns="position"))
        known_draft = pd.to_numeric(f.pop("draft_year"), errors="coerce").le(season)
        f.loc[~known_draft, ["draft_round", "draft_pick"]] = np.nan
        f["age"]=(pd.Timestamp(season,9,1)-pd.to_datetime(f.pop("birth_date"),errors="coerce")).dt.days/365.25
        f["experience"]=season-pd.to_numeric(f.pop("rookie_season"),errors="coerce")
        f.loc[f.experience.lt(0),"experience"]=np.nan
        if injuries is not None:
            reports=injuries[injuries.week.le(week)].copy()
            counts=reports.groupby("player_id").week.nunique()
            out=reports[reports.report_status.fillna("").str.lower().eq("out")].groupby("player_id").week.nunique()
            f["injury_report_weeks"]=counts.reindex(f.index).fillna(0) if reports.week.eq(week).any() else np.nan
            f["reported_out_weeks"]=out.reindex(f.index).fillna(0) if reports.week.eq(week).any() else np.nan
        f["season_id"]=season
        f["cutoff_week"]=week
        # Calendar weeks are an approximation for player opportunities, not team games.
        f["remaining_weeks"]=int(games.week.max())-week
        if complete:
            future=s[s.week.gt(week)].groupby("player_id").calculated_points.sum()
            f["remaining_points"] = future.reindex(f.index).fillna(0)
            f["remaining_games_observed"] = s[s.week.gt(week)].groupby("player_id").size().reindex(f.index, fill_value=0)
        frames.append(f.reset_index())
    return pd.concat(frames,ignore_index=True),cutoff

def download_roster(year):
    url = f"https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_{year}.parquet"
    return pd.read_parquet(url)


def roster_rows(client, players, sleeper_ids, year, cutoff_weeks, *, current=False, positions=POSITIONS, strict_week=None):
    staged = os.getenv("PHASE3_ROSTER_DIR")
    if current and staged:
        roster = pd.read_parquet(Path(staged) / f"{year}.parquet")
    else:
        roster = None if current else load_snapshot(client.storage.from_(BUCKET), "weekly_rosters", year)
        if roster is None or not cutoff_weeks.issubset(roster.loc[roster.game_type.eq("REG"), "week"]):
            roster = download_roster(year)
    mapping = players.dropna(subset=["gsis_id"]).set_index("gsis_id").player_id
    if not mapping.index.is_unique:
        raise ValueError("Ambiguous canonical GSIS IDs")
    roster = roster.loc[
        roster.game_type.eq("REG") & roster.position.isin(positions) &
        roster.status.isin(["ACT", "DEV", "INA", "RES", "SUS", "PUP", "NFI"])
    ].copy()
    roster["team"] = normalize_team(roster.team)
    roster["player_id"] = roster.gsis_id.map(mapping)
    if "esb_id" in roster:
        source_ids = players.set_index("nflverse_player_id").player_id
        roster["player_id"] = roster.player_id.fillna(roster.esb_id.map(source_ids))
    if "sleeper_id" in roster:
        sleeper = roster.sleeper_id.astype("string").str.replace(r"\.0$", "", regex=True).map(sleeper_ids)
        conflict = roster.player_id.notna() & sleeper.notna() & roster.player_id.ne(sleeper)
        if conflict.any():
            print(f"{year}: {conflict.sum()} roster rows have a conflicting Sleeper crosswalk; retaining GSIS", flush=True)
        roster["player_id"] = roster.player_id.fillna(sleeper)
    print(f"{year}: {roster.player_id.isna().sum()} eligible roster rows without a canonical mapping", flush=True)
    if strict_week is not None and (roster.week.eq(strict_week) & roster.player_id.isna()).any():
        raise ValueError(f"Unmapped eligible kicker in {year} week {strict_week}")
    roster = roster.dropna(subset=["player_id"])
    # Prefer the active assignment in the event of a same-week transaction.
    roster["_active"] = roster.status.eq("ACT")
    return (roster.sort_values(["week", "_active", "team", "position"])
            .drop_duplicates(["week", "player_id"], keep="last"))


def run(client,start,last_complete,current,output, *, latest_only=False, setting=None, positions=POSITIONS):
    settings = client.table("fact_league_scoring_settings").select("scoring_settings_id").eq("is_current", True)
    if setting:
        settings = settings.eq("scoring_settings_id", setting)
    settings = settings.execute().data
    if len(settings) != 1:
        raise ValueError("Expected exactly one current scoring configuration")
    setting = settings[0]["scoring_settings_id"]
    players=[]
    offset = 0
    while True:
        batch=client.table("dim_player").select("player_id,position,birth_date,rookie_season,draft_year,draft_round,draft_pick,gsis_id,nflverse_player_id").order("player_id").range(offset,offset+999).execute().data
        players.extend(batch)
        if not batch:
            break
        offset += len(batch)
    players=pd.DataFrame(players)
    offset = 0
    sleeper_ids = {}
    while True:
        batch = (client.table("bridge_player_ids").select("source_player_id,player_id")
                 .eq("source_system", "sleeper").eq("identifier_type", "sleeper_player_id")
                 .eq("review_status", "matched").eq("is_primary", True)
                 .order("mapping_id").range(offset, offset + 999).execute().data)
        if not batch:
            break
        for row in batch:
            source_id, player_id = row["source_player_id"], row["player_id"]
            if source_id in sleeper_ids and sleeper_ids[source_id] != player_id:
                raise ValueError("Ambiguous primary Sleeper mapping")
            sleeper_ids[source_id] = player_id
        offset += len(batch)
    usage = KICKING if tuple(positions) == ("K",) else USAGE
    frames=[]
    for year in range(start,current+1):
        games=pages(client,"dim_game",["game_id","week","home_score","away_score","home_team_code","away_team_code"],year,["game_id"])
        scores=pages(client,"v_current_player_weekly_scores",["calculated_player_score_id","scoring_settings_id","player_id","game_id","week","calculated_points"],year,["calculated_player_score_id"])
        scores=scores[scores.scoring_settings_id.eq(setting)]
        if scores.empty:
            raise ValueError(f"No canonical scores for {year}")
        injuries=pages(client,"fact_player_weekly_injuries",["player_id","week","report_status","report_hash","source_player_id"],year,["week","source_player_id","report_hash"])
        finalized = games.home_score.notna() & games.away_score.notna()
        required_weeks = set(games.loc[finalized, "week"])
        strict_week = None
        if year == current and tuple(positions) == ("K",):
            for week, complete in finalized.groupby(games.week).all().items():
                if week != (strict_week or 0) + 1 or not complete:
                    break
                strict_week = week
        roster = roster_rows(client, players, sleeper_ids, year, required_weeks, current=year == current,
                             positions=positions, strict_week=strict_week)
        player_ids = sorted(roster.player_id.unique()) if tuple(positions) == ("K",) else None
        stats = pages(client, "fact_player_weekly_stats", ["weekly_stat_id", "player_id", "game_id"] + usage,
                      year, ["weekly_stat_id"], player_ids=player_ids)
        frame, cutoff = snapshots(scores, stats, games, players, year, year <= last_complete,
                                  injuries, roster, latest_only=latest_only, positions=positions, usage=usage)
        frame["scoring_settings_id"]=setting
        frames.append(frame)
        print(f"{year}: cutoff {cutoff}; {len(frame)} snapshots",flush=True)
    data=pd.concat(frames,ignore_index=True)
    output.mkdir(parents=True,exist_ok=True)
    data.to_parquet(output/"weekly_snapshots.parquet",index=False)
    data.groupby("season_id").count().to_csv(output/"weekly_feature_coverage.csv")
    return data

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=int,default=2005)
    p.add_argument("--last-complete",type=int,required=True)
    p.add_argument("--current",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--scoring-settings-id")
    a=p.parse_args()
    if a.current!=a.last_complete+1 or a.start>=a.last_complete:p.error("Invalid chronological range")
    run(create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"]),a.start,a.last_complete,a.current,a.output,setting=a.scoring_settings_id)
