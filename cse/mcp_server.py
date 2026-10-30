"""The engine as an MCP server, so any MCP agent can delegate context selection.

    python -m cse.mcp_server            (stdio)
    claude mcp add context-engine -- python -m cse.mcp_server
"""

from __future__ import annotations

from functools import lru_cache

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from cse import trace as trace_store
from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors import load_connector
from cse.jev import default_decider
from cse.llm import LLMClient
from cse.pipeline import Engine

READ_ONLY = ToolAnnotations(readOnlyHint=True)
server = MCPServer(
    "context-engine",
    instructions=(
        "Answers questions from the team's docs, conversations, and tickets. It chooses which "
        "sources to search, scores the evidence, and answers with citations, asks for "
        "clarification, or withholds when evidence is insufficient."
    ),
)


@lru_cache(maxsize=1)
def _engine() -> Engine:
    s = Settings()
    path = s.report_dir / "combiner.json"
    combiner = Combiner.load(path) if path.exists() else Combiner()
    return Engine(load_connector(s), default_decider(s), LLMClient(s), combiner, s)


@server.tool(annotations=READ_ONLY)
def answer(question: str, budget: int | None = None) -> dict:
    """Answer a question with cited evidence, a clarifying question, or a reasoned refusal."""
    result, _ = _engine().run(question, budget)
    return result.model_dump()


@server.tool(annotations=READ_ONLY)
def get_trace(trace_id: str) -> dict:
    """Return the full decision trace for an earlier answer."""
    return trace_store.load(Settings().trace_dir, trace_id)


@server.tool(annotations=READ_ONLY)
def list_sources() -> list[dict]:
    """List the sources the engine can search, with their metadata."""
    return [s.model_dump() for s in load_connector(Settings()).sources()]


if __name__ == "__main__":
    server.run("stdio")
