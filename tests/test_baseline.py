from datetime import date

from cse.baseline import NaiveBaseline, make_b1
from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.llm import FakeLLM
from cse.pipeline import Engine
from tests.test_pipeline import cite_all, make_jev


def test_b0_uses_full_budget_round_robin():
    res, trace = NaiveBaseline(MockConnector(), FakeLLM(cite_all), Settings()).run(
        "login timeout rate limit atlas deploy", budget=6)
    srcs = [e["source"] for e in trace.of_type("retrieve")]
    assert res.calls_used == 6
    assert {s: srcs.count(s) for s in set(srcs)} == {"conversations": 2, "docs": 2, "tickets": 2}


def test_b0_never_clarifies():
    res, _ = NaiveBaseline(MockConnector(), FakeLLM(cite_all), Settings()).run("Is it fixed?", budget=6)
    assert res.action != "clarify"


def test_b1_differs_only_in_ranking():
    s = Settings()
    q = "What is the current login session timeout?"
    b1 = make_b1(MockConnector(), make_jev(), FakeLLM(cite_all), Combiner(), s, date(2026, 10, 30))
    eng = Engine(MockConnector(), make_jev(), FakeLLM(cite_all), Combiner(), s, date(2026, 10, 30))
    _, t1 = b1.run(q, budget=6)
    _, t2 = eng.run(q, budget=6)
    for kind in ("score", "round", "ambiguity"):
        assert t1.of_type(kind) and t2.of_type(kind)
    assert not t1.of_type("rank") and t2.of_type("rank")
    assert t1.system == "B1"
