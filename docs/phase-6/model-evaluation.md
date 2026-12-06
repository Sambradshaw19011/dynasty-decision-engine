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

## Matched chronological evaluation reproduced during Phase 6

The archived fold manifests match the three checksums in the live 2026 week 12 publication. All bundles trained through 2025 and their private Storage bytes matched the registered checksums. The table compares the selection policy (including its limited-history fallback) with the simple production baseline on identical held-out folds. MAE and RMSE pool the individual snapshot weights across folds. R² and Spearman are the registry's unweighted fold averages for the policy. Multiple cutoffs can represent the same player or team.

| Position | Horizon | Held-out origins | Snapshot rows | MAE policy / baseline | RMSE policy / baseline | Policy R² | Policy Spearman |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| D/ST | H0 | 2017-2025 | 4768 | 16.39 / 25.20 | 22.59 / 39.58 | 0.676 | 0.264 |
| D/ST | H1 | 2018-2024 | 3936 | 26.15 / 41.87 | 33.04 / 56.43 | -0.043 | 0.234 |
| D/ST | H2 | 2019-2023 | 2816 | 25.70 / 44.81 | 32.18 / 60.48 | -0.114 | 0.189 |
| D/ST | H3 | 2020-2022 | 1696 | 26.17 / 43.20 | 32.44 / 55.21 | -0.094 | 0.090 |
| K | H0 | 2017-2025 | 5674 | 17.50 / 25.11 | 25.19 / 39.35 | 0.648 | 0.485 |
| K | H1 | 2018-2024 | 4782 | 44.96 / 53.95 | 55.38 / 73.51 | 0.144 | 0.447 |
| K | H2 | 2019-2023 | 3476 | 51.74 / 58.91 | 60.69 / 78.74 | 0.123 | 0.347 |
| K | H3 | 2020-2022 | 2288 | 53.86 / 64.35 | 63.52 / 86.53 | 0.113 | 0.376 |
| QB | H0 | 2017-2025 | 14913 | 21.79 / 27.87 | 36.77 / 52.04 | 0.709 | 0.700 |
| QB | H1 | 2018-2024 | 12425 | 47.27 / 66.40 | 75.06 / 105.70 | 0.547 | 0.653 |
| QB | H2 | 2019-2023 | 9032 | 45.13 / 73.22 | 73.85 / 117.33 | 0.507 | 0.567 |
| QB | H3 | 2020-2022 | 5516 | 46.33 / 79.80 | 75.48 / 126.71 | 0.452 | 0.545 |
| RB | H0 | 2017-2025 | 26508 | 17.63 / 22.26 | 29.96 / 40.41 | 0.661 | 0.750 |
| RB | H1 | 2018-2024 | 21961 | 36.39 / 50.98 | 58.08 / 79.04 | 0.503 | 0.669 |
| RB | H2 | 2019-2023 | 15877 | 36.20 / 58.42 | 58.75 / 89.34 | 0.433 | 0.585 |
| RB | H3 | 2020-2022 | 9825 | 33.07 / 65.16 | 57.67 / 99.12 | 0.348 | 0.493 |
| TE | H0 | 2017-2025 | 23113 | 14.84 / 19.13 | 26.91 / 36.39 | 0.676 | 0.767 |
| TE | H1 | 2018-2024 | 19335 | 30.32 / 42.48 | 48.66 / 67.31 | 0.581 | 0.700 |
| TE | H2 | 2019-2023 | 13969 | 30.39 / 48.12 | 50.11 / 76.34 | 0.542 | 0.619 |
| TE | H3 | 2020-2022 | 8544 | 28.47 / 52.93 | 50.71 / 83.81 | 0.481 | 0.576 |
| WR | H0 | 2017-2025 | 41879 | 15.59 / 19.88 | 26.95 / 38.19 | 0.688 | 0.770 |
| WR | H1 | 2018-2024 | 34972 | 32.35 / 45.73 | 49.22 / 72.30 | 0.601 | 0.692 |
| WR | H2 | 2019-2023 | 25269 | 32.73 / 53.59 | 52.22 / 84.30 | 0.513 | 0.602 |
| WR | H3 | 2020-2022 | 15561 | 28.97 / 57.98 | 48.28 / 89.24 | 0.494 | 0.556 |

All 24 matched comparisons favored the policy on MAE and RMSE. Future-season D/ST policy R² was negative for all three horizons, and Spearman fell to 0.09 at H3. Phase 6 recomputed the summaries and reran model regression tests. It did not run a full-data retraining or independently replay interval calibration.

Download the 'phase3-weekly-research' and 'weekly-validation' ZIP files from the linked Actions runs. Run 'python -m scripts.compare_phase6_model_folds docs/phase-6/warehouse-evidence.json offense.zip special-teams.zip' to reproduce the table's pooled errors and row counts. [Offensive evaluation archive](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46940590175) · [Special-teams evaluation archive](https://github.com/Sambradshaw19011/dynasty-decision-engine/actions/runs/46949855831) · [Machine-readable result](matched-model-folds.json) · [Registry and warehouse evidence](warehouse-evidence.json)
## Approved Phase 6 policy changes

The strategy factors and formula-based pick curve are provisional product policies. Neither was calibrated against historical fantasy rookie outcomes or strategy decisions. The functional pass exercised reproducibility and cross-feature value consistency against the existing model publication. See the [functional corrections report](functional-corrections-report.md) for the normalized weights, thresholds and evidence boundaries.
