"""Turns a candle history plus a proposed trade into numbers the scoring model can learn from.

Every feature is direction-adjusted, so a positive value always means "supports this trade"
whether the signal is a buy or a sell.
"""
import numpy

import indicators

CANDLES_NEEDED = 100

FEATURES = [
    ("trend", "Trend alignment", "Distance from the 50 EMA in ATRs, in the trade's direction"),
    ("momentum", "Momentum", "Move over the last 10 candles in ATRs, in the trade's direction"),
    ("rsi_room", "RSI headroom", "How far RSI is from the overbought/oversold level the trade runs into"),
    ("volatility", "Volatility regime", "Short-term ATR compared with long-term ATR"),
    ("reward_risk", "Reward to risk", "Take-profit distance divided by stop-loss distance"),
    ("stop_atr", "Stop size", "Stop-loss distance in ATRs"),
    ("candle_push", "Last candle push", "How strongly the last candle closed in the trade's direction"),
    ("range_position", "Range position", "Where price sits in the last 20 candles' range, in the trade's direction"),
]
FEATURE_NAMES = [key for key, _, _ in FEATURES]
FEATURE_LABELS = {key: label for key, label, _ in FEATURES}


def compute_features(candles, signal):
    close = candles["close"]
    direction = 1.0 if signal.is_buy else -1.0
    volatility = indicators.atr(candles, 14).iloc[-1]
    long_volatility = indicators.atr(candles, 50).iloc[-1]
    if not volatility or numpy.isnan(volatility):
        volatility = float((candles["high"] - candles["low"]).mean()) or 1e-9
    last = candles.iloc[-1]
    price = last["close"]

    trend = (price - indicators.ema(close, 50).iloc[-1]) / volatility
    lookback = close.iloc[-11] if len(close) > 10 else close.iloc[0]
    momentum = (price - lookback) / volatility
    strength = indicators.rsi(close, 14).iloc[-1]
    rsi_room = (70 - strength) / 40 if signal.is_buy else (strength - 30) / 40
    regime = volatility / long_volatility - 1 if long_volatility else 0.0
    bar_range = last["high"] - last["low"]
    candle_push = (last["close"] - last["open"]) / bar_range if bar_range else 0.0
    recent = candles.iloc[-20:]
    low, high = recent["low"].min(), recent["high"].max()
    position = (price - low) / (high - low) if high > low else 0.5
    if not signal.is_buy:
        position = 1 - position

    values = {
        "trend": numpy.clip(direction * trend, -5, 5),
        "momentum": numpy.clip(direction * momentum, -5, 5),
        "rsi_room": numpy.clip(rsi_room, -2, 2),
        "volatility": numpy.clip(regime, -1, 3),
        "reward_risk": numpy.clip(signal.reward / signal.risk if signal.risk else 0, 0, 6),
        "stop_atr": numpy.clip(signal.risk / volatility, 0, 6),
        "candle_push": numpy.clip(direction * candle_push, -1, 1),
        "range_position": position,
    }
    return {key: float(numpy.nan_to_num(values[key])) for key in FEATURE_NAMES}


def to_vector(features):
    return numpy.array([features[key] for key in FEATURE_NAMES], dtype=float)
