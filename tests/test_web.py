import time

import pytest

from engine import PaperBroker
from web.app import create_app


@pytest.fixture
def client():
    app = create_app(paper_broker_factory=lambda timeframe: PaperBroker(timeframe=timeframe, seed=3, history=150))
    client = app.test_client()
    yield client
    client.post("/api/bot/stop")


def test_config_lists_strategies(client):
    data = client.get("/api/config").get_json()
    assert {s["key"] for s in data["strategies"]} >= {"two_candle", "ma_crossover"}
    assert "M30" in data["timeframes"]


def test_dashboard_has_comparison_for_every_strategy(client):
    data = client.get("/api/dashboard?period=1Y&strategy=rsi_reversion").get_json()
    assert data["sample_data"] is True
    assert data["selected"]["key"] == "rsi_reversion"
    assert len(data["comparison"]) == len(client.get("/api/config").get_json()["strategies"])
    assert data["selected"]["equity"]


def test_dashboard_rejects_bad_period(client):
    assert client.get("/api/dashboard?period=5Y").status_code == 400


def test_start_paper_bot_and_stop(client):
    response = client.post("/api/bot/start", json={"strategy": "two_candle", "broker": "paper",
                                                   "symbol": "USDJPY", "min_score": 40})
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["running"] is True
    assert client.post("/api/bot/start", json={"broker": "paper"}).status_code == 400   # already running
    time.sleep(0.3)
    status = client.get("/api/bot/status").get_json()
    assert status["account"]["balance"] > 0
    assert client.post("/api/bot/ai", json={"min_score": 70}).get_json()["min_score"] == 70
    assert client.post("/api/bot/stop").get_json()["running"] is False


def test_start_validates_input(client):
    assert client.post("/api/bot/start", json={"strategy": "nope"}).status_code == 400
    assert client.post("/api/bot/start", json={"broker": "paper", "min_score": 150}).status_code == 400


def test_mt5_without_package_gives_clear_error(client, monkeypatch):
    monkeypatch.setattr("web.app.mt5_package_available", lambda: False)
    response = client.post("/api/bot/start", json={"broker": "mt5"})
    assert response.status_code == 400 and "MetaTrader5" in response.get_json()["error"]


def test_mt5_login_from_ui_is_validated(client):
    response = client.post("/api/bot/start", json={"broker": "mt5", "mt5_login": "abc", "mt5_password": "x"})
    assert response.status_code == 400 and "account number" in response.get_json()["error"]


def test_mt5_login_from_ui_is_used(client, monkeypatch):
    seen = {}

    def fake_connect(self, symbols):
        seen.update(login=self.login, server=self.server)
        raise ConnectionError("terminal not running")

    monkeypatch.setattr("engine.brokers.MT5Broker.connect", fake_connect)
    response = client.post("/api/bot/start", json={"broker": "mt5", "mt5_login": "123456", "mt5_password": "pw",
                                                   "mt5_server": "Broker-Demo"})
    assert response.status_code == 400 and "terminal not running" in response.get_json()["error"]
    assert seen == {"login": "123456", "server": "Broker-Demo"}
