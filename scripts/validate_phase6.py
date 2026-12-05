"""Read-only release evidence from the warehouse and configured publication."""
import csv
import json
import os
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

import psycopg2
from psycopg2 import sql

from src.application.data import Warehouse, settings, team_code
from src.ml.weekly_inference import BUCKET


RELATIONS = (
    "dim_player", "dim_team", "dim_game", "dim_sleeper_player", "bridge_player_ids",
    "fact_player_weekly_stats", "fact_team_weekly_stats",
    "fact_calculated_player_weekly_scores", "fact_calculated_team_weekly_scores",
    "fact_player_weekly_participation", "fact_team_fumble_events",
    "fact_player_weekly_injuries",
)


def scoring_reference(cursor, scoring, directory):
    references = {}
    for path in sorted(directory.glob("week_*_player_scores.csv")):
        with path.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                key = (int(row["season"]), int(row["week"]), row["sleeper_player_id"])
                references.setdefault(key, set()).add(float(row["sleeper_points"]))
    rows = [
        dict(season=year, week=week, source_id=source, points=next(iter(scores)))
        for (year, week, source), scores in references.items()
        if len(scores) == 1 and source.isdigit()
    ]
    cursor.execute("""
        with reference as (
          select * from jsonb_to_recordset(%s::jsonb)
            as ref(season integer, week integer, source_id text, points numeric)
        ), matches as (
          select ref.*, b.player_id, p.position, score.n, score.points as warehouse_points
          from reference ref
          left join public.bridge_player_ids b
            on b.source_system = 'sleeper' and b.identifier_type = 'sleeper_player_id'
            and b.source_player_id = ref.source_id and b.review_status = 'matched' and b.is_primary
          left join public.dim_player p on p.player_id = b.player_id
          left join lateral (
            select count(*) as n, sum(s.calculated_points) as points
            from public.v_current_player_weekly_scores s
            where s.player_id = b.player_id and s.season_id = ref.season and s.week = ref.week
              and s.season_type = 'REG' and s.scoring_settings_id = %s
          ) score on true
        )
        select coalesce(position, 'unknown'), count(*), count(*) filter (where player_id is null),
          count(*) filter (where player_id is not null and n = 0),
          count(*) filter (where n > 1), count(*) filter (where n = 1),
          count(*) filter (where n = 1 and abs(points - warehouse_points) > 0.01)
        from matches
        group by grouping sets ((), (position))
        order by grouping(position) desc, position
        """, (json.dumps(rows), scoring))
    keys = ("reference_rows", "unmapped", "no_score", "multiple_scores", "compared", "mismatches")
    totals = dict(zip(keys, cursor.fetchone()[1:]))
    by_position = {row[0]: dict(zip(keys, row[1:])) for row in cursor}
    defenses = [
        dict(season=year, week=week, code=team_code(source), points=next(iter(scores)))
        for (year, week, source), scores in references.items()
        if len(scores) == 1 and source.isascii() and source.isalpha() and 2 <= len(source) <= 3
    ]
    cursor.execute("""
        with reference as (
          select * from jsonb_to_recordset(%s::jsonb)
            as ref(season integer, week integer, code text, points numeric)
        ), matches as (
          select ref.*, score.n, score.points as warehouse_points
          from reference ref
          left join lateral (
            select count(*) as n, sum(s.calculated_points) as points
            from public.fact_calculated_team_weekly_scores s
            where s.team_code = ref.code and s.season_id = ref.season and s.week = ref.week
              and s.season_type = 'REG' and s.scoring_settings_id = %s
          ) score on true
        )
        select count(*), count(*) filter (where n = 0), count(*) filter (where n > 1),
          count(*) filter (where n = 1),
          count(*) filter (where n = 1 and abs(points - warehouse_points) > 0.01)
        from matches
        """, (json.dumps(defenses), scoring))
    defense_keys = ("reference_rows", "no_score", "multiple_scores", "compared", "mismatches")
    return dict(totals, by_position=by_position, defenses=dict(zip(defense_keys, cursor.fetchone())),
                excluded=len(references) - len(rows) - len(defenses), tolerance=0.01)


def warehouse_audit(connection, scoring, season, reference):
    connection.set_session(readonly=True, isolation_level="REPEATABLE READ")
    result = {}
    with connection, connection.cursor() as cursor:
        cursor.execute("set local statement_timeout = '12s'")
        for table in RELATIONS:
            cursor.execute(
                "select column_name from information_schema.columns "
                "where table_schema = 'public' and table_name = %s", (table,),
            )
            columns = {row[0] for row in cursor}
            if not columns:
                result[table] = {"status": "relation_unavailable"}
                continue
            fields = [sql.SQL("count(*)")]
            groups = [sql.Identifier(name) for name in ("season_id", "season_type") if name in columns]
            if "week" in columns:
                fields.extend([sql.SQL("min(week)"), sql.SQL("max(week)"), sql.SQL("count(distinct week)")])
            for name in ("player_id", "game_id", "calculated_points"):
                if name in columns:
                    fields.append(sql.SQL("count(*) filter (where {} is null)").format(sql.Identifier(name)))
            query = sql.SQL("select {} from public.{}").format(
                sql.SQL(", ").join(groups + fields), sql.Identifier(table),
            )
            if groups:
                query += sql.SQL(" group by {0} order by {0}").format(sql.SQL(", ").join(groups))
            cursor.execute("savepoint coverage_query")
            try:
                cursor.execute(query)
            except psycopg2.errors.QueryCanceled:
                cursor.execute("rollback to savepoint coverage_query")
                cursor.execute("release savepoint coverage_query")
                result[table] = {"status": "statement_timeout"}
                continue
            names = [item.name for item in cursor.description[:len(groups)]] + ["rows"]
            if "week" in columns:
                names += ["first_week", "last_week", "distinct_weeks"]
            names += [f"missing_{name}" for name in ("player_id", "game_id", "calculated_points") if name in columns]
            result[table] = [dict(zip(names, row)) for row in cursor]
            cursor.execute("release savepoint coverage_query")
        cursor.execute("select run_status, count(*), max(started_at) from public.pipeline_runs group by run_status")
        result["pipeline_runs"] = [dict(status=status, count=count, latest=latest) for status, count, latest in cursor]
        cursor.execute(
            "select count(*) from public.dim_sleeper_player s where not exists "
            "(select 1 from public.bridge_player_ids b where b.source_player_id = s.sleeper_player_id "
            "and b.source_system = 'sleeper' and b.identifier_type = 'sleeper_player_id' "
            "and b.review_status = 'matched' and b.is_primary and b.player_id is not null)",
        )
        result["sleeper_directory_without_bridge"] = cursor.fetchone()[0]
        cursor.execute("""
            select week, count(*),
              count(*) filter (where home_score is not null and away_score is not null)
            from public.dim_game where season_id = %s and season_type = 'REG'
            group by week order by week
            """, (season,))
        result["regular_schedule"] = [
            dict(week=week, scheduled=scheduled, score_present=scored) for week, scheduled, scored in cursor
        ]
        cursor.execute("""
            select count(*) from (
              select source_player_id, game_id, season_type
              from public.fact_player_weekly_stats
              where season_id = %s and source_player_id is not null and game_id is not null
              group by source_player_id, game_id, season_type having count(*) > 1
            ) duplicates
            """, (season,))
        result["weekly_stats_duplicate_source_game_keys"] = cursor.fetchone()[0]
        cursor.execute("""
            select count(*) filter (where s.player_id is not null and p.player_id is null),
              count(*) filter (where s.game_id is not null and g.game_id is null)
            from public.fact_player_weekly_stats s
            left join public.dim_player p on p.player_id = s.player_id
            left join public.dim_game g on g.game_id = s.game_id
            where s.season_id = %s
            """, (season,))
        result["weekly_stats_orphans"] = dict(zip(("player_id", "game_id"), cursor.fetchone()))
        cursor.execute("""
            select c.relname, c.relrowsecurity,
              has_table_privilege('anon', c.oid, 'select'),
              has_table_privilege('authenticated', c.oid, 'select')
            from pg_class c join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relname = any(%s)
            order by c.relname
            """, ([
                "dim_projection_model_version", "fact_projection_run", "current_projection_publication",
                "current_draft_pick_publication", "v_current_player_weekly_scores",
                "v_current_draft_pick_valuations", "v_current_fantasy_asset_valuations",
                "v_current_fantasy_asset_projections",
            ],))
        names = ("relation", "rls", "anon_select", "authenticated_select")
        result["publication_access"] = [dict(zip(names, row)) for row in cursor]
        if reference:
            result["scoring_reference"] = scoring_reference(cursor, scoring, reference)
    return result


def publication_audit(db, verify_artifacts=False):
    snapshot = db.snapshot()
    profile = snapshot["profile"]
    runs = [
        row for version in profile["models"]
        for row in db.rows(
            "dim_projection_model_version", "model_version,training_through,artifact_path,manifest",
            {"model_version": f"eq.{version}"}, cap=1,
        )
    ]
    if len(runs) != len(profile["models"]):
        raise ValueError("Published model is missing from the registry")
    if verify_artifacts:
        url, _, _ = settings()
        for row in runs:
            path = quote(row["artifact_path"], safe="/")
            digest = sha256()
            with db.http.stream("GET", f"{url}/storage/v1/object/authenticated/{BUCKET}/{path}") as response:
                if not response.is_success:
                    raise ValueError(f"Registered model download failed with HTTP {response.status_code}")
                for chunk in response.iter_bytes():
                    digest.update(chunk)
            row["storage_sha256_verified"] = digest.hexdigest() == row["model_version"]
            if not row["storage_sha256_verified"]:
                raise ValueError("Registered model checksum mismatch")
    return {
        "season": profile["season_id"], "cutoff_week": profile["cutoff_week"],
        "published_at": profile["published_at"], "player_run": profile["player_run_id"],
        "scoring_settings_id": profile["scoring_settings_id"],
        "asset_positions": dict(Counter(row["position"] for row in snapshot["assets"].values())),
        "pick_count": len(snapshot["picks"]), "models": runs,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--warehouse", action="store_true", help="Also audit through DATABASE_URL")
    parser.add_argument("--reference", type=Path, help="Optional directory of Sleeper score extracts")
    parser.add_argument("--verify-artifacts", action="store_true", help="Stream and checksum private model bundles")
    args = parser.parse_args()
    evidence = {"publication": publication_audit(Warehouse(), args.verify_artifacts)}
    if args.warehouse:
        with closing(psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=10, sslmode="require")) as connection:
            evidence["warehouse"] = warehouse_audit(
                connection, evidence["publication"]["scoring_settings_id"],
                evidence["publication"]["season"], args.reference,
            )
    args.output.write_text(json.dumps(evidence, indent=2, default=str) + "\n", encoding="utf-8")
