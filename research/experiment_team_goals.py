"""Compare separate team-goal regressions with the constant median baseline."""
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


def main():
    df = pd.read_csv(ROOT / "data/features_extended.csv", dtype={"date": str, "game_id": str})
    games = pd.read_csv(ROOT / "data/matches.csv", dtype={"game_id": str})
    df = df.merge(games[["game_id", "home_reg_goals", "away_reg_goals"]], on="game_id", validate="one_to_one")
    report = {"folds": [], "note": "Exploratory: validation periods were used for earlier model selection."}
    for window in (5, 10, 20):
        config = {"window": window, "feature_set": "all"}
        cols = feature_columns(df, config)
        for start, end in FOLDS:
            train = df[df.date < start]
            val = df[(df.date >= start) & (df.date < end)]
            models = [make_pipeline(StandardScaler(), PoissonRegressor(alpha=1.0, max_iter=1000))
                      for _ in range(2)]
            for model, target in zip(models, ("home_reg_goals", "away_reg_goals")):
                model.fit(train[cols], train[target])
            total = sum(model.predict(val[cols]) for model in models)
            median = DummyRegressor(strategy="median").fit(train[cols], train.total_reg_goals)
            report["folds"].append({"window": window, "start": start, "count": len(val),
                                    "team_poisson_mae": float(mean_absolute_error(val.total_reg_goals, total)),
                                    "median_mae": float(mean_absolute_error(val.total_reg_goals, median.predict(val[cols])))})
    report["summary"] = {}
    for window in (5, 10, 20):
        folds = [x for x in report["folds"] if x["window"] == window]
        weights = [x["count"] for x in folds]
        report["summary"][str(window)] = {metric: float(np.average([x[metric] for x in folds], weights=weights))
                                           for metric in ("team_poisson_mae", "median_mae")}
    (ROOT / "data/team_goals_comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
