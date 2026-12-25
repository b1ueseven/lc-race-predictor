# Accuracy for different kinds of athletes

Written by `python -m racepred.validation.by_group` with model version 2026-12-25. How groups and scores are made is explained at the top of that file. Ten high school teams, 2023-2026, de-identified. **Every team is scored by a fit that never saw it.**

Average miss and lean are shares of the race time. Lean is result minus prediction: plus means athletes ran slower than predicted. The likely range is built to hold 80%. "Repeating the best" is the past year's best on the races that have one. "(tie)" means the difference could be chance. \* marks groups under 200 races.

## Overall

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All, teams left out | 29,462 | 2,679 | 2.11% | 2.07 to 2.14 | 82% | 81 to 83 | +0.10% | 2.18% | 1.95% |
| All, live weights (front page) | 29,462 | 2,679 | 2.09% | 2.06 to 2.13 | 82% | 82 to 83 | +0.10% | 2.18% | 1.93% |

2,763 of 32,225 races (9%) had nothing earlier to predict from and got no prediction.

## Boys and girls

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Boys | 17,936 | 1,616 | 2.09% | 2.04 to 2.14 | 82% | 81 to 83 | +0.11% | 2.14% | 1.94% |
| Girls | 11,526 | 1,063 | 2.13% | 2.08 to 2.18 | 82% | 81 to 83 | +0.07% | 2.23% | 1.96% |

## Grade

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 9 | 8,150 | 1,311 | 2.20% | 2.14 to 2.26 | 80% | 79 to 81 | +0.10% | 2.07% | 1.92% |
| 10 | 8,206 | 1,240 | 2.13% | 2.07 to 2.19 | 82% | 81 to 83 | +0.05% | 2.18% | 2.00% |
| 11 | 7,314 | 1,070 | 2.02% | 1.96 to 2.08 | 84% | 83 to 85 | +0.10% | 2.18% | 1.90% |
| 12 | 5,792 | 805 | 2.06% | 1.99 to 2.13 | 84% | 82 to 85 | +0.16% | 2.30% | 1.96% |

2024 on only, when earlier seasons were there to use:

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 9 | 6,274 | 1,013 | 2.19% | 2.12 to 2.26 | 80% | 79 to 81 | +0.08% | 2.05% | 1.90% |
| 10 | 5,988 | 906 | 2.13% | 2.06 to 2.20 | 82% | 81 to 83 | +0.05% | 2.21% | 2.02% |
| 11 | 5,679 | 817 | 2.00% | 1.93 to 2.06 | 84% | 83 to 85 | +0.09% | 2.22% | 1.91% |
| 12 | 4,664 | 649 | 2.08% | 2.00 to 2.15 | 83% | 82 to 84 | +0.20% | 2.37% | 2.00% |

Only races in an event already run that season, so grades are compared at the same stage:

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 9 | 6,797 | 1,295 | 1.92% | 1.87 to 1.98 | 81% | 79 to 82 | -0.02% | 2.07% | 1.92% |
| 10 | 6,507 | 1,197 | 1.86% | 1.80 to 1.92 | 83% | 82 to 84 | +0.00% | 2.03% | 1.86% |
| 11 | 5,757 | 1,026 | 1.76% | 1.71 to 1.82 | 85% | 84 to 86 | +0.01% | 2.01% | 1.76% |
| 12 | 4,569 | 769 | 1.81% | 1.75 to 1.87 | 85% | 84 to 86 | +0.07% | 2.10% | 1.81% |

## Speed

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fastest tenth | 4,439 | 394 | 1.67% | 1.61 to 1.73 | 87% | 86 to 88 | +0.29% | 1.86% | 1.64% |
| Rest of the fastest third | 7,445 | 953 | 1.85% | 1.80 to 1.91 | 86% | 85 to 87 | +0.16% | 1.95% | 1.76% |
| Middle third | 9,002 | 1,540 | 2.06% | 2.01 to 2.12 | 83% | 83 to 84 | +0.12% | 2.12% | 1.90% |
| Slowest third | 8,576 | 1,511 | 2.60% | 2.53 to 2.67 | 74% | 73 to 75 | -0.08% | 2.64% | 2.36% |

Only races in an event already run that season:

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fastest tenth | 3,995 | 388 | 1.58% | 1.52 to 1.63 | 88% | 87 to 89 | +0.20% | 1.75% | 1.58% |
| Rest of the fastest third | 5,997 | 890 | 1.65% | 1.60 to 1.69 | 88% | 87 to 89 | +0.06% | 1.81% | 1.65% |
| Middle third | 7,003 | 1,417 | 1.77% | 1.73 to 1.82 | 84% | 83 to 85 | +0.04% | 1.96% | 1.77% |
| Slowest third | 6,635 | 1,399 | 2.25% | 2.19 to 2.32 | 75% | 73 to 76 | -0.18% | 2.54% | 2.25% |

## How much the athlete had raced the event

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Never, or over a year ago | 3,107 | 1,950 | 3.46% | 3.34 to 3.58 | 77% | 75 to 78 | +0.82% | - | - |
| 1 race in the past year | 5,199 | 2,602 | 2.36% | 2.29 to 2.43 | 75% | 74 to 76 | -0.51% | 2.70% | 2.36% |
| 2 races | 4,832 | 2,382 | 1.93% | 1.88 to 1.99 | 82% | 81 to 83 | +0.10% | 2.05% | 1.93% |
| 3 to 5 races | 11,592 | 2,033 | 1.85% | 1.81 to 1.89 | 85% | 84 to 86 | +0.18% | 2.02% | 1.85% |
| 6 or more races | 4,732 | 691 | 1.75% | 1.69 to 1.81 | 86% | 85 to 88 | +0.10% | 2.12% | 1.75% |

## Point in the season

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Already raced it this season | 23,630 | 2,653 | 1.84% | 1.81 to 1.87 | 83% | 82 to 84 | +0.01% | 2.05% | 1.84% |
| First race of the season | 2,725 | 1,130 | 2.84% | 2.74 to 2.95 | 79% | 78 to 81 | +0.05% | 3.27% | 2.84% |
| New event | 3,107 | 1,950 | 3.46% | 3.34 to 3.58 | 77% | 75 to 78 | +0.82% | - | - |

## Event

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m | 8,242 | 1,549 | 1.88% | 1.83 to 1.93 | 76% | 75 to 77 | +0.04% | 2.02% | 1.84% |
| 200m | 5,919 | 1,253 | 1.90% | 1.85 to 1.97 | 81% | 79 to 82 | +0.03% | 1.98% | 1.80% |
| 400m | 2,983 | 712 | 2.19% | 2.08 to 2.31 | 84% | 82 to 86 | +0.58% | 1.94% | 1.80% |
| 800m | 5,177 | 982 | 2.61% | 2.54 to 2.70 | 84% | 83 to 85 | +0.04% | 2.70% | 2.36% |
| 1600m | 7,141 | 996 | 2.13% | 2.08 to 2.19 | 88% | 87 to 88 | +0.06% | 2.27% | 1.98% |

## Season

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2023 | 6,857 | 1,042 | 2.12% | 2.07 to 2.19 | 81% | 80 to 82 | +0.10% | 2.07% | 1.91% |
| 2024 | 7,400 | 1,149 | 2.02% | 1.96 to 2.09 | 83% | 82 to 84 | +0.01% | 2.12% | 1.89% |
| 2025 | 7,681 | 1,120 | 2.11% | 2.04 to 2.17 | 82% | 81 to 83 | +0.01% | 2.16% | 1.96% |
| 2026 | 7,524 | 1,117 | 2.17% | 2.11 to 2.23 | 82% | 81 to 83 | +0.27% | 2.33% | 2.01% |

## Average miss in seconds

| Event | All | Boys | Girls |
|---|---:|---:|---:|
| 100m | 0.26 | 0.24 | 0.27 |
| 200m | 0.54 | 0.50 | 0.59 |
| 400m | 1.39 | 1.21 | 1.69 |
| 800m | 3.98 | 3.78 | 4.28 |
| 1600m | 7.18 | 6.67 | 8.07 |

| Event | Grade 9 | Grade 10 | Grade 11 | Grade 12 |
|---|---:|---:|---:|---:|
| 100m | 0.27 | 0.26 | 0.25 | 0.24 |
| 200m | 0.57 | 0.55 | 0.53 | 0.48 |
| 400m | 1.54 | 1.40 | 1.27 | 1.33 |
| 800m | 4.63 | 4.17 | 3.61 | 3.45 |
| 1600m | 7.79 | 7.36 | 6.62 | 6.88 |

| Event | Fastest tenth | Rest of the fastest third | Middle third | Slowest third |
|---|---:|---:|---:|---:|
| 100m | 0.19 | 0.22 | 0.24 | 0.33 |
| 200m | 0.38 | 0.44 | 0.51 | 0.73 |
| 400m | 0.84 | 1.11 | 1.34 | 2.07 |
| 800m | 2.41 | 3.17 | 4.07 | 5.55 |
| 1600m | 5.28 | 5.58 | 6.88 | 9.73 |

| Event | Never, or over a year ago | 1 race in the past year | 2 races | 3 to 5 races | 6 or more races |
|---|---:|---:|---:|---:|---:|
| 100m | 0.41 | 0.33 | 0.25 | 0.23 | 0.21 |
| 200m | 0.76 | 0.65 | 0.49 | 0.47 | 0.42 |
| 400m | 3.20 | 1.49 | 1.17 | 1.01 | 0.86 |
| 800m | 6.06 | 4.25 | 3.61 | 3.38 | 2.99 |
| 1600m | 12.27 | 7.33 | 6.75 | 6.48 | 6.15 |

## Weakest and strongest corners

Event, sex, speed and point in the season together, groups of 60 races or more. The ten where the likely range held least, then the five where it held most.

| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | Repeating the best | Gressen, same races |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m, boys, slowest third, new event * | 61 | 61 | 2.98% | 2.35 to 3.68 | 56% | 43 to 67 | +1.77% | - | - |
| 100m, girls, slowest third, already raced it this season | 852 | 284 | 2.09% | 1.95 to 2.24 | 62% | 59 to 66 | -0.48% | 2.31% | 2.09% |
| 200m, girls, slowest third, new event * | 152 | 150 | 2.99% | 2.59 to 3.39 | 62% | 55 to 70 | -1.41% | - | - |
| 400m, girls, slowest third, already raced it this season * | 167 | 72 | 2.44% | 2.10 to 2.82 | 63% | 54 to 71 | -0.06% | 2.66% | 2.44% |
| 200m, boys, slowest third, already raced it this season | 845 | 303 | 2.16% | 2.00 to 2.35 | 66% | 62 to 69 | -0.24% | 2.42% | 2.16% |
| 200m, boys, slowest third, new event * | 161 | 160 | 3.19% | 2.77 to 3.62 | 66% | 58 to 73 | +0.66% | - | - |
| 100m, boys, slowest third, already raced it this season | 1,357 | 425 | 2.25% | 2.09 to 2.41 | 66% | 63 to 69 | -0.46% | 2.40% | 2.25% |
| 800m, boys, slowest third, new event | 220 | 220 | 4.84% | 4.32 to 5.35 | 67% | 61 to 73 | +1.28% | - | - |
| 1600m, girls, slowest third, new event * | 122 | 120 | 4.11% | 3.59 to 4.68 | 68% | 60 to 76 | -0.55% | - | - |
| 400m, girls, slowest third, new event * | 71 | 69 | 5.17% | 4.37 to 5.97 | 69% | 59 to 79 | +4.00% | - | - |
| 400m, boys, rest of the fastest third, already raced it this season | 376 | 107 | 1.36% | 1.21 to 1.56 | 94% | 91 to 96 | +0.09% | 1.52% | 1.36% |
| 1600m, boys, rest of the fastest third, new event * | 70 | 70 | 2.49% | 2.06 to 2.94 | 94% | 89 to 100 | +0.19% | - | - |
| 400m, girls, fastest tenth, already raced it this season * | 162 | 29 | 1.34% | 1.17 to 1.53 | 94% | 91 to 97 | +0.07% | 1.49% | 1.34% (tie) |
| 200m, girls, fastest tenth, already raced it this season | 351 | 51 | 1.40% | 1.25 to 1.57 | 95% | 92 to 97 | +0.14% | 1.62% | 1.40% |
| 400m, boys, fastest tenth, already raced it this season | 248 | 51 | 1.21% | 1.07 to 1.40 | 96% | 93 to 98 | +0.17% | 1.31% | 1.21% |

## Race results plus workouts: can't be measured yet

These pages hold race results only, so nothing here says whether workouts make predictions closer. How much a workout moves a prediction is still a guess (racepred/models/sprint_reps.py). To find out, races need a workout of the kind that counts (flying 30s, or 120 to 300 meter reps) logged in the six weeks before.

Rough number of those races needed before the difference could be told from luck, from how much real in-season races vary:

| Event | If workouts cut the average miss by 5% | By 10% |
|---|---:|---:|
| 100m | 710 | 300 |
| 200m | 680 | 290 |
| 400m | 970 | 370 |

The coach app keeps score by itself: Track Record compares each prediction with race results alone, on the races where workouts changed it.
