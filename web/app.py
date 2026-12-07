"""Flask server for the trading desk UI: pick a strategy, start/stop the bot, watch AI-scored signals,
and review performance."""
import threading

from flask import Flask, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider

import config
from ai import load_scorer
from engine import TradingEngine, MT5Broker, PaperBroker
from engine.brokers import TIMEFRAME_SECONDS
from strategies import STRATEGIES, get_strategy, list_strategies
from web.demo_data import build_dashboard, PERIODS

import paths

STATIC = paths.resource("web", "static")


class NumpyJSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if hasattr(value, "item"):
            return value.item()
        return DefaultJSONProvider.default(value)


def mt5_package_available():
    try:
        import MetaTrader5  # noqa: F401
        return True
    except ImportError:
        return False


class BadRequest(Exception):
    pass


def create_app(settings_path=config.SETTINGS_PATH, paper_broker_factory=None):
    app = Flask(__name__, static_folder=STATIC, static_url_path="/static")
    app.json = NumpyJSONProvider(app)
    state = {"engine": None}
    lock = threading.Lock()
    make_paper_broker = paper_broker_factory or (lambda timeframe: PaperBroker(timeframe=timeframe))

    def settings():
        return config.get_project_settings(settings_path)

    def number(body, key, default, low, high):
        try:
            value = float(body.get(key, default))
        except (TypeError, ValueError):
            raise BadRequest(f"{key} must be a number")
        if not low <= value <= high:
            raise BadRequest(f"{key} must be between {low:g} and {high:g}")
        return value

    @app.errorhandler(BadRequest)
    def bad_request(error):
        return jsonify({"error": str(error)}), 400

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/api/config")
    def get_config():
        current = settings()
        credentials = config.get_credentials(current)
        scorer = load_scorer()
        return jsonify({
            "strategies": list_strategies(),
            "timeframes": list(TIMEFRAME_SECONDS),
            "periods": list(PERIODS),
            "defaults": {key: current[key] for key in
                         ["strategy", "symbols", "timeframe", "pip_size", "volume", "trailing_stop_pips",
                          "ai_enabled", "ai_min_score", "max_open_positions", "daily_loss_limit_pct"]},
            "mt5": {"package_installed": mt5_package_available(),
                    "credentials_set": bool(credentials["username"] and credentials["password"]),
                    "server": credentials["server"]},
            "ai_model": scorer.info,
        })

    @app.post("/api/bot/start")
    def start_bot():
        body = request.get_json(silent=True) or {}
        current = settings()
        with lock:
            if state["engine"] and state["engine"].running:
                raise BadRequest("The bot is already running. Stop it before starting a new run.")
            key = body.get("strategy", current["strategy"])
            if key not in STRATEGIES:
                raise BadRequest(f"Unknown strategy '{key}'")
            timeframe = body.get("timeframe", current["timeframe"])
            if timeframe not in TIMEFRAME_SECONDS:
                raise BadRequest(f"Unknown timeframe '{timeframe}'")
            symbol = (body.get("symbol") or current["symbols"][0]).strip()
            broker_name = body.get("broker", "paper")
            if broker_name == "mt5":
                if not mt5_package_available():
                    raise BadRequest("The MetaTrader5 package isn't installed. It only runs on Windows: "
                                     "pip install MetaTrader5, or use paper trading.")
                login = str(body.get("mt5_login") or "").strip()
                password = str(body.get("mt5_password") or "")
                if login or password:
                    # Typed into the UI for this run only; never written to disk
                    if not (login.isdigit() and password):
                        raise BadRequest("Enter your MT5 account number and password, or leave both empty to use "
                                         "MT5_LOGIN and MT5_PASSWORD")
                    credentials = config.get_credentials(current)
                    broker = MT5Broker(login, password, str(body.get("mt5_server") or credentials["server"]).strip(),
                                       credentials["path"])
                else:
                    try:
                        broker = MT5Broker.from_environment(current)
                    except RuntimeError as exc:
                        raise BadRequest(str(exc) + ", or enter your account in the MetaTrader 5 fields")
            elif broker_name == "paper":
                broker = make_paper_broker(timeframe)
            else:
                raise BadRequest("broker must be 'mt5' or 'paper'")
            engine = TradingEngine(
                broker=broker, strategy=get_strategy(key), scorer=load_scorer(), symbol=symbol,
                timeframe=timeframe, pip_size=number(body, "pip_size", current["pip_size"], 1e-6, 100),
                volume=number(body, "volume", current["volume"], 0.01, 100),
                ai_enabled=bool(body.get("ai_enabled", current["ai_enabled"])),
                min_score=number(body, "min_score", current["ai_min_score"], 0, 100),
                trailing_stop_pips=number(body, "trailing_stop_pips", current["trailing_stop_pips"], 0, 10_000),
                max_open_positions=number(body, "max_open_positions", current["max_open_positions"], 0, 100),
                daily_loss_limit_pct=number(body, "daily_loss_limit_pct", current["daily_loss_limit_pct"], 0, 100))
            try:
                engine.start()
            except Exception as exc:
                raise BadRequest(f"Couldn't connect: {exc}")
            state["engine"] = engine
        return jsonify(engine.status())

    @app.post("/api/bot/stop")
    def stop_bot():
        with lock:
            engine = state["engine"]
            if engine and engine.running:
                engine.stop()
        return jsonify(engine.status() if engine else {"running": False})

    @app.post("/api/bot/ai")
    def update_ai():
        body = request.get_json(silent=True) or {}
        engine = state["engine"]
        if not engine:
            raise BadRequest("Start the bot first")
        if "min_score" in body:
            engine.min_score = number(body, "min_score", engine.min_score, 0, 100)
        if "ai_enabled" in body:
            engine.ai_enabled = bool(body["ai_enabled"])
        engine.log("info", f"AI filter {'on' if engine.ai_enabled else 'off'}, minimum score {engine.min_score:.0f}")
        return jsonify(engine.status())

    @app.get("/api/bot/status")
    def bot_status():
        engine = state["engine"]
        return jsonify(engine.status() if engine else {"running": False, "signals": [], "events": [],
                                                        "positions": [], "closed_trades": []})

    @app.get("/api/dashboard")
    def dashboard():
        try:
            return jsonify(build_dashboard(request.args.get("period", "3M"), request.args.get("strategy")))
        except ValueError as exc:
            raise BadRequest(str(exc))

    return app
