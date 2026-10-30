# Codex task: full review, fixes, live token counter, speed

Repo: `context-selection-engine` (main). Read `README.md`, `docs/codex-task-database.md` and `docs/codex-task-palette-tokens.md` first: they describe what exists. This task has three parts: **A. review**, **B. fixes and features**, **C. verify**. Work in that order.

Ground rules
- Git is read-only in your sandbox: do not commit; leave changes in the working tree and list every changed file at the end.
- `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass at the end. Every behaviour change gets a test that fails before the change.
- Never write API keys to tracked files. Never show model or vendor names (Jev, TypeSafe, OpenRouter, Gemini, GPT, Claude, OmniRoute) in the UI.
- The built UI must work offline (no external URLs in `web/`).
- Do not ask questions; make reasonable assumptions and list them at the end.

---

## A. Review (report first, before changing code)

Write `reports/review.md` with findings ranked **Critical / Important / Minor**, each with `file:line`, a concrete failure scenario and the fix. Cover:

1. **Tests and build**: run both and record the results.
2. **SQL safety** (`cse/sql_agent.py`, `cse/connectors/sqlite.py`): read-only connection, single `SELECT` only, authorizer blocks writes/ATTACH/PRAGMA/load_extension, time limit, row and cell-size limits. Attack it with a fake LLM: stacked statements, comments hiding a second statement, `WITH ... INSERT`, `ATTACH`, recursive CTE bombs, huge `LIMIT`, `randomblob(1e9)`. Report what got through.
3. **Fairness of the comparison**: same answer model, same budget unit, same questions, same grading for the engine and the Standard LLM. Flag anything that favours either side.
4. **Grading bug**: the `gold` marker requires exact citations even when the expected action is `clarify` or `withheld`. Example: "Who is Priya Sharma?": the engine correctly asks for clarification but is marked "Differs from expected" because it shows both people's ids. Confirm and include it.
5. **Gold data**: spot-check 10 questions in `data/company/questions.json` against `data/company.db`; flag wrong gold answers or evidence.
6. **Cost reporting**: the Standard LLM shows `$0.00000` because the answer endpoint returns tokens but no cost. Confirm whether the palette/tokens task fixed this and whether per-query numbers are deltas (not cumulative across requests or threads).
7. **Concurrency**: Compare mode runs both systems in threads. Check that shared clients (cost, token counters, priors, connector) cannot mix numbers between the two runs or between simultaneous users.
8. **Demo robustness**: anything that can crash or hang during a live demo (API errors, timeouts, empty results, very long answers, server restart, lost network).
9. **UI**: contrast at least 4.5:1 in both themes with the navy `#041B4A` / cream `#F8F0E1` palette; keyboard access; `prefers-reduced-motion`; mobile at 375px; no vendor names; no external URLs.
10. **Secrets**: `git log -p | grep -E "sk-or-v1-|sk-[A-Za-z0-9]{30}"` and tracked files.

---

## B. Fixes and features

### B1. Grading fix
In the gold check (`cse/web.py`, and `cse/eval.py` if it grades the same way): when the expected action is `clarify` or `withheld`, the answer is correct if the action matches; citations are not required. For `answered`, keep the current rule. Tests for all three.

### B2. Human-readable clarifying questions
When the engine clarifies, never show raw ids like `P-0001`. Build the options from the records: for people use name, role and team ("the Lead Engineer on Platform"); for projects use name and status; otherwise a short phrase from the record text. Example: "Which Priya Sharma do you mean: the Lead Engineer on Platform, or the Senior Engineer on Analytics?" Keep the ids as citations so the evidence panel still works. Tests.

### B3. Live token counter (main feature)
A token counter the user can watch, per query and per session.
- **Backend**: every LLM and decision call records `tokens_in`, `tokens_out`, `cost_usd` and whether the cost is estimated (if the palette/tokens task already added this, reuse it; fix it if the review found problems). Per query, `Result.usage` holds the split: decisions vs answer, input vs output, total tokens, total cost.
- **Streaming progress**: add `POST /api/ask/stream` that returns Server-Sent Events (`text/event-stream`) with events: `stage` (name of the current step), `usage` (running token and cost totals after every model call), `answer_delta` (answer text chunks if the answer model streams; otherwise one chunk), and `done` (the full `AskResponse`, same shape as `/api/ask`). In Compare mode, events carry `system: "engine" | "llm_sql"`. Keep `/api/ask` working unchanged. Stdlib only (`http.server`), no new Python dependencies. Test with the fakes.
- **UI**:
  - While an answer runs, a live counter ticks up: `1,284 tokens · $0.00031`, animated, next to the stage name ("Ranking sources…", "Writing SQL…", "Scoring evidence…").
  - After the answer, the metrics row shows the final tokens and cost; hover or tap shows the split and "estimated" where applicable.
  - In Compare mode, both columns tick up live side by side, and at the end a line states the difference, e.g. "Context Engine used 3.1× fewer tokens and cost 2.4× less."
  - A session total in the header (tokens and cost for this conversation), resettable with New chat.
  - Respect `prefers-reduced-motion` (no count-up animation, just update the number).

### B4. Speed
Target: typical engine answers in about 2–3 s, and first visible output in about 1 s.
1. Merge the ambiguity check and source ranking into **one** decision call (same questions, one request). Keep the trace events (`ambiguity`, `rank`) as they are.
2. Merge the conflict check and the sufficiency/underspecification check into one call per round where possible; skip the conflict check when fewer than two accepted records exist (already true; confirm).
3. Stream the answer text to the UI through B3's `answer_delta` events if the answer endpoint supports streaming (`"stream": true` on the OpenAI-compatible API); otherwise send it in one chunk.
4. Add `latency_breakdown` to the trace and `Result` (time spent in decisions, retrieval, answer writing) and show it in the details panel Overview.
5. Re-run the evaluation (if API credits allow) and report average latency before and after for the engine and the Standard LLM. Accuracy must not drop; if it does, revert the change that caused it and say so.

---

## C. Verify

1. `.venv/bin/pytest -q` passes; `cd frontend && npm run build` passes.
2. `python -m cse.web`, then check in a headless browser (Playwright is set up in `frontend/`; add tests in `frontend/tests/`):
   - Compare mode on "What is the current Orion timeout?": both columns show live counters that increase while running, final tokens and cost are non-zero on both sides, and the difference line appears.
   - "Who is Priya Sharma?": the engine's clarifying question uses role and team, not ids, and the gold marker says it matches.
   - Header session total increases after each question and resets on New chat.
   - No vendor names in the rendered page.
3. Update `reports/results.md` with fresh numbers if API credits allow, including average tokens and cost per query for each system.
4. Final message: what changed (file list), the review's Critical and Important findings and how each was handled, before/after latency and token numbers, assumptions, and anything not done.
