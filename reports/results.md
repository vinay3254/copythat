# Results

Dataset: `data/company` (30 questions per system), evaluated 2026-10-30.

All systems run under the same budget: 6 retrieval calls. Existing `reports/combiner.json` was retained.

Historical run: token counts were not recorded (— below). New evaluation runs report average input + output tokens per query and estimate unreported answer costs using `LLM_PRICE_IN` / `LLM_PRICE_OUT`.

Costs in this historical run include only `usage.cost` reported by the configured services. A zero cost does not establish free usage; unreported answer-service charges are not estimated.

| System | Accuracy | Evidence P | Evidence R | Abstain P | Abstain R | Avg calls | Acc / call | Avg tokens / query | Avg cost $ | Avg latency s | Fallback decisions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| engine | 0.80 | 0.62 | 0.62 | 0.55 | 1.00 | 2.80 | 0.286 | — | 0.000237 | 6.52 | 0 |
| llm-sql | 0.73 | 0.59 | 0.46 | 0.67 | 0.67 | 1.93 | 0.379 | — | 0.000000 | 6.14 | 0 |
| B1 | 0.63 | 0.36 | 0.33 | 0.36 | 0.83 | 4.20 | 0.151 | — | 0.000345 | 6.50 | 0 |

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
| engine | C05 | answered | answered | yes | 2 | P-0003 |
| engine | C06 | withheld | withheld | yes | 6 |  |
| engine | C07 | answered | answered | yes | 2 | P-0001, PR-0001 |
| engine | C08 | answered | answered | yes | 2 | P-0002, PR-0002 |
| engine | C09 | answered | answered | yes | 2 | P-0003, PR-0003 |
| engine | C10 | answered | answered | yes | 2 | P-0004, PR-0004 |
| engine | C11 | answered | answered | yes | 5 | T-00005 |
| engine | C12 | answered | answered | yes | 2 | P-0006, PR-0006 |
| engine | C13 | answered | answered | yes | 2 | P-0007, PR-0007 |
| engine | C14 | answered | withheld | no | 2 |  |
| engine | C15 | answered | answered | yes | 2 | T-00322, PR-0002 |
| engine | C16 | answered | withheld | no | 4 |  |
| engine | C17 | answered | answered | no | 3 | M-00244 |
| engine | C18 | answered | answered | yes | 2 | PR-0005 |
| engine | C19 | answered | answered | yes | 3 | PR-0006, M-00326 |
| engine | C20 | answered | withheld | no | 2 |  |
| engine | C21 | answered | withheld | no | 2 |  |
| engine | C22 | answered | answered | yes | 2 | T-00002 |
| engine | C23 | answered | answered | yes | 2 | PR-0003 |
| engine | C24 | answered | answered | yes | 2 | T-00004, PR-0004 |
| engine | C25 | answered | answered | yes | 2 | T-00005, PR-0005 |
| engine | C26 | clarify | clarify | yes | 0 |  |
| engine | C27 | clarify | clarify | yes | 1 | P-0001, P-0003, P-0002 |
| engine | C28 | withheld | withheld | yes | 6 |  |
| engine | C29 | withheld | withheld | yes | 6 |  |
| engine | C30 | answered | withheld | no | 6 |  |
| llm-sql | C01 | answered | answered | yes | 1 | T-00001 |
| llm-sql | C02 | clarify | answered | no | 2 | P-0001, P-0002 |
| llm-sql | C03 | answered | withheld | no | 2 |  |
| llm-sql | C04 | answered | answered | yes | 1 | M-00001, T-00001 |
| llm-sql | C05 | answered | answered | yes | 1 | P-0003 |
| llm-sql | C06 | withheld | withheld | yes | 5 |  |
| llm-sql | C07 | answered | answered | no | 2 | P-0001 |
| llm-sql | C08 | answered | answered | yes | 3 | P-0002 |
| llm-sql | C09 | answered | answered | yes | 2 | P-0003 |
| llm-sql | C10 | answered | answered | yes | 3 | P-0004, PR-0004 |
| llm-sql | C11 | answered | answered | yes | 4 | P-0005 |
| llm-sql | C12 | answered | answered | yes | 4 | P-0006, PR-0006, D-0006 |
| llm-sql | C13 | answered | answered | yes | 1 | P-0007, PR-0007 |
| llm-sql | C14 | answered | answered | yes | 3 | P-0008, PR-0008 |
| llm-sql | C15 | answered | answered | yes | 1 | P-0002 |
| llm-sql | C16 | answered | answered | no | 1 | P-0003 |
| llm-sql | C17 | answered | answered | yes | 1 | P-0004 |
| llm-sql | C18 | answered | answered | yes | 1 | P-0005 |
| llm-sql | C19 | answered | answered | yes | 1 | P-0006 |
| llm-sql | C20 | answered | withheld | no | 1 |  |
| llm-sql | C21 | answered | answered | yes | 1 | P-0008 |
| llm-sql | C22 | answered | answered | yes | 1 | PR-0002 |
| llm-sql | C23 | answered | answered | yes | 2 | PR-0003 |
| llm-sql | C24 | answered | answered | yes | 2 | T-00004 |
| llm-sql | C25 | answered | answered | yes | 1 | PR-0005 |
| llm-sql | C26 | clarify | withheld | no | 1 |  |
| llm-sql | C27 | clarify | answered | no | 2 | P-0001, PR-0001, P-0002, PR-0002 |
| llm-sql | C28 | withheld | withheld | yes | 5 |  |
| llm-sql | C29 | withheld | withheld | yes | 2 |  |
| llm-sql | C30 | answered | answered | no | 1 | M-00021 |
| B1 | C01 | answered | withheld | no | 6 |  |
| B1 | C02 | clarify | answered_with_conflict | no | 6 | P-0002, T-00001 |
| B1 | C03 | answered | answered | yes | 4 | PR-0001 |
| B1 | C04 | answered | answered_with_conflict | yes | 6 | T-00001 |
| B1 | C05 | answered | answered | yes | 2 | D-0003, D-0083, D-0163 |
| B1 | C06 | withheld | withheld | yes | 6 |  |
| B1 | C07 | answered | clarify | no | 5 | T-00002, T-00001, PR-0001, D-0001, T-00006, D-0082 |
| B1 | C08 | answered | answered | yes | 4 | P-0002, PR-0002 |
| B1 | C09 | answered | answered | yes | 4 | P-0003, PR-0003 |
| B1 | C10 | answered | answered | yes | 4 | P-0004, PR-0004 |
| B1 | C11 | answered | answered | yes | 4 | P-0005, PR-0005 |
| B1 | C12 | answered | answered | yes | 4 | P-0006 |
| B1 | C13 | answered | answered | yes | 4 | P-0007 |
| B1 | C14 | answered | answered | yes | 2 | D-0008 |
| B1 | C15 | answered | withheld | no | 4 |  |
| B1 | C16 | answered | withheld | no | 4 |  |
| B1 | C17 | answered | answered | yes | 5 | PR-0004, M-00244 |
| B1 | C18 | answered | withheld | no | 2 |  |
| B1 | C19 | answered | withheld | no | 4 |  |
| B1 | C20 | answered | withheld | no | 4 |  |
| B1 | C21 | answered | withheld | no | 2 |  |
| B1 | C22 | answered | answered | yes | 5 | M-00242 |
| B1 | C23 | answered | answered | yes | 5 | M-00563 |
| B1 | C24 | answered | answered | no | 5 | M-00244, M-00484 |
| B1 | C25 | answered | answered | yes | 5 | M-00245 |
| B1 | C26 | clarify | clarify | yes | 0 |  |
| B1 | C27 | clarify | clarify | yes | 2 | D-0002, D-0081, D-0082, D-0161 |
| B1 | C28 | withheld | withheld | yes | 6 |  |
| B1 | C29 | withheld | withheld | yes | 6 |  |
| B1 | C30 | answered | withheld | no | 6 |  |
