# Architecture

The web application has three tiers. React renders the dashboard, player profiles, draft analysis, rosters, trades, season outlook and settings. FastAPI validates requests and calls separate services for identity, valuation comparison, depth and simulation. The backend queries the curated PostgreSQL warehouse and public Sleeper data. Browser sessions have no warehouse credentials.

The data pipeline has a separate runtime. NFLverse ingests football data and Sleeper supplies fantasy-scoped records. Python normalizes IDs, scores validated NFL stat lines, extracts as-of-cutoff features, trains and evaluates models, and publishes an immutable run and its pointer. Versioned Parquet holds large source facts and warehouse jobs retain retrieval and validation metadata. PostgreSQL stores normalized dimensions/facts and query-serving results.

Sleeper source IDs preserve fantasy ownership. Canonical NFLverse IDs join football facts and model results. A reviewed bridge connects them. A model publication is never used as the source of identity. The frontend communicates the chosen scoring profile; each application request stays on that profile. A current draft run inherits the player-run scoring, horizon and trade-value anchor. Hypothetical trades only change a temporary analysis copy.

See the [warehouse model architecture](phase3-warehouse.md), [schema guide](database_schema.md), [pipeline](pipeline_documentation.md), and [deployment checklist](phase-7-release-checklist.md).
