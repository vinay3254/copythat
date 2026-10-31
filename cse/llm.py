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
from cse.progress import emit

_CITE = re.compile(r"\[([A-Za-z0-9_.:-]+(?:,\s*[A-Za-z0-9_.:-]+)*)\]")

SYSTEM_PROMPT = (
    "You answer questions using ONLY the evidence provided. "
    "Cite every claim with the evidence ID in square brackets, e.g. [T-01]. "
    "Prefer newer and more authoritative evidence; if an older record is outdated, say so briefly. "
    "If the evidence does not support an answer, reply exactly: insufficient evidence. "
    "For yes/no questions about a source or claim, answer Yes or No when the evidence establishes the underlying fact; explain the authoritative value with its citation. "
    "Be concise: at most 3 sentences."
)


def parse_citations(text: str, allowed: set[str]) -> list[str]:
    out: list[str] = []
    for group in _CITE.findall(text):
        for cid in (part.strip() for part in group.split(',')):
            if cid in allowed and cid not in out:
                out.append(cid)
    return out


def normalize_citations(text: str, allowed: set[str], named: set[str] = frozenset()) -> str:
    """Keep allowed citations as [ID]. IDs the writer was told about (outdated records) stay as plain
    text; any other bracketed ID is invented and is dropped."""
    def replace(match):
        parts = [p.strip() for p in match[1].split(',') if p.strip()]
        cited = ' '.join(f'[{p}]' for p in dict.fromkeys(parts) if p in allowed)
        named = ', '.join(p for p in dict.fromkeys(parts) if p not in allowed and p in mentioned)
        return ' '.join(x for x in (named, cited) if x)
    mentioned = named
    return _CITE.sub(replace, text)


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

    def transcribe_image(self, png_base64: str) -> str:
        """Read an uploaded image once (vision model) so it becomes searchable, citable text."""
        prompt = ("Transcribe all text in this image exactly, including tables (as rows) and labels. "
                  "Then add one short paragraph describing what the image shows. Do not invent anything.")
        return self.chat(model=self.settings.vision_model, messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_base64}"}},
        ]}], max_tokens=1500)

    def chat(self, messages: list[dict], max_tokens: int, model: str | None = None) -> str:
        body = {
            "model": model or self.settings.answer_model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        # No router response cache: every comparison must be a real model run.
        headers = {"Authorization": f"Bearer {self.settings.llm_key}", "X-OmniRoute-No-Cache": "true"}
        url = f"{self.settings.llm_base_url.rstrip('/')}/v1/chat/completions"
        self.last_error = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self.http.post(url, json=body, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"] or ""
                    self._record_usage(data.get("usage") or {})
                    return content
                self.last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code < 500 and resp.status_code != 429:
                    break
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                self.last_error = repr(exc)
            if attempt < self.retries:
                time.sleep(self.backoff * (attempt + 1))
        return ""

    def _record_usage(self, usage):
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

    def stream_answer(self, messages):
        for attempt in range(self.retries + 1):
            try:
                return self._stream_answer_once(messages)
            except httpx.HTTPStatusError:
                if attempt < self.retries:
                    time.sleep(self.backoff * (attempt + 1))
        return ""

    def _stream_answer_once(self, messages):
        """Consume an OpenAI-compatible stream; accept ordinary JSON responses too.

        Retry without stream only on an explicit unsupported-stream response, never
        after text was emitted (which could duplicate an answer or its charges).
        """
        import json
        body = dict(model=self.settings.answer_model, messages=messages, temperature=0,
                    max_tokens=self.settings.answer_max_tokens, stream=True,
                    stream_options={"include_usage": True})
        # No router response cache: every comparison must be a real model run.
        headers = {"Authorization": f"Bearer {self.settings.llm_key}", "X-OmniRoute-No-Cache": "true"}
        url = f"{self.settings.llm_base_url.rstrip('/')}/v1/chat/completions"
        self.last_error = ""
        text = ""
        usage = None
        is_sse = False
        try:
            with self.http.stream("POST", url, json=body, headers=headers) as response:
                if response.status_code in (400, 404, 405, 422):
                    response.read()
                    return self.chat(messages, self.settings.answer_max_tokens)
                response.raise_for_status()
                if 'text/event-stream' not in response.headers.get('content-type', ''):
                    data = json.loads(response.read())
                    self._record_usage(data.get('usage') or {})
                    return data['choices'][0]['message']['content'] or ''
                is_sse = True
                done = False
                for line in response.iter_lines():
                    if not line.startswith('data:'):
                        continue
                    raw = line[5:].strip()
                    if raw == '[DONE]':
                        done = True
                        break
                    data = json.loads(raw)
                    if data.get('error'):
                        raise ValueError('Answer stream failed')
                    if data.get('usage'):
                        usage = data['usage']
                    for item in data.get('choices', []):
                        chunk = item.get('delta', {}).get('content') or ''
                        if chunk:
                            text += chunk
                            emit('answer_delta', text=chunk)
                if not done:
                    raise ValueError('Answer stream ended early')
                return text
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            self.last_error = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
            if isinstance(exc, httpx.HTTPStatusError) and (exc.response.status_code == 429 or exc.response.status_code >= 500):
                raise  # status was checked before reading or emitting any text
            return ''
        finally:
            if is_sse:
                self._record_usage(usage or {})

    def answer(self, question: str, evidence: list[Evidence], note: str = "") -> tuple[str, list[str]]:
        text = self.stream_answer([{ "role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": build_prompt(question, evidence, note)}])
        if not text:
            return "", []
        allowed = {e.record.id for e in evidence}
        named = set(re.findall(r"[A-Za-z0-9_.:-]+", note))  # outdated records the note names
        return normalize_citations(text, allowed, named), parse_citations(text, allowed)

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
