"""Refresh recent regular-season offensive fantasy scores after NFLverse ingestion.

The database RPC defaults to dry-run and only recalculates fully completed
weeks when source statistics changed, scoring is missing, or coverage is stale.
Historical scoring runs remain immutable.
"""
import argparse
import os

from dotenv import load_dotenv
from supabase import create_client


def invalid_refresh_outcomes(rows):
    """Only defer incomplete trailing weeks; never hide gaps or other failures."""
    successful = {"unchanged", "refreshed", "would_refresh"}
    completed = [int(r["week_number"]) for r in rows if r["outcome"] in successful]
    latest = max(completed, default=0)
    return [
        r for r in rows
        if r["outcome"] not in successful
        and not (
            latest > 0
            and r["outcome"] == "skipped_incomplete_games"
            and int(r["week_number"]) > latest
        )
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Check refresh eligibility without writes")
    mode.add_argument("--load", action="store_true", help="Refresh eligible completed weeks")
    parser.add_argument("--weeks", type=int, default=5)
    parser.add_argument("--engine-version", default="1.3.0")
    args = parser.parse_args()

    if not 1 <= args.weeks <= 18:
        parser.error("--weeks must be between 1 and 18")

    load_dotenv(override=False)
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be configured")

    client = create_client(url, key)
    rows = (
        client.rpc(
            "refresh_recent_player_scores",
            {
                "p_recent_weeks": args.weeks,
                "p_engine_version": args.engine_version,
                "p_dry_run": not args.load,
            },
        ).execute().data
        or []
    )
    if not rows:
        raise RuntimeError("No completed regular-season weeks were eligible for inspection")

    for row in rows:
        print(
            f"week={row['week_number']} outcome={row['outcome']} "
            f"run={row.get('calculation_run_id')} {row.get('message', '')}",
            flush=True,
        )

    bad = invalid_refresh_outcomes(rows)
    if bad:
        raise RuntimeError(f"Refresh incomplete: {bad}")
    print("PLAYER SCORE REFRESH COMPLETE", flush=True)


if __name__ == "__main__":
    main()
