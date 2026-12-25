# Too close to call

Written by `python -m racepred.validation.close_calls` with model version 2026-12-25: teammates who
raced the same event within 7 days of each other. Closeness is the gap between their predicted
times divided by the two likely ranges' widths combined (square root of the sum of squares).

| Closeness | Pairs | Faster predicted athlete ran faster |
|---|---:|---:|
| 0 to 0.05 | 8,508 | 54% |
| 0.05 to 0.1 | 8,636 | 60% |
| 0.1 to 0.15 | 8,797 | 66% |
| 0.15 to 0.2 | 8,411 | 71% |
| 0.2 to 0.25 | 8,819 | 76% |
| 0.25 to 0.3 | 8,295 | 81% |
| 0.3 to 0.4 | 16,777 | 86% |
| 0.4 to 0.5 | 16,059 | 90% |
| 0.5 to 0.75 | 37,251 | 95% |
| 0.75 to 1 | 33,045 | 98% |
| 1 to more | 119,404 | 100% |

The meet page says "too close to call" below 0.2:

| Event | Close pairs | Held | Other pairs | Held |
|---|---:|---:|---:|---:|
| 100m | 11,249 | 61% | 92,196 | 95% |
| 200m | 6,166 | 62% | 47,464 | 95% |
| 400m | 2,355 | 63% | 11,260 | 94% |
| 800m | 5,002 | 62% | 29,794 | 95% |
| 1600m | 9,580 | 66% | 58,936 | 97% |
| **All** | 34,352 | 63% | 239,650 | 96% |
