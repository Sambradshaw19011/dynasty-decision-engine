import pandas as pd
from src.ml.valuation import value_players

def test_replacement_and_discount():
    rows=[dict(player_id=p,model_position="QB",horizon=h,projected_points=v,lower=v-10,upper=v+10) for h in (1,2,3) for p,v in [("a",100),("b",50)]]
    result,_=value_players(pd.DataFrame(rows),{"QB":2},discount=.5)
    assert result.set_index("player_id").loc["a","value"]==87.5
    assert result.set_index("player_id").loc["b","value"]==0
