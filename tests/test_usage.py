import httpx
import pytest

from cse.config import Settings
from cse.jev import JevClient, ResilientDecider, FakeJev, noul
from cse.llm import LLMClient
from cse.baseline import NaiveBaseline
from cse.pipeline import Engine
from cse.calibrate import Combiner
from cse.connectors.mock import MockConnector
from tests.test_pipeline import make_jev
from cse.sql_agent import SQLAgent
from cse.connectors.sqlite import SQLiteConnector


def client(usages, **settings):
    replies = iter(usages)
    return LLMClient(Settings(**settings), http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={'choices': [{'message': {'content': 'answer'}}], 'usage': next(replies)}))))


def test_llm_accumulates_reported_and_estimated_cost():
    c = client([{'prompt_tokens': 1000, 'completion_tokens': 200},
                {'prompt_tokens': 10, 'completion_tokens': 5, 'cost': 0},
                {'prompt_tokens': 20, 'completion_tokens': 10, 'cost': None}], llm_price_in=.3, llm_price_out=2.5)
    c.chat([], 10)
    assert (c.tokens_in, c.tokens_out) == (1000, 200)
    assert c.cost_usd == pytest.approx(.0008)
    assert c.estimated_calls == 1
    c.chat([], 10)
    assert c.cost_usd == pytest.approx(.0008)
    assert c.estimated_calls == 1
    c.chat([], 10)
    assert c.cost_usd == pytest.approx(.000831)
    assert c.estimated_calls == 2


def test_decision_wrapper_exposes_usage():
    primary = JevClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={'answers': {'q': {'noul': .1}}, 'usage': {'input_tokens': 21, 'output_tokens': 3, 'cost': .001}}))))
    c = ResilientDecider(primary, FakeJev(lambda n, q: {}))
    for _ in range(2):
        c.decide('state', {'q': noul('x')})
    assert (c.tokens_in, c.tokens_out, c.cost_usd) == (42, 6, .002)


@pytest.mark.parametrize('kind', ['engine', 'B1', 'B0', 'sql', 'clarify'])
def test_usage_is_per_run_including_early_returns(kind, tmp_path):
    from cse.llm import FakeLLM
    from tests.test_pipeline import cite_all
    class MeteredLLM(FakeLLM):
        tokens_in = 0
        tokens_out = 0
        estimated_calls = 0
        def charge(self):
            self.tokens_in += 100
            self.tokens_out += 20
            self.cost_usd += .002
            self.estimated_calls += 1
        def answer(self, *args):
            self.charge()
            return super().answer(*args)
        def clarify(self, *args):
            self.charge()
            return super().clarify(*args)
        def chat(self, *args):
            self.charge()
            return 'ANSWER: insufficient evidence'
    llm = MeteredLLM(cite_all)
    jev = make_jev()
    original = jev.decide
    jev.tokens_in = jev.tokens_out = 0
    def decide(*args, **kwargs):
        jev.tokens_in += 10
        jev.tokens_out += 2
        jev.cost_usd += .001
        if kind == 'clarify':
            return {'ambiguous': {'noul': 1.0}}
        return original(*args, **kwargs)
    jev.decide = decide
    s = Settings(trace_dir=tmp_path)
    conn = MockConnector()
    if kind == 'sql':
        runner = SQLAgent(SQLiteConnector(), llm, s)
    elif kind == 'B0':
        runner = NaiveBaseline(conn, llm, s)
    else:
        runner = Engine(conn, jev, llm, Combiner(), s, rank=kind != 'B1')
    for _ in range(2):
        result, trace = runner.run('What is the current login session timeout?', budget=2)
        u = result.usage
        assert u.answer.tokens_in == 100
        assert u.answer.tokens_out == 20
        assert u.answer.estimated
        assert u.total_tokens == u.decision.tokens_in + u.decision.tokens_out + 120
        assert result.cost_usd == u.total_cost_usd == pytest.approx(u.decision.cost_usd + .002)
        assert bool(u.decision.tokens_in) == (kind not in ('B0', 'sql'))


def test_estimated_flag_does_not_leak_between_queries():
    from cse.usage import snapshot, usage_delta
    c = client([{'prompt_tokens': 10}, {'prompt_tokens': 20, 'completion_tokens': 2, 'cost': .005}])
    first = (snapshot(None), snapshot(c))
    c.chat([], 10)
    assert usage_delta(first, None, c).answer.estimated
    second = (snapshot(None), snapshot(c))
    c.chat([], 10)
    u = usage_delta(second, None, c)
    assert not u.answer.estimated
    assert u.total_tokens == 22
    assert u.total_cost_usd == .005


def test_missing_usage_and_failures_have_zero_tokens():
    c = client([None])
    c.chat([], 10)
    assert c.tokens_in == c.tokens_out == c.cost_usd == 0
    failed = LLMClient(Settings(), retries=0, http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(402))))
    assert failed.chat([], 10) == ''
    assert failed.tokens_in == failed.tokens_out == failed.cost_usd == failed.estimated_calls == 0


def test_price_settings_from_environment(monkeypatch):
    monkeypatch.setenv('LLM_PRICE_IN', '1.2')
    monkeypatch.setenv('LLM_PRICE_OUT', '3.4')
    assert Settings().llm_price_in == 1.2
    assert Settings().llm_price_out == 3.4
