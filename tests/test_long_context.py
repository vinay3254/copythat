

def test_dataset_too_big_for_one_prompt_says_so_without_calling():
    from cse.config import Settings
    from cse.connectors.mock import MockConnector
    from cse.llm import FakeLLM
    from cse.long_context import LongContext
    llm = FakeLLM(lambda q, ev, n: "x")
    s = Settings(); s.long_context_max_tokens = 10
    res, _ = LongContext(MockConnector(), llm, s).run("anything")
    assert res.action == "withheld" and "too large" in res.answer.lower()
    assert llm.calls == []
