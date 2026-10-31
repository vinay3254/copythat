"""Limit one question to the sources the user picked for the chat ("Answer from")."""

from __future__ import annotations

from cse.types import Record

ALWAYS = {"memory"}  # facts the user asked CopyThat to keep apply to every scope
MAX_SOURCES = 50
EXTRA_ROWS = 50  # rows long-context fetches from each picked MCP source


def parse_sources(value) -> list[str] | None:
    """None means every source. Raises ValueError for anything but a short list of names."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > MAX_SOURCES or not all(isinstance(v, str) and 0 < len(v) <= 100 for v in value):
        raise ValueError("Invalid sources")
    return list(dict.fromkeys(value)) or None


class ScopedConnector:
    """Wraps the request's connector. Only picked sources are listed, searched or read whole."""

    def __init__(self, inner, allowed) -> None:
        self.inner = inner
        self.allowed = frozenset(allowed) | ALWAYS

    def __getattr__(self, name):  # records, connect, render, memory_store, ... pass through
        return getattr(self.inner, name)

    @property
    def tables(self):
        return {s: pair for s, pair in getattr(self.inner, "tables", {}).items() if s in self.allowed}

    def sources(self):
        return [s for s in self.inner.sources() if s.name in self.allowed]

    def search(self, source: str, query: str, k: int) -> list[Record]:
        return self.inner.search(source, query, k) if source in self.allowed else []

    def extra_records(self, question: str) -> list[Record]:
        """Long-context reads whole tables and every uploaded part; picked MCP sources are searched."""
        tables = set(getattr(self.inner, "tables", {}))
        out = []
        for source in self.sources():
            if source.name in tables or source.name in ALWAYS:
                continue
            store = getattr(self.inner, "store", None) if source.name == "uploads" else None
            if store is not None:
                out += [store.records[i] for i in store.records]  # the whole document, every part
            else:
                out += self.inner.search(source.name, question, EXTRA_ROWS)
        return out
