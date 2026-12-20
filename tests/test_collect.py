import unittest

from nhl.collect import build_row


class BuildRowTests(unittest.TestCase):
    def test_overtime_does_not_change_regulation_targets(self):
        schedule = {
            "id": 123, "season": 20262027, "gameDate": "2026-12-10",
            "startTimeUTC": "2026-12-10T20:00:00Z",
            "homeTeam": {"id": 1, "abbrev": "AAA", "score": 2},
            "awayTeam": {"id": 2, "abbrev": "BBB", "score": 1},
            "gameOutcome": {"lastPeriodType": "OT"},
        }
        def period(n, kind, goals):
            return {"periodDescriptor": {"number": n, "periodType": kind},
                    "goals": [{"teamAbbrev": {"default": team}} for team in goals]}
        landing = {"id": 123, "summary": {
            "scoring": [period(1, "REG", ["AAA"]), period(2, "REG", ["BBB"]),
                        period(3, "REG", []), period(4, "OT", ["AAA"])],
            "penalties": [
                {"periodDescriptor": {"periodType": "REG"}, "penalties": [
                    {"teamAbbrev": {"default": "AAA"}, "duration": 2}]},
                {"periodDescriptor": {"periodType": "OT"}, "penalties": [
                    {"teamAbbrev": {"default": "BBB"}, "duration": 2}]},
            ]}}
        def play(kind, team, period_type):
            return {"periodDescriptor": {"periodType": period_type},
                    "typeDescKey": kind, "details": {"eventOwnerTeamId": team}}
        plays = {"id": 123, "plays": [play("goal", 1, "REG"),
                 play("shot-on-goal", 2, "REG"), play("goal", 2, "REG"),
                 play("goal", 1, "OT")]}
        row = build_row(schedule, landing, plays)
        self.assertEqual((row["home_reg_goals"], row["away_reg_goals"]), (1, 1))
        self.assertEqual((row["home_shots"], row["away_shots"]), (1, 2))
        self.assertEqual((row["home_penalty_minutes"], row["away_penalty_minutes"]), (2, 0))
        self.assertEqual(row["reg_result"], "draw")


if __name__ == "__main__":
    unittest.main()
