"""Warehouse feature integrity, source joins and temporal checks."""
import json
import numpy as np
import pandas as pd
from src.features.warehouse_features import VOLUME,RATES,TREND,weekly_features,game_context,pbp_features

def test_weekly_trends_from_regular_season_rows():
    records=[]
    for week,targets in [(1,3),(2,7)]:
        r={c:0.0 for c in set(VOLUME+RATES+TREND)}
        r.update(player_id="p",week=week,team_code="NYJ",targets=targets,
                 receiving_first_downs=targets)
        records.append(r)
    out=weekly_features(pd.DataFrame(records))
    assert out.loc["p","extra_sum_receiving_first_downs"]==10
    assert out.loc["p","trend_last4_targets"]==5
    assert np.isnan(out.loc["p","trend_change_targets"])
    assert out.loc["p","context_teams"]==1

def test_game_context_only_scores_completed_games():
    games=pd.DataFrame([
        dict(game_id="g",home_team_code="NYJ",away_team_code="NE",home_score=21,away_score=14),
        dict(game_id="future",home_team_code="NYJ",away_team_code="NE",home_score=None,away_score=None)])
    w=pd.DataFrame([dict(player_id="p",game_id="g",team_code="NYJ"),
                    dict(player_id="p",game_id="future",team_code="NYJ")])
    result=game_context(w,games)
    assert result.loc["p","context_points_for"]==21
    assert result.loc["p","context_points_against"]==14
    assert result.loc["p","context_home"]==1

def test_play_by_play_uses_mapped_identity_and_valid_games_only():
    mapping={"00-0000001":"p"}
    raw=pd.DataFrame([{"game_id":"g","raw_play_data":json.dumps({
        "play_type":"run","rusher_player_id":"00-0000001","down":3,
        "ydstogo":2,"yardline_100":4,"epa":0.6,"success":1,"yards_gained":5
    })},{"game_id":"future","raw_play_data":json.dumps({
        "play_type":"run","rusher_player_id":"00-0000001","epa":-10
    })}])
    result=pbp_features(raw,mapping,{"g"})
    assert result.loc["p","pbp_rusher_epa"]==0.6
    assert result.loc["p","pbp_rusher_third_fourth"]==1
