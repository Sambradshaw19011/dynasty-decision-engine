"""Read the configured league's public Sleeper draft history without manager data."""
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://api.sleeper.app/v1"


def pages(fetch, size=500):
    offset = 0
    while True:
        batch = fetch(offset, offset + size - 1)
        if not batch:
            break
        yield from batch
        offset += len(batch)


def classification(draft):
    if draft.get("status") != "complete" or not draft.get("league_id"):
        return "excluded"
    pool = draft.get("settings", {}).get("player_type")
    if pool == 1:
        return "rookie"
    return "all_players" if pool == 0 else "excluded"


def read_history(league_id, get=None):
    if get is None:
        session = requests.Session()
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=3, backoff_factor=.5, status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods={"GET"}, respect_retry_after_header=False)))
        cache = {}

        def get(path):
            if path not in cache:
                response = session.get(f"{BASE}/{path}", timeout=(5, 15))
                response.raise_for_status()
                cache[path] = response.json()
            return cache[path]

    seen, drafts, selections = set(), {}, {}
    audit = {"league_seasons": [], "excluded": {}, "duplicates": 0, "missing_settings": 0}
    current = None
    for _ in range(50):
        if not league_id or league_id == "0":
            break
        if league_id in seen:
            raise ValueError("Cycle in Sleeper league history")
        seen.add(league_id)
        league = get(f"league/{league_id}")
        if not league or league.get("sport") != "nfl":
            raise ValueError("Sleeper NFL league unavailable")
        current = current or league
        audit["league_seasons"].append(int(league["season"]))
        for listed in get(f"league/{league_id}/drafts"):
            draft_id = listed["draft_id"]
            if draft_id in drafts:
                audit["duplicates"] += 1
                continue
            draft = get(f"draft/{draft_id}")
            if draft.get("league_id") != league_id or draft.get("season") != league["season"]:
                raise ValueError("Draft lineage mismatch")
            kind = classification(draft)
            if kind != "rookie":
                audit["excluded"][kind] = audit["excluded"].get(kind, 0) + 1
                continue
            settings = draft["settings"]
            teams, rounds = int(settings["teams"]), int(settings["rounds"])
            picks = get(f"draft/{draft_id}/picks")
            lineup = league.get("roster_positions")
            scoring = league.get("scoring_settings")
            audit["missing_settings"] += int(not lineup or not scoring)
            drafts[draft_id] = dict(draft_id=draft_id,source="sleeper",external_league_id=league_id,
                draft_year=int(draft["season"]),draft_type=kind,teams=teams,rounds=rounds,
                lineup=lineup,scoring=scoring,source_settings={"player_type":settings["player_type"],"order":draft["type"]})
            for pick in picks:
                overall, rnd = int(pick["pick_no"]), int(pick["round"])
                if not 1 <= overall <= teams * rounds or rnd != (overall - 1) // teams + 1:
                    raise ValueError("Pick does not match draft dimensions")
                key = (draft_id, overall)
                item = dict(draft_id=draft_id,overall_pick=overall,round_number=rnd,
                            slot=(overall-1)%teams+1,source_player_id=str(pick["player_id"]))
                if key in selections:
                    if item != selections[key]:
                        raise ValueError("Conflicting duplicate draft selection")
                    audit["duplicates"] += 1
                selections[key] = item
        league_id = league.get("previous_league_id")
    else:
        raise ValueError("Sleeper history exceeded 50 leagues")
    audit["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    return current, list(drafts.values()), list(selections.values()), audit


def map_picks(picks, bridges):
    return [dict(pick,player_id=bridges.get(pick["source_player_id"]),
                 mapping_status="mapped" if pick["source_player_id"] in bridges else "unmapped")
            for pick in picks]
