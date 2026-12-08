# 100m model v1

Each race is predicted from marks run in the 365 days before it. Outdoor 100s only; hand-timed races are not scored. Avg error is in seconds.

## NRCD college club (where conversions and weights were fitted)

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 100 (s) | Repeat 100 PR (s) | Inside 80% range | Measured 10th / 90th pct (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 2211 | 991 | 0.278 | -0.015 | 0.32 | 0.31 | 75% | -0.38 / +0.43 |
| Boys/men, has 100 | 945 | 383 | 0.262 | +0.010 | 0.30 | 0.30 | 72% | -0.37 / +0.39 |
| Girls/women, has 100 | 366 | 160 | 0.289 | -0.038 | 0.35 | 0.35 | 72% | -0.39 / +0.47 |
| Boys/men, no earlier 100 | 589 | 509 | 0.284 | -0.034 |  |  | 79% | -0.37 / +0.43 |
| Girls/women, no earlier 100 | 311 | 253 | 0.299 | -0.025 |  |  | 80% | -0.39 / +0.46 |

Noise floor (back-to-back 100s within 14 days, 565 pairs): about 0.20 s.
Wind: 146 races have a reading. Each 1 m/s of tailwind made the race 0.026 s faster than predicted (too few readings to fit; the model uses a published estimate instead).

## High school teams: two teams, boys and girls, 2024-2026 (not used for conversions)

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 100 (s) | Repeat 100 PR (s) | Inside 80% range | Measured 10th / 90th pct (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 362 | 65 | 0.218 | -0.005 | 0.24 | 0.23 | 80% | -0.30 / +0.36 |
| Boys/men, has 100 | 207 | 38 | 0.210 | +0.003 | 0.23 | 0.21 | 80% | -0.29 / +0.34 |
| Girls/women, has 100 | 143 | 23 | 0.228 | -0.020 | 0.26 | 0.25 | 78% | -0.30 / +0.40 |
| Boys/men, no earlier 100 | 6 | 6 | 0.257 | +0.073 |  |  | 83% | -0.30 / +0.28 |
| Girls/women, no earlier 100 | 6 | 6 | 0.195 | -0.028 |  |  | 100% | -0.21 / +0.32 |

Noise floor (250 pairs): about 0.15 s. No wind readings in this data.

The ranges with an earlier 100 were measured on these races, so their coverage here is in-sample.

## Conversions refitted on NRCD

| Sex | From | Races | Multiplier | Offset |
|---|---|---:|---:|---:|
| M | 200 | 356 | 0.357 | +3.28 |
| M | 60 | 482 | 1.542 | +0.34 |
| M | 400 | 120 | 0.128 | +4.95 |
| F | 200 | 187 | 0.376 | +2.92 |
| F | 60 | 246 | 1.679 | -0.63 |
| F | 400 | 41 | 0.089 | +7.76 |
