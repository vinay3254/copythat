# Company database and SQL comparison implementation plan

**Goal:** Implement docs/codex-task-database.md in the existing Python/React application.
**Architecture:** A deterministic SQLite fixture and lazy connector feed the unchanged engine. A separate read-only SQL agent shares the answer client and retrieval budget. The API exposes both and the UI preserves the existing chat and prompt component.
**Spec:** docs/codex-task-database.md

Constraints: no secrets, no push, owner-authored small commits, no engine behavior changes, offline UI assets, neutral UI names.

- [x] Database: tests for deterministic generation, counts, planted traps, gold IDs and FTS; generate and commit fixtures.
- [x] Connector/settings: tests for read-only search, resolved metadata, lazy lookup and dataset selection; wire CLI/MCP/web/eval.
- [x] SQL agent: fake-client tests for SELECT, writes/pragma/attach/multiple statements, timeout, row/cell bounds, budget and citation validation.
- [x] API/eval: test all modes, parallel comparison, exact gold lookup, legacy endpoints and SQL evaluation system.
- [x] UI: add header modes, compare cards, queries panel, local examples and reduced-motion-aware animation; build.
- [ ] Verify: full pytest, frontend build, browser flow, requested live evaluation; commit valid reports or document API failure.

Review focus: duplicate names must remain distinct; outdated facts share project topics; SQL must resist side effects even inside SELECT; invalid citations cannot escape; existing mock and legacy API callers continue working.

Verification: 138 Python tests pass (2 live tests deselected by repository configuration); frontend build passes; 2 browser tests pass against the live services. Independent review findings were fixed and rechecked.

Environment limitation: .git is mounted read-only. Git cannot create index.lock, so staging and commits are unavailable. No push was attempted.
