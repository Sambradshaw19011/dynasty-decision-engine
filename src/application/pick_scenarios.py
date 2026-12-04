"""Transparent rookie-pick scenarios on the existing player trade scale."""
from .data import DataError


def pick_curve(year, round_number, teams, base_year, anchor, discount):
    if not 2 <= teams <= 32 or not 1 <= round_number <= 8 or not base_year < year <= base_year+3:
        raise DataError("This draft format or year is outside the heuristic window", 422, "unsupported_draft")
    base = .50 * .55 ** (round_number-1) * discount ** (year-base_year)
    return [anchor * base * (1 - .4*i/(teams-1)) for i in range(teams)]


def heuristic_picks(snapshot):
    profile = snapshot["profile"]
    discount = float((profile.get("assumptions") or {}).get("discount", .85))
    if not 0 < discount <= 1:
        raise DataError("The publication has an invalid discount", 422, "unsupported_draft")
    rows = {}
    teams, base, anchor = profile["teams"], profile["season_id"], profile["anchor"]
    for sample in snapshot["picks"].values():
        year, round_number, slot, estimate = (sample[k] for k in ("draft_year", "round_number", "slot", "estimate"))
        curve = pick_curve(year, round_number, teams, base, anchor, discount)
        support = sample["slot_distribution"]
        if isinstance(support, dict):
            support = [{"slot": int(key), "weight": value} for key, value in support.items()]
        # Use the published scenario's support; probabilities remain uniform within each tier.
        slots = [slot] if slot else [int(item["slot"] if isinstance(item, dict) else item) for item in support]
        if not slots or any(not 1 <= s <= teams for s in slots):
            continue
        values = [curve[s-1] for s in slots]
        raw = sum(values)/len(values)
        rows[sample["id"]] = dict(sample, raw_value=raw, trade_value=100*raw/anchor, expected_points=None,
                                  method="heuristic rookie slot curve", method_version="heuristic-v1",
                                  sample_count=0, value_range=[100*min(values)/anchor, 100*max(values)/anchor],
                                  discount=discount)
    return dict(snapshot, picks=rows)


def reprice_owned_picks(league, snapshot):
    if not league:
        return league
    priced = snapshot["picks"]
    return dict(league, teams=[
        dict(team, picks=[
            dict(pick, trade_value=priced.get(pick["valuation_id"], {}).get("trade_value"))
            for pick in team["picks"]
        ]) for team in league["teams"]
    ])
