# Calibration

Every value the engine reports as a probability, against its ground-truth label.

| Probability | n | Positives | Brier | ECE | Plot |
|---|---|---|---|---|---|
| p_useful | 24 | 10 | 0.211 | 0.152 | reliability_p_useful.png |
| p_ambiguous | 9 | 1 | 0.348 | 0.543 | reliability_p_ambiguous.png |
| p_support | 18 | 10 | 0.120 | 0.263 | reliability_p_support.png |
| p_sufficient | 7 | 6 | 0.064 | 0.206 | reliability_p_sufficient.png |
| p_underspecified | 7 | 1 | 0.045 | 0.179 | reliability_p_underspecified.png |
| p_support (5-fold CV, fitted combiner) | 18 | 10 | 0.211 | 0.179 | reliability_p_support_cv.png |

## Scores (no label)

Contradiction strength has no ground-truth label in the data, so it is reported as a score, not a probability.

- contradiction_score values observed: 1, mean 0.940
