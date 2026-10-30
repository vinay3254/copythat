from cse.conflicts import find_conflicts, resolve
from cse.jev import FakeJev
from cse.trace import Trace
from cse.types import Evidence


def test_find_conflicts_one_call_pairs(records):
    ev = [Evidence(record=r, p_support=p) for r, p in zip(records[:3], [0.9, 0.5, 0.7])]
    f = FakeJev(lambda name, q: {"type": "choice", "choice": "contradict" if name == "pair_0_1" else "unrelated",
                                 "probabilities": {"agree": 0, "contradict": 0.8, "unrelated": 0.2}})
    t = Trace("q")
    out = find_conflicts(f, "q", ev, 3, t)
    assert len(f.calls) == 1 and len(f.calls[0][1]) == 3
    assert len(out) == 1 and out[0][2] == 0.8
    assert t.of_type("conflict")


def test_find_conflicts_skips_single(records):
    f = FakeJev(lambda n, q: {})
    assert find_conflicts(f, "q", [Evidence(record=records[0])], 3, Trace("q")) == []
    assert f.calls == []


def test_resolve_clear_winner(records):
    by = {"A": Evidence(record=records[0], authority=0.8, freshness=0.9),
          "B": Evidence(record=records[1], authority=0.2, freshness=0.5)}
    assert resolve(("A", "B", 0.9), by, 0.15) == "A"


def test_resolve_too_close_returns_none(records):
    by = {"A": Evidence(record=records[0], authority=0.8, freshness=0.8),
          "B": Evidence(record=records[1], authority=0.8, freshness=0.75)}
    assert resolve(("A", "B", 0.9), by, 0.15) is None


def test_resolve_ignores_saturated_support(records):
    # both fully relevant (p_support ~1): credibility, not support, must decide
    by = {"A": Evidence(record=records[0], p_support=0.985, authority=0.8, freshness=0.9),
          "B": Evidence(record=records[1], p_support=0.96, authority=0.2, freshness=0.47)}
    assert resolve(("A", "B", 0.9), by, 0.15) == "A"


def test_conflicts_between_records_that_already_lost_are_dropped():
    from cse.conflicts import drop_settled
    unresolved = [("M", "D", 0.9), ("A", "B", 0.8)]
    losers = {"M": "T", "D": "T"}
    assert drop_settled(unresolved, losers) == [("A", "B", 0.8)]
