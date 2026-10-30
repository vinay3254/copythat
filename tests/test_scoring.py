from datetime import date, timedelta

from cse.config import Settings
from cse.jev import FakeJev
from cse.scoring import authority, freshness, mark_superseded, score_evidence
from cse.trace import Trace
from cse.types import Evidence, Record, Source

TODAY = date(2026, 10, 30)


def test_freshness_half_life():
    assert abs(freshness(TODAY - timedelta(days=180), TODAY, 180) - 0.5) < 1e-9
    assert freshness(TODAY, TODAY, 180) == 1.0


def test_mark_superseded_penalizes_older(records):
    old = Evidence(record=records[2], freshness=0.4)  # D-1, 2025, login-timeout
    new = Evidence(record=records[0], freshness=0.9)  # T-1, 2026, login-timeout
    mark_superseded([old, new], penalty=0.3)
    assert old.superseded_by == "T-1"
    assert abs(old.freshness - 0.12) < 1e-9
    assert new.superseded_by is None


def test_authority_role_weighting(records):
    assert authority(records[0], Source(name="tickets", description="", authority_prior=0.8)) == 0.8


def test_missing_date_and_role_defaults():
    r = Record(id="X", source="docs", text="t")
    assert freshness(r.date, TODAY, 180) == 0.5
    assert authority(r, Source(name="docs", description="", authority_prior=0.9)) == 0.9 * 0.75


def test_score_evidence_single_jev_call(records):
    f = FakeJev(lambda name, q: {"type": "score", "score": 2.0})
    srcs = {"tickets": Source(name="tickets", description="", authority_prior=0.8),
            "docs": Source(name="docs", description="", authority_prior=0.9)}
    ev = score_evidence(f, "login timeout", records[:3], srcs, Settings(), TODAY, Trace("q"))
    assert len(f.calls) == 1
    assert len(f.calls[0][1]) == 6
    assert all(e.relevance == 2.0 and e.directness == 2.0 for e in ev)
    assert all(q["meta"]["text"] for q in f.calls[0][1].values())


def test_low_authority_newer_record_does_not_supersede_authoritative_one():
    from datetime import date as d
    ticket = Evidence(record=Record(id="T", source="tickets", text="timeout 45s", date=d(2026, 10, 21), topic="PR-1"),
                      authority=0.8, freshness=0.9)
    chat = Evidence(record=Record(id="M", source="conversations", text="maybe 90s?", date=d(2026, 10, 22), topic="PR-1"),
                    authority=0.2, freshness=0.95)
    mark_superseded([ticket, chat], penalty=0.3)
    assert ticket.superseded_by is None and ticket.freshness == 0.9


def test_comparably_authoritative_newer_record_still_supersedes():
    from datetime import date as d
    doc = Evidence(record=Record(id="D", source="docs", text="100/min", date=d(2026, 5, 1), topic="rate"),
                   authority=0.9, freshness=0.5)
    ticket = Evidence(record=Record(id="T", source="tickets", text="120/min", date=d(2026, 10, 15), topic="rate"),
                      authority=0.8, freshness=0.95)
    mark_superseded([doc, ticket], penalty=0.3)
    assert doc.superseded_by == "T"
