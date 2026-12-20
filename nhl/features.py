"""Build pre-game features from strictly earlier calendar dates."""
import csv
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METRICS = ("goals_for", "goals_against", "shots_for", "shots_against",
           "penalty_minutes", "win", "draw")


def build_features(rows, window=5):
    history = defaultdict(lambda: deque(maxlen=window))
    venue_history = defaultdict(lambda: deque(maxlen=window))
    calendar_history = defaultdict(lambda: deque(maxlen=50))
    result = []
    ordered = sorted(rows, key=lambda x: (x["date"], x["start_utc"], x["game_id"]))
    for day, group in groupby(ordered, key=lambda x: x["date"]):
        games = list(group)
        # All games on a date are computed before histories are updated, even
        # if a game's scheduled start is after another game's scheduled start.
        for game in games:
            home, away = game["home_id"], game["away_id"]
            if len(history[home]) < window or len(history[away]) < window:
                continue
            features = {k: game[k] for k in ("game_id", "season", "date", "start_utc",
                                              "home_team", "away_team", "reg_result",
                                              "total_reg_goals")}
            for name, team in (("home", home), ("away", away)):
                previous = history[team]
                for metric in METRICS:
                    features[f"{name}_{metric}_avg{window}"] = sum(
                        item[metric] for item in previous) / window
                features[f"{name}_days_rest"] = min(
                    30, (date.fromisoformat(day) - date.fromisoformat(previous[-1]["date"])).days - 1)
                past = calendar_history[team]
                features[f"{name}_games_last7"] = sum(
                    1 for item in past if 1 <= (date.fromisoformat(day) - date.fromisoformat(item["date"])).days <= 7)
                features[f"{name}_games_last10"] = sum(
                    1 for item in past if 1 <= (date.fromisoformat(day) - date.fromisoformat(item["date"])).days <= 10)
                features[f"{name}_back_to_back"] = int(features[f"{name}_days_rest"] == 0)
                streak = 0
                for item in reversed(past):
                    if item["side"] != "away":
                        break
                    streak += 1
                features[f"{name}_prior_away_streak"] = streak
                venue = venue_history[(team, name)]
                # When venue-specific history is empty, fall back to overall
                # history and expose its sample size to the model.
                source = venue if venue else previous
                features[f"{name}_venue_games{window}"] = len(venue)
                for metric in METRICS:
                    features[f"{name}_venue_{metric}_avg{window}"] = sum(
                        item[metric] for item in source) / len(source)
            result.append(features)
        for game in games:
            for side, opponent in (("home", "away"), ("away", "home")):
                own = int(game[f"{side}_reg_goals"])
                other = int(game[f"{opponent}_reg_goals"])
                entry = {
                    "date": day, "side": side, "goals_for": own, "goals_against": other,
                    "shots_for": int(game[f"{side}_shots"]),
                    "shots_against": int(game[f"{opponent}_shots"]),
                    "penalty_minutes": int(game[f"{side}_penalty_minutes"]),
                    "win": int(own > other), "draw": int(own == other),
                }
                history[game[f"{side}_id"]].append(entry)
                venue_history[(game[f"{side}_id"], side)].append(entry)
                calendar_history[game[f"{side}_id"]].append(entry)
    return result


def main():
    with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    features = build_features(rows)
    if not features:
        raise ValueError("Insufficient historical matches to build features")
    output = ROOT / "data/features.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=features[0].keys())
        writer.writeheader()
        writer.writerows(features)
    print(f"Saved {len(features)} rows to {output}; skipped {len(rows) - len(features)} without history.")


if __name__ == "__main__":
    main()
