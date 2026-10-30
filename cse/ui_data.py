"""Turn a trace into the tables the demo UI shows. Kept separate from app.py so it is testable."""

from __future__ import annotations

from cse.trace import Trace
from cse.types import Record

OUTCOMES = {
    "answered": ("Answered", "#16a34a"),
    "answered_with_conflict": ("Answered with conflict", "#0284c7"),
    "clarify": ("Needs clarification", "#d97706"),
    "withheld": ("Withheld: not enough evidence", "#dc2626"),
}


def outcome_style(action: str) -> tuple[str, str]:
    return OUTCOMES.get(action, (action, "#64748b"))


def ranking_rows(trace: Trace, floor: float) -> list[dict]:
    rank = trace.of_type("rank")
    if not rank:
        return []
    searched = {e["source"] for e in trace.of_type("retrieve")}
    return [
        {
            "source": s["source"],
            "p_useful": s["p_useful"],
            "searched": s["source"] in searched,
            "skipped": s["p_useful"] < floor,
        }
        for s in rank[-1]["sources"]
    ]


def support_history(trace: Trace) -> list[dict]:
    """P(supports) for every record after each scoring step: how evidence weights change (X3)."""
    return [
        {"step": i + 1, "id": rid, "p_support": p}
        for i, e in enumerate(trace.of_type("support"))
        for rid, p in e["p_support"].items()
    ]


def round_rows(trace: Trace) -> list[dict]:
    return [
        {
            "round": i + 1,
            "source": e["source"],
            "new": ", ".join(e.get("new_ids", [])) or "-",
            "p_sufficient": e.get("p_sufficient"),
            "p_underspecified": e.get("p_underspecified"),
            "decision": e.get("decision", ""),
        }
        for i, e in enumerate(trace.of_type("round"))
    ]


def evidence_rows(trace: Trace, records: dict[str, Record], citations: list[str]) -> list[dict]:
    scores = {e["record"]: e for e in trace.of_type("score")}
    support = trace.of_type("support")
    last = support[-1] if support else {"p_support": {}, "superseded": {}, "features": {}}
    losers: dict[str, str] = {}
    for rnd in trace.of_type("round"):
        losers.update(rnd.get("losers", {}))
    rows = []
    for rid, sc in scores.items():
        feats = last["features"].get(rid)
        authority = feats[2] if feats else sc["authority"]
        freshness = feats[3] if feats else sc["freshness"]
        if rid in citations:
            status = "cited"
        elif rid in losers:
            status = f"lost conflict to {losers[rid]}"
        elif rid in last["superseded"]:
            status = f"outdated (superseded by {last['superseded'][rid]})"
        else:
            status = "not used"
        rec = records.get(rid)
        rows.append({
            "id": rid,
            "source": rec.source if rec else "",
            "date": rec.date.isoformat() if rec and rec.date else "",
            "relevance": sc["relevance"],
            "directness": sc["directness"],
            "authority": round(authority, 3),
            "freshness": round(freshness, 3),
            "credibility": round(authority * freshness, 3),
            "p_support": last["p_support"].get(rid),
            "status": status,
            "text": rec.text if rec else "",
        })
    order = {"cited": 0}
    return sorted(rows, key=lambda r: (order.get(r["status"], 1), -(r["p_support"] or 0)))
