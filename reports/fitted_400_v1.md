# 400m fitted model v1

Every number below is out-of-sample: each race is predicted by a model fitted without that athlete (5-fold cross-validation by athlete). Same races, same inputs available to both models, except the fitted model also uses an 800 PR where there is one.

## Noise floor

How much the same athlete's 400 changes between back-to-back races (same venue type, within 14 days). A model that knew each athlete's true form exactly would still be off by roughly the last column.

| Group | Pairs | Avg change (s) | Median change (s) | Implied best possible avg error (s) |
|---|---:|---:|---:|---:|
| All | 528 | 1.36 | 0.94 | 0.96 |
| M | 342 | 1.31 | 0.91 | 0.92 |
| F | 186 | 1.47 | 1.00 | 1.04 |

## Fitted vs baseline

Range hit = share of races whose actual time fell inside the stated range. The baseline's range is always ±0.35 s; the fitted range targets 80%.

| Group | Races | Baseline avg error (s) | Fitted avg error (s) | Change | Baseline within 0.3 s | Fitted within 0.3 s | Baseline range hit | Fitted range hit | Fitted range (avg half-width) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 2078 | 1.66 | 1.59 | -4% | 17% | 16% | 19% | 77% | ±2.23 |
| Has prior 400 | 1802 | 1.48 | 1.44 | -3% | 17% | 17% | 20% | 78% | ±2.08 |
| No prior 400 | 276 | 2.77 | 2.60 | -6% | 14% | 8% | 15% | 76% | ±3.21 |
| Men, has 400 | 1230 | 1.36 | 1.34 | -2% | 18% | 19% | 21% | 78% | ±1.93 |
| Women, has 400 | 572 | 1.74 | 1.66 | -5% | 16% | 15% | 18% | 76% | ±2.39 |
| Men, no 400 | 183 | 2.28 | 2.35 | +3% | 15% | 9% | 17% | 77% | ±2.93 |
| Women, no 400 | 93 | 3.76 | 3.10 | -17% | 11% | 6% | 11% | 74% | ±3.77 |
| Indoor target | 630 | 1.54 | 1.42 | -8% | 18% | 17% | 20% | 79% | ±2.11 |
| Outdoor target | 1172 | 1.45 | 1.45 | -0% | 17% | 18% | 20% | 77% | ±2.06 |

## By level (prior 400 PR)

| Group | Races | Baseline avg error (s) | Fitted avg error (s) | Change | Baseline within 0.3 s | Fitted within 0.3 s | Baseline range hit | Fitted range hit | Fitted range (avg half-width) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M under 50 | 49 | 0.87 | 0.91 | +4% | 24% | 24% | 27% | 82% | ±1.41 |
| M 50-55 | 643 | 1.10 | 1.09 | -1% | 20% | 21% | 23% | 79% | ±1.56 |
| M 55-60 | 399 | 1.35 | 1.34 | -0% | 17% | 17% | 21% | 80% | ±2.22 |
| M 60+ | 139 | 2.80 | 2.65 | -5% | 7% | 11% | 9% | 68% | ±3.00 |
| F under 58 | 20 | 1.88 | 1.77 | -6% | 10% | 10% | 15% | 60% | ±2.15 |
| F 58-64 | 195 | 1.33 | 1.15 | -14% | 20% | 22% | 24% | 82% | ±2.06 |
| F 64-70 | 266 | 1.67 | 1.64 | -2% | 16% | 12% | 18% | 76% | ±2.41 |
| F 70+ | 91 | 2.83 | 2.77 | -2% | 7% | 12% | 7% | 67% | ±3.13 |

## Date weighting

Cross-validated average error for each half-life used to weight past 400s (a 400 run one half-life ago counts half as much as one run today).

| Half-life (days) | Avg error (s) |
|---|---:|
| 14 | 1.605 |
| 30 | 1.600 |
| 60 | 1.595 |
| 120 | 1.594 ← chosen |
| 240 | 1.595 |
| none (plain average) | 1.598 |

## What the fitted model learned

Speed-only conversions (no 400 history), fitted on all data: 400 ≈ intercept + slope × mark.

| Model | Races used | Intercept | Slope | Indoor adj. (s) |
|---|---:|---:|---:|---:|
| F, 200 only | 72 | +0.22 | 2.278 | -1.06 |
| M, 200 only | 145 | +1.32 | 2.187 | +0.71 |

80% ranges (10th to 90th percentile of past errors), fitted on all data:

| Group | Low (s) | High (s) |
|---|---:|---:|
| *, has_400 | -1.96 | +2.06 |
| *, no_400 | -2.92 | +3.34 |
| F, has_400 | -2.35 | +2.17 |
| F, has_400, fast | -1.56 | +1.60 |
| F, has_400, mid | -2.14 | +2.11 |
| F, has_400, slow | -2.99 | +3.12 |
| F, no_400 | -2.64 | +5.18 |
| F, no_400, mid | -2.11 | +4.18 |
| M, has_400 | -1.79 | +2.02 |
| M, has_400, fast | -1.32 | +1.48 |
| M, has_400, mid | -1.54 | +1.57 |
| M, has_400, slow | -2.34 | +3.62 |
| M, no_400 | -3.04 | +2.51 |
| M, no_400, mid | -2.72 | +1.90 |
| M, no_400, slow | -4.08 | +3.20 |

## Caveats

* Collegiate club athletes (NRCD), not high school. Fit again on team data before trusting the exact constants for a high school roster.
* NRCD's commercial-use status is unconfirmed, so these parameters are for research until it is.
* Relay splits, workouts, wind and FAT/hand timing aren't in this data, so the model doesn't use them yet.
