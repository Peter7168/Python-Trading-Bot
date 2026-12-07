import pytest

from backtest import run_backtest, summarize, _simulate
from strategies import STRATEGIES, get_strategy
from strategies.base import Signal
from tests.conftest import make_candles


def test_market_buy_hits_target():
    candles = make_candles([1.0, 1.0, 1.1, 1.3], spread=0.01)
    trade = _simulate(candles, 1, Signal("BUY", "BUY", 1.0, 0.9, 1.2), max_bars=10)
    assert trade.outcome == "win"
    assert trade.r_multiple == pytest.approx(2.0)


def test_stop_loss_wins_ties():
    candles = make_candles([1.0, 1.0, 1.0], spread=0.5)
    trade = _simulate(candles, 1, Signal("BUY", "BUY", 1.0, 0.9, 1.2), max_bars=10)
    assert trade.outcome == "loss" and trade.r_multiple == -1.0


def test_stop_order_not_triggered_is_unfilled():
    candles = make_candles([1.0, 1.0, 0.95], spread=0.01)
    trade = _simulate(candles, 1, Signal("BUY", "BUY_STOP", 1.1, 0.9, 1.5), max_bars=10)
    assert trade.outcome == "unfilled" and not trade.filled


def test_backtest_runs_for_every_strategy(random_candles):
    for key in STRATEGIES:
        stats = summarize(run_backtest(random_candles, get_strategy(key), pip_size=0.01))
        assert stats["signals"] > 0
        assert 0 <= stats["win_rate"] <= 1
