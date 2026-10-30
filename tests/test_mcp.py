import asyncio
import sys

import pytest
from mcp import Client

from cse.connectors.budget import BudgetedConnector, BudgetExceeded
from cse.connectors.mcp_client import MCPConnector

SERVER = {"tickets": [sys.executable, "scripts/serve_sandbox_mcp.py", "--source", "tickets"]}


def test_engine_server_lists_tools():
    from cse.mcp_server import server

    async def names():
        async with Client(server) as c:
            tools = (await c.list_tools()).tools
            assert all(t.annotations.read_only_hint for t in tools)
            return {t.name for t in tools}

    assert asyncio.run(names()) == {"answer", "compare", "get_trace", "list_sources"}


@pytest.mark.parametrize("dataset, expected", [("mock", {"docs", "conversations", "tickets"}), ("company", {"people", "projects", "docs", "conversations", "tickets"})])
def test_engine_server_list_sources(monkeypatch, dataset, expected):
    monkeypatch.setenv("CSE_DATASET", dataset)
    from cse.mcp_server import server

    async def call():
        async with Client(server) as c:
            return (await c.call_tool("list_sources", {})).structured_content["result"]

    assert {s["name"] for s in asyncio.run(call())} == expected


@pytest.fixture
def mcp_conn():
    conn = MCPConnector(SERVER)
    yield conn
    conn.close()


def test_mcp_connector_roundtrip(mcp_conn):
    src = mcp_conn.sources()
    assert src[0].name == "tickets"
    assert "bug reports" in src[0].description
    recs = mcp_conn.search("tickets", "login", 2)
    assert 0 < len(recs) <= 2
    assert all(r.source == "tickets" for r in recs)


def test_mcp_connector_respects_budget(mcp_conn):
    b = BudgetedConnector(mcp_conn, limit=1)
    b.search("tickets", "login", 2)
    with pytest.raises(BudgetExceeded):
        b.search("tickets", "login", 2)
