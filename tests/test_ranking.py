from cse.connectors.mock import MockConnector
from cse.jev import FakeJev
from cse.ranking import check_ambiguity, rank_sources
from cse.trace import Trace

P = {"src_tickets": 0.8, "src_docs": 0.1, "src_conversations": 0.5, "ambiguous": 0.2}


def fake():
    return FakeJev(lambda name, q: {"type": "noul", "noul": P[name]})


def test_rank_sources_single_call_sorted():
    f = fake()
    ranked = rank_sources(f, "why is login slow", MockConnector().sources(), Trace("q"))
    assert [s.name for s, _ in ranked] == ["tickets", "conversations", "docs"]
    assert len(f.calls) == 1


def test_rank_state_contains_source_descriptions():
    f = fake()
    sources = MockConnector().sources()
    rank_sources(f, "q", sources, Trace("q"))
    state = f.calls[0][0]
    for s in sources:
        assert s.description in state


def test_ambiguity_logged():
    t = Trace("q")
    assert check_ambiguity(fake(), "Is it fixed?", t) == 0.2
    assert t.of_type("ambiguity")[0]["p_ambiguous"] == 0.2
