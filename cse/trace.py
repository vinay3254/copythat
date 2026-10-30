"""Event-stream trace: every decision is appended as an event.

Judges read these files, so each event carries the inputs that drove the
decision, the probabilities, and the action taken. Like OpenHands events,
each one has an id, a timestamp, and a parent id, so retrieval and scoring
events link to the round that produced them.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any


class Trace:
    def __init__(self, question: str, system: str = "engine") -> None:
        self.id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.question = question
        self.system = system
        self.events: list[dict[str, Any]] = []
        self._parents: list[str] = []

    def add(self, kind: str, **data: Any) -> dict[str, Any]:
        seq = len(self.events)
        event = {
            "seq": seq,
            "id": f"e{seq}",
            "ts": time.time(),
            "parent": self._parents[-1] if self._parents else None,
            "type": kind,
            **data,
        }
        self.events.append(event)
        return event

    def begin(self, kind: str, **data: Any) -> dict[str, Any]:
        """Add an event and make it the parent of following events until `end`."""
        event = self.add(kind, **data)
        self._parents.append(event["id"])
        return event

    def end(self) -> None:
        if self._parents:
            self._parents.pop()

    def of_type(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["type"] == kind]

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.id,
            "system": self.system,
            "question": self.question,
            "events": self.events,
        }

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, default=str))
        return path


def load(directory: Path, trace_id: str) -> dict[str, Any]:
    return json.loads((directory / f"{trace_id}.json").read_text())
