"""Collect known Sleeper dynasty league histories without storing individual picks.
Noncommercial research only. Seed IDs must be authorized for this purpose.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import time
import pandas as pd
import requests
from supabase import create_client

def pages(q):
    for offset in range(0,1000000,1000):
        rows=q.range(offset,offset+999).execute().data
        yield from rows
        if len(rows)<1000: return
    raise RuntimeError("Pagination limit reached")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,default=Path("data/processed/phase25"))
    a=p.parse_args()
    c=create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    seeds=set(os.environ.get("SLEEPER_LEAGUE_IDS","").split()) 
    seeds.update(str(r["external_league_id"]) for r in pages(c.table("dim_fantasy_league").select("external_league_id").eq("platform","sleeper").order("external_league_id")) if r["external_league_id"])
    if not seeds: raise RuntimeError("No authorized seed leagues")
    mapping={}
    for r in pages(c.table("bridge_player_ids").select("source_player_id,player_id").eq("source_system","sleeper").eq("review_status","matched").order("mapping_id")):
        if r["player_id"]: mapping.setdefault(str(r["source_player_id"]),set()).add(r["player_id"])
    players={r["player_id"]:r for r in pages(c.table("dim_player").select("player_id,rookie_season,position").order("player_id"))}
    session=requests.Session()
    def get(path):
        time.sleep(.15)
        r=session.get("https://api.sleeper.app/v1/"+path,timeout=30)
        r.raise_for_status()
        return r.json()
    seen=set(); drafts=set(); counts=Counter(); audit=Counter()
    while seeds:
        lid=seeds.pop()
        if lid in seen: continue
        seen.add(lid)
        league=get("league/"+lid)
        if not league: continue
        prev=league.get("previous_league_id")
        if prev and prev not in seen: seeds.add(prev)
        if league.get("settings",{}).get("type")!=2: continue
        positions=league.get("roster_positions") or []
        fmt="superflex" if "SUPER_FLEX" in positions or positions.count("QB")>1 else "1qb"
        teams=int(league["total_rosters"])
        scoring=json.dumps(league.get("scoring_settings") or {},sort_keys=True)
        scoring_hash=hashlib.sha256(scoring.encode()).hexdigest()
        for d in get("league/"+lid+"/drafts") or []:
            did=str(d["draft_id"])
            if did in drafts or d.get("status")!="complete": continue
            drafts.add(did)
            settings=d.get("settings") or {}
            if settings.get("player_type")!=1 or d.get("type") not in ("linear","snake"):
                audit["excluded_non_explicit_rookie"]+=1; continue
            year=int(d["season"]); rounds=int(settings["rounds"])
            picks=get("draft/"+did+"/picks") or []
            if len(picks)!=teams*rounds or {int(x["pick_no"]) for x in picks}!=set(range(1,teams*rounds+1)):
                audit["excluded_incomplete"]+=1; continue
            audit["accepted_drafts"]+=1
            for x in picks:
                slot=int(x["pick_no"]); sid=str(x.get("player_id") or "")
                ids=mapping.get(sid,set())
                pid=next(iter(ids)) if len(ids)==1 else ""
                if not pid or players.get(pid,{}).get("rookie_season")!=year:
                    audit["unverified_rookie_identity"]+=1
                    pid=""
                counts[(year,fmt,teams,scoring_hash,slot,(slot-1)//teams+1,sid,pid)]+=1
    a.output.mkdir(parents=True,exist_ok=True)
    cols=["draft_year","format","teams","scoring_hash","pick_no","round","sleeper_player_id","player_id","selection_count"]
    frame=pd.DataFrame([(*k,v) for k,v in sorted(counts.items())],columns=cols)
    audit["league_histories"]=len(seen)
    audit["selections"]=int(frame.selection_count.sum())
    (a.output/"draft_audit.json").write_text(json.dumps(dict(audit),indent=2))
    print(dict(audit),flush=True)
    if frame.empty: raise RuntimeError("No verified completed rookie drafts in seed histories")
    keys=["draft_year","format","teams","scoring_hash","pick_no"]
    frame["slot_sample_size"]=frame.groupby(keys).selection_count.transform("sum")
    frame["selection_probability"]=frame.selection_count/frame.slot_sample_size
    frame.to_parquet(a.output/"pick_distributions.parquet",index=False)
    outcomes=[]
    for year in sorted({int(y)+i for y in frame.draft_year for i in range(3) if int(y)+i<=2025}):
        for r in pages(c.rpc("player_season_features",{"p_season":year}).order("player_id")):
            outcomes.append({"player_id":r["player_id"],"year":year,"points":float(r["fantasy_points"]),"scoring_settings_id":r["scoring_settings_id"]})
    o=pd.DataFrame(outcomes,columns=["player_id","year","points","scoring_settings_id"])
    if o.scoring_settings_id.nunique()>1: raise RuntimeError("Multiple scoring configurations")
    if o.duplicated(["player_id","year"]).any(): raise RuntimeError("Duplicate outcome key")
    for horizon in (1,2,3):
        target=frame.draft_year+horizon-1
        lookup=o.set_index(["player_id","year"]).points
        values=[lookup.get((pid,int(y)),0.0) if pid and y<=2025 else None for pid,y in zip(frame.player_id,target)]
        frame[f"year_{horizon}_points"]=values
    frame.to_parquet(a.output/"pick_outcomes.parquet",index=False)
    bucket=c.storage.from_("nflverse-data")
    for name in ("pick_distributions.parquet","pick_outcomes.parquet","draft_audit.json"):
        data=(a.output/name).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        path=f"draft_research/{digest}/{name}"
        try: bucket.upload(path,data,{"content-type":"application/octet-stream"})
        except Exception:
            if bucket.download(path)!=data: raise
if __name__=="__main__": main()
