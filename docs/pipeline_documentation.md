# Pipeline documentation

## Status

GitHub Actions runs the scheduled NFLverse, defensive scoring and injury workflows. Feature extraction, historical evaluation and model publication use their own workflow steps and scoring-scoped artifacts. The exploratory notebooks preserve early research.

## Pipeline stages

1. **Configure:** read local credentials/settings without committing secrets.
2. **Ingest:** retrieve NFLverse football datasets and verified Sleeper endpoints separately.
3. **Capture raw:** preserve source responses/files and record endpoint/dataset, retrieval time, and coverage.
4. **Stage and transform:** use Python and Parquet for local feature preparation and immutable source archives.
5. **Validate and reconcile:** check source-specific schemas and identifiers; retain ambiguous or unmatched player mappings for review.
6. **Load:** write curated facts and dimensions to Supabase/PostgreSQL; leave full high-volume play-by-play in Parquet/object storage by default.
7. **Analyze:** build query-serving views and fantasy/dynasty analyses without merging source ownership.

## Implementation status

| Component | Status |
|---|---|
| Environment/setup entry point | Server variables in `.env.example`, test fixtures and Docker image |
| NFLverse/Sleeper exploration | Existing notebooks; preserved under `notebooks/exploratory_analysis/` |
| NFLverse weekly stats and scoring | Thursday 14:00 UTC. The job upserts supported source records and refreshes recent scoring where configured. |
| Defensive scoring refresh | Tuesday and Friday 14:00 UTC. Uses a durable operation journal, writer fence and verified stage checkpoints. |
| Injury ingestion | Tuesday and Friday 15:00 UTC. Missing reports remain distinguishable from observed injury statuses. |
| Player crosswalk and normalization | Canonical dimensions and primary reviewed mappings. Unmatched and ambiguous records remain reviewable. |
| Features, models and dynasty valuation | Chronological snapshots and held-out evaluation. Scoring-scoped registry and atomic projection/pick publication pointers. |

Scheduled writers use workflow concurrency groups with cancellation disabled. Reconcile the latest workflow, source coverage and publication cutoff before diagnosing staleness. Use the operator recovery runbook for any interrupted defensive refresh. The Phase 6 audit reads coverage and publication state without running any writer.

[Defensive refresh operations](weekly-dst-refresh.md) · [Warehouse modeling](phase3-warehouse.md) · [Phase 6 data audit](phase-6/data-validation.md)
