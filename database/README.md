# Database

Migrations 001–011 evolve the managed PostgreSQL warehouse. For an empty database with managed service roles, use `tests/sql/phase7_bootstrap.sql` with psql. It applies `database/schema.sql` between 002 and 003, recreates the weekly-statistics pagination index, and contains no data seeds. An existing managed warehouse already has the recovered scoring objects. See the [schema guide](../docs/database_schema.md) and [release checklist](../docs/phase-7-release-checklist.md) for D/ST operations, private access and disposable verification.

Coordinate migration 011 with the updated expanded publisher. It requires a validated Sleeper roster manifest whenever the service role advances the player publication and removes direct service-role access to the legacy offensive publisher and pointer writes. Existing publications and read grants are retained.
