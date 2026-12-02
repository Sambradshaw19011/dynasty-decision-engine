"""Season-end team competition and injury-report features."""
import numpy as np
import pandas as pd

def competition(w):
    keys=["game_id","team_code"]
    cols=["attempts","carries","targets","passing_yards"]
    x=w.groupby(keys+["player_id"],as_index=False)[cols].sum(min_count=1)
    for c in cols:
        total=x.groupby(keys)[c].transform("sum",min_count=1)
        x["context_teammate_"+c]=total-x[c]
        x["context_share_"+c]=x[c]/total.where(total>0)
    return x.groupby("player_id")[[c for c in x if c.startswith("context_")]].mean()

def injuries(rows):
    rows=rows.dropna(subset=["player_id","week"]).copy()
    rows["out"]=rows.report_status.fillna("").str.lower().eq("out")
    rows["limited"]=rows.practice_status.fillna("").str.lower().str.contains("limited|did not participate",regex=True)
    weeks=rows.groupby(["player_id","week"])[["out","limited"]].max().reset_index()
    def streak(w):
        w=np.sort(w.unique())
        return max(np.split(w,np.where(np.diff(w)!=1)[0]+1),key=len).size
    g=weeks.groupby("player_id")
    result=g[["out","limited"]].sum().add_prefix("injury_extra_")
    result["injury_extra_streak"]=g.week.apply(streak)
    result["injury_extra_types"]=rows.groupby("player_id").report_primary_injury.nunique()
    return result
