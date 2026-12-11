from uuid import UUID

from fastapi.testclient import TestClient
import pytest
import pandas as pd

from application_fixture import IDS, SCORING, FixtureSleeper, FixtureWarehouse, fixture_snapshot, install_fixture
from src.application.analysis import analyze_league, evaluate_trade
from src.application.api import TradeRequest, app, sleeper
from src.application.data import Warehouse
from src.application.league import league_data
from src.application.strategy import strategy
from src.ml.cut_return import cut_events, estimate, roster_assignments


@pytest.fixture
def client_overrides():
    install_fixture()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_roster_identity_is_independent_of_projection_and_refresh():
    class Directory(FixtureWarehouse):
        def sleeper_directory(self, ids):
            return dict(super().sleeper_directory(ids), **{
                "91":dict(full_name="Reserve Veteran", position="QB", injury_status="IR"),
                "92":dict(full_name="Same Name", position="WR"),
                "93":dict(full_name="Same Name", position="WR"),
            })

        def sleeper_mappings(self, ids):
            return dict(super().sleeper_mappings(ids), **{
                "91":(str(UUID(int=91)), "matched"), "93":(None, "ambiguous"),
            })

    class Source(FixtureSleeper):
        def directory(self):
            return dict(super().directory(), **{"94":dict(full_name="New Rookie", position="RB")})

        def get(self, path):
            result = super().get(path)
            if path == "league/100/rosters":
                result[0]["players"].extend(["91", "92", "93", "94", "unknown_1", "0"])
                result[0]["reserve"] = [91]
                result[0]["taxi"] = ["94"]
            return result

    snapshot = fixture_snapshot()
    source, db = Source(), Directory()
    league = league_data(source, db, "100", snapshot)
    members = {member["source_id"]:member for member in league["teams"][0]["members"]}
    assert list(members) == ["1","2","5","BUF","91","92","93","94","unknown_1"]
    assert members["91"]["status"] == "IR"
    assert members["91"]["name"] == "Reserve Veteran"
    assert members["91"]["canonical_player_id"] == str(UUID(int=91))
    assert members["91"]["coverage_reason"] == "no_publication"
    assert members["92"]["coverage_reason"] == "mapping_unavailable"
    assert members["93"]["coverage_reason"] == "ambiguous_mapping"
    assert members["92"]["name"] == members["93"]["name"] == "Same Name"
    assert members["94"]["status"] == "Taxi" and members["94"]["name"] == "New Rookie"
    assert members["5"]["position"] == "K"
    assert members["BUF"]["kind"] == "defense"
    assert members["unknown_1"]["coverage_reason"] == "unknown_id"
    assert all(members[i]["trade_value"] is None for i in ("91","92","93","94","unknown_1"))
    assert league == league_data(source, db, "100", snapshot)
    refreshed = fixture_snapshot()
    refreshed["assets"][str(UUID(int=191))] = dict(refreshed["assets"][IDS[0]],
        asset_id=str(UUID(int=191)), player_id=str(UUID(int=91)))
    rerun = league_data(source, db, "100", refreshed)
    veteran = next(member for member in rerun["teams"][0]["members"] if member["source_id"]=="91")
    assert veteran["name"] == "Reserve Veteran" and veteran["mapping"] == "priced"
    assert veteran["asset_id"] == str(UUID(int=191))
    report=analyze_league(rerun,refreshed)["teams"][0]
    assert report["horizons"][0]["missing_projections"] == 3
    assert report["horizons"][0]["league_rank"] is not None
    assert not report["horizons"][0]["complete"]
    classifications = strategy(rerun,refreshed)["teams"]
    assert all(row["classification"] != "insufficient coverage" for row in classifications)
    assert "4 roster assets have no modeled trade value." in classifications[0]["reasons"]


def test_usage_keeps_zero_distinct_from_missing(client_overrides):
    client = client_overrides
    row = client.get(f"/api/assets/{IDS[0]}/usage").json()
    assert row["efficiency"] == {"yards_per_attempt":6.0,"yards_per_carry":0.0,"yards_per_target":None}
    assert client.get(f"/api/assets/{IDS[4]}/usage").json()["status"] == "unavailable"
    assert client.get(f"/api/assets/{IDS[0]}/usage?season=2030").status_code == 422
    assert client.get(f"/api/assets?search={IDS[0]}").json()["total"] == 1


def test_error_evidence_is_scoped_to_horizon_and_position(client_overrides):
    path = f"/api/assets/{IDS[0]}/projection-evaluation"
    evidence = client_overrides.get(path).json()["items"]
    assert evidence[0]["mae"] == 20 and evidence[0]["algorithm"] == "baseline"
    assert all(row["mae"] is None for row in evidence[1:])
    assert all(row["mae"] is None for row in client_overrides.get(
        f"/api/assets/{IDS[5]}/projection-evaluation").json()["items"])


def test_cut_scenario_uses_completed_return_outcomes_and_keeps_identity():
    roster = pd.DataFrame([
        ("cut",12,"CUT","QB","REG"), ("signed",12,"CUT","QB","REG"),
        ("signed",12,"ACT","QB","REG"), ("cut",13,"DEV","QB","REG"),
    ], columns=["gsis_id","week","status","position","game_type"])
    assert cut_events(roster,12).gsis_id.tolist() == ["cut"]
    assert cut_events(roster,13).empty
    events = [(2022,12,f"peer{i}","QB") for i in range(12)]
    annual = {2021:{}, 2023:{"peer0":(7,100.)}, 2024:{}, 2025:{"veteran":(10,80.)}}
    result = estimate(events,annual,"veteran","QB",12,2026,{0:10.,1:40.,2:50.,3:60.},.85,100,
                      weekly={(2022,"peer0"):[(12,90.),(13,24.)]},as_of=12)
    assert result["sample_size"] == 12
    assert result["historical_return_rate"] == pytest.approx(1/12,abs=1e-6)
    assert result["projected_points"][0] == 2.
    assert result["expected_trade_scale_value"] == pytest.approx((14+60*.85)/12,abs=1e-6)
    assert estimate(events[:-1],annual,"veteran","QB",12,2026,{1:40.,2:50.,3:60.},.85,100) is None

    class CutBridge(FixtureWarehouse):
        def sleeper_mappings(self, ids):
            return dict(super().sleeper_mappings(ids), **{"91":("veteran","matched")})

        def by_ids(self, table, select, column, ids):
            assert list(ids) == ["veteran"]
            return [dict(player_id="veteran",display_name="Fixture Reserve QB",birth_date=None)]

    snapshot = fixture_snapshot()
    db = CutBridge()
    Warehouse.add_cut_assets(db,snapshot["assets"],snapshot["profile"],{
        "veteran":{"position":"QB","status":"estimated","cut_week":12,"scenario":result},
    })
    league = league_data(FixtureSleeper(),db,"101",snapshot)
    member=league["teams"][0]["members"][-1]
    assert member["name"] == "Fixture Reserve QB" and member["cut_return"]["scenario"] == result
    assert member["trade_value"] == result["expected_trade_scale_value"] and member["asset_id"]=="veteran"
    report = analyze_league(league,snapshot)["teams"][0]
    assert report["unpriced_assets"] == 0
    assert report["horizons"][0]["missing_projections"] == 0
    profile=snapshot["profile"]
    proposal=TradeRequest(scoring_settings_id=profile["scoring_settings_id"],player_run_id=profile["player_run_id"],
                          league_id="101",roster_a=1,roster_b=2,
                          side_a=[{"kind":"asset","id":"veteran"}],side_b=[{"kind":"asset","id":IDS[6]}])
    result_trade=evaluate_trade(proposal.model_copy(update={
        "scoring_settings_id":profile["scoring_settings_id"],"player_run_id":profile["player_run_id"],
    }),snapshot,league)
    assert result_trade["side_a_value"] == pytest.approx(member["trade_value"])
    assert result_trade["teams"][1]["after"]["priced_assets"] == result_trade["teams"][1]["before"]["priced_assets"]


def test_roster_assignment_uses_the_exact_forecast_cutoff():
    roster = pd.DataFrame([
        ("vet", 11, "ACT", "WR", "REG", "KC"),
        ("cut", 12, "CUT", "QB", "REG", "BUF"),
        ("signed", 12, "ACT", "WR", "REG", "KC"),
        ("signed", 12, "ACT", "WR", "REG", "BUF"),
        ("returning", 13, "DEV", "WR", "REG", "KC"),
    ], columns=["gsis_id","week","status","position","game_type","team"])
    canonical = {name:name for name in roster.gsis_id}
    assert roster_assignments(roster,canonical,12) == {"signed":None}
    assert roster_assignments(roster,canonical,13) == {"returning":"KC"}


def test_alternate_scoring_binds_snapshot_and_rejects_other_league(monkeypatch):
    alt = str(UUID(int=501))

    class Published(FixtureWarehouse):
        def __init__(self, selection=None):
            self.scoring = selection or SCORING

        def scoring_profiles(self):
            return [*super().scoring_profiles(), {"scoring_settings_id":alt, "scoring":{"rec":.5}}]

        def snapshot(self):
            snapshot = super().snapshot()
            if self.scoring == alt:
                snapshot["profile"].update(scoring_settings_id=alt, scoring={"rec":.5})
                snapshot["assets"][IDS[0]]["trade_value"] = 77
            return snapshot

    monkeypatch.setattr("src.application.api.configured_warehouse", Published)
    app.dependency_overrides[sleeper] = FixtureSleeper
    try:
        with TestClient(app) as client:
            headers = {"X-Scoring-Profile":alt}
            assert len(client.get("/api/scoring-profiles").json()["items"]) == 2
            assert client.get(f"/api/assets/{IDS[0]}",headers=headers).json()["asset"]["trade_value"] == 77
            assert client.get(f"/api/assets/{IDS[0]}").json()["asset"]["trade_value"] == 100
            roster = client.get("/api/leagues/100/analysis",headers=headers).json()
            assert not roster["league"]["compatible"] and roster["analysis"]["teams"] == []
            assert all(m["trade_value"] is None for t in roster["league"]["teams"] for m in t["members"])
            rejected = client.get("/api/profile",headers={"X-Scoring-Profile":str(UUID(int=999))})
            assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "unsupported_scoring"
    finally:
        app.dependency_overrides.clear()
