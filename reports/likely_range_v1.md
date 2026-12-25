# Likely range by speed and races run

Written by `python -m racepred.validation.likely_range`; how it works is explained at the top of that file. Ten high school teams, 2023-2026, de-identified. The range is built to hold 80%. Width is a share of the predicted time. Predictions themselves don't change.

## Which pieces are used

Lower loss is better. Used only when better in both tests.

| Event | Case | Number | Teams left out: loss before | after | 2026 left out: loss before | after | Used |
|---|---|---:|---:|---:|---:|---:|---|
| 100m | Already raced it this season | 7,212 | 0.898 | 0.842 | 0.907 | 0.860 | yes |
| 100m | Not raced in the past year | 333 | 1.610 | 1.287 | 1.430 | 1.349 | yes |
| 200m | Already raced it this season | 4,669 | 0.878 | 0.826 | 0.792 | 0.743 | yes |
| 200m | Not raced in the past year | 746 | 1.327 | 1.219 | 1.571 | 1.386 | yes |
| 400m | Already raced it this season | 2,263 | 0.856 | 0.781 | 0.882 | 0.802 | yes |
| 400m | Not raced in the past year | 398 | 1.819 | 1.729 | 1.921 | 1.714 | yes |
| 800m | Already raced it this season | 3,734 | 1.113 | 1.068 | 1.221 | 1.163 | yes |
| 800m | Not raced in the past year | 890 | 1.897 | 1.841 | 2.221 | 2.205 | yes |
| 1600m | Already raced it this season | 5,752 | 0.978 | 0.895 | 0.986 | 0.914 | yes |
| 1600m | Not raced in the past year | 739 | 1.650 | 1.611 | 1.767 | 1.795 | no |

## Everyone these ranges cover

| Races | Number | Teams left out: in range before | after | width before | after | 2026 left out: in range before | after | width before | after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 26,736 | 82% | 80% | 6.9% | 6.3% | 82% | 79% | 6.9% | 6.2% |
| Already raced it this season | 23,630 | 83% | 80% | 6.5% | 5.7% | 83% | 79% | 6.6% | 5.7% |
| Not raced in the past year | 3,106 | 77% | 79% | 10.1% | 10.4% | 74% | 77% | 10.0% | 10.3% |

## Speed

| Races | Number | Teams left out: in range before | after | width before | after | 2026 left out: in range before | after | width before | after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fastest tenth | 4,099 | 88% | 79% | 6.3% | 5.0% | 85% | 75% | 6.3% | 4.9% |
| Rest of the fastest third | 6,610 | 87% | 80% | 6.8% | 5.5% | 87% | 80% | 6.7% | 5.4% |
| Middle third | 8,106 | 84% | 80% | 7.2% | 6.2% | 85% | 81% | 7.2% | 6.1% |
| Slowest third | 7,921 | 74% | 80% | 7.0% | 7.7% | 75% | 79% | 7.3% | 7.8% |

## Races in the event in the past year

| Races | Number | Teams left out: in range before | after | width before | after | 2026 left out: in range before | after | width before | after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| None | 3,106 | 77% | 79% | 10.1% | 10.4% | 74% | 77% | 10.0% | 10.3% |
| 1 | 4,657 | 75% | 80% | 6.5% | 6.8% | 75% | 79% | 6.5% | 6.9% |
| 2 | 4,375 | 82% | 79% | 6.5% | 5.8% | 80% | 77% | 6.6% | 5.9% |
| 3 to 5 | 10,222 | 85% | 80% | 6.5% | 5.5% | 86% | 81% | 6.6% | 5.6% |
| 6 or more | 4,376 | 87% | 79% | 6.4% | 5.1% | 87% | 78% | 6.5% | 5.1% |

## Event, boys and girls, and speed

| Races | Number | Teams left out: in range before | after | width before | after | 2026 left out: in range before | after | width before | after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m, boys, fastest tenth | 691 | 86% | 77% | 5.6% | 4.9% | 79% | 70% | 5.6% | 4.7% |
| 100m, boys, rest of the fastest third | 1,037 | 84% | 79% | 5.3% | 5.0% | 85% | 82% | 5.3% | 5.0% |
| 100m, boys, middle third | 1,398 | 80% | 81% | 5.1% | 5.3% | 83% | 83% | 5.1% | 5.3% |
| 100m, boys, slowest third | 1,418 | 66% | 81% | 4.6% | 6.7% | 66% | 82% | 4.6% | 6.7% |
| 100m, girls, fastest tenth | 489 | 88% | 80% | 5.5% | 4.6% | 88% | 78% | 5.5% | 4.6% |
| 100m, girls, rest of the fastest third | 764 | 82% | 81% | 5.2% | 5.1% | 83% | 82% | 5.2% | 5.1% |
| 100m, girls, middle third | 875 | 73% | 78% | 4.8% | 5.5% | 76% | 78% | 4.8% | 5.4% |
| 100m, girls, slowest third | 873 | 62% | 82% | 4.4% | 6.6% | 63% | 83% | 4.4% | 6.4% |
| 200m, boys, fastest tenth | 455 | 89% | 79% | 5.7% | 4.4% | 84% | 75% | 5.7% | 4.3% |
| 200m, boys, rest of the fastest third | 816 | 85% | 81% | 5.6% | 4.8% | 84% | 81% | 5.5% | 4.6% |
| 200m, boys, middle third | 935 | 81% | 81% | 5.3% | 5.2% | 80% | 84% | 5.3% | 5.2% |
| 200m, boys, slowest third | 1,006 | 66% | 80% | 4.9% | 7.0% | 65% | 76% | 4.9% | 6.8% |
| 200m, girls, fastest tenth | 360 | 95% | 79% | 7.1% | 4.6% | 94% | 74% | 7.2% | 4.4% |
| 200m, girls, rest of the fastest third | 555 | 92% | 80% | 6.7% | 5.0% | 95% | 83% | 6.7% | 5.0% |
| 200m, girls, middle third | 644 | 84% | 80% | 6.3% | 5.7% | 86% | 83% | 6.3% | 5.8% |
| 200m, girls, slowest third | 644 | 71% | 80% | 5.7% | 7.2% | 71% | 80% | 5.8% | 7.1% |
| 400m, boys, fastest tenth | 258 | 96% | 79% | 7.6% | 3.9% | 98% | 84% | 7.6% | 4.1% |
| 400m, boys, rest of the fastest third | 411 | 93% | 81% | 7.5% | 4.6% | 93% | 81% | 7.6% | 4.8% |
| 400m, boys, middle third | 514 | 89% | 81% | 7.8% | 5.8% | 90% | 82% | 7.8% | 5.8% |
| 400m, boys, slowest third | 463 | 76% | 79% | 7.3% | 7.7% | 77% | 78% | 7.5% | 7.8% |
| 400m, girls, fastest tenth | 173 | 94% | 79% | 6.8% | 4.9% | 91% | 73% | 6.8% | 4.7% |
| 400m, girls, rest of the fastest third | 286 | 87% | 80% | 6.7% | 5.6% | 79% | 76% | 6.5% | 5.2% |
| 400m, girls, middle third | 318 | 78% | 77% | 6.9% | 7.0% | 77% | 74% | 6.7% | 6.4% |
| 400m, girls, slowest third | 238 | 65% | 78% | 7.1% | 9.9% | 62% | 71% | 7.1% | 9.0% |
| 800m, boys, fastest tenth | 489 | 88% | 82% | 6.7% | 5.7% | 81% | 70% | 6.5% | 4.9% |
| 800m, boys, rest of the fastest third | 645 | 85% | 78% | 8.2% | 6.9% | 82% | 70% | 8.1% | 6.5% |
| 800m, boys, middle third | 838 | 86% | 81% | 10.2% | 8.5% | 87% | 83% | 10.1% | 8.2% |
| 800m, boys, slowest third | 769 | 78% | 80% | 9.9% | 10.7% | 76% | 81% | 9.7% | 10.7% |
| 800m, girls, fastest tenth | 289 | 93% | 79% | 8.8% | 6.4% | 93% | 81% | 9.1% | 6.5% |
| 800m, girls, rest of the fastest third | 510 | 86% | 79% | 8.3% | 6.9% | 87% | 78% | 8.5% | 7.0% |
| 800m, girls, middle third | 547 | 86% | 80% | 10.0% | 7.9% | 89% | 79% | 9.9% | 7.8% |
| 800m, girls, slowest third | 537 | 80% | 80% | 9.3% | 9.1% | 80% | 79% | 9.1% | 8.8% |
| 1600m, boys, fastest tenth | 551 | 83% | 77% | 5.8% | 4.9% | 75% | 70% | 5.6% | 4.9% |
| 1600m, boys, rest of the fastest third | 999 | 92% | 80% | 7.8% | 5.6% | 91% | 77% | 7.7% | 5.5% |
| 1600m, boys, middle third | 1,306 | 91% | 82% | 8.7% | 6.4% | 91% | 78% | 8.5% | 6.0% |
| 1600m, boys, slowest third | 1,247 | 86% | 79% | 9.4% | 7.6% | 86% | 77% | 9.3% | 7.6% |
| 1600m, girls, fastest tenth | 344 | 78% | 78% | 5.5% | 5.5% | 81% | 80% | 5.3% | 5.4% |
| 1600m, girls, rest of the fastest third | 587 | 91% | 79% | 8.2% | 6.0% | 90% | 82% | 8.2% | 6.1% |
| 1600m, girls, middle third | 731 | 90% | 81% | 8.7% | 6.5% | 90% | 81% | 8.7% | 6.6% |
| 1600m, girls, slowest third | 726 | 88% | 78% | 10.1% | 7.4% | 91% | 82% | 10.0% | 7.7% |
