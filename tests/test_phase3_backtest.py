import pandas as pd
from src.ml.backtest import enrich

def test_history_is_exact_year_and_never_future():
    f=pd.DataFrame({"player_id":["a"]*3,"scoring_settings_id":["s"]*3,"season_id":[2018,2020,2021],"fantasy_points":[10,20,999],"fantasy_ppg":[1,2,99],"observed_games":[10,10,10],"targets":[5,6,7],"carries":[1,2,3]})
    x,cols=enrich(f)
    r=x[x.season_id==2020].iloc[0]
    assert pd.isna(r.fantasy_points_lag1)
    assert r.fantasy_points_lag2==10
    assert r.fantasy_points_mean3==15
    assert "next_season_fantasy_points" not in cols

def test_multiyear_horizon_labels_only_past_complete_seasons():
    from src.ml.project_horizons import horizon_labels
    source=pd.DataFrame({
        "player_id":["a","a","a","a"],"scoring_settings_id":["s"]*4,
        "season_id":[2022,2023,2024,2025],
        "fantasy_points":[100,110,120,130]
    })
    labeled=horizon_labels(source,2,2025)
    assert set(labeled.season_id)=={2022,2023}
    assert dict(zip(labeled.season_id,labeled.label))=={2022:120,2023:130}
