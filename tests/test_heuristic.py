from datetime import date

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.heuristic import HeuristicDecider
from cse.jev import choice, noul, score
from cse.llm import FakeLLM
from cse.pipeline import Engine
from cse.scoring import DIRECTNESS_LEVELS
from tests.test_pipeline import cite_all


def test_source_overlap_ranks_matching_source_higher():
    h = HeuristicDecider()
    out = h.decide("", {
        "src_tickets": noul("", meta={"query": "login bug incident", "source_desc": "bug reports and incidents"}),
        "src_docs": noul("", meta={"query": "login bug incident", "source_desc": "policies and guides"}),
    })
    assert out["src_tickets"]["noul"] > out["src_docs"]["noul"]


def test_dir_number_bonus():
    h = HeuristicDecider()
    q = "login timeout value"
    a = h.decide("", {"dir_0": score("", DIRECTNESS_LEVELS, {"query": q, "text": "login timeout is 30 seconds"})})
    b = h.decide("", {"dir_0": score("", DIRECTNESS_LEVELS, {"query": q, "text": "login timeout is long"})})
    assert a["dir_0"]["score"] == b["dir_0"]["score"] + 1


def test_pair_contradict_different_numbers():
    h = HeuristicDecider()
    out = h.decide("", {"pair_0_1": choice("", {"agree": "", "contradict": "", "unrelated": ""},
                                           {"a": "timeout is 30s", "b": "timeout is 10s", "query": "timeout"})})
    assert out["pair_0_1"]["choice"] == "contradict"


def test_ambiguous_pronoun_query():
    h = HeuristicDecider()
    out = h.decide("", {"ambiguous": noul("", {"query": "Is it fixed?"})})
    assert out["ambiguous"]["noul"] >= 0.7


def test_engine_runs_with_heuristic():
    eng = Engine(MockConnector(), HeuristicDecider(), FakeLLM(cite_all), Combiner(), Settings(), date(2026, 10, 30))
    res, _ = eng.run("What is the current login session timeout?", budget=6)
    assert res.action == "answered"


def test_judge_same_facts_rule():
    h = HeuristicDecider()
    same = h.decide("", {"same": noul("", {"query": "120 requests per minute per key", "text": "It is 120 requests per minute per key [T-09]."})})
    diff = h.decide("", {"same": noul("", {"query": "120 requests per minute per key", "text": "Billing runs nightly."})})
    assert same["same"]["noul"] >= 0.5 > diff["same"]["noul"]
