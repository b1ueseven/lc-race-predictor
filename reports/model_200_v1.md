# 200m model v1

Each race is predicted from marks run in the 365 days before it. Outdoor 200s only; hand-timed races are not scored.

## NRCD college club (where conversions and weights were fitted)

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 200 (s) | Repeat 200 PR (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 2178 | 1066 | 0.64 | -0.01 | 0.65 | 0.62 | 72% |
| Has earlier 200 | 1826 | 863 | 0.60 | +0.01 | 0.65 | 0.62 | 72% |
| No earlier 200 | 352 | 322 | 0.86 | -0.13 |  |  | 76% |
| Boys/men, has 200 | 1230 | 572 | 0.59 | -0.03 | 0.65 | 0.61 | 68% |
| Girls/women, has 200 | 596 | 291 | 0.62 | +0.08 | 0.65 | 0.63 | 79% |

## High school teams: two teams, boys and girls, 2024-2026 (not used for conversions or weights)

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 200 (s) | Repeat 200 PR (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 320 | 80 | 0.59 | -0.03 | 0.60 | 0.61 | 78% |
| Has earlier 200 | 285 | 71 | 0.56 | -0.03 | 0.60 | 0.61 | 78% |
| No earlier 200 | 35 | 35 | 0.80 | -0.01 |  |  | 77% |
| Boys/men, has 200 | 150 | 43 | 0.50 | -0.12 | 0.56 | 0.56 | 76% |
| Girls/women, has 200 | 135 | 28 | 0.63 | +0.06 | 0.64 | 0.67 | 79% |

The 80% ranges were measured on these high school races, so their coverage here is in-sample.

## Conversions refitted on NRCD

| Sex | From | Races | Multiplier | Offset |
|---|---|---:|---:|---:|
| M | 100 | 116 | 2.023 | +0.14 |
| M | 400 | 162 | 0.364 | +4.66 |
| F | 100 | 45 | 2.296 | -2.69 |
| F | 400 | 61 | 0.376 | +4.44 |
