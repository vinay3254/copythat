"""Mock connector over JSON files, same interface as the organizer sandbox."""

from __future__ import annotations

import json
from pathlib import Path

from cse.search import BM25Index
from cse.types import Record, Source


class MockConnector:
    def __init__(self, data_dir: Path = Path("data/mock")) -> None:
        self.data_dir = data_dir
        self._sources = [Source(**s) for s in json.loads((data_dir / "sources.json").read_text())]
        records = [Record(**r) for r in json.loads((data_dir / "records.json").read_text())]
        self.records = {r.id: r for r in records}
        self._index = {
            s.name: BM25Index([r for r in records if r.source == s.name]) for s in self._sources
        }

    def sources(self) -> list[Source]:
        return list(self._sources)

    def search(self, source: str, query: str, k: int) -> list[Record]:
        index = self._index.get(source)
        return index.search(query, k) if index else []
