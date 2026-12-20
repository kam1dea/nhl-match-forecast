"""Exploratory pre-match estimates of team goals, shots and penalty minutes."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nhl.experiment import FOLDS, feature_columns

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"window": 20, "feature_set": "all"}
TARGETS = {
    "goals": ("home_reg_goals", "away_reg_goals"),
    "shots": ("home_shots", "away_shots"),
    "penalties": ("home_penalty_minutes", "away_penalty_minutes"),
}


def training_data(features, games):
    features = features.copy()
    features["game_id"] = features["game_id"].astype(str)
    if isinstance(games, list):
        games = pd.DataFrame(games)
    games = games.copy()
    games["game_id"] = games["game_id"].astype(str)
    columns = ["game_id"] + [target for pair in TARGETS.values() for target in pair]
    data = features.merge(games[columns], on="game_id", validate="one_to_one", how="left")
    if data[columns[1:]].isna().any().any():
        raise ValueError("Для части признаков не найдены показатели матча.")
    for column in columns[1:]:
        data[column] = pd.to_numeric(data[column], errors="raise")
    return data


def model():
    return make_pipeline(StandardScaler(), PoissonRegressor(alpha=1.0, max_iter=1000))


def predict_metrics(features, games, next_game):
    data = training_data(features, games)
    cols = feature_columns(data, CONFIG)
    x = pd.DataFrame([next_game])[cols]
    values = {}
    for name, targets in TARGETS.items():
        estimates = []
        for target in targets:
            estimator = model().fit(data[cols], data[target])
            estimates.append(max(0.0, float(estimator.predict(x)[0])))
        values[name] = {"home": estimates[0], "away": estimates[1],
                        "total": sum(estimates)}
    return values


def evaluate():
    features = pd.read_csv(ROOT / "data/features_extended.csv", dtype={"date": str})
    games = pd.read_csv(ROOT / "data/matches.csv")
    df = training_data(features, games)
    cols = feature_columns(df, CONFIG)
    scores = []
    for start, end in FOLDS:
        train = df[df.date < start]
        validation = df[(df.date >= start) & (df.date < end)]
        fold = {"start": start, "count": len(validation), "metrics": {}}
        for name, targets in TARGETS.items():
            predicted, baseline = [], []
            for target in targets:
                predicted.append(model().fit(train[cols], train[target]).predict(validation[cols]))
                baseline.append(DummyRegressor(strategy="median").fit(train[cols], train[target]).predict(validation[cols]))
            actual_total = validation[targets[0]] + validation[targets[1]]
            direct_median = DummyRegressor(strategy="median").fit(train[cols], train[targets[0]] + train[targets[1]])
            fold["metrics"][name] = {
                "home_mae": float(mean_absolute_error(validation[targets[0]], predicted[0])),
                "away_mae": float(mean_absolute_error(validation[targets[1]], predicted[1])),
                "total_mae": float(mean_absolute_error(actual_total, predicted[0] + predicted[1])),
                "home_baseline_mae": float(mean_absolute_error(validation[targets[0]], baseline[0])),
                "away_baseline_mae": float(mean_absolute_error(validation[targets[1]], baseline[1])),
                "total_baseline_mae": float(mean_absolute_error(actual_total, direct_median.predict(validation[cols]))),
            }
        scores.append(fold)
    summary = {}
    for name in TARGETS:
        summary[name] = {key: float(np.average([x["metrics"][name][key] for x in scores],
                                               weights=[x["count"] for x in scores]))
                         for key in scores[0]["metrics"][name]}
    report = {"config": CONFIG, "method": "Poisson regression, separate team targets; regular time only.",
              "caution": "Exploratory chronological validation; periods have been used in prior model selection.",
              "folds": scores, "summary": summary}
    (ROOT / "data/extended_metrics_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    evaluate()
