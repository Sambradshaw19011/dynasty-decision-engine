"""Cutoff-bounded team-defense features from the canonical scoring pipeline."""
import numpy as np
import pandas as pd

from src.features.enrich_usage import normalize_team
from src.features.warehouse_features import pages

GAME_COLUMNS = ["game_id", "week", "home_team_code", "away_team_code", "home_score", "away_score"]
BREAKDOWN = ["sacks", "interceptions", "forced_fumbles", "defensive_recoveries",
             "special_teams_recoveries", "defensive_tds", "special_teams_tds",
             "safeties", "blocked_kicks", "adjusted_points_allowed"]


def team_snapshots(games, scores, teams, season, complete, latest_only=False):
    games = games.copy()
    for col in ("home_team_code", "away_team_code"):
        games[col] = normalize_team(games[col])
    sides = []
    for home, side, opponent in [(True, "home", "away"), (False, "away", "home")]:
        sides.append(games[["game_id", "week", side + "_team_code", opponent + "_team_code",
                             side + "_score", opponent + "_score"]].set_axis(
            ["game_id", "week", "team", "opponent", "points_for", "points_allowed"], axis=1).assign(home=home))
    schedule = pd.concat(sides, ignore_index=True).sort_values(["week", "game_id"])
    final = games.assign(final=games.home_score.notna() & games.away_score.notna()).groupby("week").final.all()
    cutoff = 0
    for week, finished in final.items():
        if week != cutoff + 1 or not finished:
            break
        cutoff = week
    if not cutoff or (complete and cutoff != games.week.max()):
        raise ValueError(f"Incomplete D/ST schedule for {season}")
    if len(set(schedule.team)) != 32 or set(schedule.team) - teams.keys():
        raise ValueError(f"Expected 32 canonical scheduled team defenses for {season}")
    scores = scores.copy()
    scores["team"] = normalize_team(scores.team_code)
    observed = schedule[schedule.week.le(cutoff)].merge(
        scores[["game_id", "team", "calculated_points", "scoring_breakdown"]],
        on=["game_id", "team"], how="left", validate="one_to_one")
    observed["calculated_points"] = pd.to_numeric(observed.calculated_points, errors="raise")
    for col in BREAKDOWN:
        observed[col] = pd.to_numeric(observed.scoring_breakdown.map(
            lambda value: value.get(col) if isinstance(value, dict) else None), errors="raise")
    team_stats_missing = observed.scoring_breakdown.map(
        lambda value: isinstance(value, dict) and value.get("has_team_stats") is False)
    observed.loc[team_stats_missing, ["sacks", "interceptions", "forced_fumbles", "defensive_tds",
                                      "special_teams_tds", "safeties", "blocked_kicks"]] = np.nan
    if not np.isfinite(observed.calculated_points).all():
        raise ValueError(f"Missing or invalid canonical D/ST points for {season}")
    frames = []
    for week in ([cutoff] if latest_only else range(1, cutoff + 1)):
        past = observed[observed.week.le(week)]
        groups = past.groupby("team")
        frame = groups.calculated_points.agg(
            points_to_date="sum", ppg="mean", observed_games="size", ppg_std="std"
        ).reindex(sorted(schedule.team.unique()))
        for n in (3, 5, 8):
            frame[f"last{n}_ppg"] = groups.tail(n).groupby("team").calculated_points.mean()
        frame = frame.join(groups[["points_for", "points_allowed", *BREAKDOWN]].mean().add_suffix("_per_game"))
        frame["team_stat_games"] = groups.sacks.count()
        opponent_stats = frame[["points_allowed_per_game", "sacks_per_game", "interceptions_per_game"]]
        opponent_stats = opponent_stats.add_prefix("opponent_").rename_axis("opponent")
        remaining = schedule[schedule.week.gt(week)]
        upcoming = remaining.join(opponent_stats, on="opponent")
        frame = frame.join(upcoming.groupby("team")[list(opponent_stats)].mean().add_prefix("remaining_"))
        for home, label in [(True, "home"), (False, "away")]:
            frame[f"{label}_ppg"] = past[past.home.eq(home)].groupby("team").calculated_points.mean()
        frame["remaining_team_games"] = remaining.groupby("team").size().reindex(frame.index, fill_value=0)
        frame["remaining_home_games"] = remaining[remaining.home].groupby("team").size().reindex(frame.index, fill_value=0)
        upcoming = remaining.assign(strength=remaining.opponent.map(frame.points_for_per_game))
        frame["remaining_opponent_ppg"] = upcoming.groupby("team").strength.mean()
        frame["season_id"], frame["cutoff_week"], frame["position"] = season, week, "D/ST"
        frame["remaining_weeks"] = games.week.max() - week
        if complete:
            future = observed[observed.week.gt(week)].groupby("team").calculated_points
            frame["remaining_points"] = future.sum().reindex(frame.index, fill_value=0)
            frame["remaining_games_observed"] = future.size().reindex(frame.index, fill_value=0)
        # Shared estimators use this internal key; these UUIDs always come from dim_team.
        frame["player_id"] = frame.index.map(teams)
        frames.append(frame.reset_index(drop=True))
    return pd.concat(frames, ignore_index=True)


def extract(client, start, current, setting, latest_only=False):
    rows = client.table("dim_team").select("team_id,nflverse_team_code").execute().data
    teams = {row["nflverse_team_code"]: row["team_id"] for row in rows}
    frames = []
    for year in range(start, current + 1):
        games = pages(client, "dim_game", GAME_COLUMNS, year, ["game_id"])
        scores = pages(client, "fact_calculated_team_weekly_scores",
                       ["calculated_team_score_id", "scoring_settings_id", "game_id", "team_code",
                        "calculated_points", "scoring_breakdown"], year, ["calculated_team_score_id"])
        frame = team_snapshots(games, scores[scores.scoring_settings_id.eq(setting)], teams, year,
                               year < current, latest_only)
        frame["scoring_settings_id"] = setting
        frames.append(frame)
        print(f"{year}: {len(frame)} D/ST snapshots", flush=True)
    return pd.concat(frames, ignore_index=True)
