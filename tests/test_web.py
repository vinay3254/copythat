import json
import threading
import urllib.request
from datetime import date
from http.server import ThreadingHTTPServer

import pytest

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.heuristic import HeuristicDecider
from cse.jev import FakeJev, ResilientDecider
from cse.llm import FakeLLM
from cse.web import WebApp, make_handler
from tests.test_pipeline import cite_all, make_jev


class _Healthy(FakeJev):
    disabled = False
    last_failed = False


@pytest.fixture
def server(tmp_path):
    s = Settings()
    s.trace_dir = tmp_path / "traces"
    s.report_dir = tmp_path
    app = WebApp(s, MockConnector(), Combiner(),
                 make_decider=lambda: ResilientDecider(_Healthy(make_jev().rules), HeuristicDecider()),
                 make_llm=lambda: FakeLLM(cite_all), today=date(2026, 10, 30))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, tmp_path))
    (tmp_path / "index.html").write_text("<html>ok</html>")
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, r.read()


def _post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"X-CopyThat-Request": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_serves_static_index(server):
    status, body = _get(server + "/")
    assert status == 200 and b"ok" in body


def test_meta_lists_sources_and_examples(server):
    _, body = _get(server + "/api/meta")
    meta = json.loads(body)
    assert {s["name"] for s in meta["sources"]} == {"docs", "conversations", "tickets"}
    assert meta["examples"] and "jev_model" in meta


def test_ask_returns_answer_and_panels(server):
    out = _post(server + "/api/ask", {"question": "What is the API rate limit per key?", "budget": 6, "compare": ["B1"]})
    assert out["result"]["action"] in ("answered", "answered_with_conflict")
    assert "T-09" in out["result"]["citations"]
    for key in ("ranking", "rounds", "evidence", "history", "trace", "comparisons", "records"):
        assert key in out
    assert out["comparisons"][0]["system"] == "B1"


def test_feedback_updates_priors(server):
    out = _post(server + "/api/ask", {"question": "What is the API rate limit per key?", "budget": 6})
    fb = _post(server + "/api/feedback", {"trace_id": out["result"]["trace_id"], "helpful": True})
    assert fb["ok"] and fb["priors"]


def test_rejects_empty_question(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(server + "/api/ask", {"question": "  "})
    assert e.value.code == 400


def test_blocks_path_traversal(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        _get(server + "/../../etc/passwd")
    assert e.value.code in (403, 404)


@pytest.fixture
def company_app(tmp_path):
    from cse.connectors.sqlite import SQLiteConnector
    from tests.test_sql_agent import Chat
    class AnswerChat(Chat):
        def answer(self, question, evidence, note=''):
            ids = [e.record.id for e in evidence]
            return 'Evidence ' + ' '.join(f'[{i}]' for i in ids), ids
        def clarify(self, question, readings):
            return 'Which person?'
    return WebApp(Settings(trace_dir=tmp_path / 'traces', report_dir=tmp_path), SQLiteConnector(), Combiner(),
                  make_decider=HeuristicDecider,
                  make_llm=lambda: AnswerChat('SQL: SELECT tid,body FROM tickets WHERE id=1', 'ANSWER: 45 seconds [T-00001]'))


def test_company_modes_gold_and_examples(company_app):
    q = 'What is the current Orion timeout?'
    out = company_app.ask(q, 2, [], False, mode='llm_sql')
    assert out['mode'] == 'llm_sql' and out['sql'][0]['rows']
    assert not out['ranking'] and not out['evidence']
    assert out['gold']['correct_citations'] is True
    assert out['gold']['expected_action'] == 'answered'
    assert 'gold' not in company_app.ask(q.lower(), 1, [], False, mode='llm_sql')
    both = company_app.ask(q, 2, [], False, mode='compare')
    assert set(both) == {'engine', 'long_context'}
    assert both['engine']['mode'] == 'engine'
    examples = company_app.meta()['examples']
    assert len(examples) == 6 and examples[0]['question'] == q


def test_compare_runs_in_parallel(company_app, monkeypatch):
    barrier = threading.Barrier(2, timeout=3)
    original = company_app._system
    def system(name, adaptive):
        runner, decider = original(name, adaptive)
        run = runner.run
        def sync(*args):
            barrier.wait()
            return run(*args)
        runner.run = sync
        return runner, decider
    monkeypatch.setattr(company_app, '_system', system)
    assert 'long_context' in company_app.ask('q', 1, [], False, mode='compare')


def test_rejects_invalid_mode(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(server + '/api/ask', {'question': 'q', 'mode': 'bad'})
    assert e.value.code == 400


def test_engine_row_count_matches_retrieval_trace(company_app):
    out = company_app.ask('What is the current Orion timeout?', 2)
    assert out['rows_read'] == sum(len(e['returned']) for e in out['trace'] if e['type'] == 'retrieve')
    assert out['rows_read'] > 0


@pytest.mark.parametrize('mode', ['engine', 'llm_sql', 'long_context', 'compare'])
def test_company_modes_over_http(company_app, tmp_path, mode):
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(company_app, tmp_path))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        out = _post(f'http://127.0.0.1:{httpd.server_address[1]}/api/ask',
                    {'question': 'What is the current Orion timeout?', 'budget': 2, 'mode': mode})
        if mode == 'compare':
            assert set(out) == {'engine', 'long_context'}
        else:
            assert out['mode'] == mode
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_accepts_long_research_question(server):
    q = "Do a complete history audit of the producer config acks. " * 12  # ~700 characters
    out = _post(server + "/api/ask", {"question": q, "budget": 2})
    assert "result" in out


def test_upload_list_ask_delete(server):
    req = urllib.request.Request(server + "/api/upload?name=policy.txt", data=b"The refund window is 45 days for enterprise plans.",
                                 headers={"X-CopyThat-Request": "1", "Content-Type": "application/octet-stream"})
    up = json.loads(urllib.request.urlopen(req).read())
    assert up["chunks"] == 1 and up["files"][0]["name"] == "policy.txt"
    _, body = _get(server + "/api/uploads")
    assert json.loads(body)["files"]
    _, meta = _get(server + "/api/meta")
    assert "uploads" in {s["name"] for s in json.loads(meta)["sources"]}
    pending = _post(server + '/api/uploads/delete', {'name': 'policy.txt'})['approval_required']
    _post(server + '/api/remote/approvals/' + pending['id'], {'choice': 'once'})
    out = _post(server + '/api/uploads/delete', {'name': 'policy.txt', 'approval_id': pending['id']})
    assert out['files'] == []


def test_upload_rejects_bad_type(server):
    req = urllib.request.Request(server + "/api/upload?name=x.exe", data=b"MZ", headers={"X-CopyThat-Request": "1", "Content-Type": "application/octet-stream"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 400


def test_remote_access_requires_key_and_blocks_mcp_editing(tmp_path):
    from cse.web import is_direct_local, key_ok
    assert is_direct_local("127.0.0.1", {})
    assert not is_direct_local("127.0.0.1", {"Cf-Ray": "abc"})          # came through the tunnel
    assert not is_direct_local("192.168.1.5", {})                        # another device on the network
    assert not key_ok("s3cret", {"Cookie": "cse_key=s3cret"}, "")
    assert key_ok("s3cret", {"X-CopyThat-Key": "s3cret"}, "")
    assert not key_ok("s3cret", {}, "key=s3cret")
    assert not key_ok("s3cret", {}, "") and not key_ok("s3cret", {"Cookie": "cse_key=nope"}, "")
