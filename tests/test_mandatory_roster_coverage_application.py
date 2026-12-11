"""Regression cases for run-scoped mandatory Sleeper coverage."""
from copy import deepcopy
from uuid import UUID

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from application_fixture import IDS, FixtureSleeper, FixtureWarehouse, fixture_snapshot
from src.application.analysis import analyze_league
from src.application.api import app, sleeper, warehouse
from src.application.coverage import covered, validate_league
from src.application.data import CUT_RETURN_METHOD, DataError
from src.application.league import league_data
from src.application.risk import forecast_risk
from src.application.season import lineup
from src.ingestion.nflverse.refresh_player_scores import invalid_refresh_outcomes
from src.ml.cut_return import roster_assignments


def candidate_snapshot():
    snapshot = fixture_snapshot()
    for aid, asset in snapshot["assets"].items():
        for projection in asset["projections"]:
            projection["asset_id"] = aid
    cohorts = {}
    for pos in ("QB","RB","WR","TE","K"):
        evidence = dict(position=pos,status="estimated",team=None,cohort_kind="position",
            scenario=dict(method=CUT_RETURN_METHOD,expected_trade_scale_value=21.,
                          projected_points=[12.,31.,27.,18.],replacement_points=[8.,20.,20.,20.]))
        cohorts[pos] = {kind:evidence for kind in ("limited_history","on_roster","off_roster")}
    snapshot["coverage_evidence"] = dict(method=CUT_RETURN_METHOD,status="ready",positional=cohorts,
        **{key:snapshot["profile"][key] for key in ("scoring_settings_id","season_id","cutoff_week")})
    return snapshot


# The complete set of live Week 13 misses, retained as source identity regressions.
GAPS = {
    "13293":("Ja'Kobi Lane","WR"), "13303":("Cade Klubnik","QB"),
    "13324":("Matt Hibner","TE"), "13424":("Seth McGowan","RB"),
    "13333":("Deion Burks","WR"), "13305":("Mike Washington Jr.","RB"),
    "13268":("Elijah Sarratt","WR"), "13276":("Omar Cooper Jr.","WR"),
    "13302":("Adam Randall","RB"), "13330":("Kenyon Sadiq","TE"),
    "13269":("Fernando Mendoza","QB"), "13329":("Malik Benson","WR"),
}


class CoverageWarehouse(FixtureWarehouse):
    def __init__(self):
        self.current = candidate_snapshot()
        self.mapped = {sid:(str(UUID(int=int(sid))),"matched") for sid in GAPS}

    def snapshot(self):
        return self.current

    def sleeper_directory(self, ids):
        entries = {sid:dict(full_name=name,position=pos,years_experience=0)
                   for sid,(name,pos) in GAPS.items()}
        entries.update({"91":dict(full_name="New kicker",position="K",years_experience=5),
                        "92":dict(full_name="IDP",position="LB")})
        return {**super().sleeper_directory(ids), **{sid:entries[sid] for sid in ids if sid in entries}}

    def sleeper_mappings(self, ids):
        return {**super().sleeper_mappings(ids), **{sid:self.mapped[sid] for sid in ids if sid in self.mapped}}

    def by_ids(self, table, select, column, ids, filters=None, **options):
        if table == "dim_player":
            return [dict(player_id=pid,draft_round=2) for pid in ids]
        return super().by_ids(table,select,column,ids,filters,**options)


class CoverageSleeper(FixtureSleeper):
    def __init__(self, extra=()):
        self.extra = list(extra)
        self.incompatible = False
        self.duplicate = False

    def get(self, path):
        result = super().get(path)
        if path == "league/100/rosters":
            result[0]["players"].extend(self.extra)
            result[0]["reserve"] = self.extra[:1]
            result[0]["taxi"] = self.extra[1:2]
            if self.duplicate:
                result[1]["players"].append("1")
        if path == "league/101" and self.incompatible:
            result["scoring_settings"]["rec"] = 0.5
        return result


def test_live_gaps_get_all_horizons_and_valuation():
    db = CoverageWarehouse()
    snapshot = dict(db.snapshot())
    league = league_data(CoverageSleeper(GAPS),db,"100",snapshot,validate=True)
    assert len(snapshot["assets"]) == len(db.current["assets"]) + len(GAPS)
    members = {m["source_id"]:m for m in league["teams"][0]["members"]}
    for sid in GAPS:
        member = members[sid]
        assert member["canonical_player_id"] == member["asset_id"] == db.mapped[sid][0]
        assert member["trade_value"] == 21
        assert covered(snapshot["assets"][member["asset_id"]])
    assert members["13293"]["status"] == "IR" and members["13303"]["status"] == "Taxi"
    assert members["1"]["asset_id"] == IDS[0]
    assert all(h["missing_projections"] == 0 for team in analyze_league(league,snapshot)["teams"]
               for h in team["horizons"])


def test_import_changes_membership_and_later_prefers_reviewed_canonical_mapping():
    db,source = CoverageWarehouse(),CoverageSleeper()
    first = dict(db.snapshot())
    league_data(source,db,"100",first)
    second = dict(db.snapshot())
    league = league_data(source,db,"101",second)
    kicker = league["teams"][0]["members"][-1]
    provisional_id = kicker["asset_id"]
    assert kicker["source_id"] == "91" and kicker["canonical_player_id"] is None
    assert provisional_id not in first["assets"]
    source.extra.append("91")
    changed = dict(db.snapshot())
    assert league_data(source,db,"100",changed)["teams"][0]["members"][-1]["asset_id"] == provisional_id
    canonical = str(UUID(int=91))
    db.mapped["91"] = (canonical,"matched")
    refreshed = dict(db.snapshot())
    assert league_data(source,db,"101",refreshed)["teams"][0]["members"][-1]["asset_id"] == canonical
    assert provisional_id not in refreshed["assets"]


@pytest.mark.parametrize(("case","reason"), [
    ("ambiguous","ambiguous_mapping"),("unknown","unknown_id"),("idp","unsupported_position"),
    ("duplicate","ambiguous_ownership"),("unavailable","no_publication"),
    ("incomplete","valuation_unavailable"),("nonfinite","valuation_unavailable"),
    ("wrong_run","no_publication"),
])
def test_invalid_coverage_is_rejected(case, reason):
    db,source = CoverageWarehouse(),CoverageSleeper(["13303"])
    if case == "ambiguous":
        db.mapped["13303"] = (None,"ambiguous")
    elif case == "unknown":
        source.extra = ["99999"]
    elif case == "idp":
        source.extra = ["92"]
    elif case == "duplicate":
        source.duplicate = True
    elif case == "unavailable":
        db.current["coverage_evidence"]["positional"].pop("QB")
    elif case == "wrong_run":
        db.current["coverage_evidence"]["cutoff_week"] -= 1
    elif case == "incomplete":
        db.current["assets"][IDS[0]]["projections"].pop()
    elif case == "nonfinite":
        db.current["assets"][IDS[0]]["projections"][0]["projected_points"] = float("inf")
    with pytest.raises(DataError,match=reason):
        league_data(source,db,"100",dict(db.snapshot()),validate=True)


def test_incompatible_league_keeps_unavailable_semantics():
    db,source = CoverageWarehouse(),CoverageSleeper()
    source.incompatible = True
    snapshot = dict(db.snapshot())
    result = league_data(source,db,"101",snapshot)
    assert not result["compatible"]
    assert all(m["trade_value"] is None for team in result["teams"] for m in team["members"])
    assert snapshot["assets"] == db.snapshot()["assets"]


def test_incomplete_live_roster_response_cannot_pass_coverage():
    class IncompleteSource(CoverageSleeper):
        def get(self, path):
            rows = super().get(path)
            return rows[:1] if path.endswith("/rosters") else rows

    db = CoverageWarehouse()
    with pytest.raises(DataError,match="membership is incomplete"):
        league_data(IncompleteSource(),db,"100",dict(db.snapshot()))


def test_rankings_details_trade_and_lineup_use_same_imported_estimate():
    db,source = CoverageWarehouse(),CoverageSleeper()
    app.dependency_overrides.update({warehouse:lambda:db,sleeper:lambda:source})
    try:
        with TestClient(app) as client:
            league = client.get("/api/leagues/101/analysis").json()["league"]
            aid = league["teams"][0]["members"][-1]["asset_id"]
            rankings = client.get("/api/rankings",params={"league_id":"101","search":aid}).json()
            asset = rankings["items"][0]
            assert client.get(f"/api/assets/{aid}?league_id=101").json()["asset"] == asset
            profile = db.snapshot()["profile"]
            values = client.post("/api/trades/evaluate",json=dict(
                player_run_id=profile["player_run_id"],scoring_settings_id=profile["scoring_settings_id"],
                league_id="101",roster_a=1,roster_b=2,side_a=[dict(kind="asset",id=aid)],
                side_b=[dict(kind="asset",id=IDS[6])])).json()
            assert values["result"]["side_a_value"] == asset["trade_value"]
            risk = forecast_risk({aid:asset},{},{13:{"KC"},14:{"BUF"}},12,13)
            assert risk[aid]["expected"] == 6
            assert lineup([league["teams"][0]["members"][-1]],["K"],risk,{"KC"},{}) == [aid]
            assert lineup([league["teams"][0]["members"][-1]],["K"],risk,{"KC"},{aid:"out"}) == []
            assert client.get("/api/leagues/101/season-outlook?trials=100").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_validation_rejects_wrong_target_season():
    db = CoverageWarehouse()
    snapshot = dict(db.snapshot())
    league = league_data(CoverageSleeper(),db,"100",snapshot)
    malformed = deepcopy(snapshot)
    malformed["assets"][IDS[0]]["projections"][0]["target_season_id"] += 1
    with pytest.raises(DataError,match="1:invalid_projection"):
        validate_league(league,malformed)


def test_incomplete_week_14_stays_out_of_week_13_roster_evidence():
    assert not invalid_refresh_outcomes([
        {"week_number":13,"outcome":"refreshed"},
        {"week_number":14,"outcome":"skipped_incomplete_games"},
    ])
    rows = pd.DataFrame([
        ("veteran",13,"ACT","QB","REG","KC"),
        ("rookie",14,"ACT","QB","REG","KC"),
    ],columns=["gsis_id","week","status","position","game_type","team"])
    assert roster_assignments(rows,{"veteran":"v","rookie":"r"},13) == {"v":"KC"}
