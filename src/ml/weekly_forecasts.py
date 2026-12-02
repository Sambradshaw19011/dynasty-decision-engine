"""Train direct weekly forecasts using chronologically available outcomes."""
import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

KEY = ["player_id", "scoring_settings_id"]
RANKS = {"QB": 12, "RB": 24, "WR": 36, "TE": 12}
ASSET_RANKS = {"K": 12, "D/ST": 12}
TARGETS = ("remaining_points", "future_1", "future_2", "future_3")
GAME_TARGETS = ("remaining_games_observed", "games_1", "games_2", "games_3")
CANDIDATES = ("baseline", "ridge", "boosting", "two_stage")
DEPENDENCIES = ("joblib", "numpy", "pandas", "scikit-learn", "scipy")


def prepare(data, last_complete):
    if data.duplicated(KEY + ["season_id", "cutoff_week"]).any():
        raise ValueError("Duplicate snapshots")
    annual = (data[data.season_id.le(last_complete)].sort_values("cutoff_week")
              .drop_duplicates(KEY + ["season_id"], keep="last"))
    data = data.copy()
    for lag, target, games in zip((1, 2, 3), TARGETS[1:], GAME_TARGETS[1:]):
        name = "prior_points" if lag == 1 else f"prior_{lag}_points"
        prior = annual[KEY + ["season_id", "points_to_date"]].rename(columns={"points_to_date": name})
        prior.season_id += lag
        data = data.merge(prior, on=KEY + ["season_id"], how="left", validate="many_to_one")
        realized = annual[KEY + ["season_id", "points_to_date", "observed_games"]].rename(
            columns={"points_to_date": target, "observed_games": games})
        realized.season_id -= lag
        data = data.merge(realized, on=KEY + ["season_id"], how="left", validate="many_to_one")
        # For completed seasons with validated scoring, absence of a stat line means
        # no realized production. Keep absent prior feature measurements missing.
        mask = data.season_id.add(lag).isin(annual.season_id)
        data.loc[mask, [target, games]] = data.loc[mask, [target, games]].fillna(0)
    for feature in ("season_fg_accuracy", "season_pat_accuracy", "sacks_per_game",
                    "adjusted_points_allowed_per_game", "defensive_tds_per_game"):
        if feature in annual:
            prior = annual[KEY + ["season_id", feature]].rename(columns={feature: f"prior_{feature}"})
            prior.season_id += 1
            data = data.merge(prior, on=KEY + ["season_id"], how="left", validate="many_to_one")
    data["prior_points_change"] = data.prior_points - data.prior_2_points
    return data


def model(cols, kind="ridge"):
    numeric = [col for col in cols if col != "position"]
    preprocess = ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                              StandardScaler()), numeric),
        ("pos", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["position"]),
    ])
    estimator = Ridge(alpha=50) if kind == "ridge" else HistGradientBoostingRegressor(
        max_iter=75, max_leaf_nodes=15, random_state=42)
    return make_pipeline(preprocess, estimator)


def player_group(frame):
    prior = frame[["prior_points", "prior_2_points", "prior_3_points"]].notna().any(axis=1)
    return np.select([frame.observed_games.notna(), prior], ["current_stats", "returning"], default="limited_history")


def fit_model(train, cols, horizon, kind):
    target = TARGETS[horizon]
    if kind in ("baseline", "recent", "prior", "weighted"):
        return None
    if kind == "two_stage":
        games = GAME_TARGETS[horizon]
        active = train[train[games].gt(0)]
        return (model(cols).fit(train[cols], train[games]),
                model(cols).fit(active[cols], active[target] / active[games]))
    return model(cols, kind).fit(train[cols], train[target])


def predict_model(frame, cols, horizon, kind, fitted):
    season_games = np.where(frame.season_id.add(horizon).ge(2021), 17, 16)
    opportunities = frame.get("remaining_team_games", frame.remaining_weeks).fillna(frame.remaining_weeks)
    if horizon:
        opportunities = season_games
    if kind == "baseline":
        games_last_year = np.where(frame.season_id.ge(2022), 17, 16)
        rate = frame.ppg.fillna(frame.prior_points / games_last_year).fillna(0)
        values = rate * opportunities
    elif kind in ("recent", "prior", "weighted"):
        lags = frame[["prior_points", "prior_2_points", "prior_3_points"]].copy()
        for lag, column in enumerate(lags, 1):
            lags[column] = lags[column] / np.where(frame.season_id.sub(lag).ge(2021), 17, 16)
        weights = np.array([.55, .30, .15])
        weighted = lags.mul(weights).sum(axis=1, min_count=1) / lags.notna().mul(weights).sum(axis=1)
        rate = {"recent": frame.last3_ppg.fillna(frame.ppg),
                "prior": lags.prior_points, "weighted": weighted}[kind]
        values = rate.fillna(frame.ppg).fillna(weighted).fillna(0) * opportunities
    elif kind == "two_stage":
        games, rate = fitted
        values = np.clip(games.predict(frame[cols]), 0, opportunities) * np.maximum(rate.predict(frame[cols]), 0)
    else:
        values = fitted.predict(frame[cols])
    return np.where(np.asarray(opportunities) == 0, 0, np.maximum(values, 0))


def ranking_metrics(frame, prediction, target, ranks=RANKS):
    correlations, overlaps = [], []
    for (_, pos), group in frame.groupby(["cutoff_week", "position"]):
        if len(group) < 2:
            continue
        a, b = group[prediction], group[target]
        if a.nunique() > 1 and b.nunique() > 1:
            correlations.append(a.rank().corr(b.rank()))
        k = ranks[pos]
        if len(group) >= k and b.nunique() > 1:
            ordered = group.sort_values("player_id")
            predicted = set(ordered.nlargest(k, prediction).player_id)
            actual = set(ordered.nlargest(k, target).player_id)
            overlaps.append(len(predicted & actual) / k)
    return dict(spearman=float(np.mean(correlations)) if correlations else None,
                top_k_overlap=float(np.mean(overlaps)) if overlaps else None,
                ranking_groups=len(correlations), top_k_groups=len(overlaps))


def evaluate(frame, prediction, target, ranks=RANKS):
    error = frame[prediction] - frame[target]
    starters = pd.concat([
        group.sort_values("player_id").nlargest(ranks[pos], target)
        for (_, pos), group in frame.groupby(["cutoff_week", "position"])
    ])
    return dict(n=len(frame), mae=error.abs().mean(), rmse=np.sqrt(error.pow(2).mean()),
                bias=error.mean(), r2=r2_score(frame[target], frame[prediction]) if len(frame) > 1 else None,
                starter_mae=(starters[prediction] - starters[target]).abs().mean(),
                **ranking_metrics(frame, prediction, target, ranks))


def apply_models(frame, bundle):
    frame = frame.copy()
    frame["player_group"] = player_group(frame)
    if frame.duplicated(KEY).any() or not frame.position.isin(bundle["positions"]).all():
        raise ValueError("Invalid inference player population")
    if set(frame.scoring_settings_id) != {bundle["scoring_settings_id"]}:
        raise ValueError("Scoring configuration differs from training")
    for horizon, target in enumerate(TARGETS):
        for pos, group in frame.groupby("position"):
            entry = bundle["models"][target, pos]
            values = predict_model(group, bundle["features"], horizon, entry["kind"], entry["model"])
            limited = group.player_group.eq("limited_history").to_numpy()
            fallback = group.cutoff_week.map(entry["limited_history"]).fillna(entry["limited_history_default"])
            values[limited] = fallback.to_numpy()[limited]
            if horizon == 0:
                opportunities = group.get("remaining_team_games", group.remaining_weeks).fillna(group.remaining_weeks)
                values[opportunities.eq(0)] = 0
            frame.loc[group.index, f"projected_{target}"] = values
    if not np.isfinite(frame[[f"projected_{target}" for target in TARGETS]]).all().all():
        raise ValueError("Nonfinite forecasts")
    frame["projected_season_total"] = frame.points_to_date + frame.projected_remaining_points
    return frame


def entry_for(train, target, pos, kind, fit):
    limited = train[train.position.eq(pos) & train.player_group.eq("limited_history")]
    if limited.empty:
        if pos != "D/ST":
            raise ValueError(f"No historical limited-history cohort for {pos}/{target}")
        limited = train[train.position.eq(pos)]
    return dict(kind=kind, model=fit,
                limited_history=limited.groupby("cutoff_week")[target].mean().clip(lower=0).to_dict(),
                limited_history_default=max(0.0, limited[target].mean()))


def train_models(data, last_complete, ranks=RANKS, candidates=CANDIDATES):
    data = prepare(data, last_complete)
    settings = data.scoring_settings_id.unique()
    if len(settings) != 1:
        raise ValueError("Train one bundle per scoring configuration")
    cols = [col for col in data if col not in {*KEY, "season_id", *TARGETS, *GAME_TARGETS}]
    data["player_group"] = player_group(data)
    evaluation, models = [], {}
    for horizon, target in enumerate(TARGETS):
        eligible = data[data.season_id.add(horizon).le(last_complete)].dropna(subset=[target])
        if horizon == 0:
            eligible = eligible[eligible.remaining_weeks.gt(0)]
        history = []
        for year in range(2016, last_complete - horizon + 1):
            train = eligible[eligible.season_id.add(horizon).lt(year)]
            test = eligible[eligible.season_id.eq(year)].copy()
            if train.empty or test.empty:
                raise ValueError(f"Missing chronological fold {year}/{target}")
            for kind in candidates:
                fitted = fit_model(train, cols, horizon, kind)
                test[kind] = predict_model(test, cols, horizon, kind, fitted)
            # Only rank candidates whose outcome seasons ended before this fold.
            past = pd.DataFrame([row for row in history if row["season"] + horizon < year])
            for pos, group in test.groupby("position"):
                for kind in candidates:
                    stats = evaluate(group, kind, target, ranks)
                    record = dict(target=target, season=year, position=pos, model=kind, group="all", **stats)
                    evaluation.append(record)
                    history.append(record)
                if past.empty:
                    continue
                selected = past[past.position.eq(pos)].groupby("model").mae.mean().idxmin()
                entry = entry_for(train, target, pos, selected, None)
                group = group.copy()
                limited = group.player_group.eq("limited_history")
                group["policy"] = group[selected]
                group.loc[limited, "policy"] = group.loc[limited, "cutoff_week"].map(
                    entry["limited_history"]).fillna(entry["limited_history_default"])
                subgroups = list(group.groupby("player_group"))
                if pos == "D/ST":
                    median = group.groupby("cutoff_week").prior_points.transform("median")
                    subgroups.extend([
                        ("above_median_prior_defense", group[group.prior_points.ge(median)]),
                        ("below_median_prior_defense", group[group.prior_points.lt(median)]),
                    ])
                for label, subset in [("all", group), *subgroups]:
                    if subset.empty:
                        continue
                    evaluation.append(dict(target=target, season=year, position=pos,
                                           model="policy", group=label, selected=selected,
                                           **evaluate(subset, "policy", target, ranks)))
        scores = pd.DataFrame(history)
        for pos in ranks:
            selected = scores[scores.position.eq(pos)].groupby("model").mae.mean().idxmin()
            key = (target, selected)
            if key not in models:
                models[key] = fit_model(eligible, cols, horizon, selected)
            models[target, pos] = entry_for(eligible, target, pos, selected, models[key])
        print(f"Validated horizon {horizon}", flush=True)
    return dict(features=cols, models={key: models[key] for key in models if key[1] in ranks},
                positions=tuple(ranks), scoring_settings_id=str(settings[0]),
                last_complete=last_complete), pd.DataFrame(evaluation)


def run(data, last_complete, output, *, ranks=RANKS, candidates=CANDIDATES):
    with threadpool_limits(limits=2):
        bundle, metrics = train_models(data, last_complete, ranks, candidates)
    live = prepare(data, last_complete)
    live = live[live.season_id.eq(last_complete + 1)]
    live = live[live.cutoff_week.eq(live.cutoff_week.max())]
    if live.empty:
        raise ValueError("Missing current-season snapshots")
    projections = apply_models(live, bundle)
    output.mkdir(parents=True, exist_ok=True)
    artifact = output / "weekly_models.joblib"
    joblib.dump(bundle, artifact, compress=3)
    predictions = [f"projected_{target}" for target in TARGETS]
    np.testing.assert_array_equal(
        projections[predictions], apply_models(live, joblib.load(artifact))[predictions])
    metrics.to_csv(output / "weekly_backtests.csv", index=False)
    projections.to_csv(output / "current_projections.csv", index=False)
    policy = metrics[metrics.model.eq("policy") & metrics.group.eq("all")]
    if set(zip(policy.target, policy.position)) != set(bundle["models"]):
        raise ValueError("Incomplete independent policy evaluation")
    checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()
    manifest = dict(
        model_version=checksum, sha256=checksum, training_through=last_complete,
        scoring_settings_id=bundle["scoring_settings_id"], features=bundle["features"],
        positions=list(bundle["positions"]),
        asset_type="team_defense" if "D/ST" in ranks else "player",
        dependencies={package: version(package) for package in DEPENDENCIES},
        selection={f"{target}/{pos}": entry["kind"] for (target, pos), entry in bundle["models"].items()},
        holdout_metrics=policy.groupby(["target", "position"])[["mae", "rmse", "bias", "r2",
                       "spearman", "top_k_overlap", "starter_mae"]].mean().reset_index().to_json(orient="records"),
    )
    summary = metrics[metrics.group.eq("all")].groupby(["target", "position", "model"])[["mae", "n"]].mean()
    manifest["candidate_metrics"] = json.loads(summary.reset_index().to_json(orient="records"))
    manifest["holdout_metrics"] = json.loads(manifest["holdout_metrics"])
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return projections, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--last-complete", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(pd.read_parquet(args.snapshots), args.last_complete, args.output)
