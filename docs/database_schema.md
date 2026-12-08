# Database schema and storage

Supabase/PostgreSQL serves normalized dimensions, weekly facts, scoring and publication state. Versioned Parquet holds high-volume play-by-play and participation. Public Sleeper roster requests and hypothetical trade analyses are processed in the application. This is the layout used by the current application.

| Migration | Ownership |
| --- | --- |
| 001–002 | NFL and Sleeper player identities, bridge, NFL dimensions, weekly player statistics |
| 003–005 | Canonical scoring view and refresh checks, season feature/training views, injuries |
| 006–008 | Model registry, offensive and expanded four-horizon projections and valuations, recent source access |
| 009–010 | Fantasy rookie draft history, model provenance, linked pick valuations, publication and distribution constraints |

An existing managed warehouse already contains the legacy scoring prerequisites. For an empty application warehouse, the recovered `database/schema.sql` runs between 002 and 003. The psql harness in `tests/sql/phase7_bootstrap.sql` verifies that order, and `phase7_scoring.sql` tests two scoring formats and private role permissions. The [release checklist](phase-7-release-checklist.md) covers managed data and D/ST operation prerequisites. See [data dictionary](data_dictionary.md), [Phase 3 warehouse](phase3-warehouse.md) and [draft methodology](phase4-draft-picks.md) for grains, sources and checks.

The profile ID scopes scoring, model registry and publication pointers. The player run scopes projections and player valuations. Pick publications link to the exact player run. The bridge uniquely keys source system, identifier type and source ID, and stores review status and canonical UUID separately. A known Sleeper identity remains valid when its bridge is unresolved or a model row is unavailable.
