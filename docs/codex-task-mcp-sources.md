# Codex task: connect CopyThat to any MCP server (Slack, GitHub, filesystem, git, ...)

Repo `copythat` (folder `context-selection-engine`). Read `README.md`, `cse/connectors/mcp_client.py`, `cse/uploads.py` (the `UploadsConnector` pattern to copy), `cse/web.py`, `frontend/src/App.tsx`. Git is read-only in your sandbox: do not commit; list changed files at the end. `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass; add tests for everything (use small fake MCP servers built with `mcp.server.mcpserver.MCPServer`, no network in tests). Never write tokens or API keys to tracked files and never print them. Do not ask questions; state assumptions at the end.

The judges require: CopyThat must pull context from real MCP servers, including **Slack** and **GitHub**, and users must be able to **add their own MCP servers**.

## 1. MCP source registry
- `mcp_sources.json` at the repo root (gitignored; ship `mcp_sources.example.json`, tracked). Each entry: `name`, `description` (used by source ranking), `transport` (`stdio` with `command`, `args`, `env`; or `http` with `url`, `headers`), `enabled`, optional `search_tool`, `query_arg`, `extra_args`, `authority_prior`, `field_map`.
- Secrets are referenced, never stored: values like `"${GITHUB_PERSONAL_ACCESS_TOKEN}"` in `env`/`headers` are filled from the process environment or `.env` at connect time. Document the needed variables in `.env.example` (empty values).
- `cse/mcp_sources.py`: `McpSourceRegistry` (load, save, add, remove, enable/disable, test) and `McpSourcesConnector(inner, registry)` that, like `UploadsConnector`, adds one source per enabled server to any dataset connector and routes `search()` to it. Record ids are prefixed per server (e.g. `GH-…`, `SL-…`, `MCP-<name>-…`) so citations and the `records` lookup work.

## 2. Generic MCP adapter (works with servers you have never seen)
- Connect with `mcp.Client` on a background loop (reuse the approach in `cse/connectors/mcp_client.py`), with timeouts and automatic reconnect; one connection per server, reused.
- **Tool selection**: use `search_tool` if configured; otherwise pick the best read-only search tool from `list_tools` (name or description contains search/query/find/list; prefer `readOnlyHint`; never call tools whose names suggest writing: create, update, delete, post, send, write, push, merge, add, remove, edit, comment, react).
- **Arguments**: fill the query into `query_arg` if set, else the first required string parameter named like query/q/text/search/keywords, else the first string parameter; add `extra_args`; respect `k` via a limit-like parameter when the schema has one.
- **Results to records**: parse structured content or JSON text: lists of objects, or objects holding a list (items, results, messages, issues, matches…). Map fields with `field_map` or heuristics: id (id, number, ts, key, url), text (body, text, content, description, message, title + body), date (created_at, updated_at, ts, date), author (user, author, login, name), url. Plain text results are split into chunks. Each record keeps its source URL in the text so answers can point to it.
- Budget: each `search` counts as one retrieval like other sources; tool discovery is free. Log every MCP call in the trace (server, tool, args without secrets, rows, ms, error).
- Safety: read-only tools only (as above); per-call timeout (10 s); cap result size; a failing server is skipped and reported, never crashes the engine.

## 3. Presets for well-known open-source servers
Ship presets in `mcp_sources.example.json` and in the UI "Add source" dialog, each with the correct command, args, needed env vars and a good description. Verify each package or image name and its search tool names from the project's own README (use the network only for that and for installing); do not guess:
- **GitHub** — the official `github/github-mcp-server` (search issues, pull requests, code); needs `GITHUB_PERSONAL_ACCESS_TOKEN`.
- **Slack** — a maintained open-source Slack MCP server (pick one, e.g. `korotovsky/slack-mcp-server`, after checking it); needs its token variables.
- **Filesystem** — `@modelcontextprotocol/server-filesystem` on a chosen folder (search by reading files and ranking locally with BM25, since its `search_files` matches names only).
- **Git** — `mcp-server-git` on a local repository (`git_log`, `git_show`).
- **Fetch / web**, **Notion**, **Linear**, **Atlassian (Jira/Confluence)**, **Google Drive** — include as presets if an open-source server exists; mark which need tokens.
Presets that need a token show as "needs token" until the variable is set.

## 4. API (`cse/web.py`)
- `GET /api/mcp/sources` (list with status: connected, tool used, last error), `GET /api/mcp/presets`, `POST /api/mcp/sources` (add or update), `POST /api/mcp/sources/delete`, `POST /api/mcp/sources/test` (connect, list tools, pick the search tool, run a sample query, return a preview of 3 records).
- Bind stays on 127.0.0.1. Validate input: `command` must be one of an allowlist (`npx`, `uvx`, `docker`, `node`, `python`, an absolute path the user confirms) and args are passed as a list, never through a shell.

## 5. UI
- A **Sources** panel (button in the header next to Upload): lists dataset sources, uploads and MCP servers with status dots; **Add source** opens presets (GitHub, Slack, Filesystem, Git, …) plus "Custom MCP server"; each server has **Test**, **Enable/disable**, **Remove**.
- Token fields in the dialog only accept the **environment variable name** (e.g. `GITHUB_PERSONAL_ACCESS_TOKEN`) and show whether it is set; the UI never receives or displays token values.
- Answers citing MCP records show the server name on the chip (e.g. `GitHub · #1234`) and the details panel shows which MCP tool was called.

## 6. Verify and report
- Tests: registry load/save, `${VAR}` substitution, tool selection (picks search tools, refuses write tools), argument filling, result mapping for list/object/text shapes, connector routing and budget, API endpoints, a failing server being skipped.
- Live, without tokens: add the **filesystem** preset on `data/kafka/` (or an exported docs folder) and the **git** preset on this repo; ask one question that CopyThat answers from each; record the answers and trace excerpts.
- GitHub and Slack: if `GITHUB_PERSONAL_ACCESS_TOKEN` / the Slack variables are set in the environment, test them live; otherwise leave them configured but disabled and say exactly which variables the owner must set.
- Update README (an "MCP sources" section: how to add Slack/GitHub/custom servers) and `.env.example`.
- Final message: changed files, presets with verified package names, live test results, variables the owner must set, assumptions, anything not done.
