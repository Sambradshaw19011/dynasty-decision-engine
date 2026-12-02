import pandas as pd
from src.features.context_features import competition, injuries

def test_competition():
    w=pd.DataFrame({"game_id":["g","g"],"team_code":["A","A"],"player_id":["p","q"],"attempts":[2,8],"carries":[1,3],"targets":[3,7],"passing_yards":[10,90]})
    x=competition(w)
    assert x.loc["p","context_teammate_attempts"]==8
    assert x.loc["p","context_share_targets"]==.3

def test_injuries():
    w=pd.DataFrame({"player_id":["p"]*4,"week":[1,1,2,4],"report_status":["Out","Out","Questionable",None],"practice_status":["Limited Participation"]*4,"report_primary_injury":["Knee"]*4})
    x=injuries(w)
    assert x.loc["p","injury_extra_out"]==1
    assert x.loc["p","injury_extra_streak"]==2
    assert x.loc["p","injury_extra_limited"]==3
