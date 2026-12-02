"""Fast regression checks for Phase 2 source interpretation and leakage guards."""
import json

import pandas as pd

from src.ingestion.nflverse.archive_feature_sources import derive_red_zone
from src.features.enrich_usage import (
    aggregate_participation, aggregate_snap_counts, historical_roster,
)
from src.features.export_training import build_training


def test_red_zone_and_goal_line_without_postseason_leakage():
    def raw(yard, rusher=None, receiver=None):
        return json.dumps({
            "yardline_100": yard,
            "rush_attempt": int(rusher is not None),
            "pass_attempt": int(receiver is not None),
            "rusher_player_id": rusher,
            "receiver_player_id": receiver,
        })
    rows = pd.DataFrame([
        {"game_id": "2025_01_A_B", "season": 2025, "season_type": "REG",
         "play_type": "run", "raw_play_data": raw(4, rusher="00-0031111")},
        {"game_id": "2025_01_A_B", "season": 2025, "season_type": "REG",
         "play_type": "pass", "raw_play_data": raw(19, receiver="00-0032222")},
        {"game_id": "2025_01_A_B", "season": 2025, "season_type": "REG",
         "play_type": "run", "raw_play_data": raw(55, rusher="00-0031111")},
        {"game_id": "2025_19_A_B", "season": 2025, "season_type": "POST",
         "play_type": "run", "raw_play_data": raw(2, rusher="00-0031111")},
    ])
    out = derive_red_zone(rows).set_index("source_player_id")
    assert out.loc["00-0031111", "red_zone_carries"] == 1
    assert out.loc["00-0031111", "goal_line_carries"] == 1
    assert out.loc["00-0032222", "red_zone_targets"] == 1
    assert out.loc["00-0032222", "goal_line_targets"] == 0
    assert len(out) == 2


def test_reliable_historical_snap_crosswalk_and_ambiguous_name_exclusion():
    index = {"00-0031111": "player-a", "00-0032222": "player-b"}
    roster = pd.DataFrame([
        {"gsis_id": "00-0031111", "full_name": "A.B. Smith", "team": "LAR",
         "position": "WR", "game_type": "REG"},
        {"gsis_id": "00-0032222", "full_name": "John Back", "team": "LAR",
         "position": "RB", "game_type": "REG"},
    ])
    crosswalk, positions = historical_roster(roster, index, 2025)
    snaps = pd.DataFrame([
        {"player": "A B Smith", "team": "LA", "game_id": "g1",
         "offense_snaps": 45, "game_type": "REG"},
        {"player": "A.B. Smith", "team": "LA", "game_id": "g2",
         "offense_snaps": 55, "game_type": "REG"},
        {"player": "John Back", "team": "LAR", "game_id": "g1",
         "offense_snaps": 22, "game_type": "REG"},
    ])
    out = aggregate_snap_counts(snaps, crosswalk, index, 2025).set_index("player_id")
    assert out.loc["player-a", "offense_snaps"] == 100
    assert out.loc["player-a", "offense_snap_games"] == 2
    assert dict(zip(positions.player_id, positions.historical_position))["player-a"] == "WR"
    ambiguous = pd.concat([roster, pd.DataFrame([
        {"gsis_id": "00-0032222", "full_name": "A.B. Smith", "team": "LAR",
         "position": "RB", "game_type": "REG"}
    ])], ignore_index=True)
    crosswalk2, _ = historical_roster(ambiguous, index, 2025)
    assert not (crosswalk2["_name"] == "absmith").any()


def test_offensive_participation_only_regular_games():
    mapping = {"00-0031111": "player-a", "00-0032222": "player-b"}
    parts = pd.DataFrame([
        {"nflverse_game_id": "g1", "play_id": 1,
         "offense_players": "00-0031111;00-0032222"},
        {"nflverse_game_id": "g1", "play_id": 1,
         "offense_players": "00-0031111;00-0032222"},
        {"nflverse_game_id": "g-post", "play_id": 1,
         "offense_players": "00-0031111"},
    ])
    out = aggregate_participation(parts, mapping, 2025, {"g1"}).set_index("player_id")
    assert out.loc["player-a", "offense_play_participations"] == 1
    assert out.loc["player-b", "offense_play_participations"] == 1


def test_training_target_uses_exact_next_season_and_no_missing_future_rows():
    features = pd.DataFrame([
        {"player_id": "a", "scoring_settings_id": "s", "season_id": 2023,
         "fantasy_points": 120, "fantasy_ppg": 10},
        {"player_id": "b", "scoring_settings_id": "s", "season_id": 2023,
         "fantasy_points": 60, "fantasy_ppg": 5},
        {"player_id": "a", "scoring_settings_id": "s", "season_id": 2024,
         "fantasy_points": 90, "fantasy_ppg": 9},
        {"player_id": "a", "scoring_settings_id": "s", "season_id": 2025,
         "fantasy_points": 50, "fantasy_ppg": 5},
    ])
    out = build_training(features, 2025)
    gone = out[(out.player_id == "b") & (out.season_id == 2023)].iloc[0]
    assert gone.next_season_fantasy_points == 0
    assert not bool(gone.next_season_observed)
    assert set(out.season_id) == {2023, 2024}
    assert out.loc[out.season_id.eq(2024), "next_season_fantasy_points"].iloc[0] == 50
