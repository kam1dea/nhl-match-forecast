"""Fit simple models and evaluate them on later matches."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, log_loss, mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["away", "draw", "home"]


def main():
    df = pd.read_csv(ROOT / "data/features.csv", dtype={"date": str})
    columns = [c for c in df.columns if c.startswith(("home_", "away_"))
               and (c.endswith("_avg5") or c.endswith("_days_rest"))]
    train = df[df.date < "2026-11-01"]
    validation = df[(df.date >= "2026-11-01") & (df.date < "2026-12-01")]
    test = df[df.date >= "2026-12-01"]
    if any(len(part) == 0 for part in (train, validation, test)):
        raise ValueError("Empty split: check the collected dates")
    models = {
        "baseline_classification": DummyClassifier(strategy="prior"),
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        "random_forest_classifier": RandomForestClassifier(n_estimators=200, min_samples_leaf=10, random_state=42, n_jobs=-1),
        "baseline_goals": DummyRegressor(strategy="mean"),
        "poisson_regression": make_pipeline(StandardScaler(), PoissonRegressor(alpha=1.0, max_iter=1000)),
        "random_forest_regressor": RandomForestRegressor(n_estimators=200, min_samples_leaf=10, random_state=42, n_jobs=-1),
    }
    results = {"split_dates": {"train_before": "2026-11-01", "validation_before": "2026-12-01"},
               "counts": {"train": len(train), "validation": len(validation), "test": len(test)},
               "features": columns, "models": {}}
    for name, model in models.items():
        classifier = name in ("baseline_classification", "logistic_regression", "random_forest_classifier")
        target = "reg_result" if classifier else "total_reg_goals"
        model.fit(train[columns], train[target])
        evaluation = {}
        for split_name, subset in (("validation", validation), ("test", test)):
            predicted = model.predict(subset[columns])
            if classifier:
                probs = model.predict_proba(subset[columns])
                evaluation[split_name] = {
                    "accuracy": float(accuracy_score(subset[target], predicted)),
                    "macro_f1": float(f1_score(subset[target], predicted, labels=LABELS, average="macro", zero_division=0)),
                    "log_loss": float(log_loss(subset[target], probs, labels=list(model.classes_))),
                    "confusion_matrix_labels": LABELS,
                    "confusion_matrix": confusion_matrix(subset[target], predicted, labels=LABELS).tolist(),
                }
            else:
                evaluation[split_name] = {"mae": float(mean_absolute_error(subset[target], predicted))}
        results["models"][name] = evaluation
    output = ROOT / "data/model_results.json"
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
