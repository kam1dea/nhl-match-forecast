"""Retrieve a week of NHL fixtures."""
from datetime import date, datetime, timezone

import requests

BASE = "https://api-web.nhle.com/v1"


def upcoming(day=None, session=None):
    day = day or date.today().isoformat()
    date.fromisoformat(day)
    session = session or requests
    response = session.get(f"{BASE}/schedule/{day}", timeout=15)
    response.raise_for_status()
    payload = response.json()
    now = datetime.now(timezone.utc)
    games = []
    for day_info in payload["gameWeek"]:
        for game in day_info["games"]:
            start = datetime.fromisoformat(game["startTimeUTC"].replace("Z", "+00:00"))
            if game.get("gameType") == 2 and game.get("gameState") == "FUT" and start > now:
                game["schedule_date"] = day_info["date"]
                games.append(game)
    return sorted(games, key=lambda x: x["startTimeUTC"])
