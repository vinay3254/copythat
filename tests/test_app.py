"""Smoke test the Streamlit app with fakes, no network."""

from streamlit.testing.v1 import AppTest

import cse.jev
import cse.llm
from cse.heuristic import HeuristicDecider
from cse.jev import FakeJev, ResilientDecider
from tests.test_pipeline import cite_all, make_jev


class _HealthyFake(FakeJev):
    disabled = False
    last_failed = False


def test_app_renders_and_answers(monkeypatch):
    monkeypatch.setattr(cse.jev, "default_decider",
                        lambda s: ResilientDecider(_HealthyFake(make_jev().rules), HeuristicDecider()))
    monkeypatch.setattr(cse.llm, "LLMClient", lambda s: cse.llm.FakeLLM(cite_all))
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.run()
    assert not at.exception
    at.text_input[0].set_value("What is the API rate limit per key?").run()
    next(b for b in at.button if b.label == "Run").click().run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert {"Retrieval calls", "Latency", "Fallback decisions"} <= set(labels)


def test_feedback_buttons_work(monkeypatch, tmp_path):
    monkeypatch.setattr(cse.jev, "default_decider",
                        lambda s: ResilientDecider(_HealthyFake(make_jev().rules), HeuristicDecider()))
    monkeypatch.setattr(cse.llm, "LLMClient", lambda s: cse.llm.FakeLLM(cite_all))
    monkeypatch.setenv("CSE_REPORT_DIR", str(tmp_path))
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.run()
    at.text_input[0].set_value("What is the API rate limit per key?").run()
    next(b for b in at.button if b.label == "Run").click().run()
    next(b for b in at.button if b.label.startswith("👍")).click().run()
    assert not at.exception
    assert any("priors updated" in s.value for s in at.success)
