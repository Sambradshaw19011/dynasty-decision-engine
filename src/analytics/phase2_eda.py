"""Exploratory analysis for dynasty feature cohorts (descriptive, not causal)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def build_eda(features: pd.DataFrame, training: pd.DataFrame, out: Path) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    clean = features.copy()
    clean["eda_position"] = clean["historical_position"].fillna(clean["position"])
    for column in ("fantasy_points", "fantasy_ppg", "age_sept1", "targets", "carries",
                   "red_zone_targets", "red_zone_carries", "offense_snaps",
                   "offense_play_participations"):
        if column in clean:
            clean[column] = pd.to_numeric(clean[column], errors="coerce")

    groups = clean.groupby(["season_id", "eda_position"], dropna=False).agg(
        player_seasons=("player_id", "size"),
        mean_fantasy_points=("fantasy_points", "mean"),
        mean_fantasy_ppg=("fantasy_ppg", "mean"),
        mean_targets=("targets", "mean"),
        mean_carries=("carries", "mean"),
    ).reset_index()
    groups.to_csv(out / "eda_by_season_position.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 5))
    for pos in ("QB", "RB", "WR", "TE"):
        cohort = groups.loc[groups.eda_position.eq(pos)].sort_values("season_id")
        if not cohort.empty:
            ax.plot(cohort.season_id, cohort.mean_fantasy_ppg, marker=".", label=pos)
    ax.set(xlabel="Feature season", ylabel="Mean fantasy PPG (observed source games)",
           title="Historical production by position")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "historical_points_by_position.png", dpi=150)
    plt.close(fig)

    ages = clean.loc[clean.age_sept1.between(19, 40)].groupby(
        ["eda_position", "age_sept1"]
    ).agg(n=("player_id", "size"), ppg=("fantasy_ppg", "mean")).reset_index()
    ages.to_csv(out / "age_curve_cohorts.csv", index=False)
    fig, ax = plt.subplots(figsize=(10, 5))
    for pos in ("QB", "RB", "WR", "TE"):
        cohort = ages.loc[ages.eda_position.eq(pos) & ages.n.ge(10)].sort_values("age_sept1")
        if not cohort.empty:
            ax.plot(cohort.age_sept1, cohort.ppg, marker=".", label=pos)
    ax.set(xlabel="Age on September 1", ylabel="Mean fantasy PPG",
           title="Observed age-production curves (survivorship bias possible)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "age_production_curves.png", dpi=150)
    plt.close(fig)

    missing_cols = [c for c in (
        "age_sept1", "avg_weekly_target_share", "offense_snaps",
        "offense_play_participations", "red_zone_targets", "red_zone_carries",
        "historical_position",
    ) if c in clean.columns]
    missing = clean.groupby("season_id")[missing_cols].agg(
        lambda column: round(column.isna().mean() * 100, 2)
    )
    missing.to_csv(out / "feature_missingness_by_season_pct.csv")
    fig, ax = plt.subplots(figsize=(10, 6))
    im = ax.imshow(missing.T.to_numpy(dtype=float), aspect="auto", vmin=0, vmax=100)
    ax.set_yticks(range(len(missing_cols)), missing_cols)
    ax.set_xticks(range(len(missing.index)), missing.index, rotation=90)
    ax.set(title="Missing feature coverage by historical season", xlabel="Season")
    fig.colorbar(im, ax=ax, label="Missing (%)")
    fig.tight_layout()
    fig.savefig(out / "feature_missingness.png", dpi=150)
    plt.close(fig)

    # Only discovery-period years, not validation or held-out test cohorts.
    discovery = training.loc[training.season_id.le(2020)].copy()
    excluded = {
        "season_id", "target_season", "next_season_fantasy_points",
        "next_season_observed", "previous_season_points", "previous_season_ppg",
    }
    numeric = discovery.select_dtypes(include="number").drop(
        columns=[c for c in excluded if c in discovery], errors="ignore"
    )
    if "next_season_fantasy_points" in discovery:
        label = pd.to_numeric(discovery.next_season_fantasy_points, errors="coerce")
        corrs = numeric.corrwith(label).dropna().sort_values(ascending=False)
        corrs.rename("pearson_correlation_to_next_season_points").to_csv(
            out / "train_period_feature_correlations.csv"
        )
    training.groupby("season_id").agg(
        player_seasons=("player_id", "size"),
        returning_next_year=("next_season_observed", "sum"),
        mean_target_points=("next_season_fantasy_points", "mean"),
    ).to_csv(out / "year_to_year_retention.csv")
