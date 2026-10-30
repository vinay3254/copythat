# Codex task: CopyThat Memory (remembered across all chats)

Repo `copythat`. Read `README.md`, `cse/uploads.py` (copy its `UploadsConnector` pattern), `cse/pipeline.py`, `cse/web.py`, the new `cse/remote/` modules, `frontend/src/App.tsx`. Git is read-only in your sandbox: do not commit; list changed files at the end. `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass; add tests for everything. Do not ask questions; state assumptions at the end.

## 1. User memory (facts the user wants kept)
- `cse/memory.py`: `MemoryStore` in SQLite + FTS5 at `reports/memory.db` (gitignored, 0600): `add(text, source="user"|"auto", pinned=False)`, `update`, `delete`, `clear`, `list`, `search(query, k)`; ids `MEM-<n>`.
- Capture: messages starting with "remember", "note that", "from now on" are stored (the text after the trigger) and acknowledged without running retrieval; a "Remember this" action on any user message or answer stores it too. No silent capture of anything else.
- `MemoryConnector(inner, store)` adds a source `memory` ("Facts and preferences the user asked CopyThat to remember") when memories exist; high authority (0.95), freshness from its date. Memories are cited like any record (`[MEM-3]`).
- Use memory to resolve ambiguity: when a clarifying question would be asked and a memory clearly disambiguates (e.g. "Priya means Priya Sharma in Platform"), answer instead and cite the memory. Test this with fakes.

## 2. Answer memory (reuse past answers safely)
- Store each answered question (normalised text, dataset, answer, citations, record versions/dates, timestamp).
- On a new question, find a near-duplicate from the same dataset (FTS + token overlap >= 0.85, or exact match). Reuse it only if every cited record still exists and no newer record on the same topic has appeared since (check via the connector); never reuse `clarify`, `withheld` or `answered_with_conflict` results; mark the answer "From memory · checked <time>" with near-zero tokens. Otherwise run normally. Setting to disable answer reuse.
- Trace events `memory_hit` / `memory_miss` with the reason.

## 3. API and UI
- `GET /api/memory`, `POST /api/memory` (add/update), `POST /api/memory/delete`, `POST /api/memory/clear`, `POST /api/memory/settings` (enabled, answer_reuse). Remote/paired devices may read and add; delete/clear require approval through the remote approvals flow if it exists.
- A **Memory** panel (header button): list with search, edit inline, pin, delete, "Forget everything" (confirm), on/off toggles. A small "Remembered" toast when something is saved; memory citations show a brain icon.
- Memory is shared across all sessions and devices.

## 4. Tests and report
Tests: capture triggers, CRUD, FTS search, connector source only when non-empty, memory resolving a duplicate-name clarification, answer reuse hit, reuse refused when a newer record exists or the cited record vanished, settings off, API endpoints. README section "Memory". Final message: changed files, test results, how to try it, assumptions.
