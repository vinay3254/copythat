"""Connector interface: every data source adapter implements this."""

from __future__ import annotations

from typing import Protocol

from cse.types import Record, Source


class Connector(Protocol):
    def sources(self) -> list[Source]: ...

    def search(self, source: str, query: str, k: int) -> list[Record]: ...
