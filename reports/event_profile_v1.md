# Event profile v1

> Retested on 10 high school teams in [event_profile_hs_v2.md](event_profile_hs_v2.md): the +0.29 high school
> link below did not hold up (under +0.1 on far more athletes).

Does a gap (an event slower than the athlete's other events predict) mean that event improves more next season? Positive correlation = yes.

## NRCD college club

Naive test (luck in a one-off PR inflates this):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 400 | +0.43 | +0.42 s |
| 200 | 478 | +0.45 | +0.44 s |
| 400 | 273 | +0.24 | +0.29 s |
| 800 | 155 | +0.20 | +0.26 s |

Fair test (gap and improvement measured on separate races):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 188 | -0.10 | -0.13 s |
| 200 | 182 | +0.01 | +0.01 s |
| 400 | 85 | -0.04 | -0.04 s |
| 800 | 72 | +0.14 | +0.15 s |

## High school teams

Naive test (luck in a one-off PR inflates this):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 28 | +0.24 | +0.15 s |
| 200 | 34 | +0.60 | +0.55 s |
| 400 | 15 | +0.87 | +0.95 s |

Fair test (gap and improvement measured on separate races):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 26 | +0.19 | +0.13 s |
| 200 | 27 | +0.31 | +0.37 s |
| 400 | 12 | +0.45 | +0.44 s |

## Update: middle distance added (1600 and 3200 families)

The profile now also compares the 1600 (1500/1600/mile converted) and 3200
(3000/3200/2 mile/5000 converted). Pairs of events whose marks correlate
below 0.3 are no longer fitted (this dropped only the men's 60 vs 800 pair,
which had a negative slope). The 60-800 fits are otherwise unchanged. NRCD
college club, rerun with the new events (high school numbers above were not
rerun: the team files are not kept):


Naive test (luck in a one-off PR inflates this):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 400 | +0.43 | +0.42 s |
| 200 | 478 | +0.45 | +0.44 s |
| 400 | 279 | +0.26 | +0.30 s |
| 800 | 584 | +0.23 | +0.29 s |
| 1600 | 1467 | +0.28 | +0.33 s |
| 3200 | 869 | +0.37 | +0.40 s |

Fair test (gap and improvement measured on separate races):

| Event | Athlete-seasons | Correlation | Next-season gain per 1 s of gap |
|---|---:|---:|---:|
| 100 | 188 | -0.10 | -0.13 s |
| 200 | 182 | +0.01 | +0.01 s |
| 400 | 87 | -0.02 | -0.03 s |
| 800 | 230 | +0.04 | +0.04 s |
| 1600 | 792 | +0.02 | +0.02 s |
| 3200 | 419 | +0.07 | +0.08 s |

Same picture as the sprints: on college club athletes a middle-distance gap
does not predict next-season improvement. There is no high school
middle-distance data yet to run the test that showed a link for sprinters.

## Reading

* The naive test looks strong everywhere, but on college club athletes it is all luck: with separate races for gap and improvement the link disappears.
* On high school athletes the link survives the fair test (all events pooled, in typical spreads: correlation +0.29 on 65 athlete-seasons, 29 athletes; about a 2% chance of that by luck). College club, same test: -0.02 on 527. Developing athletes seem to close gaps; mature ones don't. The sample is small, so treat it as promising, not proven.
* Either way the profile says where an athlete's marks are out of line now. It does not say why, or what training would close the gap.
