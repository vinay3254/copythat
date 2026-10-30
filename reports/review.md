# Review before implementation — 2026-10-30

Scope: A, B1–B4, then C in docs/codex-task-review-and-speed.md. Kafka scripts and data/raw are excluded. Findings below describe the original code; disposition and fresh measurements will be recorded in results.md.

## Critical

None found in the exercised SQL sandbox or secret checks.

## Important

1. **Clarification grading rejects a correct outcome** — `cse/web.py:157`, `frontend/src/App.tsx:376`. C02 expects clarification with no gold evidence; a correct clarification citing both people fails exact citation equality. Fix: require matching action only for clarify/withheld; retain exact citations for answered. `cse/eval.py:44` already grades non-answer outcomes by action.
2. **Clarifications expose identifiers** — `cse/pipeline.py:211`. Readings are record topics, e.g. P-0001/P-0002. Fix: derive people options from name, role and team, project options from name/status, and sanitize generic record phrases; retain evidence citations separately.
3. **No live usage or true progress** — `cse/web.py:105`, `frontend/src/App.tsx:131`. Compare waits for both futures and the UI cycles invented stages. Fix: stream stage, usage, answer_delta and full done payloads; accumulate conversation totals from per-query usage.
4. **Avoidable serial decision calls** — `cse/pipeline.py:133,188,201`. Separate ambiguity/rank and conflict/sufficiency requests add network round trips. Fix: batch original questions while preserving trace events; conservative separate sufficiency recheck when conflict resolution changes accepted evidence. Conflict check already skips fewer than two records (`cse/conflicts.py:24`).
5. **Ambient credentials break a unit test** — `tests/test_jev.py:12,104`. Baseline: 150 passed, one failed, two deselected; test's fake primary key inherits configured fallback keys, producing ten mocked 402 requests. Production key rotation is intentional. Fix: isolate fallback-key environment in the test, retaining rotation coverage.
6. **Shared adaptive state and unbounded run registry** — `cse/web.py:61,100,133,164`. Request clients are freshly created (so counters are isolated in normal web use), SQLite connections are local and closed; however adaptive requests share mutable priors with feedback, and runs are retained indefinitely. Fix within request work: snapshot/lock priors and bound retained runs. Direct concurrent reuse of one Engine/client outside WebApp is not guaranteed safe by cumulative meter deltas.
7. **Demo error delays and disclosure** — `cse/llm.py:49`, `cse/web.py:234`. Answer calls can take 60s per retry and raw exception strings reach clients; network loss can leave the user waiting. Fix within streaming work: immediate stage, terminal sanitized error, disconnect handling and bounded waiting; provider latency remains outside the 2–3s target.

## Minor / comparison limitations

- `cse/sql_agent.py:78` vs `cse/connectors/budget.py`: equal retrieval-call budgets and answer model, but SQL can return 50 rows whereas engine retrieval defaults to four; SQL has schema/sample access without retrieval cost, and cannot clarify. This is a system comparison, not a source-ranking ablation; B1 remains the fair ablation. Non-call budget units are not enforced by SQL. Do not claim equal token budgets.
- `cse/web.py:157`: an answered gold badge tests exact evidence plus outcome, not factual answer equivalence. Evaluation uses the same answer judge for both systems; evidence precision/recall is separately reported. Exact evidence penalizes valid alternate supporting records.
- `cse/usage.py:10`, `cse/llm.py:79`: the previous palette task already fixed missing answer cost via configured price estimates and per-run deltas. Sequential reuse does not accumulate prior usage; normal WebApp factories isolate users. Estimated prices need to match the configured endpoint. Decision cost can still be omitted by a provider; report estimates explicitly.
- `cse/sql_agent.py:34`: empty tables could break schema sample rendering (`dict(None)`). Existing company dataset is populated. Deferred outside B1–B4 unless exercised by these changes.
- `frontend/src/index.css:7,53`: navy/cream themes, local assets, reduced-motion overrides, focus treatments and keyboard details-panel controls exist. Primary contrast navy/cream is approximately 14.71:1. Browser verification at 375px and computed foreground/background checks are deferred to C; no blanket WCAG certification from static inspection.

## SQL adversarial checks (real SQLite; fake-model execution path)

`cse/connectors/sqlite.py:50` opens mode=ro; `cse/sql_agent.py:46–75` imposes SELECT gate, authorizer, SQL/cell allocation bounds, 50 rows and 1,000-character cells, plus a 2s progress timeout. FTS internal read-only data_version PRAGMA is an intentional narrow exception.

| Attack | Observed |
|---|---|
| stacked SELECT/DELETE | rejected: one statement only |
| comment hiding second SELECT | rejected: one statement only |
| WITH ... INSERT | rejected by SELECT gate |
| ATTACH | rejected by SELECT gate |
| nested recursive CTE bomb | interrupted at 50ms with shortened test deadline |
| LIMIT 999999999 | accepted safely, exactly 50 rows |
| randomblob(1000000000) | rejected: string/blob too big |
| load_extension | denied by authorizer |
| pragma_table_info | denied by authorizer |

No write, attachment, extension, unbounded row result or oversized blob got through. Existing fake-LLM SQL tests exercise the same execute path.

## Gold spot check

C01–C10 checked against read-only company.db. C01/C04 current timeout = 45 seconds (T-00001); C03 Starlight → Orion/Platform Priya (PR-0001/P-0001); C05 Aisha is Engineering Manager in Security (P-0003); C07–C10 person/owner records agree with references. C02 has duplicate Priyas in Platform/Analytics and correctly expects clarification, with intentionally empty gold citations. C06 policy is absent from the synthetic company data; its withheld reference is consistent. No incorrect reference/evidence found in these ten.

## Baseline verification and secrets

- `.venv/bin/pytest -q`: **1 failed, 150 passed, 2 deselected**, failure above.
- `cd frontend && npm run build`: passed (TypeScript + Vite).
- Historical company evaluation: engine accuracy .80 / 6.52s; Standard LLM .73 / 6.14s. Historical tokens unavailable and SQL cost unreported, so these are not valid token/cost speed baselines. A fresh before run is being attempted, separately from checked-in reports.
- Scanned git history patches and tracked text files for the requested secret patterns without printing matched values. One history/tracked match is the literal scan pattern in the task document itself; no credential discovered. `.env` was not printed or modified.

## Disposition after B1–B4 and C

- Important 1: action-aware gold checks implemented; eval already had the desired non-answer grading.
- Important 2: deterministic record labels, plus identifier replacement for initial model clarifications; citations remain available for evidence inspection.
- Important 3: real stage/usage/answer SSE and conversation totals implemented. Both live-provider browser tests and controlled-model browser tests passed.
- Important 4: routing and round checks batched. Any detected contradiction still requires a separate sufficiency check on the resulting evidence. No speed target is claimed without the fresh evaluation in results.md.
- Important 5: isolated fallback-key environment in tests; intentional production fallback-key rotation retained.
- Important 6: priors snapshotted per adaptive run, feedback serialized, retained feedback runs capped at 1,000. Normal request client meters remain independent; concurrent reuse of one external Engine/client remains unsupported.
- Important 7: stream errors sanitized; frontend rejects incomplete streams and has a 180s overall request deadline. Existing provider per-call timeouts/retry bounds and legacy /api/ask error format remain. Provider response time and a total backend request deadline are still limitations, outside the requested B1–B4 changes.
- Independent review found two additional Important regressions in the new answer stream: missing transient-status retries and dropped usage after a broken stream. Both were reproduced RED, fixed and verified GREEN. No additional material findings were reported.
- Computed theme token contrast checked at 375px in both themes, including foreground, muted and outcome colours (all at least 4.5:1); brand foreground contrast is 14.71:1. Keyboard access, reduced-motion use and absence of external asset requests verified. This is targeted demo verification, not a full WCAG audit.

Deferred minors: equal-call comparison still has different row/schema access and no SQL clarification; exact evidence gold is stricter than factual equivalence; absent provider usage cannot be measured precisely; empty SQL schema tables remain unsupported. No Kafka-related files were accessed or changed.
