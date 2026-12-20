"""Explore combined form windows and pre-game schedule load."""
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, log_loss

from nhl.experiment import FOLDS, feature_columns, load_features, make_model

ROOT = Path(__file__).resolve().parents[1]
CALENDAR = ("games_last7", "games_last10", "back_to_back", "prior_away_streak")


def select_columns(df, mode):
    baseline = feature_columns(df, {"window": 20, "feature_set": "all"})
    if "multi" in mode:
        for window in (5, 10):
            baseline += [c for c in feature_columns(df, {"window": window, "feature_set": "all"})
                         if c.endswith(f"_avg{window}")]
    if "calendar" in mode:
        baseline += [f"{side}_{metric}" for side in ("home", "away") for metric in CALENDAR]
    return list(dict.fromkeys(baseline))


def main():
    df = load_features()
    report = {"folds": FOLDS, "results": [],
              "caution": "Exploratory: these validation periods were used for earlier model selection."}
    for model_name in ("forest", "logistic"):
        for mode in ("baseline", "multi", "calendar", "multi_calendar"):
            cols = select_columns(df, mode)
            results = []
            for start, end in FOLDS:
                train = df[df.date < start]
                valid = df[(df.date >= start) & (df.date < end)]
                classifier = make_model(model_name).fit(train[cols], train.reg_result)
                pred = classifier.predict(valid[cols])
                draw = valid.reg_result == "draw"
                results.append({"start": start, "count": len(valid),
                                "log_loss": float(log_loss(valid.reg_result, classifier.predict_proba(valid[cols]),
                                                           labels=list(classifier.classes_))),
                                "accuracy": float(accuracy_score(valid.reg_result, pred)),
                                "macro_f1": float(f1_score(valid.reg_result, pred, labels=["away", "draw", "home"],
                                                            average="macro", zero_division=0)),
                                "draw_count": int(draw.sum()),
                                "draws_correct": int(np.sum(pred[draw] == "draw"))})
            weights = [x["count"] for x in results]
            row = {"model": model_name, "mode": mode, "features": cols, "folds": results,
                   "weighted_log_loss": float(np.average([x["log_loss"] for x in results], weights=weights)),
                   "weighted_accuracy": float(np.average([x["accuracy"] for x in results], weights=weights)),
                   "draws_correct": sum(x["draws_correct"] for x in results),
                   "draw_count": sum(x["draw_count"] for x in results)}
            report["results"].append(row)
            print(model_name, mode, "log_loss", round(row["weighted_log_loss"], 5),
                  "accuracy", round(row["weighted_accuracy"], 4), flush=True)
    (ROOT / "data/form_calendar_comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
