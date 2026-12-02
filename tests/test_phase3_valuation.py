import pandas as pd
from src.ml.valuation import value_players

def test_replacement_and_discount():
    rows=[dict(player_id=p,model_position="QB",horizon=h,projected_points=v,lower=v-10,upper=v+10) for h in (1,2,3) for p,v in [("a",100),("b",50)]]
    result,_=value_players(pd.DataFrame(rows),{"QB":2},discount=.5)
    assert result.set_index("player_id").loc["a","value"]==87.5
    assert result.set_index("player_id").loc["b","value"]==0

def test_incomplete_horizon_and_bad_intervals_rejected():
    import pytest
    rows=[dict(player_id="a",model_position="QB",horizon=h,projected_points=100,lower=90,upper=110) for h in (1,2,3)]
    rows += [dict(player_id="b",model_position="QB",horizon=h,projected_points=50,lower=40,upper=60) for h in (1,2,3)]
    frame=pd.DataFrame(rows)
    with pytest.raises(ValueError,match="three"):
        value_players(frame[frame.horizon.ne(3)],{"QB":2})
    broken=frame.copy()
    broken.loc[broken.index[0],"lower"]=120
    with pytest.raises(ValueError,match="interval"):
        value_players(broken,{"QB":2})
