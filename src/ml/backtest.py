"""Past-only feature engineering and rolling-origin model comparisons."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.base import clone
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from catboost import CatBoostRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from src.ml.train_production import make_pipeline, evaluate
from src.ml.baselines import BaselinePredictor

KEYS=["player_id","scoring_settings_id","season_id"]
def enrich(frame):
    if frame.duplicated(KEYS).any(): raise ValueError("Duplicate player-season")
    out=frame.copy()
    cols=["fantasy_points","fantasy_ppg","observed_games","targets","carries"]
    added=[]
    for lag in (1,2,3,4):
        past=frame[KEYS+cols].copy()
        past.season_id+=lag
        names={c:f"{c}_lag{lag}" for c in cols}
        out=out.merge(past.rename(columns=names),on=KEYS,how="left",validate="one_to_one")
        added.extend(names.values())
    for c in cols:
        for window in (3,5):
            name=f"{c}_mean{window}"
            out[name]=out[[c]+[f"{c}_lag{i}" for i in range(1,window)]].mean(axis=1)
            added.append(name)
    out["season_length"]=np.where(out.season_id>=2021,17,16)
    out["observed_game_fraction"]=out.observed_games/out.season_length
    added.extend(["season_length","observed_game_fraction"])
    return out,added

def candidate(name,cols):
    m=make_pipeline("ridge",cols)
    if name=="xgboost":
        m.set_params(model=XGBRegressor(n_estimators=200,max_depth=3,learning_rate=.04,subsample=.85,colsample_bytree=.85,n_jobs=2,random_state=42))
    elif name=="lightgbm":
        m.set_params(model=LGBMRegressor(n_estimators=200,num_leaves=15,learning_rate=.04,min_child_samples=30,n_jobs=2,verbosity=-1,random_state=42))
    elif name=="catboost":
        m.set_params(model=CatBoostRegressor(iterations=200,depth=5,learning_rate=.04,verbose=False,thread_count=2,random_seed=42,allow_writing_files=False))
    elif name=="ridge_strong":
        m.set_params(model=Ridge(alpha=200))
    return m

def run(data,out):
    frame=pd.read_csv(data/"training.csv")
    features=json.loads((data/"model_feature_columns.json").read_text())["features"]
    frame,extra=enrich(frame)
    next_games=frame[KEYS+["observed_games"]].copy()
    next_games.season_id-=1
    frame=frame.merge(next_games.rename(columns={"observed_games":"next_observed_games"}),on=KEYS,how="left",validate="one_to_one")
    # Training.csv excludes 2025 feature rows; use complete feature export for availability labels.
    raw=pd.read_csv(data/"player_season_features.csv")
    ng=raw[KEYS+["observed_games"]].copy()
    ng.season_id-=1
    frame=frame.drop(columns="next_observed_games").merge(ng.rename(columns={"observed_games":"next_observed_games"}),on=KEYS,how="left",validate="one_to_one")
    frame["next_observed_games"]=frame.next_observed_games.fillna(0)
    target="next_season_fantasy_points"
    results=[]; predictions=[]
    for year in range(2016,2025):
        train=frame[frame.season_id<year]; test=frame[frame.season_id==year]
        if train.empty or test.empty: raise ValueError("Empty fold")
        for name in ("previous_production","ridge_original","ridge_history","ridge_position","gradient_history","xgboost","lightgbm","catboost","ridge_strong","two_stage"):
            cols=features if name in ("previous_production","ridge_original") else features+extra
            if name=="previous_production":
                pred=test.fantasy_points.to_numpy()
            elif name=="ridge_position":
                pred=pd.Series(index=test.index,dtype=float)
                for pos,group in test.groupby("model_position"):
                    tr=train[train.model_position==pos]
                    if tr.empty: raise ValueError("Missing position")
                    m=make_pipeline("ridge",cols).fit(tr[cols],tr[target])
                    pred.loc[group.index]=m.predict(group[cols])
                pred=pred.to_numpy()
            elif name=="two_stage":
                games=make_pipeline("ridge",cols).fit(train[cols],train.next_observed_games)
                active=train[train.next_observed_games>0]
                rate=make_pipeline("ridge",cols).fit(active[cols],active[target]/active.next_observed_games)
                pred=np.clip(games.predict(test[cols]),0,17 if year+1>=2021 else 16)*np.maximum(rate.predict(test[cols]),0)
            elif name in ("xgboost","lightgbm","catboost","ridge_strong"):
                pred=candidate(name,cols).fit(train[cols],train[target]).predict(test[cols])
            else:
                kind="gradient_boosting" if name=="gradient_history" else "ridge"
                pred=make_pipeline(kind,cols).fit(train[cols],train[target]).predict(test[cols])
            pred=np.maximum(pred,0)
            p=test[KEYS+["model_position",target,"fantasy_points"]].copy()
            p["prediction"]=pred;p["model"]=name
            predictions.append(p)
            for pos,g in [("all",p),*p.groupby("model_position")]:
                n={"QB":12,"RB":24,"WR":36,"TE":12}.get(pos,84)
                actual_top=set(g.nlargest(n,target).player_id)
                predicted_top=set(g.nlargest(n,"prediction").player_id)
                relevant=g[g.player_id.isin(set(g.nlargest(n,"fantasy_points").player_id))]
                results.append(dict(year=year,model=name,position=pos,n=len(g),**evaluate(g[target],g.prediction),rank_correlation=float(spearmanr(g[target],g.prediction).statistic),top_n_recall=len(actual_top&predicted_top)/max(1,len(actual_top)),prior_starter_mae=float(np.mean(abs(relevant[target]-relevant.prediction)))))
    out.mkdir(parents=True,exist_ok=True)
    metrics=pd.DataFrame(results)
    metrics.to_csv(out/"rolling_metrics.csv",index=False)
    pd.concat(predictions).to_parquet(out/"rolling_predictions.parquet",index=False)
    print(metrics[metrics.position=="all"].groupby("model")[["mae","rmse","rank_correlation","prior_starter_mae"]].mean().to_string(),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data/processed/phase2"))
    p.add_argument("--output",type=Path,default=Path("data/processed/phase3_backtest"))
    a=p.parse_args();run(a.data,a.output)
