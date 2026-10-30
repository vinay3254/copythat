from datetime import date

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.jev import FakeJev
from cse.llm import FakeLLM
from cse.pipeline import Engine

TODAY = date(2026, 10, 30)
SRC = {"src_tickets": 0.81, "src_conversations": 0.55, "src_docs": 0.12}


def make_jev(amb=0.1, suff=(0.9,), under=0.1, contradict=lambda a, b: False, rel=3.0, dir_=3.0):
    suff = list(suff)

    def rules(name, q):
        if name == "ambiguous":
            return {"type": "noul", "noul": amb}
        if name.startswith("src_"):
            return {"type": "noul", "noul": SRC[name]}
        if name.startswith("rel_"):
            return {"type": "score", "score": rel}
        if name.startswith("dir_"):
            return {"type": "score", "score": dir_}
        if name.startswith("pair_"):
            c = contradict(q["meta"]["a"], q["meta"]["b"])
            return {"type": "choice", "choice": "contradict" if c else "agree",
                    "probabilities": {"agree": 0.0 if c else 1.0, "contradict": 1.0 if c else 0.0, "unrelated": 0.0}}
        if name == "sufficient":
            return {"type": "noul", "noul": suff.pop(0) if len(suff) > 1 else suff[0]}
        if name == "underspecified":
            return {"type": "noul", "noul": under}
        raise AssertionError(name)

    return FakeJev(rules)


def cite_all(q, ev, note):
    return "Answer " + " ".join(f"[{e.record.id}]" for e in ev)


def engine(jev, llm=None, connector=None, **kw):
    return Engine(connector or MockConnector(), jev, llm or FakeLLM(cite_all), Combiner(), Settings(), TODAY, **kw)


class EmptyConnector:
    def sources(self):
        return MockConnector().sources()

    def search(self, source, query, k):
        return []


def test_answers_with_citations_and_explanation():
    llm = FakeLLM(cite_all)
    res, trace = engine(make_jev(), llm).run("What is the current login session timeout?", budget=6)
    assert res.action == "answered"
    assert "T-01" in res.citations
    assert "P=0.81" in res.explanation


def test_confirms_with_second_source_before_stopping():
    res, trace = engine(make_jev(suff=(0.9,))).run("What is the current login session timeout?", budget=6)
    assert res.calls_used == 2
    assert [e["source"] for e in trace.of_type("retrieve")] == ["tickets", "conversations"]


def test_stops_after_one_when_only_one_useful_source():
    global SRC
    old = dict(SRC)
    SRC.update({"src_conversations": 0.05})
    try:
        res, _ = engine(make_jev(suff=(0.9,))).run("What is the current login session timeout?", budget=6)
    finally:
        SRC.clear(); SRC.update(old)
    assert res.calls_used == 1


def test_mid_ambiguity_searches_before_clarifying():
    res, _ = engine(make_jev(amb=0.8)).run("What caused slow logins and has it been fixed?", budget=6)
    assert res.action == "answered"
    assert res.calls_used >= 1


def test_retrieves_further_when_insufficient():
    res, _ = engine(make_jev(suff=(0.2, 0.9))).run("What is the current login session timeout?", budget=6)
    assert res.calls_used == 2


def test_withholds_when_no_evidence():
    llm = FakeLLM(cite_all)
    res, _ = engine(make_jev(), llm, connector=EmptyConnector()).run("parental leave policy?", budget=6)
    assert res.action == "withheld"
    assert llm.calls == []


def test_withholds_when_budget_spent_and_insufficient():
    res, _ = engine(make_jev(suff=(0.2,))).run("What is the current login session timeout?", budget=2)
    assert res.action == "withheld"
    assert res.calls_used == 2


def test_budget_one_single_call():
    res, _ = engine(make_jev(suff=(0.2,))).run("What is the current login session timeout?", budget=1)
    assert res.calls_used == 1


def test_budget_zero_withholds():
    res, _ = engine(make_jev()).run("What is the current login session timeout?", budget=0)
    assert res.action == "withheld"
    assert res.calls_used == 0


def test_clarify_on_ambiguous():
    res, _ = engine(make_jev(amb=0.9)).run("Is it fixed?", budget=6)
    assert res.action == "clarify"
    assert res.calls_used == 0


def test_clarify_after_retrieval_when_underspecified():
    res, _ = engine(make_jev(under=0.9)).run("What is the status of Atlas?", budget=6)
    assert res.action == "clarify"
    assert res.calls_used >= 1


def test_conflict_resolved_drops_loser():
    def contradict(a, b):
        return ("120" in a and "60" in b) or ("60" in a and "120" in b) or \
               ("120" in a and "100" in b) or ("100" in a and "120" in b)

    res, trace = engine(make_jev(contradict=contradict)).run("What is the API rate limit per key?", budget=6)
    assert res.action in ("answered", "answered_with_conflict")
    assert "C-04" not in res.citations
    assert trace.of_type("conflict")


def test_unresolved_conflict_answers_with_both_sides():
    def contradict(a, b):
        return True

    llm = FakeLLM(cite_all)
    jev = make_jev(contradict=contradict)
    eng = engine(jev, llm)
    eng.settings.conflict_margin = 1.0  # nothing can win
    res, _ = eng.run("What is the current login session timeout?", budget=1)
    assert res.action == "answered_with_conflict"


def test_invalid_citations_downgrade_to_withheld():
    res, _ = engine(make_jev(), FakeLLM(lambda q, ev, n: "made up [Z-9]")).run(
        "What is the current login session timeout?", budget=6)
    assert res.action == "withheld"


def test_rank_false_round_robin_no_rank_event():
    res, trace = engine(make_jev(suff=(0.2,)), rank=False).run("login timeout rate limit atlas", budget=3)
    assert [e["source"] for e in trace.of_type("retrieve")] == ["conversations", "docs", "tickets"]
    assert not trace.of_type("rank")


def test_rank_happens_before_retrieve():
    _, trace = engine(make_jev()).run("What is the current login session timeout?", budget=6)
    assert trace.of_type("rank")[0]["seq"] < trace.of_type("retrieve")[0]["seq"]


def test_trace_has_all_stages_and_parents():
    _, trace = engine(make_jev()).run("What is the current login session timeout?", budget=6)
    kinds = {e["type"] for e in trace.events}
    assert {"ambiguity", "rank", "retrieve", "score", "round", "answer"} <= kinds
    rnd = trace.of_type("round")[0]
    assert trace.of_type("retrieve")[0]["parent"] == rnd["id"]


def test_llm_failure_is_reported_not_disguised():
    class BrokenLLM(FakeLLM):
        def answer(self, q, ev, note=""):
            self.last_error = "HTTP 402: requires more credits"
            return "", []

    res, trace = engine(make_jev(), BrokenLLM(cite_all)).run("What is the current login session timeout?", budget=6)
    assert res.action == "withheld"
    assert "failed" in res.answer.lower()
    assert trace.of_type("llm_error")[0]["error"].startswith("HTTP 402")


def test_stops_when_confirming_source_has_nothing_new():
    class OnlyTickets:
        def sources(self):
            return MockConnector().sources()

        def search(self, source, query, k):
            return MockConnector().search(source, query, k) if source == "tickets" else []

    res, _ = engine(make_jev(suff=(0.9,)), connector=OnlyTickets()).run(
        "What is the current login session timeout?", budget=6)
    assert res.action == "answered"
    assert res.calls_used == 2  # tickets, then one empty confirmation; not the whole budget


def test_result_records_latency():
    res, _ = engine(make_jev()).run("What is the current login session timeout?", budget=6)
    assert res.latency_s >= 0.0


def test_sufficiency_state_includes_today():
    jev = make_jev()
    engine(jev).run("What is the current login session timeout?", budget=6)
    states = [st for st, qs in jev.calls if "sufficient" in qs]
    assert states and all("Today: 2026-10-30" in st for st in states)


def test_sufficiency_instruction_covers_yes_no_claim_questions():
    from cse.pipeline import SUFFICIENT
    assert "yes/no" in SUFFICIENT and "establishes" in SUFFICIENT


def test_answer_quoting_the_phrase_insufficient_evidence_is_not_a_refusal():
    from cse.pipeline import is_refusal
    assert is_refusal("insufficient evidence")
    assert is_refusal("Insufficient evidence.")
    assert is_refusal("Insufficient evidence in the supplied records.")
    assert not is_refusal("It must handle contradictory or insufficient evidence appropriately [U-1].")
