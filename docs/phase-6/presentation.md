# Dynasty Decision Engine presentation

| Slide | On-screen content | Speaker notes |
| --- | --- | --- |
| 1. Problem | Compete now or invest in future seasons? | Explain why team needs change across a dynasty league's lifecycle. |
| 2. Solution | Rankings, league context, picks and trades | Start with a trade decision and show why scoring context matters. |
| 3. Architecture | NFLverse and Sleeper → Python ETL → Supabase → FastAPI → React | Explain that source identities are mapped before a roster is valued. |
| 4. Data engineering | Games, stats, scoring profiles, injuries | Walk through a player-game join and how missing evidence propagates. |
| 5. Forecast method | Remaining season and three future seasons | Explain chronological folds and the games-adjusted production baseline. |
| 6. Evaluation | Lower MAE and RMSE in 24 matched comparisons | Compare remaining-season QB MAE (21.79 vs 27.87) and D/ST MAE (16.39 vs 25.20). Explain how held-out folds are matched and why future-season D/ST R² still matters. |
| 7. Valuation | Replacement, discount, pick scenarios | Identify the top value anchor and the role of league lineup slots. |
| 8. Demo | League Overview → Roster → Trade Analyzer | Import once, run a simulation, follow the selected roster, and build a trade. Use fixture screenshots if the live source is unavailable. |
| 9. Verification | 129 tests, eight subtests, 1.323-second fixture median | Explain fixture versus live data, and engine time versus upstream latency. |
| 10. Limits | Scoring configuration, historical pick calibration, production hosting | Explain which requirements are still open and show the evidence matrix. |
| 11. Conclusion | A league-scoped decision aid with explicit evidence and assumptions | Summarize the result and point reviewers to the repository and model card. |

[Demo script](demo-script.md) · [Project report](final-project-report.md)
