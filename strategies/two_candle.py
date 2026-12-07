"""The bot's original strategy: two candles of the same colour signal a breakout in that direction."""
from strategies.base import Strategy, Signal


class TwoCandleBreakout(Strategy):
    key = "two_candle"
    name = "Two-Candle Breakout"
    style = "Breakout"
    description = ("When two candles in a row close the same colour, place a stop order one pip beyond "
                   "the last candle's range, with a 2:1 take profit.")
    candles_needed = 2

    def __init__(self, reward_multiple=2.0):
        self.reward_multiple = reward_multiple

    def generate_signal(self, candles, pip_size):
        if len(candles) < 2:
            return None
        previous, last = candles.iloc[-2], candles.iloc[-1]
        previous_green = previous["close"] > previous["open"]
        last_green = last["close"] > last["open"]
        if previous_green != last_green:
            return None
        trade_high = last["high"] + pip_size
        trade_low = last["low"] - pip_size
        distance = trade_high - trade_low
        if last_green:
            return Signal("BUY", "BUY_STOP", entry=trade_high, stop_loss=trade_low,
                          take_profit=trade_high + distance * self.reward_multiple,
                          reason="Two green candles")
        return Signal("SELL", "SELL_STOP", entry=trade_low, stop_loss=trade_high,
                      take_profit=trade_low - distance * self.reward_multiple,
                      reason="Two red candles")
