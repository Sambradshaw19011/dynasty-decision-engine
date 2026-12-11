"""Train supplemental special-teams models and publish six-position forecasts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from supabase import create_client
from threadpoolctl import threadpool_limits

from src.application.data import Sleeper, Warehouse, starter_slots, team_code
from src.application.league import league_data
from src.features.dst_snapshots import extract as extract_defenses
from src.features.enrich_usage import BUCKET
from src.features.weekly_snapshots import POSITIONS, download_roster, run as extract_players
from src.ml.cut_return import build as cut_return_estimates
from src.ml.valuation import POSITION_ALIASES, value_weekly_players
from src.ml.weekly_forecasts import CANDIDATES, TARGETS, apply_models, prepare, run
from src.ml.weekly_inference import load_bundle, register

ASSET_POSITIONS = [tuple(POSITIONS), ("K",), ("D/ST",)]


def configuration(client, setting, season):
    if season is None:
        season = client.table("dim_season").select("season_id").eq(
            "is_current", True).single().execute().data["season_id"]
    settings = client.table("fact_league_scoring_settings").select(
        "scoring_settings_id,fantasy_league_id").eq("is_current", True)
    if setting:
        settings = settings.eq("scoring_settings_id", setting)
    rows = settings.execute().data
    if len(rows) != 1:
        raise ValueError("Select one current scoring configuration")
    league = client.table("dim_fantasy_league").select("total_teams,roster_positions").eq(
        "fantasy_league_id", rows[0]["fantasy_league_id"]).single().execute().data
    return rows[0]["scoring_settings_id"], season, league


def train(client, start, season, setting, league, output):
    normalized_slots = [POSITION_ALIASES.get(slot, slot) for slot in league["roster_positions"]]
    output.mkdir(parents=True, exist_ok=True)
    for position, directory in [("K", "kicker"), ("D/ST", "defense")]:
        path = output / directory
        if position == "K":
            snapshots = extract_players(client, start, season - 1, season, path, setting=setting, positions=("K",))
        else:
            snapshots = extract_defenses(client, start, season, setting)
        path.mkdir(parents=True, exist_ok=True)
        snapshots.groupby("season_id").count().to_csv(path / "weekly_feature_coverage.csv")
        candidates = (*CANDIDATES, "recent", "prior", "weighted")
        if position == "D/ST":
            candidates = tuple(kind for kind in candidates if kind != "two_stage")
        rank = league["total_teams"] * max(1, normalized_slots.count(position))
        run(snapshots, season - 1, path, ranks={position: rank}, candidates=candidates)
        register(client, path)


def project(snapshots, bundle, model_version, season):
    live = prepare(snapshots, season - 1)
    live = live[live.season_id.eq(season)].copy()
    if live.empty or live.cutoff_week.nunique() != 1 or set(live.position) != set(bundle["positions"]):
        raise ValueError("Incomplete current asset snapshots")
    with threadpool_limits(limits=2):
        live = apply_models(live, bundle)
    result = pd.concat([
        live[["player_id", "position", "player_group", f"projected_{target}"]]
        .rename(columns={f"projected_{target}": "projected_points"})
        .assign(horizon=horizon, model_version=model_version)
        for horizon, target in enumerate(TARGETS)
    ], ignore_index=True)
    return result, int(live.cutoff_week.iloc[0])


def verify_offense(client, offensive, setting, season, cutoff, model_version):
    base = client.table("current_projection_publication").select("run_id").eq(
        "scoring_settings_id", setting).execute().data
    if not base:
        return
    run_id = base[0]["run_id"]
    expanded = client.table("fact_fantasy_asset_valuation").select("asset_id").eq(
        "run_id", run_id).limit(1).execute().data
    if expanded:
        return
    run_meta = client.table("fact_projection_run").select("season_id,cutoff_week,model_version").eq(
        "run_id", run_id).single().execute().data
    if (run_meta["season_id"], run_meta["cutoff_week"], run_meta["model_version"]) != (season, cutoff, model_version):
        return
    rows = []
    while True:
        page = client.table("fact_player_projection").select("player_id,horizon,projected_points").eq(
            "run_id", run_id).order("player_id").order("horizon").range(len(rows), len(rows) + 999).execute().data
        if not page:
            break
        rows.extend(page)
    keys = ["player_id", "horizon"]
    old = pd.DataFrame(rows).set_index(keys).projected_points.sort_index()
    new = offensive.set_index(keys).projected_points.sort_index()
    pd.testing.assert_index_equal(old.index, new.index)
    np.testing.assert_allclose(old, new, rtol=1e-12, atol=1e-12)
    print(f"Verified {len(new)} unchanged offensive forecasts at the same cutoff and model version", flush=True)


def validate_rosters(body, league):
    """Reconcile authoritative rosters before making any publication RPC."""
    scoring, season, cutoff = (body[key] for key in ("p_scoring_settings_id","p_season","p_cutoff_week"))
    warehouse, source = Warehouse(scoring), Sleeper()
    config = warehouse.rows("fact_league_scoring_settings","fantasy_league_id,settings",
                            {"scoring_settings_id":f"eq.{scoring}"},cap=1)[0]
    configured_league = warehouse.rows("dim_fantasy_league","external_league_id",
        {"fantasy_league_id":f"eq.{config['fantasy_league_id']}"},cap=1)[0]
    profile = dict(scoring_settings_id=scoring, scoring=config["settings"],
                   league_id=configured_league["external_league_id"])
    evidence = body["p_assumptions"]["cut_return"]
    profile.update(season_id=season,cutoff_week=cutoff,slots=starter_slots(league["roster_positions"]),
                   teams=league["total_teams"],anchor=max(row["value"] for row in body["p_values"]))
    positions = {row["position"] for row in body["p_values"] if row["trade_eligible"]} - {"D/ST"}
    missing = [(pos,kind) for pos in sorted(positions)
               for kind in ("limited_history","on_roster","off_roster")
               if kind not in evidence["positional"].get(pos,{})]
    if missing:
        raise ValueError(f"Missing live reconciliation cohorts: {missing}")
    teams = {row["team_id"]:team_code(row["nflverse_team_code"]) for row in warehouse.rows(
        "dim_team","team_id,nflverse_team_code",cap=150)}
    assets = {}
    for row in body["p_values"]:
        aid = row["asset_id"]
        defense = row["position"] == "D/ST"
        assets[aid] = dict(row,player_id=None if defense else aid,name=aid,
                           team=teams.get(aid,"") if defense else "",projections=[])
    for row in body["p_projections"]:
        assets[row["asset_id"]]["projections"].append(dict(row,target_season_id=season+row["horizon"]))
    warehouse.add_cut_assets(assets,profile,evidence["estimates"])
    configured = os.getenv("PROJECTION_COVERAGE_LEAGUES", "").split(",")
    league_ids = dict.fromkeys([profile["league_id"], *(item.strip() for item in configured if item.strip())])
    required = {}
    for league_id in league_ids:
        snapshot = dict(profile=profile,assets=assets,picks={},coverage_evidence=evidence)
        resolved = league_data(source,warehouse,league_id,snapshot,validate=True,player_only=True)
        required[league_id] = {row["source_id"]:row["asset_id"]
                               for team in resolved["teams"] for row in team["members"]}
        if not required[league_id]:
            raise ValueError(f"Sleeper league {league_id} has no roster assets to validate")
        for member_id in required[league_id].values():
            if member_id in assets:
                continue
            row = snapshot["assets"][member_id]
            if row["player_id"]:
                evidence["estimates"][member_id] = row["cut_return"]
            else:
                evidence.setdefault("source_estimates", {})[member_id] = row["cut_return"]
        print(f"Validated four horizons and valuation for {len(required[league_id])} Sleeper assets in {league_id}",
              flush=True)
    return required


def publish(client, setting, season, league, discount, *, validate_only=False):
    rows = client.table("dim_projection_model_version").select("artifact_path,manifest").eq(
        "scoring_settings_id", setting).eq("training_through", season - 1).order(
        "created_at", desc=True).order("model_version").execute().data
    registry = {}
    for row in rows:
        positions = tuple(row["manifest"].get("positions", POSITIONS))
        registry.setdefault(positions, row)
    if set(ASSET_POSITIONS) - registry.keys():
        raise ValueError("Missing validated offensive, kicker or team-defense model bundle")
    projections, cutoffs = [], []
    with TemporaryDirectory() as directory:
        for positions in ASSET_POSITIONS:
            row = registry[positions]
            manifest = row["manifest"]
            bundle = load_bundle(client.storage.from_(BUCKET).download(row["artifact_path"]), manifest)
            if positions == ("D/ST",):
                snapshots = extract_defenses(client, season - 3, season, setting, latest_only=True)
            else:
                snapshots = extract_players(client, season - 3, season - 1, season, Path(directory),
                                            latest_only=True, setting=setting, positions=positions)
            result, cutoff = project(snapshots, bundle, manifest["model_version"], season)
            projections.append(result)
            cutoffs.append(cutoff)
    if len(set(cutoffs)) != 1 or projections[2].player_id.nunique() != 32:
        raise ValueError("Kicker, offense and 32 team defenses must share the same completed cutoff")
    offensive_model = registry[ASSET_POSITIONS[0]]["manifest"]["model_version"]
    verify_offense(client, projections[0], setting, season, cutoffs[0], offensive_model)
    values, detail = value_weekly_players(pd.concat(projections, ignore_index=True),
                                         league["total_teams"], league["roster_positions"], discount, expanded=True)
    detail = detail.rename(columns={"value": "discounted_value"})
    cut_return = cut_return_estimates(client,season,cutoffs[0],setting,values,detail,discount)
    body = dict(p_model_version=offensive_model, p_scoring_settings_id=setting,
                p_season=season, p_cutoff_week=cutoffs[0],
                p_assumptions={"discount": discount, "teams": league["total_teams"],
                               "slots": league["roster_positions"], "cut_return":cut_return})
    # Preserve full-precision values for both lineage comparison and deterministic tie breaks.
    for key, frame, sort in [("p_projections", detail, ["player_id", "horizon"]),
                             ("p_values", values, ["player_id"])]:
        ordered = frame.sort_values(sort).rename(columns={"player_id": "asset_id"}).astype(object)
        body[key] = ordered.where(ordered.notna(), None).to_dict("records")
    body["p_assumptions"]["required_rosters"] = validate_rosters(body, league)
    body["p_run_key"] = hashlib.sha256(json.dumps(body, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if validate_only:
        print(f"Validated {len(detail)} model forecasts and roster coverage for season {season}, week {cutoffs[0]}",
              flush=True)
        return
    run_id = client.rpc("publish_fantasy_asset_projections", body).execute().data
    for view, expected in [("v_current_fantasy_asset_projections", len(detail)),
                           ("v_current_fantasy_asset_valuations", len(values))]:
        result = client.table(view).select("run_id", count="exact").eq("run_id", run_id).limit(1).execute()
        if result.count != expected:
            raise ValueError(f"Published {view} count {result.count}, expected {expected}")
    print(f"Published {run_id}, season {season}, week {cutoffs[0]}: {len(detail)} projections", flush=True)
    print(values.groupby("position").size().to_string(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["train", "publish", "stage-roster"])
    parser.add_argument("--season", type=int)
    parser.add_argument("--start", type=int, default=2005)
    parser.add_argument("--scoring-settings-id")
    parser.add_argument("--discount", type=float, default=.85)
    parser.add_argument("--validate-only",action="store_true",help="Build and validate a publish payload without writing it")
    parser.add_argument("--output", type=Path, default=Path("data/processed/special_teams"))
    args = parser.parse_args()
    if args.validate_only and args.operation != "publish":
        parser.error("--validate-only requires the publish operation")
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    setting, season, league = configuration(client, args.scoring_settings_id, args.season)
    if args.operation == "train":
        train(client, args.start, season, setting, league, args.output)
    elif args.operation == "stage-roster":
        args.output.mkdir(parents=True, exist_ok=True)
        download_roster(season).to_parquet(args.output / f"{season}.parquet", index=False)
    else:
        publish(client, setting, season, league, args.discount, validate_only=args.validate_only)


if __name__ == "__main__":
    main()
