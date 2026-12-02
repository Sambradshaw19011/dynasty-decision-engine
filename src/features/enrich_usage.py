"""Join archived NFLverse usage to one row per player-season without PBP tables.

Only observed, season-scoped inputs are used; missing historical source
coverage remains NULL. The full red-zone archive is required for training.
"""
from __future__ import annotations

import io
import json
import re

import pandas as pd

BUCKET = "nflverse-data"
OPPORTUNITIES = ("red_zone_carries", "goal_line_carries", "red_zone_targets", "goal_line_targets")
SNAP_FEATURES = ("offense_snaps", "offense_snap_games")
PARTICIPATION_FEATURES = ("offense_play_participations",)
GSIS_PATTERN = re.compile(r"00-\d{7}")


def load_snapshot(bucket, dataset, season, *, required=False):
    prefix = f"feature_sources/{dataset}/{season}"
    entries = bucket.list(prefix, {"limit": 100})
    files = [entry for entry in entries if entry.get("name", "").endswith(".parquet")]
    if not files:
        if required:
            raise ValueError(f"Missing required {dataset} archive for {season}")
        return None
    selected = max(files, key=lambda e: (e.get("updated_at") or e.get("created_at") or "", e["name"]))
    return pd.read_parquet(io.BytesIO(bucket.download(f"{prefix}/{selected['name']}")))


def fetch_dim_players(client):
    rows = []
    offset = 0
    while True:
        batch = (client.table("dim_player").select("player_id,gsis_id")
                 .order("player_id").range(offset, offset + 999).execute().data or [])
        rows.extend(batch)
        if len(batch) < 1000:
            break
        offset += len(batch)
    index = pd.DataFrame(rows).dropna(subset=["gsis_id"])
    if index.gsis_id.duplicated().any():
        raise ValueError("Ambiguous GSIS player mappings")
    return dict(zip(index.gsis_id.astype(str), index.player_id))


def cleaned_name(series):
    return series.fillna("").astype(str).str.casefold().str.replace(r"[^a-z0-9]", "", regex=True)


def normalize_team(series):
    return series.fillna("").astype(str).str.upper().replace(
        {"LA": "LAR", "STL": "LAR", "SD": "LAC", "OAK": "LV", "WSH": "WAS"}
    )


def historical_roster(roster, mapping, season):
    required = {"gsis_id", "full_name", "team", "position"}
    if not required.issubset(roster.columns):
        raise ValueError(f"Roster {season} missing {sorted(required-set(roster.columns))}")
    reg = roster.loc[roster["game_type"].eq("REG")].copy() if "game_type" in roster else roster.copy()
    reg = reg.loc[reg.gsis_id.notna()].copy()
    reg["player_id"] = reg.gsis_id.map(mapping)
    reg = reg.loc[reg.player_id.notna()].copy()
    reg["_name"] = cleaned_name(reg.full_name)
    reg["_team"] = normalize_team(reg.team)
    # Only accept a name/team correspondence identifying exactly one GSIS ID.
    valid = reg.groupby(["_name", "_team"], dropna=False).gsis_id.nunique()
    valid = valid[valid.eq(1)].index
    crosswalk = reg.loc[reg.set_index(["_name", "_team"]).index.isin(valid),
                        ["_name", "_team", "gsis_id"]].drop_duplicates()
    # Historical position is kept separately from the warehouse's latest position.
    valid_pos = reg.loc[reg.position.isin(["QB", "RB", "WR", "TE"])].copy()
    counts = valid_pos.groupby(["player_id", "position"]).size().reset_index(name="weeks")
    counts = counts.sort_values(["player_id", "weeks", "position"], ascending=[True, False, True])
    top = counts.drop_duplicates("player_id")[["player_id", "position"]]
    top = top.rename(columns={"position": "historical_position"})
    return crosswalk, top


def aggregate_snap_counts(snaps, crosswalk, mapping, season):
    required = {"player", "team", "game_id", "offense_snaps"}
    if not required.issubset(snaps.columns):
        raise ValueError(f"Snap counts {season} missing {sorted(required-set(snaps.columns))}")
    reg = snaps.loc[snaps.game_type.eq("REG")].copy() if "game_type" in snaps else snaps.copy()
    reg["_name"] = cleaned_name(reg.player)
    reg["_team"] = normalize_team(reg.team)
    joined = reg.merge(crosswalk, on=["_name", "_team"], how="inner", validate="many_to_one")
    joined["player_id"] = joined.gsis_id.map(mapping)
    joined = joined.dropna(subset=["player_id", "game_id"])
    joined["offense_snaps"] = pd.to_numeric(joined.offense_snaps, errors="coerce")
    joined = joined.dropna(subset=["offense_snaps"])
    if joined.empty:
        raise ValueError(f"No validated snap-to-GSIS matches in {season}")
    result = joined.groupby("player_id", as_index=False).agg(
        offense_snaps=("offense_snaps", "sum"),
        offense_snap_games=("game_id", "nunique"),
    )
    print(json.dumps({"season": season, "dataset": "snap_counts", "source_rows": len(reg),
                      "matched_rows": len(joined), "matched_players": len(result)}), flush=True)
    return result


def aggregate_participation(participation, mapping, season, valid_reg_games):
    required = {"nflverse_game_id", "play_id", "offense_players"}
    if not required.issubset(participation.columns):
        raise ValueError(f"Participation {season} missing {sorted(required-set(participation.columns))}")
    records = []
    for game, play, listed in participation[["nflverse_game_id", "play_id", "offense_players"]].itertuples(index=False, name=None):
        if pd.isna(game) or pd.isna(play) or listed is None or str(game) not in valid_reg_games:
            continue
        ids = set(GSIS_PATTERN.findall(str(listed)))
        for gsis in ids:
            player = mapping.get(gsis)
            if player is not None:
                records.append((str(game), str(play), player))
    if not records:
        raise ValueError(f"No mapped offensive participation for {season}")
    unique = pd.DataFrame(records, columns=["game", "play", "player_id"]).drop_duplicates()
    out = unique.groupby("player_id", as_index=False).size().rename(columns={"size": "offense_play_participations"})
    print(json.dumps({"season": season, "dataset": "participation", "plays": len(participation),
                      "mapped_player_plays": len(unique), "matched_players": len(out)}), flush=True)
    return out


def augment_features(client, features):
    if features.duplicated(["season_id", "player_id", "scoring_settings_id"]).any():
        raise ValueError("Duplicate season-feature keys before joining archived usage")
    mapping = fetch_dim_players(client)
    bucket = client.storage.from_(BUCKET)
    result = features.copy()
    for name in OPPORTUNITIES + SNAP_FEATURES + PARTICIPATION_FEATURES:
        result[name] = float("nan")
    result["historical_position"] = None
    audit = []
    for year in sorted(result.season_id.unique()):
        year = int(year)
        red = load_snapshot(bucket, "red_zone_player_games", year, required=True)
        required_red = {"source_player_id", *OPPORTUNITIES}
        if not required_red.issubset(red.columns):
            raise ValueError(f"Malformed {year} red-zone artifact: {sorted(required_red-set(red.columns))}")
        red = red.copy()
        red["player_id"] = red.source_player_id.astype(str).map(mapping)
        unmapped = int(red.player_id.isna().sum())
        red = red.dropna(subset=["player_id"])
        if red.empty:
            raise ValueError(f"No matched red-zone players in season {year}")
        for name in OPPORTUNITIES:
            red[name] = pd.to_numeric(red[name], errors="raise")
            if (red[name] < 0).any():
                raise ValueError(f"Negative {name} in season {year}")
        red = red.groupby("player_id", as_index=False)[list(OPPORTUNITIES)].sum()
        roster = load_snapshot(bucket, "weekly_rosters", year)
        crosswalk = None
        if roster is not None:
            crosswalk, positions = historical_roster(roster, mapping, year)
        else:
            positions = None
        snaps = load_snapshot(bucket, "snap_counts", year)
        snap_agg = aggregate_snap_counts(snaps, crosswalk, mapping, year) if snaps is not None and crosswalk is not None else None
        participation = load_snapshot(bucket, "participation", year)
        if participation is not None:
            regular = (client.table("dim_game").select("game_id").eq("season_id", year)
                       .eq("season_type", "REG").range(0, 999).execute().data or [])
            valid_reg_games = {str(x["game_id"]) for x in regular}
            if not valid_reg_games:
                raise ValueError(f"No regular season games in dim_game for {year}")
            part_agg = aggregate_participation(participation, mapping, year, valid_reg_games)
        else:
            part_agg = None
        year_mask = result.season_id.eq(year)
        year_players = set(result.loc[year_mask, "player_id"])
        for frame, columns, fill_missing in [
            (red, OPPORTUNITIES, True),
            # Unmatched identities are unknown, not proof of zero snaps/plays.
            (snap_agg, SNAP_FEATURES, False),
            (part_agg, PARTICIPATION_FEATURES, False),
            (positions, ("historical_position",), False),
        ]:
            if frame is None:
                continue
            if frame.player_id.duplicated().any():
                raise ValueError(f"Duplicate mapped player values for {year}")
            lookups = frame.set_index("player_id")
            for column in columns:
                projected = result.loc[year_mask, "player_id"].map(lookups[column])
                result.loc[year_mask, column] = projected.fillna(0) if fill_missing else projected
        audit.append({
            "season": year, "feature_players": len(year_players),
            "red_zone_source_players": len(red), "red_zone_unmapped_player_games": unmapped,
            "roster_available": roster is not None,
            "snap_available": snaps is not None,
            "snap_mapped_players": 0 if snap_agg is None else len(snap_agg),
            "participation_available": participation is not None,
            "participation_mapped_players": 0 if part_agg is None else len(part_agg),
        })
    if result.duplicated(["season_id", "player_id", "scoring_settings_id"]).any():
        raise ValueError("Enrichment duplicated season-feature keys")
    return result, pd.DataFrame(audit)
