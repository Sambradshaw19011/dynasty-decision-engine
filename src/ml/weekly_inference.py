"""Register validated weekly models or publish projections using a registered bundle."""
import argparse
import hashlib
import io
import json
import os
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd
from supabase import create_client
from threadpoolctl import threadpool_limits

from src.features.enrich_usage import BUCKET
from src.features.weekly_snapshots import run as extract_snapshots
from src.ml.valuation import value_weekly_players
from src.ml.weekly_forecasts import TARGETS, apply_models, prepare


def load_bundle(artifact, manifest):
    if hashlib.sha256(artifact).hexdigest() != manifest["sha256"]:
        raise ValueError("Model artifact checksum verification failed")
    for package, expected in manifest["dependencies"].items():
        if version(package) != expected:
            raise ValueError(f"Model requires {package}=={expected}")
    bundle = joblib.load(io.BytesIO(artifact))
    if (bundle["features"] != manifest["features"]
            or ("positions" in manifest and list(bundle["positions"]) != manifest["positions"])
            or bundle["last_complete"] != manifest["training_through"]
            or bundle["scoring_settings_id"] != manifest["scoring_settings_id"]):
        raise ValueError("Model metadata does not match the registry")
    return bundle


def register(client, path):
    manifest = json.loads((path / "manifest.json").read_text())
    positions = manifest.get("positions", ["QB", "RB", "WR", "TE"])
    pairs = {(target, position) for target in TARGETS for position in positions}
    if ({(row["target"], row["position"]) for row in manifest["holdout_metrics"]} != pairs
            or set(manifest["selection"]) != {f"{target}/{position}" for target, position in pairs}):
        raise ValueError("Artifact lacks complete holdout evaluation")
    artifact = (path / "weekly_models.joblib").read_bytes()
    load_bundle(artifact, manifest)
    model_version = manifest["model_version"]
    artifact_path = f"phase3/weekly-models/{model_version}.joblib"
    bucket = client.storage.from_(BUCKET)
    try:
        bucket.upload(artifact_path, artifact, {"content-type": "application/octet-stream"})
    except Exception:
        if bucket.download(artifact_path) != artifact:
            raise ValueError("Existing model artifact differs from expected content")
    client.table("dim_projection_model_version").upsert({
        "model_version": model_version, "scoring_settings_id": manifest["scoring_settings_id"],
        "training_through": manifest["training_through"], "artifact_path": artifact_path,
        "manifest": manifest,
    }, on_conflict="model_version", ignore_duplicates=True).execute()
    print(f"Registered model {model_version}", flush=True)


def publish(client, season, setting, discount):
    if season is None:
        current = client.table("dim_season").select("season_id").eq("is_current", True).single().execute().data
        season = current["season_id"]
    settings = client.table("fact_league_scoring_settings").select(
        "scoring_settings_id,fantasy_league_id").eq("is_current", True)
    if setting:
        settings = settings.eq("scoring_settings_id", setting)
    configuration = settings.execute().data
    if len(configuration) != 1:
        raise ValueError("Select exactly one current scoring configuration")
    setting = configuration[0]["scoring_settings_id"]
    league = client.table("dim_fantasy_league").select("total_teams,roster_positions").eq(
        "fantasy_league_id", configuration[0]["fantasy_league_id"]).single().execute().data
    registry = client.table("dim_projection_model_version").select("artifact_path,manifest").eq(
        "scoring_settings_id", setting).eq("training_through", season - 1).order(
        "created_at", desc=True).order("model_version").execute().data
    registry = [row for row in registry if set(row["manifest"].get("positions", ("QB", "RB", "WR", "TE")))
                == {"QB", "RB", "WR", "TE"}]
    if not registry:
        raise ValueError("No validated weekly model registered for the season and scoring settings")
    registry = registry[0]
    manifest = registry["manifest"]
    bundle = load_bundle(client.storage.from_(BUCKET).download(registry["artifact_path"]), manifest)
    with TemporaryDirectory() as directory:
        snapshots = extract_snapshots(client, season - 3, season - 1, season, Path(directory),
                                      latest_only=True, setting=setting)
    live = prepare(snapshots, season - 1)
    live = live[live.season_id.eq(season)].copy()
    if live.empty or live.cutoff_week.nunique() != 1 or set(live.position) != set(bundle["positions"]):
        raise ValueError("Incomplete live snapshot population")
    with threadpool_limits(limits=2):
        live = apply_models(live, bundle)
    projections = pd.concat([
        live[["player_id", "position", "player_group", "projected_" + target]]
        .rename(columns={"projected_" + target: "projected_points"}).assign(horizon=horizon)
        for horizon, target in enumerate(TARGETS)
    ], ignore_index=True)
    values, detail = value_weekly_players(projections, league["total_teams"], league["roster_positions"], discount)
    body = dict(
        p_model_version=manifest["model_version"], p_scoring_settings_id=setting,
        p_season=season, p_cutoff_week=int(live.cutoff_week.iloc[0]),
        p_assumptions={"discount": discount, "teams": league["total_teams"], "slots": league["roster_positions"]},
        p_projections=detail.sort_values(["player_id", "horizon"]).to_dict("records"),
        p_values=values.sort_values("player_id").to_dict("records"),
    )
    body["p_run_key"] = hashlib.sha256(json.dumps(body, sort_keys=True, allow_nan=False).encode()).hexdigest()
    run_id = client.rpc("publish_weekly_projections", body).execute().data
    for view, expected in [("v_current_player_projections", len(detail)),
                           ("v_current_player_dynasty_valuations", len(values))]:
        actual = client.table(view).select("run_id", count="exact").eq(
            "scoring_settings_id", setting).eq("run_id", run_id).limit(1).execute().count
        if actual != expected:
            raise ValueError(f"Published run {run_id} has {actual} rows in {view}; expected {expected}")
    print(f"Published run {run_id}: {len(values)} players, {len(detail)} projections, "
          f"season {season}, week {body['p_cutoff_week']}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser("register")
    training.add_argument("--artifact-dir", type=Path, required=True)
    inference = commands.add_parser("publish")
    inference.add_argument("--season", type=int)
    inference.add_argument("--scoring-settings-id")
    inference.add_argument("--discount", type=float, default=0.85)
    args = parser.parse_args()
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    if args.command == "register":
        register(client, args.artifact_dir)
    else:
        publish(client, args.season, args.scoring_settings_id, args.discount)
