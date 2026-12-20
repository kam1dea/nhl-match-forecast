"""Names and logos sourced from locally cached NHL schedule responses."""
import json
import csv
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def team_catalog():
    catalog = {}
    with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    season = max(row["season"] for row in rows)
    active = {row[f"{side}_team"] for row in rows if row["season"] == season
              for side in ("home", "away")}
    paths = sorted((ROOT / "data/games").glob("*.json"), reverse=True)
    for path in paths:
        try:
            game = json.loads(path.read_text(encoding="utf-8"))["schedule"]
            for side in ("homeTeam", "awayTeam"):
                team = game[side]
                code = team["abbrev"]
                if code in catalog:
                    continue
                name = f'{team["placeName"]["default"]} {team["commonName"]["default"]}'
                logo = team.get("logo", "")
                if not logo.startswith("https://assets.nhle.com/logos/nhl/svg/"):
                    logo = ""
                catalog[code] = {"name": name, "logo": logo}
            if active.issubset(catalog):
                break
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return catalog


def team_info(code):
    info = team_catalog().get(code)
    if info:
        return info
    # Older saved forecasts can contain a team not in the current season.
    logo = f"https://assets.nhle.com/logos/nhl/svg/{code}_light.svg" if re.fullmatch(r"[A-Z]{2,4}", code or "") else ""
    return {"name": code, "logo": logo}
