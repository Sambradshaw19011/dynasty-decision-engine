# Historical play-by-play repository cleanup

This report documents a **source-control-only cleanup** of the Phase 7 branch against the original SRS v1.2. It does not change the application, modeling, ingestion code, GitHub Actions, the live warehouse, or any storage objects.

## What was removed from Git tracking

- **567** historical files under `pbp_parquet_backup/`, including `527` Parquet files, totaling **1.24 GiB** before the cleanup.
- The `40` source/consolidation/upload JSON manifests were **preserved unchanged**, moved to [provenance/pbp](provenance/pbp/). They remain part of the evidence trail.
- Generated local `pbp_parquet_backup/` is now in `.gitignore`. The original Python utilities still accept and use this local path; the paths and behavior in their source code have not been changed.

## Verified replacement and risk boundary

The existing `nflverse-data` Supabase Storage bucket has `play_by_play/YYYY.parquet` objects for **2005–2026**. Read-only storage-catalog checks on December 8, 2026 found the **2005–2025 object sizes equal** to the corresponding consolidated repository Parquet sizes. The remote **2026 object is newer and larger**, as expected after subsequent in-season updates.

The original `storage_upload_manifest.json`, now under [provenance/pbp/consolidated](provenance/pbp/consolidated/), records per-season row counts, SHA-256, and the uploader's successful remote download-and-hash verification **at the original upload time**. This cleanup did **not** download and rehash all current remote objects; equal byte counts are not themselves cryptographic proof. The ongoing canonical storage and pipeline should retain their own versioned manifests and validation.

The Git commit immediately before cleanup, `b74426342ab06e524bb8134e0ef655d09319cecc`, retains the original tracked files in repository history. Do **not** rewrite history or delete production object-storage backups as part of this cleanup. Removing tracked files reduces future checkout working-tree size but does **not** shrink old Git history automatically.

## Effect on tools and runtime

The web app, model publication, scoring, roster and trade analysis, live PBP storage, scheduled ingestion, migrations, tests, and API use their existing code and services. The legacy, on-demand local consolidation/upload utilities still support `pbp_parquet_backup/` when a developer **supplies or regenerates local data**. A fresh clone no longer has historical raw data pre-populated in that optional directory; users must download or restore those files to run local-only archival commands.

If an environment unexpectedly depends on those Git-tracked local copies, restore the affected files from the recorded pre-cleanup commit before proceeding. Do not mask missing data or change the analytical output.

## SRS preservation

- **FR-001/002/003/008/020:** ingestion sources, pipelines, historical validation and play-by-play evidence are retained via application code, archive manifests and live object storage.
- **FR-005:** PostgreSQL schema and physical-storage crosswalk remain unchanged; the proposed architecture amendment remains pending acceptance.
- **FR-009/010/011/021, NFR-005:** training, model publications, deterministic inputs and runtime cohort fallback remain unchanged.
- **FR-014/018/023:** rookie draft analysis/visualization limits and proposed amendments remain unchanged.
- **NFR-010:** attribution, schema, model/warehouse reports, acceptance results, and all screenshots are preserved.

No SRS requirement has been marked as newly verified by this repository-only cleanup. See [Phase 7 traceability](phase-7-srs-traceability.md) and [acceptance report](phase-7-acceptance-report.md).
