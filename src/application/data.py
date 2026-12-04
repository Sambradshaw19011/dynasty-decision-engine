"""Read-only adapters for the warehouse and public Sleeper API."""
import os
import re
from threading import Lock
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from dotenv import load_dotenv

POSITIONS = ("QB", "RB", "WR", "TE", "K", "D/ST")
TEAM_ALIASES = {"LA":"LAR","STL":"LAR","SD":"LAC","OAK":"LV","WSH":"WAS","JAC":"JAX"}
BENCH = {"BN", "IR", "TAXI"}
PAGE = 500


class DataError(Exception):
    def __init__(self, detail, status=503, code="upstream_unavailable"):
        self.detail, self.status, self.code = detail, status, code


def team_code(code):
    code = (code or "").upper()
    return TEAM_ALIASES.get(code, code)


def position(code):
    return "D/ST" if code in ("DEF","DST","D/ST") else code


def starter_slots(slots):
    return sorted(position(slot) for slot in slots if slot not in BENCH)


def settings():
    load_dotenv()
    url, secret = os.getenv("SUPABASE_URL", "").rstrip("/"), os.getenv("SUPABASE_SERVICE_ROLE_KEY","")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or not secret
            or any(character.isspace() for character in secret)):
        raise DataError("Warehouse credentials are required", 503, "configuration_unavailable")
    scoring = os.getenv("APP_SCORING_SETTINGS_ID") or None
    if scoring:
        try:
            scoring = str(UUID(scoring))
        except ValueError:
            raise DataError("Invalid configured scoring ID", 503, "configuration_unavailable") from None
    return url, secret, scoring


class Cache:
    def __init__(self, ttl, capacity):
        self.ttl, self.capacity, self.entries, self.lock = ttl, capacity, {}, Lock()

    def get(self, key, load):
        with self.lock:
            now = monotonic()
            if key in self.entries and self.entries[key][0] > now:
                return self.entries[key][1]
        result = load()
        with self.lock:
            if len(self.entries) >= self.capacity:
                self.entries.pop(min(self.entries,key=lambda item:self.entries[item][0]),None)
            self.entries[key] = (monotonic()+self.ttl,result)
        return result


def request(client, path, params=None):
    for attempt in range(3):
        try:
            response = client.get(path, params=params)
            if response.status_code == 404:
                return None
            if response.status_code in (429,500,502,503,504) and attempt < 2:
                sleep(.15 * 2**attempt)
                continue
            response.raise_for_status()
            return response.json()
        except (httpx.TimeoutException,httpx.TransportError):
            if attempt < 2:
                sleep(.15 * 2**attempt)
                continue
            break
        except (httpx.HTTPError,ValueError):
            break
    raise DataError("The upstream service is temporarily unavailable")


class Warehouse:
    def __init__(self):
        url, secret, self.scoring = settings()
        self.http = httpx.Client(base_url=url+"/rest/v1/", headers={
            "apikey":secret,"Authorization":f"Bearer {secret}"
        }, timeout=httpx.Timeout(10,connect=3),trust_env=True)
        self.snapshots = Cache(20,1)
        self.snapshot_lock = Lock()
        self.histories = Cache(180,100)

    def rows(self, table, select, filters=None, order=None, cap=12000):
        filters = dict(filters or {},select=select)
        if order:
            filters["order"] = order
        rows = []
        while len(rows)<cap:
            size = min(PAGE,cap-len(rows))
            batch = request(self.http,table,dict(filters,offset=len(rows),limit=size))
            if not isinstance(batch,list):
                raise DataError("Warehouse table unavailable")
            rows.extend(batch)
            if not batch:
                return rows
        if not request(self.http,table,dict(filters,offset=len(rows),limit=1)):
            return rows
        raise DataError("Warehouse response exceeded its supported size")

    def by_ids(self, table, select, column, ids, filters=None, *, order=None, cap=300):
        ids = sorted(set(ids))
        if any(not re.fullmatch(r"[A-Za-z0-9-]{1,50}", item) for item in ids):
            raise DataError("Invalid canonical identity",422,"invalid_identity")
        rows = []
        for start in range(0,len(ids),75):
            options = dict(filters or {})
            options[column] = "in.("+",".join(ids[start:start+75])+")"
            rows.extend(self.rows(table,select,options,order=order or column,cap=cap))
        return rows

    def snapshot(self):
        with self.snapshot_lock:
            return self.snapshots.get("current", self.load_snapshot)

    def pointers(self, scoring):
        filters = {"scoring_settings_id":f"eq.{scoring}"}
        players = self.rows("current_projection_publication","run_id",filters,cap=2)
        picks = self.rows("current_draft_pick_publication","pick_run_id",filters,cap=2)
        return (players[0]["run_id"] if players else None,picks[0]["pick_run_id"] if picks else None)

    def assert_current(self, snapshot, include_picks):
        profile = snapshot["profile"]
        live = self.pointers(profile["scoring_settings_id"])
        if live[0] != profile["player_run_id"] or (include_picks and live[1] != profile["pick_run_id"]):
            with self.snapshots.lock:
                self.snapshots.entries.pop("current",None)
            raise DataError("Publication changed. Reload before evaluating.",409,"stale_publication")

    def load_snapshot(self):
        filters = {"is_current":"eq.true"}
        if self.scoring:
            filters["scoring_settings_id"] = f"eq.{self.scoring}"
        configurations = self.rows("fact_league_scoring_settings","scoring_settings_id,fantasy_league_id,settings",filters,cap=10)
        if len(configurations)!=1:
            raise DataError("Select a single supported scoring profile")
        config = configurations[0]
        scoring = config["scoring_settings_id"]
        filters = {"scoring_settings_id":f"eq.{scoring}"}
        league = self.rows("dim_fantasy_league","external_league_id,total_teams,roster_positions",{
            "fantasy_league_id":f"eq.{config['fantasy_league_id']}"},cap=2)[0]
        for _ in range(3):
            run,pick_run = self.pointers(scoring)
            if not run:
                raise DataError("No player publication is ready")
            run_filter = dict(filters,run_id=f"eq.{run}")
            meta = self.rows("fact_projection_run","season_id,cutoff_week,published_at,assumptions",run_filter,cap=2)[0]
            values = self.rows("v_current_fantasy_asset_valuations",
                "asset_id,player_id,team_id,position,trade_eligible,value,trade_value,overall_rank,position_rank",
                run_filter,"asset_id")
            projections = self.rows("v_current_fantasy_asset_projections",
                "asset_id,horizon,model_version,projected_points,replacement_points,target_season_id,player_group",
                run_filter,"asset_id,horizon")
            picks = self.rows("v_current_draft_pick_valuations",
                "draft_year,round_number,slot,estimate,slot_distribution,seasons_valued,expected_points,raw_value,trade_value,sample_count,method,method_version,created_at",
                dict(filters,player_run_id=f"eq.{run}",pick_run_id=f"eq.{pick_run}",is_stale="eq.false"),
                "draft_year,round_number,slot,estimate") if pick_run else []
            if self.pointers(scoring)!=(run,pick_run):
                continue
            if not values or len(projections)!=len(values)*4:
                continue
            break
        else:
            raise DataError("Publication is changing. Retry shortly", 503,"publication_changing")
        players = self.by_ids("dim_player","player_id,display_name,latest_team_code,birth_date","player_id",
                              [row["player_id"] for row in values if row["player_id"]])
        teams = self.rows(
            "dim_team","team_id,nflverse_team_code,team_name",order="team_id",cap=150)
        identities = {row["player_id"]:row for row in players}
        team_ids = {row["team_id"]:row for row in teams}
        assets={}
        for value in values:
            aid = value["asset_id"]
            person = identities.get(value["player_id"],{})
            team = team_ids.get(value["team_id"],{})
            assets[aid] = dict(value,name=person.get("display_name") or team.get("team_name") or aid,
                team=team_code(person.get("latest_team_code") or team.get("nflverse_team_code")),
                birth_date=person.get("birth_date"),projections=[])
        for forecast in projections:
            if forecast["asset_id"] not in assets:
                raise DataError("Published projection identity mismatch")
            assets[forecast["asset_id"]]["projections"].append(forecast)
        if any([r["horizon"] for r in row["projections"]]!=[0,1,2,3] for row in assets.values()):
            raise DataError("Incomplete published horizons")
        pick_map = {}
        for row in picks:
            key = f"{row['draft_year']}-{row['round_number']}-{row['slot']}-{row['estimate']}"
            pick_map[key] = dict(row,id=key)
        profile = dict(meta, player_run_id=run, pick_run_id=pick_run,
                       pick_status="current" if picks else "stale" if pick_run else "unavailable",
                       scoring_settings_id=scoring,scoring=config["settings"],
                       league_id=league["external_league_id"],teams=league["total_teams"],
                       slots=starter_slots(league["roster_positions"]),
                       anchor=max(a["value"] for a in assets.values()),
                       models=sorted({r["model_version"] for r in projections}))
        return {"profile":profile,"assets":assets,"picks":pick_map}

    def bridge(self, ids):
        rows = self.by_ids("bridge_player_ids","source_player_id,player_id","source_player_id",ids,
            {"source_system":"eq.sleeper","identifier_type":"eq.sleeper_player_id",
             "is_primary":"eq.true","review_status":"eq.matched"})
        mappings={}
        for row in rows:
            key = row["source_player_id"]
            if key in mappings and mappings[key]!=row["player_id"]:
                mappings[key]=None
            else:
                mappings[key]=row["player_id"]
        return mappings

    def history(self, asset, scoring, season):
        def load():
            common={"scoring_settings_id":f"eq.{scoring}","season_id":f"eq.{season}","season_type":"eq.REG"}
            fields="game_id,week,calculated_points"
            if asset["player_id"]:
                return self.rows("v_current_player_weekly_scores",fields,dict(common,player_id=f"eq.{asset['player_id']}"),
                                 "week,game_id",cap=50)
            aliases=[asset["team"]]+[alias for alias,code in TEAM_ALIASES.items() if code==asset["team"]]
            return self.rows("fact_calculated_team_weekly_scores",fields,
                dict(common,team_code="in.("+",".join(aliases)+")"),"week,game_id",cap=50)
        return self.histories.get((asset["asset_id"],scoring,season),load)


class Sleeper:
    def __init__(self):
        self.http = httpx.Client(base_url="https://api.sleeper.app/v1/",timeout=httpx.Timeout(8,connect=3))
        self.cache = Cache(90,160)

    def get(self,path):
        result = self.cache.get(path,lambda:request(self.http,path))
        if result is None:
            raise DataError("Sleeper record was not found",404,"sleeper_not_found")
        return result
