from datetime import date

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.llm import FakeLLM
from cse.pipeline import Engine
from cse.ui_data import evidence_rows, outcome_style, ranking_rows, round_rows
from tests.test_pipeline import cite_all, make_jev


def _trace(question="What is the API rate limit per key?", **jev):
    def contradict(a, b):
        nums = [n for n in ("120", "100", "60") if n in a], [n for n in ("120", "100", "60") if n in b]
        return bool(nums[0] and nums[1] and nums[0] != nums[1])

    eng = Engine(MockConnector(), make_jev(contradict=contradict, **jev), FakeLLM(cite_all), Combiner(), Settings(),
                 date(2026, 10, 30))
    return eng.run(question, budget=6)


def test_ranking_rows_sorted_with_skip_flag():
    _, t = _trace()
    rows = ranking_rows(t, floor=0.15)
    assert [r["source"] for r in rows] == ["tickets", "conversations", "docs"]
    assert rows[-1]["skipped"] is True and rows[0]["skipped"] is False


def test_evidence_rows_have_scores_and_status():
    res, t = _trace()
    rows = evidence_rows(t, MockConnector().records, res.citations)
    by = {r["id"]: r for r in rows}
    assert "T-09" in by
    r = by["T-09"]
    assert {"relevance", "directness", "authority", "freshness", "credibility", "p_support", "status", "text"} <= set(r)
    assert by["T-09"]["status"] == "cited"
    assert any(r["status"].startswith("lost conflict") for r in rows)


def test_round_rows_one_per_round():
    _, t = _trace()
    rows = round_rows(t)
    assert rows and {"source", "new", "p_sufficient", "decision"} <= set(rows[0])


def test_outcome_style_known_actions():
    for a in ("answered", "answered_with_conflict", "clarify", "withheld"):
        label, color = outcome_style(a)
        assert label and color


def test_support_history_one_row_per_record_per_round():
    from cse.ui_data import support_history
    _, t = _trace()
    rows = support_history(t)
    assert rows and {"step", "id", "p_support"} <= set(rows[0])
    assert max(r["step"] for r in rows) == len(t.of_type("support"))
