# Results — review and speed verification, 2026-10-30

Completed A, B1–B4 and C from `docs/codex-task-review-and-speed.md`. Review was written before implementation: `reports/review.md`.

## Fresh paired evaluation

30 company questions per system, 6 retrieval calls, identical questions, answer settings and grading. Both fresh runs used the default Combiner in separate output directories; neither output directory contained `combiner.json`. Thus this pair is internally consistent but is not directly comparable to the historical fitted-combiner run (engine .80 / 6.52s). The web demo retains `reports/combiner.json`.

| System | Accuracy before → after | Avg latency s before → after | Avg tokens/query before → after | Avg cost/query $ before → after |
|---|---|---|---|---|
| Context Engine | 19/30 → 19/30 (63.3% → 63.3%) | 6.81 → 6.23 | 9,225.0 → 8,617.5 | 0.000737 → 0.000598 |
| Standard LLM | 21/30 → 19/30 (70.0% → 63.3%) | 10.02 → 9.53 | 4,970.5 → 5,523.6 | 0.001744 → 0.001931 |

Engine aggregate accuracy did not drop: C17 regressed and C20 improved. Engine tokens fell 6.6%, latency 8.5%, and cost about 18.9%. Zero decision fallbacks in either run. These are single live passes, without controlled service load/cache state, not a statistically established speedup.

**The 2–3s completion target is not met:** the engine average is 6.23s. Batching reduces the conflict-free two-round test from eight to five decision requests. Contradictions require a separate sufficiency recheck, deliberately retaining safety rather than claiming a guaranteed latency.

Standard LLM accuracy fell in the rerun. Its SQL prompts and selection/answer policy were not optimized; changes are usage/progress/timing instrumentation. A five-scenario replay against the original SQLAgent confirmed identical prompts (excluding SQL timing values), actions, answers, calls and citations. No SQL optimization responsible for the observed drop was identified to revert. The drop is reported, and no SQL accuracy improvement is claimed. Live rerun variability prevents a causal conclusion.

Costs include actual decision costs plus answer estimates when the service omits cost, using configured USD/million prices: input 0.30, output 2.50. Estimates are labelled in the UI and Result usage. Missing decision cost is explicitly marked estimated/unknown (zero recorded cost); missing token usage cannot be reconstructed accurately. Results report per-query deltas, not client lifetime totals.

## Live progress sample

Real `python -m cse.web --port 8614`, Compare, “What is the current Orion timeout?”, budget 6:

- First SSE/stage: 0.025s; first engine usage update: 0.838s. Thus the first-visible-progress target was met in this sample.
- Engine: 3.745s, 6,120 tokens, $0.000397046. Split: decisions 3.689s, retrieval 0.002s, answer writing 0.051s.
- Standard LLM: 4.710s, 2,882 tokens, $0.0010252. Both answered; both usage counters increased. This one sample is not the evaluation average.

## Verification

- `.venv/bin/pytest -q`: 175 passed, 2 live tests deselected by the existing pytest configuration.
- `cd frontend && npm run build`: TypeScript and Vite passed; local assets emitted to `web/`.
- Headless Chromium: all 10 tests passed, including the existing splash tests from unrelated concurrent work; live-provider and controlled-model runs exercised Compare, increasing counters, nonzero tokens/cost, difference line, readable Priya roles/teams, matching gold, session accumulation/reset, vendor suppression, 375px layout, both theme contrasts and reduced motion.
- SSE parser transport tests cover fragmented UTF-8, CRLF, combined frames, terminal error and premature EOF. Backend tests cover per-call usage, concurrent users, HTTP SSE, transient retries and usage retention on failed streams.
- Independent review found two Important streaming regressions, both reproduced and fixed: retry eligible 429/5xx before output; retain received usage exactly once even on a broken stream. No other material findings.
- SQL sandbox and ten gold data checks, secret-scan results, fairness limitations and each finding's disposition are in `review.md`.

## Assumptions and remaining limits

- Retain the existing model settings, dataset, pricing and browser conversation model. A session total lives in the current in-memory conversation and resets on New chat or page reload.
- Preserve exact evidence equality for answered gold badges; clarification/withheld use action equality. Evaluation already graded those two outcomes by action.
- Use readable deterministic evidence options for post-retrieval clarification; keep evidence ids separately. No extra answer-model request is needed for these options.
- Compare budgets are retrieval calls, not equal token/row access: SQL sees schema/sample rows and up to 50 rows per query, and has no clarify outcome. B1 remains the source-ranking ablation.
- No total backend request deadline was added; provider timeouts remain, with a 180s browser deadline and sanitized streaming errors. Legacy /api/ask retains its prior error format. Concurrent reuse of one Engine/client outside normal WebApp factories is unsupported.
- Empty SQL tables, alternative valid gold evidence, and a full accessibility audit remain outside this change. Targeted contrast/keyboard/mobile checks passed.
- Kafka scripts and data/raw/ were untouched. No commits, dependency additions or credential-file changes.
- Unrelated splash-screen edits appeared concurrently and were preserved; they are listed separately below.

## Fresh after-run details

All systems run under the same budget: 6 retrieval calls.

| System | Accuracy | Evidence P | Evidence R | Abstain P | Abstain R | Avg calls | Acc / call | Avg tokens / query | Avg cost $ | Avg latency s | Fallback decisions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| engine | 0.63 | 0.54 | 0.56 | 0.46 | 1.00 | 2.53 | 0.250 | 8617.5 | 0.000598 | 6.23 | 0 |
| llm-sql | 0.63 | 0.67 | 0.52 | 0.40 | 0.67 | 2.37 | 0.268 | 5523.6 | 0.001931 | 9.53 | 0 |

- **engine vs B1**: effect of query-aware source prioritization (the only difference).
- **B1 vs B0**: effect of evidence assessment after retrieval.
- **engine vs engine-heuristic**: effect of Jev versus rule-based decisions.
- **engine-adaptive**: engine plus source priors learned online from earlier questions' labels.

## Per question

| System | Q | Expected | Got | Correct | Calls | Citations |
|---|---|---|---|---|---|---|
| engine | C01 | answered | answered | yes | 2 | T-00001 |
| engine | C02 | clarify | clarify | yes | 1 | P-0001, P-0002 |
| engine | C03 | answered | answered | yes | 3 | T-00001 |
| engine | C04 | answered | answered_with_conflict | yes | 6 | T-00001 |
| engine | C05 | answered | clarify | no | 1 | P-0003, P-0141, P-0246, P-0431 |
| engine | C06 | withheld | withheld | yes | 6 |  |
| engine | C07 | answered | clarify | no | 1 | P-0001, P-0002, P-0011, P-0006 |
| engine | C08 | answered | clarify | no | 1 | P-0002, P-0012, P-0007, P-0001 |
| engine | C09 | answered | clarify | no | 1 | P-0003, P-0063, P-0403, P-0453 |
| engine | C10 | answered | answered | yes | 2 | P-0004, PR-0004 |
| engine | C11 | answered | answered | yes | 2 | P-0005, PR-0005 |
| engine | C12 | answered | answered | yes | 2 | P-0006, PR-0006 |
| engine | C13 | answered | answered | yes | 2 | P-0007, PR-0007 |
| engine | C14 | answered | answered | yes | 2 | T-00008, P-0008 |
| engine | C15 | answered | withheld | no | 3 |  |
| engine | C16 | answered | withheld | no | 2 |  |
| engine | C17 | answered | answered | no | 3 | M-00244, PR-0004 |
| engine | C18 | answered | answered | no | 2 | M-00245 |
| engine | C19 | answered | answered | no | 3 | M-00326 |
| engine | C20 | answered | answered | yes | 2 | PR-0007 |
| engine | C21 | answered | answered | no | 2 | M-00088 |
| engine | C22 | answered | answered | yes | 2 | T-00002 |
| engine | C23 | answered | answered | yes | 2 | PR-0003 |
| engine | C24 | answered | answered | yes | 2 | T-00004, PR-0004 |
| engine | C25 | answered | answered | yes | 2 | T-00005 |
| engine | C26 | clarify | clarify | yes | 0 |  |
| engine | C27 | clarify | clarify | yes | 1 | P-0001, P-0003, P-0002 |
| engine | C28 | withheld | withheld | yes | 6 |  |
| engine | C29 | withheld | withheld | yes | 6 |  |
| engine | C30 | answered | withheld | no | 6 |  |
| llm-sql | C01 | answered | answered | yes | 1 | T-00001 |
| llm-sql | C02 | clarify | answered | no | 1 | P-0001, P-0002 |
| llm-sql | C03 | answered | withheld | no | 2 |  |
| llm-sql | C04 | answered | answered | yes | 1 | T-00001 |
| llm-sql | C05 | answered | answered | yes | 1 | P-0003 |
| llm-sql | C06 | withheld | withheld | yes | 5 |  |
| llm-sql | C07 | answered | answered | yes | 3 | P-0001, PR-0001 |
| llm-sql | C08 | answered | answered | no | 2 | P-0002 |
| llm-sql | C09 | answered | answered | yes | 3 | PR-0003 |
| llm-sql | C10 | answered | answered | yes | 3 | P-0004 |
| llm-sql | C11 | answered | withheld | no | 4 |  |
| llm-sql | C12 | answered | answered | yes | 2 | P-0006 |
| llm-sql | C13 | answered | answered | yes | 3 | PR-0007 |
| llm-sql | C14 | answered | answered | yes | 2 | P-0008, PR-0008 |
| llm-sql | C15 | answered | withheld | no | 3 |  |
| llm-sql | C16 | answered | answered | yes | 3 | PR-0003 |
| llm-sql | C17 | answered | withheld | no | 2 |  |
| llm-sql | C18 | answered | withheld | no | 2 |  |
| llm-sql | C19 | answered | answered | yes | 2 | P-0006, PR-0006 |
| llm-sql | C20 | answered | answered | yes | 2 | P-0007, PR-0007 |
| llm-sql | C21 | answered | withheld | no | 2 |  |
| llm-sql | C22 | answered | answered | yes | 1 | PR-0002 |
| llm-sql | C23 | answered | answered | yes | 2 | PR-0003 |
| llm-sql | C24 | answered | answered | yes | 1 | PR-0004 |
| llm-sql | C25 | answered | answered | yes | 2 | PR-0005 |
| llm-sql | C26 | clarify | withheld | no | 2 |  |
| llm-sql | C27 | clarify | answered | no | 3 | P-0001, PR-0001, P-0002, PR-0002 |
| llm-sql | C28 | withheld | withheld | yes | 6 |  |
| llm-sql | C29 | withheld | withheld | yes | 4 |  |
| llm-sql | C30 | answered | answered | no | 1 | M-00021 |

## Changed files

- `cse/baseline.py`
- `cse/clarification.py`
- `cse/conflicts.py`
- `cse/jev.py`
- `cse/llm.py`
- `cse/pipeline.py`
- `cse/progress.py`
- `cse/ranking.py`
- `cse/sql_agent.py`
- `cse/types.py`
- `cse/usage.py`
- `cse/web.py`
- `frontend/src/App.tsx`
- `frontend/src/components/AnswerMetrics.tsx`
- `frontend/src/components/DetailsPanel.tsx`
- `frontend/src/index.css`
- `frontend/src/lib/api.ts`
- `frontend/tests/live-usage.spec.ts`
- `frontend/tests/stream-parser.spec.ts`
- `tests/browser_server.py`
- `tests/test_jev.py`
- `tests/test_review_speed.py`
- `reports/review.md`
- `reports/results.md`
- `docs/superpowers/plans/2026-10-30-review-speed.md`
- `web/index.html`
- `web/assets/index-COzYACXq.js`
- `web/assets/index-DRWywRwh.css`
- `web/assets/index-C-t5YzS9.css` — replaced generated asset (removed)
- `web/assets/index-nHpy63rx.js` — replaced generated asset (removed)

Unrelated concurrent files preserved (not authored for this task):

- `frontend/GLASS-REVEAL.md`
- `frontend/src/components/SplashScreen.tsx`
- `frontend/src/components/ui/demo.tsx`
- `frontend/src/components/ui/liquid-glass-logo-reveal.tsx`
- `frontend/tests/splash.spec.ts`

`frontend/src/App.tsx` and `frontend/src/index.css` also contain preserved concurrent splash integration. The generated web bundle includes that integration. The pre-existing untracked Kafka paths are excluded from this change list and were left untouched.
