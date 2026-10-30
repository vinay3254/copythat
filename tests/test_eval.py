import json
from datetime import date
from pathlib import Path

from cse.eval import action_correct, build_systems, evidence_pr, run_all
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.heuristic import HeuristicDecider
from cse.jev import FakeJev
from cse.llm import FakeLLM
from cse.types import Result
from tests.test_pipeline import cite_all, make_jev


def test_evidence_pr():
    assert evidence_pr(["A", "B"], ["A"]) == (0.5, 1.0)
    assert evidence_pr([], []) == (1.0, 1.0)
    assert evidence_pr([], ["A"]) == (0.0, 0.0)


def test_action_correct_conflict_counts_as_answered():
    r = Result(question="q", action="answered_with_conflict", answer="a")
    assert action_correct(r, "answered")
    assert not action_correct(r, "withheld")


def _run(tmp_path):
    s = Settings()
    s.trace_dir = tmp_path / "traces"
    judge = FakeJev(lambda n, q: {"type": "noul", "noul": 0.9})
    systems = build_systems(["all"], MockConnector(), make_jev(), HeuristicDecider(), FakeLLM(cite_all), s,
                            date(2026, 10, 30))
    questions = json.loads(Path("data/mock/questions.json").read_text())
    return run_all(systems, questions, 6, judge, tmp_path)


def test_evaluate_all_writes_report(tmp_path):
    _run(tmp_path)
    md = (tmp_path / "results.md").read_text()
    for name in ("B0", "B1", "engine-heuristic", "engine"):
        assert f"| {name} |" in md


def test_calibration_report_covers_every_probability(tmp_path):
    _run(tmp_path)
    md = (tmp_path / "calibration.md").read_text()
    for key in ("p_useful", "p_ambiguous", "p_support", "p_sufficient", "p_underspecified"):
        assert key in md
    assert "Scores (no label)" in md


def test_results_report_fallback_column(tmp_path):
    _run(tmp_path)
    assert "Fallback decisions" in (tmp_path / "results.md").read_text()


def test_results_report_latency_column(tmp_path):
    _run(tmp_path)
    assert "Avg latency s" in (tmp_path / "results.md").read_text()


def test_adaptive_system_learns_online(tmp_path):
    from cse.adaptive import SourcePriors
    from cse.eval import evaluate, gold_learner

    s = Settings()
    s.trace_dir = tmp_path / "traces"
    priors = SourcePriors()
    systems = build_systems(["engine-adaptive"], MockConnector(), make_jev(), HeuristicDecider(), FakeLLM(cite_all),
                            s, date(2026, 10, 30), priors=priors)
    questions = json.loads(Path("data/mock/questions.json").read_text())[:5]
    judge = FakeJev(lambda n, q: {"type": "noul", "noul": 0.9})
    evaluate(systems["engine-adaptive"], questions, 6, judge, learn=gold_learner(priors, MockConnector()))
    assert sum(priors.observations(src) for src in ("docs", "tickets", "conversations")) > 0


def test_sql_system_uses_company_connector(tmp_path):
    from cse.connectors import load_connector
    from tests.test_sql_agent import Chat
    c = load_connector(Settings(), Path('data/company'))
    systems = build_systems(['llm-sql'], c, make_jev(), HeuristicDecider(),
                            Chat('SQL: SELECT pid,name FROM people WHERE id=1', 'ANSWER: Priya [P-0001]'),
                            Settings(trace_dir=tmp_path))
    result, _ = systems['llm-sql']('Who?', 2)
    assert result.citations == ['P-0001']


def test_evaluation_refuses_service_failures(tmp_path):
    import pytest
    from cse.trace import Trace
    def broken(question, budget):
        t = Trace(question)
        t.add('llm_error', error='service unavailable')
        return Result(question=question, action='withheld', answer='failed'), t
    questions = [{'id': '1', 'question': 'q', 'answer': 'a', 'gold_evidence': [], 'expected_action': 'answered', 'query_type': 'fact'}]
    judge = FakeJev(lambda n, q: {'type': 'noul', 'noul': .9})
    with pytest.raises(RuntimeError, match='service'):
        run_all({'engine': broken}, questions, 6, judge, tmp_path)
    assert not (tmp_path / 'results.md').exists()


def test_evaluation_refuses_unavailable_judge(tmp_path):
    import pytest
    from cse.eval import evaluate
    from cse.trace import Trace
    class DisabledJudge(FakeJev):
        disabled = True
    def run(q, budget):
        return Result(question=q, action='answered', answer='a'), Trace(q)
    questions = [{'id': '1', 'question': 'q', 'answer': 'a', 'gold_evidence': [], 'expected_action': 'answered', 'query_type': 'fact'}]
    with pytest.raises(RuntimeError, match='judge'):
        evaluate(run, questions, 6, DisabledJudge(lambda n, q: {'type':'noul','noul':.9}))


def test_evaluation_reports_average_tokens_excluding_judge(tmp_path):
    from cse.eval import evaluate, write_results
    from cse.trace import Trace
    from cse.types import Usage, TokenUsage, AnswerUsage
    def run(question, budget):
        return Result(question=question, action='withheld', answer='No evidence',
                      usage=Usage(decision=TokenUsage(tokens_in=10, tokens_out=2),
                                  answer=AnswerUsage(tokens_in=20, tokens_out=4), total_tokens=36)), Trace(question)
    q = dict(id='1', question='q', answer='', gold_evidence=[], expected_action='withheld', query_type='fact')
    summary = evaluate(run, [q, q], 2, FakeJev(lambda n, q: {'noul': .9}))
    assert summary['avg_tokens'] == 36
    write_results({'engine': summary}, 2, tmp_path)
    report = (tmp_path / 'results.md').read_text()
    assert 'Avg tokens / query' in report
    assert '| 36.0 |' in report
