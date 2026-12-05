# Dynasty Decision Engine
## CSE 499 senior project final report

Dynasty fantasy football decisions affect both the current season and future rosters. Familiar scoring formats can assign different values to the same production, while injuries, incomplete histories, and future picks introduce uncertainty. This project builds a league-scoped tool for rankings, roster analysis and trades using published forecasts and documented scenario assumptions.

### Requirements and architecture

The SRS v1.2 defines a pipeline, scoring, modeling, valuation, web and reproducibility baseline. The [traceability matrix](requirements-verification.md) records the demonstrated requirements and open requirements. Python ETL normalizes NFLverse games, rosters and weekly stats with Sleeper league scoring and roster metadata. Supabase/PostgreSQL stores canonical identities, season/week facts and versioned publications. FastAPI serves readonly analyses to the React app. Phase 5 adds deterministic-seed season simulation, strategy labels, player risk and trade candidate packages.

### Forecasts and decisions

Chronological training compares recent production baselines with regularized and boosted estimators by horizon and position. Remaining-season estimates account for available games, and limited histories use historical cohort fallbacks. Separate kicker and defense models handle dedicated lineup slots. Valuation fills eligible lineup slots, discounts positive production above replacement and normalizes the highest asset to 100. Draft-pick estimates use either an NFL draft-capital proxy or a transparent slot heuristic. The trade workflow compares additive value and, with league rosters, optimizes before/after lineups. Suggested packages use paired simulation draws.

### Evidence and release limits

Phase 6 consolidates league selection across the application. League Overview hosts simulation and comparison, Roster keeps lineup and depth analysis, and Trade Analyzer combines ownership-aware packages with strategy and paired recommendations. The selected Sleeper league is checked against the active analytical publication before its settings can be used for league-specific analysis. See the [feature relocation map and current captures](ui-refinement.md).

Reproduced historical comparisons favored the documented selection policy in all 24 position and horizon pairs. Remaining-season QB MAE was 21.79 against 27.87 baseline, and D/ST MAE was 16.39 against 25.20. D/ST future-season R² was negative, which limits the value of long-range defense forecasts. In the live data audit, 378 comparable player scores matched Sleeper and 32 of 33 comparable defense scores matched within 0.01 points. The one difference was a Cincinnati special-teams recovery credit.

The regression suite passed 129 Python tests and eight subtests. Playwright passed six fixture tests and one separately enabled live case. The live application smoke returned 858 assets and 144 pick estimates. The 5,000-trial fixture benchmark median was 1.323 seconds. See the [completion report](completion-report.md) and [model card](model-evaluation.md) for evidence boundaries. Browser captures show the decision workflow at [desktop](screenshots/phase5-outlook-desktop.png) and [mobile](screenshots/phase5-outlook-mobile.png) widths.

A major engineering challenge was preserving the distinction between observed outcomes, missing data and modeled possibilities. A narrow model input scope protects the chronology of rolling folds. Commissioner-specific rules, incomplete availability histories and future-year outcomes still limit prediction validation. Hosted release, full reconciliation and SRS gaps are recorded in the submission checklist. A useful future extension is a versioned scoring configuration workflow with compatible model computation, historically calibrated pick outcomes, and multi-season roster scenarios.

Student review is needed for personal reflection and course-specific sign-off.

### References

- [Source repository](https://github.com/Sambradshaw19011/dynasty-decision-engine)
- [NFLverse](https://nflverse.nflverse.com/) and [Sleeper API](https://docs.sleeper.com/)
- [PostgreSQL](https://www.postgresql.org/docs/), [FastAPI](https://fastapi.tiangolo.com/), [React](https://react.dev/), and [scikit-learn](https://scikit-learn.org/stable/)
