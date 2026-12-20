"""Collect completed NHL regular-season games with resumable per-game files."""
import argparse
import csv
import datetime as dt
import json
import time
from pathlib import Path

import requests

BASE = "https://api-web.nhle.com/v1"
ROOT = Path(__file__).resolve().parents[1]
FIELDS = [
    "game_id", "season", "date", "start_utc", "home_id", "home_team",
    "away_id", "away_team", "home_reg_goals", "away_reg_goals", "total_reg_goals",
    "reg_result", "home_final_goals", "away_final_goals", "decision",
    "home_shots", "away_shots", "home_penalty_minutes", "away_penalty_minutes",
]


def build_row(schedule, landing, box):
    home, away = schedule["homeTeam"], schedule["awayTeam"]
    if landing["id"] != schedule["id"] or box["id"] != schedule["id"]:
        raise ValueError("Mismatched game identifiers")
    periods = [p for p in landing["summary"]["scoring"]
               if p["periodDescriptor"]["periodType"] == "REG"]
    if sorted(p["periodDescriptor"]["number"] for p in periods) != [1, 2, 3]:
        raise ValueError("Incomplete regulation periods")
    scores = {home["abbrev"]: 0, away["abbrev"]: 0}
    for period in periods:
        for goal in period["goals"]:
            scores[goal["teamAbbrev"]["default"]] += 1
    hg, ag = scores[home["abbrev"]], scores[away["abbrev"]]
    penalties = {home["abbrev"]: 0, away["abbrev"]: 0}
    for period in landing["summary"]["penalties"]:
        if period["periodDescriptor"]["periodType"] == "REG":
            for penalty in period["penalties"]:
                penalties[penalty["teamAbbrev"]["default"]] += penalty["duration"]
    # Team shots in the boxscore include overtime. Derive regulation shots from
    # per-period player-independent play-by-play instead, supplied separately.
    plays = box["plays"]
    shots = {home["id"]: 0, away["id"]: 0}
    for play in plays:
        if (play["periodDescriptor"]["periodType"] == "REG"
                and play["typeDescKey"] in ("shot-on-goal", "goal")):
            shots[play["details"]["eventOwnerTeamId"]] += 1
    return {
        "game_id": schedule["id"], "season": schedule["season"],
        "date": schedule["gameDate"], "start_utc": schedule["startTimeUTC"],
        "home_id": home["id"], "home_team": home["abbrev"],
        "away_id": away["id"], "away_team": away["abbrev"],
        "home_reg_goals": hg, "away_reg_goals": ag, "total_reg_goals": hg + ag,
        "reg_result": "home" if hg > ag else "away" if hg < ag else "draw",
        "home_final_goals": home["score"], "away_final_goals": away["score"],
        "decision": schedule.get("gameOutcome", {}).get("lastPeriodType", ""),
        "home_shots": shots[home["id"]], "away_shots": shots[away["id"]],
        "home_penalty_minutes": penalties[home["abbrev"]],
        "away_penalty_minutes": penalties[away["abbrev"]],
    }


class Client:
    def __init__(self, delay):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "nhl-practice-research/1.0"
        self.delay = delay

    def get(self, route):
        for attempt in range(4):
            try:
                time.sleep(self.delay)
                response = self.session.get(BASE + route, timeout=30)
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()
                response.raise_for_status()
                return response.json()
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2025-10-01")
    parser.add_argument("--end", default=dt.date.today().isoformat())
    parser.add_argument("--delay", type=float, default=0.3)
    args = parser.parse_args()
    start, end = dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
    if end < start or args.delay < 0:
        parser.error("end must be >= start and delay must be non-negative")
    raw = ROOT / "data" / "games"
    raw.mkdir(parents=True, exist_ok=True)
    client = Client(args.delay)
    games = {}
    day = start
    while day <= end:
        payload = client.get(f"/schedule/{day.isoformat()}")
        for week_day in payload["gameWeek"]:
            if not start.isoformat() <= week_day["date"] <= end.isoformat():
                continue
            for game in week_day["games"]:
                if game.get("gameType") == 2 and game.get("gameState") == "OFF":
                    game["gameDate"] = week_day["date"]
                    games[game["id"]] = game
        day += dt.timedelta(days=7)
    print(f"Completed regular-season games found: {len(games)}", flush=True)
    errors = []
    for index, (game_id, game) in enumerate(sorted(games.items()), 1):
        path = raw / f"{game_id}.json"
        try:
            if path.exists():
                record = json.loads(path.read_text(encoding="utf-8"))
            else:
                record = {
                    "schedule": game,
                    "landing": client.get(f"/gamecenter/{game_id}/landing"),
                    "plays": client.get(f"/gamecenter/{game_id}/play-by-play"),
                    "fetched_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                }
                build_row(record["schedule"], record["landing"], record["plays"])
                path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            build_row(record["schedule"], record["landing"], record["plays"])
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            errors.append({"game_id": game_id, "error": str(exc)})
        if index % 50 == 0 or index == len(games):
            print(f"Processed {index}/{len(games)}; errors: {len(errors)}", flush=True)
    rows = []
    for path in sorted(raw.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            rows.append(build_row(record["schedule"], record["landing"], record["plays"]))
        except (ValueError, KeyError, TypeError) as exc:
            errors.append({"file": path.name, "error": str(exc)})
    output = ROOT / "data" / "matches.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda x: (x["start_utc"], x["game_id"])))
    (ROOT / "data" / "errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(rows)} games to {output}; errors: {len(errors)}", flush=True)


if __name__ == "__main__":
    main()
