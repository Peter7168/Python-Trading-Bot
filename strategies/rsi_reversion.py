"""Mean reversion: fade stretched moves when RSI comes back from oversold or overbought."""
import indicators
from strategies.base import Strategy, Signal


class RsiReversion(Strategy):
    key = "rsi_reversion"
    name = "RSI Reversion"
    style = "Mean reversion"
    description = ("Buys when RSI(14) climbs back above 30 and sells when it drops back below 70. "
                   "Stop 1.2 ATR away, target 2 ATR.")

    def __init__(self, period=14, oversold=30, overbought=70, stop_atr=1.2, target_atr=2.0):
        self.period, self.oversold, self.overbought = period, oversold, overbought
        self.stop_atr, self.target_atr = stop_atr, target_atr
        self.candles_needed = period * 4

    def generate_signal(self, candles, pip_size):
        if len(candles) < self.period + 2:
            return None
        strength = indicators.rsi(candles["close"], self.period)
        volatility = indicators.atr(candles).iloc[-1]
        price = candles["close"].iloc[-1]
        if strength.iloc[-2] < self.oversold <= strength.iloc[-1]:
            return Signal("BUY", "BUY", entry=price, stop_loss=price - volatility * self.stop_atr,
                          take_profit=price + volatility * self.target_atr, reason="RSI recovered from oversold")
        if strength.iloc[-2] > self.overbought >= strength.iloc[-1]:
            return Signal("SELL", "SELL", entry=price, stop_loss=price + volatility * self.stop_atr,
                          take_profit=price - volatility * self.target_atr, reason="RSI fell back from overbought")
        return None
