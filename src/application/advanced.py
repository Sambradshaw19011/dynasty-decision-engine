"""Connect Sleeper matchups and warehouse projections to Phase 5 analytics."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from statistics import median
from time import perf_counter

from .analysis import SLOTS
from .data import DataError, starter_slots, team_code
from .risk import forecast_risk, histories
from .strategy import strategy


def nfl_schedule(db, season):
    games = db.rows("dim_game", "week,home_team_code,away_team_code", {
        "season_id": f"eq.{season}", "season_type": "eq.REG",
    }, "week,game_id", cap=330)
    weeks = defaultdict(set)
    for row in games:
        weeks[row["week"]].update(team_code(row[field]) for field in ("home_team_code", "away_team_code") if row[field])
    return dict(weeks)


def latest_injuries(db, season, week, profiles, assets):
    ids = {assets[key]["player_id"]: key for key in profiles if assets[key]["player_id"]}
    if not ids or week > 18:
        return {}
    rows = db.by_ids("fact_player_weekly_injuries", "player_id,report_status,retrieved_at", "player_id", ids, {
        "season_id": f"eq.{season}", "week": f"eq.{week}", "season_type": "eq.REG",
    }, order="player_id,retrieved_at,source_player_id,team_code,report_hash", cap=1500)
    status = {}
    for row in sorted(rows, key=lambda row: (row["retrieved_at"], row["report_status"] or "")):
        value = (row["report_status"] or "").casefold()
        if value in ("out", "doubtful", "questionable", "probable", "full"):
            status[ids[row["player_id"]]] = value
    return {week: status}


def regular_matchups(source, league_id, teams, weeks, completed):
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows_by_week = list(pool.map(lambda week: source.get(f"league/{league_id}/matchups/{week}"), weeks))
    result = {}
    for week, rows in zip(weeks, rows_by_week):
        groups = defaultdict(list)
        seen = Counter()
        for row in rows:
            if row.get("matchup_id") is not None:
                groups[row["matchup_id"]].append(row)
                seen[row["roster_id"]] += 1
        if seen != Counter(teams) or any(len(pair) != 2 for pair in groups.values()):
            raise DataError(f"Sleeper has no complete head-to-head schedule for week {week}", 422, "missing_schedule")
        games = []
        for pair in groups.values():
            a, b = sorted(pair, key=lambda row: row["roster_id"])
            points = []
            for row in (a, b):
                raw = row.get("custom_points")
                if raw is None:
                    raw = row.get("points")
                if week in completed and (raw is None or not isfinite(float(raw))):
                    raise DataError(f"Completed scores are missing for week {week}", 422, "missing_results")
                points.append(float(raw) if week in completed else None)
            games.append((a["roster_id"], b["roster_id"], *points))
        result[week] = sorted(games)
    return result


def fixed_bracket(rows, teams, size, start, observed):
    """Validate the published winners graph before simulating unfinished games."""
    rounds = {2: 1, 4: 2, 6: 3, 8: 3}.get(size)
    if rounds is None:
        return None
    games = [row for row in rows if row.get("p") in (None, 1)]
    if (len(games) != size-1 or any(not isinstance(g.get("r"), int) or not isinstance(g.get("m"), int)
                                  for g in games)):
        return None
    games.sort(key=lambda g: (g["r"], g["m"]))
    qualified = {g[side] for g in games for side in ("t1", "t2") if g.get(side) in teams}
    if len(qualified) != size or [g["r"] for g in games].count(rounds) != 1:
        return None
    known = {}
    nodes = {}
    entries = Counter()
    dependencies = Counter()
    for game in games:
        match, week, winner = game["m"], start+game["r"]-1, game.get("w")
        if match in nodes or not 1 <= game["r"] <= rounds:
            return None
        if winner not in qualified and (winner is not None or week <= observed):
            return None
        participants = []
        for side in ("t1", "t2"):
            link = (game.get(side+"_from") or {}).get("w")
            team = game.get(side)
            if link is not None:
                if link not in nodes or nodes[link]["week"] >= week or (team is not None and team != known.get(link)):
                    return None
                participants.append((None, link))
                dependencies[link] += 1
            elif team in qualified:
                participants.append((team, None))
                entries[team] += 1
            else:
                return None
        if winner is not None:
            resolved = [team if link is None else known.get(link) for team,link in participants]
            if winner not in resolved or None in resolved:
                return None
            known[match] = winner
        nodes[match] = {"week": week, "winner": winner, "participants": participants}
    final = games[-1]["m"]
    if entries != Counter(qualified) or dependencies != Counter(nodes.keys()-{final}):
        return None
    return {"games": nodes, "qualified": qualified, "final": final}


def load_context(db, source, league, snapshot):
    start_time = perf_counter()
    league_id = league["id"]
    raw = source.get(f"league/{league_id}")
    settings = raw["settings"]
    if settings.get("best_ball"):
        raise DataError("Best-ball lineup rules are unsupported", 422, "unsupported_rules")
    if not league["compatible"]:
        raise DataError(" ".join(league["differences"]), 422, "incompatible")
    median_game = bool(settings.get("league_average_match"))
    division_count = settings.get("divisions") or 0
    raw_size = settings.get("playoff_teams")
    playoff_size = raw_size if type(raw_size) is int else 0
    divisions = {team["id"]: team.get("division") for team in league["teams"]} if division_count else {}
    rules = league["playoff_rules"]
    if rules["qualification_reason"]:
        divisions = {}
    if raw.get("status") not in ("in_season", "complete"):
        raise DataError("The league is outside its scheduled season", 422, "offseason")
    slots = starter_slots(raw["roster_positions"])
    if not slots or len(slots) > 25 or any(slot not in SLOTS for slot in slots):
        raise DataError("Starter configuration is unsupported", 422, "unsupported_slots")
    start = settings.get("start_week")
    playoff_start = settings.get("playoff_week_start")
    if type(start) is not int or type(playoff_start) is not int or not 1 <= start < playoff_start <= 19:
        raise DataError("League regular-season boundaries are unavailable", 422, "unsupported_rules")
    teams = [team["id"] for team in league["teams"]]
    if not 2 <= len(set(teams)) == len(teams) <= 32 or any(len(team["members"]) > 100 for team in league["teams"]):
        raise DataError("League roster count or roster size is unsupported", 422, "unsupported_league")
    season = league["season"]
    state = source.get("state/nfl")
    if raw["status"] == "complete":
        observed = 18
    elif str(state.get("season")) != str(season) or state.get("season_type") != "regular":
        raise DataError("Current NFL regular-season week is unavailable", 422, "offseason")
    else:
        observed = max(0, min(18, int(state.get("week") or 0)-1))
    weeks = list(range(start, playoff_start))
    standings = {team["id"]: team.get("sleeper_record") for team in league["teams"]}
    settled = {sum(record.values()) for record in standings.values() if record is not None}
    if (raw["status"] == "in_season" and len(settled) == 1
            and all(record is not None for record in standings.values())):
        games_per_week = 2 if median_game else 1
        sleeper_through = start + next(iter(settled)) // games_per_week - 1
        if observed < playoff_start and abs(sleeper_through-observed) <= 1:
            observed = sleeper_through
    completed = set(weeks).intersection(range(1, observed+1))
    regular = regular_matchups(source, league_id, teams, weeks, completed)
    if all(record is not None for record in standings.values()):
        computed = {rid: Counter() for rid in teams}
        for week in completed:
            scores = {}
            for a, b, sa, sb in regular[week]:
                computed[a]["wins" if sa > sb else "losses" if sa < sb else "ties"] += 1
                computed[b]["wins" if sb > sa else "losses" if sb < sa else "ties"] += 1
                scores.update({a: sa, b: sb})
            if median_game:
                benchmark = median(scores.values())
                for rid, score in scores.items():
                    computed[rid]["wins" if score > benchmark else "losses" if score < benchmark else "ties"] += 1
        if any(dict(computed[rid]) != {key: n for key, n in record.items() if n}
               for rid, record in standings.items()):
            raise DataError("Completed matchup results disagree with Sleeper standings", 422, "unsettled_results")
    schedule = nfl_schedule(db, season)
    if any(len(schedule.get(week, ())) < 24 for week in weeks if week not in completed):
        raise DataError("NFL schedule is incomplete for remaining league weeks", 422, "missing_nfl_schedule")
    mapped_ids = [member["asset_id"] for team in league["teams"] for member in team["members"] if member["asset_id"]]
    ids = set(mapped_ids)
    if len(ids) != len(mapped_ids):
        raise DataError("A canonical asset appears more than once in this league", 422, "ambiguous_ownership")
    assets = {key: row for key, row in snapshot["assets"].items() if key in ids}
    profile = snapshot["profile"]
    cutoff = int(profile["cutoff_week"])
    records = histories(db, assets, profile["scoring_settings_id"], season, observed)
    prediction_week = observed+1
    profiles = forecast_risk(assets, records, schedule, cutoff, prediction_week)
    if set(weeks) - completed and not profiles:
        raise DataError("No weekly scoring evidence is available", 422, "missing_projections")
    actual_playoffs = running_bracket = observed_qualifiers = None
    if (raw["status"] == "complete" or observed >= playoff_start - 1) and playoff_size:
        bracket = source.get(f"league/{league_id}/winners_bracket")
        finals = [game for game in bracket if game.get("p") == 1 or playoff_size == 2 and game.get("r") == 1]
        qualified = {game[field] for game in bracket for field in ("t1", "t2") if game.get(field) in teams}
        if len(qualified) == playoff_size:
            observed_qualifiers = qualified
        if len(finals) == 1 and len(qualified) == playoff_size and finals[0].get("w") in qualified:
            actual_playoffs = {"qualified": qualified, "champion": finals[0]["w"]}
        elif raw["status"] == "in_season" and rules["single_week"]:
            running_bracket = fixed_bracket(bracket, teams, playoff_size, playoff_start, observed)
    return {
        "regular": regular, "completed": completed, "observed_through": observed, "nfl": schedule,
        "profiles": profiles, "injuries": latest_injuries(db, season, prediction_week, profiles, assets),
        "slots": slots, "playoff_start": playoff_start, "playoff_size": playoff_size, "actual_playoffs": actual_playoffs,
        "running_bracket": running_bracket, "observed_qualifiers": observed_qualifiers, "playoff_rules": rules,
        "median_game": median_game, "divisions": divisions,
        "single_week_playoffs": rules["single_week"],
        "roster_capacity": sum(slot not in ("IR", "TAXI") for slot in raw["roster_positions"]),
        "published_at": profile.get("published_at"), "scoring_settings_id": profile["scoring_settings_id"],
        "model_cutoff": cutoff, "player_run_id": profile["player_run_id"],
        "input_seconds": round(perf_counter()-start_time, 4),
    }
