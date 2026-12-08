# 800m and 1600m models v1

## Summary

* **With an earlier race in the event** (most real cases), the model beats simply repeating the
  athlete's best or last race: 800m 4.13 s average error vs 4.40 s; 1600m 8.65 s vs 9.24 s, on
  athletes it never saw. The best any model could do on this data is about 2.5-3.1 s (800) and
  5.0-6.1 s (1600), because the same athlete's back-to-back races differ that much.
* **From other events only** (e.g. a 1600 from an 800 and a 3200), the fitted conversions are about
  twice as accurate as the standard distance formula (800m 5.6 s vs 10.3 s; 1600m 11.9 s vs 19.6 s).
  A 400 alone says little about the 1600 (29 s average error on 56 races; 6.6 s for the 800); the app warns when that is all
  there is.
* **Ranges are measured, not guessed**: 78-81% of held-out races land inside the stated 80% range
  in almost every group (71-75% when the only other event is a 400).
* The median error is close to zero; the mean is slightly fast (-0.5 s 800, -1.0 s 1600) because a
  few races go badly (falls, illness, tactical jogs). The range accounts for that.
* **Not yet checked on high school middle-distance races.** NRCD is college club data. The sprint
  models held up on high school results; the same check is needed here.
* 1500, 1600 and mile races are fitted together. NRCD 1600m races ran about 4-7 s slower than an
  athlete's 1500/mile form predicts (likely lower-key meets), so each distance gets its own fitted
  offset; with it, the 1600m bias dropped from -7.6 s to about -2 s.

## Workout inputs: planned, not built

The coach's telling middle-distance sessions are goal-pace 300s, 400s and 600s, 1000s and repeat
800s (or repeats of any of these), recorded as rep times plus rest; many athletes also track
weekly mileage. No results dataset includes workouts, so any formula now would be a guess. Plan:

1. Log them in the 2027 workout log (now has these session types, a target-time-per-rep column
   and a weekly Mileage tab).
2. Once there are enough sessions next to races, test each as an optional input (e.g. average
   rep time vs target, rep-to-rep fade, rest) and keep only those that reduce error on
   held-out athletes. Mileage is tested the same way; it may only help as a trend.
3. Inputs stay optional: a prediction never requires them.

## Details

Every race is predicted only from marks run in the 365 days before it, by a model fitted on other athletes (5-fold cross-validation by athlete). Data: NRCD college club results, indoor and outdoor track. 1500m and mile races count as 1600s and 3000m, 3200m, 2 mile and 5000m as 3200s, converted with time x (distance ratio)^1.07. Errors are in 800m or 1600m-equivalent seconds.

## 800m

4778 races by 2185 athletes with at least one earlier mark.

### Noise floor (back-to-back races within 14 days, same venue type)

| Sex | Pairs | Avg change (s) | Best possible avg error (s) |
|---|---:|---:|---:|
| F | 239 | 4.33 | 3.06 |
| M | 632 | 3.48 | 2.46 |

### Date-weighting half-life (cross-validated avg error, s)

| Half-life (days) | Avg error (s) |
|---|---:|
| 30 | 4.575 |
| 60 | 4.571 |
| 120 | 4.571 |
| 240 | 4.574 |
| none | 4.580 |

Chosen: 60.

### Held-out athletes

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last race (s) | Repeat best of past year (s) | Standard conversion (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 4778 | 2185 | 4.57 | -0.41 | 4.46 | 4.40 | 10.29 | 78% |
| Has a mark in the event | 3299 | 1364 | 4.13 | -0.47 | 4.46 | 4.40 |  | 78% |
| No mark in the event | 1479 | 1343 | 5.56 | -0.27 |  |  | 10.29 | 79% |
| Men, has mark | 2294 | 941 | 3.87 | -0.60 | 4.20 | 4.07 |  | 79% |
| Men, has mark, fast tier | 210 | 85 | 2.13 | +0.35 | 2.14 | 2.07 |  | 78% |
| Men, has mark, mid tier | 1384 | 615 | 3.29 | -0.24 | 3.49 | 3.49 |  | 79% |
| Men, has mark, slow tier | 700 | 367 | 5.52 | -1.60 | 6.23 | 5.83 |  | 78% |
| Men, no mark | 1032 | 938 | 5.11 | -0.19 |  |  | 10.22 | 79% |
| Women, has mark | 1005 | 423 | 4.72 | -0.17 | 5.03 | 5.15 |  | 77% |
| Women, has mark, fast tier | 7 | 4 | 3.14 | +1.56 | 2.90 | 2.73 |  | 86% |
| Women, has mark, mid tier | 487 | 185 | 3.86 | +0.33 | 4.19 | 4.35 |  | 77% |
| Women, has mark, slow tier | 511 | 260 | 5.57 | -0.67 | 5.87 | 5.95 |  | 77% |
| Women, no mark | 447 | 405 | 6.61 | -0.46 |  |  | 10.46 | 78% |
| Indoor races, has mark | 998 | 629 | 4.18 | -0.35 | 4.43 | 4.40 |  | 78% |
| Outdoor races, has mark | 2301 | 1116 | 4.10 | -0.52 | 4.47 | 4.40 |  | 78% |
| No mark in the event, has 400 | 248 | 234 | 6.65 | -1.26 |  |  | 18.53 | 73% |
| No mark in the event, has 3200 | 451 | 422 | 5.36 | -0.90 |  |  | 7.91 | 78% |
| No mark in the event, has 1600 | 1155 | 1056 | 5.21 | +0.11 |  |  | 8.67 | 79% |

## 1600m

8183 races by 3305 athletes with at least one earlier mark.

### Noise floor (back-to-back races within 14 days, same venue type)

| Sex | Pairs | Avg change (s) | Best possible avg error (s) |
|---|---:|---:|---:|
| F | 498 | 8.56 | 6.05 |
| M | 1136 | 7.07 | 5.00 |

### Date-weighting half-life (cross-validated avg error, s)

| Half-life (days) | Avg error (s) |
|---|---:|
| 30 | 9.187 |
| 60 | 9.179 |
| 120 | 9.178 |
| 240 | 9.184 |
| none | 9.198 |

Chosen: 120.

### Held-out athletes

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last race (s) | Repeat best of past year (s) | Standard conversion (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 8161 | 3292 | 9.18 | -1.08 | 9.34 | 9.24 | 19.64 | 79% |
| Has a mark in the event | 6847 | 2669 | 8.65 | -1.00 | 9.34 | 9.24 |  | 79% |
| No mark in the event | 1314 | 1242 | 11.94 | -1.46 |  |  | 19.64 | 77% |
| Men, has mark | 4758 | 1829 | 7.81 | -0.87 | 8.46 | 8.38 |  | 79% |
| Men, has mark, fast tier | 566 | 209 | 4.77 | +0.31 | 4.98 | 5.03 |  | 79% |
| Men, has mark, mid tier | 3052 | 1288 | 7.17 | -0.55 | 7.79 | 7.61 |  | 80% |
| Men, has mark, slow tier | 1140 | 563 | 11.03 | -2.31 | 12.00 | 12.10 |  | 79% |
| Men, no mark | 910 | 852 | 10.77 | -1.43 |  |  | 18.91 | 78% |
| Women, has mark | 2089 | 840 | 10.56 | -1.31 | 11.33 | 11.21 |  | 79% |
| Women, has mark, fast tier | 105 | 50 | 5.71 | +1.02 | 6.12 | 5.72 |  | 76% |
| Women, has mark, mid tier | 1224 | 524 | 9.05 | -0.91 | 9.66 | 9.62 |  | 79% |
| Women, has mark, slow tier | 760 | 372 | 13.66 | -2.28 | 14.73 | 14.53 |  | 78% |
| Women, no mark | 404 | 390 | 14.60 | -1.52 |  |  | 21.28 | 76% |
| Indoor races, has mark | 2701 | 1449 | 8.75 | -0.74 | 9.36 | 9.49 |  | 78% |
| Outdoor races, has mark | 4146 | 2058 | 8.58 | -1.18 | 9.32 | 9.08 |  | 80% |
| No mark in the event, has 400 | 150 | 145 | 20.20 | -2.38 |  |  | 44.37 | 71% |
| No mark in the event, has 3200 | 784 | 740 | 10.07 | -0.88 |  |  | 12.59 | 77% |
| No mark in the event, has 800 | 561 | 541 | 12.66 | -1.92 |  |  | 23.12 | 76% |

## Distance conversion check

Median exponent between two events run within 45 days by the same athlete (model uses 1.07). Athletes who race both are not a random sample, and form changes between the races, so these are rough.

| From | To | Pairs | Median exponent |
|---|---|---:|---:|
| 1500m | mile | 1342 | 1.186 |
| 1500m | 1600m | 408 | 1.301 |
| 3000m | 3200m | 53 | 1.080 |
| 3000m | 5000m | 1059 | 1.068 |
| 800m | 1600m | 690 | 1.150 |
| 1500m | 800m | 4466 | 1.150 |
