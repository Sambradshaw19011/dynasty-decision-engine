# Model card and evaluation

The app serves four horizons. H0 covers remaining current-season points. H1–H3 cover full future regular seasons. The population includes QB, RB, WR, TE, K and team defense. The feature builders use scoring-scoped season-to-date and prior production, opportunity and usage, age and experience, availability, team context and schedule data. Kicker features add field-goal and extra-point usage and recorded distance/accuracy. Defense features use canonical franchise identity, recorded defense scores and opponent context.

The weekly training implementation fits only targets whose outcome seasons ended before each forecast origin. Candidate evaluation starts in 2016 and ends in 2025 minus the horizon. Policy evaluation begins once an earlier matured candidate result can inform selection, from 2017 plus the horizon. The model registry records algorithms, feature lists, dependency versions, training cutoff and artifact checksums. Histogram boosting uses seed 42. The main baseline extrapolates season-to-date fantasy points per game over remaining opportunities. Limited-history players fall back to the cohort mean by cutoff, with a cohort-wide fallback for absent cutoff groups. Injuries and missing data affect features and availability scenarios. Performance depends on the scoring format and cohort.

Observe the actual registry for the release with:

```sh
python -m scripts.validate_phase6 evidence.json --verify-artifacts
```

Reproduce fold-level evaluation with the pinned Phase 3 environment and the documented warehouse workflow. Build candidate artifacts into a fresh local path. The source code reports samples, MAE, RMSE, R², Spearman, top-K overlap and starter MAE. A static registry average can have a different fold mix for baseline candidate and policy. Use an inner join by position, target and fold for matched comparisons. [Warehouse training guide](../phase3-warehouse.md) · [Workflow](../../.github/workflows/phase3-weekly.yml)

Risk intervals use calibrated residuals from prior games and a chronological holdout. Their reported coverage applies to the observed-game rolling baseline. Season-outlook Wilson intervals describe finite simulation sampling error, and the current publication's future outcomes have yet to mature.

Player values aggregate positive points over eligible lineup replacement with annual discounting and scale the top asset to 100. Pick proxies and heuristic ranges use the same player anchor. A pick range varies the assumed slot. It carries no historical rookie outcome calibration.

## Registered results retrieved during Phase 6

These are recorded chronological-policy results from the production registry for the 2026 week 12 publication. All three bundles trained through 2025. Phase 6 retrieved the registry, checked the three private bundles against their registered SHA-256 digests and reran model regression tests. Full-data retraining, fold-matched baseline metrics, offensive sample sizes and independent calibration replay remain open. For supplemental positions the baseline values below summarize candidate folds and their mean snapshot counts. Snapshot rows can represent repeated cutoffs for the same player or team.

| Position | Horizon | Policy MAE | Policy RMSE | Policy R² | Policy Spearman | Baseline MAE / mean rows |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| K | H1 | 45.09 | 55.31 | 0.144 | 0.447 | 56.43 / 660.7 |
| K | H2 | 52.10 | 60.95 | 0.123 | 0.347 | 62.06 / 655.0 |
| K | H3 | 54.06 | 63.59 | 0.113 | 0.376 | 69.83 / 661.0 |
| K | H0 | 17.45 | 25.04 | 0.648 | 0.485 | 24.60 / 620.0 |
| QB | H1 | 47.38 | 75.03 | 0.547 | 0.653 | Unavailable |
| RB | H1 | 36.43 | 58.06 | 0.503 | 0.669 | Unavailable |
| TE | H1 | 30.44 | 48.67 | 0.581 | 0.700 | Unavailable |
| WR | H1 | 32.52 | 49.27 | 0.601 | 0.692 | Unavailable |
| QB | H2 | 45.11 | 73.77 | 0.507 | 0.567 | Unavailable |
| RB | H2 | 36.27 | 58.65 | 0.433 | 0.585 | Unavailable |
| TE | H2 | 30.46 | 50.02 | 0.542 | 0.619 | Unavailable |
| WR | H2 | 32.89 | 52.30 | 0.513 | 0.602 | Unavailable |
| QB | H3 | 46.32 | 75.45 | 0.452 | 0.545 | Unavailable |
| RB | H3 | 33.05 | 57.40 | 0.348 | 0.493 | Unavailable |
| TE | H3 | 28.48 | 50.63 | 0.481 | 0.576 | Unavailable |
| WR | H3 | 29.01 | 48.28 | 0.494 | 0.556 | Unavailable |
| QB | H0 | 21.79 | 36.65 | 0.709 | 0.700 | Unavailable |
| RB | H0 | 17.62 | 29.88 | 0.661 | 0.750 | Unavailable |
| TE | H0 | 14.84 | 26.85 | 0.676 | 0.767 | Unavailable |
| WR | H0 | 15.63 | 26.92 | 0.688 | 0.770 | Unavailable |
| D/ST | H1 | 26.20 | 32.78 | -0.043 | 0.234 | 42.60 / 558.2 |
| D/ST | H2 | 25.65 | 31.91 | -0.114 | 0.189 | 44.57 / 556.0 |
| D/ST | H3 | 26.12 | 32.38 | -0.094 | 0.090 | 44.87 / 553.1 |
| D/ST | H0 | 16.40 | 22.29 | 0.676 | 0.264 | 24.99 / 528.0 |

Future-season D/ST policy R² was negative for all three horizons and rank correlation fell to 0.09 at H3. The raw registry manifest holds exact feature lists, checksum identifiers, dependency versions and candidate metadata. [Warehouse and model evidence](warehouse-evidence.json)
