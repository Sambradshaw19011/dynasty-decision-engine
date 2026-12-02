"""Idempotent NFLverse injury report ingestion; retain unmatched source IDs."""
import argparse
import hashlib
import json
import os
import nflreadpy as nfl
from dotenv import load_dotenv
from supabase import create_client

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=int,required=True)
    p.add_argument("--end",type=int,required=True)
    a=p.parse_args()
    load_dotenv()
    c=create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    mapping={}
    for offset in range(0,100000,1000):
        batch=c.table("dim_player").select("player_id,gsis_id").order("player_id").range(offset,offset+999).execute().data
        for r in batch:
            if r["gsis_id"]:
                if r["gsis_id"] in mapping: raise ValueError("Duplicate GSIS")
                mapping[r["gsis_id"]]=r["player_id"]
        if len(batch)<1000: break
    for year in range(a.start,a.end+1):
        frame=nfl.load_injuries(year)
        if not frame.height:
            print(json.dumps({"season":year,"status":"source_empty"}),flush=True)
            continue
        required={"season","week","game_type","gsis_id","team","report_status","practice_status"}
        if not required.issubset(frame.columns): raise ValueError(str(required-set(frame.columns)))
        rows={}
        excluded=0
        for raw in frame.to_dicts():
            if not raw["gsis_id"] or not raw["team"] or raw["game_type"] not in ("REG","POST"):
                excluded+=1
                continue
            if int(raw["season"])!=year: raise ValueError("Wrong source season")
            payload=json.loads(json.dumps(raw,default=str))
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            r=dict(season_id=year,week=int(raw["week"]),season_type=raw["game_type"],source_player_id=raw["gsis_id"],player_id=mapping.get(raw["gsis_id"]),team_code=raw["team"],report_hash=digest,source_report=payload)
            for k in ("report_primary_injury","report_secondary_injury","report_status","practice_status"): r[k]=raw.get(k)
            rows[digest]=r
        records=list(rows.values())
        if not records: raise ValueError("No eligible injury records")
        for i in range(0,len(records),500):
            c.table("fact_player_weekly_injuries").upsert(records[i:i+500],on_conflict="season_id,season_type,week,source_player_id,team_code,report_hash").execute()
        print(json.dumps({"season":year,"source_rows":frame.height,"loaded":len(records),"unmapped":sum(r["player_id"] is None for r in records),"excluded":excluded,"latest_week":max(r["week"] for r in records)}),flush=True)
if __name__=="__main__": main()
