# CopyThat Memory implementation plan

Spec: `docs/codex-task-memory.md`.

Implement inline in the supplied workspace, without questions or git writes, as requested.

1. Write failing store, capture, connector and reuse tests. Implement `cse/memory.py`: secure SQLite/FTS5 facts, settings and answer snapshots; dynamic connector mapping; conservative connector validation.
2. Write failing pipeline tests. Integrate explicit capture before retrieval, memory-aware ambiguity decisions, cited disambiguation and safe answer reuse with trace events.
3. Write failing HTTP tests. Share the store across datasets, add validated CRUD/settings endpoints, and require remote approval for delete/clear.
4. Add a Memory panel, message save actions, toast and brain citations. Verify browser behavior with fake services where available.
5. Document Memory in README; run `.venv/bin/pytest -q` and `cd frontend && npm run build`; review the diff and list changed files, results, usage and assumptions.

Review focus: stale or removed citations, unavailable connectors, dataset isolation, disabled settings, remote destructive requests, literal FTS input, and concurrent access. Reuse must fail closed where connector freshness cannot be established.
