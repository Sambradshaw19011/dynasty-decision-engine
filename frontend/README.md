# Dynasty Decision Engine frontend

React and TypeScript interface for the same-origin FastAPI app. See
[Phase 4 application setup](../docs/phase4-application.md) for live
credentials, the build procedure and browser tests.

The normal app runs on port 8174. Playwright starts its fixture or live test
server separately on port 18774 by default. Override the test port with
`PLAYWRIGHT_PORT` if needed. Start `src.application.api:app` for the real app
and use `PLAYWRIGHT_LIVE=1` for live browser checks.
