"""Sample performance data for the dashboard.

PLACEHOLDER: this generates believable but made-up trade history for each strategy so the dashboard
has something to show. Replace build_dashboard with real data (MT5 deal history, or backtests from
backtest.py) when it is available. The UI labels everything from here as sample data.
"""
from datetime import date, timedelta
import zlib

import numpy

from strategies import STRATEGIES, get_strategy

STARTING_BALANCE = 10_000.0
HISTORY_DAYS = 3 * 365
PERIODS = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 3 * 365}

# Trades per day, win probability, reward-to-risk and dollars risked per trade for each strategy
PROFILES = {
    "two_candle": (3.0, 0.37, 2.0, 40),
    "ma_crossover": (1.1, 0.36, 2.0, 60),
    "rsi_reversion": (1.8, 0.42, 1.67, 45),
    "bollinger_breakout": (1.4, 0.335, 2.0, 50),
}
DEFAULT_PROFILE = (1.5, 0.36, 2.0, 40)


def _business_days(end, count):
    days, current = [], end
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current -= timedelta(days=1)
    return days[::-1]


def _history(key, end):
    """Daily trade counts, wins and P&L for one strategy over the full sample history."""
    trades_per_day, win_rate, reward, risk = PROFILES.get(key, DEFAULT_PROFILE)
    rng = numpy.random.default_rng(zlib.crc32(key.encode()))
    days = _business_days(end, int(HISTORY_DAYS * 5 / 7))
    # Market regimes: each month the strategy's edge drifts up or down a little
    month_edge = {}
    trades, wins, pnl = [], [], []
    for day in days:
        month = (day.year, day.month)
        if month not in month_edge:
            month_edge[month] = rng.normal(0, 0.06)
        p = float(numpy.clip(win_rate + month_edge[month], 0.05, 0.95))
        n = int(rng.poisson(trades_per_day))
        won = int(rng.binomial(n, p)) if n else 0
        slippage = rng.normal(0, 0.08, n).sum() if n else 0.0
        trades.append(n)
        wins.append(won)
        pnl.append(round(risk * (won * reward - (n - won) + slippage), 2))
    return days, numpy.array(trades), numpy.array(wins), numpy.array(pnl)


def _stats(trades, wins, pnl, start_balance):
    equity = start_balance + numpy.cumsum(pnl)
    peaks = numpy.maximum.accumulate(numpy.concatenate([[start_balance], equity]))[1:]
    drawdown = float(((equity - peaks) / peaks).min()) if len(equity) else 0.0
    total_trades = int(trades.sum())
    losses = total_trades - int(wins.sum())
    gross_win = float(pnl[pnl > 0].sum())
    gross_loss = float(-pnl[pnl < 0].sum())
    daily_returns = pnl / numpy.concatenate([[start_balance], equity[:-1]])
    sharpe = float(daily_returns.mean() / daily_returns.std() * numpy.sqrt(252)) if daily_returns.std() else 0.0
    return {
        "net_pnl": round(float(pnl.sum()), 2),
        "return_pct": round(float(pnl.sum()) / start_balance * 100, 2),
        "win_rate": round(float(wins.sum()) / total_trades * 100, 1) if total_trades else 0.0,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "max_drawdown_pct": round(drawdown * 100, 2),
        "trades": total_trades,
        "wins": int(wins.sum()),
        "losses": losses,
        "trades_per_day": round(total_trades / len(trades), 1) if len(trades) else 0.0,
        "sharpe": round(sharpe, 2),
        "best_day": round(float(pnl.max()), 2) if len(pnl) else 0.0,
        "worst_day": round(float(pnl.min()), 2) if len(pnl) else 0.0,
    }


def build_dashboard(period="3M", strategy_key=None, end=None):
    if period not in PERIODS:
        raise ValueError(f"Period must be one of {', '.join(PERIODS)}")
    end = end or date.today()
    start = end - timedelta(days=PERIODS[period])
    strategy_key = strategy_key if strategy_key in STRATEGIES else next(iter(STRATEGIES))

    comparison = []
    selected = None
    for key in STRATEGIES:
        days, trades, wins, pnl = _history(key, end)
        before = numpy.array([d < start for d in days])
        balance_at_start = STARTING_BALANCE + float(pnl[before].sum())
        mask = ~before
        period_days = [d for d, keep in zip(days, mask) if keep]
        t, w, p = trades[mask], wins[mask], pnl[mask]
        equity = balance_at_start + numpy.cumsum(p)
        stats = _stats(t, w, p, balance_at_start)
        info = get_strategy(key).info()
        comparison.append({
            "key": key, "name": info["name"], "style": info["style"], **stats,
            "series": [{"date": d.isoformat(), "return_pct": round((e / balance_at_start - 1) * 100, 2)}
                       for d, e in zip(period_days, equity)],
        })
        if key == strategy_key:
            recent = slice(-min(len(period_days), 60), None)
            monthly = {}
            for d, value in zip(period_days, p):
                monthly[d.strftime("%Y-%m")] = monthly.get(d.strftime("%Y-%m"), 0.0) + float(value)
            selected = {
                "key": key, "name": info["name"], "kpis": stats,
                "balance": round(float(equity[-1]), 2) if len(equity) else balance_at_start,
                "equity": [{"date": d.isoformat(), "equity": round(float(e), 2)} for d, e in zip(period_days, equity)],
                "daily": [{"date": d.isoformat(), "trades": int(n), "wins": int(k), "losses": int(n - k),
                           "pnl": float(v)} for d, n, k, v in zip(period_days[recent], t[recent], w[recent], p[recent])],
                "monthly": [{"month": m, "pnl": round(v, 2)} for m, v in monthly.items()],
            }
    comparison.sort(key=lambda row: -row["return_pct"])
    return {
        "sample_data": True,
        "period": period,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "starting_balance": STARTING_BALANCE,
        "selected": selected,
        "comparison": comparison,
    }
