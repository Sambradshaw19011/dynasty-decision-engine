"""Export season-scoped features and chronological training data."""
import argparse
import json
import os
import time
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from supabase import create_client
from src.features.enrich_usage import augment_features
from src.analytics.phase2_eda import build_eda

KEYS = ["player_id", "scoring_settings_id"]

def fetch_season(client, season):
    rows = []
    offset = 0
    while True:
        # Full season usually fits in one page (historically <= 611 players).
        # A transient database statement timeout must not fail the entire ML run.
        for attempt in range(6):
            try:
                page = (client.rpc("player_season_features", {"p_season": season})
                        .order("player_id").order("scoring_settings_id")
                        .range(offset, offset + 999).execute().data)
                break
            except Exception as exc:
                if "57014" not in str(exc) or attempt == 5:
                    raise
                delay = min(20, 2 ** (attempt + 1))
                print(f"Retrying season {season} after statement timeout "
                      f"({attempt + 1}/5); backoff {delay}s", flush=True)
                time.sleep(delay)
        if not page:
            break
        rows.extend(page)
        if len(page) < 1000:
            break
        offset += len(page)
    frame = pd.DataFrame(rows)
    if frame.empty or not frame["season_id"].eq(season).all() or frame.duplicated(KEYS).any():
        raise ValueError(f"Invalid feature extraction for {season}")
    if frame["scoring_settings_id"].nunique() != 1:
        raise ValueError("Expected one scoring configuration")
    return frame

INJURY_COLUMNS = ["injury_report_weeks", "reported_out_weeks", "questionable_weeks", "missed_practice_report_weeks"]

def enrich_injuries(client, features):
    rows = []
    covered = set()
    for year in sorted(features.season_id.unique()):
        year = int(year)
        for offset in range(0, 100000, 500):
            page = client.table("v_player_season_injury_features").select("*").eq("season_id", year).order("player_id").range(offset, offset+499).execute().data
            rows.extend(page)
            if page: covered.add(year)
            if len(page)<500: break
    injury = pd.DataFrame(rows, columns=["player_id","season_id"]+INJURY_COLUMNS)
    result = features.merge(injury,on=["player_id","season_id"],how="left",validate="many_to_one")
    result["injury_source_available"] = result.season_id.isin(covered).astype(int)
    for col in INJURY_COLUMNS:
        result.loc[result.injury_source_available.eq(1),col] = result.loc[result.injury_source_available.eq(1),col].fillna(0)
    return result

def build_training(features, last_complete):
    keys = KEYS + ["season_id"]
    if features.duplicated(keys).any():
        raise ValueError("Duplicate player-season keys")
    prior = features[keys + ["fantasy_points", "fantasy_ppg"]].copy()
    prior["season_id"] += 1
    prior = prior.rename(columns={"fantasy_points": "previous_season_points", "fantasy_ppg": "previous_season_ppg"})
    result = features.merge(prior, on=keys, how="left", validate="one_to_one")
    result["ppg_change"] = result["fantasy_ppg"] - result["previous_season_ppg"]
    target = features[keys + ["fantasy_points"]].copy()
    target["season_id"] -= 1
    target = target.rename(columns={"fantasy_points": "next_season_fantasy_points"})
    result = result.loc[result["season_id"] < last_complete].merge(target, on=keys, how="left", validate="one_to_one")
    result["next_season_observed"] = result["next_season_fantasy_points"].notna()
    result["next_season_fantasy_points"] = result["next_season_fantasy_points"].fillna(0)
    result["target_season"] = result["season_id"] + 1
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=2005)
    parser.add_argument("--last-complete", type=int, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/processed/phase2"))
    args = parser.parse_args()
    if args.start >= args.last_complete:
        parser.error("At least two consecutive seasons required")
    load_dotenv()
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    features = pd.concat([fetch_season(client, y) for y in range(args.start, args.last_complete + 1)], ignore_index=True)
    if features["scoring_settings_id"].nunique() != 1:
        raise ValueError("Scoring configuration changed during extraction")
    features, source_audit = augment_features(client, features)
    features = enrich_injuries(client, features)
    # Preserve explicit missing coverage for unavailable optional sources.
    numeric_cols = [col for col in features.columns
                    if col not in ("player_id", "scoring_settings_id", "position",
                                   "historical_position")]
    for col in numeric_cols:
        features[col] = pd.to_numeric(features[col], errors="raise")
    features["model_position"] = features["historical_position"].fillna(features["position"])
    training = build_training(features, args.last_complete)
    args.output.mkdir(parents=True, exist_ok=True)
    features.to_csv(args.output / "player_season_features.csv", index=False)
    training.to_csv(args.output / "training.csv", index=False)
    source_audit.to_csv(args.output / "source_coverage.csv", index=False)
    if args.last_complete >= 2025:
        train = training.loc[training.season_id.le(2020)].copy()
        valid = training.loc[training.season_id.between(2021, 2022)].copy()
        test = training.loc[training.season_id.ge(2023)].copy()
        if train.empty or valid.empty or test.empty or (
            set(train.season_id) & set(valid.season_id)
        ) or (set(train.season_id) & set(test.season_id)) or (
            set(valid.season_id) & set(test.season_id)
        ):
            raise ValueError("Invalid chronological training/validation/test splits")
        train.to_csv(args.output / "train_2005_2020.csv", index=False)
        valid.to_csv(args.output / "validation_2021_2022.csv", index=False)
        test.to_csv(args.output / "test_2023_2024.csv", index=False)
    allowed = [
        "model_position", "age_sept1", "seasons_since_rookie",
        "draft_round", "draft_pick", "observed_games",
        "fantasy_points", "fantasy_ppg", "fantasy_ppg_std", "recent_four_ppg",
        "attempts", "completions", "passing_yards", "passing_tds", "interceptions",
        "carries", "rushing_yards", "rushing_tds", "targets", "receptions",
        "receiving_yards", "receiving_tds", "receiving_air_yards", "yac",
        "passing_epa", "rushing_epa", "receiving_epa", "avg_weekly_target_share",
        "avg_weekly_air_yards_share", "avg_weekly_wopr", "avg_team_points",
        "carries_per_observed_game", "targets_per_observed_game",
        "yards_per_attempt", "yards_per_carry", "yards_per_target", "catch_rate",
        "previous_season_points", "previous_season_ppg", "ppg_change",
        "red_zone_carries", "goal_line_carries", "red_zone_targets",
        "goal_line_targets", "offense_snaps", "offense_snap_games",
        "offense_play_participations",
        "injury_source_available", *INJURY_COLUMNS,
    ]
    selected = [col for col in allowed if col in training.columns]
    if len(selected) != len(allowed):
        raise ValueError(f"Missing model inputs: {sorted(set(allowed)-set(selected))}")
    (args.output / "model_feature_columns.json").write_text(
        json.dumps({"target": "next_season_fantasy_points", "features": selected,
                    "split": {"train_feature_years": [2005, 2020],
                              "validation_feature_years": [2021, 2022],
                              "test_feature_years": [2023, 2024]}}, indent=2)
    )
    build_eda(features, training, args.output)
    print(f"Feature rows: {len(features)}; training rows: {len(training)}")

if __name__ == "__main__":
    main()
