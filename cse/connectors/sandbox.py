"""Organizer sandbox connector: fill in on the day once the API is known.

Map the organizer's source listing into `Source` (name, description,
record_types, date_range, authority_prior) and each returned item into
`Record` (id, source, text, date, author, author_role, kind, topic). The
pipeline needs nothing else. If the organizers expose MCP servers instead,
use `MCPConnector` and skip this file.
"""

from __future__ import annotations

from cse.types import Record, Source


class SandboxConnector:
    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url
        self.api_key = api_key

    def sources(self) -> list[Source]:
        raise NotImplementedError("map organizer API here: list sources with descriptions")

    def search(self, source: str, query: str, k: int) -> list[Record]:
        raise NotImplementedError("map organizer API here: search one source, return records")
