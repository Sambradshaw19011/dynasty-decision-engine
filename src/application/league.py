"""Resolve public roster and pick ownership on the published league scale."""
from collections import Counter
import logging
import re

from .coverage import covered, positional_asset, rank_assets, validate_league
from .data import DataError, POSITIONS, position, starter_slots, team_code

LOG = logging.getLogger(__name__)


def normalized_scoring(scoring):
    return {key:float(value) for key,value in scoring.items() if float(value)!=0}


def differences(league, profile):
    result=[]
    if int(league["total_rosters"])!=profile["teams"]:
        result.append("Team count differs from the published profile")
    if starter_slots(league["roster_positions"])!=profile["slots"]:
        result.append("Starter slots differ from the published profile")
    current = normalized_scoring(league.get("scoring_settings") or {})
    published = normalized_scoring(profile["scoring"])
    different=sorted(key for key in current.keys()|published.keys() if current.get(key)!=published.get(key))
    if different:
        result.append("Scoring differs: "+", ".join(different))
    return result


def import_leagues(source, username, league_id, season):
    if league_id:
        league=source.get(f"league/{league_id}")
        if league.get("sport")!="nfl":
            raise DataError("Select an NFL Sleeper league",422,"unsupported_league")
        if season is not None and str(league.get("season")) != str(season):
            raise DataError("The league ID does not belong to the requested season",422,"league_season_mismatch")
        return [{"id":league_id,"name":league.get("name"),"season":league.get("season")}]
    user=source.get(f"user/{username}")
    return [{"id":row["league_id"],"name":row.get("name"),"season":row.get("season")}
            for row in source.get(f"user/{user['user_id']}/leagues/nfl/{season}")[:100]]


def owned_picks(teams, rounds, season, trades, drafts, picks, pricing=True):
    # The next three rookie drafts form Sleeper's normal tradable window.
    keys = {(year,rnd,rid):rid for year in range(season+1,season+4)
            for rnd in range(1,rounds+1) for rid in teams}
    unresolved = set()
    for trade in trades:
        key=tuple(int(trade[name]) for name in ("season","round","roster_id"))
        owner=int(trade["owner_id"])
        if key[0]<=season or key[1]<1 or owner not in teams or key[2] not in teams:
            continue
        if key in unresolved:
            continue
        if key in keys and keys[key]!=key[2] and keys[key]!=owner:
            unresolved.add(key)
        keys[key]=owner
    orders={}
    for draft in drafts:
        year=int(draft.get("season") or 0)
        slots=draft.get("slot_to_roster_id") or {}
        if (year>season and (draft.get("settings") or {}).get("player_type")==1
                and (draft.get("status")=="complete" or draft.get("type")!="linear")):
            # Exercised selections and unsupported draft formats cannot be valued as owned linear picks.
            orders[year]={}
        elif (year>season and draft.get("type")=="linear" and draft.get("status")=="drafting"
                and (draft.get("settings") or {}).get("player_type")==1
                and len(slots)==len(teams) and {int(rid) for rid in slots.values()}==set(teams)
                and {int(slot) for slot in slots}==set(range(1,len(teams)+1))):
            orders[year]={int(rid):int(slot) for slot,rid in slots.items()}
    result={rid:[] for rid in teams}
    for (year,rnd,original),owner in sorted(keys.items()):
        if year in orders and not orders[year]:
            continue
        slot=orders.get(year,{}).get(original,0)
        estimate="exact" if slot else "round"
        value=picks.get(f"{year}-{rnd}-{slot}-{estimate}") if pricing else None
        if (year,rnd,original) in unresolved:
            continue
        result[owner].append({"id":f"{year}-{rnd}-{original}","year":year,"round":rnd,
            "original_roster_id":original,"current_roster_id":owner,"slot":slot or None,"valuation_id":value["id"] if value else None,
            "trade_value":value["trade_value"] if value else None})
    return result,len(unresolved)


def roster_layout(roster, positions, settings):
    """Build display membership and capacity without changing analytical members."""
    def ids(field):
        return list(dict.fromkeys(str(p) for p in roster.get(field) or [] if p and str(p) != "0"))

    raw_starters = roster.get("starters")
    starters = [str(p) if p and str(p) != "0" else None for p in raw_starters] if isinstance(raw_starters, list) else None
    starter_ids = {p for p in starters or [] if p is not None}
    reserve = ids("reserve")
    taxi = [p for p in ids("taxi") if p not in reserve]
    inactive = set(reserve + taxi)
    active = [p for p in dict.fromkeys(ids("players") + [p for p in starters or [] if p]) if p not in inactive]
    bench = [p for p in active if p not in starter_ids]
    start_positions = [slot for slot in positions if slot not in {"BN", "IR", "TX", "TAXI"}]
    assigned = len(starter_ids - inactive) if starters is not None and len(starters) >= len(start_positions) else None

    def capacity(key, labels):
        configured = settings.get(key)
        if type(configured) is int and configured >= 0:
            return configured
        return sum(slot in labels for slot in positions) or None

    return {
        "starting_positions": start_positions, "starters": starters, "bench": bench,
        "ir": reserve, "taxi": taxi,
        "capacity": {
            "active": {"used": len(active), "total": len(start_positions) + positions.count("BN")},
            "starting": {"used": assigned, "total": len(start_positions)},
            "bench": {"used": len(bench) if starters is not None and len(starters) == len(start_positions) else None,
                      "total": positions.count("BN")},
            "ir": {"used": len(reserve), "total": capacity("reserve_slots", {"IR"})},
            "taxi": {"used": len(taxi), "total": capacity("taxi_slots", {"TX", "TAXI"})},
        },
    }


def playoff_rules(settings, teams):
    """Normalize public Sleeper settings, keeping unknown codes explicit."""
    keys = ("playoff_seed_type", "playoff_round_type", "playoff_teams",
            "playoff_week_start", "divisions", "league_average_match", "start_week")
    fields = {key: settings.get(key) for key in keys}
    size = fields["playoff_teams"]
    divisions = fields["divisions"]
    membership = {team["division"] for team in teams}
    valid_divisions = (divisions == 0 or type(divisions) is int and
                       None not in membership and len(membership) == divisions
                       and type(size) is int and 0 < divisions <= size)
    qualification_reason = None
    if type(size) is not int or size not in (2, 4, 5, 6, 7, 8) or size > len(teams):
        qualification_reason = "Sleeper playoff field size is missing or unsupported."
    elif not valid_divisions:
        qualification_reason = "Sleeper division settings or memberships are unavailable or unsupported."
    elif fields["league_average_match"] not in (0, 1):
        qualification_reason = "Sleeper median-game setting is unavailable or unsupported."
    seed_type = fields["playoff_seed_type"]
    # Sleeper's web settings label 0 Default and 1 Re-seed.
    mode = {0: "fixed", 1: "reseed"}.get(seed_type) if type(seed_type) is int else None
    return {"source": "Sleeper league settings", "fields": fields, "mode": mode,
            "single_week": fields["playoff_round_type"] == 0,
            "qualification_reason": qualification_reason}


def league_data(source, warehouse, league_id, snapshot, *, validate=False, player_only=False):
    league=source.get(f"league/{league_id}")
    if league.get("sport")!="nfl":
        raise DataError("Select an NFL Sleeper league",422,"unsupported_league")
    raw=source.get(f"league/{league_id}/rosters")
    users={} if player_only else {u["user_id"]:u.get("display_name") for u in source.get(f"league/{league_id}/users")}
    drafts=[] if player_only else source.get(f"league/{league_id}/drafts")
    trades=[] if player_only else source.get(f"league/{league_id}/traded_picks")
    if len(raw)>32 or len(trades)>2000 or len(drafts)>50:
        raise DataError("League exceeds the supported size",422,"unsupported_league")
    mandatory = bool((snapshot.get("coverage_evidence") or {}).get("positional"))
    if (mandatory or validate) and (len(raw) != int(league["total_rosters"])
                                   or len({row["roster_id"] for row in raw}) != len(raw)):
        raise DataError("Sleeper roster membership is incomplete or duplicated",503,"roster_coverage_unavailable")
    ids={str(p) for r in raw for field in ("players","reserve","taxi","starters")
         for p in (r.get(field) or []) if p and str(p)!="0"}
    queryable_ids={pid for pid in ids if re.fullmatch(r"[A-Za-z0-9-]{1,50}",pid)}
    directory=warehouse.sleeper_directory(queryable_ids)
    missing=ids-directory.keys()
    directory_available=True
    if missing:
        try:
            live=source.directory()
        except DataError:
            live={}
            directory_available=False
        directory.update({pid: dict(live[pid], team_code=live[pid].get("team"))
                          for pid in missing if pid in live})
    bridges=warehouse.sleeper_mappings(queryable_ids)
    if mandatory:
        gsis = {pid:row["gsis_id"] for pid,row in directory.items() if pid not in bridges
                and re.fullmatch(r"00-\d{7}",row.get("gsis_id") or "")}
        if gsis:
            matches = warehouse.sleeper_gsis_mappings(gsis.values())
            bridges.update({pid:matches[key] for pid,key in gsis.items() if key in matches})
    assets=snapshot["assets"]
    published_players={}
    published_defenses={}
    for asset in assets.values():
        if asset["position"]=="D/ST":
            published_defenses.setdefault(asset["team"],[]).append(asset)
        elif asset["player_id"]:
            published_players.setdefault(asset["player_id"],[]).append(asset)
    mismatch=differences(league,snapshot["profile"])
    if int(league["season"])!=snapshot["profile"]["season_id"]:
        mismatch.append("League season differs from the published season")
    if (league.get("settings") or {}).get("best_ball"):
        mismatch.append("Best-ball lineup rules are unsupported")
    if snapshot["picks"] and int(league["settings"].get("draft_rounds",0))!=max(p["round_number"] for p in snapshot["picks"].values()):
        mismatch.append("Rookie draft round count differs from the published pick profile")
    draft_rounds = {}
    if mandatory and not mismatch:
        missing_players = {canonical for canonical, _ in bridges.values() if canonical and canonical not in published_players}
        if missing_players:
            draft_rounds = {row["player_id"]:row["draft_round"] for row in warehouse.by_ids(
                "dim_player","player_id,draft_round","player_id",missing_players)}
    picks,unknown_owners=owned_picks([r["roster_id"] for r in raw],min(8,int(league["settings"].get("draft_rounds",0))),
        int(league["season"]),trades,drafts,snapshot["picks"],not mismatch)
    teams=[]
    additions={}
    league_metadata = league.get("metadata") or {}
    for roster in raw:
        rid=roster["roster_id"]
        members=[]
        fields={field: {str(p) for p in (roster.get(field) or [])}
                for field in ("reserve","taxi","starters")}
        player_ids=dict.fromkeys(str(p) for field in ("players","reserve","taxi","starters")
                                 for p in (roster.get(field) or []) if p)
        for pid in player_ids:
            if pid=="0":
                continue
            identity=directory.get(pid)
            canonical,review=bridges.get(pid,(None,None))
            pos=position((identity or {}).get("position"))
            candidates=(published_defenses.get(team_code(pid),[]) if pos=="D/ST" or (not pos and not canonical)
                        else published_players.get(canonical,[]))
            item=candidates[0] if len(candidates)==1 and review not in ("ambiguous","conflict") else None
            status=("IR" if pid in fields["reserve"] else "Taxi" if pid in fields["taxi"]
                    else "Starter" if pid in fields["starters"] else "Bench")
            record=identity or {}
            name=record.get("full_name") or " ".join(
                part for part in (record.get("first_name"),record.get("last_name")) if part)
            if mandatory and not mismatch and not candidates and review not in ("ambiguous","conflict"):
                item=positional_asset(snapshot,pid,canonical,pos,dict(record,draft_round=draft_rounds.get(canonical)),name)
                if item:
                    additions[item["asset_id"]]=item
            kind="defense" if pos=="D/ST" or (item and item["position"]=="D/ST") else (
                "player" if identity is not None or canonical else "unknown")
            priced=(covered(item) if mandatory else bool(
                item and item["trade_eligible"] and item["trade_value"] is not None))
            reason=(
                "ambiguous_mapping" if len(candidates)>1 or review in ("ambiguous","conflict") else
                ("unknown_id" if directory_available else "directory_unavailable") if kind=="unknown" else
                "unsupported_position" if mandatory and identity and not item and pos not in POSITIONS else
                "mapping_unavailable" if kind=="player" and not canonical and not item else
                "no_publication" if not item else
                "league_incompatible" if mismatch else
                "valuation_unavailable" if not priced else None)
            members.append(dict(source_id=pid, asset_id=item["asset_id"] if item else None,
                canonical_player_id=canonical, kind=kind, name=name or (item["name"] if item else
                    f"Unknown asset ({pid})" if kind=="unknown" else f"{pid} ({'D/ST' if kind=='defense' else 'Sleeper player'})"),
                status=status, mapping="priced" if priced and not reason else "unmapped" if kind=="unknown" else "unpriced",
                coverage_reason=reason, position=item["position"] if item else pos, source_position=pos,
                birth_date=record.get("birth_date") or (item.get("birth_date") if item else None),
                team=item["team"] if item and item.get("cut_return") else
                    team_code(record.get("team_code") or (item["team"] if item else None)),
                injury_status=record.get("injury_status"),
                cut_return=item.get("cut_return") if item and not mismatch else None,
                trade_value=item["trade_value"] if priced and not reason else None))
        standing = roster.get("settings") or {}
        division = standing.get("division")
        division_name = (
            league_metadata.get(f"division_{division}") or f"Division {division}"
            if division and league["settings"].get("divisions") else None
        )
        record = {field: standing[field] for field in ("wins", "losses", "ties")
                  if isinstance(standing.get(field), int)}
        scored = (standing["fpts"] + standing["fpts_decimal"]/100
                  if all(isinstance(standing.get(field), int) for field in ("fpts","fpts_decimal")) else None)
        teams.append(dict(id=rid,name=users.get(roster.get("owner_id")) or f"Roster {rid}",members=members,picks=picks[rid],
                          sleeper_record=record if len(record)==3 else None, division=division, sleeper_points_for=scored,
                          division_name=division_name,
                          layout=roster_layout(roster, league["roster_positions"], league["settings"])))
    counts=Counter(member["canonical_player_id"] or member["asset_id"] or member["source_id"]
                   for team in teams for member in team["members"])
    for team in teams:
        for member in team["members"]:
            identity=member["canonical_player_id"] or member["asset_id"] or member["source_id"]
            if counts[identity]>1:
                member.update(asset_id=None,mapping="unpriced",coverage_reason="ambiguous_ownership",
                              trade_value=None,cut_return=None)
    result = {"id":league_id,"name":league.get("name") or "Sleeper league","season":int(league["season"]),
            "compatible":not mismatch,"differences":mismatch,"teams":teams,"unknown_pick_ownership":unknown_owners,
            "scoring_settings":league.get("scoring_settings") or {},
            "roster_positions":league["roster_positions"],
            "playoff_rules":playoff_rules(league["settings"], teams), "season_status": league.get("status"),
            "configuration":{"teams":league["total_rosters"],"scoring":league.get("scoring_settings") or {},
                             "roster_positions":league["roster_positions"],
                             "bench_slots":league["roster_positions"].count("BN"),
                             "ir_slots":league["settings"].get("reserve_slots"),
                             "taxi_slots":league["settings"].get("taxi_slots")},
            "drafts":[{"year":d.get("season"),"status":d.get("status"),"type":d.get("type")} for d in drafts]}
    resolved = dict(snapshot,assets={**assets,**additions}) if additions else snapshot
    if validate and mismatch:
        raise DataError("Configured Sleeper league is incompatible: " + ", ".join(mismatch),
                        503,"roster_coverage_unavailable")
    if not mismatch and (mandatory or validate):
        try:
            validate_league(result,resolved)
        except DataError as error:
            LOG.warning("%s",error.detail)
            raise
    if additions:
        rank_assets(resolved["assets"])
        snapshot["assets"] = resolved["assets"]
    return result
