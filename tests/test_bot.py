"""Unit tests that run without MetaTrader 5 by swapping in a fake MetaTrader5 module."""
import json
import os
import sys
import types
from types import SimpleNamespace

import numpy
import pytest

fake_mt5 = sys.modules["MetaTrader5"]

import config  # noqa: E402
import mt5_interface  # noqa: E402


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


def test_market_order_uses_current_price(monkeypatch, sent_requests):
    monkeypatch.setattr(fake_mt5, "symbol_info_tick", lambda s: SimpleNamespace(ask=1.20001, bid=1.19999),
                        raising=False)
    mt5_interface.place_order("SELL", "EURUSD", 0.1, 1.5, 1.3, 1.1, "test")
    assert sent_requests[0]["price"] == 1.19999
    assert sent_requests[0]["action"] == fake_mt5.TRADE_ACTION_DEAL


def test_place_order_rounds_to_symbol_digits(sent_requests):
    mt5_interface.place_order("BUY_STOP", "EURUSD", 0.1, 1.123456789, 1.1, 1.2, "test")
    assert sent_requests[0]["price"] == 1.12346


def test_order_send_returning_none_is_a_failure(monkeypatch, sent_requests):
    monkeypatch.setattr(fake_mt5, "order_send", lambda r: None)
    assert mt5_interface.modify_position(1, "EURUSD", 1.1, 1.2) is False


# ---- settings ------------------------------------------------------------------
def test_settings_file_loads():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    settings = config.get_project_settings(os.path.join(root, "settings.json"))
    assert settings["symbols"]


def test_missing_settings_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        config.get_project_settings(str(tmp_path / "nope.json"))


def test_settings_missing_keys_raise(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"symbols": ["EURUSD"]}))
    with pytest.raises(ValueError):
        config.get_project_settings(str(path))


def test_env_credentials_override_settings(monkeypatch):
    monkeypatch.setenv("MT5_LOGIN", "123")
    monkeypatch.setenv("MT5_PASSWORD", "secret")
    creds = config.get_credentials({"username": "", "password": "", "server": "Demo"})
    assert creds["username"] == "123"
    assert creds["password"] == "secret"
    assert creds["server"] == "Demo"
