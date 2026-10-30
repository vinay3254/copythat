# MCP Sources Implementation Plan

**Goal:** Connect arbitrary read-only MCP context sources to CopyThat.
**Architecture:** A persisted registry owns validated configs and reusable background-loop clients. A connector wrapper merges sources and records; request-local trace context captures MCP calls. The existing web API and Sources dialog expose management and presets.
**Tech Stack:** Python MCP SDK, React, TypeScript, BM25.
**Spec:** docs/codex-task-mcp-sources.md

## Constraints
No git mutations. No secret values in configs, responses or traces. Ten-second call timeout. Tests use in-process MCPServer, without network. Required checks: `.venv/bin/pytest -q`, frontend `npm run build`.

## Review Focus
Missing credentials; malicious tool names; malformed or oversized responses; failed or timed-out servers; updates while clients are connected.

- [x] Registry, substitution, validation, selection, argument and mapping tests; implement registry and generic adapter.
- [x] Connector routing, budget and trace tests; implement wrapper and request-local trace integration.
- [x] Verify upstream preset READMEs; ship presets and variable documentation.
- [x] API tests; implement list/add/update/delete/test and shared registry across datasets.
- [x] Sources management UI, citation labels, tool details; build frontend.
- [x] Full suite and live filesystem/git checks; document results and assumptions.
