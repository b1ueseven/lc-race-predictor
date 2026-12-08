# 400m baseline backtest

Data: National Running Club Database v2.1.0 (commercial use: unconfirmed)
Look-back window for inputs: 365 days before each race. Bias is predicted minus actual, so negative means the model predicts too fast.

## Overall

| Group | Model | Races | Athletes | Avg error (s) | Median (s) | Bias (s) | Within 0.3 s | Inside old ±0.35 range | Inside new measured range |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Has prior 400 | baseline | 1802 | 711 | 1.48 | 1.03 | -0.14 | 17% | 20% | 74% |
| Has prior 400 | last 400 | 1802 | 711 | 1.61 | 1.14 | +0.13 | 14% |  |  |
| Has prior 400 | 400 PR | 1802 | 711 | 1.56 | 1.10 | -0.34 | 15% |  |  |
| No prior 400 (100/200 only) | baseline | 276 | 264 | 2.77 | 1.63 | -1.83 | 14% | 15% | 80% |

## By sex (has prior 400)

| Group | Model | Races | Athletes | Avg error (s) | Median (s) | Bias (s) | Within 0.3 s | Inside old ±0.35 range | Inside new measured range |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M | baseline | 1230 | 498 | 1.36 | 0.98 | -0.08 | 18% | 21% | 77% |
| M | last 400 | 1230 | 498 | 1.47 | 1.07 | +0.12 | 14% |  |  |
| M | 400 PR | 1230 | 498 | 1.43 | 1.02 | -0.29 | 15% |  |  |
| F | baseline | 572 | 213 | 1.74 | 1.31 | -0.26 | 16% | 18% | 67% |
| F | last 400 | 572 | 213 | 1.90 | 1.41 | +0.17 | 13% |  |  |
| F | 400 PR | 572 | 213 | 1.85 | 1.35 | -0.45 | 14% |  |  |

## By level (prior 400 PR)

| Group | Model | Races | Athletes | Avg error (s) | Median (s) | Bias (s) | Within 0.3 s | Inside old ±0.35 range | Inside new measured range |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M under 50 | baseline | 49 | 20 | 0.87 | 0.60 | -0.41 | 24% | 27% | 92% |
| M under 50 | last 400 | 49 | 20 | 0.90 | 0.74 | -0.46 | 22% |  |  |
| M under 50 | 400 PR | 49 | 20 | 1.03 | 0.83 | -0.77 | 16% |  |  |
| M 50-55 | baseline | 643 | 259 | 1.10 | 0.80 | -0.21 | 20% | 23% | 86% |
| M 50-55 | last 400 | 643 | 259 | 1.22 | 0.88 | -0.03 | 17% |  |  |
| M 50-55 | 400 PR | 643 | 259 | 1.18 | 0.88 | -0.51 | 17% |  |  |
| M 55-60 | baseline | 399 | 205 | 1.35 | 1.09 | +0.18 | 17% | 21% | 72% |
| M 55-60 | last 400 | 399 | 205 | 1.45 | 1.16 | +0.40 | 13% |  |  |
| M 55-60 | 400 PR | 399 | 205 | 1.38 | 1.10 | +0.02 | 15% |  |  |
| M 60+ | baseline | 139 | 89 | 2.80 | 1.96 | -0.15 | 7% | 9% | 46% |
| M 60+ | last 400 | 139 | 89 | 2.92 | 1.97 | +0.19 | 3% |  |  |
| M 60+ | 400 PR | 139 | 89 | 2.89 | 1.92 | -0.01 | 4% |  |  |
| F under 58 | baseline | 20 | 4 | 1.88 | 1.48 | -1.30 | 10% | 15% | 65% |
| F under 58 | last 400 | 20 | 4 | 1.91 | 1.25 | -0.31 | 10% |  |  |
| F under 58 | 400 PR | 20 | 4 | 2.51 | 2.23 | -2.34 | 5% |  |  |
| F 58-64 | baseline | 195 | 59 | 1.33 | 0.86 | -0.54 | 20% | 24% | 78% |
| F 58-64 | last 400 | 195 | 59 | 1.50 | 0.92 | -0.08 | 19% |  |  |
| F 58-64 | 400 PR | 195 | 59 | 1.49 | 0.92 | -0.92 | 17% |  |  |
| F 64-70 | baseline | 266 | 127 | 1.67 | 1.35 | -0.13 | 16% | 18% | 65% |
| F 64-70 | last 400 | 266 | 127 | 1.82 | 1.43 | +0.23 | 13% |  |  |
| F 64-70 | 400 PR | 266 | 127 | 1.72 | 1.34 | -0.24 | 16% |  |  |
| F 70+ | baseline | 91 | 63 | 2.83 | 2.04 | +0.21 | 7% | 7% | 45% |
| F 70+ | last 400 | 91 | 63 | 3.00 | 2.39 | +0.62 | 3% |  |  |
| F 70+ | 400 PR | 91 | 63 | 2.84 | 2.20 | +0.39 | 4% |  |  |

## Indoor vs outdoor (has prior 400)

| Group | Model | Races | Athletes | Avg error (s) | Median (s) | Bias (s) | Within 0.3 s | Inside old ±0.35 range | Inside new measured range |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| outdoor | baseline | 1172 | 602 | 1.45 | 1.02 | +0.06 | 17% | 20% | 75% |
| outdoor | last 400 | 1172 | 602 | 1.58 | 1.11 | +0.32 | 13% |  |  |
| outdoor | 400 PR | 1172 | 602 | 1.50 | 1.05 | -0.13 | 15% |  |  |
| indoor | baseline | 630 | 345 | 1.54 | 1.10 | -0.50 | 18% | 20% | 72% |
| indoor | last 400 | 630 | 345 | 1.66 | 1.20 | -0.21 | 15% |  |  |
| indoor | 400 PR | 630 | 345 | 1.69 | 1.21 | -0.73 | 14% |  |  |

## Speed conversions on their own

Each athlete's latest 400 compared with what their 100 or 200 PR converts to. Positive bias means the conversion predicts slower than they ran.

| Sex | Conversion | Athletes | Bias (s) | Avg error (s) |
|---|---|---:|---:|---:|
| M | 200 PR x2 + 5.8 | 379 | -0.58 | 1.97 |
| M | 100 PR x4 + 7.2 | 143 | -1.31 | 3.16 |
| F | 200 PR x2 + 5.8 | 177 | -2.49 | 3.07 |
| F | 100 PR x4 + 7.2 | 53 | -4.93 | 5.41 |
