import re
from datetime import date

import pytest

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.sqlite import SQLiteConnector
from cse.jev import FakeJev
from cse.llm import FakeLLM
from cse.pipeline import Engine
from cse.trace import Trace
from cse.types import Result
from cse.web import WebApp


def app(tmp_path):
    return WebApp(Settings(trace_dir=tmp_path, report_dir=tmp_path), SQLiteConnector(), Combiner(),
                  lambda: None, lambda: None)


@pytest.mark.parametrize('expected,action,cites,correct', [
    ('clarify', 'clarify', ['P-0001', 'P-0002'], True),
    ('withheld', 'withheld', ['P-0001'], True),
    ('clarify', 'withheld', [], False),
    ('answered', 'answered', ['P-0001'], True),
    ('answered', 'answered', ['P-0002'], False),
])
def test_gold_action_aware(tmp_path, expected, action, cites, correct):
    web = app(tmp_path)
    web.gold['q'] = dict(expected_action=expected, answer='reference', gold_evidence=['P-0001'] if expected == 'answered' else [])
    result = Result(question='q', action=action, answer='text', citations=cites)
    out = web._response('engine', result, Trace('q'), False)
    assert out['gold']['correct_citations'] is correct


def test_human_record_options():
    from cse.clarification import record_readings
    from cse.types import Record
    conn = SQLiteConnector()
    readings = record_readings([conn.records['P-0001'], conn.records['P-0002']])
    assert any('Lead Engineer on Platform' in r for r in readings)
    assert any('Senior Engineer on Analytics' in r for r in readings)
    assert all('Priya Sharma' in r for r in readings)
    assert record_readings([conn.records['PR-0001']]) == ['Orion (active)']
    assert 'T-00001' not in record_readings([conn.records['T-00001']])[0]
    assert record_readings([Record(id='X-1', source='docs', text='[P-0001] Shared product name')]) == ['Shared product name']


def test_clarification_uses_record_labels_keeps_citations(tmp_path):
    def rules(name, q):
        if name.startswith('rel_') or name.startswith('dir_'):
            return {'score': 3}
        if name.startswith('pair_'):
            return {'choice': 'unrelated', 'probabilities': {'contradict': 0}}
        return {'noul': 0 if name == 'ambiguous' else .95}
    conn = SQLiteConnector()
    eng = Engine(conn, FakeJev(rules), FakeLLM(lambda *a: ''), Combiner(), Settings(trace_dir=tmp_path), date(2026, 10, 30))
    result, _ = eng.run('Who is Priya Sharma?', 2)
    assert result.action == 'clarify'
    assert 'Lead Engineer on Platform' in result.answer
    assert 'Senior Engineer on Analytics' in result.answer
    assert not re.search(r'P-\d+', result.answer)
    assert {'P-0001', 'P-0002'} <= set(result.citations)


def test_engine_batches_preserves_trace_and_latency(tmp_path):
    from tests.test_pipeline import make_jev, cite_all
    from cse.connectors.mock import MockConnector
    jev = make_jev()
    eng = Engine(MockConnector(), jev, FakeLLM(cite_all), Combiner(), Settings(trace_dir=tmp_path))
    events = []
    result, trace = eng.run('What is the current login session timeout?', 2, progress=lambda e, d: events.append((e, d)))
    assert result.action == 'answered'
    assert any('ambiguous' in qs and 'src_tickets' in qs for _, qs in jev.calls)
    assert any('sufficient' in qs and any(k.startswith('pair_') for k in qs) for _, qs in jev.calls)
    assert len(jev.calls) == 5  # routing + score/check in each of two rounds
    assert trace.of_type('ambiguity') and trace.of_type('rank') and trace.of_type('conflict')
    assert set(result.latency_breakdown) == {'decisions', 'retrieval', 'answer'}
    assert all(t >= 0 for t in result.latency_breakdown.values())
    assert sum(result.latency_breakdown.values()) <= result.latency_s + .02
    assert trace.of_type('latency_breakdown')
    assert any(e == 'stage' for e, _ in events)
    assert any(e == 'answer_delta' for e, _ in events)
    assert len([e for e, _ in events if e == 'usage']) == 6


def test_combined_conflict_rechecks_changed_evidence(tmp_path):
    from tests.test_pipeline import make_jev, cite_all
    from cse.connectors.mock import MockConnector
    jev = make_jev(contradict=lambda a, b: True, suff=(.9, .1))
    eng = Engine(MockConnector(), jev, FakeLLM(cite_all), Combiner(), Settings(trace_dir=tmp_path))
    result, trace = eng.run('What is the current login session timeout?', 1)
    assert trace.of_type('round')[-1]['p_sufficient'] == .1
    assert len([qs for _, qs in jev.calls if 'sufficient' in qs]) == 2


def test_web_progress_is_running_usage_and_final_response(tmp_path):
    from tests.test_pipeline import make_jev, cite_all
    from cse.connectors.mock import MockConnector
    class Metered(FakeLLM):
        def answer(self, *args):
            self.tokens_in += 100
            self.tokens_out += 20
            self.cost_usd += .001
            return super().answer(*args)
    web = WebApp(Settings(trace_dir=tmp_path, report_dir=tmp_path), MockConnector(), Combiner(), make_jev, lambda: Metered(cite_all))
    # This test measures model progress isolation; reuse has its own zero-token tests.
    web.memory.set_settings(answer_reuse=False)
    events = []
    out = web.ask('What is the current login session timeout?', 2, progress=lambda e, d: events.append((e, d)))
    usage = [d for e, d in events if e == 'usage']
    assert usage[-1]['system'] == 'engine'
    assert usage[-1]['total_tokens'] == out['result']['usage']['total_tokens'] == 120
    assert usage[-1]['total_cost_usd'] == .001
    assert ''.join(d['text'] for e, d in events if e == 'answer_delta') == out['result']['answer']


def test_parallel_web_users_isolate_progress(tmp_path):
    import concurrent.futures
    from cse.connectors.mock import MockConnector
    from tests.test_pipeline import make_jev, cite_all
    class Metered(FakeLLM):
        def answer(self, *args):
            self.tokens_in += 70
            self.tokens_out += 10
            self.cost_usd += .002
            return super().answer(*args)
    web = WebApp(Settings(trace_dir=tmp_path, report_dir=tmp_path), MockConnector(), Combiner(), make_jev, lambda: Metered(cite_all))
    # This test measures model progress isolation; reuse has its own zero-token tests.
    web.memory.set_settings(answer_reuse=False)
    def run(_):
        events = []
        out = web.ask('What is the current login session timeout?', 2, progress=lambda e, d: events.append((e, d)))
        return out, events
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(run, range(8)))
    assert len({out['result']['trace_id'] for out, _ in runs}) == 8
    for out, events in runs:
        assert out['result']['usage']['total_tokens'] == 80
        assert [d for e, d in events if e == 'usage'][-1]['total_tokens'] == 80


def test_sse_http_endpoint(server):
    import json
    import urllib.request
    req = urllib.request.Request(server + '/api/ask/stream', data=json.dumps({'question': 'login timeout', 'budget': 2}).encode(), headers={'Content-Type': 'application/json', 'X-CopyThat-Request': '1'})
    with urllib.request.urlopen(req, timeout=10) as response:
        assert response.headers['Content-Type'].startswith('text/event-stream')
        frames = response.read().decode().strip().split('\n\n')
    events = [(f.split('\n')[0][7:], json.loads(f.split('\ndata: ')[1])) for f in frames]
    assert events[0][0] == 'stage'
    assert events[-1][0] == 'done'
    assert events[-1][1]['result']['question'] == 'login timeout'
    assert any(e == 'usage' for e, _ in events)


# Reuse the real HTTP fixture rather than replacing transport with a mock.
from tests.test_web import server


def test_llm_streams_text_and_accounts_usage():
    import json
    import httpx
    from cse.llm import LLMClient
    from cse.types import Evidence, Record
    from cse.progress import observe_run, observe_client
    requests = []
    def handle(req):
        requests.append(json.loads(req.content))
        chunks = [dict(choices=[dict(delta=dict(content='The timeout '))]),
                  dict(choices=[dict(delta=dict(content='is 45s [T-1].'))]),
                  dict(choices=[], usage=dict(prompt_tokens=100, completion_tokens=12))]
        return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n', headers={'Content-Type': 'text/event-stream'})
    llm = LLMClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(handle)))
    evidence = [Evidence(record=Record(id='T-1', source='tickets', text='timeout 45s'))]
    events = []
    class Runner:
        name = 'engine'
        @observe_run
        def run(self):
            return observe_client(llm, 'answer').answer('timeout?', evidence)
    text, cites = Runner().run(progress=lambda e, d: events.append((e, d)))
    assert requests[0]['stream'] is True
    assert requests[0]['stream_options']['include_usage'] is True
    assert text == 'The timeout is 45s [T-1].' and cites == ['T-1']
    assert [d['text'] for e, d in events if e == 'answer_delta'] == ['The timeout ', 'is 45s [T-1].']
    assert llm.tokens_in == 100 and llm.tokens_out == 12 and llm.cost_usd > 0
    assert llm.estimated_calls == 1


def test_sql_progress_reports_each_call_and_latency(tmp_path):
    from tests.test_sql_agent import Chat
    from cse.sql_agent import SQLAgent
    class Metered(Chat):
        def chat(self, *args):
            self.tokens_in = getattr(self, 'tokens_in', 0) + 50
            self.tokens_out = getattr(self, 'tokens_out', 0) + 5
            self.cost_usd += .001
            return super().chat(*args)
    sql = SQLAgent(SQLiteConnector(), Metered('SQL: SELECT pid FROM people WHERE id=1', 'ANSWER: Priya [P-0001]'), Settings(trace_dir=tmp_path))
    events = []
    result, trace = sql.run('Who?', 2, progress=lambda e, d: events.append((e, d)))
    assert [d['total_tokens'] for e, d in events if e == 'usage'] == [55, 110]
    assert ''.join(d['text'] for e, d in events if e == 'answer_delta') == result.answer
    assert result.latency_breakdown['answer'] > 0
    assert result.latency_breakdown['retrieval'] > 0
    assert trace.of_type('latency_breakdown')


@pytest.mark.parametrize('status', [400, 422])
def test_stream_unsupported_falls_back_once(status):
    import httpx
    import json
    from cse.llm import LLMClient
    from cse.types import Evidence, Record
    calls = []
    def handler(req):
        body = json.loads(req.content)
        calls.append(body)
        return (httpx.Response(status) if body.get('stream') else httpx.Response(200, json={
            'choices': [{'message': {'content': 'fact [T-1]'}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 2, 'cost': .001}}))
    llm = LLMClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert llm.answer('q', [Evidence(record=Record(id='T-1', source='tickets', text='fact'))]) == ('fact [T-1]', ['T-1'])
    assert len(calls) == 2 and llm.cost_usd == .001


def test_truncated_answer_stream_does_not_return_partial_answer():
    import httpx
    from cse.llm import LLMClient
    from cse.types import Evidence, Record
    llm = LLMClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(
        200, text='data: {"choices":[{"delta":{"content":"partial [T-1]"}}]}\n\n', headers={'Content-Type': 'text/event-stream'}))))
    assert llm.answer('q', [Evidence(record=Record(id='T-1', source='tickets', text='fact'))]) == ('', [])
    assert llm.last_error


def test_decision_missing_cost_is_marked_estimated():
    import httpx
    from cse.jev import JevClient, ResilientDecider, noul
    from cse.heuristic import HeuristicDecider
    from cse.usage import snapshot, usage_delta
    client = JevClient(Settings(api_key='fake'), http=httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={'answers': {'q': {'noul': .9}}, 'usage': {'input_tokens': 15, 'output_tokens': 3}}))))
    decider = ResilientDecider(client, HeuristicDecider())
    before = (snapshot(decider), snapshot(None))
    decider.decide('s', {'q': noul('test')})
    usage = usage_delta(before, decider, None)
    assert usage.decision.estimated
    assert usage.total_tokens == 18


def test_initial_clarification_never_exposes_raw_ids(tmp_path):
    from tests.test_pipeline import make_jev
    llm = FakeLLM(lambda *a: '')
    llm.clarify = lambda *a: 'Do you mean P-0001 or P-0002 or X-9999?'
    # Routing questions span the company sources as well as ambiguity.
    decider = FakeJev(lambda name, q: {'noul': .99})
    engine = Engine(SQLiteConnector(), decider, llm, Combiner(), Settings(trace_dir=tmp_path))
    result, _ = engine.run('Which person?', 2)
    assert not re.search(r'[A-Z]+-\d+', result.answer)
    assert 'Lead Engineer on Platform' in result.answer
    assert 'Senior Engineer on Analytics' in result.answer


def test_sse_stream_error_is_terminal_and_redacted(tmp_path):
    import threading
    import json
    import urllib.request
    from http.server import ThreadingHTTPServer
    from cse.web import make_handler
    web = app(tmp_path)
    web.make_decider = lambda: (_ for _ in ()).throw(RuntimeError('private provider detail'))
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(web, tmp_path))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f'http://127.0.0.1:{httpd.server_port}/api/ask/stream',
                                     data=json.dumps({'question': 'q'}).encode(), headers={'X-CopyThat-Request': '1'})
        with urllib.request.urlopen(req) as response:
            data = response.read().decode()
        assert 'event: error' in data and 'event: done' not in data
        assert 'private provider detail' not in data
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_transient_stream_error_retries_before_text():
    import httpx
    from cse.llm import LLMClient
    from cse.types import Evidence, Record
    calls = []
    def handler(req):
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"fact [T-1]"}}]}\n\ndata: [DONE]\n\n', headers={'Content-Type': 'text/event-stream'})
    llm = LLMClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(handler)), retries=2, backoff=0)
    assert llm.answer('q', [Evidence(record=Record(id='T-1', source='tickets', text='fact'))]) == ('fact [T-1]', ['T-1'])
    assert len(calls) == 2


def test_failed_stream_retains_reported_usage_exactly_once():
    import httpx
    from cse.llm import LLMClient
    from cse.types import Evidence, Record
    data = 'data: {"choices":[],"usage":{"prompt_tokens":100,"completion_tokens":10,"cost":0.001}}\n\ndata: broken\n\n'
    llm = LLMClient(Settings(), http=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=data, headers={'Content-Type': 'text/event-stream'}))))
    assert llm.answer('q', [Evidence(record=Record(id='T-1', source='tickets', text='fact'))]) == ('', [])
    assert llm.tokens_in == 100 and llm.tokens_out == 10 and llm.cost_usd == .001


def test_adaptive_request_uses_frozen_prior_snapshot(tmp_path):
    web = app(tmp_path)
    runner, _ = web._system('engine', True)
    assert runner.priors.mean('people') == .5
    web.priors.update('people', True)
    assert runner.priors.mean('people') == .5
    assert web.priors.mean('people') == pytest.approx(2 / 3)


def test_retained_feedback_runs_are_bounded(tmp_path):
    web = app(tmp_path)
    first = None
    for i in range(1002):
        trace = Trace(f'q{i}')
        first = first or trace.id
        web._response('engine', Result(question=f'q{i}', action='withheld', answer='No evidence'), trace, False)
    assert len(web.runs) == 1000
    assert first not in web.runs


def test_grouped_citations_preserve_all_known_evidence_ids():
    from cse.llm import parse_citations
    assert parse_citations('Sources [U-G1-3, U-G1-4] and [T-1].', {'U-G1-3', 'U-G1-4', 'T-1'}) == ['U-G1-3', 'U-G1-4', 'T-1']
    assert parse_citations('Sources [U-G1-3, FAKE].', {'U-G1-3'}) == ['U-G1-3']
