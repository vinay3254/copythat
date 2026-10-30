"""Connector over MCP servers (one server per source).

Each server exposes a `search(query, k)` tool whose description is the source
metadata used for ranking. Like the OpenHands MCPClient, async MCP sessions run
on a background event loop so the synchronous pipeline can call them.
"""

from __future__ import annotations

import asyncio
import threading
from contextlib import AsyncExitStack

from mcp import Client, StdioServerParameters

from cse.types import Record, Source


class MCPConnector:
    def __init__(self, servers: dict[str, list[str]], timeout: float = 30.0) -> None:
        self.servers = servers
        self.timeout = timeout
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._stack: AsyncExitStack | None = None
        self._clients: dict[str, Client] = {}
        self._sources: list[Source] | None = None
        self._run(self._connect())

    def _run(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(self.timeout)

    async def _connect(self) -> None:
        self._stack = AsyncExitStack()
        for name, argv in self.servers.items():
            params = StdioServerParameters(command=argv[0], args=argv[1:])
            self._clients[name] = await self._stack.enter_async_context(Client(params))

    async def _discover(self) -> list[Source]:
        out = []
        for name, client in self._clients.items():
            tools = {t.name: t for t in (await client.list_tools()).tools}
            desc = tools["search"].description if "search" in tools else ""
            out.append(Source(name=name, description=desc or name))
        return out

    def sources(self) -> list[Source]:
        if self._sources is None:  # discovery is cached and never counts against the budget
            self._sources = self._run(self._discover())
        return list(self._sources)

    def search(self, source: str, query: str, k: int) -> list[Record]:
        client = self._clients.get(source)
        if client is None:
            return []
        result = self._run(client.call_tool("search", {"query": query, "k": k}))
        if result.is_error:
            raise RuntimeError(f"MCP search failed on {source}: {result.content}")
        rows = (result.structured_content or {}).get("result", [])
        return [Record(**row) for row in rows]

    def close(self) -> None:
        if self._stack is not None:
            try:
                self._run(self._stack.aclose())
            except Exception:
                pass
            self._stack = None
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
