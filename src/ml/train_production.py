"""Train leakage-safe next-season fantasy points models with a final holdout."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler



class BaselinePredictor:
    """Serializable benchmarks trained on the same data horizon as the other models."""

    def __init__(self, name):
        if name not in ("previous_production", "position_median"):
            raise ValueError("Unknown baseline")
        self.name = name

    def fit(self, X, y):
        self.global_median = float(pd.Series(y).median())
        positions = pd.DataFrame({
            "model_position": X["model_position"].to_numpy(),
            "target": np.asarray(y, dtype=float),
        })
        self.position_medians = positions.groupby("model_position")["target"].median().to_dict()
        return self

    def predict(self, X):
        if self.name == "previous_production":
            return X["fantasy_points"].fillna(0).astype(float).to_numpy()
        return (X["model_position"].map(self.position_medians)
                .fillna(self.global_median).astype(float).to_numpy())

def make_pipeline(name, features):
    categories = ["model_position"]
    numbers = [f for f in features if f not in categories]
    prep = ColumnTransformer([
        ("numeric", Pipeline([("impute", SimpleImputer(strategy="median",add_indicator=True)),
                               ("scale",StandardScaler())]), numbers),
        ("category", Pipeline([("impute",SimpleImputer(strategy="most_frequent")),
                                ("one_hot",OneHotEncoder(handle_unknown="ignore",sparse_output=False))]), categories)
    ])
    regressors = {
        "ridge": Ridge(alpha=50.0),
        "random_forest": RandomForestRegressor(n_estimators=140,min_samples_leaf=7,max_features=0.75,random_state=42,n_jobs=-1),
        "gradient_boosting": HistGradientBoostingRegressor(max_iter=160,max_leaf_nodes=19,l2_regularization=10,random_state=42)
    }
    return Pipeline([("preprocess", prep),("model",regressors[name])])


def evaluate(actual, predicted):
    return {"mae":float(mean_absolute_error(actual,predicted)),
            "rmse":float(np.sqrt(mean_squared_error(actual,predicted))),
            "r2":float(r2_score(actual,predicted)) if len(actual)>1 else None}


def train(data, out):
    features=json.loads((data/"model_feature_columns.json").read_text())["features"]
    splits={}
    for name,file in [("train","train_2005_2020.csv"),("validation","validation_2021_2022.csv"),("test","test_2023_2024.csv")]:
        splits[name]=pd.read_csv(data/file)
    train,validation,test=(splits[x] for x in ("train","validation","test"))
    for name,df in splits.items():
        if df.empty or df.duplicated(["player_id","season_id","scoring_settings_id"]).any():
            raise ValueError(f"Invalid {name} cohort")
        if df.target_season.max()>2025: raise ValueError("Unobserved future targets")
        if df.next_season_fantasy_points.isna().any(): raise ValueError("Missing label")
    if not train.season_id.max()<validation.season_id.min() or not validation.season_id.max()<test.season_id.min():
        raise ValueError("Chronological split leakage")
    all_rows=pd.concat(splits.values())
    if not set(features).issubset(all_rows.columns): raise ValueError("Missing model input")
    for name,df in splits.items():
        for f in features:
            if f!="model_position": df[f]=pd.to_numeric(df[f],errors="raise")
    out.mkdir(parents=True,exist_ok=True)
    ycol="next_season_fantasy_points"
    results=[]
    baseline_names = ("previous_production", "position_median")
    for name in baseline_names:
        baseline = BaselinePredictor(name).fit(train[features], train[ycol])
        p = np.maximum(baseline.predict(validation[features]), 0)
        results.append({"model":name,"split":"validation","position":"all",**evaluate(validation[ycol],p)})
    best_baseline=min((r for r in results if r["split"]=="validation"),key=lambda r:r["mae"])["model"]
    best=(results[[r["model"] for r in results].index(best_baseline)]["mae"],best_baseline)
    for name in ("ridge","random_forest","gradient_boosting"):
        m=make_pipeline(name,features)
        m.fit(train[features],train[ycol])
        p=np.maximum(m.predict(validation[features]),0)
        score=evaluate(validation[ycol],p)
        results.append({"model":name,"split":"validation","position":"all",**score})
        if score["mae"]<best[0]: best=(score["mae"],name)
    selected=best[1]
    fit=pd.concat([train,validation],ignore_index=True)
    model = (BaselinePredictor(selected) if selected in baseline_names
             else make_pipeline(selected,features))
    model.fit(fit[features],fit[ycol])
    pred=np.maximum(model.predict(test[features]),0)
    results.append({"model":selected,"split":"test","position":"all",**evaluate(test[ycol],pred)})
    for pos,df in test.groupby("model_position"):
        indices=df.index
        actual=test.loc[indices,ycol]
        prediction=pd.Series(pred,index=test.index).loc[indices]
        results.append({"model":selected,"split":"test","position":pos,**evaluate(actual,prediction)})
    pd.DataFrame(results).to_csv(out/"evaluation.csv",index=False)
    joblib.dump(model,out/"model.joblib")
    meta={"selected_model":selected,"features":features,"target":ycol,
          "train_rows":len(train),"validation_rows":len(validation),"test_rows":len(test),
          "features_years":{"train":[2005,2020],"validation":[2021,2022],"test":[2023,2024]},
          "scoring_settings_id":str(all_rows.scoring_settings_id.iloc[0])}
    (out/"model_manifest.json").write_text(json.dumps(meta,indent=2))
    print(json.dumps({"selected":selected,"test_mae":results[-len(test.model_position.unique())-1]["mae"],"rows":meta["test_rows"]}),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=Path("data/processed/phase2"))
    parser.add_argument("--output",type=Path,default=Path("data/processed/phase3"))
    args=parser.parse_args()
    train(args.data,args.output)
