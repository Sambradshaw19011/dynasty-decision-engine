"""Lineup optimization and comparable player/pick trade evaluation."""
from datetime import date
from math import isfinite

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.ml.valuation import LEAGUE_SLOTS,SPECIAL_SLOTS
from .data import DataError, POSITIONS

SLOTS = {**LEAGUE_SLOTS,**SPECIAL_SLOTS}

def projected_ppg(projection):
    """Use only an explicit published rate or a matching projection denominator."""
    rate = projection.get("projected_points_per_game")
    if rate is not None and isfinite(rate):
        return float(rate)
    points, games = projection.get("projected_points"), projection.get("projected_games")
    if points is not None and games is not None and isfinite(points) and isfinite(games) and games > 0:
        return float(points / games)
    return None


def optimize(assets, slots, horizon):
    slots=[slot for slot in slots if slot in SLOTS]
    assets=sorted({a["asset_id"]:a for a in assets}.values(),key=lambda a:a["asset_id"])
    if not slots:
        return {"points":0.,"starters":[],"filled":0,"slots":0}
    costs=np.full((len(slots),len(assets)+len(slots)),1e9)
    for idx,slot in enumerate(slots):
        for col,asset in enumerate(assets):
            forecast=asset["projections"][horizon]["projected_points"]
            if asset["position"] in SLOTS[slot] and forecast is not None:
                costs[idx,col]=-float(forecast)
        # Fill a valid zero-point player before an empty slot.
        costs[idx,len(assets)+idx]=1e-8
    row,col=linear_sum_assignment(costs)
    starters=[]
    for idx,chosen in zip(row,col):
        player=assets[chosen] if chosen<len(assets) else None
        starters.append({"slot":slots[idx],"asset_id":player["asset_id"] if player else None,
                         "name":player["name"] if player else None,"points":float(-costs[idx,chosen]) if player else None,
                         "points_per_game":projected_ppg(player["projections"][horizon]) if player else None})
    return {"points":sum(s["points"] for s in starters if s["points"] is not None),"starters":starters,
            "filled":sum(s["asset_id"] is not None for s in starters),"slots":len(slots)}


def roster_report(team,snapshot):
    assets=snapshot["assets"]; profile=snapshot["profile"]
    known={}
    active={}
    for member in team["members"]:
        asset=assets.get(member["asset_id"])
        if asset and asset["trade_eligible"]:
            known[asset["asset_id"]]=asset
            if member["status"] not in ("IR","Taxi"):
                active[asset["asset_id"]]=asset
    horizon=[dict(optimize(list(active.values()),profile["slots"],h),horizon=h,year=profile["season_id"]+h)
             for h in range(4)]
    active_members=[member for member in team["members"] if member["status"] not in ("IR","Taxi")]
    for h,detail in enumerate(horizon):
        missing=sum(member["asset_id"] not in active
                    or active[member["asset_id"]]["projections"][h]["projected_points"] is None
                    for member in active_members)
        detail["missing_projections"]=missing
        detail["complete"]=not missing and detail["filled"]==detail["slots"]
    depth=[]
    for pos in POSITIONS:
        group=[a for a in active.values() if a["position"]==pos]
        required=profile["slots"].count(pos)
        gaps=[]
        for h in range(4):
            projection=[a["projections"][h] for a in group]
            replacement=next((a["projections"][h]["replacement_points"] for a in assets.values()
                              if a["position"]==pos and a["trade_eligible"]),None)
            best=max((r["projected_points"] for r in projection if r["projected_points"] is not None),default=None)
            gaps.append(best-replacement if best is not None and replacement is not None else None)
        identified=sum(member["position"]==pos for member in active_members)
        depth.append(dict(position=pos,active=identified,projected=len(group),required=required,
                          need=identified<required,replacement_gaps=gaps))
    ages=[]
    asof=date(profile["season_id"],9,1)
    for member in team["members"]:
        asset=known.get(member["asset_id"],{})
        birth_date=member.get("birth_date") or asset.get("birth_date")
        if member["position"]!="D/ST" and birth_date:
            try:
                born=date.fromisoformat(birth_date)
            except ValueError:
                continue
            ages.append(asof.year-born.year-((asof.month,asof.day)<(born.month,born.day)))
    priced_picks=[p["trade_value"] for p in team["picks"] if p["trade_value"] is not None]
    return {"team_id":team["id"],"name":team["name"],
            "roster_value":sum(a["trade_value"] for a in known.values()) if known else None,
            "priced_assets":len(known),"unpriced_assets":sum(m["mapping"]!="priced" for m in team["members"]),
            "draft_value":sum(priced_picks) if priced_picks else None,"unpriced_picks":len(team["picks"])-len(priced_picks),
            "horizons":horizon,"depth":depth,"age_distribution":{key:sum(lo<=a<hi for a in ages)
                for key,lo,hi in [("Under 25",0,25),("25–28",25,29),("29–32",29,33),("33+",33,100)]}}


def analyze_league(league,snapshot):
    if not league["compatible"]:
        return {"status":"incompatible","differences":league["differences"],"teams":[]}
    reports=[roster_report(team,snapshot) for team in league["teams"]]
    for report in reports:
        for h,detail in enumerate(report["horizons"]):
            complete=[r["horizons"][h] for r in reports
                      if r["horizons"][h]["slots"] and r["horizons"][h]["filled"]==r["horizons"][h]["slots"]]
            detail["league_rank"]=(1+sum(other["points"]>detail["points"] for other in complete)
                if detail["slots"] and detail["filled"]==detail["slots"] else None)
            detail["ranked_teams"]=len(complete)
    return {"status":"ready","teams":reports}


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


def evaluate_trade(request,snapshot,league=None, *, roster_scenarios=None):
    profile=snapshot["profile"]
    if request.player_run_id!=profile["player_run_id"] or request.scoring_settings_id!=profile["scoring_settings_id"]:
        raise DataError("The player publication changed. Refresh before comparing.",409,"stale_publication")
    keys=set()
    generic_picks={}
    payload=[]
    if league and not league["compatible"]:
        raise DataError("The league profile differs from the publication",422,"incompatible")
    if league and request.roster_a==request.roster_b:
        raise DataError("Choose two different rosters",422,"self_trade")
    teams={team["id"]:team for team in league["teams"]} if league else {}
    if league and (request.roster_a not in teams or request.roster_b not in teams):
        raise DataError("Roster not found in the selected league",404,"roster_not_found")
    for roster,legs in [(request.roster_a,request.side_a),(request.roster_b,request.side_b)]:
        team=teams.get(roster)
        side=[]
        for leg in legs:
            if leg.scenario and (not team or leg.kind!="pick"):
                raise DataError("Pick scenarios only apply to an owned pick with an unknown slot",422,"invalid_scenario")
            if leg.kind=="asset":
                row=snapshot["assets"].get(leg.id)
                if not row or not row["trade_eligible"]:
                    raise DataError("An asset is unpriced or ineligible",422,"unpriced_leg")
                member=next((m for m in team["members"] if m["asset_id"]==leg.id),None) if team else None
                if team and not member:
                    raise DataError("That roster does not own the asset",422,"ownership")
                item={"kind":"asset","identity":leg.id,"name":row["name"],"raw_value":row["value"],
                      "trade_value":row["trade_value"],"member":member}
            else:
                if request.pick_run_id!=profile["pick_run_id"] or profile["pick_status"]!="current":
                    raise DataError("Pick values are stale or unavailable",409,"stale_picks")
                owned=next((p for p in team["picks"] if p["id"]==leg.id),None) if team else None
                if team and not owned:
                    raise DataError("That roster does not own this pick",422,"ownership")
                valuation_id=owned["valuation_id"] if owned else leg.id
                if owned and leg.scenario:
                    if owned["slot"] is not None:
                        raise DataError("This pick already has a verified slot",422,"invalid_scenario")
                    valuation_id=f"{owned['year']}-{owned['round']}-0-{leg.scenario}"
                row=snapshot["picks"].get(valuation_id)
                if not row:
                    raise DataError("The pick is outside the priced calendar",422,"unpriced_leg")
                if owned and leg.scenario:
                    owned=dict(owned,valuation_id=valuation_id,trade_value=row["trade_value"])
                if not team:
                    group=(row["draft_year"],row["round_number"])
                    if group in generic_picks and (generic_picks[group] or not row["slot"]):
                        raise DataError("Overlapping pick estimates could represent the same selection",422,"duplicate_leg")
                    generic_picks[group]=not row["slot"]
                item={"kind":"pick","identity":leg.id,"name":f"{row['draft_year']} R{row['round_number']} "+
                      (str(row["slot"]).zfill(2) if row["slot"] else row["estimate"]),
                      "raw_value":row["raw_value"],"trade_value":row["trade_value"],"pick":owned,
                      "valuation_method":row["method"],"slot_value_range":row.get("value_range")}
            key=(item["kind"],item["identity"])
            if key in keys:
                raise DataError("An asset or pick is listed more than once",422,"duplicate_leg")
            keys.add(key)
            side.append(item)
        payload.append(side)
    totals=[sum(item["raw_value"] for item in side)*100/profile["anchor"] for side in payload]
    difference=totals[0]-totals[1]
    imbalance=abs(difference)/max(totals) if max(totals)>0 else 0.
    result={"side_a_value":totals[0],"side_b_value":totals[1],"difference":difference,
            "absolute_difference":abs(difference),"imbalance":imbalance,"fairness_band":request.fairness_band,
            "assessment":"Within selected value band" if max(totals)>0 and imbalance<=request.fairness_band
                         else "Value imbalance" if max(totals)>0 else "No positive model value",
            "explanation":"Values add on one published scale. Starter impact and future draft capital are separate.",
            "legs":[[{k:v for k,v in item.items() if k not in ("member","pick")} for item in side] for side in payload]}
    if league:
        changes=[]
        for rid,outgoing,incoming in [(request.roster_a,payload[0],payload[1]),(request.roster_b,payload[1],payload[0])]:
            scenario_picks={item["identity"]:item["pick"] for item in outgoing if item["kind"]=="pick"}
            before=dict(teams[rid], picks=[scenario_picks.get(pick["id"],pick) for pick in teams[rid]["picks"]])
            legs = lambda items: [(item["kind"], item["identity"], item["raw_value"]) for item in items]
            other = teams[request.roster_b if rid == request.roster_a else request.roster_a]
            after = exchange(before, legs(outgoing), legs(incoming), other)
            incoming_picks={item["identity"]:item["pick"] for item in incoming if item["kind"]=="pick"}
            after["picks"]=[dict(pick, trade_value=incoming_picks[pick["id"]]["trade_value"],
                                  valuation_id=incoming_picks[pick["id"]]["valuation_id"])
                            if pick["id"] in incoming_picks else pick for pick in after["picks"]]
            if roster_scenarios is not None:
                roster_scenarios[rid] = after
            old,new=roster_report(before,snapshot),roster_report(after,snapshot)
            deltas=[a["points"]-b["points"] if a["complete"] and b["complete"] else None
                    for a,b in zip(new["horizons"],old["horizons"])]
            changes.append({"before":old,"after":new,"starter_deltas":deltas,
                "context":"Starter production comparison has incomplete coverage" if deltas[0] is None else
                 "Improves projected immediate starters" if deltas[0]>0 else
                 "Adds modeled draft capital" if not (new["unpriced_picks"] or old["unpriced_picks"]
                    or league["unknown_pick_ownership"]) and (new["draft_value"] or 0)>(old["draft_value"] or 0)
                 else "Review depth and future starter changes"})
        result["teams"]=changes
    return result
