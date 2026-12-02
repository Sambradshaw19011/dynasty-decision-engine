"""Feature-group ablation and Ridge regularization search with rolling seasons.

Model comparisons are exploratory; 2023-24 had previously been inspected.
Never interpret a winning candidate as an untouched holdout result.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from src.ml.backtest import enrich
from src.ml.train_production import make_pipeline,evaluate

def options(manifest):
    groups=manifest["warehouse_feature_groups"]
    base=list(manifest["features"])
    new=set(sum(groups.values(),[]))
    previous=[c for c in base if c not in new]
    configurations={"base":previous,"all":base}
    for group,cols in groups.items():
        configurations["plus_"+group]=previous+cols
        configurations["without_"+group]=[c for c in base if c not in cols]
    return configurations

def run(data,out):
    frame=pd.read_csv(data/"training.csv")
    manifest=json.loads((data/"model_feature_columns.json").read_text())
    configs=options(manifest)
    frame,history=enrich(frame)
    cols={k:v+history for k,v in configs.items()}
    target=manifest["target"]
    results=[]
    for year in range(2016,2025):
        train=frame[frame.season_id.lt(year)]
        test=frame[frame.season_id.eq(year)]
        if train.empty or test.empty:raise ValueError(f"Empty rolling fold {year}")
        for group,features in cols.items():
            # All-null source-specific columns cannot be imputed in earlier folds.
            used=[c for c in features if c=="model_position" or train[c].notna().sum()>=5]
            if not used:raise ValueError("Empty candidate")
            for alpha in (20.,50.,200.):
                model=make_pipeline("ridge",used)
                model.set_params(model=Ridge(alpha=alpha))
                model.fit(train[used],train[target])
                predictions=np.maximum(0,model.predict(test[used]))
                results.append(dict(year=year,features=group,alpha=alpha,
                                    used_features=len(used),**evaluate(test[target],predictions)))
        print(f"Completed group ablation {year}",flush=True)
    metrics=pd.DataFrame(results)
    selection=metrics[metrics.year.le(2021)].groupby(["features","alpha"],as_index=False).agg(
        training_cv_mae=("mae","mean"),training_cv_rmse=("rmse","mean"))
    selection=selection.sort_values(["training_cv_mae","training_cv_rmse","features","alpha"])
    best=selection.iloc[0]
    chosen=metrics[(metrics.features==best.features)&metrics.alpha.eq(best.alpha)]
    base=metrics[(metrics.features=="base")&metrics.alpha.eq(50)]
    out.mkdir(parents=True,exist_ok=True)
    metrics.to_csv(out/"ablation_metrics.csv",index=False)
    selection.to_csv(out/"ablation_selection.csv",index=False)
    baseline_selection=selection[(selection.features=="base")&selection.alpha.eq(50)].iloc[0]
    relative_gain=(baseline_selection.training_cv_mae-best.training_cv_mae)/baseline_selection.training_cv_mae
    # Conservative engineering threshold; not a claim of statistical significance.
    promote_candidate=bool(relative_gain>=0.01)
    report={"selected_group":best.features,"ridge_alpha":float(best.alpha),
            "baseline_selection_mae":float(baseline_selection.training_cv_mae),
            "relative_selection_gain":float(relative_gain),
            "recommend_expanded_feature_promotion":promote_candidate,
            "minimum_promotion_gain":0.01,
            "selected_on_feature_years":[2016,2021],
            "selection_mae":float(best.training_cv_mae),
            "previously_inspected_evaluation_years":[2022,2024],
            "evaluation_mae":float(chosen[chosen.year.ge(2022)].mae.mean()),
            "base_ridge_mae":float(base[base.year.ge(2022)].mae.mean()),
            "feature_count_before_fold_filter":len(cols[best.features])}
    (out/"ablation_manifest.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=Path("data/processed/phase3_expanded"))
    parser.add_argument("--output",type=Path,default=Path("data/processed/phase3_ablation"))
    a=parser.parse_args()
    run(a.data,a.output)
