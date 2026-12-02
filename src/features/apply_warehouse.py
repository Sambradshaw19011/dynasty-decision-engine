"""Join fully audited warehouse features to Phase 2 training in a separate directory."""
import argparse
import json
from pathlib import Path
import pandas as pd
from src.features.export_training import build_training

KEYS=["player_id","season_id","scoring_settings_id"]

def run(base_dir,warehouse_dir,out):
    b=pd.read_csv(base_dir/"player_season_features.csv")
    w=pd.read_parquet(warehouse_dir/"warehouse_features.parquet")
    groups=json.loads((warehouse_dir/"feature_groups.json").read_text())
    if b.duplicated(KEYS).any() or w.duplicated(KEYS).any():
        raise ValueError("Duplicate player-season keys")
    left=set(map(tuple,b[KEYS].itertuples(index=False,name=None)))
    right=set(map(tuple,w[KEYS].itertuples(index=False,name=None)))
    if left!=right:
        raise ValueError(f"Incomplete warehouse coverage: expected {len(left)}, found {len(right)}; missing {len(left-right)}; unexpected {len(right-left)}")
    extras=[name for group in groups.values() for name in group]
    if len(extras)!=len(set(extras)) or set(extras)&set(b.columns):
        raise ValueError("Duplicate or colliding warehouse features")
    if not extras or any(f not in w.columns for f in extras):
        raise ValueError("Invalid feature groups")
    result=b.merge(w[KEYS+extras],on=KEYS,how="left",validate="one_to_one")
    feature_spec=json.loads((base_dir/"model_feature_columns.json").read_text())
    feature_spec["features"]+=extras
    feature_spec["warehouse_feature_groups"]=groups
    if len(feature_spec["features"])!=len(set(feature_spec["features"])):
        raise ValueError("Duplicated ML feature")
    out.mkdir(parents=True,exist_ok=True)
    result.to_csv(out/"player_season_features.csv",index=False)
    result.to_parquet(out/"player_season_features.parquet",index=False)
    labeled=build_training(result,int(result.season_id.max()))
    labeled.to_csv(out/"training.csv",index=False)
    for name,subset in [
        ("train_2005_2020.csv",labeled[labeled.season_id.le(2020)]),
        ("validation_2021_2022.csv",labeled[labeled.season_id.between(2021,2022)]),
        ("test_2023_2024.csv",labeled[labeled.season_id.ge(2023)])]:
        subset.to_csv(out/name,index=False)
    (out/"model_feature_columns.json").write_text(json.dumps(feature_spec,indent=2))
    result.groupby("season_id")[extras].agg("count").to_csv(out/"warehouse_feature_coverage.csv")
    print(f"Expanded dataset {len(result)} players/seasons; {len(feature_spec['features'])} inputs; {len(groups)} warehouse groups",flush=True)
    return result,labeled

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,default=Path("data/processed/phase2"))
    p.add_argument("--warehouse",type=Path,default=Path("data/processed/phase2/warehouse"))
    p.add_argument("--output",type=Path,default=Path("data/processed/phase3_expanded"))
    a=p.parse_args()
    run(a.base,a.warehouse,a.output)
