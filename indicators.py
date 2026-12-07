"""Technical indicators shared by the strategies and the AI trade scorer.

All functions take pandas Series / DataFrames with open, high, low, close columns and return pandas Series.
"""
import pandas


def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()


def sma(series, period):
    return series.rolling(period).mean()


def rsi(close, period=14):
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    result = 100 - 100 / (1 + rs)
    # No losses means maximum strength; no movement at all is neutral
    result = result.where(avg_loss > 0, 100.0)
    return result.where((avg_gain > 0) | (avg_loss > 0), 50.0)


def atr(candles, period=14):
    high, low, close = candles["high"], candles["low"], candles["close"]
    previous_close = close.shift(1)
    true_range = pandas.concat([
        high - low,
        (high - previous_close).abs(),
        (low - previous_close).abs(),
    ], axis=1).max(axis=1)
    return true_range.ewm(alpha=1 / period, adjust=False).mean()


def bollinger(close, period=20, deviations=2.0):
    middle = sma(close, period)
    std = close.rolling(period).std()
    return middle - deviations * std, middle, middle + deviations * std
