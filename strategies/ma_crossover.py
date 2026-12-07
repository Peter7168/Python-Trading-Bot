"""Trend following: trade when the fast EMA crosses the slow EMA."""
import indicators
from strategies.base import Strategy, Signal


class MovingAverageCrossover(Strategy):
    key = "ma_crossover"
    name = "EMA Crossover"
    style = "Trend"
    description = ("Buys when the 9 EMA crosses above the 21 EMA and sells on the opposite cross. "
                   "Stop 1.5 ATR away, target 3 ATR.")

    def __init__(self, fast=9, slow=21, stop_atr=1.5, target_atr=3.0):
        self.fast, self.slow = fast, slow
        self.stop_atr, self.target_atr = stop_atr, target_atr
        self.candles_needed = slow * 3

    def generate_signal(self, candles, pip_size):
        if len(candles) < self.slow + 2:
            return None
        close = candles["close"]
        fast, slow = indicators.ema(close, self.fast), indicators.ema(close, self.slow)
        volatility = indicators.atr(candles).iloc[-1]
        crossed_up = fast.iloc[-2] <= slow.iloc[-2] and fast.iloc[-1] > slow.iloc[-1]
        crossed_down = fast.iloc[-2] >= slow.iloc[-2] and fast.iloc[-1] < slow.iloc[-1]
        price = close.iloc[-1]
        if crossed_up:
            return Signal("BUY", "BUY", entry=price, stop_loss=price - volatility * self.stop_atr,
                          take_profit=price + volatility * self.target_atr, reason="Fast EMA crossed above slow EMA")
        if crossed_down:
            return Signal("SELL", "SELL", entry=price, stop_loss=price + volatility * self.stop_atr,
                          take_profit=price - volatility * self.target_atr, reason="Fast EMA crossed below slow EMA")
        return None
