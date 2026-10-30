# Calibration

Every value the engine reports as a probability, against its ground-truth label.

| Probability | n | Positives | Brier | ECE | Plot |
|---|---|---|---|---|---|
| p_useful | 145 | 37 | 0.122 | 0.200 | reliability_p_useful.png |
| p_ambiguous | 30 | 3 | 0.310 | 0.487 | reliability_p_ambiguous.png |
| p_support | 259 | 34 | 0.067 | 0.124 | reliability_p_support.png |
| p_sufficient | 29 | 18 | 0.131 | 0.082 | reliability_p_sufficient.png |
| p_underspecified | 29 | 0 | 0.059 | 0.153 | reliability_p_underspecified.png |

## Scores (no label)

Contradiction strength has no ground-truth label in the data, so it is reported as a score, not a probability.

- contradiction_score values observed: 18, mean 0.827
