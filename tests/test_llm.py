import json

import httpx

from cse.config import Settings
from cse.llm import FakeLLM, LLMClient, parse_citations
from cse.types import Evidence


def test_parse_citations_keeps_order_and_dedupes():
    assert parse_citations("A [T-1] B [D-2] [T-1]", {"T-1", "D-2"}) == ["T-1", "D-2"]


def test_invalid_citations_dropped():
    assert parse_citations("[X-9] and [T-1]", {"T-1"}) == ["T-1"]


def test_answer_uses_chat_endpoint(records):
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "It is 30s [T-1] [Z-0]."}}],
                                         "usage": {"cost": 0.0002}})

    llm = LLMClient(Settings(api_key="k"), http=httpx.Client(transport=httpx.MockTransport(handler)), backoff=0)
    text, cites = llm.answer("timeout?", [Evidence(record=records[0])])
    assert seen["url"].endswith("/v1/chat/completions")
    assert "[T-1]" in json.dumps(seen["body"])
    assert cites == ["T-1"]
    assert llm.cost_usd == 0.0002


def test_answer_failure_returns_empty(records):
    llm = LLMClient(Settings(api_key="k"), http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))), backoff=0)
    assert llm.answer("q", [Evidence(record=records[0])]) == ("", [])


def test_fake_llm(records):
    f = FakeLLM(lambda q, ev, note: f"x [{ev[0].record.id}]")
    assert f.answer("q", [Evidence(record=records[0])]) == ("x [T-1]", ["T-1"])


def test_answer_sends_max_tokens(records):
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok [T-1]"}}]})

    s = Settings(api_key="k")
    LLMClient(s, http=httpx.Client(transport=httpx.MockTransport(handler))).answer("q", [Evidence(record=records[0])])
    assert seen["body"]["max_tokens"] == s.answer_max_tokens


def test_failure_records_last_error(records):
    llm = LLMClient(Settings(api_key="k"), http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(402, json={"error": {"message": "requires more credits"}}))), backoff=0)
    llm.answer("q", [Evidence(record=records[0])])
    assert "402" in llm.last_error


def test_llm_uses_its_own_endpoint_and_key(records):
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok [T-1]"}}]})

    s = Settings(api_key="jev-key", llm_base_url="http://127.0.0.1:20128", llm_api_key="llm-key")
    LLMClient(s, http=httpx.Client(transport=httpx.MockTransport(handler))).answer("q", [Evidence(record=records[0])])
    assert seen["url"] == "http://127.0.0.1:20128/v1/chat/completions"
    assert seen["auth"] == "Bearer llm-key"


def test_llm_key_falls_back_to_openrouter_key():
    s = Settings(api_key="jev-key", llm_api_key="")
    assert s.llm_key == "jev-key"


def test_chat_preserves_conversation_and_token_limit():
    seen = {}
    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json={'choices': [{'message': {'content': 'ANSWER: done'}}]})
    messages = [{'role': 'system', 'content': 'schema'}, {'role': 'user', 'content': 'q'},
                {'role': 'assistant', 'content': 'SQL: SELECT 1'}, {'role': 'user', 'content': 'rows'}]
    llm = LLMClient(Settings(api_key='fake'), http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert llm.chat(messages, 123) == 'ANSWER: done'
    assert seen['messages'] == messages and seen['max_tokens'] == 123


def test_llm_requests_bypass_router_cache(records):
    """Honest comparisons: a router must not answer from a response cache."""
    seen = {}

    def handler(req):
        seen["h"] = req.headers.get("x-omniroute-no-cache")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok [T-1]"}}]})

    LLMClient(Settings(api_key="k"), http=httpx.Client(transport=httpx.MockTransport(handler))).answer("q", [Evidence(record=records[0])])
    assert seen["h"] == "true"


def test_transcribe_image_sends_data_url():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "TIMEOUT = 45 SECONDS"}}]})

    llm = LLMClient(Settings(api_key="k"), http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert llm.transcribe_image("QUJD") == "TIMEOUT = 45 SECONDS"
    part = seen["body"]["messages"][-1]["content"][1]
    assert part["type"] == "image_url" and part["image_url"]["url"] == "data:image/png;base64,QUJD"
