"""Decision layer: the Decider protocol, the Jev client, and a fake for tests.

Jev (typesafe/jev-1.13) is called on OpenRouter's decisions endpoint, never on
chat completions. Question types:
  noul   -> {"noul": p}                      probability the condition holds
  choice -> {"choice": k, "probabilities"}   criteria: {option: description}
  score  -> {"score": x, "probabilities"}    criteria: ordered list of levels
"""

from __future__ import annotations

import time
from typing import Any, Callable, Protocol

import httpx

from cse.config import Settings
from cse.trace import Trace

Questions = dict[str, dict[str, Any]]
Answers = dict[str, dict[str, Any]]


class Decider(Protocol):
    cost_usd: float

    def decide(
        self, state: Any, questions: Questions, trace: Trace | None = None, purpose: str = "", assets: dict | None = None
    ) -> Answers: ...


def noul(instructions: str, meta: dict | None = None) -> dict:
    return {"type": "noul", "instructions": instructions, **({"meta": meta} if meta else {})}


def choice(instructions: str, criteria: dict[str, str], meta: dict | None = None) -> dict:
    q = {"type": "choice", "instructions": instructions, "criteria": criteria}
    return {**q, **({"meta": meta} if meta else {})}


def score(instructions: str, levels: list[str], meta: dict | None = None) -> dict:
    q = {"type": "score", "instructions": instructions, "criteria": levels}
    return {**q, **({"meta": meta} if meta else {})}


def fallback_answer(question: dict) -> dict:
    """Neutral answer used when the decision service fails."""
    kind = question["type"]
    if kind == "noul":
        return {"type": "noul", "noul": 0.5}
    if kind == "choice":
        keys = list(question["criteria"])
        return {
            "type": "choice",
            "choice": keys[0],
            "probabilities": {k: 1 / len(keys) for k in keys},
            "confidence": 0.0,
        }
    levels = question["criteria"]
    return {
        "type": "score",
        "score": (len(levels) - 1) / 2,
        "probabilities": {str(i): 1 / len(levels) for i in range(len(levels))},
        "confidence": 0.0,
    }


def _log(trace: Trace | None, purpose: str, questions: Questions, answers: Answers, cost: float):
    if trace is not None:
        trace.add("jev", purpose=purpose, questions=list(questions), answers=answers, cost=cost)


class JevClient:
    def __init__(
        self,
        settings: Settings,
        http: httpx.Client | None = None,
        retries: int = 2,
        backoff: float = 0.5,
    ) -> None:
        self.settings = settings
        self.http = http or httpx.Client(timeout=30)
        self.retries = retries
        self.backoff = backoff
        self.cost_usd = 0.0
        self.tokens_in = 0
        self.tokens_out = 0
        self.estimated_calls = 0
        self.last_failed = False
        self.disabled = False  # set when every key failed with an auth or credit error
        self.key_index = 0  # current key in settings.api_keys; advances on auth/credit errors

    def decide(
        self, state: Any, questions: Questions, trace: Trace | None = None, purpose: str = "", assets: dict | None = None
    ) -> Answers:
        body = {
            "model": self.settings.jev_model,
            "state": state,
            **({"assets": assets} if assets else {}),
            "questions": {
                name: {k: v for k, v in q.items() if k != "meta"} for name, q in questions.items()
            },
        }
        keys = self.settings.api_keys or [""]
        url = f"{self.settings.base_url}/alpha/decisions"
        error = ""
        self.last_failed = False
        attempt = 0
        while not self.disabled and attempt <= self.retries:
            headers = {"Authorization": f"Bearer {keys[min(self.key_index, len(keys) - 1)]}"}
            if assets:
                headers["TypeSafe-Danger-Zone-Images"] = "true"  # Jev image input is experimental
            try:
                resp = self.http.post(url, json=body, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    answers = data["answers"]
                    usage = data.get("usage") or {}
                    cost = float(usage.get("cost") or 0.0)
                    if usage.get("cost") is None:
                        self.estimated_calls += 1
                    self.tokens_in += int(usage.get("input_tokens") or 0)
                    self.tokens_out += int(usage.get("output_tokens") or 0)
                    self.cost_usd += cost
                    _log(trace, purpose, questions, answers, cost)
                    return answers
                error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code in (401, 402, 403):
                    if self.key_index + 1 < len(keys):
                        self.key_index += 1  # this key is out: try the next fallback key
                        if trace is not None:
                            trace.add("key_switch", purpose=purpose, to_key=self.key_index)
                        continue
                    self.disabled = True
                if resp.status_code < 500 and resp.status_code != 429:
                    break  # client error: retrying will not help
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                error = repr(exc)
            if attempt < self.retries:
                time.sleep(self.backoff * (attempt + 1))
            attempt += 1
        self.last_failed = True
        if self.disabled and not error:
            error = "Jev disabled after an earlier auth or credit error"
        answers = {name: fallback_answer(q) for name, q in questions.items()}
        if trace is not None:
            trace.add("fallback", purpose=purpose, error=error, questions=list(questions))
        _log(trace, purpose, questions, answers, 0.0)
        return answers


class FakeJev:
    """Test double: `rules(name, question) -> answer`. Records every call."""

    def __init__(self, rules: Callable[[str, dict], dict]) -> None:
        self.rules = rules
        self.calls: list[tuple[Any, Questions]] = []
        self.assets: list[dict] = []
        self.cost_usd = 0.0
        self.tokens_in = 0
        self.tokens_out = 0

    def decide(
        self, state: Any, questions: Questions, trace: Trace | None = None, purpose: str = "", assets: dict | None = None
    ) -> Answers:
        self.calls.append((state, questions))
        self.assets.append(assets or {})
        answers = {name: self.rules(name, q) for name, q in questions.items()}
        _log(trace, purpose, questions, answers, 0.0)
        return answers


class ResilientDecider:
    """Jev first; on failure, the backup (rule-based) decider answers instead.

    Once Jev is disabled (auth or credit error), it is skipped for the rest of
    the session. Every switch is logged so results can report how often it happened.
    """

    def __init__(self, primary: JevClient, backup: Decider) -> None:
        self.primary = primary
        self.backup = backup
        self.fallbacks = 0

    @property
    def cost_usd(self) -> float:
        return self.primary.cost_usd + self.backup.cost_usd

    @property
    def estimated_calls(self):
        return getattr(self.primary, "estimated_calls", 0) + getattr(self.backup, "estimated_calls", 0)

    @property
    def tokens_in(self) -> int:
        return self.primary.tokens_in + getattr(self.backup, "tokens_in", 0)

    @property
    def tokens_out(self) -> int:
        return self.primary.tokens_out + getattr(self.backup, "tokens_out", 0)

    def decide(
        self, state: Any, questions: Questions, trace: Trace | None = None, purpose: str = "", assets: dict | None = None
    ) -> Answers:
        if not self.primary.disabled:
            answers = self.primary.decide(state, questions, trace, purpose, assets)
            if not self.primary.last_failed:
                return answers
        self.fallbacks += 1
        if trace is not None:
            trace.add("decider_switch", purpose=purpose, to="heuristic", jev_disabled=self.primary.disabled)
        return self.backup.decide(state, questions, trace, purpose)


def default_decider(settings: Settings) -> ResilientDecider:
    """Jev with automatic fallback to the rule-based decider."""
    from cse.heuristic import HeuristicDecider

    return ResilientDecider(JevClient(settings), HeuristicDecider())
