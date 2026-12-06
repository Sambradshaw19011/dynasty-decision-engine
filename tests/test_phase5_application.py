"""Phase 5 unit and application integration tests using synthetic inputs."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from application_fixture import CONFIG, IDS, FixtureSleeper, FixtureWarehouse, fixture_snapshot
from src.application.advanced import fixed_bracket, load_context, regular_matchups, strategy
from src.application.api import app, sleeper, warehouse
from src.application.data import DataError
from src.application.league import league_data, owned_picks
from src.application.pick_scenarios import heuristic_picks, pick_curve
from src.application.recommendations import recommend
from src.application.risk import forecast_risk
from src.application.season import lineup, simulate


@pytest.fixture
def client():
    previous = dict(app.dependency_overrides)
    app.dependency_overrides.update({warehouse: FixtureWarehouse, sleeper: FixtureSleeper})
    yield TestClient(app)
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


@pytest.fixture
def loaded():
    db, source = FixtureWarehouse(), FixtureSleeper()
    snapshot = db.snapshot()
    league = league_data(source, db, "100", snapshot)
    return league, snapshot, load_context(db, source, league, snapshot)


@pytest.mark.parametrize("size", [2, 4, 6, 8])
@pytest.mark.parametrize("mode", ["fixed", "reseed"])
def test_simulation_probability_invariants(size, mode):
    ids = list(range(1,13))
    league = {"teams": [{"id": rid, "name": str(rid), "members": [{"asset_id": str(rid), "status": "Starter"}]} for rid in ids]}
    profiles = {str(rid): {"expected": rid, "volatility": 5, "position": "QB", "team": "KC"} for rid in ids}
    ctx = dict(regular={1: [(i, i+1, 10, 10) for i in ids[::2]], 2: [(i, i+1, None, None) for i in ids[::2]]},
               completed={1}, observed_through=1, nfl={w: {"KC"} for w in range(2,6)}, profiles=profiles,
               injuries={}, slots=["QB"], playoff_start=3, playoff_size=size)
    result = simulate(league, ctx, 1000, 81, mode)
    repeated = simulate(league, ctx, 1000, 81, mode)
    assert result["teams"] == repeated["teams"]
    assert result["completed_weeks"] == [1]
    assert sum(row["playoffs"]["probability"] for row in result["teams"]) == pytest.approx(size)
    assert sum(row["championship"]["probability"] for row in result["teams"]) == pytest.approx(1.)
    for row in result["teams"]:
        assert sum(row["seed_distribution"]) == pytest.approx(1.)
        assert sum(r["probability"] for r in row["record_distribution"]) == pytest.approx(1.)
        assert all(record["ties"] >= 1 for record in row["record_distribution"])
        for metric in ("playoffs", "championship"):
            info = row[metric]
            assert info["sampling_interval"][0] <= info["probability"] + 1e-12
            assert info["probability"] <= info["sampling_interval"][1] + 1e-12


def test_legal_lineup_respects_byes_injuries_and_negative_scores():
    profile = {key: {"expected": score, "position": pos, "team": nfl}
               for key, score, pos, nfl in [("1", 15, "QB", "KC"), ("2", 10, "QB", "BUF"),
                                            ("3", 7, "TE", "KC"), ("4", -3, "K", "KC"),
                                            ("5", -4, "D/ST", "KC"), ("6", 35, "TE", "KC")]}
    members = [dict(asset_id=key, status="Taxi" if key == "6" else "Bench") for key in profile]
    assert lineup(members, ["QB","SUPER_FLEX","K","D/ST"], profile, {"KC"}, {}) == ["1","3","4","5"]
    assert lineup(members, ["QB","SUPER_FLEX","K","D/ST"], profile, {"KC","BUF"}, {"1":"out"}) == ["2","3","4","5"]


def test_completed_games_and_completed_playoffs_are_observed(loaded):
    league, _, context = loaded
    context["completed"] = set(context["regular"])
    context["regular"] = {w: [(a,b,20,30) for a,b,_,_ in matches] for w,matches in context["regular"].items()}
    context["actual_playoffs"] = {"qualified": {1,2}, "champion": 2}
    result = simulate(league, context, 500, 12, "unconfirmed")
    assert result["teams"][1]["expected_wins"] == len(context["regular"])
    assert result["teams"][1]["championship"] == {"probability": 1., "sampling_interval": None}
    assert result["playoff_source"] == "observed Sleeper bracket"
    assert not result["remaining_weeks"]


def test_division_qualifiers_and_median_games():
    ids = list(range(1,9))
    league = {"teams": [{"id": rid, "name": str(rid), "members": []} for rid in ids]}
    context = dict(regular={1: [(1,8,100,1), (2,7,90,2), (3,6,80,3), (4,5,70,4)]},
                   completed={1}, observed_through=1, nfl={w: {"KC"} for w in range(2,5)}, profiles={},
                   injuries={}, slots=["QB"], playoff_start=2, playoff_size=6, median_game=True,
                   divisions={rid: 1 if rid < 5 else 2 if rid < 7 else 3 for rid in ids})
    rows = simulate(league, context, 100, 42, "fixed")["teams"]
    assert rows[0]["expected_wins"] == 2
    assert rows[6]["expected_wins"] == 0
    assert rows[0]["seed_distribution"][0] == 1.
    assert rows[4]["seed_distribution"][1] == 1.
    assert rows[6]["seed_distribution"][2] == 1.
    assert rows[1]["seed_distribution"][3] == 1.
    assert sum(row["playoffs"]["probability"] for row in rows) == pytest.approx(6)


def test_in_progress_bracket_does_not_replay_completed_rounds():
    raw = [dict(r=1,m=1,t1=1,t2=4,w=4), dict(r=1,m=2,t1=2,t2=3,w=2),
           dict(r=2,m=3,t1=4,t2=2,t1_from={"w":1},t2_from={"w":2},w=None,p=1)]
    bracket = fixed_bracket(raw, [1,2,3,4,5,6], 4, 14, 14)
    assert bracket["final"] == 3
    assert fixed_bracket(raw, [1,2,3,4,5,6], 4, 14, 15) is None
    teams = [{"id": rid, "name": str(rid), "members": []} for rid in range(1,7)]
    context = dict(regular={1: [(1,6,40,10),(2,5,30,10),(3,4,20,10)]},completed={1},observed_through=14,
                   nfl={15: {"KC"}},profiles={},injuries={},slots=["QB"],playoff_start=14,playoff_size=4,
                   running_bracket=bracket)
    outcome = simulate({"teams": teams}, context, 100, 4, "fixed")
    assert outcome["playoff_weeks"] == [15]
    assert outcome["teams"][0]["championship"]["probability"] == 0
    assert outcome["teams"][1]["championship"]["probability"] == 1
    assert outcome["teams"][3]["playoffs"]["probability"] == 1
    assert outcome["teams"][4]["playoffs"]["probability"] == 0


def test_risk_is_chronological_and_preserves_negative_scores():
    ids = list("ab")
    assets = {key: {"team":"KC","position":"K","projections":[]} for key in ids}
    records = {key: [(2025, week, -12+week%5) for week in range(1,19)] for key in ids}
    profiles = forecast_risk(assets, records, {}, 12, 13)
    row = profiles["a"]
    assert row["expected"] < 0
    assert row["interval_80"][0] <= row["median"] <= row["interval_80"][1] < 0
    assert row["baseline_validation"]["sample_size"] > 0
    assert row["calibration_sample"] >= 15
    sparse = forecast_risk(assets, {"a": records["a"][:2]}, {}, 12, 13)
    assert sparse["a"]["interval_80"] is None
    assert sparse["a"]["volatility"] >= 0
    assert "b" not in sparse


def test_strategy_contrasting_teams_and_missing_coverage(loaded):
    league, snapshot, context = loaded
    sim = simulate(league, context, 100, 12, "unconfirmed")
    rows = strategy(league, snapshot, sim, context["profiles"], contender=.60, rebuild=.40)["teams"]
    assert all(row["current"]["score"] is not None for row in rows)
    assert rows[0]["strategy_version"] == "competitiveness-v1"
    assert all(row["reasons"] and row["risk_sample"] for row in rows)
    league["teams"][0]["members"] = []
    row = strategy(league, snapshot)["teams"][0]
    assert row["classification"] == "insufficient coverage"
    assert row["score"] is None


def test_pick_valuation_orders_and_ownership():
    year_one = pick_curve(2027, 1, 12, 2026, 100, .85)
    assert year_one == sorted(year_one, reverse=True)
    assert year_one[-1] > pick_curve(2027, 2, 12, 2026, 100, .85)[0]
    assert year_one[0] > pick_curve(2029, 1, 12, 2026, 100, .85)[0]
    with pytest.raises(DataError):
        pick_curve(2027, 1, 1, 2026, 100, .85)
    snapshot = heuristic_picks(fixture_snapshot())
    first = snapshot["picks"]["2027-1-0-round"]
    assert first["value_range"][0] < first["trade_value"] < first["value_range"][1]
    trades = [{"season": "2027","round": 1,"roster_id": 1,"owner_id": 2}]
    owned, missing = owned_picks([1,2], 1, 2026, trades, [], snapshot["picks"])
    pick = next(p for p in owned[2] if p["id"] == "2027-1-1")
    assert not missing and pick["original_roster_id"] == 1 and pick["current_roster_id"] == 2 and pick["slot"] is None


def test_recommendations_use_owned_multi_asset_packages_and_paired_draws(loaded):
    league, snapshot, context = loaded
    old = deepcopy(league)
    snapshot = heuristic_picks(snapshot)
    args = (league,snapshot,context,1,2,.25,100,42,"fixed",[])
    first = recommend(*args)
    second = recommend(*args)
    assert first == second
    assert league == old
    assert first["items"] and first["shortlisted"] <= 5
    assert any(len(side) == 2 for row in first["items"] for side in row["legs"])
    assert [item["score"] for item in first["items"]] == sorted((item["score"] for item in first["items"]), reverse=True)
    for row in first["items"]:
        assert row["imbalance"] <= .25
        pick_tiers = [{tuple(leg["identity"].split("-")[:2]) for leg in side if leg["kind"] == "pick"}
                      for side in row["legs"]]
        assert not pick_tiers[0].intersection(pick_tiers[1])
        for team, side, effects in zip(old["teams"], row["legs"], row["paired_outcomes"]):
            owned = {m["asset_id"] for m in team["members"]} | {p["id"] for p in team["picks"]}
            assert all(leg["identity"] in owned for leg in side)
            assert effects["expected_wins"]["paired_sampling_se"] >= 0
    with pytest.raises(DataError):
        recommend(league,snapshot,context,1,1,.25,100,42,"fixed",[])
    for team in league["teams"]:
        team["picks"] = []
    without_picks = recommend(*args)
    assert all(leg["kind"] == "asset" for row in without_picks["items"] for side in row["legs"] for leg in side)


def test_api_workflow_and_limits(client):
    path = "/api/leagues/100/season-outlook"
    response = client.get(path, params={"trials": 100, "seed": 15, "bracket": "fixed"})
    assert response.status_code == 200, response.json()
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    simulation = data["simulation"]
    assert data["profile"]["scoring"] == {"rec": 1, "bonus_rec_te": 1}
    assert simulation["completed_weeks"] == list(range(1,13))
    assert simulation["remaining_weeks"] == [13,14]
    assert simulation["teams"][1]["expected_wins"] >= 12
    assert client.get(path, params={"trials": 5001}).status_code == 422
    assert client.get(path, params={"seed": -1}).status_code == 422
    assert client.get(path).json()["simulation"]["teams"][0]["playoffs"]["probability"] == 1
    risk = client.get(f"/api/assets/{IDS[0]}/risk").json()
    assert risk["injury_status"] == "questionable" and risk["availability_assumption"] == .70
    assert client.get(f"/api/assets/{IDS[4]}/risk").json()["risk"]["position"] == "K"
    bounds = client.get("/api/draft-picks", params={"method": "heuristic"}).json()["items"][0]["value_range"]
    assert bounds[0] <= bounds[1]
    picks = client.post("/api/trades/evaluate", json={
        **{k: CONFIG[k] for k in ("player_run_id", "scoring_settings_id", "pick_run_id")},
        "side_a":[{"kind":"pick","id":"2027-1-0-early"}],
        "side_b":[{"kind":"pick","id":"2028-1-0-late"}],
        "pick_method":"heuristic",
    })
    assert picks.status_code == 200
    assert picks.json()["result"]["side_a_value"] > picks.json()["result"]["side_b_value"]
    suggestion = client.get("/api/leagues/100/trade-recommendations", params={
        "roster_a":1,"roster_b":2,"fairness":.25,"trials":100,"bracket":"fixed",
    })
    assert suggestion.status_code == 200 and suggestion.json()["result"]["items"]


def test_missing_schedule_unsupported_rules_and_public_scoping(client):
    class Unsupported(FixtureSleeper):
        def get(self, path):
            if path=="league/200":
                raise DataError("Sleeper record was not found",404,"sleeper_not_found")
            value = super().get(path)
            if path=="league/100":
                value["settings"]["best_ball"] = 1
            return value
    app.dependency_overrides[sleeper] = Unsupported
    assert client.get("/api/leagues/100/season-outlook").json()["error"]["code"] == "unsupported_rules"
    assert client.get("/api/leagues/200/season-outlook").status_code == 404
    with pytest.raises(DataError, match="complete head-to-head schedule"):
        regular_matchups(FixtureSleeper(),"100",[1,2,3],[1],{1})


@pytest.mark.parametrize("current,future,eliminated,expected", [
    (.65, .65, False, "contender"),
    (.65, .64, False, "contender \u2014 win now"),
    (.64, .65, False, "middle / retool"),
    (.25, .25, False, "rebuilder"),
    (.25, .26, False, "middle / retool"),
    (.90, .90, True, "middle / retool"),
    (None, .90, False, "middle / retool"),
    (None, .25, False, "insufficient coverage"),
    (.90, None, False, "insufficient coverage"),
])
def test_strategy_thresholds(current, future, eliminated, expected):
    from src.application.strategy import classify
    assert classify(current, future, eliminated) == expected


def test_strategy_coverage_ties_and_qualification_only(loaded):
    from src.application.strategy import relative
    assert relative(20, [20, 20]) == .5
    assert relative(20, [20]) is None
    league, snapshot, context = loaded
    context["playoff_rules"] = dict(context["playoff_rules"], mode=None)
    sim = simulate(league, context, 100, 42, "auto")
    rows = strategy(league, snapshot, sim)["teams"]
    assert all(row["playoffs"] is not None and row["championship"] is None for row in sim["teams"])
    assert all("championship_odds" in row["current"]["missing"] for row in rows)
    assert all(row["current"]["coverage"] == pytest.approx(.80) for row in rows)
    assert sum(row["playoffs"]["probability"] for row in sim["teams"]) == 2
    assert sim["qualification_limitation"] is None and sim["championship_limitation"]
    known = simulate(league, context, 100, 42, "reseed")
    assert sum(row["championship"]["probability"] for row in known["teams"]) == pytest.approx(1)
    assert [row["playoffs"] for row in sim["teams"]] == [row["playoffs"] for row in known["teams"]]
    league["season_status"] = "complete"
    assert all(row["current"]["score"] is None for row in strategy(league, snapshot, known)["teams"])


def test_formula_reconciles_draft_roster_and_trade(client):
    entries = client.get("/api/draft-picks").json()
    assert entries == client.get("/api/draft-picks?method=published").json()
    assert entries["profile"]["pick_valuation_version"] == "heuristic-v1"
    values = {pick["id"]: pick["trade_value"] for pick in entries["items"]}
    data = client.get("/api/leagues/100/analysis").json()
    for team, report in zip(data["league"]["teams"], data["analysis"]["teams"]):
        assert all(pick["trade_value"] == values[pick["valuation_id"]] for pick in team["picks"])
        assert report["draft_value"] == pytest.approx(sum(pick["trade_value"] for pick in team["picks"]))
    owned = data["league"]["teams"][0]["picks"][0]
    trade = client.post("/api/trades/evaluate", json={
        **{key: CONFIG[key] for key in ("player_run_id", "pick_run_id", "scoring_settings_id")},
        "league_id":"100", "roster_a":1, "roster_b":2,
        "side_a":[{"kind":"pick","id":owned["id"],"scenario":"early"}],
        "side_b":[{"kind":"asset","id":IDS[6]}],
    }).json()["result"]
    scenario_id = f'{owned["year"]}-{owned["round"]}-0-early'
    assert trade["side_a_value"] == pytest.approx(values[scenario_id])
    assert trade["legs"][0][0]["trade_value"] == pytest.approx(values[scenario_id])


def test_six_team_fixed_and_reseed_branches_diverge():
    import numpy as np
    seeds = np.array([[0, 1, 2, 3, 4, 5]])
    weeks = [np.array([[-1, -1, 9, 0, 10, 0]]),
             np.array([[10, 3, 20, -1, 2, 0]]),
             np.array([[30, 5, 20, -1, 25, 0]])]
    from src.application.season import playoff
    assert playoff(seeds, weeks.copy(), 6, False).tolist() == [2]
    assert playoff(seeds, weeks.copy(), 6, True).tolist() == [0]


def test_imported_playoff_seeding_and_qualification_only_field_sizes():
    from src.application.league import playoff_rules

    teams = [{"division": None} for _ in range(8)]
    raw = {"playoff_teams": 5, "league_average_match": 1, "divisions": 0,
           "playoff_round_type": 2, "playoff_seed_type": 1}
    imported = playoff_rules(raw, teams)
    assert imported["mode"] == "reseed"
    assert imported["single_week"] is False
    assert imported["qualification_reason"] is None
    assert playoff_rules(dict(raw, playoff_seed_type=17), teams)["mode"] is None
    assert playoff_rules(dict(raw, playoff_teams=9), teams)["qualification_reason"]


def test_qualification_locks_are_conservative_with_divisions():
    import numpy as np
    from src.application.season import qualification_locks

    assert qualification_locks([1, 2, 3, 4], np.array([20, 18, 10, 9]), 1, 2, {}) == {
        1: True, 2: True, 3: False, 4: False,
    }
    divisions = {1: 1, 2: 1, 3: 2, 4: 2}
    assert qualification_locks([1, 2, 3, 4], np.array([21, 18, 10, 9]), 1, 2, divisions) == {
        1: True, 2: False,
    }


def test_recommendations_share_strategy_with_overview_and_reload(client):
    params = {"trials": 100, "seed": 42, "bracket": "auto"}
    outlook = client.get("/api/leagues/100/season-outlook", params=params).json()
    result = client.get("/api/leagues/100/trade-recommendations", params={
        **params, "roster_a": 1, "roster_b": 2, "fairness": .25, "strategy_trials": 100,
    }).json()
    assert result["strategy"] == outlook["strategy"]
    assert result["result"]["items"]
    item = result["result"]["items"][0]
    legs = [[{"kind": leg["kind"], "id": leg["identity"]} for leg in side] for side in item["legs"]]
    reloaded = client.post("/api/trades/evaluate", json={
        **{key: CONFIG[key] for key in ("player_run_id", "pick_run_id", "scoring_settings_id")},
        "league_id": "100", "roster_a": 1, "roster_b": 2,
        "side_a": legs[0], "side_b": legs[1],
    }).json()["result"]
    assert reloaded["legs"] == [[{k: v for k, v in leg.items() if k != "weekly_risk"}
                                  for leg in side] for side in item["legs"]]
    for recommended, manual in zip(item["teams"], reloaded["teams"]):
        assert recommended["before"] == manual["before"]
        assert recommended["after"] == manual["after"]
        assert recommended["strategy"]["after"]["future"] == manual["strategy"]["after"]["future"]
