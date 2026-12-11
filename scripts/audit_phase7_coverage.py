"""Read-only audit of the configured publication and its Sleeper roster coverage."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

from src.application.data import Sleeper, Warehouse
from src.application.coverage import covered
from src.application.league import league_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", help="Optional Sleeper username to reconcile")
    parser.add_argument("--source-id", help="Optional Sleeper asset ID to trace")
    parser.add_argument("--universe", action="store_true", help="Reconcile the full Sleeper directory")
    parser.add_argument("--candidate-evidence",type=Path,help="Reconcile local evidence against the unchanged live publication")
    parser.add_argument("--league-id",help="Optionally audit another Sleeper league")
    args = parser.parse_args()
    warehouse, sleeper = Warehouse(), Sleeper()
    start = perf_counter()
    snapshot = warehouse.snapshot()
    profile = snapshot["profile"]
    league_id = args.league_id or profile["league_id"]
    if args.candidate_evidence:
        candidate = json.loads(args.candidate_evidence.read_text(encoding="utf-8"))
        if any(candidate.get(key)!=profile[key] for key in (
                "player_run_id","scoring_settings_id","season_id","cutoff_week")):
            parser.error("Candidate evidence does not match the live player publication")
        snapshot = dict(snapshot,coverage_evidence=candidate)
    catalog = sleeper.directory()
    league = league_data(sleeper, warehouse, league_id, snapshot)
    members = [member for team in league["teams"] for member in team["members"]]
    positions = sorted({member["position"] or "Unknown" for member in members})
    print(json.dumps({
        "league_id": league_id, "rosters": len(league["teams"]), "compatible": league["compatible"],
        "differences": league["differences"], "roster_assets": len(members),
        "unique_roster_ids": len({member["source_id"] for member in members}),
        "directory_ids": len(catalog), "directory_by_position": dict(Counter(
            row.get("position") or "Unknown" for row in catalog.values())),
        "publication": {key: profile[key] for key in (
            "season_id", "cutoff_week", "player_run_id", "pick_run_id", "models")},
        "candidate_evidence": bool(args.candidate_evidence),
        "current_picks": len(snapshot["picks"]),
        "stale_pick_rows": len(warehouse.rows("v_current_draft_pick_valuations","pick_run_id",
            {"scoring_settings_id": f"eq.{profile['scoring_settings_id']}", "is_stale":"eq.true"})),
        "roster_by_owner": {team["name"]:dict(Counter(member["coverage_reason"] or "priced"
            for member in team["members"])) for team in league["teams"]},
        "four_horizons_and_value": sum(covered(snapshot["assets"].get(member["asset_id"])) for member in members),
        "covered_defenses": sorted(row["team"] for row in snapshot["assets"].values()
                                   if row["position"] == "D/ST" and covered(row)),
        "published_by_position": dict(Counter(row["position"] for row in snapshot["assets"].values())),
        "roster_coverage": {pos: dict(Counter(member["coverage_reason"] or "priced"
            for member in members if (member["position"] or "Unknown") == pos)) for pos in positions},
        "exceptions": [{key: member[key] for key in (
            "source_id", "name", "position", "canonical_player_id", "asset_id", "coverage_reason", "cut_return")}
            for member in members if member["coverage_reason"]],
        "seconds": round(perf_counter() - start, 3),
    }, indent=2, sort_keys=True))
    if args.universe:
        stored = warehouse.rows("dim_sleeper_player","sleeper_player_id",order="sleeper_player_id",cap=25000)
        mappings = warehouse.rows("bridge_player_ids","source_player_id,player_id,review_status,is_primary",{
            "source_system":"eq.sleeper","identifier_type":"eq.sleeper_player_id"},order="source_player_id",cap=25000)
        stored_ids = {row["sleeper_player_id"] for row in stored}
        by_source = {row["source_player_id"]:row for row in mappings}
        modeled = {row["player_id"]:row for row in snapshot["assets"].values() if row["player_id"]}
        defenses = {row["team"] for row in snapshot["assets"].values() if row["position"] == "D/ST"}
        universe = Counter()
        for source_id, row in catalog.items():
            position = row.get("position") or "Unknown"
            bridge = by_source.get(source_id, {})
            validated = bridge.get("review_status") == "matched" and bridge["is_primary"]
            published = source_id in defenses if position == "DEF" else validated and bridge["player_id"] in modeled
            status = ("published" if published else "no_publication" if validated else
                      bridge.get("review_status", "no_bridge"))
            universe[position, "active" if row.get("active") else "inactive_or_unspecified", status] += 1
        print(json.dumps({
            "warehouse_catalog":len(stored_ids),
            "warehouse_catalog_overlap":len(stored_ids & catalog.keys()),
            "bridge_review":dict(Counter(row["review_status"] for row in mappings)),
            "source_position_active_coverage":{" / ".join(key): count for key,count in sorted(universe.items())},
        }, indent=2, sort_keys=True))
    if args.source_id:
        owner = sleeper.get(f"user/{args.owner}")["user_id"] if args.owner else None
        rosters = sleeper.get(f"league/{league_id}/rosters")
        owned = {r["roster_id"] for r in rosters if owner is None or r.get("owner_id") == owner}
        matches = [member for team in league["teams"] if team["id"] in owned
                   for member in team["members"] if member["source_id"] == args.source_id]
        for member in matches:
            canonical = member["canonical_player_id"]
            detail = {"roster_member": member, "catalog_gsis": catalog.get(args.source_id, {}).get("gsis_id")}
            if canonical:
                detail["canonical"] = warehouse.by_ids(
                    "dim_player", "player_id,display_name,gsis_id,latest_team_code,position", "player_id", [canonical])
                detail["annual_features"] = warehouse.by_ids(
                    "v_player_season_features", "season_id,observed_games,fantasy_ppg", "player_id",
                    [canonical], {"scoring_settings_id": f"eq.{profile['scoring_settings_id']}"},
                    order="season_id.desc", cap=30)
            print(json.dumps(detail, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
