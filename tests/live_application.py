"""Authorized read-only smoke. Run against the real ASGI app in CI."""
import json
import os
from statistics import median
from time import perf_counter

from fastapi.testclient import TestClient
from src.application.api import app


def main():
    assert os.environ.get("SUPABASE_SERVICE_ROLE_KEY"), "Live smoke requires server-only credentials"
    with TestClient(app) as client:
        timings={}
        def get(path):
            start=perf_counter()
            response=client.get("/api"+path)
            assert response.status_code==200,(path,response.status_code,response.text[:400])
            timings.setdefault(path,[]).append(round(perf_counter()-start,3))
            return response.json()
        def post(path,body):
            response=client.post("/api"+path,json=body)
            assert response.status_code==200,(path,response.status_code,response.text[:400])
            return response.json()
        assert get("/ready")["status"]=="ready"
        record=get("/profile")
        p=record["profile"]
        assert p["pick_status"]=="current"
        assert len(p["models"])>=3
        for pos in ("QB","RB","WR","TE","K","D/ST"):
            a=get("/assets?limit=1&pos="+pos)["items"][0]
            assert len(get(f"/assets/{a['asset_id']}/projections")["items"])==4
            assert (a["team_id"] is not None)==(pos=="D/ST")
            if pos=="D/ST":
                assert get(f"/assets/{a['asset_id']}/history")["status"]=="observed"
        imported=post("/leagues/import",{"league_id":p["league_id"]})
        assert imported["items"][0]["id"]==p["league_id"]
        data=get(f"/leagues/{p['league_id']}/analysis")
        assert data["league"]["compatible"],data["league"]["differences"]
        assert len(data["analysis"]["teams"])==p["teams"]
        members=[member for team in data["league"]["teams"] for member in team["members"]]
        if os.environ.get("PHASE7_LAUNCH_AUDIT") == "1":
            assert p["league_id"]=="1312103420571705344"
            roster=next(team for team in data["league"]["teams"] if team["id"]==3)
            jones=next(member for member in roster["members"] if member["source_id"]=="5870")
            assert jones["name"]=="Daniel Jones" and jones["position"]=="QB"
            assert all(member["kind"]!="unknown" for member in members)
            for _ in range(3):
                get(f"/leagues/{p['league_id']}/analysis")
        a,b=data["league"]["teams"][:2]
        def pick_asset(team):
            return next(x["asset_id"] for x in team["members"] if x["trade_value"] is not None)
        asset=get(f"/assets/{pick_asset(a)}")["asset"]
        qb=get("/assets?limit=1&pos=QB")["items"][0]
        usage=get(f"/assets/{qb['asset_id']}/usage")
        assert usage["status"]=="observed"
        evaluation=get(f"/assets/{qb['asset_id']}/projection-evaluation")
        assert len(evaluation["items"])==4 and all(row["mae"] is not None for row in evaluation["items"])
        pick=get("/draft-picks?estimate=exact&limit=1")["items"][0]
        base=dict(player_run_id=p["player_run_id"],pick_run_id=p["pick_run_id"],
                  scoring_settings_id=p["scoring_settings_id"],side_a=[{"kind":"asset","id":asset["asset_id"]}])
        free=post("/trades/evaluate",dict(base,side_b=[{"kind":"pick","id":pick["id"]}]))["result"]
        aware=post("/trades/evaluate",dict(base,league_id=p["league_id"],roster_a=a["id"],roster_b=b["id"],
                  side_b=[{"kind":"asset","id":pick_asset(b)}]))["result"]
        assert len(aware["teams"])==2
        dated=get(f"/rosters/{a['id']}/analysis?league_id={p['league_id']}")["analysis"]
        print(json.dumps({"counts":record["counts"],"player_run":p["player_run_id"],"pick_run":p["pick_run_id"],
              "cutoff":{"season":p["season_id"],"week":p["cutoff_week"]},
              "trade":{"asset":asset["name"],"pick":pick["id"],"side_a":free["side_a_value"],
                       "side_b":free["side_b_value"]},
              "roster_assets":len(members),"roster":{"id":a["id"],"priced":dated["priced_assets"],"unpriced":dated["unpriced_assets"],
                        "starter_points":[h["points"] for h in dated["horizons"]],
                        "filled":[h["filled"] for h in dated["horizons"]],
                        "trade_delta":aware["teams"][0]["starter_deltas"]},
              "http_get_seconds":{path: {"samples":samples,"median":median(samples)}
                                  for path,samples in timings.items()}},sort_keys=True))


if __name__=="__main__":
    main()
