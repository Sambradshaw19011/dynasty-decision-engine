import numpy as np
import pandas as pd
from src.ml.baselines import BaselinePredictor
from src.ml.train_production import evaluate,make_pipeline

def test_metrics():
    result=evaluate([0,10],[0,10])
    assert result["mae"]==0 and result["rmse"]==0

def test_unknown_position_and_missing_numbers():
    model=make_pipeline("ridge",["model_position","fantasy_points","injury_report_weeks"])
    x=pd.DataFrame({"model_position":["QB","RB","WR","TE"],"fantasy_points":[10.,20.,30.,40.],"injury_report_weeks":[0.,np.nan,2.,1.]})
    model.fit(x,[11.,19.,32.,37.])
    result=model.predict(pd.DataFrame({"model_position":["WR","UNSEEN"],"fantasy_points":[np.nan,12.],"injury_report_weeks":[1.,np.nan]}))
    assert len(result)==2 and np.isfinite(result).all()

def test_baseline_model_can_be_serialized(tmp_path):
    import joblib
    data = pd.DataFrame({
        "model_position": ["QB", "QB", "RB", "RB"],
        "fantasy_points": [100., 250., 70., 80.],
    })
    labels = pd.Series([101., 201., 50., 90.])
    for name in ("previous_production", "position_median"):
        fitted = BaselinePredictor(name).fit(data, labels)
        path = tmp_path / (name + ".joblib")
        joblib.dump(fitted, path)
        loaded = joblib.load(path)
        np.testing.assert_allclose(
            fitted.predict(data), loaded.predict(data)
        )
