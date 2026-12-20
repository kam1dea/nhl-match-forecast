"""Persistence for prospective forecasts (one immutable forecast per game)."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "predictions.sqlite3"


def connect(path=None):
    db = sqlite3.connect(path or DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS predictions (
        game_id INTEGER PRIMARY KEY,
        start_utc TEXT NOT NULL, created_utc TEXT NOT NULL,
        home TEXT NOT NULL, away TEXT NOT NULL, match_date TEXT NOT NULL,
        data_through TEXT NOT NULL, model_config TEXT NOT NULL,
        probabilities TEXT NOT NULL, goals REAL NOT NULL, goal_model TEXT NOT NULL
    )""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(predictions)")}
    if "extended_metrics" not in columns:
        db.execute("ALTER TABLE predictions ADD COLUMN extended_metrics TEXT")
    return db


def save_forecast(game, result, data_through, config, path=None):
    start = datetime.fromisoformat(game["startTimeUTC"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if start <= now:
        raise ValueError("Матч уже начался — сохранить прогноз нельзя.")
    if game.get("gameState") not in ("FUT",):
        raise ValueError("Матч не находится в статусе предстоящего.")
    with closing(connect(path)) as db, db:
        try:
            db.execute("""INSERT INTO predictions
                       (game_id,start_utc,created_utc,home,away,match_date,data_through,
                        model_config,probabilities,goals,goal_model,extended_metrics)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (game["id"], start.isoformat(), now.isoformat(), result["home"],
                        result["away"], result["date"], data_through,
                        json.dumps(config, ensure_ascii=False),
                        json.dumps(result["probabilities"], ensure_ascii=False),
                        result["goals"], result["goal_model"],
                        json.dumps(result.get("metrics"), ensure_ascii=False)))
        except sqlite3.IntegrityError:
            raise ValueError("Прогноз для этого матча уже сохранён и не перезаписывается.") from None


def history(games, path=None):
    matches = {str(game["game_id"]): game for game in games}
    with closing(connect(path)) as db:
        forecasts = [dict(row) for row in db.execute(
            "SELECT * FROM predictions ORDER BY julianday(start_utc) ASC, game_id ASC")]
    for row in forecasts:
        row["probabilities"] = json.loads(row["probabilities"])
        row["metrics"] = json.loads(row["extended_metrics"]) if row["extended_metrics"] else None
        row["actual"] = matches.get(str(row["game_id"]))
        row["predicted"] = max(row["probabilities"], key=row["probabilities"].get)
    return forecasts


def delete_forecast(game_id, path=None):
    with closing(connect(path)) as db, db:
        cursor = db.execute("DELETE FROM predictions WHERE game_id = ?", (int(game_id),))
        return cursor.rowcount == 1


def forecast_exists(game_id, path=None):
    with closing(connect(path)) as db:
        return db.execute("SELECT 1 FROM predictions WHERE game_id = ?", (int(game_id),)).fetchone() is not None
