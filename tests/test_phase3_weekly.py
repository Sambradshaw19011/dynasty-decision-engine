import pandas as pd
import pytest
from src.features.weekly_snapshots import snapshots, USAGE
from src.ml.weekly_forecasts import prepare

def fixture():
    games=pd.DataFrame([dict(game_id=str(i),week=i,home_score=20,away_score=10) for i in (1,2,3)])
    scores=pd.DataFrame([dict(player_id="p",game_id=str(i),week=i,calculated_points=i*10) for i in (1,2,3)])
    stats=pd.DataFrame([dict(player_id="p",game_id=str(i),**{c:i for c in USAGE}) for i in (1,2,3)])
    players=pd.DataFrame([dict(player_id="p",position="QB",birth_date="1990-01-01",rookie_season=2010)])
    return scores,stats,games,players

def test_cutoff():
    s,u,g,p=fixture()
    f,_=snapshots(s,u,g,p,2025,True)
    assert f.iloc[0].points_to_date==10
    assert f.iloc[0].remaining_points==50
    s.loc[s.week.eq(3),"calculated_points"]=999
    changed,_=snapshots(s,u,g,p,2025,True)
    pd.testing.assert_series_equal(f.iloc[0].drop("remaining_points"),changed.iloc[0].drop("remaining_points"))

def test_live_and_duplicates():
    s,u,g,p=fixture()
    g.loc[g.week.eq(3),"home_score"]=None
    f,w=snapshots(s,u,g,p,2026,False)
    assert w==2 and "remaining_points" not in f
    with pytest.raises(ValueError,match="Duplicate"):
        snapshots(pd.concat([s,s]),u,g,p,2026,False)

def test_future_labels():
    s,u,g,p=fixture()
    frames=[]
    for y in (2024,2025,2026):
        f,_=snapshots(s,u,g,p,y,y<2026)
        f["scoring_settings_id"]="s"
        frames.append(f)
    data=prepare(pd.concat(frames),2025)
    assert data.loc[data.season_id.eq(2024),"future_1"].eq(60).all()
    assert data.loc[data.season_id.eq(2026),"future_1"].isna().all()
    assert data.loc[data.season_id.eq(2026),"prior_points"].eq(60).all()

def test_missing_score_is_observed_zero_not_missing_player():
    s,u,g,p=fixture()
    extra=u.iloc[[1]].copy()
    extra["player_id"]="q"
    other=p.copy()
    other["player_id"]="q"
    f,w=snapshots(s,pd.concat([u,extra],ignore_index=True),g,
                  pd.concat([p,other],ignore_index=True),2025,True)
    q=f.loc[(f.player_id=="q")&(f.cutoff_week==2)].iloc[0]
    assert q.observed_games==1
    assert q.points_to_date==0
    assert q.remaining_points==0

def test_incomplete_game_scoring_fails():
    s,u,g,p=fixture()
    s=s.loc[s.game_id.ne("2")].copy()
    with pytest.raises(ValueError,match="Missing scored games"):
        snapshots(s,u,g,p,2025,True)


def test_ranking_metrics_per_cutoff():
    from src.ml.weekly_forecasts import ranking_metrics
    frame=pd.DataFrame([dict(player_id=str(i),position="QB",cutoff_week=w,actual=i,predicted=i if w==1 else -i) for w in (1,2) for i in range(24)])
    result=ranking_metrics(frame,"predicted","actual")
    assert result["spearman"]==pytest.approx(0)
    assert result["top_k_overlap"]==pytest.approx(0.5)
    assert result["ranking_groups"]==2


def test_weekly_roster_preserves_missing_production_and_cutoff():
    s, u, g, p = fixture()
    depth = p.iloc[[0]].assign(player_id="q")
    roster = pd.DataFrame([
        {"player_id": player, "week": week, "position": "QB", "status": "RES", "team": "KC"}
        for player, weeks in [("p", (1, 2, 3)), ("q", (2, 3))] for week in weeks
    ])
    f, _ = snapshots(s, u, g, pd.concat([p, depth]), 2025, True, roster=roster)
    q = f[f.player_id.eq("q")]
    assert q.cutoff_week.tolist() == [2, 3]
    assert q.points_to_date.isna().all()
    assert q.observed_games.isna().all()
    assert q.remaining_points.eq(0).all()
