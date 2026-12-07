"""Strategy registry. To add a strategy, write a Strategy subclass and add it to STRATEGIES."""
from strategies.base import Signal, Strategy
from strategies.two_candle import TwoCandleBreakout
from strategies.ma_crossover import MovingAverageCrossover
from strategies.rsi_reversion import RsiReversion
from strategies.bollinger_breakout import BollingerBreakout

STRATEGIES = {cls.key: cls for cls in [TwoCandleBreakout, MovingAverageCrossover, RsiReversion, BollingerBreakout]}


def get_strategy(key):
    if key not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{key}'. Choose from: {', '.join(STRATEGIES)}")
    return STRATEGIES[key]()


def list_strategies():
    return [cls().info() for cls in STRATEGIES.values()]
