"""Contradiction detection among top evidence, and resolution (R5)."""

from __future__ import annotations

from itertools import combinations

from cse.jev import Decider, choice
from cse.trace import Trace
from cse.types import Evidence

RELATIONS = {
    "agree": "both state the same fact or compatible facts",
    "contradict": "they state incompatible facts about the same thing",
    "unrelated": "they are about different things",
}

Conflict = tuple[str, str, float]


def find_conflicts(
    jev: Decider, query: str, evidence: list[Evidence], top_n: int, trace: Trace, extra_questions=None, extra_state="", assessment=None
) -> list[Conflict]:
    top = sorted(evidence, key=lambda e: e.p_support, reverse=True)[:top_n]
    if len(top) < 2 and not extra_questions:
        return []
    state = "\n".join([f"Query: {query}", "Evidence:"] + [f"{i}. {e.record.render()}" for i, e in enumerate(top)])
    # Assessment needs every accepted record, but pair checks already include
    # the top records. Include each record exactly once in the request.
    if extra_questions:
        state += "\n" + "\n".join(e.record.render() for e in evidence if e not in top)
    questions = {
        f"pair_{i}_{j}": choice(
            f"How do evidence {i} and evidence {j} relate with respect to the query?",
            RELATIONS,
            meta={"a": top[i].record.text, "b": top[j].record.text, "query": query},
        )
        for i, j in combinations(range(len(top)), 2)
    }
    answers = jev.decide(state + extra_state, {**questions, **(extra_questions or {})}, trace,
                         "assessment" if extra_questions else "conflicts")
    if assessment is not None:
        assessment.update({k: v for k, v in answers.items() if k in (extra_questions or {})})
    out: list[Conflict] = []
    for name, ans in answers.items():
        if name.startswith("pair_") and ans.get("choice") == "contradict":
            _, i, j = name.split("_")
            out.append((top[int(i)].record.id, top[int(j)].record.id, float(ans["probabilities"]["contradict"])))
    # contradiction strength has no ground-truth label, so it is logged as a score
    if len(top) < 2:
        return out
    trace.add("conflict", pairs=[{"a": a, "b": b, "contradiction_score": s} for a, b, s in out])
    return out


def resolve(conflict: Conflict, by_id: dict[str, Evidence], margin: float) -> str | None:
    """Both records answer the query; the more credible one (authority x freshness) wins."""
    a, b, _ = conflict
    ca, cb = by_id[a].credibility, by_id[b].credibility
    if abs(ca - cb) < margin:
        return None
    return a if ca > cb else b


def drop_settled(unresolved: list[Conflict], losers: dict[str, str]) -> list[Conflict]:
    """A contradiction where either side already lost to a better record no longer matters."""
    return [c for c in unresolved if c[0] not in losers and c[1] not in losers]
