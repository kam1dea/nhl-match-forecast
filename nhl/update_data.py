"""Single-process background refresh for the local Flask application."""
import subprocess
import sys
import threading
import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
lock = threading.Lock()
state = {"running": False, "error": None, "finished_at": None, "added": None, "total": None}


def status():
    with lock:
        return state.copy()


def start(last_day):
    with lock:
        if state["running"]:
            return False
        state.update(running=True, error=None)
    thread = threading.Thread(target=run, args=(last_day,), daemon=True)
    thread.start()
    return True


def run(last_day):
    try:
        with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as file:
            previous = {row["game_id"] for row in csv.DictReader(file)}
        start_day = (date.fromisoformat(last_day) - timedelta(days=1)).isoformat()
        end_day = date.today().isoformat()
        if start_day > end_day:
            raise ValueError("Последняя дата в данных находится в будущем.")
        commands = [
            [sys.executable, "-m", "nhl.collect", "--start", start_day, "--end", end_day, "--delay", "0.3"],
            [sys.executable, "-m", "nhl.features"],
            [sys.executable, "-c", "from nhl.experiment import load_features; load_features()"],
        ]
        logs = []
        for command in commands:
            process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=3600)
            logs.append(process.stdout)
            if process.returncode:
                raise RuntimeError(f"Ошибка при запуске {command[1]}: {process.stderr[-500:]}")
        import json
        errors = json.loads((ROOT / "data/errors.json").read_text(encoding="utf-8"))
        if errors:
            raise RuntimeError(f"Получены ошибки по матчам: {len(errors)}; см. data/errors.json")
        with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as file:
            current = {row["game_id"] for row in csv.DictReader(file)}
        from nhl.team_catalog import team_catalog
        team_catalog.cache_clear()
        with lock:
            state.update(error=None, finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         added=len(current - previous), total=len(current))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        with lock:
            state.update(error=str(exc))
    finally:
        with lock:
            state["running"] = False
