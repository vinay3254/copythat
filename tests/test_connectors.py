import json
from pathlib import Path

import pytest

from cse.connectors.budget import BudgetedConnector, BudgetExceeded
from cse.connectors.mock import MockConnector
from cse.trace import Trace


def test_mock_has_three_sources():
    assert {s.name for s in MockConnector().sources()} == {"docs", "conversations", "tickets"}


def test_budget_counts_and_blocks():
    b = BudgetedConnector(MockConnector(), limit=2)
    b.search("tickets", "login", 2)
    b.search("docs", "login", 2)
    with pytest.raises(BudgetExceeded):
        b.search("docs", "login", 2)
    assert b.calls == 2


def test_budget_zero_blocks_first_call():
    b = BudgetedConnector(MockConnector(), limit=0)
    with pytest.raises(BudgetExceeded):
        b.search("tickets", "login", 2)


def test_token_budget_truncates():
    b = BudgetedConnector(MockConnector(), limit=99, unit="tokens", token_limit=50)
    got = []
    try:
        for _ in range(10):
            got += b.search("tickets", "login rate limit atlas", 4)
    except BudgetExceeded:
        pass
    assert sum(len(r.text) // 4 for r in got) <= 50
    assert b.tokens <= 50


def test_sources_not_counted():
    b = BudgetedConnector(MockConnector(), limit=1)
    b.sources()
    assert b.calls == 0


def test_retrieve_events_logged():
    t = Trace("q")
    b = BudgetedConnector(MockConnector(), limit=3, trace=t)
    b.search("tickets", "login", 2)
    ev = t.of_type("retrieve")[0]
    assert ev["source"] == "tickets"
    assert ev["calls"] == 1


def test_questions_reference_existing_records():
    data = Path("data/mock")
    ids = {r["id"] for r in json.loads((data / "records.json").read_text())}
    for q in json.loads((data / "questions.json").read_text()):
        assert set(q["gold_evidence"]) <= ids, q["id"]
