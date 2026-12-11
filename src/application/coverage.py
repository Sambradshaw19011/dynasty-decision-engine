"""Validate and resolve roster coverage on a pinned player publication."""
from math import isfinite
from uuid import NAMESPACE_URL, uuid5

from .data import CUT_RETURN_METHOD, DataError, POSITIONS, team_code


def finite(value):
    return type(value) in (int, float) and isfinite(value)


def draft_band(round_number):
    if type(round_number) is int and 1 <= round_number <= 7:
        return "early_draft" if round_number <= 2 else "middle_draft" if round_number <= 4 else "late_draft"
    return None


def covered(asset):
    if not asset or not asset.get("asset_id") or asset.get("position") not in POSITIONS:
        return False
    forecasts = asset.get("projections") or []
    return (bool(asset.get("trade_eligible")) and finite(asset.get("value"))
            and finite(asset.get("trade_value")) and len(forecasts) == 4
            and {row.get("horizon") for row in forecasts} == {0, 1, 2, 3}
            and all(row.get("asset_id") == asset["asset_id"] and row.get("model_version")
                    and finite(row.get("projected_points")) and finite(row.get("replacement_points"))
                    for row in forecasts))


def rank_assets(assets):
    position_ranks = {}
    ranked = sorted((row for row in assets.values() if row["trade_eligible"]),
                    key=lambda row: (-row["value"],row["overall_rank"] or float("inf"),row["asset_id"]))
    for overall,row in enumerate(ranked,1):
        pos = row["position"]
        position_ranks[pos] = position_ranks.get(pos,0) + 1
        assets[row["asset_id"]] = dict(row,overall_rank=overall,position_rank=position_ranks[pos])


def cohort_asset(profile, evidence, asset_id, player_id, name, birth_date):
    scenario = evidence.get("scenario") or {}
    price = scenario.get("expected_trade_scale_value")
    points = scenario.get("projected_points") or []
    levels = scenario.get("replacement_points") or []
    if (scenario.get("method") != CUT_RETURN_METHOD or not finite(price)
            or len(points) != 4 or len(levels) != 4 or not all(map(finite, [*points,*levels]))):
        return None
    return dict(asset_id=asset_id,player_id=player_id,team_id=None,name=name,
        team=team_code(evidence.get("team")),birth_date=birth_date,position=evidence["position"],
        trade_eligible=True,value=price*profile["anchor"]/100,trade_value=price,
        overall_rank=None,position_rank=None,valuation_method=scenario["method"],cut_return=evidence,
        projections=[dict(asset_id=asset_id,horizon=h,model_version=scenario["method"],
            projected_points=points,replacement_points=replacement,target_season_id=profile["season_id"]+h,
            player_group="historical_player_cohort")
            for h,(points,replacement) in enumerate(zip(points,levels))])


def positional_asset(snapshot, source_id, canonical, pos, identity, name):
    profile = snapshot["profile"]
    evidence = snapshot.get("coverage_evidence") or {}
    if evidence.get("method") != CUT_RETURN_METHOD or evidence.get("status") != "ready" or any(
            evidence.get(key) != profile[key] for key in ("season_id","cutoff_week","scoring_settings_id")):
        return None
    if pos not in POSITIONS or pos == "D/ST" or not name:
        return None
    # Unknown experience is kept in the limited-history pool. Sleeper's team
    # code is a cohort hint and is never promoted to a verified NFL assignment.
    experience = identity.get("years_experience", identity.get("years_exp"))
    kind = ("limited_history" if not canonical or not isinstance(experience, int) or experience <= 0
            else "on_roster" if identity.get("team_code") else "off_roster")
    options = evidence.get("positional",{}).get(pos,{})
    band = draft_band(identity.get("draft_round")) if kind == "limited_history" else None
    template = options.get(band) or options.get(kind)
    if not template:
        return None
    if template.get("position") != pos or template.get("status") != "estimated":
        return None
    asset_id = canonical or str(uuid5(NAMESPACE_URL, f"https://api.sleeper.app/v1/players/nfl/{source_id}"))
    return cohort_asset(profile,template,asset_id,canonical,name,identity.get("birth_date"))


def validate_league(league, snapshot):
    failures = []
    seen = set()
    for team in league["teams"]:
        for member in team["members"]:
            aid = member.get("asset_id")
            row = snapshot["assets"].get(aid)
            if (member["coverage_reason"] or aid in seen or not covered(row)
                    or any(r.get("target_season_id") != snapshot["profile"]["season_id"] + r["horizon"]
                           for r in row["projections"])):
                failures.append(f'{member["source_id"]}:{member["coverage_reason"] or "invalid_projection"}')
            seen.add(aid)
    if failures:
        raise DataError("Roster projection coverage unavailable for " + ", ".join(failures),
                        503, "roster_coverage_unavailable")
