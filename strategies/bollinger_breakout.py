"""Volatility breakout: trade a close outside the Bollinger Bands with a stop order beyond the candle."""
import indicators
from strategies.base import Strategy, Signal


class BollingerBreakout(Strategy):
    key = "bollinger_breakout"
    name = "Bollinger Breakout"
    style = "Volatility"
    description = ("When a candle closes outside the 20-period, 2-deviation Bollinger Bands, place a stop "
                   "order beyond that candle. Stop at the middle band, target 2x the risk.")

    def __init__(self, period=20, deviations=2.0, reward_multiple=2.0):
        self.period, self.deviations, self.reward_multiple = period, deviations, reward_multiple
        self.candles_needed = period * 3

    def generate_signal(self, candles, pip_size):
        if len(candles) < self.period + 1:
            return None
        lower, middle, upper = indicators.bollinger(candles["close"], self.period, self.deviations)
        last = candles.iloc[-1]
        if last["close"] > upper.iloc[-1]:
            entry = last["high"] + pip_size
            stop = min(middle.iloc[-1], last["low"])
            return Signal("BUY", "BUY_STOP", entry=entry, stop_loss=stop,
                          take_profit=entry + (entry - stop) * self.reward_multiple, reason="Close above upper band")
        if last["close"] < lower.iloc[-1]:
            entry = last["low"] - pip_size
            stop = max(middle.iloc[-1], last["high"])
            return Signal("SELL", "SELL_STOP", entry=entry, stop_loss=stop,
                          take_profit=entry - (stop - entry) * self.reward_multiple, reason="Close below lower band")
        return None
