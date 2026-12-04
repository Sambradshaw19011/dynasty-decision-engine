# Dynasty Decision Engine

Dynasty Decision Engine is a fantasy football analytics project for evaluating dynasty player value, roster decisions, rookie draft picks, and trades.

## Data and architecture

- **NFLverse** is the source of truth for NFL players and identifiers, teams, games, schedules, football statistics, usage, and other football data. NFLverse fantasy-point and projection fields are not warehouse fantasy truth.
- **Sleeper** is the source of truth for fantasy-specific player-directory data, fantasy points and statistics where verified, league/scoring settings, rosters, matchups, drafts, and transactions.
- **Supabase/PostgreSQL** serves curated scores, features, projections and valuations. Raw play-by-play remains in local or object storage unless curated for database use.
- **Python** handles ingestion, validation and modeling. FastAPI serves the application and React renders the decision tools.

See [docs/architecture.md](docs/architecture.md), [docs/data_sources.md](docs/data_sources.md), and [docs/database_schema.md](docs/database_schema.md) for design boundaries and current status.

## Project status

| Phase | Capabilities |
| --- | --- |
| 1–2 | NFLverse and Sleeper data, scoring integrity, warehouse features and injury context |
| 3 | Player projection and valuation publications, including kickers and team defenses |
| 4 | Read-only league import, rankings, rookie pick valuation and trade evaluation |
| 5 | Season simulations, postseason odds, team strategy, trade recommendations, player risk and heuristic rookie pick scenarios |
| 6 | Final production deployment and project submission |

For the local application command, environment variables, analytics API and
acceptance checks, see [Phase 5 implementation and verification](docs/phase-5-completion.md).

The preserved exploration notebooks are:

- [NFLverse exploration](notebooks/exploratory_analysis/explore_nflverse.ipynb)
- [Sleeper exploration](notebooks/exploratory_analysis/explore_sleeper.ipynb)

## Getting started

### Requirements

- Python 3.11 or newer
- Git
- VS Code (recommended)

### Create and activate a virtual environment

**Windows PowerShell**
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS/Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install dependencies and configure local environment

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add the backend credentials for the database
you are authorized to use. Git ignores `.env`. The Playwright fixture works
without live credentials.

### Verify the setup

```bash
python -m src.main
pytest
```

## Repository guide

- `config/`: application environment settings
- `data/raw/`: source-specific raw data; do not commit downloaded datasets
- `data/processed/`: source-specific processed data
- `data/staging/`: local intermediate data, planned as Parquet
- `database/migrations/`: PostgreSQL schema, scoring and publication migrations
- `src/application/`: FastAPI, Sleeper and Supabase adapters, and decision services
- `src/ingestion/`: NFLverse and Sleeper ingestion
- `src/processing/`: future data cleaning and transformation
- `src/features/`, `src/models/`, `src/valuation/`: future modeling and dynasty valuation
- `src/analytics/`: future roster, player, usage, and matchup analysis
- `src/validation/`: future data and database validation
- `notebooks/exploratory_analysis/`: preserved source research notebooks
- `tests/`: automated tests
- `docs/`: architecture, sources, schema plan, dictionary, and pipeline status
- `frontend/`: React application and Playwright browser tests
