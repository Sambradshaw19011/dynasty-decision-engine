"""Batched score history and chronological assessment of weekly forecast errors."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import isfinite

import numpy as np

from .data import TEAM_ALIASES, team_code


def availability(status):
    return {"out": 0., "doubtful": 0., "questionable": .70, "probable": .98, "full": .99}.get(status, .95)


def histories(db, assets, scoring, season, cutoff):
    result = defaultdict(list)
    requests = []
    for year in (season-1, season):
        filters = {"scoring_settings_id": f"eq.{scoring}", "season_id": f"eq.{year}", "season_type": "eq.REG"}
        if year == season:
            if cutoff < 1:
                continue
            filters["week"] = f"lte.{cutoff}"
        for table, column, identities in (
            ("v_current_player_weekly_scores", "player_id",
             {a["player_id"]: key for key, a in assets.items() if a["player_id"]}),
            ("fact_calculated_team_weekly_scores", "team_code",
             {a["team"]: key for key, a in assets.items() if a["position"] == "D/ST" and a["team"]}),
        ):
            query_ids = set(identities)
            if column == "team_code":
                query_ids.update(alias for alias, team in TEAM_ALIASES.items() if team in identities)
            if query_ids:
                requests.append((year, table, column, query_ids, filters, identities))

    def fetch(request):
        _, table, column, query_ids, filters, _ = request
        return db.by_ids(table, f"{column},week,calculated_points", column, query_ids, filters,
                         order=f"{column},week,game_id", cap=1500)

    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = list(pool.map(fetch, requests))
    for (year, _, column, _, _, identities), rows in zip(requests, batches):
        for row in rows:
            identity = team_code(row[column]) if column == "team_code" else row[column]
            value = row["calculated_points"]
            if identity in identities and value is not None and isfinite(float(value)):
                result[identities[identity]].append((year, row["week"], float(value)))
    return result


def forecast_risk(assets, records, nfl, model_cutoff, prediction_week):
    errors = defaultdict(list)
    values = {}
    for key, asset in assets.items():
        games = sorted(records.get(key, []))
        past = []
        for year, week, actual in games:
            if len(past) >= 3:
                errors[asset["position"]].append(((year, week), actual - float(np.mean(past[-6:]))))
            past.append(actual)
        version = "rolling-six-observed-games-v1"
        expected = float(np.mean(past[-6:])) if past else None
        cohort_schedule = bool(asset.get("cut_return") and not asset["team"])
        future_games = sum(bool(teams) if cohort_schedule else asset["team"] in teams
                           for week, teams in nfl.items() if week > model_cutoff)
        horizons = asset.get("projections") or []
        if (horizons and future_games and (model_cutoff < prediction_week or cohort_schedule)):
            remaining = horizons[0]["projected_points"]
            if remaining is not None:
                expected = float(remaining) / future_games
                version = horizons[0]["model_version"]
        if expected is not None and isfinite(expected) and (not cohort_schedule or future_games):
            values[key] = (expected, version, len(past), cohort_schedule)

    pooled = sorted(item for group in errors.values() for item in group)
    profiles = {}
    for key, (expected, version, count, cohort_schedule) in values.items():
        asset = assets[key]
        group = sorted(errors[asset["position"]])
        segment = asset["position"] if len(group) >= 30 else "pooled"
        group = group if segment != "pooled" else pooled
        dates = sorted({date for date, _ in group})
        boundary = dates[len(dates)*7//10] if dates else None
        calibration = np.array([error for date, error in group if date < boundary])
        heldout = np.array([error for date, error in group if date >= boundary])
        enough = len(calibration) >= 15
        low, median, high = np.quantile(calibration, [.1, .5, .9]) if enough else (None, None, None)
        validation = {
            "sample_size": len(heldout),
            "mae": float(np.abs(heldout).mean()) if len(heldout) else None,
            "coverage": float(((heldout >= low) & (heldout <= high)).mean()) if enough and len(heldout) else None,
        }
        profiles[key] = {
            "position": asset["position"], "team": asset["team"], "expected": expected,
            "cohort_schedule": cohort_schedule,
            "median": expected + float(median) if enough else None,
            "interval_80": [expected + float(low), expected + float(high)] if enough else None,
            "volatility": float(calibration.std(ddof=1)) if enough else max(2., abs(expected)*.45),
            "volatility_source": "historical rolling-baseline errors" if enough else "sparse-data simulation heuristic",
            "interval_method": ("rolling-baseline residual transfer to published weekly rate; uncalibrated"
                                if version != "rolling-six-observed-games-v1" else
                                "chronological residual interval for observed-game baseline"),
            "model": version, "recorded_games": count, "segment": segment,
            "calibration_sample": len(calibration), "baseline_validation": validation,
        }
    return profiles
