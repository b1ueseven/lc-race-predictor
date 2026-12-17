# High school season pages: model check

10 teams, seasons 2023, 2024, 2025, 2026. Source: Athletic.net team season pages copied by hand (commercial use unconfirmed; research only). Athletes are de-identified.

Average error in seconds on races that had an earlier race in the same event that season (the bar: beat both 'repeat last race' and 'repeat season best'). Lowest in **bold**. HS fit is scored on teams it never saw (leave one team out).

| Event | Sex | Races | Athletes | Repeat last | Repeat best | App now | HS fit | App beats both | HS fit beats both |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 100m | boys | 4341 | 874 | 0.26 | 0.25 | 0.23 | 0.23 ** | yes | yes |
| 100m | girls | 2871 | 586 | 0.30 | 0.27 | 0.27 | 0.26 ** | no | yes |
| 100m | both | 7212 | 1460 | 0.28 | 0.26 | 0.25 | 0.24 ** | yes | yes |
| 200m | boys | 2776 | 643 | 0.54 | 0.50 | 0.46 | 0.45 ** | yes | yes |
| 200m | girls | 1893 | 409 | 0.59 | 0.55 | 0.54 | 0.52 ** | yes | yes |
| 200m | both | 4669 | 1052 | 0.56 | 0.52 | 0.49 | 0.48 ** | yes | yes |
| 400m | boys | 1413 | 304 | 1.06 | 1.01 | 0.96 | 0.93 ** | yes | yes |
| 400m | girls | 850 | 187 | 1.29 | 1.19 | 1.16 | 1.15 ** | yes | yes |
| 400m | both | 2263 | 491 | 1.15 | 1.08 | 1.04 | 1.01 ** | yes | yes |
| 800m | boys | 2186 | 486 | 3.75 | 3.40 | 3.39 | 3.14 ** | yes | yes |
| 800m | girls | 1548 | 324 | 4.29 | 3.90 | 4.11 | 3.69 ** | no | yes |
| 800m | both | 3734 | 810 | 3.97 | 3.61 | 3.69 | 3.37 ** | no | yes |
| 1600m | boys | 3637 | 594 | 7.09 | 6.44 | 5.93 | 5.70 ** | yes | yes |
| 1600m | girls | 2115 | 345 | 8.32 | 7.51 | 7.21 | 6.85 ** | yes | yes |
| 1600m | both | 5752 | 939 | 7.54 | 6.83 | 6.40 | 6.12 ** | yes | yes |

## Season openers

First race of the season in an event, for athletes who ran it last season or ran cross country last fall. The opener fit is scored leave one team out.

| Event | Runners | Races | Repeat last season's best | App now | Opener fit |
|---|---|---:|---:|---:|---:|
| 100m | all with last season | 708 | 0.38 | 0.35 | 0.34 |
| 200m | all with last season | 517 | 0.80 | 0.73 | 0.70 |
| 400m | all with last season | 339 | 1.90 | 1.94 | 1.83 |
| 800m | all with last season | 576 | 5.78 | 4.91 | 4.75 |
| 800m | with last fall's XC | 522 | 5.72 | 4.85 | 4.72 |
| 800m | XC only, no track last year | 738 | - | 7.62 | 6.07 |
| 1600m | all with last season | 649 | 12.26 | 11.11 | 10.81 |
| 1600m | with last fall's XC | 607 | 11.97 | 10.84 | 10.60 |
| 1600m | XC only, no track last year | 675 | - | 16.75 | 11.96 |

## HS fit weights (fitted on all teams)

Prediction = season best + sum of (weight x input). Inputs are seconds relative to the season best; 'base', 'girls' and 'has last season' are in seconds; 'races so far' is per 8 races.

| Event | base | girls | app - SB | last - SB | last season - SB | has last season | races so far | has XC | XC - SB | XC growth |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m | -0.076 | -0.001 | +0.695 | +0.044 | -0.056 | +0.064 | +0.185 | +0.000 | +0.000 | +0.000 |
| 200m | -0.217 | -0.041 | +0.818 | +0.060 | -0.079 | +0.131 | +0.383 | +0.000 | +0.000 | +0.000 |
| 400m | -0.517 | +0.076 | +0.781 | -0.042 | +0.013 | +0.147 | +0.660 | +0.000 | +0.000 | +0.000 |
| 800m | -0.969 | -0.196 | +0.384 | +0.033 | +0.058 | +0.262 | +1.484 | -0.244 | +0.013 | +0.006 |
| 1600m | -2.530 | +0.924 | +0.691 | -0.014 | -0.011 | +1.737 | +3.352 | +1.370 | -0.046 | +0.015 |

Opener fit (base = last season's best, else the XC time):

| Event | base | girls | app - base | XC only | has XC | XC - base | XC growth |
|---|---:|---:|---:|---:|---:|---:|---:|
| 100m | +0.013 | +0.200 | +1.595 | +0.000 | +0.000 | +0.000 | +0.000 |
| 200m | +0.127 | +0.237 | +1.250 | +0.000 | +0.000 | +0.000 | +0.000 |
| 400m | +0.162 | +0.631 | +0.446 | +0.000 | +0.000 | +0.000 | +0.000 |
| 800m | +3.595 | -1.188 | +0.646 | -0.008 | -5.775 | +0.197 | -0.005 |
| 1600m | +6.689 | +0.087 | +0.525 | -0.436 | -6.825 | +0.292 | +0.081 |

Caveat: dates inside a season are estimated from race order, so a mark from another event can land slightly before or after its real date.
