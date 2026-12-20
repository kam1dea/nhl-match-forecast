import tempfile
import unittest
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

from nhl.store import delete_forecast, history, save_forecast


class StoreTests(unittest.TestCase):
    def setUp(self):
        preferred = Path(os.environ.get("LOCALAPPDATA", "")) / "Temp" / "opencode"
        self.tmp = tempfile.TemporaryDirectory(dir=preferred if preferred.is_dir() else None)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.game = {"id": 123, "gameState": "FUT",
                     "startTimeUTC": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
        self.result = {"home": "AAA", "away": "BBB", "date": "2027-01-01",
                       "probabilities": {"home": 45, "away": 35, "draw": 20},
                       "goals": 5, "goal_model": "median"}

    def test_immutable_and_linked_result(self):
        save_forecast(self.game, self.result, "2026-12-19", {}, self.path)
        with self.assertRaises(ValueError):
            save_forecast(self.game, self.result, "2026-12-19", {}, self.path)
        data = history([{"game_id": "123", "reg_result": "home"}], self.path)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["predicted"], "home")
        self.assertEqual(data[0]["actual"]["reg_result"], "home")

    def test_game_already_started_cannot_be_saved(self):
        self.game["startTimeUTC"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):
            save_forecast(self.game, self.result, "2026-12-19", {}, self.path)
        self.assertEqual(history([], self.path), [])

    def test_existing_database_is_extended_without_losing_records(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE predictions (
                game_id INTEGER PRIMARY KEY, start_utc TEXT NOT NULL, created_utc TEXT NOT NULL,
                home TEXT NOT NULL, away TEXT NOT NULL, match_date TEXT NOT NULL,
                data_through TEXT NOT NULL, model_config TEXT NOT NULL, probabilities TEXT NOT NULL,
                goals REAL NOT NULL, goal_model TEXT NOT NULL)""")
            db.execute("INSERT INTO predictions VALUES (1,'start','created','A','B','date','cutoff','{}',?,5,'median')",
                       ('{"home": 50, "away": 30, "draw": 20}',))
        rows = history([], self.path)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["metrics"])

    def test_delete_is_scoped_to_one_game(self):
        save_forecast(self.game, self.result, "2026-12-19", {}, self.path)
        other = dict(self.game, id=456)
        save_forecast(other, self.result, "2026-12-19", {}, self.path)
        self.assertTrue(delete_forecast(123, self.path))
        self.assertFalse(delete_forecast(123, self.path))
        self.assertEqual([x["game_id"] for x in history([], self.path)], [456])

    def test_history_orders_nearest_start_first(self):
        future = datetime.now(timezone.utc)
        later = dict(self.game, id=1, startTimeUTC=(future + timedelta(days=4)).isoformat())
        sooner = dict(self.game, id=2, startTimeUTC=(future + timedelta(days=2)).isoformat())
        save_forecast(later, self.result, "2026-12-19", {}, self.path)
        save_forecast(sooner, self.result, "2026-12-19", {}, self.path)
        self.assertEqual([row["game_id"] for row in history([], self.path)], [2, 1])


if __name__ == "__main__":
    unittest.main()
