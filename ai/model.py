"""Logistic-regression trade scorer.

The model estimates the probability that a signal reaches its take profit before its stop loss and
reports it as a 0-100 score, together with how much each feature pushed the score up or down.

Ships with hand-set starting weights (ai/default_model.json). Run `python -m ai.train` on your own
history to fit weights to your symbol and timeframe; the trained model is saved to ai/model.json and
is picked up automatically.
"""
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy

from ai.features import FEATURE_NAMES, FEATURE_LABELS, CANDLES_NEEDED, compute_features, to_vector

import paths

DEFAULT_MODEL_PATH = paths.resource("ai", "default_model.json")
TRAINED_MODEL_PATH = paths.user_file("ai", "model.json")


@dataclass
class ScoreResult:
    score: float                       # 0-100, estimated chance of hitting take profit
    approved: bool
    threshold: float
    contributions: list = field(default_factory=list)   # [{feature, label, value, impact}]
    features: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "score": round(self.score, 1),
            "approved": self.approved,
            "threshold": self.threshold,
            "contributions": self.contributions,
            "features": {k: round(v, 3) for k, v in self.features.items()},
        }


def _sigmoid(x):
    return 1 / (1 + numpy.exp(-numpy.clip(x, -30, 30)))


class TradeScorer:
    candles_needed = CANDLES_NEEDED

    def __init__(self, weights=None, bias=0.0, means=None, stds=None, info=None):
        size = len(FEATURE_NAMES)
        self.weights = numpy.array(weights if weights is not None else numpy.zeros(size), dtype=float)
        self.bias = float(bias)
        self.means = numpy.array(means if means is not None else numpy.zeros(size), dtype=float)
        self.stds = numpy.array(stds if stds is not None else numpy.ones(size), dtype=float)
        self.info = info or {}

    # ---- scoring ---------------------------------------------------------------------------
    def probability(self, vector):
        return float(_sigmoid(self._standardize(vector) @ self.weights + self.bias))

    def score(self, candles, signal, threshold=55.0):
        features = compute_features(candles, signal)
        vector = to_vector(features)
        standardized = self._standardize(vector)
        impacts = standardized * self.weights
        contributions = sorted(
            ({"feature": key, "label": FEATURE_LABELS[key], "value": round(features[key], 3),
              "impact": round(float(impact), 3)} for key, impact in zip(FEATURE_NAMES, impacts)),
            key=lambda item: -abs(item["impact"]))
        score = 100 * self.probability(vector)
        return ScoreResult(score=score, approved=score >= threshold, threshold=threshold,
                           contributions=contributions, features=features)

    def _standardize(self, matrix):
        return (matrix - self.means) / numpy.where(self.stds == 0, 1, self.stds)

    # ---- training --------------------------------------------------------------------------
    def fit(self, matrix, labels, learning_rate=0.1, epochs=3000, l2=0.01):
        matrix = numpy.asarray(matrix, dtype=float)
        labels = numpy.asarray(labels, dtype=float)
        self.means = matrix.mean(axis=0)
        self.stds = matrix.std(axis=0)
        x = self._standardize(matrix)
        weights = numpy.zeros(x.shape[1])
        base_rate = numpy.clip(labels.mean(), 1e-3, 1 - 1e-3)
        bias = numpy.log(base_rate / (1 - base_rate))
        for _ in range(epochs):
            error = _sigmoid(x @ weights + bias) - labels
            weights -= learning_rate * (x.T @ error / len(labels) + l2 * weights)
            bias -= learning_rate * error.mean()
        self.weights, self.bias = weights, float(bias)
        return self

    # ---- persistence -----------------------------------------------------------------------
    def to_dict(self):
        return {
            "features": FEATURE_NAMES,
            "weights": self.weights.round(6).tolist(),
            "bias": round(self.bias, 6),
            "means": self.means.round(6).tolist(),
            "stds": self.stds.round(6).tolist(),
            "info": self.info,
        }

    def save(self, path=TRAINED_MODEL_PATH):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.info.setdefault("saved_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            data = json.load(f)
        if data.get("features") != FEATURE_NAMES:
            raise ValueError(f"{path} was trained on different features; retrain with python -m ai.train")
        return cls(data["weights"], data["bias"], data["means"], data["stds"], data.get("info"))


def load_scorer():
    """Use the trained model if there is one, otherwise the built-in starting weights."""
    path = TRAINED_MODEL_PATH if os.path.exists(TRAINED_MODEL_PATH) else DEFAULT_MODEL_PATH
    return TradeScorer.load(path)
