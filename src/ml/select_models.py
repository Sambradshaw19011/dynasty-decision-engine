"""Select model policies from strictly earlier rolling predictions."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

RANKS = {"QB": 12, "RB": 24, "WR": 36, "TE": 12}
KEY = ["season_id", "player_id", "scoring_settings_id", "model_position"]
TARGET = "next_season_fantasy_points"

def select(predictions, minimum_years=3):
    p = predictions.copy()
    if p.duplicated(KEY + ["model"]).any():
        raise ValueError("Duplicate candidate prediction")
    if not np.isfinite(p[[TARGET, "prediction", "fantasy_points"]]).all().all():
        raise ValueError("Nonfinite prediction")
    counts = p.groupby(KEY).model.nunique()
    if not counts.eq(p.model.nunique()).all():
        raise ValueError("Incomplete candidate coverage")
    for c in (TARGET, "fantasy_points"):
        if p.groupby(KEY)[c].nunique().gt(1).any():
            raise ValueError("Inconsistent candidate labels")
    p["error"] = (p[TARGET] - p.prediction).abs()
    cohort = p.drop_duplicates(KEY).sort_values(["fantasy_points","player_id"], ascending=[False,True])
    cohort["starter"] = cohort.groupby(["season_id","model_position"]).cumcount() < cohort.model_position.map(RANKS)
    p = p.merge(cohort[KEY+["starter"]], on=KEY, validate="many_to_one")
    scores = p.groupby(["season_id","model_position","model"]).error.mean().rename("mae").reset_index()
    starter = p[p.starter].groupby(["season_id","model_position","model"]).error.mean().rename("starter_mae").reset_index()
    scores = scores.merge(starter,validate="one_to_one")
    decisions=[]; selected=[]
    def choose(history):
        agg=history.groupby("model")[["mae","starter_mae"]].mean()
        if "previous_production" not in agg.index:
            raise ValueError("Missing baseline")
        base=agg.loc["previous_production"]
        eligible=agg[agg.starter_mae <= base.starter_mae]
        return eligible.sort_values(["mae","starter_mae"]).index[0]
    years=sorted(p.season_id.unique())
    for year in years[minimum_years:]:
        for pos in sorted(p.model_position.unique()):
            hist=scores[(scores.season_id<year)&(scores.model_position==pos)]
            model=choose(hist)
            decisions.append(dict(feature_year=int(year),position=pos,model=model))
            selected.append(p[(p.season_id==year)&(p.model_position==pos)&(p.model==model)])
    if not selected:
        raise ValueError("Insufficient chronological folds")
    chosen=pd.concat(selected)
    baseline=p[(p.model=="previous_production")&p.season_id.isin(chosen.season_id)]
    fixed=p[(p.model=="two_stage")&p.season_id.isin(chosen.season_id)]
    report=[]
    for name,frame in [("adaptive",chosen),("two_stage",fixed),("previous_production",baseline)]:
        for pos,g in [("all",frame),*frame.groupby("model_position")]:
            report.append(dict(policy=name,position=pos,mae=float(g.error.mean()),starter_mae=float(g[g.starter].error.mean()),n=len(g)))
    final={pos:choose(scores[scores.model_position==pos]) for pos in sorted(p.model_position.unique())}
    overall={r["policy"]:r for r in report if r["position"]=="all"}
    improvement=(overall["two_stage"]["mae"]-overall["adaptive"]["mae"])/overall["two_stage"]["mae"]
    report.append(dict(policy="adaptive_vs_two_stage_relative_gain",position="all",
                       mae=float(improvement),starter_mae=float(
                       (overall["two_stage"]["starter_mae"]-overall["adaptive"]["starter_mae"])/
                       overall["two_stage"]["starter_mae"]),n=len(chosen)))
    return pd.DataFrame(decisions),pd.DataFrame(report),final

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    decisions,metrics,policy=select(pd.read_parquet(a.predictions))
    a.output.mkdir(parents=True,exist_ok=True)
    decisions.to_csv(a.output/"decisions.csv",index=False)
    metrics.to_csv(a.output/"metrics.csv",index=False)
    (a.output/"policy.json").write_text(json.dumps({"candidate_policy":policy,"status":"research only","evaluation":"previously inspected seasons; adaptive selection uses strictly earlier folds"},indent=2))
    print(metrics.to_string(index=False),flush=True)
    print(policy,flush=True)

if __name__=="__main__":
    main()
