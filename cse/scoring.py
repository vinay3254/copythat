"""After retrieval: evidence scoring on relevance, directness, authority, freshness (R4)."""

from __future__ import annotations

from datetime import date

from cse.config import Settings
from cse.jev import Decider, score
from cse.trace import Trace
from cse.types import Evidence, Record, Source

RELEVANCE_LEVELS = ["off-topic", "mentions topic", "related", "highly relevant"]
DIRECTNESS_LEVELS = ["no answer", "mentions topic", "partial answer", "direct answer"]
ROLE_WEIGHT = {"lead_engineer": 1.0, "pm": 0.9, "engineer": 0.8, "support": 0.6, "intern": 0.4}
UNKNOWN_ROLE_WEIGHT = 0.75
SUPERSEDE_AUTHORITY = 0.75  # a newer record must have at least this share of the older one's authority


def freshness(d: date | None, today: date, half_life_days: float) -> float:
    if d is None:
        return 0.5
    age = max((today - d).days, 0)
    return 0.5 ** (age / half_life_days)


def authority(record: Record, source: Source) -> float:
    if record.source == "memory" and record.kind == "memory":
        return source.authority_prior
    return source.authority_prior * ROLE_WEIGHT.get(record.author_role or "", UNKNOWN_ROLE_WEIGHT)


def mark_superseded(evidence: list[Evidence], penalty: float) -> None:
    """Older records on the same topic as a newer one are outdated.

    Only a comparably authoritative newer record supersedes: a junior's chat
    guess posted after an official ticket must not make the ticket "outdated".
    """
    by_topic: dict[str, list[Evidence]] = {}
    for e in evidence:
        if e.record.topic and e.record.date:
            by_topic.setdefault(e.record.topic, []).append(e)
    for group in by_topic.values():
        for e in group:
            if e.superseded_by is not None:
                continue
            newer = [n for n in group if n.record.date > e.record.date and n.authority >= SUPERSEDE_AUTHORITY * e.authority]
            if newer:
                e.superseded_by = max(newer, key=lambda n: n.record.date).record.id
                e.freshness *= penalty


def score_evidence(
    jev: Decider,
    query: str,
    records: list[Record],
    sources: dict[str, Source],
    settings: Settings,
    today: date,
    trace: Trace,
    image_for=None,
) -> list[Evidence]:
    if not records:
        return []
    assets = {}
    state = "\n".join([f"Query: {query}", "Evidence:"] + [f"{i}. {r.render()}" for i, r in enumerate(records)])
    questions = {}
    for i, r in enumerate(records):
        meta = {"query": query, "text": r.text}
        image = image_for(r.id) if image_for else None
        seen = ""
        if image:
            assets[f"img{i}"] = {"format": "png", "data_base64": image}
            seen = f" Evidence {i} came from an image; the original image is attached as asset img{i}: judge it from the image itself."
        questions[f"rel_{i}"] = score(f"How relevant is evidence {i} to the query? Authoritative evidence of the underlying fact is relevant to a yes/no question challenging another source.{seen}", RELEVANCE_LEVELS, meta)
        questions[f"dir_{i}"] = score(
            f"How directly does evidence {i} answer the query? For yes/no claim questions, authoritative evidence establishing the underlying fact directly supports a yes or no answer.{seen}", DIRECTNESS_LEVELS, meta
        )
    answers = jev.decide(state, questions, trace, "score_evidence", assets or None) if assets else jev.decide(state, questions, trace, "score_evidence")
    out = []
    for i, r in enumerate(records):
        src = sources.get(r.source, Source(name=r.source, description=""))
        e = Evidence(
            record=r,
            relevance=float(answers[f"rel_{i}"]["score"]),
            directness=float(answers[f"dir_{i}"]["score"]),
            authority=authority(r, src),
            freshness=freshness(r.date, today, settings.half_life_days),
        )
        trace.add(
            "score",
            record=r.id,
            relevance=e.relevance,
            directness=e.directness,
            authority=round(e.authority, 3),
            freshness=round(e.freshness, 3),
        )
        out.append(e)
    return out
