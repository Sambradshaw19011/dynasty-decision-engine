"""Reproducible, vectorized head-to-head season and playoff simulation."""
from collections import Counter
from datetime import datetime, timezone
from math import sqrt

import numpy as np
from scipy.optimize import linear_sum_assignment

from .analysis import SLOTS
from .data import DataError
from .risk import availability


def lineup(members, slots, profiles, nfl_teams, injuries):
    eligible = sorted(
        (m for m in members if m["asset_id"] in profiles and m["status"] not in ("IR", "Taxi")
         and (profiles[m["asset_id"]]["team"] in nfl_teams or profiles[m["asset_id"]].get("cohort_schedule"))
         and injuries.get(m["asset_id"]) not in ("out", "doubtful")),
        key=lambda m: m["asset_id"],
    )
    if not slots or any(slot not in SLOTS for slot in slots):
        raise DataError("Starter slots are unsupported", 422, "unsupported_slots")
    costs = np.full((len(slots), len(eligible) + len(slots)), 1e9)
    for i, slot in enumerate(slots):
        for j, member in enumerate(eligible):
            risk = profiles[member["asset_id"]]
            if risk["position"] in SLOTS[slot]:
                # A legal starter takes priority over an empty slot, including negative projections.
                costs[i, j] = -10000 - risk["expected"]*availability(injuries.get(member["asset_id"]))
        costs[i, len(eligible) + i] = 0
    _, columns = linear_sum_assignment(costs)
    return [eligible[j]["asset_id"] for j in columns if j < len(eligible)]


def summarize_probability(count, trials):
    p = count / trials
    z = 1.96
    scale = 1 + z*z/trials
    center = (p + z*z/(2*trials))/scale
    half = z*sqrt(p*(1-p)/trials + z*z/(4*trials*trials))/scale
    return {"probability": p, "sampling_interval": [max(0., center-half), min(1., center+half)]}


def playoff(seeds, weekly, size, reseed):
    seeds = seeds[:, :size]
    ordered = np.arange(size)
    if size == 6:
        left, right = np.array([2, 3]), np.array([5, 4])
        scores = weekly.pop(0)
        rows = np.arange(len(seeds))[:, None]
        winners = np.where(scores[rows, seeds[:, left]] >= scores[rows, seeds[:, right]], left, right)
        # Sleeper's fixed bracket pairs seed 1 with the winner of 3 vs 6.
        ordered = np.column_stack((np.zeros(len(seeds), dtype=int), winners[:, 0],
                                   winners[:, 1], np.ones(len(seeds), dtype=int)))
    else:
        ordered = np.broadcast_to(ordered, seeds.shape)
    for scores in weekly:
        if reseed or ordered.shape[1] == 8:
            ordered = np.sort(ordered, axis=1)
        if ordered.shape[1] == 8:
            ordered = ordered[:, [0, 7, 3, 4, 1, 6, 2, 5]]
        elif ordered.shape[1] == 4 and (reseed or size == 4):
            ordered = ordered[:, [0, 3, 1, 2]]
        left, right = ordered[:, ::2], ordered[:, 1::2]
        rows = np.arange(len(seeds))[:, None]
        left_score = scores[rows, seeds[rows, left]]
        right_score = scores[rows, seeds[rows, right]]
        ordered = np.where((left_score > right_score) | ((left_score == right_score) & (left < right)), left, right)
    return seeds[np.arange(len(seeds)), ordered[:, 0]]


def continue_bracket(bracket, index, ranks, scores):
    winners = {}
    trials = np.arange(len(ranks))
    for match, game in bracket["games"].items():
        if game["winner"] is not None:
            winners[match] = np.full(len(ranks), index[game["winner"]])
            continue
        left, right = (np.full(len(ranks), index[team]) if link is None else winners[link]
                       for team,link in game["participants"])
        values = scores[game["week"]]
        a, b = values[trials,left], values[trials,right]
        winners[match] = np.where((a > b) | ((a == b) & (ranks[trials,left] < ranks[trials,right])), left, right)
    return winners[bracket["final"]]


def qualification_locks(ids, settled, remaining, size, divisions):
    """Conservative record-only bounds. Equal records leave tiebreaks open."""
    locked = {}
    maximum = settled + 2 * remaining
    reserved = len(set(divisions.values())) if divisions else 0
    for i, roster in enumerate(ids):
        peers = [j for j, other in enumerate(ids) if j != i and divisions
                 and divisions[other] == divisions[roster]]
        if divisions and all(settled[i] > maximum[j] for j in peers):
            locked[roster] = True
        elif sum(maximum[j] >= settled[i] for j in range(len(ids)) if j != i) < size - reserved:
            locked[roster] = True
        elif (not divisions or any(settled[j] > maximum[i] for j in peers)) and (
            size == reserved or sum(settled > maximum[i]) >= size
        ):
            locked[roster] = False
    return locked


def simulate(league, context, trials, seed, bracket, *, include_trials=False):
    teams = sorted(league["teams"], key=lambda team: team["id"])
    ids = [team["id"] for team in teams]
    wins = np.zeros((trials, len(ids)), dtype=np.int16)
    losses = np.zeros_like(wins)
    ties = np.zeros_like(wins)
    points = np.zeros(wins.shape)
    against = np.zeros_like(points)
    size = context["playoff_size"]
    rules = context.get("playoff_rules", {})
    imported_mode = rules.get("mode")
    mode = imported_mode or (bracket if bracket in ("fixed", "reseed") else None)
    running = context.get("running_bracket") if mode == "fixed" else None
    weeks = context["regular"]
    future = sorted(set(weeks) - set(context["completed"]))
    if (mode is None or rules.get("qualification_reason") or size not in (2, 4, 6, 8) or size > len(ids)
            or not context.get("single_week_playoffs", True)):
        playoff_weeks = []
        running = None
    elif running:
        playoff_weeks = sorted({game["week"] for game in running["games"].values() if game["winner"] is None})
        if any(week not in context["nfl"] for week in playoff_weeks):
            playoff_weeks = []
            running = None
    else:
        rounds = {2: 1, 4: 2, 6: 3, 8: 3}[size]
        playoff_weeks = list(range(context["playoff_start"], context["playoff_start"] + rounds))
        if (playoff_weeks[0] <= context["observed_through"]
                or any(week not in context["nfl"] for week in playoff_weeks)):
            playoff_weeks = []

    profiles = context["profiles"]
    keys = sorted(profiles)
    columns = {key: index for index, key in enumerate(keys)}
    rng = np.random.default_rng(seed)
    week_scores = {}
    vacancy_counts = Counter()
    unknown_counts = Counter()
    for week in future + playoff_weeks:
        scores = np.zeros_like(points)
        injuries = context["injuries"].get(week, {})
        active_teams = context["nfl"][week]
        # Keep the asset/week draw order fixed across roster scenarios.
        draws = rng.standard_normal((trials, len(keys)))
        availability_draws = rng.random((trials, len(keys)))
        for i, team in enumerate(teams):
            starters = lineup(team["members"], context["slots"], profiles, active_teams, injuries)
            vacancy_counts[ids[i]] += len(context["slots"]) - len(starters)
            for key in starters:
                risk = profiles[key]
                j = columns[key]
                unknown_counts[ids[i]] += key not in injuries
                # Unknown reports retain explicit availability uncertainty.
                sample = np.round(risk["expected"] + risk["volatility"] * draws[:, j], 2)
                scores[:, i] += sample * (availability_draws[:, j] < availability(injuries.get(key)))
        week_scores[week] = np.round(scores, 2)

    index = {rid: i for i, rid in enumerate(ids)}
    settled = np.zeros(len(ids), dtype=int)
    median_game = context.get("median_game")
    for week, games in sorted(weeks.items()):
        week_points = np.zeros_like(points)
        for a, b, actual_a, actual_b in games:
            i, j = index[a], index[b]
            if week in context["completed"]:
                sa, sb = actual_a, actual_b
                result = 2 if sa > sb else 0 if sa < sb else 1
                settled[i] += result
                settled[j] += 2 - result
            else:
                sa, sb = week_scores[week][:, i], week_scores[week][:, j]
            wins[:, i] += sa > sb
            losses[:, i] += sa < sb
            wins[:, j] += sa < sb
            losses[:, j] += sa > sb
            ties[:, i] += sa == sb
            ties[:, j] += sa == sb
            week_points[:, i] = sa
            week_points[:, j] = sb
            against[:, i] += sb
            against[:, j] += sa
        points += week_points
        if median_game:
            median = np.median(week_points, axis=1, keepdims=True)
            wins += week_points > median
            losses += week_points < median
            ties += week_points == median
            if week in context["completed"]:
                settled += 2 * (week_points[0] > median[0]) + (week_points[0] == median[0])
    # An unresolved exact standings tie is randomized with a reproducible draw.
    tiebreaks = np.random.default_rng(np.random.SeedSequence([seed, 1])).random(wins.shape)
    seeds = np.lexsort((tiebreaks, -np.round(against, 2),
                        -np.round(points, 2), -(2*wins+ties)), axis=1)
    divisions = context.get("divisions")
    if divisions:
        membership = np.array([divisions[rid] for rid in ids])
        ordered_divisions = membership[seeds]
        priority = np.ones(seeds.shape, dtype=np.uint8)
        for division in sorted(set(divisions.values())):
            first = np.argmax(ordered_divisions == division, axis=1)
            priority[np.arange(trials), first] = 0
        seeds = np.take_along_axis(seeds, np.argsort(priority, axis=1, kind="stable"), axis=1)
    ranks = seeds.argsort(axis=1) + 1
    champions = (continue_bracket(running, index, ranks, week_scores) if running else
                 playoff(seeds, [week_scores[w] for w in playoff_weeks], size, mode == "reseed") if playoff_weeks else None)
    actual = context.get("actual_playoffs")
    if actual:
        champions = np.full(trials, index[actual["champion"]])
    observed = (actual or running or {}).get("qualified") or context.get("observed_qualifiers")
    qualification_reason = rules.get("qualification_reason")
    if not 2 <= size <= len(ids):
        qualification_reason = qualification_reason or "Unsupported playoff field size."
    if context["observed_through"] >= context["playoff_start"] and not observed:
        qualification_reason = qualification_reason or "The observed playoff field is unavailable."
    qualification_reason = None if observed else qualification_reason
    locks = ({rid: rid in observed for rid in ids} if observed else
             qualification_locks(ids, settled, len(future) * (2 if median_game else 1), size, divisions)
             if not qualification_reason else {})
    qualified = (np.broadcast_to([rid in observed for rid in ids], ranks.shape)
                 if observed else ranks <= size if not qualification_reason else None)
    championship_reason = None
    if champions is None:
        if not context.get("single_week_playoffs", True):
            championship_reason = "Sleeper did not confirm supported one-week playoff rounds."
        elif mode is None:
            championship_reason = "Sleeper playoff seeding mode could not be resolved."
        elif size not in (2, 4, 6, 8):
            championship_reason = "The championship simulator does not support this playoff field size."
        else:
            championship_reason = "Championship requires supported bracket rules and a complete future or observed bracket schedule."
    team_rows = []
    for i, team in enumerate(teams):
        records = Counter(zip(wins[:, i].tolist(), losses[:, i].tolist(), ties[:, i].tolist()))
        seed_counts = np.bincount(ranks[:, i], minlength=len(ids)+1)
        team_rows.append({
            "team_id": ids[i], "name": team["name"], "expected_wins": float(wins[:, i].mean()),
            "expected_points": float(points[:, i].mean()),
            "record_distribution": [{"wins": w, "losses": l, "ties": t, "probability": n/trials}
                                    for (w, l, t), n in sorted(records.items())],
            "seed_distribution": (seed_counts[1:]/trials).tolist(),
            "playoffs": ({"probability": float(locks[ids[i]]), "sampling_interval": None} if ids[i] in locks else
                         summarize_probability(int(qualified[:,i].sum()), trials) if qualified is not None else None),
            "championship": ({"probability": float(champions[0] == i), "sampling_interval": None} if actual else
                              summarize_probability(int(np.sum(champions == i)), trials) if champions is not None else None),
            "vacant_slot_weeks": vacancy_counts[ids[i]], "unknown_availability_starter_weeks": unknown_counts[ids[i]],
            "active_assets_without_weekly_projection": sum(
                member["asset_id"] not in profiles
                for member in team["members"] if member["status"] not in ("IR", "Taxi")),
        })
    result = {
        "teams": team_rows, "trial_count": trials, "seed": seed, "as_of": datetime.now(timezone.utc).isoformat(),
        "projection_coverage_complete": not any(row["active_assets_without_weekly_projection"] for row in team_rows),
        "completed_weeks": sorted(context["completed"]), "remaining_weeks": future,
        "playoff_weeks": playoff_weeks, "playoff_size": size,
        "playoff_source": ("observed Sleeper bracket" if actual else "in-progress Sleeper bracket" if running else
                           ("Sleeper league settings" if imported_mode else "confirmed scenario") if playoff_weeks else None),
        "playoff_limitation": championship_reason, "qualification_limitation": qualification_reason,
        "championship_limitation": championship_reason, "playoff_rules": dict(rules, effective_mode=mode),
        "assumptions": [
            "Prospective lineup maximizes expected points among available eligible starters. Future scratches score zero.",
            "Independent normal scores and availability draws. Weekly residual correlation has not been validated.",
            "Seed order uses record, points for, then higher points against. Exact ties use a seeded random draw.",
            "Confirmed playoff scenarios use one-week matchups and higher seed wins tied playoff scores.",
            "Wilson intervals describe Monte Carlo sampling error only.",
        ] + (["League settings award a second weekly result against the league median."] if context.get("median_game") else [])
          + (["Division winners take the top seeds, ordered by standings tiebreakers."] if divisions else []),
    }
    if include_trials:
        result["_samples"] = {
            rid: {"expected_wins": wins[:, i], "playoffs": qualified[:, i] if qualified is not None else None,
                  "championship": champions == i if champions is not None else None}
            for i, rid in enumerate(ids)
        }
    return result
