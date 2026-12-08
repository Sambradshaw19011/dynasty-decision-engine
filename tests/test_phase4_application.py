from itertools import permutations
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from src.application.analysis import optimize
from src.application.api import app, warehouse
from src.application.data import DataError, request
from src.application.league import differences, owned_picks, roster_layout
from application_fixture import CONFIG, IDS, PICK_RUN, RUN, SCORING, FixtureWarehouse, fixture_snapshot, install_fixture


@pytest.fixture
def client():
    install_fixture()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def payload(side_a=None,side_b=None,**fields):
    return dict(player_run_id=RUN,pick_run_id=PICK_RUN,scoring_settings_id=SCORING,
                side_a=side_a or [{"kind":"asset","id":IDS[0]}],
                side_b=side_b or [{"kind":"pick","id":"2027-1-1-exact"}],**fields)


def test_api_identity_pagination_and_history(client):
    assert client.get("/api/health").json()=={"status":"ok"}
    assert client.get("/api/ready").json()["status"]=="ready"
    assert client.get("/api/assets?limit=101").status_code==422
    rows=client.get("/api/assets?limit=2&offset=2").json()
    assert rows["total"]==30 and len(rows["items"])==2
    defenses=client.get("/api/rankings?pos=DST").json()["items"]
    assert all(a["team_id"] and not a["player_id"] for a in defenses)
    assert len(client.get(f"/api/assets/{IDS[5]}/projections").json()["items"])==4
    assert client.get(f"/api/assets/{IDS[5]}/history").json()["total_points"]==10
    assert client.get(f"/api/assets/{IDS[5]}/history?season=2030").status_code==422
    assert client.get("/api/assets?team=BUF").json()["items"]==[a for a in defenses if a["team"]=="BUF"]
    coverage = client.get("/api/profile").json()["draft_coverage"]
    assert coverage == {"years": [2027, 2028, 2029], "rounds": [1], "exact": True, "estimated": True}


def test_rankings_sort_full_dataset_and_keep_nulls_last(client):
    class MissingValues(FixtureWarehouse):
        def snapshot(self):
            data = super().snapshot()
            data["assets"][IDS[0]]["trade_eligible"] = False
            data["assets"][IDS[1]]["projections"][0]["projected_points"] = None
            return data
    app.dependency_overrides[warehouse] = MissingValues
    for sort, null_id in (("value", IDS[0]), ("h0", IDS[1])):
        for descending in (True, False):
            params = {"sort": sort, "limit": 25, "descending": descending}
            first = client.get("/api/rankings", params=params).json()["items"]
            last = client.get("/api/rankings", params={**params, "offset": 25}).json()["items"]
            assert last[-1]["asset_id"] == null_id
            keys = [row["trade_value"] if sort == "value" else row["projections"][0]["projected_points"]
                    for row in (first + last)[:-1]]
            assert keys == sorted(keys, reverse=descending)


def test_roster_display_preserves_duplicate_slots_and_capacity_states():
    layout = roster_layout(
        {"players": ["1", "2", "3", "4", "5", "6"], "starters": ["1", "0", "2", "3"],
         "reserve": ["4"], "taxi": ["4", "5"]},
        ["QB", "WR", "WR", "SUPER_FLEX", "BN"], {"reserve_slots": 0, "taxi_slots": 0},
    )
    assert layout["starting_positions"] == ["QB", "WR", "WR", "SUPER_FLEX"]
    assert layout["starters"] == ["1", None, "2", "3"]
    assert (layout["bench"], layout["ir"], layout["taxi"]) == (["6"], ["4"], ["5"])
    assert layout["capacity"]["ir"] == {"used": 1, "total": 0}
    assert layout["capacity"]["taxi"] == {"used": 1, "total": 0}
    assert layout["capacity"]["active"] == {"used": 4, "total": 5}
    assert layout["capacity"]["starting"] == {"used": 3, "total": 4}
    missing = roster_layout({"players": ["1"]}, ["QB"], {})
    assert missing["starters"] is None
    assert missing["capacity"]["starting"] == {"used": None, "total": 1}
    assert missing["capacity"]["bench"] == {"used": None, "total": 0}
    assert missing["capacity"]["ir"] == {"used": 0, "total": None}


def test_starting_capacity_excludes_bench_and_reports_incomplete_assignments():
    players = [str(player) for player in range(1, 21)]
    positions = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "FLEX", "SUPER_FLEX", "K", "DEF"] + ["BN"] * 9
    layout = roster_layout({"players": players, "starters": players[:11]}, positions, {})
    assert layout["capacity"]["starting"] == {"used": 11, "total": 11}
    assert layout["capacity"]["bench"] == {"used": 9, "total": 9}
    truncated = roster_layout({"players": players, "starters": players[:10]}, positions, {})
    assert truncated["capacity"]["starting"] == {"used": None, "total": 11}
    overfull = roster_layout({"players": players, "starters": players[:12]}, positions, {})
    assert overfull["capacity"]["starting"] == {"used": 12, "total": 11}


def test_api_import_and_trade(client):
    imported=client.post("/api/leagues/import",json={"username":"fixture"})
    assert imported.json()["items"][0]["id"]=="100"
    assert client.post("/api/leagues/import",json={"username":"x","league_id":"12"}).status_code==422
    assert client.post("/api/leagues/import",json={"league_id":"100"}).status_code==200
    mismatch = client.post("/api/leagues/import",json={"league_id":"100","season":2025})
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "league_season_mismatch"
    roster=client.get("/api/leagues/100/analysis").json()
    assert roster["league"]["compatible"]
    assert len(roster["analysis"]["teams"])==2
    assert roster["league"]["scoring_settings"]["bonus_rec_te"] == 1
    assert "SUPER_FLEX" in roster["league"]["roster_positions"]
    assert {"team", "birth_date"} <= roster["league"]["teams"][0]["members"][0].keys()
    assert client.get("/api/rosters/1/analysis?league_id=100").json()["analysis"]["unpriced_assets"]==0
    out=client.post("/api/trades/evaluate",json=payload()).json()["result"]
    assert out["side_a_value"]==100 and out["side_b_value"]==42.5
    out=client.post("/api/trades/evaluate",json=payload(side_b=[{"kind":"asset","id":IDS[6]}],
        league_id="100",roster_a=1,roster_b=2))
    assert out.status_code==200 and len(out.json()["result"]["teams"][0]["starter_deltas"])==4
    out=client.post("/api/trades/evaluate",json=payload(side_b=[{"kind":"asset","id":IDS[1]}],
        league_id="100",roster_a=1,roster_b=2))
    assert out.json()["error"]["code"]=="ownership"


def test_trade_duplicate_stale_out_of_calendar_and_limits(client):
    duplicate={"kind":"asset","id":IDS[0]}
    assert client.post("/api/trades/evaluate",json=payload(side_b=[duplicate])).json()["error"]["code"]=="duplicate_leg"
    p=payload();p["pick_run_id"]=SCORING
    assert client.post("/api/trades/evaluate",json=p).status_code==409
    assert client.post("/api/trades/evaluate",json=payload(
        side_b=[{"kind":"pick","id":"2032-1-1-exact"}])).json()["error"]["code"]=="unpriced_leg"
    assert client.post("/api/trades/evaluate",content="x"*33000).status_code==413
    assert client.post("/api/trades/evaluate",json=payload(side_b=[
        {"kind":"pick","id":"2027-1-0-round"},{"kind":"pick","id":"2027-1-1-exact"}
    ])).json()["error"]["code"]=="duplicate_leg"


def test_stale_pick_response(client):
    class Stale(FixtureWarehouse):
        def snapshot(self):
            s=super().snapshot()
            s["profile"]["pick_status"]="stale"
            s["picks"]={}
            return s
    app.dependency_overrides[warehouse]=Stale
    response=client.get("/api/draft-picks").json()
    assert response["status"]=="stale" and response["items"]==[]


def test_lineup_optimizer_matches_exhaustive_fixture_and_handles_empty():
    assets=list(fixture_snapshot()["assets"].values())[:8]
    slots=["QB","SUPER_FLEX","K","D/ST"]
    groups=[{"QB"},{"QB","RB","WR","TE"},{"K"},{"D/ST"}]
    best=max(sum(a["projections"][0]["projected_points"] for a in chosen)
             for chosen in permutations(assets,4) if all(a["position"] in group for a,group in zip(chosen,groups)))
    actual=optimize(assets,slots,0)
    assert actual["points"]==best
    assert len({x["asset_id"] for x in actual["starters"]})==4
    assert optimize([],slots,0)["filled"]==0


def test_optimized_lineup_ppg_uses_matching_horizon_and_optional_rates():
    kicker, defense = [fixture_snapshot()["assets"][asset_id] for asset_id in IDS[4:6]]
    kicker["projections"][0].update(projected_points=35, projected_games=5)
    kicker["projections"][1].update(projected_points=120, projected_games=0)
    defense["projections"][0].update(projected_points=40)
    defense["projections"][1].update(projected_points=102, projected_games=17, projected_points_per_game=8)
    slots = ["K", "D/ST", "QB"]
    current = optimize([kicker, defense], slots, 0)
    future = optimize([kicker, defense], slots, 1)
    assert current["filled"] == future["filled"] == 2
    assert [row["points_per_game"] for row in current["starters"]] == [7, None, None]
    assert [row["points_per_game"] for row in future["starters"]] == [None, 8, None]


def test_format_and_unknown_pick_order():
    league=dict(total_rosters=2,roster_positions=["QB","SUPER_FLEX","K","DEF","BN"],scoring_settings={"rec":1,"bonus_rec_te":1})
    assert not differences(league,CONFIG)
    assert differences(dict(league,scoring_settings={"rec":.5}),CONFIG)
    trade=dict(season="2027",round=1,roster_id=1,owner_id=2)
    picks,unknown=owned_picks([1,2],1,2026,[trade,trade],[],fixture_snapshot()["picks"])
    assert unknown==0
    owned=next(p for p in picks[2] if p["id"]=="2027-1-1")
    assert owned["slot"] is None and owned["valuation_id"]=="2027-1-0-round"
    assert not any(p["id"]=="2027-1-1" for p in picks[1])


def test_retry_and_credential_isolation(client):
    statuses=iter([503,429,200])
    source=httpx.Client(base_url="https://example.org/",transport=httpx.MockTransport(
        lambda req:httpx.Response(next(statuses),json={"ok":True})))
    assert request(source,"fixture")=={"ok":True}
    source=httpx.Client(base_url="https://example.org/",transport=httpx.MockTransport(
        lambda req:httpx.Response(504,json={"secret":"private"})))
    with pytest.raises(DataError,match="temporarily unavailable") as caught:
        request(source,"fixture")
    assert "private" not in str(caught.value)
    root=Path("frontend")
    assert "SUPABASE_SERVICE_ROLE_KEY" not in "".join(p.read_text(encoding="utf-8") for p in (root/"src").glob("*.tsx"))
    assert "SUPABASE_SERVICE_ROLE_KEY" not in client.get("/api/profile").text



def test_roster_trade_scenario_and_duplicate_ownership(client):
    owned={"kind":"pick","id":"2027-1-1","scenario":"early"}
    result=client.post("/api/trades/evaluate",json=payload(side_a=[owned],
        side_b=[{"kind":"asset","id":IDS[6]}],league_id="100",roster_a=1,roster_b=2))
    assert result.status_code==200
    assert "early" in result.json()["result"]["legs"][0][0]["name"]
    assert client.post("/api/trades/evaluate",json=payload(side_a=[owned])).status_code==422
