"""FastAPI routes for the read-only Dynasty Decision Engine application."""
import os
from asyncio import timeout
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Path as RoutePath, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from .analysis import evaluate_trade
from .advanced import latest_injuries, load_context, nfl_schedule
from .strategy import strategy, strategy_summary
from .data import DataError, Sleeper, Warehouse, position, team_code
from .league import import_leagues, league_data
from .pick_scenarios import PICK_VALUATION_VERSION, heuristic_picks
from .recommendations import recommend
from .risk import availability, forecast_risk, histories
from .season import simulate

LeagueID = Annotated[str, RoutePath(pattern=r"^[0-9]{1,25}$")]
Offset = Annotated[int, Query(ge=0,le=5000)]
Limit = Annotated[int, Query(ge=1,le=100)]
Season = Annotated[int, Query(ge=2005,le=2100)]
LeagueQuery = Annotated[str|None, Query(pattern=r"^[0-9]{1,25}$")]
Bracket = Literal["auto", "unconfirmed", "fixed", "reseed"]
Seed = Annotated[int, Query(ge=0,le=4294967295)]
ANALYTICS_CAPACITY = BoundedSemaphore(2)


class ImportRequest(BaseModel):
    username: str|None = Field(default=None,pattern=r"^[A-Za-z0-9_-]{1,32}$")
    league_id: str|None = Field(default=None,pattern=r"^[0-9]{1,25}$")
    season: int|None = Field(default=None,ge=2005,le=2100)

    @model_validator(mode="after")
    def one_selector(self):
        if bool(self.username)==bool(self.league_id):
            raise ValueError("Provide a username or a league ID")
        return self


class Leg(BaseModel):
    kind: Literal["asset","pick"]
    id: str = Field(pattern=r"^[A-Za-z0-9-]{1,64}$")
    scenario: Literal["round","early","mid","late"]|None = None


class TradeRequest(BaseModel):
    player_run_id: UUID
    scoring_settings_id: UUID
    pick_run_id: UUID|None=None
    side_a: list[Leg] = Field(min_length=1,max_length=12)
    side_b: list[Leg] = Field(min_length=1,max_length=12)
    fairness_band: float = Field(default=.1,ge=0,le=.5,allow_inf_nan=False)
    pick_method: Literal["published", "heuristic"] = "published"
    league_id: str|None = Field(default=None,pattern=r"^[0-9]{1,25}$")
    roster_a: int|None = Field(default=None,ge=1,le=100)
    roster_b: int|None = Field(default=None,ge=1,le=100)

    @model_validator(mode="after")
    def compatible_selectors(self):
        selected = (self.league_id,self.roster_a,self.roster_b)
        if any(selected) and not all(selected):
            raise ValueError("Roster trades require a league and two rosters")
        return self


@lru_cache(maxsize=33)
def configured_warehouse(scoring_id=None):
    return Warehouse(scoring_id)


def warehouse(x_scoring_profile: Annotated[UUID | None, Header()]=None):
    default = configured_warehouse()
    if x_scoring_profile is None:
        return default
    selected = str(x_scoring_profile)
    if not any(row["scoring_settings_id"] == selected for row in default.scoring_profiles()):
        raise DataError("The selected scoring configuration has no current publication",422,"unsupported_scoring")
    return default if default.scoring == selected else configured_warehouse(selected)


@lru_cache
def sleeper():
    return Sleeper()


class BodyLimit:
    def __init__(self, app):
        self.app=app

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or scope["method"]!="POST":
            await self.app(scope,receive,send)
            return
        body = bytearray()
        try:
            async with timeout(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > 32768:
                        await JSONResponse({"error":{"code":"request_limit","detail":"Request exceeds 32 KiB"}},413)(scope,receive,send)
                        return
                    body.extend(chunk)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            await JSONResponse({"error":{"code":"request_timeout","detail":"Request body timed out"}},408)(scope,receive,send)
            return
        pending = {"type": "http.request", "body": bytes(body), "more_body": False}

        async def replay():
            nonlocal pending
            if pending is None:
                return await receive()
            message, pending = pending, None
            return message

        await self.app(scope,replay,send)


load_dotenv()
app=FastAPI(title="Dynasty Decision Engine",version="5.0")
app.add_middleware(BodyLimit)
origins=[origin.strip() for origin in os.getenv("APP_ALLOWED_ORIGINS","").split(",") if origin.strip()]
if any(not origin.startswith(("https://","http://")) or "*" in origin for origin in origins):
    raise RuntimeError("APP_ALLOWED_ORIGINS must list explicit HTTP origins")
if origins:
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=["GET","POST"],
                       allow_headers=["Content-Type","X-Scoring-Profile"])


@app.middleware("http")
async def headers(request,call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"]="no-store"
    return response


@app.exception_handler(DataError)
def handle_data_error(_,exc):
    return JSONResponse({"error":{"code":exc.code,"detail":exc.detail}},exc.status)


@app.exception_handler(RequestValidationError)
def handle_validation(_,exc):
    return JSONResponse({"error":{"code":"invalid_request","detail":"Check the request fields",
        "fields":[{"location":e["loc"],"message":e["msg"]} for e in exc.errors()]}},422)


def envelope(snapshot,**data):
    return dict(profile=dict(snapshot["profile"], pick_valuation_version=PICK_VALUATION_VERSION),**data)


def paginate(items,offset,limit):
    return {"items":items[offset:offset+limit],"total":len(items),"offset":offset,"limit":limit}


def find_asset(snapshot,asset_id):
    row=snapshot["assets"].get(str(asset_id))
    if not row:
        raise DataError("Asset was not found in the current publication",404,"asset_not_found")
    return row


def roster_snapshot(db, source, league_id=None):
    snapshot = db.snapshot()
    if (snapshot.get("coverage_evidence") or {}).get("positional"):
        snapshot = dict(snapshot)
        league = league_data(source,db,league_id or snapshot["profile"]["league_id"],snapshot,player_only=True)
        if league_id and not league["compatible"]:
            raise DataError(" ".join(league["differences"]),422,"incompatible")
    return snapshot


@app.get("/api/health")
def health():
    return {"status":"ok"}


@app.get("/api/ready")
def ready(db=Depends(warehouse)):
    snapshot=db.snapshot()
    return {"status":"ready","pick_status":snapshot["profile"]["pick_status"]}


@app.get("/api/profile")
def profile(db=Depends(warehouse)):
    snapshot=db.snapshot()
    picks = snapshot["picks"].values()
    return envelope(snapshot, counts={"assets":len(snapshot["assets"]),"picks":len(picks)},
                    draft_coverage={"years":sorted({p["draft_year"] for p in picks}),
                                    "rounds":sorted({p["round_number"] for p in picks}),
                                    "exact":any(p["slot"] > 0 for p in picks),
                                    "estimated":any(p["slot"] == 0 for p in picks)})


@app.get("/api/scoring-profiles")
def scoring_profiles(db=Depends(warehouse)):
    return {"items":db.scoring_profiles()}


@app.get("/api/assets")
@app.get("/api/rankings")
@app.get("/api/valuations")
def assets(search:Annotated[str,Query(max_length=80)]="", pos:Annotated[str|None,Query(max_length=5)]=None,
           team:Annotated[str|None,Query(max_length=5)]=None, eligible:bool|None=None,offset:Offset=0,limit:Limit=25,
           sort:Literal["rank","name","value","position","h0","h1","h2","h3"]="rank",
           descending:bool=False, db=Depends(warehouse), source=Depends(sleeper), league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    query=search.casefold().strip()
    rows=[row for row in snapshot["assets"].values()
          if (not query or query in row["name"].casefold() or query==row["team"].casefold()
              or query in (row["asset_id"],row["player_id"]))
          and (not pos or row["position"]==position(pos.upper()))
          and (not team or row["team"]==team_code(team))
          and (eligible is None or row["trade_eligible"]==eligible)]
    def key(row):
        if sort.startswith("h"):
            return row["projections"][int(sort[1])]["projected_points"]
        if sort == "value":
            return row["trade_value"] if row["trade_eligible"] else None
        return {"rank":row["overall_rank"],"name":row["name"].casefold(),
                "position":row["position"]}[sort]
    rows.sort(key=lambda r:r["asset_id"])
    priced=sorted([r for r in rows if key(r) is not None],key=key,reverse=descending)
    priced.extend(r for r in rows if key(r) is None)
    return envelope(snapshot,**paginate(priced,offset,limit))


@app.get("/api/assets/{asset_id}")
def asset(asset_id:UUID,db=Depends(warehouse),source=Depends(sleeper),league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    return envelope(snapshot,asset=find_asset(snapshot,asset_id))


@app.get("/api/assets/{asset_id}/projections")
def projections(asset_id:UUID,db=Depends(warehouse),source=Depends(sleeper),league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    return envelope(snapshot,items=find_asset(snapshot,asset_id)["projections"])


@app.get("/api/assets/{asset_id}/projection-evaluation")
def projection_evaluation(asset_id:UUID,db=Depends(warehouse),source=Depends(sleeper),league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    asset=find_asset(snapshot,asset_id)
    scoring=snapshot["profile"]["scoring_settings_id"]
    targets=("remaining_points","future_1","future_2","future_3")
    registry={version:db.model_evaluation(scoring,version)
              for version in {row["model_version"] for row in asset["projections"]}}
    items=[]
    for row in asset["projections"]:
        record=registry[row["model_version"]]
        manifest=record.get("manifest") or {}
        target=targets[row["horizon"]]
        metrics=next((entry for entry in manifest.get("holdout_metrics",[])
                      if entry.get("target")==target and entry.get("position")==asset["position"]),{})
        items.append({"horizon":row["horizon"],"position":asset["position"],
                      "algorithm":manifest.get("selection",{}).get(f"{target}/{asset['position']}"),
                      "training_through":record.get("training_through"),
                      "mae":metrics.get("mae"),"rmse":metrics.get("rmse"),"r2":metrics.get("r2")})
    return envelope(snapshot,items=items)


def analytics_slot():
    if not ANALYTICS_CAPACITY.acquire(blocking=False):
        raise DataError("Analytics is busy. Retry shortly.", 429, "analytics_busy")
    try:
        yield
    finally:
        ANALYTICS_CAPACITY.release()


@app.get("/api/assets/{asset_id}/risk", dependencies=[Depends(analytics_slot)])
def asset_risk(asset_id:UUID,db=Depends(warehouse),source=Depends(sleeper),league_id:LeagueQuery=None):
    snapshot = roster_snapshot(db,source,league_id)
    asset = find_asset(snapshot, asset_id)
    profile = snapshot["profile"]
    season, cutoff = profile["season_id"], profile["cutoff_week"]
    cohort = [row for row in snapshot["assets"].values() if row["position"] == asset["position"]]
    cohort = sorted(cohort, key=lambda row: row["asset_id"])[:48]
    assets = {row["asset_id"]: row for row in [*cohort, asset]}
    schedule = nfl_schedule(db, season)
    records = histories(db, assets, profile["scoring_settings_id"], season, cutoff)
    risk = forecast_risk(assets, records, schedule, cutoff, cutoff+1).get(str(asset_id))
    injuries = latest_injuries(db, season, cutoff+1, {str(asset_id): risk}, assets) if risk else {}
    injury = injuries.get(cutoff+1, {}).get(str(asset_id))
    return envelope(snapshot, risk=risk, week=cutoff+1, injury_status=injury or "unknown",
                    availability_assumption=availability(injury) if risk else None)


@app.get("/api/assets/{asset_id}/history")
def history(asset_id:UUID,season:Season|None=None,db=Depends(warehouse),source=Depends(sleeper),
            league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    row=find_asset(snapshot,asset_id)
    asof=snapshot["profile"]
    season=season or asof["season_id"]
    if season>asof["season_id"]:
        raise DataError("No historical games for a future season",422,"invalid_season")
    weekly=db.history(row,asof["scoring_settings_id"],season)
    if season==asof["season_id"]:
        weekly=[game for game in weekly if game["week"]<=asof["cutoff_week"]]
    return envelope(snapshot,items=weekly,season=season,status="observed" if weekly else "unavailable",
                    total_points=sum(float(g["calculated_points"]) for g in weekly) if weekly else None)


@app.get("/api/assets/{asset_id}/usage")
def usage(asset_id:UUID,season:Season|None=None,db=Depends(warehouse),source=Depends(sleeper),
          league_id:LeagueQuery=None):
    snapshot=roster_snapshot(db,source,league_id)
    row=find_asset(snapshot,asset_id)
    profile=snapshot["profile"]
    season=season or profile["season_id"]
    if season>profile["season_id"]:
        raise DataError("No historical games for a future season",422,"invalid_season")
    cutoff=profile["cutoff_week"] if season==profile["season_id"] else 18
    items=db.usage(row["player_id"],season,cutoff) if row["position"] in ("QB","RB","WR","TE") else []
    totals={}
    for metric,numerator,denominator in (
        ("yards_per_attempt","passing_yards","attempts"),
        ("yards_per_carry","rushing_yards","carries"),
        ("yards_per_target","receiving_yards","targets"),
    ):
        comparable=[item for item in items if item[numerator] is not None and item[denominator] is not None]
        volume=sum(float(item[denominator]) for item in comparable)
        totals[metric]=sum(float(item[numerator]) for item in comparable)/volume if volume else None
    return envelope(snapshot,items=items,season=season,efficiency=totals,
                    status="observed" if items else "unavailable",source="NFLverse weekly player stats")


@app.get("/api/draft-picks")
def draft_picks(year:Season|None=None,round:Annotated[int|None,Query(ge=1,le=8)]=None,
                slot:Annotated[int|None,Query(ge=0,le=32)]=None, estimate:Literal["exact","round","early","mid","late"]|None=None,
                method:Literal["published", "heuristic"]="published",offset:Offset=0,limit:Limit=100,db=Depends(warehouse)):
    snapshot=heuristic_picks(db.snapshot())
    result=[r for r in snapshot["picks"].values() if (year is None or r["draft_year"]==year)
            and (round is None or r["round_number"]==round) and (slot is None or r["slot"]==slot)
            and (estimate is None or r["estimate"]==estimate)]
    return envelope(snapshot,status=snapshot["profile"]["pick_status"],
        years=sorted({r["draft_year"] for r in snapshot["picks"].values()}),
        rounds=sorted({r["round_number"] for r in snapshot["picks"].values()}),
        limitation="Formula-based rookie slot curve. Unknown slots are uniform within the selected tier.",
        **paginate(result,offset,limit))


@app.post("/api/leagues/import")
def import_league(body:ImportRequest,db=Depends(warehouse),source=Depends(sleeper)):
    snapshot=db.snapshot()
    season = body.season
    if body.username and season is None:
        season = snapshot["profile"]["season_id"]
    items = import_leagues(source,body.username,body.league_id,season)
    if body.league_id and (snapshot.get("coverage_evidence") or {}).get("positional"):
        league_data(source,db,body.league_id,dict(snapshot),player_only=True)
    return envelope(snapshot,items=items)


@app.get("/api/leagues/{league_id}")
@app.get("/api/leagues/{league_id}/rosters")
@app.get("/api/leagues/{league_id}/draft-picks")
def league(league_id:LeagueID,db=Depends(warehouse),source=Depends(sleeper)):
    snapshot=heuristic_picks(db.snapshot())
    return envelope(snapshot,league=league_data(source,db,league_id,snapshot))


@app.get("/api/leagues/{league_id}/analysis")
def league_analysis(league_id:LeagueID,db=Depends(warehouse),source=Depends(sleeper)):
    snapshot=heuristic_picks(db.snapshot())
    league=league_data(source,db,league_id,snapshot)
    return envelope(snapshot,league=league,analysis=strategy(league,snapshot))


@app.get("/api/leagues/{league_id}/season-outlook", dependencies=[Depends(analytics_slot)])
def season_outlook(league_id:LeagueID, trials:Annotated[int,Query(ge=100,le=5000)]=5000, seed:Seed=42,
                   bracket:Bracket="auto", db=Depends(warehouse), source=Depends(sleeper)):
    start = perf_counter()
    snapshot = heuristic_picks(db.snapshot())
    league = league_data(source,db,league_id,snapshot)
    context = load_context(db,source,league,snapshot)
    simulation_started = perf_counter()
    simulation = simulate(league,context,trials,seed,bracket)
    simulation_seconds = round(perf_counter()-simulation_started,4)
    strategy_rows = strategy(league,snapshot,simulation,context["profiles"])
    return envelope(snapshot, league_id=league_id, simulation=simulation, strategy=strategy_rows,
                    provenance={key:context[key] for key in ("published_at","model_cutoff","input_seconds")},
                    weekly_coverage=len(context["profiles"]), simulation_seconds=simulation_seconds,
                    request_seconds=round(perf_counter()-start,4))


@app.get("/api/leagues/{league_id}/trade-recommendations", dependencies=[Depends(analytics_slot)])
def trade_recommendations(league_id:LeagueID, roster_a:Annotated[int,Query(ge=1,le=100)],
                          roster_b:Annotated[int,Query(ge=1,le=100)],
                          fairness:Annotated[float,Query(ge=0,le=.5,allow_inf_nan=False)]=.10,
                          trials:Annotated[int,Query(ge=100,le=1000)]=500, seed:Seed=42,
                          strategy_trials:Annotated[int|None,Query(ge=100,le=5000)]=None,
                          bracket:Bracket="auto", pick_method:Literal["published","heuristic"]="heuristic",
                          db=Depends(warehouse),source=Depends(sleeper)):
    snapshot = heuristic_picks(db.snapshot())
    league = league_data(source,db,league_id,snapshot)
    context = load_context(db,source,league,snapshot)
    baseline = simulate(league,context,strategy_trials,seed,bracket) if strategy_trials is not None else None
    reports = strategy(league,snapshot,baseline,context["profiles"])
    result = recommend(league,snapshot,context,roster_a,roster_b,fairness,trials,seed,bracket,reports["teams"],strategy_trials)
    return envelope(snapshot,league_id=league_id,result=result, strategy=reports)


@app.get("/api/rosters/{roster_id}/analysis")
def roster_analysis(roster_id:Annotated[int,RoutePath(ge=1,le=100)],league_id:LeagueQuery=None,
                    db=Depends(warehouse),source=Depends(sleeper)):
    snapshot=heuristic_picks(db.snapshot())
    league=league_data(source,db,league_id or snapshot["profile"]["league_id"],snapshot)
    reports=strategy(league,snapshot)
    if reports["status"]!="ready":
        return envelope(snapshot,analysis=reports)
    report=next((row for row in reports["teams"] if row["team_id"]==roster_id),None)
    if report is None:
        raise DataError("Roster not found in the selected league",404,"roster_not_found")
    return envelope(snapshot,analysis=report)


@app.post("/api/trades/evaluate")
def trade(body:TradeRequest,db=Depends(warehouse),source=Depends(sleeper)):
    snapshot=heuristic_picks(db.snapshot() if body.league_id else roster_snapshot(db,source))
    body=body.model_copy(update={key:str(getattr(body,key)) if getattr(body,key) else None
                               for key in ("player_run_id","scoring_settings_id","pick_run_id")})
    league=league_data(source,db,body.league_id,snapshot) if body.league_id else None
    db.assert_current(snapshot,any(leg.kind=="pick" for leg in [*body.side_a,*body.side_b]))
    scenarios = {}
    result = evaluate_trade(body,snapshot,league,roster_scenarios=scenarios)
    if scenarios:
        swapped = dict(league, teams=[scenarios.get(team["id"], team) for team in league["teams"]])
        before = {row["team_id"]: row for row in strategy(league, snapshot)["teams"]}
        after = {row["team_id"]: row for row in strategy(swapped, snapshot)["teams"]}
        for impact in result["teams"]:
            rid = impact["before"]["team_id"]
            impact["strategy"] = {"before": strategy_summary(before[rid]), "after": strategy_summary(after[rid])}
    return envelope(snapshot,result=result)


DIST = Path(__file__).resolve().parents[2]/"frontend"/"dist"
if (DIST/"assets").is_dir():
    app.mount("/assets",StaticFiles(directory=DIST/"assets"),name="app-assets")


@app.get("/{path:path}",include_in_schema=False)
def application(path:str):
    if path=="api" or path.startswith("api/") or not (DIST/"index.html").is_file():
        raise HTTPException(404,"Page not found")
    return FileResponse(DIST/"index.html")
