# Calibration

Every value the engine reports as a probability, against its ground-truth label.

| Probability | n | Positives | Brier | ECE | Plot |
|---|---|---|---|---|---|
| p_useful | 54 | 18 | 0.220 | 0.220 | reliability_p_useful.png |
| p_ambiguous | 20 | 2 | 0.371 | 0.567 | reliability_p_ambiguous.png |
| p_support | 47 | 18 | 0.076 | 0.199 | reliability_p_support.png |
| p_sufficient | 18 | 14 | 0.041 | 0.160 | reliability_p_sufficient.png |
| p_underspecified | 18 | 1 | 0.029 | 0.132 | reliability_p_underspecified.png |

## Scores (no label)

Contradiction strength has no ground-truth label in the data, so it is reported as a score, not a probability.

- contradiction_score values observed: 3, mean 0.940
