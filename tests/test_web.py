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
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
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
