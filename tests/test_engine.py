from types import SimpleNamespace

import pytest

from ai import TradeScorer
from engine import TradingEngine, PaperBroker
from engine.risk import BUY, SELL, trailing_stop_update
from strategies.base import Signal, Strategy


def position(type_, sl, tp, price):
    return SimpleNamespace(type=type_, sl=sl, tp=tp, price_current=price, ticket=42, symbol="EURUSD")


def test_trailing_stop_moves_up_for_buy():
    assert trailing_stop_update(position(BUY, 1.0, 1.5, 1.2), 10, 0.01) == pytest.approx((1.1, 1.6))


def test_trailing_stop_never_moves_back_for_buy():
    assert trailing_stop_update(position(BUY, 1.15, 1.5, 1.2), 10, 0.01) is None


def test_trailing_stop_moves_down_for_sell():
    assert trailing_stop_update(position(SELL, 1.4, 0.9, 1.2), 10, 0.01) == pytest.approx((1.3, 0.8))


def test_trailing_stop_skips_positions_without_sl():
    assert trailing_stop_update(position(BUY, 0, 1.5, 1.2), 10, 0.01) is None


class AlwaysBuy(Strategy):
    key, name = "always_buy", "Always buy"

    def generate_signal(self, candles, pip_size):
        price = candles["close"].iloc[-1]
        return Signal("BUY", "BUY", price, price - 0.5, price + 1.0, reason="test")


def make_engine(bias, ai_enabled=True):
    broker = PaperBroker(seed=1, history=150)
    scorer = TradeScorer(bias=bias)   # zero weights, so the score is just sigmoid(bias)
    engine = TradingEngine(broker, AlwaysBuy(), scorer, "TEST", "M30", 0.01, ai_enabled=ai_enabled, min_score=55)
    broker.connect(["TEST"])
    engine.started_at = "now"
    return engine, broker


def test_engine_takes_signal_when_ai_approves():
    engine, broker = make_engine(bias=2.0)       # score about 88
    engine.run_once()
    record = engine.signals[0]
    assert record["decision"] == "taken" and record["order"]["ok"]
    assert len(broker.get_positions("TEST")) == 1


def test_engine_skips_signal_when_ai_score_is_low():
    engine, broker = make_engine(bias=-2.0)      # score about 12
    engine.run_once()
    assert engine.signals[0]["decision"] == "skipped"
    assert broker.get_positions("TEST") == []
    assert engine.stats == {"signals": 1, "approved": 0, "rejected": 1, "orders": 0}


def test_engine_without_ai_takes_every_signal():
    engine, broker = make_engine(bias=-2.0, ai_enabled=False)
    engine.run_once()
    assert engine.signals[0]["decision"] == "taken" and engine.signals[0]["ai"] is None


def test_engine_only_trades_once_per_candle():
    engine, _ = make_engine(bias=2.0)
    engine.run_once()
    engine.run_once()
    assert engine.stats["signals"] == 1


def test_paper_broker_closes_at_take_profit():
    broker = PaperBroker(seed=2, history=50)
    broker.connect(["TEST"])
    price = broker.markets["TEST"].price
    broker.place_order(Signal("BUY", "BUY", price, price - 100, price + 0.0001), "TEST", 1, "t")
    broker._check_orders("TEST", price + 0.001)
    assert broker.positions == {} and broker.closed[0]["reason"] == "Take profit"


def test_status_is_serializable():
    import json
    engine, _ = make_engine(bias=2.0)
    engine.run_once()
    json.dumps(engine.status())


def test_trailing_stop_ignores_moves_smaller_than_min_step():
    assert trailing_stop_update(position(BUY, 1.0, 1.5, 1.105), 10, 0.01, min_step=0.01) is None
    assert trailing_stop_update(position(BUY, 1.0, 1.5, 1.12), 10, 0.01, min_step=0.01) is not None
