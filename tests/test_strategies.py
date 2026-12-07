import pytest

import indicators
from strategies import STRATEGIES, get_strategy, list_strategies
from tests.conftest import make_candles


def test_registry_lists_every_strategy():
    keys = [s["key"] for s in list_strategies()]
    assert keys == list(STRATEGIES)
    assert all(s["name"] and s["description"] for s in list_strategies())


def test_unknown_strategy_raises():
    with pytest.raises(ValueError):
        get_strategy("nope")


def test_two_candle_buy_signal():
    signal = get_strategy("two_candle").generate_signal(make_candles([1.0, 1.1, 1.2]), pip_size=0.01)
    assert signal.direction == "BUY" and signal.order_type == "BUY_STOP"
    assert signal.entry == pytest.approx(1.2 + 0.05 + 0.01)
    assert signal.stop_loss == pytest.approx(1.1 - 0.05 - 0.01)
    assert signal.reward == pytest.approx(2 * signal.risk)


def test_two_candle_mixed_colours_do_nothing():
    assert get_strategy("two_candle").generate_signal(make_candles([1.0, 1.2, 1.1]), 0.01) is None


def test_ema_crossover_buy():
    closes = [10 - i * 0.05 for i in range(60)] + [8 + i * 0.4 for i in range(1, 8)]
    candles = make_candles(closes)
    strategy = get_strategy("ma_crossover")
    signals = [strategy.generate_signal(candles.iloc[:n], 0.01) for n in range(30, len(candles) + 1)]
    buys = [s for s in signals if s and s.direction == "BUY"]
    assert buys and buys[0].stop_loss < buys[0].entry < buys[0].take_profit


def test_every_strategy_produces_consistent_signals(random_candles):
    for key in STRATEGIES:
        strategy = get_strategy(key)
        found = 0
        for n in range(strategy.candles_needed, len(random_candles)):
            signal = strategy.generate_signal(random_candles.iloc[:n], 0.01)
            if signal:
                found += 1
                if signal.is_buy:
                    assert signal.stop_loss < signal.entry < signal.take_profit
                else:
                    assert signal.take_profit < signal.entry < signal.stop_loss
        assert found > 0, key


def test_rsi_bounds(random_candles):
    values = indicators.rsi(random_candles["close"]).dropna()
    assert values.between(0, 100).all()
