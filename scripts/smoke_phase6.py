"""Verify a running release using read-only HTTP requests."""
import argparse
from collections import Counter
from time import perf_counter

import httpx


def smoke(base_url, live):
    with httpx.Client(base_url=base_url.rstrip("/"), timeout=45) as client:
        for path in ("/", "/rankings", "/outlook", "/api/health"):
            response = client.get(path)
            response.raise_for_status()
            if path == "/api/health":
                assert response.json()["status"] == "ok"
            else:
                assert "/assets/" in response.text and "text/html" in response.headers["content-type"]
        if not live:
            return
        client.get("/api/ready").raise_for_status()
        profile = client.get("/api/profile").raise_for_status().json()["profile"]
        print(f"Player run {profile['player_run_id']} at {profile['season_id']} week {profile['cutoff_week']}")
        print(f"Registered model versions {profile['models']}")
        for position in ("QB", "RB", "WR", "TE", "K", "DST"):
            result = client.get("/api/rankings", params={"pos": position, "limit": 1}).raise_for_status().json()
            assert result["items"]
        path = f"/api/leagues/{profile['league_id']}"
        for endpoint in ("/api/rankings", path):
            times = []
            for _ in range(3):
                start = perf_counter()
                client.get(endpoint).raise_for_status()
                times.append(round(perf_counter() - start, 3))
            label = "league" if endpoint == path else "rankings"
            print(f"{label} seconds (three requests): {times}")
        kwargs = {"trials": 5000, "seed": 42, "bracket": "fixed"}
        first = client.get(path + "/season-outlook", params=kwargs).raise_for_status().json()
        second = client.get(path + "/season-outlook", params=kwargs).raise_for_status().json()
        assert first["profile"]["player_run_id"] == second["profile"]["player_run_id"]
        assert {k: v for k, v in first["simulation"].items() if k != "as_of"} == {
            k: v for k, v in second["simulation"].items() if k != "as_of"
        }
        teams = first["simulation"]["teams"]
        for name, expected in (("playoffs", first["simulation"]["playoff_size"]), ("championship", 1)):
            probabilities = [row[name]["probability"] for row in teams if row[name] is not None]
            if probabilities:
                assert len(probabilities) == len(teams)
                assert all(0 <= value <= 1 for value in probabilities)
                assert abs(sum(probabilities) - expected) < 1e-9
        print(f"Seeded 5,000-trial engine seconds: {first['simulation_seconds']}, {second['simulation_seconds']}")
        print(f"Request seconds: {first['request_seconds']}, {second['request_seconds']}")
        print("Team strategy labels", Counter(row["classification"] for row in first["strategy"]["teams"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    smoke(args.base_url, args.live)
    print("Release smoke passed")
