"""Shared data types for sources, records, evidence, and results."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class Source(BaseModel):
    """A context source the engine can query. Metadata feeds source ranking."""

    name: str
    description: str
    record_types: list[str] = Field(default_factory=list)
    date_range: tuple[str, str] | None = None
    authority_prior: float = 0.5

    def describe(self) -> str:
        parts = [f"{self.name}: {self.description}"]
        if self.record_types:
            parts.append(f"record types: {', '.join(self.record_types)}")
        if self.date_range:
            parts.append(f"dates: {self.date_range[0]} to {self.date_range[1]}")
        return "; ".join(parts)


class Record(BaseModel):
    """One retrievable item from a source."""

    id: str
    source: str
    text: str
    date: dt.date | None = None
    author: str | None = None
    author_role: str | None = None
    kind: str | None = None
    topic: str | None = None

    def render(self) -> str:
        meta = [self.source]
        if self.kind:
            meta.append(self.kind)
        if self.date:
            meta.append(self.date.isoformat())
        if self.author_role:
            meta.append(self.author_role)
        return f"[{self.id}] ({', '.join(meta)}) {self.text}"


class Evidence(BaseModel):
    """A retrieved record with its scores."""

    record: Record
    relevance: float = 0.0
    directness: float = 0.0
    authority: float = 0.0
    freshness: float = 0.0
    superseded_by: str | None = None
    p_support: float = 0.0

    @property
    def credibility(self) -> float:
        """How far to believe this record when it conflicts with another."""
        return self.authority * self.freshness

    def features(self) -> list[float]:
        return [self.relevance / 3, self.directness / 3, self.authority, self.freshness]


Action = Literal["answered", "clarify", "withheld", "answered_with_conflict"]


class TokenUsage(BaseModel):
    estimated: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0


class AnswerUsage(TokenUsage):
    estimated: bool = False


class Usage(BaseModel):
    decision: TokenUsage = Field(default_factory=TokenUsage)
    answer: AnswerUsage = Field(default_factory=AnswerUsage)
    total_tokens: int = 0
    total_cost_usd: float = 0.0


class Result(BaseModel):
    """Final engine output for one question."""

    question: str
    action: Action
    answer: str
    citations: list[str] = Field(default_factory=list)
    explanation: str = ""
    calls_used: int = 0
    budget: int = 0
    cost_usd: float = 0.0
    usage: Usage = Field(default_factory=Usage)
    latency_breakdown: dict[str, float] = Field(default_factory=dict)
    latency_s: float = 0.0
    trace_id: str | None = None
    memory_checked: str | None = None
    remembered: bool = False
