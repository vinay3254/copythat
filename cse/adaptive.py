"""Adaptive source selection (X1) and feedback learning (X2).

Each source keeps a Beta(alpha, beta) count of how often it supplied evidence
that was actually used. Its mean is blended with Jev's P(useful); the prior's
weight grows with observations, n / (n + strength), so a new source is ranked
by Jev alone and a well-observed one leans on its track record.
"""

from __future__ import annotations

import json
from pathlib import Path


class SourcePriors:
    def __init__(self, strength: float = 10.0, counts: dict[str, list[float]] | None = None) -> None:
        self.strength = strength
        self.counts = counts or {}  # source -> [alpha, beta], starting at [1, 1]

    def _ab(self, source: str) -> list[float]:
        return self.counts.setdefault(source, [1.0, 1.0])

    def observations(self, source: str) -> float:
        a, b = self.counts.get(source, [1.0, 1.0])
        return a + b - 2

    def mean(self, source: str) -> float:
        a, b = self.counts.get(source, [1.0, 1.0])
        return a / (a + b)

    def blend(self, source: str, p_jev: float) -> float:
        n = self.observations(source)
        w = n / (n + self.strength)
        return round((1 - w) * p_jev + w * self.mean(source), 4)

    def update(self, source: str, useful: bool) -> None:
        ab = self._ab(source)
        ab[0 if useful else 1] += 1

    def feedback(self, searched: list[str], cited_sources: list[str], helpful: bool) -> None:
        """Helpful answer: cited sources were useful, searched-but-unused ones were not.
        Unhelpful answer: the sources it relied on were not useful."""
        for source in dict.fromkeys(searched):
            if helpful:
                self.update(source, source in cited_sources)
            elif source in cited_sources:
                self.update(source, False)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"strength": self.strength, "counts": self.counts}, indent=2))

    @classmethod
    def load(cls, path: Path) -> SourcePriors:
        if not path.exists():
            return cls()
        data = json.loads(path.read_text())
        return cls(data.get("strength", 10.0), data.get("counts", {}))
