"""Serve one source as an MCP server over stdio.

    python scripts/serve_sandbox_mcp.py --source tickets [--data data/mock]

The tool description carries the source description and record types, which is
what the engine's source ranking reads (R2).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from cse.connectors.mock import MockConnector  # noqa: E402


def build(source: str, data: Path) -> MCPServer:
    conn = MockConnector(data)
    meta = next(s for s in conn.sources() if s.name == source)
    server = MCPServer(source, instructions=meta.description)
    description = meta.describe()

    @server.tool(description=description, annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str, k: int = 4) -> list[dict]:
        return [r.model_dump(mode="json") for r in conn.search(source, query, k)]

    return server


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] / "data/mock")
    args = ap.parse_args()
    build(args.source, args.data).run("stdio")
