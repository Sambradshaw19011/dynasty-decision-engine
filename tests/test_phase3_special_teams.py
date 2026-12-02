import pandas as pd
import pytest

from src.features.dst_snapshots import team_snapshots
from src.features.weekly_snapshots import KICKING, snapshots
from src.ml.valuation import value_weekly_players


def test_team_aliases_and_future_results_are_cutoff_safe():
    teams = {code: code for code in ["LAR", "LV", *[f"T{i}" for i in range(30)]]}
    games = pd.DataFrame([
        dict(game_id=f"{week}-{i}", week=week, home_team_code=home, away_team_code=away,
             home_score=20, away_score=10)
        for week in (1, 2) for i, (home, away) in enumerate(zip(
            ["STL", *[f"T{j}" for j in range(0, 30, 2)]],
            ["OAK", *[f"T{j}" for j in range(1, 30, 2)]]))
    ])
    scores = pd.DataFrame([
        dict(game_id=row.game_id, team_code=team, calculated_points=4, scoring_breakdown={"sacks": 2})
        for row in games.itertuples() for team in (row.home_team_code, row.away_team_code)
    ])
    base = team_snapshots(games, scores, teams, 2025, True)
    scores.loc[scores.game_id.str.startswith("2-"), "calculated_points"] = 100
    games.loc[games.week.eq(2), "home_score"] = 45
    changed = team_snapshots(games, scores, teams, 2025, True)
    pd.testing.assert_frame_equal(base[base.cutoff_week.eq(1)].drop(columns="remaining_points"),
                                  changed[changed.cutoff_week.eq(1)].drop(columns="remaining_points"))
    assert {"LAR", "LV"} <= set(base.player_id)
    with pytest.raises(ValueError, match="Missing or invalid canonical"):
        team_snapshots(games, scores.iloc[1:], teams, 2025, True)


def test_kicker_accuracy_and_roster_features_are_cutoff_safe():
    games = pd.DataFrame([dict(game_id=str(w), week=w, home_score=20, away_score=10) for w in (1, 2)])
    stats = pd.DataFrame([dict(game_id=str(w), player_id="k", **{col: w for col in KICKING}) for w in (1, 2)])
    scores = pd.DataFrame([dict(game_id=str(w), player_id="k", calculated_points=w) for w in (1, 2)])
    players = pd.DataFrame([dict(player_id="k", position="K", birth_date="2000-01-01", rookie_season=2025)])
    kwargs = dict(positions=("K",), usage=KICKING)
    before, _ = snapshots(scores, stats, games, players, 2025, True, **kwargs)
    stats.loc[stats.game_id.eq("2"), "fg_att"] = 10
    after, _ = snapshots(scores, stats, games, players, 2025, True, **kwargs)
    pd.testing.assert_series_equal(before.iloc[0], after.iloc[0])
    assert before.iloc[0].season_fg_accuracy == 1
    assert after.iloc[1].season_fg_accuracy < 1


def test_dedicated_slots_and_ineligible_special_teams():
    frame = pd.DataFrame([
        dict(player_id=f"{pos}{i}", position=pos, projected_points=points, horizon=h)
        for pos in ("QB", "K", "D/ST") for i, points in enumerate((20, 10)) for h in range(4)
    ])
    values, detail = value_weekly_players(frame, 1, ["QB", "DST"], expanded=True)
    kicker = values[values.position.eq("K")]
    assert kicker.overall_rank.isna().all() and kicker.trade_value.eq(0).all()
    assert detail.loc[detail.position.eq("K"), "replacement_points"].isna().all()
    assert values.loc[values.player_id.eq("D/ST0"), "trade_value"].iloc[0] == 100


def test_missing_defensive_stats_and_byes_are_not_observed_zeros():
    codes = [f"T{i}" for i in range(32)]
    teams = {code: code for code in codes}
    games = pd.DataFrame([
        dict(game_id=f"{week}-{i}", week=week, home_team_code=codes[i], away_team_code=codes[i + 1],
             home_score=20, away_score=10)
        for week in (1, 2) for i in range(2 if week == 1 else 0, 32, 2)
    ])
    scores = pd.DataFrame([
        dict(game_id=row.game_id, team_code=team, calculated_points=4,
             scoring_breakdown={"sacks": 0, "has_team_stats": team != "T2"})
        for row in games.itertuples() for team in (row.home_team_code, row.away_team_code)
    ])
    first = team_snapshots(games, scores, teams, 2025, True).query("cutoff_week == 1").set_index("player_id")
    assert len(first) == 32
    assert pd.isna(first.loc["T0", "observed_games"])
    assert first.loc["T0", "remaining_team_games"] == 1
    assert pd.isna(first.loc["T2", "sacks_per_game"])
    assert first.loc["T2", "points_to_date"] == 4
    assert first.loc["T3", "sacks_per_game"] == 0
