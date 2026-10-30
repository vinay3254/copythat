# Results

All systems run under the same budget: 6 retrieval calls.

| System | Accuracy | Evidence P | Evidence R | Abstain P | Abstain R | Avg calls | Acc / call | Avg cost $ | Avg latency s | Fallback decisions |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 0.75 | 0.79 | 0.96 | 1.00 | 0.33 | 6.00 | 0.125 | 0.000000 | 0.34 | 0 |
| B1 | 0.90 | 0.86 | 0.93 | 1.00 | 1.00 | 3.00 | 0.300 | 0.000078 | 5.04 | 0 |
| engine-heuristic | 0.35 | 0.29 | 0.29 | 0.46 | 1.00 | 1.40 | 0.250 | 0.000000 | 0.24 | 0 |
| engine | 0.95 | 0.93 | 1.00 | 1.00 | 1.00 | 2.50 | 0.380 | 0.000100 | 3.87 | 0 |
| engine-adaptive | 0.90 | 0.86 | 0.93 | 1.00 | 1.00 | 2.65 | 0.340 | 0.000097 | 5.50 | 0 |

- **engine vs B1**: effect of query-aware source prioritization (the only difference).
- **B1 vs B0**: effect of evidence assessment after retrieval.
- **engine vs engine-heuristic**: effect of Jev versus rule-based decisions.
- **engine-adaptive**: engine plus source priors learned online from earlier questions' labels.

## Per question

| System | Q | Expected | Got | Correct | Calls | Citations |
|---|---|---|---|---|---|---|
| B0 | Q1 | answered | answered | yes | 6 | T-01, D-01 |
| B0 | Q2 | answered | answered | yes | 6 | T-03 |
| B0 | Q3 | answered | answered | yes | 6 | C-01, D-07 |
| B0 | Q4 | answered | answered | yes | 6 | D-09 |
| B0 | Q5 | answered | answered | yes | 6 | D-02 |
| B0 | Q6 | answered | answered | yes | 6 | T-09, D-03 |
| B0 | Q7 | withheld | answered | no | 6 | D-11 |
| B0 | Q8 | clarify | answered | no | 6 | T-03 |
| B0 | Q9 | clarify | answered | no | 6 | C-03 |
| B0 | Q10 | answered | answered | yes | 6 | D-11, C-11 |
| B0 | Q11 | answered | answered | yes | 6 | T-12, D-12 |
| B0 | Q12 | answered | answered | yes | 6 | C-09 |
| B0 | Q13 | answered | answered | yes | 6 | D-13 |
| B0 | Q14 | answered | answered | yes | 6 | D-14, T-13 |
| B0 | Q15 | answered | answered | yes | 6 | T-14 |
| B0 | Q16 | answered | answered | yes | 6 | C-12 |
| B0 | Q17 | answered | answered | yes | 6 | T-15 |
| B0 | Q18 | withheld | answered | no | 6 | D-06 |
| B0 | Q19 | clarify | withheld | no | 6 |  |
| B0 | Q20 | withheld | withheld | yes | 6 |  |
| B1 | Q1 | answered | answered | yes | 3 | T-01, D-01 |
| B1 | Q2 | answered | answered | yes | 3 | C-05, T-03 |
| B1 | Q3 | answered | answered | yes | 2 | C-01 |
| B1 | Q4 | answered | answered | yes | 2 | D-09 |
| B1 | Q5 | answered | answered | yes | 2 | D-02 |
| B1 | Q6 | answered | answered_with_conflict | yes | 6 | T-09 |
| B1 | Q7 | withheld | withheld | yes | 6 |  |
| B1 | Q8 | clarify | clarify | yes | 0 |  |
| B1 | Q9 | clarify | clarify | yes | 2 | C-03, D-05 |
| B1 | Q10 | answered | answered_with_conflict | no | 6 | D-11, C-11 |
| B1 | Q11 | answered | answered | no | 2 | D-12 |
| B1 | Q12 | answered | answered | yes | 2 | C-09 |
| B1 | Q13 | answered | answered | yes | 2 | D-13 |
| B1 | Q14 | answered | answered | yes | 2 | D-14 |
| B1 | Q15 | answered | answered | yes | 3 | T-14 |
| B1 | Q16 | answered | answered | yes | 2 | C-12 |
| B1 | Q17 | answered | answered | yes | 3 | T-15 |
| B1 | Q18 | withheld | withheld | yes | 6 |  |
| B1 | Q19 | clarify | clarify | yes | 0 |  |
| B1 | Q20 | withheld | withheld | yes | 6 |  |
| engine-heuristic | Q1 | answered | answered | no | 1 | D-01 |
| engine-heuristic | Q2 | answered | withheld | no | 1 |  |
| engine-heuristic | Q3 | answered | withheld | no | 2 |  |
| engine-heuristic | Q4 | answered | answered | yes | 1 | D-09 |
| engine-heuristic | Q5 | answered | answered | yes | 1 | D-02 |
| engine-heuristic | Q6 | answered | answered | no | 1 | D-03 |
| engine-heuristic | Q7 | withheld | withheld | yes | 2 |  |
| engine-heuristic | Q8 | clarify | withheld | no | 1 |  |
| engine-heuristic | Q9 | clarify | withheld | no | 2 |  |
| engine-heuristic | Q10 | answered | withheld | no | 2 |  |
| engine-heuristic | Q11 | answered | withheld | no | 2 |  |
| engine-heuristic | Q12 | answered | answered | no | 1 | D-15 |
| engine-heuristic | Q13 | answered | answered | yes | 1 | D-13 |
| engine-heuristic | Q14 | answered | answered | yes | 1 | D-14 |
| engine-heuristic | Q15 | answered | withheld | no | 2 |  |
| engine-heuristic | Q16 | answered | withheld | no | 1 |  |
| engine-heuristic | Q17 | answered | withheld | no | 1 |  |
| engine-heuristic | Q18 | withheld | withheld | yes | 2 |  |
| engine-heuristic | Q19 | clarify | withheld | no | 1 |  |
| engine-heuristic | Q20 | withheld | withheld | yes | 2 |  |
| engine | Q1 | answered | answered | yes | 2 | T-01, D-01 |
| engine | Q2 | answered | answered | yes | 2 | C-05, T-03 |
| engine | Q3 | answered | answered | yes | 2 | C-01 |
| engine | Q4 | answered | answered | yes | 2 | D-09 |
| engine | Q5 | answered | answered | yes | 2 | D-02 |
| engine | Q6 | answered | answered | yes | 2 | T-09 |
| engine | Q7 | withheld | withheld | yes | 6 |  |
| engine | Q8 | clarify | clarify | yes | 0 |  |
| engine | Q9 | clarify | withheld | no | 6 |  |
| engine | Q10 | answered | answered | yes | 2 | D-11 |
| engine | Q11 | answered | answered | yes | 2 | T-12 |
| engine | Q12 | answered | answered | yes | 2 | C-09 |
| engine | Q13 | answered | answered | yes | 2 | D-13 |
| engine | Q14 | answered | answered | yes | 2 | D-14, T-13 |
| engine | Q15 | answered | answered | yes | 2 | T-14 |
| engine | Q16 | answered | answered | yes | 2 | C-12 |
| engine | Q17 | answered | answered | yes | 2 | T-15 |
| engine | Q18 | withheld | withheld | yes | 4 |  |
| engine | Q19 | clarify | clarify | yes | 0 |  |
| engine | Q20 | withheld | withheld | yes | 6 |  |
| engine-adaptive | Q1 | answered | answered | yes | 2 | T-01, D-01 |
| engine-adaptive | Q2 | answered | answered | yes | 2 | C-05, T-03 |
| engine-adaptive | Q3 | answered | answered | yes | 2 | C-01 |
| engine-adaptive | Q4 | answered | answered | yes | 2 | D-09 |
| engine-adaptive | Q5 | answered | answered | yes | 2 | D-02 |
| engine-adaptive | Q6 | answered | answered | yes | 2 | T-09 |
| engine-adaptive | Q7 | withheld | withheld | yes | 6 |  |
| engine-adaptive | Q8 | clarify | clarify | yes | 0 |  |
| engine-adaptive | Q9 | clarify | withheld | no | 6 |  |
| engine-adaptive | Q10 | answered | answered | yes | 2 | D-11 |
| engine-adaptive | Q11 | answered | answered | no | 2 | D-12 |
| engine-adaptive | Q12 | answered | answered | yes | 2 | C-09 |
| engine-adaptive | Q13 | answered | answered | yes | 2 | D-13 |
| engine-adaptive | Q14 | answered | answered | yes | 2 | D-14, T-13 |
| engine-adaptive | Q15 | answered | answered | yes | 2 | T-14 |
| engine-adaptive | Q16 | answered | answered | yes | 2 | C-12 |
| engine-adaptive | Q17 | answered | answered | yes | 3 | T-15 |
| engine-adaptive | Q18 | withheld | withheld | yes | 6 |  |
| engine-adaptive | Q19 | clarify | clarify | yes | 0 |  |
| engine-adaptive | Q20 | withheld | withheld | yes | 6 |  |
