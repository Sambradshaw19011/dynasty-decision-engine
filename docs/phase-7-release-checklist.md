# Phase 7 release checklist

## Build and validate

- Install Python 3.11 and the dependencies in the README. Use Node 22 to match the container build.
- Confirm the intended warehouse, scoring ID, active player/pick pointer and profile compatibility. Keep the service role and URL in backend-only deployment configuration.
- Run the Python, frontend, SQL and fixture browser checks in the [acceptance report](phase-7-acceptance-report.md).
- Check the launch league read-only and compare identity counts, open one under-covered roster, verify profile/model error evidence, compare a proposed trade and run the seeded simulation.
- Confirm the [source terms](data_sources.md) for the intended audience and hosting context. Keep raw archives private unless redistribution is authorized.
- For an existing warehouse, retain the deployed schema and active publications. For an empty staging warehouse with managed Supabase roles, run `psql -v ON_ERROR_STOP=1 -f tests/sql/phase7_bootstrap.sql` on the staging connection. This applies the recovered `database/schema.sql` between 002 and 003. Run `tests/sql/phase7_scoring.sql` on a disposable database only, then load authorized sources and publish for staging. Provision the coordinated D/ST operation journal and writer fence before enabling D/ST writes.

## Prepare a release image

```sh
docker build -t dynasty-app-phase7 .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 dynasty-app-phase7
```

Visit `http://127.0.0.1:8000/api/health` and `/api/ready` and run the walkthrough below. The local image is evidence for packaging. No remote deployment or production write was performed in Phase 7.

The current compatible run includes a run-scoped cut-player backfill. To regenerate the evidence, use `python -m src.ml.cut_return --output <private-path>` and optionally supply it using `APP_CUT_SCENARIO_FILE`. Mount an override read-only if using a container. The application checks the run ID, scoring ID, season and cutoff. Subsequent coordinated publications carry this evidence directly. A stored file from a different run is ignored.

## Deploy to the authorized target

1. Use the existing project hosting target, or select an approved HTTPS host for the Docker image if none has been provisioned. Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` as server secrets, and `APP_SCORING_SETTINGS_ID` for the intended default. Use `APP_ALLOWED_ORIGINS` only for specific frontend origins when the frontend is hosted separately.
2. Build the Dockerfile on the host or load the reviewed image and expose its container port 8000 through HTTPS. Set liveness to `/api/health` and publication readiness to `/api/ready`. Keep data extract and publication jobs separate from the web container.
3. Verify the deployed URL and capture actual browser evidence. Run `PLAYWRIGHT_LIVE=1` against the configured publication, then run the same acceptance walkthrough at the hosted URL. Record the public/private audience, release revision, URL, image digest and timestamp.
4. During routine refresh, monitor the NFLverse identity step, scoring verification, run pointer and pick ancestry. If a release fails, redeploy the previous approved image while preserving the active warehouse pointer. Use the repository’s [coordinated recovery instructions](weekly-dst-refresh.md) for database changes.

## Course acceptance

- Demonstrate configuring a supported profile, player history/usage/model evidence, roster depth and incomplete coverage, draft methodology, and a hypothetical two-sided trade. Include a seeded simulation and the scoring/source verification documented in the [traceability matrix](phase-7-srs-traceability.md).
- Have an independent dynasty manager complete the walkthrough without developer calculations. Record date, environment, observed issues and acceptance decision.
- Request instructor sign-off on the [proposed SRS amendment](phase-7-srs-amendment.md). Capture the decision in the release record.
