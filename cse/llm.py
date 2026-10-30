"""Answer writer: an LLM turns accepted evidence into a cited answer.

The LLM never decides anything; it only writes. Citations it invents are dropped.
"""

from __future__ import annotations

import re
import time
from typing import Callable

import httpx

from cse.config import Settings
from cse.types import Evidence

_CITE = re.compile(r"\[([A-Za-z0-9_.:-]+)\]")

SYSTEM_PROMPT = (
    "You answer questions using ONLY the evidence provided. "
    "Cite every claim with the evidence ID in square brackets, e.g. [T-01]. "
    "Prefer newer and more authoritative evidence; if an older record is outdated, say so briefly. "
    "If the evidence does not support an answer, reply exactly: insufficient evidence. "
    "Be concise: at most 3 sentences."
)


def parse_citations(text: str, allowed: set[str]) -> list[str]:
    out: list[str] = []
    for cid in _CITE.findall(text):
        if cid in allowed and cid not in out:
            out.append(cid)
    return out


def build_prompt(question: str, evidence: list[Evidence], note: str) -> str:
    lines = [f"Question: {question}", "", "Evidence:"]
    lines += [e.record.render() for e in evidence]
    if note:
        lines += ["", f"Note: {note}"]
    return "\n".join(lines)


class LLMClient:
    def __init__(
        self, settings: Settings, http: httpx.Client | None = None, retries: int = 2, backoff: float = 0.5
    ) -> None:
        self.settings = settings
        self.http = http or httpx.Client(timeout=60)
        self.retries = retries
        self.backoff = backoff
        self.cost_usd = 0.0
        self.tokens_in = 0
        self.tokens_out = 0
        self.estimated_calls = 0
        self.last_error = ""

    def complete(self, system: str, user: str) -> str:
        return self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}], self.settings.answer_max_tokens)

    def chat(self, messages: list[dict[str, str]], max_tokens: int) -> str:
        body = {
            "model": self.settings.answer_model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.settings.llm_key}"}
        url = f"{self.settings.llm_base_url.rstrip('/')}/v1/chat/completions"
        self.last_error = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self.http.post(url, json=body, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"] or ""
                    usage = data.get("usage") or {}
                    tokens_in = int(usage.get("prompt_tokens") or 0)
                    tokens_out = int(usage.get("completion_tokens") or 0)
                    cost = usage.get("cost")
                    if cost is None:
                        cost = (tokens_in * self.settings.llm_price_in +
                                tokens_out * self.settings.llm_price_out) / 1_000_000
                        self.estimated_calls += 1
                    self.cost_usd += float(cost)
                    self.tokens_in += tokens_in
                    self.tokens_out += tokens_out
                    return content
                self.last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code < 500 and resp.status_code != 429:
                    break
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                self.last_error = repr(exc)
            if attempt < self.retries:
                time.sleep(self.backoff * (attempt + 1))
        return ""

    def answer(self, question: str, evidence: list[Evidence], note: str = "") -> tuple[str, list[str]]:
        text = self.complete(SYSTEM_PROMPT, build_prompt(question, evidence, note))
        if not text:
            return "", []
        return text, parse_citations(text, {e.record.id for e in evidence})

    def clarify(self, question: str, readings: list[str]) -> str:
        user = f"Question: {question}\nPossible readings: {'; '.join(readings) or 'unknown'}"
        text = self.complete(
            "Write one short clarifying question asking which reading the user means.", user
        )
        return text or f"Could you clarify what you mean by: {question}?"


class FakeLLM:
    def __init__(self, reply: Callable[[str, list[Evidence], str], str]) -> None:
        self.reply = reply
        self.calls: list[str] = []
        self.cost_usd = 0.0
        self.tokens_in = 0
        self.tokens_out = 0
        self.estimated_calls = 0
        self.last_error = ""

    def answer(self, question: str, evidence: list[Evidence], note: str = "") -> tuple[str, list[str]]:
        self.calls.append(question)
        text = self.reply(question, evidence, note)
        return text, parse_citations(text, {e.record.id for e in evidence})

    def clarify(self, question: str, readings: list[str]) -> str:
        return f"Which do you mean: {', '.join(readings)}?" if readings else f"Can you clarify: {question}?"
