"""Stable, joblib-serializable production baselines."""
import numpy as np
import pandas as pd


class BaselinePredictor:
    """Serializable benchmarks trained on the same data horizon as the other models."""

    def __init__(self, name):
        if name not in ("previous_production", "position_median"):
            raise ValueError("Unknown baseline")
        self.name = name

    def fit(self, X, y):
        self.global_median = float(pd.Series(y).median())
        positions = pd.DataFrame({
            "model_position": X["model_position"].to_numpy(),
            "target": np.asarray(y, dtype=float),
        })
        self.position_medians = positions.groupby("model_position")["target"].median().to_dict()
        return self

    def predict(self, X):
        if self.name == "previous_production":
            return X["fantasy_points"].fillna(0).astype(float).to_numpy()
        return (X["model_position"].map(self.position_medians)
                .fillna(self.global_median).astype(float).to_numpy())

