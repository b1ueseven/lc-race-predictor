# Next Season 800m/1600m from cross country (high school)

2838 spring season bests from 10 high school teams (Athletic.net pages, de-identified). Each spring's best is predicted from what was known in February: last spring's best in the event and the best cross country 5K of the fall in between. Every number below is for teams the formula never saw (leave one team out).

Average miss in seconds (lower is better). "Repeat" = repeat last spring's best. "Conversion" = XC 5K x (distance / 5000)^1.07, the usual race-equivalence rule.

| Event | Group | Has | Races | Average miss | Median miss | Repeat | Conversion | 80% range | In range |
|---|---|---|---:|---:|---:|---:|---:|---|---:|
| 800m | Boys | Fall XC only | 484 | 6.37 | 5.04 |  | 19.00 | -10.1 to +10.4 | 80% |
| 800m | Boys | Last spring + fall XC | 346 | 4.52 | 3.25 | 6.00 | 17.00 | -6.7 to +7.4 | 80% |
| 800m | Boys | Last spring only | 366 | 4.66 | 3.32 | 5.86 |  | -6.6 to +8.6 | 80% |
| 800m | Girls | Fall XC only | 286 | 7.75 | 6.37 |  | 23.62 | -12.2 to +12.1 | 80% |
| 800m | Girls | Last spring + fall XC | 191 | 4.81 | 3.66 | 5.33 | 21.91 | -8.0 to +7.3 | 80% |
| 800m | Girls | Last spring only | 226 | 5.22 | 3.76 | 5.36 |  | -8.2 to +9.0 | 80% |
| 1600m | Boys | Fall XC only | 492 | 10.33 | 8.56 |  | 28.85 | -16.2 to +17.1 | 80% |
| 1600m | Boys | Last spring + fall XC | 438 | 7.83 | 5.89 | 11.44 | 20.75 | -11.2 to +13.3 | 80% |
| 1600m | Boys | Last spring only | 462 | 8.82 | 5.89 | 11.39 |  | -13.1 to +14.8 | 80% |
| 1600m | Girls | Fall XC only | 280 | 14.17 | 10.48 |  | 32.08 | -21.5 to +24.3 | 80% |
| 1600m | Girls | Last spring + fall XC | 221 | 11.77 | 9.20 | 13.55 | 25.12 | -18.0 to +18.6 | 80% |
| 1600m | Girls | Last spring only | 242 | 12.48 | 8.34 | 13.45 |  | -18.3 to +21.7 | 79% |

## Formulas (fitted on all teams, times in seconds)

- 800m Boys, Fall XC only: season best = 0.0959 x XC 5K + 32.1
- 800m Boys, Last spring + fall XC: season best = 0.648 x last spring + 0.0351 x XC 5K + 6.7
- 800m Boys, Last spring only: season best = 0.896 x last spring + 10.3
- 800m Girls, Fall XC only: season best = 0.0889 x XC 5K + 46.5
- 800m Girls, Last spring + fall XC: season best = 0.766 x last spring + 0.0224 x XC 5K + 6.8
- 800m Girls, Last spring only: season best = 0.983 x last spring + 1.5
- 1600m Boys, Fall XC only: season best = 0.2156 x XC 5K + 63.5
- 1600m Boys, Last spring + fall XC: season best = 0.418 x last spring + 0.1363 x XC 5K + 22.5
- 1600m Boys, Last spring only: season best = 0.887 x last spring + 25.9
- 1600m Girls, Fall XC only: season best = 0.2156 x XC 5K + 76.8
- 1600m Girls, Last spring + fall XC: season best = 0.448 x last spring + 0.1200 x XC 5K + 38.0
- 1600m Girls, Last spring only: season best = 0.918 x last spring + 23.2

## Reading it

- The usual conversion is far too fast for high schoolers: XC courses are slower than a track 5K, and most XC runners don't carry their aerobic fitness into an 800 or 1600 at the same rate. The fitted lines fix both.
- XC alone gets within about 3-4% of next spring's best. Adding last spring's best helps most.
- Grade, XC improvement from the fall before and the last XC race of the fall were tried and added nothing measurable.
