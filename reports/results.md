# Results

All systems run under the same budget: 6 retrieval calls.

| System | Accuracy | Evidence P | Evidence R | Abstain P | Abstain R | Avg calls | Acc / call | Avg cost $ | Fallback decisions |
|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.78 | 0.75 | 1.00 | 1.00 | 0.33 | 6.00 | 0.130 | 0.000000 | 0 |
| B1 | 0.89 | 1.00 | 0.92 | 1.00 | 1.00 | 2.44 | 0.364 | 0.000076 | 0 |
| engine-heuristic | 0.33 | 0.33 | 0.33 | 0.75 | 1.00 | 1.11 | 0.300 | 0.000000 | 0 |
| engine | 0.89 | 1.00 | 1.00 | 1.00 | 1.00 | 2.22 | 0.400 | 0.000107 | 0 |

- **engine vs B1**: effect of query-aware source prioritization (the only difference).
- **B1 vs B0**: effect of evidence assessment after retrieval.
- **engine vs engine-heuristic**: effect of Jev versus rule-based decisions.

## Per question

| System | Q | Expected | Got | Correct | Calls | Citations |
|---|---|---|---|---|---|---|
| B0 | Q1 | answered | answered | yes | 6 | T-01, D-01 |
| B0 | Q2 | answered | answered | yes | 6 | C-05, T-03 |
| B0 | Q3 | answered | answered | yes | 6 | C-01, D-07 |
| B0 | Q4 | answered | answered | yes | 6 | D-09 |
| B0 | Q5 | answered | answered | yes | 6 | D-02 |
| B0 | Q6 | answered | answered | yes | 6 | T-09, D-03 |
| B0 | Q7 | withheld | withheld | yes | 6 |  |
| B0 | Q8 | clarify | answered | no | 6 | T-03 |
| B0 | Q9 | clarify | answered | no | 6 | C-03, D-05, T-08 |
| B1 | Q1 | answered | answered | yes | 3 | T-01 |
| B1 | Q2 | answered | answered | no | 2 | C-05 |
| B1 | Q3 | answered | answered | yes | 2 | C-01 |
| B1 | Q4 | answered | answered | yes | 2 | D-09 |
| B1 | Q5 | answered | answered | yes | 2 | D-02 |
| B1 | Q6 | answered | answered_with_conflict | yes | 6 | T-09 |
| B1 | Q7 | withheld | withheld | yes | 3 |  |
| B1 | Q8 | clarify | clarify | yes | 0 |  |
| B1 | Q9 | clarify | clarify | yes | 2 | C-03, D-05 |
| engine-heuristic | Q1 | answered | answered | no | 1 | D-01 |
| engine-heuristic | Q2 | answered | withheld | no | 1 |  |
| engine-heuristic | Q3 | answered | answered | no | 1 | D-07 |
| engine-heuristic | Q4 | answered | answered | yes | 1 | D-09 |
| engine-heuristic | Q5 | answered | answered | yes | 1 | D-02 |
| engine-heuristic | Q6 | answered | answered | no | 1 | D-03 |
| engine-heuristic | Q7 | withheld | withheld | yes | 1 |  |
| engine-heuristic | Q8 | clarify | withheld | no | 1 |  |
| engine-heuristic | Q9 | clarify | withheld | no | 2 |  |
| engine | Q1 | answered | answered | yes | 2 | T-01 |
| engine | Q2 | answered | answered | yes | 2 | C-05, T-03 |
| engine | Q3 | answered | answered | yes | 2 | C-01 |
| engine | Q4 | answered | answered | yes | 2 | D-09 |
| engine | Q5 | answered | answered | yes | 2 | D-02 |
| engine | Q6 | answered | answered | yes | 2 | T-09 |
| engine | Q7 | withheld | withheld | yes | 2 |  |
| engine | Q8 | clarify | clarify | yes | 0 |  |
| engine | Q9 | clarify | withheld | no | 6 |  |
