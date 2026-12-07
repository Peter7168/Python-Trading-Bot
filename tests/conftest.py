"""Shared test setup: a fake MetaTrader5 module so tests run without the MT5 terminal."""
import os
import sys
import types

import numpy
import pandas
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if "MetaTrader5" not in sys.modules:
    fake_mt5 = types.ModuleType("MetaTrader5")
    fake_mt5.POSITION_TYPE_BUY = 0
    fake_mt5.POSITION_TYPE_SELL = 1
    fake_mt5.ORDER_TYPE_BUY = 0
    fake_mt5.ORDER_TYPE_SELL = 1
    fake_mt5.ORDER_TYPE_BUY_STOP = 4
    fake_mt5.ORDER_TYPE_SELL_STOP = 5
    fake_mt5.TRADE_ACTION_DEAL = 1
    fake_mt5.TRADE_ACTION_PENDING = 5
    fake_mt5.TRADE_ACTION_SLTP = 6
    fake_mt5.TRADE_ACTION_REMOVE = 8
    fake_mt5.ORDER_FILLING_RETURN = 2
    fake_mt5.ORDER_FILLING_IOC = 1
    fake_mt5.ORDER_TIME_GTC = 0
    fake_mt5.TRADE_RETCODE_DONE = 10009
    for _name in ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]:
        setattr(fake_mt5, "TIMEFRAME_" + _name, _name)
    fake_mt5.last_error = lambda: (0, "fake")
    sys.modules["MetaTrader5"] = fake_mt5


def make_candles(closes, spread=0.05, start=1_700_000_000, step=1800):
    """Build a candle DataFrame from a list of closes (each candle opens at the previous close)."""
    closes = list(closes)
    opens = [closes[0]] + closes[:-1]
    return pandas.DataFrame({
        "time": [start + i * step for i in range(len(closes))],
        "open": opens,
        "high": [max(o, c) + spread for o, c in zip(opens, closes)],
        "low": [min(o, c) - spread for o, c in zip(opens, closes)],
        "close": closes,
    })


@pytest.fixture
def random_candles():
    rng = numpy.random.default_rng(7)
    closes = 150 + numpy.cumsum(rng.normal(0, 0.15, 600))
    return make_candles(closes)
