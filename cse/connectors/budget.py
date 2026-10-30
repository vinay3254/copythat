"""Budget enforcement for retrieval calls (R3).

Only `search` counts. Discovery (`sources`) is free. The unit is configurable
because organizers define the budget: calls, tokens, or both.
"""

from __future__ import annotations

from cse.connectors.base import Connector
from cse.trace import Trace
from cse.types import Record, Source


class BudgetExceeded(Exception):
    pass


def record_tokens(record: Record) -> int:
    return len(record.text) // 4


class BudgetedConnector:
    def __init__(
        self,
        inner: Connector,
        limit: int,
        unit: str = "calls",
        token_limit: int | None = None,
        trace: Trace | None = None,
    ) -> None:
        if unit not in ("calls", "tokens", "both"):
            raise ValueError(f"unknown budget unit: {unit}")
        self.inner = inner
        self.limit = limit
        self.unit = unit
        self.token_limit = token_limit
        self.trace = trace
        self.calls = 0
        self.tokens = 0

    @property
    def exhausted(self) -> bool:
        calls_out = self.unit in ("calls", "both") and self.calls >= self.limit
        tokens_out = (
            self.unit in ("tokens", "both")
            and self.token_limit is not None
            and self.tokens >= self.token_limit
        )
        return calls_out or tokens_out

    def sources(self) -> list[Source]:
        return self.inner.sources()

    def search(self, source: str, query: str, k: int) -> list[Record]:
        if self.exhausted:
            raise BudgetExceeded(f"budget spent: {self.calls} calls, {self.tokens} tokens")
        from cse.mcp_sources import TRACE
        token = TRACE.set(self.trace)
        try:
            records = self.inner.search(source, query, k)
        finally:
            TRACE.reset(token)
        self.calls += 1
        kept: list[Record] = []
        for r in records:
            cost = record_tokens(r)
            if (
                self.unit in ("tokens", "both")
                and self.token_limit is not None
                and self.tokens + cost > self.token_limit
            ):
                break
            self.tokens += cost
            kept.append(r)
        if self.trace is not None:
            self.trace.add(
                "retrieve",
                source=source,
                query=query,
                k=k,
                returned=[r.id for r in kept],
                calls=self.calls,
                tokens=self.tokens,
            )
        return kept
