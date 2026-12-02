"""Evaluate weekly forecasts using only labels available before each season."""
import argparse
import json
import joblib
from sklearn.ensemble import HistGradientBoostingRegressor
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

KEY=["player_id","scoring_settings_id"]
RANKS={"QB":12,"RB":24,"WR":36,"TE":12}

def prepare(data,last_complete):
    data=data.copy()
    if data.duplicated(KEY+["season_id","cutoff_week"]).any():
        raise ValueError("Duplicate snapshots")
    annual=data[data.season_id.le(last_complete)].sort_values("cutoff_week").drop_duplicates(KEY+["season_id"],keep="last")
    annual=annual[KEY+["season_id","points_to_date"]]
    for lag in (1,2,3):
        name="prior_points" if lag==1 else f"prior_{lag}_points"
        prior=annual.rename(columns={"points_to_date":name}).copy()
        prior.season_id+=lag
        data=data.merge(prior,on=KEY+["season_id"],how="left",validate="many_to_one")
    data["prior_points_change"]=data.prior_points-data.prior_2_points
    for h in (1,2,3):
        target=annual.rename(columns={"points_to_date":f"future_{h}"}).copy()
        target.season_id-=h
        data=data.merge(target,on=KEY+["season_id"],how="left",validate="many_to_one")
        mask=data.season_id+h<=last_complete
        data.loc[mask,f"future_{h}"]=data.loc[mask,f"future_{h}"].fillna(0)
    return data

def model(cols, kind='ridge'):
    numeric=[c for c in cols if c!="position"]
    return make_pipeline(ColumnTransformer([
        ("num",make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler()),numeric),
        ("pos",OneHotEncoder(handle_unknown="ignore", sparse_output=False),["position"])
    ]),Ridge(alpha=50) if kind=='ridge' else HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=15, random_state=42))

def ranking_metrics(frame, prediction, target):
    correlations, overlaps = [], []
    for (_, pos), group in frame.groupby(["cutoff_week", "position"]):
        if len(group) < 2:
            continue
        a, b = group[prediction], group[target]
        if a.nunique() > 1 and b.nunique() > 1:
            correlations.append(a.rank().corr(b.rank()))
        k = RANKS[pos]
        if len(group) >= k and b.nunique() > 1:
            ordered = group.sort_values("player_id")
            predicted = set(ordered.nlargest(k, prediction).player_id)
            actual = set(ordered.nlargest(k, target).player_id)
            overlaps.append(len(predicted & actual) / k)
    return dict(spearman=float(np.mean(correlations)) if correlations else None,
                top_k_overlap=float(np.mean(overlaps)) if overlaps else None,
                ranking_groups=len(correlations), top_k_groups=len(overlaps))

def run(data,last_complete,output):
    data=prepare(data,last_complete)
    cols=[c for c in data if c not in KEY+["season_id","remaining_points","future_1","future_2","future_3"]]
    live=data[data.season_id.eq(last_complete+1)].copy()
    live=live[live.cutoff_week.eq(live.cutoff_week.max())].copy()
    if live.empty:raise ValueError("Missing current-season snapshots")
    metrics=[]
    fitted={}
    output.mkdir(parents=True,exist_ok=True)
    for target,h in [("remaining_points",0),("future_1",1),("future_2",2),("future_3",3)]:
        eligible=data[data.season_id+h<=last_complete].dropna(subset=[target]).copy()
        if h==0:
            # The final week has a known zero remaining-point target: it is not a forecast.
            eligible=eligible[eligible.cutoff_week.lt(eligible.groupby("season_id").cutoff_week.transform("max"))]
        for year in range(2016,last_complete-h+1):
            train=eligible[eligible.season_id+h<year]
            test=eligible[eligible.season_id.eq(year)].copy()
            if train.empty or test.empty:continue
            fit=model(cols).fit(train[cols],train[target])
            test["ridge"]=fit.predict(test[cols])
            test["boosting"]=model(cols,"boosting").fit(train[cols],train[target]).predict(test[cols])
            test["baseline"]=test.ppg*test.remaining_weeks if h==0 else test.ppg*(17 if year+h>=2021 else 16)
            if h==0:
                test.loc[test.remaining_weeks.eq(0),["ridge","boosting","baseline"]]=0
            for name in ("ridge","boosting","baseline"):
                for pos,g in [("all",test),*test.groupby("position")]:
                    err=g[name]-g[target]
                    metrics.append(dict(target=target,season=year,position=pos,model=name,n=len(g),mae=float(err.abs().mean()),rmse=float(np.sqrt((err**2).mean())),**ranking_metrics(g,name,target)))
        live["projected_"+target]=np.nan
        for pos in RANKS:
            candidates=pd.DataFrame([r for r in metrics if r["target"]==target and r["position"]==pos and r["model"] in ("ridge","boosting")])
            if candidates.empty:
                raise ValueError(f"No validation results for {pos} {target}")
            kind=candidates.groupby("model").mae.mean().idxmin()
            # Fit on all eligible historical positions; choose algorithm by position.
            fit=model(cols,kind).fit(eligible[cols],eligible[target])
            mask=live.position.eq(pos)
            if mask.any():
                live.loc[mask,"projected_"+target]=fit.predict(live.loc[mask,cols])
            fitted[(target,pos)]={"model":fit,"kind":kind}
        if live["projected_"+target].isna().any():
            raise ValueError("Missing selected forecast")
        if h==0:live.loc[live.remaining_weeks.eq(0),"projected_"+target]=0
    live["projected_season_total"]=live.points_to_date+live.projected_remaining_points
    output.mkdir(parents=True,exist_ok=True)
    joblib.dump({"features":cols,"models":fitted,"last_complete":last_complete},output/"weekly_models.joblib")
    live.to_csv(output/"current_projections.csv",index=False)
    m=pd.DataFrame(metrics)
    m.to_csv(output/"weekly_backtests.csv",index=False)
    (output/"manifest.json").write_text(json.dumps({"status":"research only","cutoff_week":int(live.cutoff_week.max()),"season":last_complete+1,"features":cols,"limitations":["observed scorers only","current dimension position fallback","retrospectively corrected statistics","remaining weeks not team games","no injury or schedule strength inputs yet"]},indent=2))
    print(m[m.position.eq("all")].groupby(["target","model"]).mae.mean().to_string(),flush=True)
    print(f"Current projections: {len(live)} players; cutoff {live.cutoff_week.max()}",flush=True)
    return live,m

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--snapshots",type=Path,required=True)
    p.add_argument("--last-complete",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    run(pd.read_parquet(a.snapshots),a.last_complete,a.output)
