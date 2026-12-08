# 800m and 1600m models v1

## Summary

* **With an earlier race in the event** (most real cases), the model beats simply repeating the
  athlete's best or last race: 800m 4.10 s average error vs 4.40 s; 1600m 8.44 s vs 9.24 s, on
  athletes it never saw. The best any model could do on this data is about 2.5-3.1 s (800) and
  5.0-6.1 s (1600), because the same athlete's back-to-back races differ that much.
* **From other events only** (e.g. a 1600 from an 800 and a 3200), the fitted conversions are about
  twice as accurate as the standard distance formula (800m 5.6 s vs 10.3 s; 1600m 11.9 s vs 19.6 s). A cross country time alone also works
  (800m 6.5 s, 1600m 12.5 s).
  A 400 alone says little about the 1600 (29 s average error on 56 races; 6.6 s for the 800); the app warns when that is all
  there is.
* **Ranges are measured, not guessed**: 78-81% of held-out races land inside the stated 80% range
  in almost every group (71-75% when the only other event is a 400).
* The median error is close to zero; the mean is slightly fast (-0.5 s 800, -1.0 s 1600) because a
  few races go badly (falls, illness, tactical jogs). The range accounts for that.
* **High school check** (two teams, boys and girls, 2026; see below): both models beat repeating
  the last race or the season best overall (800 4.22 s vs 4.34 s; 1600 6.13 s vs 6.52 s). For boys'
  800s alone, the season best did better (3.98 s vs 4.30 s).
* 1500, 1600 and mile races are fitted together with the plain distance conversion. NRCD 1600m
  races run 4-7 s slower than athletes' 1500/mile form (lower-key college club meets). A fitted
  offset for that was tried and removed: it made high school 1600 predictions 4 s too slow.

## Accuracy in context

The average error is pulled up by a few bad races; the typical (median) race is much closer.
Errors as a share of race time, races with an earlier mark in the event:

| | Avg error | Median error | Avg as % of time | Within 2% of time | Best possible avg (noise floor) |
|---|---:|---:|---:|---:|---:|
| 400 (fitted 400, NRCD) | 1.44 s | | about 2.5% | | 0.96 s (1.7%) |
| 800 | 4.10 s | 2.9 s | 2.8% | 48% | 2.63 s (1.9%) |
| 1600 | 8.44 s | 5.9 s | 2.6% | 52% | 5.32 s (1.7%) |

The noise floor is how much the same athlete's back-to-back races (within 14 days) differ,
divided by the square root of 2: even a perfect model of fitness would miss by that much on
average. Relative to their floors, the 800 (1.6x) and 1600 (1.6x) sit where the 400 does (1.5x).

Where the error comes from (800 / 1600, average error, measured before the cross country input was added):

| Group | 800 | 1600 |
|---|---:|---:|
| Fast men (under 2:00 / 4:30) | 2.1 s (1.8%) | 4.8 s (1.8%) |
| Slow men (over 2:15 / 5:10) | 5.5 s (3.7%) | 11.0 s (3.3%) |
| Slow women (over 2:40 / 6:10) | 5.6 s (3.2%) | 13.7 s (3.4%) |
| Last race within 14 days | 3.6 s | 6.7 s |
| Last race over 4 months ago (new season) | 5.1 s | 10.8 s |
| Only one earlier race | 4.5 s | 9.2 s |
| Championship meets | 3.5 s | 7.9 s |

So the big errors are slower athletes, season openers and athletes with one earlier race.
College club results also include jogged and tactical races that high school coaches may
not see as often; the high school 400 errors were about 20% lower than NRCD's.

### Ideas tested (kept only if they reduced error on unseen athletes)

| Idea | 800 | 1600 | Kept? |
|---|---:|---:|---|
| Current model | 4.13 s | 8.65 s | |
| Best cross country time (5K/6K/8K) as an input | 4.10 s | 8.45 s | Yes |
| Championship race flag | 4.13 s | 8.65 s | No (fixes a 0.3-0.9 s bias, no accuracy gain) |
| Trend of the last two races | 4.12 s | 8.62 s | No (too small) |
| Number of earlier races | 4.12 s | 8.62 s | No (too small) |
| Speed vs endurance athlete type (400 vs 1600 ratio) for the 800 | 4.13 s | | No |
| Stronger or weaker date weighting (30-240 day half-life) | 4.59-4.60 s all races | 9.11-9.12 s | Flat; 60 days used |
| Robust fit that ignores bad races | 4.30 s | 9.00 s | No (worse) |

The model already works in percent (log time) and fits separate weights by sex and by which
events the athlete has, so the 800 and 1600 already have their own weights and categories.

What would actually move it: (1) high school results to check and recalibrate on, (2) the
coach's workout and mileage data for the weeks before a race, which is the information
race marks can't carry, and (3) knowing which races were run all-out.

## High school check (two teams, boys and girls, 2026 outdoor)

Races were read from the coach's screenshots, anonymised, scored and not saved (names and
times are not in this repo). 84 athletes, 684 races; 6 hand-timed girls' 800s were left out.
Every race was predicted only from earlier races that season (no 400 or cross country marks were
available), by the NRCD-fitted model with no high school fitting.

| | Races | Model | Repeat last race | Repeat season best | Avg of best and last | Noise floor | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|
| 800 boys | 142 | 4.30 s (3.0%) | 4.44 s | 3.98 s | 3.94 s | 3.53 s (2.5%) | 76% |
| 800 girls | 126 | 4.13 s (2.4%) | 4.93 s | 4.74 s | 4.64 s | 3.37 s (2.0%) | 87% |
| 800 all | 268 | 4.22 s (2.7%) | 4.67 s | 4.34 s | 4.27 s | 3.45 s (2.3%) | 81% |
| 1600 boys | 146 | 5.74 s (1.8%) | 6.32 s | 6.09 s | 6.03 s | 4.16 s (1.4%) | 87% |
| 1600 girls | 122 | 6.60 s (1.7%) | 7.28 s | 7.03 s | 6.57 s | 5.06 s (1.3%) | 93% |
| 1600 all | 268 | 6.13 s (1.8%) | 6.76 s | 6.52 s | 6.28 s | 4.59 s (1.4%) | 90% |

* The 800 model expected more improvement than the boys showed (1.5 s too fast on average), but
  predicted the girls clearly better than any simple rule. Across both it is the best single
  choice, so it stays.
* The 1600 ranges are too wide on high school races (90% inside an 80% range); they were
  measured on college club races, which vary more. More high school seasons would let them be
  narrowed.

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

6307 races by 3031 athletes with at least one earlier mark.

### Noise floor (back-to-back races within 14 days, same venue type)

| Sex | Pairs | Avg change (s) | Best possible avg error (s) |
|---|---:|---:|---:|
| F | 239 | 4.33 | 3.06 |
| M | 632 | 3.48 | 2.46 |

### Date-weighting half-life (cross-validated avg error, s)

| Half-life (days) | Avg error (s) |
|---|---:|
| 30 | 5.197 |
| 60 | 5.194 |
| 120 | 5.195 |
| 240 | 5.194 |
| none | 5.198 |

Chosen: 60.

### Held-out athletes

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last race (s) | Repeat best of past year (s) | Standard conversion (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 6307 | 3031 | 5.19 | -0.53 | 4.46 | 4.40 | 16.80 | 78% |
| Has a mark in the event | 3299 | 1364 | 4.10 | -0.32 | 4.46 | 4.40 |  | 78% |
| No mark in the event | 3008 | 2686 | 6.39 | -0.75 |  |  | 16.80 | 79% |
| Men, has mark | 2294 | 941 | 3.81 | -0.48 | 4.20 | 4.07 |  | 78% |
| Men, has mark, fast tier | 209 | 87 | 2.15 | +0.22 | 2.15 | 2.02 |  | 74% |
| Men, has mark, mid tier | 1369 | 605 | 3.28 | -0.23 | 3.54 | 3.53 |  | 78% |
| Men, has mark, slow tier | 716 | 364 | 5.31 | -1.16 | 6.07 | 5.71 |  | 78% |
| Men, no mark | 1986 | 1777 | 5.90 | -0.79 |  |  | 16.32 | 79% |
| Women, has mark | 1005 | 423 | 4.76 | +0.04 | 5.03 | 5.15 |  | 78% |
| Women, has mark, fast tier | 9 | 5 | 2.74 | +0.79 | 2.75 | 2.70 |  | 89% |
| Women, has mark, mid tier | 486 | 186 | 3.96 | +0.22 | 4.20 | 4.37 |  | 79% |
| Women, has mark, slow tier | 510 | 259 | 5.56 | -0.15 | 5.86 | 5.94 |  | 76% |
| Women, no mark | 1022 | 909 | 7.35 | -0.67 |  |  | 17.71 | 78% |
| Indoor races, has mark | 998 | 629 | 4.14 | -0.38 | 4.43 | 4.40 |  | 78% |
| Outdoor races, has mark | 2301 | 1116 | 4.08 | -0.30 | 4.47 | 4.40 |  | 78% |
| No mark in the event, has xc | 2577 | 2321 | 6.46 | -0.86 |  |  | 17.34 | 79% |
| No mark in the event, has 400 | 248 | 234 | 6.58 | -1.42 |  |  | 18.53 | 74% |
| No mark in the event, has 3200 | 451 | 422 | 5.36 | -0.70 |  |  | 8.58 | 77% |
| No mark in the event, has 1600 | 1155 | 1056 | 5.23 | -0.10 |  |  | 8.67 | 77% |

## 1600m

11925 races by 5037 athletes with at least one earlier mark.

### Noise floor (back-to-back races within 14 days, same venue type)

| Sex | Pairs | Avg change (s) | Best possible avg error (s) |
|---|---:|---:|---:|
| F | 498 | 8.56 | 6.05 |
| M | 1136 | 7.07 | 5.00 |

### Date-weighting half-life (cross-validated avg error, s)

| Half-life (days) | Avg error (s) |
|---|---:|
| 30 | 10.200 |
| 60 | 10.196 |
| 120 | 10.197 |
| 240 | 10.200 |
| none | 10.207 |

Chosen: 60.

### Held-out athletes

| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last race (s) | Repeat best of past year (s) | Standard conversion (s) | Inside 80% range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 11903 | 5025 | 10.20 | -1.04 | 9.34 | 9.24 | 25.05 | 79% |
| Has a mark in the event | 6847 | 2669 | 8.44 | -0.74 | 9.34 | 9.24 |  | 79% |
| No mark in the event | 5056 | 4445 | 12.57 | -1.46 |  |  | 25.05 | 79% |
| Men, has mark | 4758 | 1829 | 7.59 | -0.59 | 8.46 | 8.38 |  | 79% |
| Men, has mark, fast tier | 565 | 205 | 4.91 | +0.51 | 4.95 | 4.86 |  | 79% |
| Men, has mark, mid tier | 3023 | 1280 | 7.00 | -0.34 | 7.82 | 7.64 |  | 79% |
| Men, has mark, slow tier | 1170 | 565 | 10.41 | -1.75 | 11.82 | 11.99 |  | 79% |
| Men, no mark | 3345 | 2940 | 11.43 | -1.40 |  |  | 24.00 | 79% |
| Women, has mark | 2089 | 840 | 10.38 | -1.09 | 11.33 | 11.21 |  | 79% |
| Women, has mark, fast tier | 104 | 46 | 5.44 | +0.40 | 5.85 | 5.63 |  | 82% |
| Women, has mark, mid tier | 1211 | 521 | 9.00 | -0.72 | 9.71 | 9.61 |  | 79% |
| Women, has mark, slow tier | 774 | 372 | 13.19 | -1.87 | 14.59 | 14.47 |  | 80% |
| Women, no mark | 1711 | 1505 | 14.81 | -1.55 |  |  | 27.10 | 79% |
| Indoor races, has mark | 2701 | 1449 | 8.34 | -0.57 | 9.36 | 9.49 |  | 78% |
| Outdoor races, has mark | 4146 | 2058 | 8.51 | -0.85 | 9.32 | 9.08 |  | 80% |
| No mark in the event, has xc | 4754 | 4190 | 12.49 | -1.33 |  |  | 25.02 | 79% |
| No mark in the event, has 400 | 150 | 145 | 19.88 | -3.79 |  |  | 42.35 | 71% |
| No mark in the event, has 3200 | 784 | 740 | 9.72 | -0.94 |  |  | 16.77 | 77% |
| No mark in the event, has 800 | 561 | 541 | 11.81 | -1.69 |  |  | 27.48 | 77% |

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
