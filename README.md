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
| 6 | System verification, release preparation and senior project materials |

See the [Phase 6 completion report](docs/phase-6/completion-report.md),
[user guide](docs/phase-6/user-guide.md), and [deployment runbook](docs/phase-6/deployment-runbook.md).
Connect a public Sleeper league once on **League Overview**. The selection
follows you to **Roster** and **Trade Analyzer**. League Overview also runs
simulations and shows standings and strategy. Trade Analyzer builds packages
and shows team context and recommendations. See the
[UI relocation map and desktop/mobile screenshots](docs/phase-6/ui-refinement.md).

The preserved exploration notebooks are:

- [NFLverse exploration](notebooks/exploratory_analysis/explore_nflverse.ipynb)
- [Sleeper exploration](notebooks/exploratory_analysis/explore_sleeper.ipynb)

## Getting started

### Requirements

- Python 3.11 or newer
- Node.js 22 and npm
- Git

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
python -m pip install -c requirements-phase3.txt -r requirements.txt -r requirements-app.txt
```

Copy the server environment template and configure the authorized warehouse.
The browser fixture works without a warehouse.

**Windows PowerShell**

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python -m uvicorn src.application.api:app --host 127.0.0.1 --port 8174
```

**macOS/Linux**

```bash
test -f .env || cp .env.example .env
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn src.application.api:app --host 127.0.0.1 --port 8174
```

Open [the application](http://127.0.0.1:8174). Verify the process at
`/api/health` and warehouse readiness at `/api/ready`. A readiness error can
indicate missing credentials, an unavailable warehouse or an unpublished
scoring profile. If the root returns 404, build the frontend before starting
FastAPI. Use a different loopback port when 8174 is occupied.
FastAPI serves the browser build and API from the same origin. The application
uses the backend variables `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
`APP_SCORING_SETTINGS_ID` and `APP_ALLOWED_ORIGINS` are optional.

### Test

```sh
python -m pytest -q
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend run test:e2e
```

In Windows PowerShell, use `npm.cmd` if execution policy blocks the npm
PowerShell shim. Set `PLAYWRIGHT_PYTHON` to the virtual environment's
interpreter if `python` points elsewhere.
Playwright runs on port 18774 by default. See the Phase 6 UI report for live
and screenshot flags.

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
