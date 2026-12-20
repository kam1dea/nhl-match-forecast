"""Compare two- and three-season histories on identical later matches."""
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, log_loss, mean_absolute_error

from nhl.experiment import FOLDS, feature_columns, make_model
from nhl.features import build_features

ROOT = Path(__file__).resolve().parents[1]
OUTCOME = {"task": "outcome", "model": "forest", "window": 20, "feature_set": "all"}
GOALS = {"task": "goals", "model": "median", "window": 20, "feature_set": "all"}


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def score(df, config, start, end, common_ids):
    train = df[df.date < start]
    valid = df[(df.date >= start) & (df.date < end) & df.game_id.isin(common_ids)]
    columns = feature_columns(df, config)
    target = "reg_result" if config["task"] == "outcome" else "total_reg_goals"
    model = make_model(config["model"])
    model.fit(train[columns], train[target])
    pred = model.predict(valid[columns])
    result = {"train_count": len(train), "validation_count": len(valid)}
    if config["task"] == "outcome":
        draws = valid[target] == "draw"
        result.update(
            log_loss=float(log_loss(valid[target], model.predict_proba(valid[columns]), labels=list(model.classes_))),
            accuracy=float(accuracy_score(valid[target], pred)),
            macro_f1=float(f1_score(valid[target], pred, average="macro", zero_division=0)),
            draw_count=int(draws.sum()), draws_correct=int(np.sum(pred[draws] == "draw")),
        )
    else:
        result["mae"] = float(mean_absolute_error(valid[target], pred))
    return result


def main():
    old = pd.DataFrame(build_features(load(ROOT / "data/matches_before_2024_2025.csv"), window=20))
    new = pd.DataFrame(build_features(load(ROOT / "data/matches.csv"), window=20))
    if "20242025" not in set(new["season"]):
        raise ValueError("The added season is missing from matches.csv")
    report = {"method": "Fixed prior model configurations; separate histories and identical validation match IDs.",
              "folds": [], "caution": "Earlier choices used these validation periods. December was also seen previously."}
    for start, end in FOLDS:
        old_ids = set(old[(old.date >= start) & (old.date < end)].game_id)
        new_ids = set(new[(new.date >= start) & (new.date < end)].game_id)
        common = old_ids & new_ids
        if not common:
            raise ValueError(f"No common validation games in {start}")
        fold = {"start": start, "end_exclusive": end}
        for label, frame in (("two_seasons", old), ("three_seasons", new)):
            fold[label] = {"outcome": score(frame, OUTCOME, start, end, common),
                           "goals": score(frame, GOALS, start, end, common)}
        report["folds"].append(fold)
    for label in ("two_seasons", "three_seasons"):
        folds = [x[label] for x in report["folds"]]
        weights = [x["outcome"]["validation_count"] for x in folds]
        report[label] = {
            "outcome_log_loss": float(np.average([x["outcome"]["log_loss"] for x in folds], weights=weights)),
            "outcome_accuracy": float(np.average([x["outcome"]["accuracy"] for x in folds], weights=weights)),
            "goals_mae": float(np.average([x["goals"]["mae"] for x in folds], weights=weights)),
            "draws_correct": sum(x["outcome"]["draws_correct"] for x in folds),
            "draw_count": sum(x["outcome"]["draw_count"] for x in folds),
            "validation_count": sum(weights),
        }
    (ROOT / "data/season_comparison.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
