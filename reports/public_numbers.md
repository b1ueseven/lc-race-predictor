# Numbers on the public front page

Written by `python -m racepred.validation.public_numbers` with model version 2026-12-25b. How things are counted is explained at the top of that file.

## Data behind the models

| Source | Results used | Athletes | Teams | From | To |
|---|---:|---:|---:|---|---|
| High school | 39,562 | 2,679 | 10 | 2022-09-01 | 2026-06-18 |
| College club (NRCD) | 54,375 | 7,401 | | 2003-11-15 | 2026-07-25 |
| Both | 93,937 | 10,080 | | | |

25,493 of the college club races were fitted or scored; the rest were earlier races used to predict them.

## The live predictions against high school results

What the coach app would have said before each race, from earlier races only. The range is built to hold 80%.

| Races | Number | Average miss (s) | Average miss (share of time) | In the likely range |
|---|---:|---:|---:|---:|
| All | 29,462 | 2.74 | 2.1% | 80% |
| Already raced the event that season | 23,630 | 2.27 | 1.8% | 80% |
| First time in the event that season | 5,832 | 4.64 | 3.2% | 80% |
| 100m | 8,242 | 0.26 | 1.9% | 81% |
| 200m | 5,919 | 0.53 | 1.9% | 80% |
| 400m | 2,983 | 1.39 | 2.2% | 80% |
| 800m | 5,177 | 3.95 | 2.6% | 80% |
| 1600m | 7,141 | 7.13 | 2.1% | 80% |

## Against repeating the season best

Races where the athlete had already raced the event that season. Average miss in seconds.

| Event | Races | App | Repeating the season best |
|---|---:|---:|---:|
| 100m | 7,212 | 0.24 | 0.26 |
| 200m | 4,669 | 0.48 | 0.52 |
| 400m | 2,263 | 1.01 | 1.08 |
| 800m | 3,734 | 3.34 | 3.61 |
| 1600m | 5,752 | 6.08 | 6.83 |

These are the same ten teams the high school correction and the first-race ranges were fitted on. Scored on teams left out of the fit, the average misses in the last table are 0.24 s for the 100, 0.48 s for the 200, 1.01 s for the 400, 3.37 s for the 800 and 6.12 s for the 1600 (hs_seasons_v1.md), and 79% of first races land in range (season_openers_v1.md).
