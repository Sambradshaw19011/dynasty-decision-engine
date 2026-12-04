# Phase 4 application

The React frontend uses one same-origin FastAPI service. The server reads live
Supabase publications and the public Sleeper API. It keeps the service role
credential on the server. The repository contains an explicitly selected
test-only fixture server for browser tests.

## Local start

From the repository root, use Python 3.11 or 3.12 and Node 22.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-app.txt
cp .env.example .env
# Set the warehouse URL and server-only service role key in .env.
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn src.application.api:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000. Interactive API contracts are available at
http://127.0.0.1:8000/docs. Health checks are GET /api/health and GET /api/ready.
Set APP_SCORING_SETTINGS_ID only when a specific published profile must be
chosen. Cross-origin access is disabled by default. APP_ALLOWED_ORIGINS
accepts explicit comma-separated HTTP(S) origins for split local development.

For hot reload, run the API as above and run npm --prefix frontend run dev in
another shell. Vite proxies /api to the loopback backend.

## Demo walkthrough

1. Open Overview and review the publication week, profile and leaders.
2. Filter Rankings to D/ST and open one defense. Check its canonical weekly
   scores and four projection horizons. Use the browser Back button.
3. Open Draft picks and choose a year, round and estimate. Exact slots and
   uncertain scenarios show distinct rows with the contributing sample count.
4. Open League & rosters and select a roster from the launch league. To import
   another public Sleeper league, enter the league ID or a username and season.
   Incompatible profiles show settings differences and block numerical analysis.
5. In Trade evaluator, add a priced asset to one side and a pick to the other,
   then evaluate. Enable roster-aware comparison to choose two teams from a
   compatible league and compare their before and after lineups by horizon.
6. Review Settings & sources for scoring keys, lineup slots, cutoff and run IDs.

## API and analysis

- GET /api/profile, /api/assets, /api/rankings and /api/valuations
- GET /api/assets/{asset_id}, /api/assets/{asset_id}/history and
  /api/assets/{asset_id}/projections
- GET /api/draft-picks
- POST /api/leagues/import
- GET /api/leagues/{league_id}, /rosters, /draft-picks and /analysis under that
  league path
- GET /api/rosters/{roster_id}/analysis?league_id=...
- POST /api/trades/evaluate

The server checks publication pointers around data reads and retries when a
publication moves. Cached snapshots expire after 20 seconds. Trade submission
checks the current pointers again. Application queries return only matching
scoring IDs and pick lineage. The app flags stale picks and suppresses
numeric trade results for stale, unsupported or unpriced legs. POST bodies
are limited to 32 KiB and trade packages to 12 legs per side. Historical
reads are limited to one requested season per asset.

Profile matching uses canonical scoring keys, starter slots, team count,
season and rookie draft length. The launch profile is 12-team superflex,
PPR, TE premium, three rookie rounds, with K and D/ST. Profile mismatches
cannot use the launch estimates. Sleeper imports are public and read-only,
with no authentication or verified roster ownership. Ownership checks refer
to the two selected teams' public league records. No trade execution exists.

IR and taxi members are excluded from optimized starters and remain in
priced roster value. The solver uses the existing Phase 3 slot eligibility
and maximizes each horizon independently. Missing eligible starters stay
unfilled. Incomplete rosters show partial priced totals and are excluded
from full-lineup ranks. Contender and rebuild labels are rank heuristics.
Future pick ownership uses original roster IDs and transferred ownership.
Completed pick exercises are excluded. A locked linear rookie draft order
can determine an exact slot. Most future slots are unknown and use the round
estimate. In a roster-aware trade, explicitly selected early, middle or
late scenarios affect the package value. Roster draft capital retains the
round estimate. Estimates beyond the published calendar are unpriced.

Trade comparison adds raw values and divides by the linked player anchor.
Horizon lineup effects and depth changes stay separate from that sum.
Picks do not enter the optimizer. A generic pick and an overlapping estimate
from its round are rejected in free-form trades because their identities
could overlap. Published picks use a provisional NFL draft-capital proxy.
The app presents model values, not market prices or championship probabilities.

## Deployment and tests

The Dockerfile builds the frontend and serves it from a non-root FastAPI
container. No environment values are passed at image build time.

```sh
docker build -t dynasty-app .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 dynasty-app
```

Run behind a private network or authenticated HTTPS reverse proxy before
making the app available to other users. Apply proxy request-rate limits
and configure server-only credentials at runtime. This repository does
not provision a host or grant public access.

For the full test environment, install requirements.txt and requirements-app.txt
with requirements-phase3.txt as a constraint, then add pyarrow, xgboost,
lightgbm and catboost. Run python -m pytest -q. Run npm --prefix frontend run lint,
typecheck and build. Install Chromium with npx playwright install chromium
from frontend, then run npm run test:e2e. Set PLAYWRIGHT_LIVE=1 only for
authorized read-only browser tests against the production warehouse.
The Phase 4 application workflow also runs disposable PostgreSQL checks
and the authorized production smoke. Existing ETL flows are unchanged.
