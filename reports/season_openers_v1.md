# First race of the season: range and shift

2725 first races of a season, 10 high school teams, 2024-2026. De-identified; same source and caveats as hs_seasons_v1.md.

Miss, lean and width are shares of the time. Lean is result minus prediction: plus means athletes ran slower than predicted. The range is built to hold 80%.

## Each team scored by a fit on the other teams

| Event | Sex | Races | Avg miss, before | after | Lean, before | after | In range, before | after | Range width, before | after |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m | boys | 430 | 2.57% | 2.42% | +0.09% | -0.04% | 60% | 80% | 5.1% | 7.6% |
| 100m | girls | 267 | 2.75% | 2.37% | +1.42% | -0.04% | 55% | 79% | 5.0% | 7.6% |
| 200m | boys | 291 | 2.40% | 2.34% | +0.44% | -0.03% | 62% | 79% | 5.0% | 7.4% |
| 200m | girls | 213 | 2.97% | 2.72% | +1.33% | +0.04% | 60% | 79% | 6.4% | 8.3% |
| 400m | boys | 199 | 2.81% | 2.81% | +0.07% | +0.07% | 69% | 78% | 6.5% | 8.7% |
| 400m | girls | 123 | 3.04% | 3.04% | +1.12% | +1.12% | 54% | 79% | 5.6% | 10.2% |
| 800m | boys | 340 | 3.19% | 3.19% | -0.45% | -0.45% | 71% | 79% | 8.6% | 10.1% |
| 800m | girls | 213 | 3.14% | 3.14% | +0.69% | +0.69% | 70% | 78% | 8.4% | 10.8% |
| 1600m | boys | 430 | 3.21% | 3.21% | -0.14% | -0.14% | 66% | 80% | 7.9% | 10.2% |
| 1600m | girls | 219 | 3.40% | 3.40% | +0.40% | +0.40% | 64% | 79% | 8.2% | 11.4% |
| all | both | 2725 | 2.93% | 2.84% | +0.37% | +0.05% | 64% | 79% | 6.7% | 9.1% |

| Predicted time | Races | In range, before | after |
|---|---:|---:|---:|
| fastest third | 911 | 69% | 78% |
| middle third | 907 | 63% | 79% |
| slowest third | 907 | 59% | 80% |

## 2026 scored by a fit on earlier seasons

| Event | Sex | Races | Avg miss, before | after | Lean, before | after | In range, before | after | Range width, before | after |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100m | boys | 144 | 2.54% | 2.42% | +0.02% | +0.02% | 59% | 81% | 5.1% | 7.5% |
| 100m | girls | 90 | 3.28% | 2.76% | +1.88% | +0.52% | 47% | 67% | 5.0% | 6.7% |
| 200m | boys | 110 | 2.15% | 2.12% | +0.26% | -0.39% | 63% | 85% | 5.0% | 7.5% |
| 200m | girls | 85 | 3.02% | 2.65% | +1.37% | +0.08% | 58% | 79% | 6.4% | 8.2% |
| 400m | boys | 70 | 2.90% | 2.90% | +0.02% | +0.02% | 64% | 76% | 6.6% | 7.9% |
| 400m | girls | 50 | 2.35% | 2.35% | +0.34% | +0.34% | 60% | 90% | 5.6% | 11.2% |
| 800m | boys | 121 | 3.06% | 3.06% | +0.41% | +0.41% | 74% | 82% | 8.8% | 10.1% |
| 800m | girls | 86 | 3.04% | 3.04% | +1.37% | +1.37% | 72% | 83% | 8.5% | 11.0% |
| 1600m | boys | 135 | 3.16% | 3.16% | +0.83% | +0.83% | 70% | 77% | 8.0% | 9.6% |
| 1600m | girls | 84 | 3.30% | 3.30% | +0.50% | +0.50% | 63% | 75% | 8.0% | 10.9% |
| all | both | 975 | 2.88% | 2.78% | +0.67% | +0.36% | 64% | 79% | 6.7% | 8.9% |

The 800/1600 predictions here still use weights fitted with other teams' 2026 races, so for those events this checks the range only.

## Where the shift helps

Average miss with and without the shift. It is used only where it helps clearly in both tests.

| Event | Teams left out: no shift | with shift | 2026 left out: no shift | with shift | Used |
|---|---:|---:|---:|---:|---|
| 100m | 2.64% | 2.40% | 2.82% | 2.55% | yes |
| 200m | 2.64% | 2.50% | 2.53% | 2.35% | yes |
| 400m | 2.90% | 2.81% | 2.67% | 2.75% | no |
| 800m | 3.17% | 3.14% | 3.06% | 3.14% | no |
| 1600m | 3.27% | 3.26% | 3.22% | 3.29% | no |
