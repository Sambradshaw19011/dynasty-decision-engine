from src.ingestion.nflverse.refresh_player_scores import invalid_refresh_outcomes


def row(week, outcome):
    return {"week_number": week, "outcome": outcome}


def test_trailing_incomplete_week_is_deferred():
    assert invalid_refresh_outcomes([
        row(12, "refreshed"), row(13, "skipped_incomplete_games")
    ]) == []


def test_interior_incomplete_week_is_not_ignored():
    gap = row(12, "skipped_incomplete_games")
    assert invalid_refresh_outcomes([gap, row(13, "refreshed")]) == [gap]


def test_other_failure_is_not_ignored():
    failure = row(13, "skipped_missing_stats")
    assert invalid_refresh_outcomes([row(12, "unchanged"), failure]) == [failure]


def test_no_completed_week_is_not_success():
    incomplete = row(1, "skipped_incomplete_games")
    assert invalid_refresh_outcomes([incomplete]) == [incomplete]
