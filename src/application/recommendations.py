"""Bounded read-only trade recommendations built on the trade calculator."""
from itertools import combinations
from math import sqrt
from types import SimpleNamespace

import numpy as np

from .analysis import evaluate_trade
from .data import DataError
from .risk import availability
from .season import lineup, simulate


def packages(team, snapshot, profiles):
    legs = []
    ids = set()
    for member in team["members"]:
        key = member["asset_id"]
        asset = snapshot["assets"].get(key)
        if (asset and key in profiles and asset["trade_eligible"] and key not in ids
                and member["status"] not in ("IR", "Taxi")):
            ids.add(key)
            legs.append(("asset", key, asset["value"]))
    for pick in team["picks"]:
        row = snapshot["picks"].get(pick["valuation_id"])
        if row and pick["id"] not in ids:
            ids.add(pick["id"])
            legs.append(("pick", pick["id"], row["raw_value"]))
    legs.sort(key=lambda leg: (-leg[2], leg[0], leg[1]))
    players = [leg for leg in legs if leg[0] == "asset"][:10]
    picks = [leg for leg in legs if leg[0] == "pick"][:5]
    legs = players + picks
    return [(group, sum(leg[2] for leg in group), sum(leg[0] == "asset" for leg in group))
            for size in (1, 2) for group in combinations(legs, size)]


def exchange(team, outgoing, incoming, other):
    players = {key for kind, key, _ in outgoing if kind == "asset"}
    picks = {key for kind, key, _ in outgoing if kind == "pick"}
    gained_players = {key for kind, key, _ in incoming if kind == "asset"}
    gained_picks = {key for kind, key, _ in incoming if kind == "pick"}
    return dict(team,
                members=[row for row in team["members"] if row["asset_id"] not in players]
                + [dict(row, status="Bench") for row in other["members"] if row["asset_id"] in gained_players],
                picks=[row for row in team["picks"] if row["id"] not in picks]
                + [dict(row, current_roster_id=team["id"]) for row in other["picks"] if row["id"] in gained_picks])


def recommend(league, snapshot, context, a_id, b_id, fairness, trials, seed, bracket, strategy_rows):
    teams = {team["id"]: team for team in league["teams"]}
    if a_id == b_id or a_id not in teams or b_id not in teams:
        raise DataError("Select two distinct league rosters", 422, "invalid_rosters")
    a, b = teams[a_id], teams[b_id]
    profiles = context["profiles"]
    cap = context["roster_capacity"]
    slots = context["slots"]
    nfl_teams = set().union(*context["nfl"].values())
    strategies = {row["team_id"]: row for row in strategy_rows}

    def active(team):
        return sum(row["status"] not in ("IR", "Taxi") for row in team["members"])

    def expected(team):
        week = context["observed_through"]+1
        teams_this_week = context["nfl"].get(week, nfl_teams)
        injuries = context["injuries"].get(week, {})
        starters = lineup(team["members"], slots, profiles, teams_this_week, injuries)
        return len(starters), sum(profiles[key]["expected"]*availability(injuries.get(key)) for key in starters)

    old_a, old_b = expected(a), expected(b)
    candidates = []
    profile = snapshot["profile"]
    anchor = profile["anchor"]
    pick_classes = {pick["id"]: (pick["year"], pick["round"], pick["slot"])
                    for team in (a, b) for pick in team["picks"]}
    right_packages = packages(b, snapshot, profiles)
    active_a, active_b = active(a), active(b)
    for left, lv, lp in packages(a, snapshot, profiles):
        left_picks = {pick_classes[key] for kind, key, _ in left if kind == "pick"}
        for right, rv, rp in right_packages:
            if max(lv, rv) <= 0 or abs(lv-rv)/max(lv, rv) > fairness:
                continue
            if active_a-lp+rp > cap or active_b-rp+lp > cap:
                continue
            if {(kind, key) for kind, key, _ in left} & {(kind, key) for kind, key, _ in right}:
                continue
            if left_picks.intersection(pick_classes[key] for kind, key, _ in right if kind == "pick"):
                continue
            after_a, after_b = exchange(a, left, right, b), exchange(b, right, left, a)
            next_a, next_b = expected(after_a), expected(after_b)
            if next_a[0] < old_a[0] or next_b[0] < old_b[0]:
                continue
            immediate = [next_a[1]-old_a[1], next_b[1]-old_b[1]]
            dynasty = [100*(rv-lv)/anchor, 100*(lv-rv)/anchor]
            fit = []
            for rid, side, outgoing, incoming in ((a_id, 0, left, right), (b_id, 1, right, left)):
                direction = strategies.get(rid, {}).get("classification")
                draft = sum(leg[2] for leg in incoming if leg[0] == "pick") - sum(
                    leg[2] for leg in outgoing if leg[0] == "pick")
                fit.append((.25*immediate[side] + 100*draft/anchor) if direction == "rebuilder"
                           else immediate[side] + .10*dynasty[side])
            score = sum(fit) + min(fit) - 5*abs(lv-rv)/max(lv, rv)
            candidates.append((score, left, right, immediate, dynasty, fit, after_a, after_b))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    if not candidates:
        return {"items": [], "evaluated": 0, "reason": "No eligible packages fit the selected fairness band and roster limits."}
    baseline = simulate(league, context, trials, seed, bracket, include_trials=True)
    before_odds = {row["team_id"]: row for row in baseline["teams"]}
    items = []
    for score, left, right, immediate, dynasty, fit, after_a, after_b in candidates[:5]:
        request = SimpleNamespace(**{key: profile[key] for key in ("player_run_id", "scoring_settings_id", "pick_run_id")},
                                  roster_a=a_id, roster_b=b_id, fairness_band=fairness,
                                  side_a=[SimpleNamespace(kind=k,id=i,scenario=None) for k,i,_ in left],
                                  side_b=[SimpleNamespace(kind=k,id=i,scenario=None) for k,i,_ in right])
        comparison = evaluate_trade(request, snapshot, league)
        for side in comparison["legs"]:
            for leg in side:
                risk = profiles.get(leg["identity"]) if leg["kind"] == "asset" else None
                if risk:
                    report = context["injuries"].get(context["observed_through"]+1, {}).get(leg["identity"])
                    leg["weekly_risk"] = {
                        "expected": risk["expected"], "volatility": risk["volatility"],
                        "interval_80": risk["interval_80"], "injury_status": report or "unknown",
                        "availability_assumption": availability(report),
                    }
        swapped = dict(league, teams=[{a_id: after_a, b_id: after_b}.get(t["id"], t) for t in league["teams"]])
        new = simulate(swapped, context, trials, seed, bracket, include_trials=True)
        new_odds = {row["team_id"]: row for row in new["teams"]}
        changes = []
        for rid in (a_id, b_id):
            row = {}
            for name in ("playoffs", "championship", "expected_wins"):
                old_value, new_value = before_odds[rid][name], new_odds[rid][name]
                if old_value is None:
                    row[name] = None
                    continue
                delta = new["_samples"][rid][name].astype(float)-baseline["_samples"][rid][name]
                row[name] = {"before": old_value, "after": new_value, "delta": float(delta.mean()),
                             "paired_sampling_se": float(delta.std(ddof=1)/sqrt(trials))}
            changes.append(row)
        impact = sum((row["playoffs"]["delta"] + row["championship"]["delta"])
                     for row in changes if row["playoffs"] is not None)
        items.append(dict(comparison, score=score+10*impact, base_score=score, weekly_points_change=immediate,
                          dynasty_value_change=dynasty, strategy_fit=fit, paired_outcomes=changes,
                          trial_count=trials, seed=seed))
    items.sort(key=lambda item: -item["score"])
    return {"items": items, "evaluated": len(candidates), "shortlisted": len(items)}
