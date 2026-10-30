import json

import httpx
import pytest

from cse.config import Settings
from cse.jev import FakeJev, JevClient, choice, noul, score
from cse.trace import Trace


@pytest.fixture(autouse=True)
def isolated_fallback_keys(monkeypatch):
    monkeypatch.delenv("OPENROUTER_FALLBACK_KEYS", raising=False)


def _client(handler):
    s = Settings(api_key="k")
    return JevClient(s, http=httpx.Client(transport=httpx.MockTransport(handler)), backoff=0)


def test_decide_posts_to_decisions_endpoint():
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.5}}, "usage": {}})

    _client(handler).decide("s", {"q": noul("x")})
    assert seen["url"].endswith("/alpha/decisions")
    assert {"model", "state", "questions"} <= set(seen["body"])


def test_decide_returns_answers_and_tracks_cost():
    def handler(req):
        return httpx.Response(
            200, json={"answers": {"q": {"type": "noul", "noul": 0.81}}, "usage": {"cost": 0.00001}}
        )

    c = _client(handler)
    assert c.decide("s", {"q": noul("x")})["q"]["noul"] == 0.81
    assert c.cost_usd == 0.00001


def test_decide_falls_back_after_retries():
    count = {"n": 0}

    def handler(req):
        count["n"] += 1
        return httpx.Response(500)

    t = Trace("q")
    out = _client(handler).decide("s", {"q": noul("x")}, trace=t)
    assert out == {"q": {"type": "noul", "noul": 0.5}}
    assert count["n"] == 3
    assert len(t.of_type("fallback")) == 1


def test_fallback_shapes_for_choice_and_score():
    c = _client(lambda req: httpx.Response(500))
    out = c.decide("s", {"c": choice("x", {"a": "", "b": ""}), "s": score("x", ["0", "1", "2"])})
    assert out["c"]["choice"] == "a"
    assert out["c"]["probabilities"] == {"a": 0.5, "b": 0.5}
    assert out["s"]["score"] == 1.0


def test_helpers_build_correct_shapes():
    assert score("x", ["a", "b"])["criteria"] == ["a", "b"]
    assert isinstance(choice("x", {"a": "A"})["criteria"], dict)


def test_meta_not_sent():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.5}}, "usage": {}})

    _client(handler).decide("s", {"q": noul("x", meta={"query": "y"})})
    assert "meta" not in seen["body"]["questions"]["q"]


def test_fake_jev_records_calls():
    f = FakeJev(lambda name, q: {"type": "noul", "noul": 0.9})
    assert f.decide("s", {"q": noul("x")})["q"]["noul"] == 0.9
    assert len(f.calls) == 1


@pytest.mark.live
def test_live_noul():
    s = Settings()
    if not s.api_key:
        pytest.skip("no key")
    out = JevClient(s).decide("Query: why is login slow? Source: bug tickets.", {"q": noul("Will this source help?")})
    assert 0 <= out["q"]["noul"] <= 1


def test_jev_disables_on_credit_error():
    count = {"n": 0}

    def handler(req):
        count["n"] += 1
        return httpx.Response(402, json={"error": {"message": "Insufficient credits"}})

    c = _client(handler)
    c.decide("s", {"q": noul("x")})
    assert c.disabled and c.last_failed
    c.decide("s", {"q": noul("x")})
    assert count["n"] == 1  # no retries on 402, no calls once disabled


def test_resilient_switches_to_backup_and_logs():
    from cse.jev import ResilientDecider

    primary = _client(lambda req: httpx.Response(402, json={}))
    backup = FakeJev(lambda name, q: {"type": "noul", "noul": 0.77})
    d = ResilientDecider(primary, backup)
    t = Trace("q")
    assert d.decide("s", {"q": noul("x")}, t)["q"]["noul"] == 0.77
    assert t.of_type("decider_switch")[0]["to"] == "heuristic"
    assert d.fallbacks == 1


def test_resilient_uses_primary_when_healthy():
    from cse.jev import ResilientDecider

    primary = _client(lambda req: httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.3}}, "usage": {}}))
    d = ResilientDecider(primary, FakeJev(lambda n, q: {"type": "noul", "noul": 0.9}))
    assert d.decide("s", {"q": noul("x")})["q"]["noul"] == 0.3
    assert d.fallbacks == 0


def test_switches_to_fallback_key_on_credit_error(monkeypatch):
    monkeypatch.setenv("OPENROUTER_FALLBACK_KEYS", "k2, k3")
    seen = []

    def handler(req):
        key = req.headers["authorization"].split()[-1]
        seen.append(key)
        if key in ("k", "k2"):
            return httpx.Response(402, json={"error": {"message": "Insufficient credits"}})
        return httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.7}}, "usage": {}})

    c = _client(handler)
    assert c.decide("s", {"q": noul("x")})["q"]["noul"] == 0.7
    assert seen == ["k", "k2", "k3"] and not c.disabled
    c.decide("s", {"q": noul("x")})
    assert seen[-1] == "k3"  # stays on the working key


def test_disabled_only_when_every_key_fails(monkeypatch):
    monkeypatch.setenv("OPENROUTER_FALLBACK_KEYS", "k2")
    c = _client(lambda req: httpx.Response(402, json={}))
    c.decide("s", {"q": noul("x")})
    assert c.disabled
