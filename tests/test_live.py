import pytest

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.jev import JevClient
from cse.llm import LLMClient
from cse.pipeline import Engine


@pytest.mark.live
def test_live_engine_on_mock():
    s = Settings()
    if not s.api_key:
        pytest.skip("no key")
    eng = Engine(MockConnector(), JevClient(s), LLMClient(s), Combiner(), s)
    res, _ = eng.run("What is the current login session timeout?", budget=6)
    assert res.action == "answered", res
    assert res.cost_usd < 0.01
