from copy import deepcopy

import pytest

from src.ingestion.nflverse.refresh_dst import (
    FUMBLE_FIELDS, RAW_FUMBLE_FIELDS, harmless_formation_correction,
)

PLAY = "(7:04) 9-J.Johnson FUMBLES (Aborted) at WAS 40, RECOVERED by WAS-95-J.Newton at WAS 38."


def record(description):
    result = dict.fromkeys(FUMBLE_FIELDS)
    result.update(play_description=description, fumble=1, fumble_lost=0)
    result["raw_fumble_fields"] = dict.fromkeys(RAW_FUMBLE_FIELDS)
    result["raw_fumble_fields"]["desc"] = description
    return result


@pytest.mark.parametrize("formation", ["Shotgun", "No Huddle", "No Huddle, Shotgun", "Shotgun, No Huddle"])
def test_formation_only(formation):
    old = record(PLAY)
    new = record(PLAY.replace("(7:04)", f"(7:04) ({formation})"))
    assert harmless_formation_correction(old, new)
    assert harmless_formation_correction(new, old)


def test_changed_recovery_team_is_blocked():
    old = record(PLAY)
    new = record(PLAY.replace("WAS-95", "ARI-95"))
    assert not harmless_formation_correction(old, new)


def test_changed_structured_fumble_is_blocked():
    old = record(PLAY)
    new = record(PLAY.replace("(7:04)", "(7:04) (Shotgun)"))
    new["fumble_lost"] = 1
    assert not harmless_formation_correction(old, new)


def test_changed_raw_recovery_is_blocked():
    old = record(PLAY)
    new = deepcopy(old)
    new["raw_fumble_fields"]["fumble_recovery_1_team"] = "ARI"
    assert not harmless_formation_correction(old, new)


def test_mismatched_descriptions_are_blocked():
    old = record(PLAY)
    new = deepcopy(old)
    new["play_description"] = PLAY.replace("(7:04)", "(7:04) (Shotgun)")
    assert not harmless_formation_correction(old, new)


def test_changed_clock_or_aborted_annotation_is_blocked():
    old = record(PLAY)
    assert not harmless_formation_correction(old, record(PLAY.replace("7:04", "7:05")))
    assert not harmless_formation_correction(old, record(PLAY.replace("(Aborted)", "(Shotgun)")))
