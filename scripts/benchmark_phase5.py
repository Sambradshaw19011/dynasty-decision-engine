"""Benchmark the engine with a synthetic 12-team, 14-week regular season."""
from statistics import median
from time import perf_counter

from src.application.season import simulate

POSITIONS = ["QB","RB","WR","TE","K","D/ST"]
SLOTS = ["QB","RB","RB","WR","WR","TE","FLEX","SUPER_FLEX","K","D/ST"]


def representative_fixture():
    teams = []
    profiles = {}
    games = {}
    for roster in range(1,13):
        members = []
        for number in range(24):
            key = f"{roster}-{number}"
            members.append({"asset_id": key, "status": "Bench"})
            profiles[key] = {"position": POSITIONS[number % 6], "team": f"NFL{number % 16}",
                             "expected": 6 + (roster*17+number*7)%23, "volatility": 7}
        teams.append({"id": roster, "name": f"Fixture {roster}", "members": members})
    for week in range(1,15):
        rotation = [1]+[2+(i+week-1)%11 for i in range(11)]
        games[week] = [(rotation[i],rotation[11-i],None,None) for i in range(6)]
    return {"teams": teams}, {
        "regular": games, "completed": set(), "observed_through": 0,
        "nfl": {week: {f"NFL{i}" for i in range(16) if i != (week % 16)} for week in range(1,18)},
        "profiles": profiles, "injuries": {}, "slots": SLOTS,
        "playoff_start": 15, "playoff_size": 6,
    }


def main():
    league, context = representative_fixture()
    timings = []
    for _ in range(3):
        start = perf_counter()
        result = simulate(league, context, 5000, 42, "fixed")
        timings.append(perf_counter()-start)
        assert abs(sum(team["championship"]["probability"] for team in result["teams"])-1) < 1e-12
    print(f"Fixture engine, {len(league['teams'])} teams, {len(context['profiles'])} assets, 5,000 trials")
    print(f"Seconds per run: {', '.join(f'{value:.3f}' for value in timings)}; median {median(timings):.3f}")


if __name__ == "__main__":
    main()
