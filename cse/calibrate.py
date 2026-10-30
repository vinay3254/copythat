"""Calibrated evidence combiner and calibration metrics (S7)."""

from __future__ import annotations

import json
import math
from pathlib import Path

from cse.types import Evidence

FEATURES = ["relevance", "directness", "authority", "freshness"]


class Combiner:
    """Logistic model over Evidence.features() -> P(evidence supports the answer).

    The default weights are a hand prior used until `fit` runs on practice data.
    """

    def __init__(self, weights: list[float] | None = None, bias: float = -2.0) -> None:
        self.weights = list(weights) if weights is not None else [2.0, 2.5, 1.0, 1.0]
        self.bias = bias
        self.fitted = weights is not None

    def predict_features(self, x: list[float]) -> float:
        z = self.bias + sum(w * v for w, v in zip(self.weights, x))
        return 1 / (1 + math.exp(-z))

    def predict(self, ev: Evidence) -> float:
        return self.predict_features(ev.features())

    def fit(self, X: list[list[float]], y: list[int]) -> Combiner:
        from sklearn.linear_model import LogisticRegression

        if len(set(y)) < 2:
            return self  # nothing to learn from one class
        model = LogisticRegression().fit(X, y)
        self.weights = [float(w) for w in model.coef_[0]]
        self.bias = float(model.intercept_[0])
        self.fitted = True
        return self

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"weights": self.weights, "bias": self.bias, "features": FEATURES}))

    @classmethod
    def load(cls, path: Path) -> Combiner:
        data = json.loads(path.read_text())
        return cls(data["weights"], data["bias"])


def brier(p: list[float], y: list[int]) -> float:
    return sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(p) if p else 0.0


def ece(p: list[float], y: list[int], bins: int = 10) -> float:
    if not p:
        return 0.0
    total = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, pi in enumerate(p) if (lo <= pi < hi) or (b == bins - 1 and pi == 1.0)]
        if idx:
            conf = sum(p[i] for i in idx) / len(idx)
            acc = sum(y[i] for i in idx) / len(idx)
            total += len(idx) / len(p) * abs(conf - acc)
    return total


def reliability_plot(p: list[float], y: list[int], path: Path, title: str, bins: int = 10) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    xs, ys = [], []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, pi in enumerate(p) if (lo <= pi < hi) or (b == bins - 1 and pi == 1.0)]
        if idx:
            xs.append(sum(p[i] for i in idx) / len(idx))
            ys.append(sum(y[i] for i in idx) / len(idx))
    fig, ax = plt.subplots(figsize=(4, 4))
    ax.plot([0, 1], [0, 1], "--", color="grey", label="perfect")
    ax.plot(xs, ys, "o-", label="observed")
    ax.set(xlabel="predicted probability", ylabel="observed frequency", title=title, xlim=(0, 1), ylim=(0, 1))
    ax.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return path
