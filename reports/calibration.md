# Calibration

Every value the engine reports as a probability, against its ground-truth label.

| Probability | n | Positives | Brier | ECE | Plot |
|---|---|---|---|---|---|
| p_useful | 54 | 18 | 0.219 | 0.216 | reliability_p_useful.png |
| p_ambiguous | 20 | 2 | 0.359 | 0.556 | reliability_p_ambiguous.png |
| p_support | 47 | 18 | 0.077 | 0.200 | reliability_p_support.png |
| p_sufficient | 18 | 14 | 0.044 | 0.162 | reliability_p_sufficient.png |
| p_underspecified | 18 | 1 | 0.032 | 0.136 | reliability_p_underspecified.png |
| p_support (5-fold CV, fitted combiner) | 47 | 18 | 0.096 | 0.117 | reliability_p_support_cv.png |

## Scores (no label)

Contradiction strength has no ground-truth label in the data, so it is reported as a score, not a probability.

- contradiction_score values observed: 3, mean 0.937
