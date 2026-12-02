"""Transparent multi-horizon production-to-value conversion.

Values are projected points above positional replacement, not market prices.
"""
import numpy as np
import pandas as pd

def value_players(projections, replacement_ranks, discount=0.85):
    required={"player_id","model_position","horizon","projected_points","lower","upper"}
    if not required.issubset(projections): raise ValueError("Missing projection fields")
    if not 0<discount<=1: raise ValueError("Invalid discount")
    if projections.duplicated(["player_id","horizon"]).any(): raise ValueError("Duplicate projection")
    counts=projections.groupby("player_id").horizon.nunique()
    if (counts != 3).any(): raise ValueError("All three projection horizons required for each player")
    if projections.groupby("player_id").model_position.nunique().gt(1).any():
        raise ValueError("Conflicting player positions across horizons")
    if ((projections.lower > projections.projected_points) |
        (projections.projected_points > projections.upper)).any():
        raise ValueError("Invalid prediction interval ordering")
    if not projections.horizon.isin([1,2,3]).all(): raise ValueError("Invalid horizon")
    if not np.isfinite(projections[["projected_points","lower","upper"]]).all().all(): raise ValueError("Nonfinite projection")
    p=projections.copy()
    p["replacement_points"]=0.0
    for (pos,h),g in p.groupby(["model_position","horizon"]):
        rank=int(replacement_ranks[pos])
        if rank<1 or len(g)<rank: raise ValueError(f"Insufficient replacement cohort: {pos}/{h}")
        p.loc[g.index,"replacement_points"]=g.projected_points.nlargest(rank).iloc[-1]
    for source,dest in [("projected_points","value"),("lower","downside_value"),("upper","upside_value")]:
        p[dest]=(p[source]-p.replacement_points).clip(lower=0)*discount**(p.horizon-1)
    result=p.groupby(["player_id","model_position"],as_index=False)[["value","downside_value","upside_value"]].sum()
    maximum=result.value.max()
    result["value_100"]=100*result.value/maximum if maximum>0 else 0.
    return result,p


LEAGUE_SLOTS = {
    "QB": {"QB"},
    "RB": {"RB"},
    "WR": {"WR"},
    "TE": {"TE"},
    "FLEX": {"RB", "WR", "TE"},
    "SUPER_FLEX": {"QB", "RB", "WR", "TE"},
    "REC_FLEX": {"WR", "TE"},
    "WRRB_FLEX": {"WR", "RB"},
}
SPECIAL_SLOTS = {"K": {"K"}, "D/ST": {"D/ST"}}
POSITION_ALIASES = {"DEF": "D/ST", "DST": "D/ST", "D/ST": "D/ST"}
OTHER_SLOTS = {"BN", "IR", "TAXI", "K", "DEF", "DL", "LB", "DB", "IDP_FLEX"}


def value_weekly_players(projections, teams, roster_positions, discount=0.85, *, expanded=False):
    """Allocate league starters and value points above the best unassigned player."""
    from scipy.optimize import linear_sum_assignment

    keys = ["player_id", "position"]
    if not isinstance(teams, int) or teams < 1 or not 0 < discount <= 1:
        raise ValueError("Invalid valuation configuration")
    lineup = LEAGUE_SLOTS
    if expanded:
        roster_positions = [POSITION_ALIASES.get(slot, slot) for slot in roster_positions]
        projections = projections.assign(position=projections.position.replace(POSITION_ALIASES))
        lineup = {**LEAGUE_SLOTS, **SPECIAL_SLOTS}
    if set(roster_positions) - lineup.keys() - OTHER_SLOTS:
        raise ValueError("Unknown lineup slot")
    slots = [lineup[slot] for slot in roster_positions if slot in lineup] * teams
    eligible_positions = set().union(*slots)
    if not slots:
        raise ValueError("No eligible starting slots")
    horizons = {0, 1, 2, 3}
    if (projections.empty or projections.duplicated(["player_id", "horizon"]).any()
            or set(projections.horizon) != horizons
            or not projections.groupby("player_id").horizon.nunique().eq(len(horizons)).all()
            or not projections.groupby("player_id").position.nunique().eq(1).all()
            or not np.isfinite(projections.projected_points).all()):
        raise ValueError("Invalid projection population")
    values = []
    for horizon, players in projections.groupby("horizon"):
        players = players.sort_values("player_id").copy()
        points = players.projected_points.to_numpy()
        eligible = np.array([players.position.isin(slot).to_numpy() for slot in slots])
        costs = np.where(eligible, -points, np.inf)
        if len(players) < len(slots):
            raise ValueError("Insufficient players for league lineup")
        _, assigned = linear_sum_assignment(costs)
        available = players.iloc[np.setdiff1d(np.arange(len(players)), assigned)]
        replacement = available.groupby("position").projected_points.max()
        players["replacement_points"] = players.position.map(replacement)
        players["trade_eligible"] = players.position.isin(eligible_positions) if expanded else True
        players.loc[~players.trade_eligible, "replacement_points"] = np.nan
        if players.loc[players.trade_eligible, "replacement_points"].isna().any():
            raise ValueError("Missing unassigned positional replacement players")
        players["value"] = (players.projected_points - players.replacement_points).clip(lower=0).fillna(0) * discount**horizon
        values.append(players)
    detail = pd.concat(values, ignore_index=True)
    result = detail.groupby(keys + ["trade_eligible"], as_index=False).value.sum()
    result = result.sort_values(["value", "player_id"], ascending=[False, True]).reset_index(drop=True)
    result["overall_rank"] = pd.Series(pd.NA, index=result.index, dtype="Int64")
    result.loc[result.trade_eligible, "overall_rank"] = np.arange(1, result.trade_eligible.sum() + 1)
    result["position_rank"] = result.groupby("position").cumcount() + 1
    maximum = result.value.max()
    result["trade_value"] = 100 * result.value / maximum if maximum > 0 else 0.0
    return result, detail
