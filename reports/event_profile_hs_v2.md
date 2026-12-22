# Event profile: high school retest (v2)

Does the event the profile flags as the biggest gap improve more next season? 2985 athletes, 36477 track races, 10 teams, 2023-2026. Gains are percent of the athlete's time; brackets are 95% ranges.

## First test repeated

Same method as reports/event_profile_v1.md, which found +0.29 on 65 athlete-season-events from 29 athletes (100/200/400).

| Events | Athlete-season-events | Athletes | Correlation |
|---|---:|---:|---:|
| 100, 200, 400 | 1253 | 536 | +0.07 (+0.01 to +0.13) |
| All | 2675 | 979 | +0.08 (+0.04 to +0.11) |

## Main test: one race per event held out

834 athlete-seasons from 593 athletes had two or more usable events in back-to-back seasons; 250 athlete-seasons (219 athletes) had a flagged event.

| | Raw | vs peers | vs equally fast peers |
|---|---:|---:|---:|
| Correlation, gap and gain | +0.04 (+0.02 to +0.06) | +0.04 (+0.02 to +0.06) | +0.01 (-0.01 to +0.04) |
| Flagged event minus own other events | +0.58 pts (+0.20 to +0.97) | +0.55 pts (+0.18 to +0.94) | +0.22 pts (-0.14 to +0.61) |
| ... gap of 1.5+ spreads | +0.51 pts (-0.08 to +1.09) | +0.49 pts (-0.08 to +1.05) | +0.02 pts (-0.55 to +0.60) |
| Same athletes, simple rule instead: lowest-ranked event | +0.41 pts (+0.06 to +0.78) | +0.38 pts (+0.02 to +0.74) | +0.05 pts (-0.29 to +0.40) |

The flagged event was the athlete's most improved 54% of the time (49 to 59%); picking an event at random would score 45%. Flagged events gained 2.8% on average.

By which race was held out (flagged event minus own other events, vs peers):

| Held-out race | Extra gain |
|---|---:|
| First | +0.61 pts (-0.07 to +1.30) |
| A quarter in | +0.39 pts (-0.18 to +0.96) |
| Middle | +0.22 pts (-0.40 to +0.82) |
| Three quarters in | +0.58 pts (+0.03 to +1.18) |
| Last | +0.92 pts (+0.38 to +1.52) |

Check of the test itself on made-up athletes (10 runs each): with no real effect it reports -0.03 pts (run-to-run 0.22); with a real effect of 0.5% per spread, +0.65 pts (run-to-run 0.20).

Leaving out one team at a time, the extra gain stays between +0.40 and +0.75 pts.

## By flagged event (20+ athlete-seasons)

| Flagged event | Athlete-seasons | Extra gain over own other events, vs peers |
|---|---:|---:|
| 100 | 40 | +1.18 pts (+0.29 to +2.15) |
| 200 | 41 | +0.35 pts (-0.44 to +1.00) |
| 800 | 42 | +1.23 pts (-0.05 to +2.63) |
| 1600 | 71 | -0.04 pts (-0.72 to +0.57) |
| 3200 | 41 | +0.69 pts (-0.13 to +1.54) |

## How steady is the flag?

When one half of a season's races flags an event, the other half flags the same one 43% of the time (40 to 46%).

## Reading (2026-12-22 run)

* The link is real but small. The first test's +0.29 does not hold up; on far more athletes it is under +0.1.
* A flagged event improves about half a percentage point more than the athlete's other events: roughly 0.07 s on a 12.5 s 100, or 1.5 s on a 5:00 1600. That is far too small to forecast one athlete.
* Most of it is not special to the profile. Slower marks improve more, gap or no gap: against equally fast peers the extra gain is within the range of zero, and simply picking the event where the athlete ranks lowest does about as well.
* A bigger gap did not mean a bigger gain, and there are too few flagged 400s to judge that event alone.
* This follows what athletes did next, not what they trained. It cannot say whether working on the flagged event would help. It only covers athletes who raced two events 3+ times and came back for them.
