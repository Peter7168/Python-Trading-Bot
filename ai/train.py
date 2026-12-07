"""Train the AI trade scorer on historical candles.

    python -m ai.train --csv EURUSD_M30.csv --pip-size 0.0001
    python -m ai.train --mt5 --symbol USDJPY.a --timeframe M30 --bars 20000

Every strategy is backtested over the history, each filled trade is labelled win (take profit hit or
closed in profit) or loss, and a logistic-regression model learns which market conditions separate
the two. The last 20% of the history is held out to show how the model does on data it has not seen.
"""
import argparse
import json

import numpy
import pandas

from ai.features import compute_features, to_vector, CANDLES_NEEDED
from ai.model import TradeScorer, TRAINED_MODEL_PATH
from backtest import run_backtest, candles_from_csv
from strategies import STRATEGIES, get_strategy


def build_dataset(candles, pip_size, strategy_keys=None, max_bars=48):
    rows, labels, order = [], [], []
    for key in strategy_keys or STRATEGIES:
        strategy = get_strategy(key)
        for trade in run_backtest(candles, strategy, pip_size, max_bars=max_bars, warmup=CANDLES_NEEDED):
            if not trade.filled:
                continue
            history = candles.iloc[trade.index + 1 - CANDLES_NEEDED:trade.index + 1]
            rows.append(to_vector(compute_features(history, trade.signal)))
            labels.append(1 if trade.r_multiple > 0 else 0)
            order.append(trade.index)
    sort = numpy.argsort(order, kind="stable")
    return numpy.array(rows)[sort], numpy.array(labels)[sort]


def auc(labels, scores):
    positives, negatives = scores[labels == 1], scores[labels == 0]
    if len(positives) == 0 or len(negatives) == 0:
        return float("nan")
    ranks = pandas.Series(numpy.concatenate([positives, negatives])).rank().to_numpy()  # ties share a rank
    return float((ranks[:len(positives)].sum() - len(positives) * (len(positives) + 1) / 2)
                 / (len(positives) * len(negatives)))


def train(candles, pip_size, threshold=55.0, holdout=0.2, strategy_keys=None, source=""):
    matrix, labels = build_dataset(candles, pip_size, strategy_keys)
    if len(labels) < 50:
        raise ValueError(f"Only {len(labels)} trades found; use more history to train a useful model")
    split = int(len(labels) * (1 - holdout))
    model = TradeScorer().fit(matrix[:split], labels[:split])
    test_x, test_y = matrix[split:], labels[split:]
    scores = numpy.array([100 * model.probability(row) for row in test_x])
    approved = scores >= threshold
    report = {
        "trades": int(len(labels)),
        "test_trades": int(len(test_y)),
        "test_accuracy": float(((scores >= 50) == test_y).mean()),
        "test_auc": auc(test_y, scores),
        "win_rate_all": float(test_y.mean()),
        "win_rate_approved": float(test_y[approved].mean()) if approved.any() else None,
        "approved_share": float(approved.mean()),
        "threshold": threshold,
    }
    # Refit on everything before saving so the live model uses all the history
    final = TradeScorer().fit(matrix, labels)
    final.info = {"source": source or "trained", "report": report}
    return final, report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", help="CSV with time, open, high, low, close columns")
    parser.add_argument("--mt5", action="store_true", help="Download history from MetaTrader 5")
    parser.add_argument("--symbol", default="USDJPY.a")
    parser.add_argument("--timeframe", default="M30")
    parser.add_argument("--bars", type=int, default=20000)
    parser.add_argument("--pip-size", type=float, default=0.01)
    parser.add_argument("--threshold", type=float, default=55.0)
    parser.add_argument("--strategies", nargs="*", help="Only train on these strategy keys")
    parser.add_argument("--output", default=TRAINED_MODEL_PATH)
    args = parser.parse_args()

    if args.csv:
        candles, source = candles_from_csv(args.csv), args.csv
    elif args.mt5:
        from engine.brokers import MT5Broker
        broker = MT5Broker.from_environment()
        broker.connect([args.symbol])
        candles, source = broker.get_candles(args.symbol, args.timeframe, args.bars), f"MT5 {args.symbol} {args.timeframe}"
        broker.shutdown()
    else:
        parser.error("give --csv FILE or --mt5")

    model, report = train(candles, args.pip_size, args.threshold, strategy_keys=args.strategies, source=source)
    model.save(args.output)
    print(json.dumps(report, indent=2))
    print(f"Saved model to {args.output}")


if __name__ == "__main__":
    main()
