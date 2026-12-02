"""Export season-scoped features and chronological training data."""
import argparse
import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from supabase import create_client

KEYS = ["player_id", "scoring_settings_id"]

def fetch_season(client, season):
    rows = []
    offset = 0
    while True:
        page = client.rpc("player_season_features", {"p_season": season}).order("player_id").order("scoring_settings_id").range(offset, offset + 499).execute().data
        if not page:
            break
        rows.extend(page)
        if len(page) < 500:
            break
        offset += len(page)
    frame = pd.DataFrame(rows)
    if frame.empty or not frame["season_id"].eq(season).all() or frame.duplicated(KEYS).any():
        raise ValueError(f"Invalid feature extraction for {season}")
    if frame["scoring_settings_id"].nunique() != 1:
        raise ValueError("Expected one scoring configuration")
    return frame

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
    training = build_training(features, args.last_complete)
    args.output.mkdir(parents=True, exist_ok=True)
    features.to_csv(args.output / "player_season_features.csv", index=False)
    training.to_csv(args.output / "training.csv", index=False)
    features.groupby(["season_id", "position"]).agg(players=("player_id", "size"), mean_points=("fantasy_points", "mean"), mean_ppg=("fantasy_ppg", "mean")).to_csv(args.output / "eda_by_season_position.csv")
    print(f"Feature rows: {len(features)}; training rows: {len(training)}")

if __name__ == "__main__":
    main()
