"""Direct horizon models with past-only empirical residual intervals."""
import argparse
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from src.ml.backtest import enrich, KEYS
from src.ml.train_production import make_pipeline, evaluate
from src.ml.valuation import value_players

def horizon_labels(frame,h,last):
    if h not in (1,2,3): raise ValueError("Invalid horizon")
    target=frame[KEYS+["fantasy_points"]].copy()
    target.season_id-=h
    target=target.rename(columns={"fantasy_points":"label"})
    out=frame[frame.season_id+h<=last].merge(target,on=KEYS,how="left",validate="one_to_one")
    out["label"]=out.label.fillna(0)
    return out

def run(data,out):
    raw=pd.read_csv(data/"player_season_features.csv")
    last=int(raw.season_id.max())
    if last!=2025: raise ValueError("Expected last complete 2025")
    frame,extra=enrich(raw)
    frame["previous_season_points"]=frame.fantasy_points_lag1
    frame["previous_season_ppg"]=frame.fantasy_ppg_lag1
    frame["ppg_change"]=frame.fantasy_ppg-frame.previous_season_ppg
    cols=json.loads((data/"model_feature_columns.json").read_text())["features"]+extra
    current=frame[frame.season_id==last]
    out.mkdir(parents=True,exist_ok=True)
    predictions=[]; audits=[]
    for h in (1,2,3):
        labeled=horizon_labels(frame,h,last)
        # Fixed Ridge baseline; calibration predictions only use labels known at forecast origin.
        residuals=[]
        for year in range(2016,last-h+1):
            tr=labeled[labeled.season_id+h<=year]
            te=labeled[labeled.season_id==year]
            m=make_pipeline("ridge",cols).fit(tr[cols],tr.label)
            pred=np.maximum(m.predict(te[cols]),0)
            r=te[["model_position","season_id"]].copy()
            r["error"]=te.label.to_numpy()-pred
            r["pred"]=pred;r["actual"]=te.label.to_numpy()
            residuals.append(r)
        errors=pd.concat(residuals)
        for year,g in errors.groupby("season_id"):
            past=errors[errors.season_id+h<=year]
            if past.empty: continue
            bounds=past.groupby("model_position").error.quantile([.1,.9]).unstack()
            lo=np.maximum(0,g.pred+g.model_position.map(bounds[.1]))
            hi=np.maximum(lo,g.pred+g.model_position.map(bounds[.9]))
            audits.append({"horizon":h,"feature_year":int(year),**evaluate(g.actual,g.pred),"interval_coverage":float(((g.actual>=lo)&(g.actual<=hi)).mean())})
        m=make_pipeline("ridge",cols).fit(labeled[cols],labeled.label)
        joblib.dump(m,out/f"horizon_{h}.joblib")
        p=current[["player_id","model_position"]].copy()
        p["horizon"]=h;p["target_season"]=last+h
        p["projected_points"]=np.maximum(m.predict(current[cols]),0)
        bounds=errors.groupby("model_position").error.quantile([.1,.9]).unstack()
        p["lower"]=np.minimum(p.projected_points,np.maximum(0,p.projected_points+p.model_position.map(bounds[.1])))
        p["upper"]=np.maximum(p.projected_points,p.projected_points+p.model_position.map(bounds[.9]))
        predictions.append(p)
    projections=pd.concat(predictions,ignore_index=True)
    ranks={"QB":12,"RB":24,"WR":36,"TE":12}
    values,detail=value_players(projections,ranks)
    detail.to_csv(out/"projections.csv",index=False)
    values.to_csv(out/"valuations.csv",index=False)
    pd.DataFrame(audits).to_csv(out/"horizon_backtests.csv",index=False)
    (out/"manifest.json").write_text(json.dumps({"as_of_complete_season":last,"features":cols,"model":"ridge","replacement_ranks":ranks,"discount":.85,"interval":"empirical positional residual 10th/90th percentiles; not guaranteed coverage","scope":"players observed in 2025; no 2026 in-season or new rookies","artifact_status":"experimental research; not a deployed production model"},indent=2))
    print(pd.DataFrame(audits).groupby("horizon")[["mae","interval_coverage"]].mean().to_string(),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data/processed/phase2"))
    p.add_argument("--output",type=Path,default=Path("data/processed/phase3_projections"))
    a=p.parse_args();run(a.data,a.output)
