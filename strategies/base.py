"""Base classes every trading strategy builds on."""
from dataclasses import dataclass, asdict, field


@dataclass
class Signal:
    """A trade idea produced by a strategy, before the AI scorer and risk checks see it."""
    direction: str          # "BUY" or "SELL"
    order_type: str         # "BUY_STOP", "SELL_STOP", "BUY" (market) or "SELL" (market)
    entry: float
    stop_loss: float
    take_profit: float
    reason: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def is_buy(self):
        return self.direction == "BUY"

    @property
    def risk(self):
        return abs(self.entry - self.stop_loss)

    @property
    def reward(self):
        return abs(self.take_profit - self.entry)

    def to_dict(self):
        return asdict(self)


class Strategy:
    """Subclass this and implement generate_signal to add a strategy.

    generate_signal receives a DataFrame of *completed* candles (oldest first) with the columns
    time, open, high, low, close and returns a Signal or None.
    """
    key = "base"
    name = "Base strategy"
    description = ""
    style = ""                  # Short label shown in the UI, e.g. "Breakout"
    candles_needed = 2          # How many completed candles generate_signal needs

    def generate_signal(self, candles, pip_size):
        raise NotImplementedError

    def info(self):
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "style": self.style,
            "candles_needed": self.candles_needed,
        }
