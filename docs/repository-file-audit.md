# Phase 7 repository file-retention audit

**Baseline reviewed:** PR #17, `feature/phase-7-review`, head `b744263`. The tracked-file inventory contains **829 files**, of which **567 (~1.24 GiB)** were in the historical `pbp_parquet_backup/` dataset. This is a source-control review, not a production deployment or a new SRS sign-off.

## Decisions

| Files or directories | Decision | Reason / SRS dependency |
| --- | --- | --- |
| `pbp_parquet_backup/**/*.parquet` | Remove **from Git tracking**, preserve storage archives | Duplicate local historical PBP export data is already held as versioned Supabase Storage objects, 2005–2026; retaining huge binaries in every working tree is not needed for the web application. Keep FR-001/002, FR-005 and FR-020 evidence through remote archives and manifests. |
| `pbp_parquet_backup/**/manifest.json`, `*.manifest.json`, `*.import_manifest.json`, `storage_upload_manifest.json` | Move to `docs/provenance/pbp/`, byte-for-byte | Source counts, checksums and provenance support FR-020, FR-021 and reproducible pipeline audits. |
| `src/ingestion/nflverse/*` and `.github/workflows/*` | Keep unchanged | Weekly ingestion, storage/archive management, D/ST scoring and safe recovery. Existing optional local PBP utilities can be used with regenerated/local files. |
| `src/application/*`, including `cut_return_backfill.json` | Keep unchanged | **Runtime dependency** of Daniel Jones/Aaron Rodgers/Tyreek Hill fallback, valuation, rosters, rankings, trade analysis and simulations. The JSON is not a disposable temporary file. |
| `src/ml/*`, `src/features/*`, `src/draft/*` | Keep unchanged | Required SRS predictions, feature engineering, draft pricing and reproducibility. |
| `database/schema.sql`, `database/migrations/*`, `sql/*` | Keep unchanged | Clean bootstrap, legacy migrations, scoring constraints, D/ST recovery/writer fences. Do not assume `schema.sql` duplicates the full migration chain. |
| `tests/*`, `tests/sql/*`, `frontend/e2e/*` | Keep unchanged | Acceptance tests for SRS requirements, historical pipeline and UI behavior. |
| `frontend/src/*`, package manifests and lockfile | Keep unchanged | Required SRS user interface and deterministic frontend builds. |
| `docs/phase-5-*`, `docs/phase-6/*`, `docs/phase-7-*`, screenshots and historical model evidence JSON | Keep | Testing/model evidence and explanatory material required by SRS NFR-010 and project demonstration; old screenshots can help establish progression. |
| `sleeper_validation/*` | Keep | Week 7/8 external scoring fixtures and source data examples for validation. |
| `notebooks/exploratory_analysis/*` | Keep | Historical source research/evidence and reproducibility. |
| `src/validation/calssifcation_audit` | Keep for now | One-off Fred Warner forced-fumble source investigation. Name/location could be improved later, but deleting it provides negligible space savings and discards provenance. |
| `data/*/.gitkeep`, `logs/.gitkeep`, package `__init__.py` placeholders | Keep | Tiny intentional layout/package markers; deleting them has little benefit and can affect local workflow expectations. |
| `docs/phase-7-roadmap.md` | Update | Previously described Phase 7 as future dynamic league modeling, conflicting with the agreed final SRS cleanup/acceptance scope. |

## Safety and effects

1. The only removed tracked files are under `pbp_parquet_backup/`; every non-backup source, schema, test and workflow file remains byte-identical, apart from explicit documentation and `.gitignore` edits.
2. All 40 backup JSON manifests are retained unchanged in `docs/provenance/pbp/`.
3. The original Git commit `b744263` preserves the old binaries in history. No force-push or Git-history rewrite is performed.
4. A checkout no longer includes optional local Parquet inputs. Manual historical consolidation/upload commands continue to accept the original path but require those files to be restored or regenerated. This is a local convenience change, **not** a change to the live application or automated pipeline.
5. The current managed 2026 PBP object is newer than the previously exported local snapshot. The 2005–2025 remote object sizes were verified against tracked consolidated files; upload-time hashes are documented in the preserved manifest, but no fresh current-object rehash was done.
6. Final CI, a fresh-environment smoke test and the instructor's pending SRS amendments are **not** waived by file cleanup.

See [the PBP cleanup audit](pbp-repository-cleanup.md) and [SRS traceability](phase-7-srs-traceability.md).
