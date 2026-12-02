import pandas as pd
import pytest
from src.ml.select_models import select

def fixture():
    return pd.DataFrame([dict(season_id=y,player_id="a",scoring_settings_id="s",model_position="QB",fantasy_points=100,next_season_fantasy_points=80,prediction=v,model=m) for y in range(2016,2021) for m,v in [("previous_production",100),("ridge",80),("two_stage",81)]])

def test_past_only():
    p=fixture()
    decisions,metrics,policy=select(p)
    assert decisions.model.eq("ridge").all()
    assert "two_stage" in set(metrics.policy)
    p.loc[p.season_id==2019,"next_season_fantasy_points"]=1000
    changed,_,_=select(p)
    assert changed.loc[changed.feature_year==2019,"model"].tolist()==["ridge"]

def test_missing_candidate():
    with pytest.raises(ValueError,match="Incomplete"):
        select(fixture().iloc[:-1])
