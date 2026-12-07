"""Bar-by-bar backtester.

Replays a strategy over historical candles and records what each signal would have done. Used to
compare strategies and to label past trades as wins or losses for training the AI trade scorer.

Rules (kept close to how the live bot trades):
- A signal is generated from completed candles only.
- Stop orders are only valid for the next candle (the live bot cancels pending orders every new candle).
- Market orders fill at the signal candle's close.
- If a candle touches both the stop loss and the take profit, the stop loss is assumed to hit first.
- Trades still open after max_bars candles are closed at that candle's close.
"""
from dataclasses import dataclass

import pandas


@dataclass
class BacktestTrade:
    index: int              # Index of the candle the signal was generated on
    time: object
    signal: object
    outcome: str            # "win", "loss", "timeout" or "unfilled"
    r_multiple: float       # Profit in units of risk (1R = the stop loss distance)
    bars_held: int

    @property
    def filled(self):
        return self.outcome != "unfilled"


def run_backtest(candles, strategy, pip_size, max_bars=48, warmup=None, step=1):
    candles = candles.reset_index(drop=True)
    warmup = max(warmup or 0, strategy.candles_needed)
    trades = []
    for index in range(warmup, len(candles) - 1, step):
        history = candles.iloc[max(0, index + 1 - max(warmup, 120)):index + 1]
        signal = strategy.generate_signal(history, pip_size)
        if signal is None or signal.risk <= 0:
            continue
        trades.append(_simulate(candles, index, signal, max_bars))
    return trades


def _simulate(candles, index, signal, max_bars):
    time = candles.at[index, "time"]
    next_bar = candles.iloc[index + 1]
    is_stop_order = signal.order_type.endswith("_STOP")
    if is_stop_order:
        triggered = next_bar["high"] >= signal.entry if signal.is_buy else next_bar["low"] <= signal.entry
        if not triggered:
            return BacktestTrade(index, time, signal, "unfilled", 0.0, 0)
        first_bar = index + 1
    else:
        first_bar = index + 1

    last_bar = min(len(candles) - 1, first_bar + max_bars - 1)
    for bar in range(first_bar, last_bar + 1):
        high, low = candles.at[bar, "high"], candles.at[bar, "low"]
        if signal.is_buy:
            hit_stop, hit_target = low <= signal.stop_loss, high >= signal.take_profit
        else:
            hit_stop, hit_target = high >= signal.stop_loss, low <= signal.take_profit
        if hit_stop:
            return BacktestTrade(index, time, signal, "loss", -1.0, bar - first_bar + 1)
        if hit_target:
            return BacktestTrade(index, time, signal, "win", signal.reward / signal.risk, bar - first_bar + 1)

    exit_price = candles.at[last_bar, "close"]
    move = exit_price - signal.entry if signal.is_buy else signal.entry - exit_price
    return BacktestTrade(index, time, signal, "timeout", move / signal.risk, last_bar - first_bar + 1)


def summarize(trades):
    filled = [t for t in trades if t.filled]
    wins = [t for t in filled if t.r_multiple > 0]
    gross_win = sum(t.r_multiple for t in wins)
    gross_loss = -sum(t.r_multiple for t in filled if t.r_multiple < 0)
    return {
        "signals": len(trades),
        "trades": len(filled),
        "win_rate": len(wins) / len(filled) if filled else 0.0,
        "total_r": sum(t.r_multiple for t in filled),
        "avg_r": sum(t.r_multiple for t in filled) / len(filled) if filled else 0.0,
        "profit_factor": gross_win / gross_loss if gross_loss else float("inf") if gross_win else 0.0,
    }


def candles_from_csv(path):
    """Load candles exported from MT5 (or any CSV with time, open, high, low, close columns)."""
    frame = pandas.read_csv(path)
    frame.columns = [c.strip().lower().strip("<>") for c in frame.columns]
    if "time" not in frame.columns and "date" in frame.columns:
        frame["time"] = frame["date"]
    return frame[["time", "open", "high", "low", "close"]]
