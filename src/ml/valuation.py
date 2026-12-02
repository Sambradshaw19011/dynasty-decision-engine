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
