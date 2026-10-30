from cse.search import BM25Index
from cse.trace import Trace


def test_record_render_includes_id_and_date(records):
    r = records[0]
    assert "[T-1]" in r.render()
    assert "2026-10-01" in r.render()


def test_trace_events_sequenced(tmp_path):
    t = Trace("q")
    t.add("rank", sources=[])
    t.add("retrieve", source="tickets")
    assert [e["seq"] for e in t.events] == [0, 1]
    assert t.save(tmp_path).exists()


def test_bm25_ranks_matching_record_first(records):
    idx = BM25Index(records)
    assert idx.search("login timeout", 2)[0].topic == "login-timeout"
    assert idx.search("kubernetes", 2) == []


def test_trace_begin_end_sets_parent():
    t = Trace("q")
    r = t.begin("round", source="tickets")
    child = t.add("retrieve")
    t.end()
    after = t.add("answer")
    assert child["parent"] == r["id"]
    assert after["parent"] is None
