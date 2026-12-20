"""Local demonstration interface for the NHL practice project."""
import csv
import json
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from nhl.features import build_features
from nhl.experiment import feature_columns, make_model
from nhl.extended_metrics import CONFIG as METRICS_CONFIG, predict_metrics
from nhl.schedule import upcoming
from nhl.store import delete_forecast, forecast_exists, history, save_forecast
from nhl.team_catalog import team_info
from nhl import update_data

ROOT = Path(__file__).resolve().parent
app = Flask(__name__)
app.secret_key = secrets.token_bytes(32)
signer = URLSafeTimedSerializer(app.secret_key, salt="forecast-save")
app.jinja_env.globals["team_info"] = team_info


def load_data(allow_stale=False):
    with (ROOT / "data/matches.csv").open(encoding="utf-8-sig", newline="") as file:
        games = list(csv.DictReader(file))
    features = pd.read_csv(ROOT / "data/features_extended.csv", dtype={"date": str})
    last_day = max(game["date"] for game in games)
    if not allow_stale and max(features["date"]) != last_day:
        raise ValueError("Таблица признаков устарела. Запустите python -m nhl.features.")
    latest_season = max(game["season"] for game in games)
    teams = {}
    for game in games:
        if game["season"] == latest_season:
            for side in ("home", "away"):
                teams[game[f"{side}_team"]] = game[f"{side}_id"]
    return games, features, last_day, teams


def predict(games, features, last_day, teams, home, away, match_date):
    if home not in teams or away not in teams or home == away:
        raise ValueError("Выберите две разные команды из списка.")
    try:
        target_day = date.fromisoformat(match_date)
    except ValueError:
        raise ValueError("Укажите корректную дату матча.") from None
    if target_day < date.fromisoformat(last_day):
        raise ValueError("Дата прогноза не может быть раньше последней загруженной даты.")
    # NHL's feeds do not expose a verified wall-clock completion timestamp here.
    # Excluding the entire match date prevents same-day leakage.
    games = [g for g in games if g["date"] < match_date]
    features = features[features["date"] < match_date]
    if not games or features.empty:
        raise ValueError("Недостаточно данных до выбранной даты.")
    cutoff = max(g["date"] for g in games)
    synthetic = {
        "game_id": "prediction", "season": "forecast", "date": match_date,
        "start_utc": f"{match_date}T23:59:59Z",
        "home_id": teams[home], "away_id": teams[away],
        "home_team": home, "away_team": away, "reg_result": "",
        "total_reg_goals": "0", "home_reg_goals": "0", "away_reg_goals": "0",
        "home_shots": "0", "away_shots": "0",
        "home_penalty_minutes": "0", "away_penalty_minutes": "0",
    }
    report = json.loads((ROOT / "data/experiments.json").read_text(encoding="utf-8"))
    predictions = {}
    for task, target in (("outcome", "reg_result"),):
        config = report[f"best_{task}"]["config"]
        new = next((item for item in build_features(games + [synthetic], window=config["window"])
                    if item["game_id"] == "prediction"), None)
        if new is None:
            raise ValueError("Для одной из команд недостаточно истории матчей.")
        columns = feature_columns(features, config)
        model = make_model(config["model"])
        model.fit(features[columns], features[target])
        row = pd.DataFrame([new])[columns]
        if task == "outcome":
            predictions["probabilities"] = dict(zip(model.classes_, model.predict_proba(row)[0]))
            predictions["stats"] = {
                side: {"goals": round(float(new[f"{side}_goals_for_avg{config['window']}"]), 2),
                       "against": round(float(new[f"{side}_goals_against_avg{config['window']}"]), 2),
                       "shots": round(float(new[f"{side}_shots_for_avg{config['window']}"]), 1),
                       "penalty": round(float(new[f"{side}_penalty_minutes_avg{config['window']}"]), 1),
                       "rest": int(new[f"{side}_days_rest"])}
                for side in ("home", "away")}
            predictions["window"] = config["window"]
    metrics_row = next((item for item in build_features(games + [synthetic], window=METRICS_CONFIG["window"])
                        if item["game_id"] == "prediction"), None)
    if metrics_row is None:
        raise ValueError("Для одной из команд недостаточно истории матчей.")
    metrics = predict_metrics(features, games, metrics_row)
    rounded = {name: {key: round(value, 1) for key, value in values.items()}
               for name, values in metrics.items()}
    return {"home": home, "away": away, "date": match_date,
            "probabilities": {k: round(float(v) * 100, 1) for k, v in predictions["probabilities"].items()},
            "goals": round(metrics["goals"]["total"], 1), "goal_model": "team_poisson",
            "metrics": rounded,
            "score": {"home": int(metrics["goals"]["home"] + 0.5),
                      "away": int(metrics["goals"]["away"] + 0.5)},
            "stats": predictions["stats"], "window": predictions["window"],
            "data_through": cutoff}


@app.route("/", methods=["GET", "POST"])
def index():
    games, features, last_day, teams = load_data()
    default_date = last_day
    result, error = None, None
    home = request.form.get("home", "")
    away = request.form.get("away", "")
    match_date = request.form.get("date", default_date)
    if request.method == "POST":
        try:
            current = update_data.status()
            if current["running"] or current["error"]:
                raise ValueError("Прогноз недоступен: проверьте состояние обновления данных на странице расписания.")
            result = predict(games, features, last_day, teams, home, away, match_date)
        except ValueError as exc:
            error = str(exc)
    return render_template("index.html", teams=sorted(teams, key=lambda code: team_info(code)["name"]), last_day=last_day,
                           min_date=default_date, date=match_date, home=home,
                           away=away, result=result, error=error)


@app.route("/schedule", methods=["GET", "POST"])
def fixtures():
    games, features, last_day, teams = load_data(allow_stale=True)
    try:
        fixtures = upcoming()
    except (requests.RequestException, ValueError, KeyError) as exc:
        app.logger.warning("Schedule unavailable: %s", exc)
        return render_template("schedule.html", fixtures=[], last_day=last_day, update=update_data.status(),
                               error="Не удалось загрузить расписание НХЛ. Попробуйте позже.",
                               result=None)
    error = None
    if request.method == "POST":
        chosen = next((game for game in fixtures if str(game["id"]) == request.form.get("game_id")), None)
        if not chosen:
            error = "Матч не найден в актуальном расписании или уже начался."
        else:
            try:
                current = update_data.status()
                if current["running"] or current["error"]:
                    raise ValueError("Прогноз недоступен: сначала дождитесь успешного обновления данных.")
                games, features, last_day, teams = load_data()
                now = datetime.now(timezone.utc)
                if any(datetime.fromisoformat(g["start_utc"].replace("Z", "+00:00")) >= now for g in games):
                    raise ValueError("В истории обнаружены будущие матчи: сохранение прогноза запрещено.")
                result = predict(games, features, last_day, teams,
                                 chosen["homeTeam"]["abbrev"], chosen["awayTeam"]["abbrev"],
                                 chosen["schedule_date"])
                config = json.loads((ROOT / "data/experiments.json").read_text(encoding="utf-8"))
                token = signer.dumps({"game_id": chosen["id"], "start_utc": chosen["startTimeUTC"],
                                      "result": result,
                                      "config": {"best_outcome": config["best_outcome"]["config"],
                                                  "team_metrics": {"model": "poisson", **METRICS_CONFIG}}})
                session["forecast_result_token"] = token
                return redirect(url_for("forecast_result"))
            except ValueError as exc:
                error = str(exc)
    return render_template("schedule.html", fixtures=fixtures, last_day=last_day,
                           error=error, update=update_data.status())


@app.get("/schedule/result")
def forecast_result():
    token = session.get("forecast_result_token", "")
    try:
        payload = signer.loads(token, max_age=1800)
        result = payload["result"]
        return render_template("result.html", result=result, save_token=token,
                               start_utc=payload["start_utc"],
                               already_saved=forecast_exists(payload["game_id"]))
    except (SignatureExpired, BadSignature, KeyError):
        session.pop("forecast_result_token", None)
        flash("Расчёт устарел или недоступен. Выберите матч и рассчитайте прогноз заново.", "error")
        return redirect(url_for("fixtures"))


@app.post("/schedule/save")
def save_calculated_forecast():
    try:
        current = update_data.status()
        if current["running"] or current["error"]:
            raise ValueError("Сохранение недоступно до успешного завершения обновления.")
        payload = signer.loads(request.form.get("token", ""), max_age=1800)
        game = next((g for g in upcoming() if g["id"] == payload["game_id"]), None)
        if (game is None or game["startTimeUTC"] != payload["start_utc"]
                or game["homeTeam"]["abbrev"] != payload["result"]["home"]
                or game["awayTeam"]["abbrev"] != payload["result"]["away"]
                or game["schedule_date"] != payload["result"]["date"]):
            raise ValueError("Матч уже начался или его расписание изменилось. Рассчитайте прогноз заново.")
        if forecast_exists(game["id"]):
            flash("Прогноз для этого матча уже сохранён.", "info")
        else:
            save_forecast(game, payload["result"], payload["result"]["data_through"], payload["config"])
            flash("Прогноз сохранён в истории.", "success")
    except (SignatureExpired, BadSignature):
        flash("Расчёт устарел или недействителен. Рассчитайте прогноз заново.", "error")
    except (ValueError, KeyError) as exc:
        flash(str(exc), "error")
    except requests.RequestException:
        flash("Не удалось проверить расписание НХЛ. Попробуйте позже.", "error")
    return redirect(url_for("forecast_result") if session.get("forecast_result_token") else url_for("fixtures"))


@app.route("/update", methods=["GET", "POST"])
def update():
    games, _, last_day, _ = load_data(allow_stale=True)
    if request.method == "POST":
        update_data.start(last_day)
        return redirect(url_for("update"))
    return render_template("update.html", last_day=last_day, total_games=len(games),
                           update=update_data.status())


@app.get("/update/status")
def update_status():
    response = jsonify(update_data.status())
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/history")
def forecast_history():
    games, _, last_day, _ = load_data(allow_stale=True)
    forecasts = history(games)
    finished = [f for f in forecasts if f["actual"]]
    pending = [f for f in forecasts if not f["actual"]]
    group = request.args.get("group", "pending")
    if group not in ("pending", "finished"):
        group = "pending"
    correct = sum(f["predicted"] == f["actual"]["reg_result"] for f in finished)
    mae = (sum(abs(float(f["goals"]) - int(f["actual"]["total_reg_goals"])) for f in finished)
           / len(finished)) if finished else None
    return render_template("history.html", forecasts=forecasts, last_day=last_day,
                           finished=finished, pending=pending, group=group, correct=correct, mae=mae)


@app.post("/history/<int:game_id>/delete")
def remove_forecast(game_id):
    if request.form.get("confirm") != "yes":
        return "Требуется подтверждение удаления.", 400
    delete_forecast(game_id)
    group = request.form.get("group", "pending")
    if group not in ("pending", "finished"):
        group = "pending"
    return redirect(url_for("forecast_history", group=group))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
