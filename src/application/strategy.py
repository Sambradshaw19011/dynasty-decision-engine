"""Versioned, provisional dynasty strategy policy shared by all consumers."""
from statistics import mean

from .analysis import analyze_league

VERSION = "competitiveness-v1"
MIN_COVERAGE = .60
CURRENT_WEIGHTS = {"starter_strength": .35, "playoff_odds": .25, "championship_odds": .20,
                   "positional_depth": .15, "lineup_completeness": .05}
FUTURE_WEIGHTS = {"next_season_strength": .35, "year_two_strength": .25, "year_three_strength": .15,
                  "draft_capital": .15, "long_term_depth": .10}


def relative(value, cohort):
    if value is None or len(cohort) < 2:
        return None
    peers = len(cohort) - 1
    return (sum(other < value for other in cohort) + .5 * (cohort.count(value) - 1)) / peers


def score_axis(weights, values, has_lineup, unavailable=None):
    coverage = sum(weight for key, weight in weights.items() if values[key] is not None)
    eligible = not unavailable and has_lineup and coverage >= MIN_COVERAGE - 1e-9
    factors = {key: {"weight": weight, "value": values[key],
                     "contribution": weight * values[key] / coverage if eligible and values[key] is not None else None}
               for key, weight in weights.items()}
    return {"score": sum(factor["contribution"] or 0 for factor in factors.values()) if eligible else None,
            "coverage": coverage, "factors": factors,
            "missing": [key for key in weights if values[key] is None],
            "limitation": unavailable or (None if eligible else "Requires covered lineup strength and at least 60% factor coverage.")}


def classify(current, future, eliminated=False, *, contender=.65, rebuild=.25):
    if future is None:
        return "insufficient coverage"
    if current is None:
        return "middle / retool" if future >= contender else "insufficient coverage"
    if current >= contender and not eliminated:
        return "contender" if future >= contender else "contender — win now"
    return "rebuilder" if current <= rebuild and future <= rebuild else "middle / retool"


def strategy(league, snapshot, simulation=None, profiles=None, *, contender=.65, rebuild=.25, report=None):
    report = analyze_league(league, snapshot) if report is None else report
    rows = report["teams"]
    odds = {row["team_id"]: row for row in (simulation or {}).get("teams", [])}
    members = {team["id"]: team["members"] for team in league["teams"]}
    rank_values = [[row["horizons"][h]["points"] for row in rows
                    if row["horizons"][h]["league_rank"] is not None] for h in range(4)]

    def covered_depth(row, h):
        gaps = [position["replacement_gaps"][h] for position in row["depth"]]
        known = [gap for gap in gaps if gap is not None]
        return sum(max(0, gap) for gap in known) if known else None

    depth = [[covered_depth(row, h) for h in range(4)] for row in rows]
    draft = [None if league["unknown_pick_ownership"] or row["unpriced_picks"] else row["draft_value"] or 0
             for row in rows]
    long_depth = [mean(gaps[1:]) if all(gap is not None for gap in gaps[1:]) else None for gaps in depth]
    known = lambda values: [value for value in values if value is not None]
    postseason = simulation is not None and not simulation["remaining_weeks"]
    offseason = league.get("season_status") in ("complete", "pre_draft", "drafting")
    current_weights = CURRENT_WEIGHTS
    if not simulation:
        available_weights = {key:weight for key,weight in CURRENT_WEIGHTS.items()
                             if key not in ("playoff_odds", "championship_odds")}
        current_weights = {key:weight/sum(available_weights.values()) for key,weight in available_weights.items()}
    for i, team in enumerate(rows):
        lineup = team["horizons"]
        strength = [relative(line["points"], rank_values[h]) if line["league_rank"] is not None else None
                    for h, line in enumerate(lineup)]
        result = odds.get(team["team_id"], {})
        qualification = (result.get("playoffs") or {}).get("probability")
        championship = (result.get("championship") or {}).get("probability")
        current = score_axis(current_weights, {
            "starter_strength": strength[0], "playoff_odds": qualification, "championship_odds": championship,
            "positional_depth": relative(depth[i][0], known([gaps[0] for gaps in depth])),
            "lineup_completeness": lineup[0]["filled"] / max(1, lineup[0]["slots"]),
        }, strength[0] is not None,
            "Current score unavailable outside the remaining regular season." if postseason or offseason else None)
        future = score_axis(FUTURE_WEIGHTS, {
            "next_season_strength": strength[1], "year_two_strength": strength[2], "year_three_strength": strength[3],
            "draft_capital": relative(draft[i], known(draft)), "long_term_depth": relative(long_depth[i], known(long_depth)),
        }, strength[1] is not None)
        playoff = result.get("playoffs") or {}
        eliminated = qualification == 0 and playoff.get("sampling_interval") is None
        c, f = current["score"], future["score"]
        classification = classify(c, f, eliminated, contender=contender, rebuild=rebuild)
        directions = {
            "contender": "Prioritize starter upgrades while preserving future strength.",
            "contender — win now": "Prioritize near-term starter upgrades and maintain injury depth.",
            "rebuilder": "Prioritize future production and draft assets.",
            "middle / retool": "Target thin positions while preserving future flexibility.",
            "insufficient coverage": "Review missing roster or projection data before choosing a direction.",
        }
        reasons = [f"{name} score {axis['score']:.0%} with {axis['coverage']:.0%} factor coverage"
                   if axis["score"] is not None else f"{name}: {axis['limitation']}"
                   for name, axis in (("Current", current), ("Future", future))]
        if not simulation:
            reasons.append("Classification uses roster data. Run a simulation to include playoff odds.")
        if team["unpriced_assets"]:
            count = team["unpriced_assets"]
            reasons.append(f"{count} roster asset{' has' if count == 1 else 's have'} no modeled trade value.")
        if eliminated:
            reasons.append("The team is mathematically eliminated or absent from Sleeper’s observed field.")
        risk = [profiles[m["asset_id"]] for m in members[team["team_id"]]
                if profiles and m["asset_id"] in profiles and m["status"] not in ("IR", "Taxi")]
        team.update(classification=classification, score=c, current=current, future=future,
                    confidence="covered" if simulation and not team["unpriced_assets"] and c is not None and f is not None
                    and not current["missing"] and not future["missing"]
                    else "provisional" if classification != "insufficient coverage" else "limited",
                    reasons=reasons, direction=directions[classification], strategy_version=VERSION,
                    projected_weekly_volatility=float(mean([r["volatility"] for r in risk])) if risk else None,
                    risk_sample=len(risk))
    return report


def strategy_summary(row):
    return {key: row[key] for key in ("classification", "current", "future", "confidence")}
