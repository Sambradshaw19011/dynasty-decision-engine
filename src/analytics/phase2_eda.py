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

    # Draft capital versus future production is descriptive and sourced from
    # historical NFL draft metadata, not an estimate of rookie fantasy ADP.
    capital = training.copy()
    capital["draft_round"] = pd.to_numeric(capital.draft_round, errors="coerce")
    capital["next_season_fantasy_points"] = pd.to_numeric(
        capital.next_season_fantasy_points, errors="coerce"
    )
    capital = capital.loc[capital.draft_round.between(1, 7)]
    by_round = capital.groupby("draft_round").agg(
        player_seasons=("player_id", "size"),
        mean_next_season_points=("next_season_fantasy_points", "mean"),
    ).reset_index()
    by_round.to_csv(out / "draft_round_future_production.csv", index=False)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(by_round.draft_round, by_round.mean_next_season_points)
    ax.set(xlabel="NFL draft round (not fantasy rookie ADP)",
           ylabel="Mean next-season fantasy points",
           title="Historical draft capital and next-season production")
    fig.tight_layout()
    fig.savefig(out / "draft_round_outcomes.png", dpi=150)
    plt.close(fig)

    continuity = training.copy()
    for column in ("previous_season_ppg", "fantasy_ppg"):
        continuity[column] = pd.to_numeric(continuity[column], errors="coerce")
    continuity = continuity.dropna(subset=["previous_season_ppg", "fantasy_ppg"])
    if not continuity.empty:
        fig, ax = plt.subplots(figsize=(7, 6))
        ax.scatter(continuity.previous_season_ppg, continuity.fantasy_ppg,
                   s=7, alpha=0.2)
        ax.set(xlabel="Prior season observed fantasy PPG",
               ylabel="Current season observed fantasy PPG",
               title="Year-over-year PPG stability (returning players)")
        fig.tight_layout()
        fig.savefig(out / "year_over_year_ppg.png", dpi=150)
        plt.close(fig)

    longevity = clean.groupby("player_id").agg(
        first_observed_year=("season_id", "min"),
        last_observed_year=("season_id", "max"),
        observed_seasons=("season_id", "nunique"),
    ).reset_index()
    longevity["right_censored_at_2025"] = longevity.last_observed_year.eq(2025)
    longevity.to_csv(out / "observed_player_longevity.csv", index=False)
    fig, ax = plt.subplots(figsize=(9, 5))
    longevity.observed_seasons.value_counts().sort_index().plot.bar(ax=ax)
    ax.set(xlabel="Seasons with observed weekly stats (not verified career length)",
           ylabel="Players", title="Observed historical player longevity")
    fig.tight_layout()
    fig.savefig(out / "observed_longevity.png", dpi=150)
    plt.close(fig)

    # These descriptive opportunity plots use only pre-validation seasons.
    for feature, filename, label in [
        ("targets_per_observed_game", "targets_and_future_production.png", "Targets per observed game"),
        ("carries_per_observed_game", "carries_and_future_production.png", "Carries per observed game"),
    ]:
        if feature not in discovery:
            continue
        x = pd.to_numeric(discovery[feature], errors="coerce")
        y = pd.to_numeric(discovery.next_season_fantasy_points, errors="coerce")
        mask = x.notna() & y.notna()
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.scatter(x.loc[mask], y.loc[mask], s=7, alpha=0.18)
        ax.set(xlabel=label, ylabel="Next-season fantasy points",
               title="Historical opportunity and future production (training cohort)")
        fig.tight_layout()
        fig.savefig(out / filename, dpi=150)
        plt.close(fig)
