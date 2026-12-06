# Deployment and operations

Production status is **blocked**. The checked-out workflow builds the existing Dockerfile and tests it privately. A configured destination and authorization to release publicly are required. No production database writes or model publication are needed for this phase. Use the existing authorized infrastructure once the owner supplies the staging and production destinations.

Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and optionally `APP_SCORING_SETTINGS_ID` and `APP_ALLOWED_ORIGINS` as runtime secrets/settings. Limit allowed origins to explicit frontend origins when cross-origin development is necessary. Deploy the image behind HTTPS with request rate and concurrency limits. Reserve database credentials for operators and do not pass `DATABASE_URL` into the application container.

```sh
docker build -t dynasty-phase6 .
docker run --rm -p 127.0.0.1:8000:8000 dynasty-phase6
python -m scripts.smoke_phase6 http://127.0.0.1:8000
```

Run the Docker process and smoke command in separate terminals. For a live loopback smoke, give Docker an app-only `.env.app` file kept outside source control via `docker run --rm --env-file /secure/path/.env.app -p 127.0.0.1:8000:8000 dynasty-phase6`. Then run the smoke command with `--live`.

In the staging service deploy a separate image tag for the checked-out commit. Record its immutable image digest and the player and pick publication run IDs. Check `/api/health` for process availability, `/api/ready` for warehouse and pick status, and `/api/profile` for model and cutoff provenance. Run the smoke on the actual HTTPS URL and perform the browser demo before promotion. Track server 5xx, analytics 429s, readiness failures, request times and publication cutoff. On release rollback redeploy the previous known-good image digest and repeat readiness and browser checks. For a failed refresh retain the previous pointer and follow the operation-specific recovery in [weekly refresh](../weekly-dst-refresh.md).

No new migration ships here. In disposable PostgreSQL use the repository [application workflow](../../.github/workflows/phase4-application.yml) to run the Phase 4 draft fixture, migrations 009–010 and the role/publication contract. Restore old application images before considering rollback of compatible schema. Escalate publication pointer restoration to an authorized database operator.
