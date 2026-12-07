import numpy
import pytest

from ai import TradeScorer, load_scorer
from ai.features import FEATURE_NAMES, compute_features
from ai.train import train, auc
from strategies.base import Signal


def buy_signal(candles):
    price = candles["close"].iloc[-1]
    return Signal("BUY", "BUY", price, price - 0.3, price + 0.6)


def test_features_are_finite(random_candles):
    features = compute_features(random_candles.iloc[-100:], buy_signal(random_candles))
    assert list(features) == FEATURE_NAMES
    assert all(numpy.isfinite(v) for v in features.values())


def test_default_scorer_scores_between_0_and_100(random_candles):
    result = load_scorer().score(random_candles.iloc[-100:], buy_signal(random_candles), threshold=55)
    assert 0 <= result.score <= 100
    assert result.approved == (result.score >= 55)
    assert {c["feature"] for c in result.contributions} == set(FEATURE_NAMES)


def test_sell_features_mirror_buy_features(random_candles):
    candles = random_candles.iloc[-100:]
    price = candles["close"].iloc[-1]
    buy = compute_features(candles, Signal("BUY", "BUY", price, price - 0.3, price + 0.6))
    sell = compute_features(candles, Signal("SELL", "SELL", price, price + 0.3, price - 0.6))
    assert buy["trend"] == pytest.approx(-sell["trend"])
    assert buy["range_position"] == pytest.approx(1 - sell["range_position"])


def test_fit_learns_a_separable_pattern():
    rng = numpy.random.default_rng(1)
    x = rng.normal(size=(400, len(FEATURE_NAMES)))
    y = (x[:, 0] + 0.5 * x[:, 2] > 0).astype(int)
    model = TradeScorer().fit(x, y)
    predictions = numpy.array([model.probability(row) for row in x]) >= 0.5
    assert (predictions == y).mean() > 0.9
    assert model.weights[0] > 0


def test_save_and_load_roundtrip(tmp_path):
    model = TradeScorer(weights=numpy.arange(len(FEATURE_NAMES)) / 10, bias=0.3)
    path = tmp_path / "model.json"
    model.save(path)
    loaded = TradeScorer.load(path)
    assert numpy.allclose(loaded.weights, model.weights) and loaded.bias == pytest.approx(0.3)


def test_training_pipeline_runs(random_candles):
    model, report = train(random_candles, pip_size=0.01, source="test")
    assert report["trades"] >= 50
    assert 0 <= report["test_accuracy"] <= 1
    assert model.info["source"] == "test"


def test_auc_perfect_and_random():
    assert auc(numpy.array([0, 0, 1, 1]), numpy.array([1, 2, 3, 4])) == 1.0
    assert auc(numpy.array([0, 1, 0, 1]), numpy.array([1, 1, 1, 1])) == pytest.approx(0.5)
