# Demo script

Use the [README startup commands](../../README.md). For live demo use only an authorized public league. For a fixture demo replace `src.application.api:app` in the Uvicorn command with `--app-dir tests application_fixture:app`.

1. Open `/rankings`, choose a position and select an asset. Point out the four forecast horizons and navigate to weekly risk and historical scoring.
2. Open `/picks`, switch to the heuristic valuation and choose the early estimate. Explain how an unknown slot produces a range.
3. Open `/league`, import a league and inspect a roster and its depth. Use the fixture league ID `100` with the synthetic application.
4. Open `/outlook`, choose up to 5,000 trials, keep seed 42, and click **Run simulation**. Review the record distribution, strategy reasons and available playoff odds.
5. Select a trade partner and click **Find trade suggestions**. Use the trade evaluator to show both sides and the roster comparison.
6. Open `/settings`, expand **Canonical scoring rules**, and show the published model lineage.

If an upstream source is unavailable, show the fixture captures from [desktop](screenshots/phase5-outlook-desktop.png) and [mobile](screenshots/phase5-outlook-mobile.png).
