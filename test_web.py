import unittest
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app import app, load_data, predict, signer


class WebTests(unittest.TestCase):
    def test_manual_form_displays_full_names(self):
        with app.test_client() as client:
            response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Anaheim Ducks", response.data)
        self.assertIn(b"Boston Bruins", response.data)
        self.assertIn(b"team-picker-options", response.data)
        self.assertIn(b"ANA_light.svg", response.data)

    def test_update_page_displays_localizable_completion_time(self):
        state = {"running": False, "error": None, "finished_at": "2026-12-20T18:13:27+00:00",
                 "added": 3, "total": 42}
        with patch("app.update_data.status", return_value=state), app.test_client() as client:
            response = client.get("/update")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-utc="2026-12-20T18:13:27+00:00"', response.data)
        self.assertNotIn(b">2026-12-20T18:13:27+00:00<", response.data)
        self.assertIn(b"<br>" + "Добавлено матчей".encode(), response.data)
        self.assertIn("Всего матчей".encode(), response.data)

    def test_update_total_visible_before_first_update(self):
        state = {"running": False, "error": None, "finished_at": None, "added": None, "total": None}
        with patch("app.update_data.status", return_value=state), app.test_client() as client:
            response = client.get("/update")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Всего матчей".encode(), response.data)

    def test_update_post_returns_to_update_page(self):
        with patch("app.update_data.start") as start, app.test_client() as client:
            response = client.post("/update")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/update"))
        start.assert_called_once()

    def test_update_status_is_available_on_all_pages(self):
        state = {"running": True, "error": None, "finished_at": None, "added": None, "total": None}
        with patch("app.update_data.status", return_value=state), app.test_client() as client:
            response = client.get("/update/status")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["running"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_history_separates_results_from_pending(self):
        game = {"game_id": 1, "home": "ANA", "away": "BOS", "match_date": "2026-12-20",
                "start_utc": "2026-12-20T18:00:00Z", "created_utc": "2026-12-19T18:00:00Z",
                "data_through": "2026-12-19", "predicted": "home", "goals": 5,
                "probabilities": {"home": 50, "draw": 20, "away": 30}, "metrics": None}
        finished = dict(game, game_id=2, actual={"reg_result": "home", "home_reg_goals": "3",
                                                "away_reg_goals": "2", "total_reg_goals": "5"})
        pending = dict(game, actual=None)
        with patch("app.history", return_value=[pending, finished]), app.test_client() as client:
            pending_response = client.get("/history?group=pending")
            finished_response = client.get("/history?group=finished")
        self.assertEqual(pending_response.status_code, 200)
        self.assertEqual(finished_response.status_code, 200)
        pending_text = pending_response.get_data(as_text=True)
        finished_text = finished_response.get_data(as_text=True)
        self.assertIn("/history/1/delete", pending_text)
        self.assertNotIn("/history/2/delete", pending_text)
        self.assertIn('id="history-matches"', pending_text)
        self.assertIn('class="history-date"', pending_text)
        self.assertIn('data-format="clock"', pending_text)
        self.assertIn("/history/2/delete", finished_text)
        self.assertNotIn("/history/1/delete", finished_text)

    def test_same_day_is_excluded_from_prediction(self):
        games, features, last, teams = load_data()
        home, away = sorted(teams)[:2]
        whole = predict(games, features, last, teams, home, away, last)
        older_games = [g for g in games if g["date"] < last]
        older_features = features[features["date"] < last]
        older = predict(older_games, older_features, last, teams, home, away, last)
        self.assertEqual(whole["probabilities"], older["probabilities"])
        self.assertEqual(whole["metrics"], older["metrics"])
        self.assertLess(whole["data_through"], last)

    def test_delete_requires_explicit_confirmation(self):
        with patch("app.delete_forecast") as delete:
            with app.test_client() as client:
                self.assertEqual(client.post("/history/123/delete").status_code, 400)
                self.assertEqual(client.post("/history/123/delete", data={"confirm": "yes"}).status_code, 302)
            delete.assert_called_once_with(123)

    def test_schedule_calculate_then_save(self):
        _, _, last, teams = load_data()
        home, away = sorted(teams)[:2]
        start = datetime.now(timezone.utc) + timedelta(days=3)
        if start.date().isoformat() <= last:
            self.skipTest("Test data is newer than the local clock")
        game = {"id": 12345678, "gameState": "FUT", "gameType": 2,
                "startTimeUTC": start.isoformat(), "schedule_date": start.date().isoformat(),
                "homeTeam": {"abbrev": home, "placeName": {"default": home}, "commonName": {"default": home}},
                "awayTeam": {"abbrev": away, "placeName": {"default": away}, "commonName": {"default": away}}}
        with patch("app.upcoming", return_value=[game]), patch("app.save_forecast") as save, \
             patch("app.forecast_exists", return_value=False):
            with app.test_client() as client:
                listing = client.get("/schedule")
                self.assertEqual(listing.status_code, 200)
                self.assertIn(b"12345678", listing.data)
                self.assertIn(b"fixture-day", listing.data)
                self.assertIn(b"team-logo", listing.data)
                self.assertIn(b"fixture-time-panel", listing.data)
                self.assertIn(b"floating-predict", listing.data)
                response = client.post("/schedule", data={"game_id": str(game["id"])})
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.location.endswith("/schedule/result"))
                response = client.get(response.location)
                self.assertEqual(response.status_code, 200)
                self.assertIn("Назад к расписанию".encode(), response.data)
                save.assert_not_called()
                token = re.search(rb'name="token" value="([^"]+)"', response.data).group(1).decode()
                saved = client.post("/schedule/save", data={"token": token})
                self.assertEqual(saved.status_code, 302)
                self.assertEqual(save.call_count, 1)
                self.assertEqual(save.call_args.args[1]["home"], home)

    def test_saved_game_can_still_be_calculated(self):
        _, _, last, teams = load_data()
        home, away = sorted(teams)[:2]
        start = datetime.now(timezone.utc) + timedelta(days=3)
        if start.date().isoformat() <= last:
            self.skipTest("Test data is newer than the local clock")
        game = {"id": 12345678, "gameState": "FUT", "gameType": 2,
                "startTimeUTC": start.isoformat(), "schedule_date": start.date().isoformat(),
                "homeTeam": {"abbrev": home, "placeName": {"default": home}, "commonName": {"default": home}},
                "awayTeam": {"abbrev": away, "placeName": {"default": away}, "commonName": {"default": away}}}
        with patch("app.upcoming", return_value=[game]), patch("app.forecast_exists", return_value=True), \
             patch("app.save_forecast") as save:
            with app.test_client() as client:
                redirect_response = client.post("/schedule", data={"game_id": str(game["id"])})
                self.assertEqual(redirect_response.status_code, 302)
                response = client.get(redirect_response.location)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b'name="token"', response.data)
            self.assertIn("уже сохранён".encode(), response.data)
            save.assert_not_called()

    def test_result_without_calculation_returns_to_schedule(self):
        with app.test_client() as client:
            response = client.get("/schedule/result")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/schedule"))

    def test_invalid_save_token_is_rejected(self):
        with patch("app.save_forecast") as save:
            with app.test_client() as client:
                response = client.post("/schedule/save", data={"token": "invalid"})
            self.assertEqual(response.status_code, 302)
            save.assert_not_called()

    def test_save_rechecks_existing_prediction(self):
        start = datetime.now(timezone.utc) + timedelta(days=2)
        game = {"id": 123, "gameState": "FUT", "startTimeUTC": start.isoformat(),
                "schedule_date": start.date().isoformat(),
                "homeTeam": {"abbrev": "AAA"}, "awayTeam": {"abbrev": "BBB"}}
        payload = {"game_id": 123, "start_utc": game["startTimeUTC"], "config": {},
                   "result": {"home": "AAA", "away": "BBB", "date": game["schedule_date"],
                              "data_through": "2026-12-19"}}
        with patch("app.upcoming", return_value=[game]), patch("app.forecast_exists", return_value=True), \
             patch("app.save_forecast") as save:
            with app.test_client() as client:
                response = client.post("/schedule/save", data={"token": signer.dumps(payload)})
                self.assertEqual(response.status_code, 302)
                with client.session_transaction() as session:
                    self.assertIn("уже сохранён", session["_flashes"][0][1])
            save.assert_not_called()

    def test_save_rejects_started_or_missing_fixture(self):
        token = signer.dumps({"game_id": 123, "start_utc": "ignored", "config": {},
                              "result": {"home": "AAA", "away": "BBB", "date": "2026-12-20"}})
        with patch("app.upcoming", return_value=[]), patch("app.save_forecast") as save:
            with app.test_client() as client:
                response = client.post("/schedule/save", data={"token": token})
                self.assertEqual(response.status_code, 302)
            save.assert_not_called()

    def test_update_blocks_saving(self):
        _, _, last, teams = load_data()
        home, away = sorted(teams)[:2]
        start = datetime.now(timezone.utc) + timedelta(days=3)
        game = {"id": 12345678, "gameState": "FUT", "gameType": 2,
                "startTimeUTC": start.isoformat(), "schedule_date": start.date().isoformat(),
                "homeTeam": {"abbrev": home, "placeName": {"default": home}, "commonName": {"default": home}},
                "awayTeam": {"abbrev": away, "placeName": {"default": away}, "commonName": {"default": away}}}
        state = {"running": True, "message": None, "error": None}
        with patch("app.upcoming", return_value=[game]), patch("app.save_forecast") as save, \
             patch("app.update_data.status", return_value=state):
            with app.test_client() as client:
                response = client.post("/schedule", data={"game_id": str(game["id"])})
        self.assertEqual(response.status_code, 200)
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
