"""Full-history warehouse feature coverage and ablation contract tests."""
import json
import pandas as pd
import pytest
from src.features.apply_warehouse import run
from src.ml.ablate_warehouse import options

def fixtures(tmp_path,complete):
    base=tmp_path/"base";warehouse=tmp_path/"warehouse"
    base.mkdir();warehouse.mkdir()
    records=[dict(player_id="p",season_id=year,scoring_settings_id="s",
                  fantasy_points=points,fantasy_ppg=points/10)
             for year,points in [(2023,100),(2024,120),(2025,130)]]
    pd.DataFrame(records).to_csv(base/"player_season_features.csv",index=False)
    (base/"model_feature_columns.json").write_text(json.dumps({"features":["fantasy_points"],"target":"next_season_fantasy_points"}))
    w=pd.DataFrame(records if complete else records[-1:]).assign(extra_sum_sacks_suffered=1.0)
    w.to_parquet(warehouse/"warehouse_features.parquet",index=False)
    (warehouse/"feature_groups.json").write_text(json.dumps({"weekly_extra":["extra_sum_sacks_suffered"]}))
    return base,warehouse

def test_requires_all_player_season_rows(tmp_path):
    base,warehouse=fixtures(tmp_path,False)
    with pytest.raises(ValueError,match="Incomplete warehouse coverage"):
        run(base,warehouse,tmp_path/"out")

def test_full_training_historical_labels_unchanged(tmp_path):
    base,warehouse=fixtures(tmp_path,True)
    original=(base/"player_season_features.csv").read_bytes()
    result,training=run(base,warehouse,tmp_path/"out")
    assert len(result)==3
    assert (base/"player_season_features.csv").read_bytes()==original
    assert training.loc[training.season_id.eq(2023),"next_season_fantasy_points"].iloc[0]==120
    assert training.loc[training.season_id.eq(2024),"next_season_fantasy_points"].iloc[0]==130
    features=json.loads((tmp_path/"out/model_feature_columns.json").read_text())
    assert features["features"]==["fantasy_points","extra_sum_sacks_suffered"]

def test_group_ablation_never_includes_future_label():
    options_map=options({"features":["fantasy_points","extra_sum_sacks_suffered"],
                         "warehouse_feature_groups":{"weekly_extra":["extra_sum_sacks_suffered"]}})
    assert options_map["base"]==["fantasy_points"]
    assert "next_season_fantasy_points" not in options_map["all"]
