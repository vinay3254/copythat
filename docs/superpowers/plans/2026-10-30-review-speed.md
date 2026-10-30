# Review and speed implementation plan

> **For agentic workers:** Use superpowers:executing-plans inline. User requires no questions, working-tree changes only, and A before B before C; those instructions override approval/commit steps.

**Goal:** Execute A, B1–B4, then C of docs/codex-task-review-and-speed.md.
**Architecture:** Preserve Result/API shapes; add per-run progress context and observation wrappers around decision/answer clients. Feed stdlib SSE directly into existing React pending cards. Batch original decision questions, rechecking sufficiency when conflict resolution changes evidence.
**Tech Stack:** Python/http.server, SQLite, React/TypeScript, Playwright.
**Spec:** docs/codex-task-review-and-speed.md

## Global constraints

No commits. Do not touch scripts/fetch_kafka.py, scripts/build_kafka_db.py or data/raw/. No questions. No new Python dependencies. No vendor names in rendered UI or external asset requests. Every behavior change has a failing regression first.

## Review focus

- Concurrent requests: independent usage contexts, errors and counters.
- Stream failure/disconnect: terminal error or connection close, no hanging frontend.
- Conflicts: never trust sufficiency computed before discarding contradictory evidence.
- SSE boundaries: partial UTF-8, multiple events per chunk, premature EOF.
- New chat/reduced motion/mobile: correct totals, usable controls and no overflow.

### Task 1: B1 and B2
Files: cse/web.py, cse/pipeline.py, new cse/clarification.py, tests/test_review_speed.py.
- [x] Write/run failing tests for clarify/withheld citation independence, answered exact citations, readable people/project/generic options with ids kept in evidence.
- [x] Implement grading and deterministic record labels; run focused and full Python tests.

### Task 2: B3 backend and B4
Files: new cse/progress.py, cse/{types,usage,jev,llm,pipeline,ranking,conflicts,baseline,sql_agent,web}.py; tests/test_review_speed.py and tests/test_jev.py.
Interfaces: run(question, budget, progress=callback); callback(event, payload). SSE payloads carry system; done is full ask response. Result.latency_breakdown holds decisions/retrieval/answer seconds.
- [x] Write/run failing tests for batched calls, conservative conflicts, streaming answer API/usage, event ordering, concurrent isolation and HTTP SSE.
- [x] Implement per-run observation, batch decisions, SSE, live answer chunks, latency fields; isolate ambient fallback credentials in unit tests.
- [x] Run focused and full tests. Compare real evaluation before/after only if services available.

### Task 3: B3 UI and C
Files: frontend/src/{App.tsx,lib/api.ts,index.css,components/AnswerMetrics.tsx,components/DetailsPanel.tsx}, frontend/tests/live-usage.spec.ts, generated web assets, reports/results.md.
- [x] Add/run browser assertions for live Compare counters, readable gold clarification, session reset, vendor suppression, 375px, reduced motion and stream errors.
- [x] Implement SSE reader, live stage/usage/text, session totals, latency Overview; build UI.
- [x] Run pytest, build and headless browser checks; record actual live API/evaluation availability and numbers.
- [x] Review final diff, list every changed file and all unresolved findings/assumptions.

## Execution ledger

Pre-flight: Task 2 produces progress events and latency fields consumed by Task 3; retain existing AskResponse and optional latency typing for compatibility. Task 1 grading retains correct_citations response field but action-aware semantics. No commit/worktree mutations per user spec.

Task 1: complete — gold/record clarification regressions RED→GREEN.
Task 2: complete — batching, live usage, HTTP SSE, concurrency and latency regressions RED→GREEN; full Python suite 175 passed.
Task 3: complete — build passed; browser counter/session test RED before UI changes, GREEN afterward; all 10 browser tests passed, plus live-provider verification.
Final review: independent reviewer found transient retry and failed-stream usage bugs; both reproduced RED→GREEN and full suite passed.
Ruling: Retain a separate sufficiency check after any contradiction, because the combined judgment predates resolution; latency savings are conditional.
Ruling: Fresh paired evaluation uses the same default Combiner on both sides; historical fitted-combiner results are not a valid direct baseline.
Ruling: Keep SQL instrumentation; its logic/prompt replay matched the original in five scenarios, so the lower live rerun accuracy does not identify a speed change to revert. Report the observed drop and causal uncertainty.
Deferred minors: comparison row/schema/clarify asymmetry, exact evidence gold, absent provider usage, empty SQL tables, legacy error format/backend overall deadline, external concurrent-client reuse.
