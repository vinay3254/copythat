# MCP source verification

Real local stdio servers were used. The engine used `HeuristicDecider` and a deterministic local extractive writer (`FakeLLM` callback), so no remote answer/decision API was called. This validates retrieval, scoring, budget, citation lookup and trace integration; it is not a live generative-model quality evaluation.

## filesystem

**Question:** How many citeable records are in the slice?

**Answer:** The slice contains 1,035 citeable records. [MCP-filesystem--home-vinay-context-selection-engine-data-kafka-README.md:0-557f911f]

Action: `answered`. Retrieval budget: 1/1. Citation records resolved through the connector's merged `records` mapping.

Trace excerpt:

```json
[
  {
    "server": "filesystem",
    "tool": "list_tools",
    "args": {},
    "rows": 14,
    "ms": 7.48,
    "error": null
  },
  {
    "server": "filesystem",
    "tool": "directory_tree",
    "args": {
      "path": "/home/vinay/context-selection-engine/data/kafka"
    },
    "rows": 3,
    "ms": 35.63,
    "error": null
  },
  {
    "server": "filesystem",
    "tool": "read_text_file",
    "args": {
      "path": "/home/vinay/context-selection-engine/data/kafka/README.md",
      "head": 200
    },
    "rows": 1,
    "ms": 5.58,
    "error": null
  },
  {
    "server": "filesystem",
    "tool": "read_text_file",
    "args": {
      "path": "/home/vinay/context-selection-engine/data/kafka/build_stats.json",
      "head": 200
    },
    "rows": 1,
    "ms": 2.73,
    "error": null
  },
  {
    "server": "filesystem",
    "tool": "read_text_file",
    "args": {
      "path": "/home/vinay/context-selection-engine/data/kafka/questions.json",
      "head": 200
    },
    "rows": 2,
    "ms": 3.37,
    "error": null
  }
]
```

## git

**Question:** What is the commit history?

**Answer:** Commit history: Commit: 7fd081b7455e518ae92b4972e14aa1d6a0c6c57f Author: vinay3254 Date: 2026-10-30 23:29:21+05:30 Message: feat: read scanned PDFs (no text layer) page by page with the vision model
Source: file:///home/vinay/context-selection-engine [MCP-git-7a646d9f7e2c7cdd-cb7ddac6]

Action: `answered`. Retrieval budget: 1/1. Citation records resolved through the connector's merged `records` mapping.

Trace excerpt:

```json
[
  {
    "server": "git",
    "tool": "list_tools",
    "args": {},
    "rows": 12,
    "ms": 3.23,
    "error": null
  },
  {
    "server": "git",
    "tool": "git_log",
    "args": {
      "repo_path": "/home/vinay/context-selection-engine",
      "max_count": 1
    },
    "rows": 1,
    "ms": 15.34,
    "error": null
  }
]
```

## Credentials and remaining live checks

GitHub and Slack credentials were absent: `GITHUB_PERSONAL_ACCESS_TOKEN`, `SLACK_MCP_XOXP_TOKEN`, `SLACK_MCP_XOXC_TOKEN`, and `SLACK_MCP_XOXD_TOKEN` were all unset. GitHub issues/PR/code presets and Slack are configured in the ignored registry and disabled. Set `GITHUB_PERSONAL_ACCESS_TOKEN` and `SLACK_MCP_XOXP_TOKEN` (or configure both Slack browser variables), then Test and Enable. The filesystem and git entries remain configured and enabled. No credential values were written to tracked files or printed.

Optional token services were not tested live. Their package names/configuration were checked against upstream READMEs (Slack command configuration is in the README-linked setup guide). Notion and Atlassian intentionally discover a safe search tool instead of guessing undocumented tool names. Their successful workspace searches still require owner credentials and, when needed, extra schema arguments. Linear upstream is deprecated. Google Drive requires interactive OAuth setup before using its preset.

## Assumptions and limits

- HTTP means Streamable HTTP; interactive OAuth negotiation and legacy SSE-only endpoints are not implemented. Custom headers support pre-provisioned authentication.
- Generic results retain source URLs when supplied by the server; filesystem/git attach local file URLs. Plain text servers may not supply structured dates/authors.
- Filesystem search uses bounded text reads (40 files, first 200 lines / 20,000 characters each), not a full recursive content index.
- Each search counts once, including multi-call filesystem retrieval. Discovery costs zero retrievals.
- Registry credentials use process/.env references. Default WebApp datasets share one registry; SQL mode remains database-only.
- No commits or other git mutations were performed. Concurrent unrelated workspace edits were preserved.

## Automated verification

- `.venv/bin/pytest -q`: **243 passed, 2 deselected** (repository default selection).
- `cd frontend && npm run build`: passed.
- `CSE_CHROMIUM_PATH=/opt/google/chrome/chrome npm --prefix frontend run test:e2e -- mcp-sources.spec.ts --timeout=30000`: two browser tests cover source lifecycle/environment-name validation and MCP citation/tool details.
- `git diff --check`: passed.
- MCP unit/integration tests use small in-process or local stdio `MCPServer` instances. HTTP transport configuration is exercised through an in-memory transport; no external services are called by these tests.
- Review findings fixed with regression tests: credential redaction for neutrally named variable and argument references, queued-request expiry/cancellation, source-name collision handling, malformed JSON request bodies, nullable query schemas and camelCase limits.

## Changed files for this task

- `.env.example`, `.gitignore`, `README.md`, `requirements.txt`
- `mcp_sources.example.json` (new); `mcp_sources.json` (ignored local live configuration)
- `cse/mcp_sources.py` (new), `cse/connectors/budget.py`, `cse/web.py`
- `frontend/src/App.tsx`, `frontend/src/index.css`, `frontend/src/lib/api.ts`
- `frontend/src/components/McpSourcesPanel.tsx` (new), `frontend/src/components/DetailsPanel.tsx`
- `frontend/tests/mcp-sources.spec.ts` (new)
- `tests/conftest.py`, `tests/test_mcp_sources.py` (new), `tests/fixtures/mcp_source_server.py` (new)
- `docs/superpowers/plans/2026-10-30-mcp-sources.md` (new), this verification report (new)
- `web/index.html`, rebuilt `web/assets/index-rNB9WfEu.js` and `web/assets/index-vkJiP4ck.css`; replaced the previous `index-zsCYrwYu.js` / `index-rN47w01o.css` bundles.

An unrelated concurrent change to `frontend/src/components/ui/ai-chat-input.tsx` was left intact. The generated build reflects the current shared workspace. No git commit was made by this task.
