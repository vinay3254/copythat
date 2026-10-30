"""Event-stream trace: every decision is appended as a typed event.

Judges read these files, so each event carries the inputs that drove the
decision, the probabilities, and the action taken.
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

    def add(self, kind: str, **data: Any) -> None:
        self.events.append({"seq": len(self.events), "type": kind, **data})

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
