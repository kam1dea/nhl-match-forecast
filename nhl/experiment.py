"""Compare fixed candidate models with forward-in-time validation."""
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.metrics import accuracy_score, f1_score, log_loss, mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nhl.features import build_features

ROOT = Path(__file__).resolve().parents[1]
FOLDS = [("2026-09-01", "2026-10-01"), ("2026-10-01", "2026-11-01"),
         ("2026-11-01", "2026-12-01")]


def load_features():
    with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as file:
        games = list(csv.DictReader(file))
    frames = []
    for window in (5, 10, 20):
        frame = pd.DataFrame(build_features(games, window=window))
        keep = ["game_id"] + [c for c in frame.columns if
                              c.endswith(f"_avg{window}") or c.endswith(f"_venue_games{window}")]
        if window == 5:
            frames.append(frame)
        else:
            frames.append(frame[keep])
    combined = frames[0]
    for frame in frames[1:]:
        combined = combined.merge(frame, on="game_id", how="inner", validate="one_to_one")
    combined.to_csv(ROOT / "data/features_extended.csv", index=False, encoding="utf-8-sig")
    return combined


def make_model(name):
    models = {
        "prior": lambda: DummyClassifier(strategy="prior"),
        "logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=1000)),
        "logistic_balanced": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, class_weight="balanced", max_iter=1000)),
        "forest": lambda: RandomForestClassifier(n_estimators=150, min_samples_leaf=15, random_state=42, n_jobs=-1),
        "mean": lambda: DummyRegressor(strategy="mean"),
        "median": lambda: DummyRegressor(strategy="median"),
        "poisson": lambda: make_pipeline(StandardScaler(), PoissonRegressor(alpha=1.0, max_iter=1000)),
        "boost": lambda: HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=7, min_samples_leaf=30, l2_regularization=10, random_state=42),
    }
    return models[name]()


def feature_columns(df, config):
    window = config["window"]
    mode = config.get("feature_set", "all")
    columns = [c for c in df.columns if
               (c.endswith(f"_avg{window}") and "_venue_" not in c)
               or c.endswith("_days_rest")]
    if mode == "basic":
        columns = [c for c in columns if "shots_" not in c and "penalty_minutes" not in c]
    if mode == "venue":
        columns += [c for c in df.columns
                    if "_venue_" in c and (c.endswith(f"_avg{window}") or c.endswith(f"_games{window}"))]
    return columns


def evaluate(df, config, start, end):
    training = df[df.date < start]
    valid = df[(df.date >= start) & (df.date < end)]
    columns = feature_columns(df, config)
    model = make_model(config["model"])
    classification = config["task"] == "outcome"
    target = "reg_result" if classification else "total_reg_goals"
    model.fit(training[columns], training[target])
    preds = model.predict(valid[columns])
    if classification:
        metrics = {"log_loss": float(log_loss(valid[target], model.predict_proba(valid[columns]), labels=list(model.classes_))),
                   "accuracy": float(accuracy_score(valid[target], preds)),
                   "macro_f1": float(f1_score(valid[target], preds, labels=["away", "draw", "home"], average="macro", zero_division=0)),
                   "draw_recall": float(np.mean(preds[valid[target] == "draw"] == "draw"))}
    else:
        metrics = {"mae": float(mean_absolute_error(valid[target], preds))}
    return {"start": start, "end_exclusive": end, "train_count": len(training),
            "validation_count": len(valid), **metrics}


def main():
    df = load_features()
    configs = ([{"task": "outcome", "model": model, "window": window, "feature_set": mode}
                for model in ("logistic", "forest")
                for window in (5, 10, 20) for mode in ("basic", "all", "venue")]
               + [{"task": "outcome", "model": model, "window": window, "feature_set": "all"}
                  for model in ("prior", "logistic_balanced") for window in (5, 10, 20)]
               + [{"task": "goals", "model": model, "window": window, "feature_set": mode}
                  for model in ("poisson", "boost") for window in (5, 10, 20)
                  for mode in ("basic", "all", "venue")]
               + [{"task": "goals", "model": model, "window": 5, "feature_set": "all"}
                  for model in ("mean", "median")])
    output = {"note": "The December holdout was seen previously; forward folds are exploratory, not a new independent test.",
              "folds": FOLDS, "candidates": []}
    for config in configs:
        scores = [evaluate(df, config, start, end) for start, end in FOLDS]
        metric = "log_loss" if config["task"] == "outcome" else "mae"
        average = float(np.average([s[metric] for s in scores], weights=[s["validation_count"] for s in scores]))
        output["candidates"].append({"config": config, "folds": scores, "weighted_score": average})
        print(config, metric, round(average, 5), flush=True)
    for task in ("outcome", "goals"):
        candidates = [x for x in output["candidates"] if x["config"]["task"] == task]
        best = min(candidates, key=lambda x: x["weighted_score"])
        best["december_exploratory"] = evaluate(df, best["config"], "2026-12-01", "2027-01-01")
        output[f"best_{task}"] = best
    (ROOT / "data/experiments.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Selected:", output["best_outcome"]["config"], output["best_goals"]["config"])


if __name__ == "__main__":
    main()
