# Architecture

## System flow

1. Python ingestion/orchestration retrieves NFLverse football data and Sleeper fantasy data independently.
2. Store versioned raw source archives in Parquet or object storage with source and coverage metadata.
3. Python feature jobs join the NFLverse and Sleeper evidence on canonical game, player, team, and scoring identities, then stage derived datasets in Parquet.
4. Validate player identity and transformed data before loading curated facts, dimensions, and query-serving analytics into Supabase/PostgreSQL.
5. Keep the full high-volume play-by-play dataset in Parquet or object storage by default. Load only selected curated facts or aggregates to the database.
6. Train chronological production forecasts and publish scoring-specific projections and valuations by advancing validated publication pointers.
7. FastAPI serves the current publication and combines it with public Sleeper league data for on-demand scenarios. React presents rankings, league analysis, picks, trades and season outlook.

## Source ownership

- NFLverse owns NFL football data: player biography and NFL identifiers, teams, schedules/games, football statistics, usage, participation, advanced metrics, injuries, depth charts, and play-by-play.
- Sleeper owns fantasy-specific data: its player directory, supported fantasy statistics/points, scoring and league settings, rosters, matchups, drafts, and transactions.
- NFLverse fantasy-point, expected-fantasy-point, ranking, or projection fields are not warehouse fantasy truth.

## Identity

The player bridge associates source identifiers with canonical player UUIDs and retains match method, confidence, review state and conflicting candidates. League analysis uses primary reviewed matches and keeps unmapped assets visible. Team defenses use canonical franchise IDs and team aliases.

## Current implementation

Canonical scores bind a game, canonical player or team, and scoring settings version. PostgreSQL maintains the current successful player scoring view alongside historical calculations. Forecasts and pick prices are served only with compatible publication and scoring IDs. Cache lifetimes bound warehouse and public league reads. The app reports stale or missing inputs and unsupported league rules at the API boundary.

See [pipeline operations](pipeline_documentation.md), the [Phase 3 warehouse guide](phase3-warehouse.md), and [Phase 6 validation and deployment](phase-6/completion-report.md).
