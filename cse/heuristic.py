"""Rule-based Decider: the no-model comparison that justifies using Jev (S8).

It answers the same questions as Jev from the structured `meta` each question
carries, using token overlap and simple cues. Its outputs are scores, not
calibrated probabilities; the evaluation reports their calibration anyway.
"""

from __future__ import annotations

import re
from typing import Any

from cse.search import tokenize
from cse.trace import Trace

PRONOUNS = {"it", "this", "that", "they", "them", "these", "those"}
CUES = ("because", "caused", "fixed", "set to", "now", "valid for", "retained")
_NUM = re.compile(r"\d+")


def _overlap(query: str, text: str) -> float:
    q = set(tokenize(query))
    return len(q & set(tokenize(text))) / len(q) if q else 0.0


def _level(frac: float) -> int:
    return 0 if frac == 0 else 1 if frac < 0.34 else 2 if frac < 0.67 else 3


class HeuristicDecider:
    def __init__(self) -> None:
        self.cost_usd = 0.0

    def decide(self, state: Any, questions: dict, trace: Trace | None = None, purpose: str = "", assets: dict | None = None) -> dict:
        answers = {name: self._answer(name, q.get("meta", {})) for name, q in questions.items()}
        if trace is not None:
            trace.add("jev", purpose=purpose, questions=list(questions), answers=answers, cost=0.0, decider="heuristic")
        return answers

    def _answer(self, name: str, m: dict) -> dict:
        query = m.get("query", "")
        if name.startswith("src_"):
            return {"type": "noul", "noul": round(min(1.0, 0.1 + _overlap(query, m.get("source_desc", ""))), 3)}
        if name == "ambiguous":
            words = query.lower().replace("?", " ").split()
            vague = len(tokenize(query)) <= 3 and any(w in PRONOUNS for w in words)
            return {"type": "noul", "noul": 0.8 if vague else 0.1}
        if name == "underspecified":
            return {"type": "noul", "noul": 0.1}
        if name.startswith("rel_"):
            return {"type": "score", "score": float(_level(_overlap(query, m.get("text", ""))))}
        if name.startswith("dir_"):
            text = m.get("text", "")
            lvl = _level(_overlap(query, text))
            if lvl and (_NUM.search(text) or any(c in f" {text.lower()} " for c in CUES)):
                lvl += 1
            return {"type": "score", "score": float(min(lvl, 3))}
        if name.startswith("pair_"):
            a, b = m.get("a", ""), m.get("b", "")
            shared = set(tokenize(a)) & set(tokenize(b)) - set(_NUM.findall(a + " " + b))
            na, nb = set(_NUM.findall(a)), set(_NUM.findall(b))
            rel = "contradict" if shared and na and nb and na != nb else "agree" if shared else "unrelated"
            probs = {"agree": 0.0, "contradict": 0.0, "unrelated": 0.0}
            probs[rel] = 1.0
            return {"type": "choice", "choice": rel, "probabilities": probs, "confidence": 1.0}
        if name == "same":  # evaluation judge: response states the reference's key facts
            return {"type": "noul", "noul": round(_overlap(query, m.get("text", "")), 3)}
        if name == "sufficient":
            return {"type": "noul", "noul": round(_overlap(query, m.get("text", "")), 3)}
        raise KeyError(f"heuristic has no rule for question {name}")
