"""Archive NFLverse feature sources and derive high-value opportunity aggregates.

No scoring tables are changed. Existing play-by-play parquet is read from Storage.
"""
import argparse
import hashlib
import io
import json
import os

import nflreadpy as nfl
import pandas as pd
import pyarrow.parquet as pq
from dotenv import load_dotenv
from supabase import create_client

BUCKET = "nflverse-data"

def archive(bucket, dataset, season, frame):
    if frame.height == 0:
        raise ValueError(f"Empty {dataset} for {season}")
    buffer = io.BytesIO()
    frame.write_parquet(buffer)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    path = f"feature_sources/{dataset}/{season}/{digest}.parquet"
    # Immutable content-addressed snapshots; identical reruns are safe.
    bucket.upload(path, payload, {"content-type": "application/octet-stream", "upsert": "true"})
    print(json.dumps({"dataset": dataset, "season": season, "rows": frame.height, "columns": frame.columns, "path": path, "sha256": digest}), flush=True)

def derive_red_zone(frame):
    required = {"game_id", "season", "season_type", "yardline_100", "rush_attempt", "pass_attempt", "rusher_player_id", "receiver_player_id", "play_type"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Missing PBP columns: {required - set(frame.columns)}")
    frame = frame.loc[(frame.season_type == "REG") & frame.yardline_100.between(1, 20) & frame.play_type.isin(["run", "pass"])].copy()
    chunks = []
    for flag, player, kind in [("rush_attempt", "rusher_player_id", "carries"), ("pass_attempt", "receiver_player_id", "targets")]:
        rows = frame.loc[frame[flag].eq(1) & frame[player].notna(), ["game_id", "season", player, "yardline_100"]].rename(columns={player: "source_player_id"})
        rows["red_zone_" + kind] = 1
        rows["goal_line_" + kind] = rows.yardline_100.le(5).astype(int)
        chunks.append(rows.drop(columns="yardline_100"))
    return pd.concat(chunks).groupby(["season", "game_id", "source_player_id"], as_index=False).sum().fillna(0)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--current-season", type=int, required=True)
    args = parser.parse_args()
    if not 2005 <= args.start <= args.end <= args.current_season:
        parser.error("Invalid season range")
    load_dotenv()
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    bucket = client.storage.from_(BUCKET)
    for season in range(args.start, args.end + 1):
        archive(bucket, "weekly_rosters", season, nfl.load_rosters_weekly(season))
        if season >= 2012:
            archive(bucket, "snap_counts", season, nfl.load_snap_counts(season))
        if 2016 <= season < args.current_season:
            archive(bucket, "participation", season, nfl.load_participation(season))
        payload = bucket.download(f"play_by_play/{season}.parquet")
        cols = ["game_id", "season", "season_type", "yardline_100", "rush_attempt", "pass_attempt", "rusher_player_id", "receiver_player_id", "play_type"]
        available = set(pq.ParquetFile(io.BytesIO(payload)).schema_arrow.names)
        missing = set(cols) - available
        if missing:
            raise ValueError(f"PBP schema missing {sorted(missing)} for {season}; source fields: {sorted(available)}")
        pbp = pq.read_table(io.BytesIO(payload), columns=cols).to_pandas()
        aggregates = derive_red_zone(pbp)
        if aggregates.empty:
            raise ValueError(f"No red-zone opportunities for {season}")
        import polars as pl
        archive(bucket, "red_zone_player_games", season, pl.from_pandas(aggregates))
        print(f"FEATURE SOURCE SEASON COMPLETE {season}", flush=True)

if __name__ == "__main__":
    main()
