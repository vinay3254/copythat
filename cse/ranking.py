"""Before retrieval: ambiguity check and query-aware source ranking (R2)."""

from __future__ import annotations

from cse.jev import Decider, noul
from cse.trace import Trace
from cse.types import Source


def ambiguity_question(query):
    return noul(
        "True when the query is too ambiguous to answer without asking the user what they mean "
        "(e.g. unresolved pronouns like 'it' or 'this', no subject). "
        "False when the query names a clear subject.",
        meta={"query": query},
    )


def check_ambiguity(jev: Decider, query: str, trace: Trace) -> float:
    q = ambiguity_question(query)
    p = float(jev.decide(f"Query: {query}", {"ambiguous": q}, trace, "ambiguity")["ambiguous"]["noul"])
    trace.add("ambiguity", p_ambiguous=p)
    return p


def rank_sources(
    jev: Decider, query: str, sources: list[Source], trace: Trace, answers=None
) -> list[tuple[Source, float]]:
    state = "\n".join([f"Query: {query}", "Sources:"] + [f"- {s.describe()}" for s in sources])
    questions = {
        f"src_{s.name}": noul(
            f"True when the source '{s.name}' is likely to contain evidence that answers the query. "
            "False when the source type is unlikely to hold the answer.",
            meta={"query": query, "source_desc": s.describe()},
        )
        for s in sources
    }
    if answers is None:
        answers = jev.decide(state, questions, trace, "rank_sources")
    ranked = sorted(
        ((s, float(answers[f"src_{s.name}"]["noul"])) for s in sources),
        key=lambda x: x[1],
        reverse=True,
    )
    trace.add("rank", sources=[{"source": s.name, "p_useful": p} for s, p in ranked])
    return ranked


def route_sources(jev, query, sources, trace):
    # Same questions and metadata as the standalone calls, one network request.
    questions = {"ambiguous": ambiguity_question(query)}
    questions.update({f"src_{s.name}": noul(
        f"True when the source '{s.name}' is likely to contain evidence that answers the query. "
        "False when the source type is unlikely to hold the answer.",
        meta={"query": query, "source_desc": s.describe()}) for s in sources})
    state = "\n".join([f"Query: {query}", "Sources:"] + [f"- {s.describe()}" for s in sources])
    answers = jev.decide(state, questions, trace, "routing")
    p = float(answers["ambiguous"]["noul"])
    trace.add("ambiguity", p_ambiguous=p)
    return p, answers
