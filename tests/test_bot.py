"""Unit tests that run without MetaTrader 5 by swapping in a fake MetaTrader5 module."""
import json
import os
import sys
import types
from types import SimpleNamespace

import numpy
import pandas
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---- Fake MetaTrader5 module -------------------------------------------------
fake_mt5 = types.ModuleType("MetaTrader5")
fake_mt5.POSITION_TYPE_BUY = 0
fake_mt5.POSITION_TYPE_SELL = 1
fake_mt5.ORDER_TYPE_BUY_STOP = 4
fake_mt5.ORDER_TYPE_SELL_STOP = 5
fake_mt5.TRADE_ACTION_PENDING = 5
fake_mt5.TRADE_ACTION_REMOVE = 8
fake_mt5.TRADE_ACTION_SLTP = 6
fake_mt5.ORDER_FILLING_RETURN = 2
fake_mt5.ORDER_TIME_GTC = 0
fake_mt5.TRADE_RETCODE_DONE = 10009
for _name in ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]:
    setattr(fake_mt5, "TIMEFRAME_" + _name, _name)
fake_mt5.last_error = lambda: (0, "fake")
sys.modules["MetaTrader5"] = fake_mt5

import main  # noqa: E402
import mt5_interface  # noqa: E402
import strategy  # noqa: E402


@pytest.fixture
def sent_requests(monkeypatch):
    requests = []

    def order_send(request):
        requests.append(request)
        return SimpleNamespace(retcode=10009)

    monkeypatch.setattr(fake_mt5, "order_send", order_send, raising=False)
    monkeypatch.setattr(fake_mt5, "symbol_info", lambda s: SimpleNamespace(digits=5), raising=False)
    return requests


def make_rates(candles):
    dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8")]
    return numpy.array(candles, dtype=dtype)


# ---- mt5_interface -------------------------------------------------------------
def test_query_historic_data_uses_given_symbol_and_count(monkeypatch):
    calls = []

    def copy_rates_from_pos(symbol, timeframe, start, count):
        calls.append((symbol, timeframe, start, count))
        return make_rates([(1, 1.0, 1.1, 0.9, 1.05)])

    monkeypatch.setattr(fake_mt5, "copy_rates_from_pos", copy_rates_from_pos, raising=False)
    mt5_interface.query_historic_data("USDJPY.a", "M30", 2)
    assert calls == [("USDJPY.a", "M30", 0, 2)]


def test_query_historic_data_rejects_unknown_timeframe():
    with pytest.raises(ValueError):
        mt5_interface.query_historic_data("USDJPY.a", "M7", 2)


def test_place_order_rounds_to_symbol_digits(sent_requests):
    mt5_interface.place_order("BUY_STOP", "EURUSD", 0.1, 1.123456789, 1.1, 1.2, "test")
    assert sent_requests[0]["price"] == 1.12346


def test_order_send_returning_none_is_a_failure(monkeypatch, sent_requests):
    monkeypatch.setattr(fake_mt5, "order_send", lambda r: None)
    assert mt5_interface.modify_position(1, "EURUSD", 1.1, 1.2) is False


# ---- strategy ------------------------------------------------------------------
def candles(colour_a, colour_b):
    def row(colour):
        return {"RedOrGreen": colour}
    return pandas.DataFrame([row(colour_a), row(colour_b)])


@pytest.mark.parametrize("a,b,expected", [
    ("Green", "Green", "Green"),
    ("Red", "Red", "Red"),
    ("Green", "Red", "DoNothing"),
    ("Red", "Green", "DoNothing"),
])
def test_make_decision(a, b, expected):
    assert strategy.make_decision(candles(a, b)) == expected


def test_green_decision_places_buy_stop(sent_requests):
    df = pandas.DataFrame([
        {"trade_high": 1.2, "trade_low": 1.0, "pip_distance": 20},
        {"trade_high": 1.3, "trade_low": 1.1, "pip_distance": 20},
    ])
    strategy.create_new_order("Green", df, pip_size=0.01, symbol="EURUSD", volume=0.5)
    request = sent_requests[0]
    assert request["type"] == fake_mt5.ORDER_TYPE_BUY_STOP
    assert request["volume"] == 0.5
    assert request["price"] == 1.3
    assert request["sl"] == 1.1
    assert request["tp"] == pytest.approx(1.7)


def position(type_, sl, tp, price):
    return SimpleNamespace(type=type_, sl=sl, tp=tp, price_current=price, ticket=42, symbol="EURUSD")


def test_trailing_stop_moves_up_for_buy(sent_requests):
    strategy.update_trailing_stop(position(0, sl=1.0, tp=1.5, price=1.2), trailing_stop_pips=10, pip_size=0.01)
    assert sent_requests[0]["sl"] == pytest.approx(1.1)
    assert sent_requests[0]["tp"] == pytest.approx(1.6)


def test_trailing_stop_never_moves_back_for_buy(sent_requests):
    strategy.update_trailing_stop(position(0, sl=1.15, tp=1.5, price=1.2), trailing_stop_pips=10, pip_size=0.01)
    assert sent_requests == []


def test_trailing_stop_moves_down_for_sell(sent_requests):
    strategy.update_trailing_stop(position(1, sl=1.4, tp=0.9, price=1.2), trailing_stop_pips=10, pip_size=0.01)
    assert sent_requests[0]["sl"] == pytest.approx(1.3)
    assert sent_requests[0]["tp"] == pytest.approx(0.8)


def test_trailing_stop_skips_positions_without_sl(sent_requests):
    strategy.update_trailing_stop(position(0, sl=0, tp=1.5, price=1.2), trailing_stop_pips=10, pip_size=0.01)
    assert sent_requests == []


# ---- settings ------------------------------------------------------------------
def test_settings_file_loads():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    settings = main.get_project_settings(os.path.join(root, "settings.json"))
    assert settings["symbols"]


def test_missing_settings_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        main.get_project_settings(str(tmp_path / "nope.json"))


def test_settings_missing_keys_raise(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"symbols": ["EURUSD"]}))
    with pytest.raises(ValueError):
        main.get_project_settings(str(path))


def test_env_credentials_override_settings(monkeypatch):
    monkeypatch.setenv("MT5_LOGIN", "123")
    monkeypatch.setenv("MT5_PASSWORD", "secret")
    creds = main.get_credentials({"username": "", "password": "", "server": "Demo"})
    assert creds["username"] == "123"
    assert creds["password"] == "secret"
    assert creds["server"] == "Demo"
