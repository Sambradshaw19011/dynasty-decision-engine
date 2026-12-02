import pandas as pd
import pytest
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


def test_superflex_consumes_qb_replacement_and_values_four_horizons():
    from src.ml.valuation import value_weekly_players

    points = {"QB": [120, 100, 60], "RB": [90, 80, 50], "WR": [70, 40], "TE": [30, 10]}
    frame = pd.DataFrame([
        {"player_id": f"{position}{i}", "position": position, "horizon": horizon,
         "projected_points": score}
        for position, scores in points.items() for i, score in enumerate(scores)
        for horizon in range(4)
    ])
    values, detail = value_weekly_players(frame, 1, ["QB", "RB", "FLEX", "SUPER_FLEX"], .5)
    joe = values.loc[values.player_id.eq("QB0")].iloc[0]
    assert joe.value == 60 * (1 + .5 + .25 + .125)
    assert joe.trade_value == 100
    assert detail.loc[detail.position.eq("RB"), "replacement_points"].eq(50).all()
    with pytest.raises(ValueError, match="Invalid projection"):
        value_weekly_players(frame.iloc[1:], 1, ["QB"], .5)
