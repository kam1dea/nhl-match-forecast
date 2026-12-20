import unittest
from nhl.features import build_features


def game(number, day, home_goals, away_goals):
    return {"game_id": str(number), "season": "20252026", "date": day,
            "start_utc": day + "T12:00:00Z", "home_id": "1", "away_id": "2",
            "home_team": "AAA", "away_team": "BBB", "home_reg_goals": str(home_goals),
            "away_reg_goals": str(away_goals), "total_reg_goals": str(home_goals + away_goals),
            "reg_result": "home" if home_goals > away_goals else "draw",
            "home_shots": "20", "away_shots": "25",
            "home_penalty_minutes": "2", "away_penalty_minutes": "4"}


class FeatureTests(unittest.TestCase):
    def test_features_use_only_earlier_dates(self):
        rows = [game(1, "2025-10-01", 2, 1),
                game(2, "2025-10-02", 9, 0), game(3, "2025-10-02", 8, 0)]
        features = build_features(rows, window=1)
        self.assertEqual(len(features), 2)
        self.assertEqual([x["home_goals_for_avg1"] for x in features], [2, 2])
        self.assertEqual(features[0]["home_days_rest"], 0)
        self.assertEqual(features[0]["home_venue_games1"], 1)
        self.assertEqual(features[0]["home_venue_goals_for_avg1"], 2)
        self.assertEqual(features[0]["home_games_last7"], 1)
        self.assertEqual(features[0]["home_back_to_back"], 1)
        self.assertEqual(features[0]["away_prior_away_streak"], 1)


if __name__ == "__main__":
    unittest.main()
