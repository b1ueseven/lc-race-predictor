# Which rule for Improving, Flat and Declining?

Made by `python -m racepred.validation.trend_rules`. High school track seasons from 10 teams, 2023-2026: 36,599 races, 6,178 seasons with 3+ races in an event. See the module for the method.

Each cell is the share of checks with that label, then how often a faster season best came later.

| Rule | Improving | Flat | Declining | Label changed next race | Straight to the opposite |
|---|---|---|---|---|---|
| Season best vs. pre-season best (the old rule) | 79%, then faster 60% | 11%, then faster 67% | 10%, then faster 73% | 7% | 1% |
| Best of last 3 vs. best before those | 82%, then faster 62% | 10%, then faster 71% | 9%, then faster 55% | 16% | 6% |
| The same, but Flat when the latest race is the fastest of the 3 (chosen) | 82%, then faster 62% | 13%, then faster 66% | 5%, then faster 54% | 18% | 3% |
| Best of last 2 vs. best before those | 70%, then faster 62% | 14%, then faster 70% | 16%, then faster 56% | 34% | 15% |
| Average of last 2 vs. average before those | 70%, then faster 61% | 13%, then faster 67% | 17%, then faster 64% | 30% | 11% |
| Last race vs. average before it | 70%, then faster 62% | 12%, then faster 69% | 18%, then faster 61% | 41% | 21% |

## Athletes behind their pre-season best

The old rule called all 1,208 of these Declining. By their last few races:

| Trend now | Checks | Faster season best later | Season's final gap to the pre-season best |
|---|---|---|---|
| Improving | 913 (76%) | 71% | +0.7% |
| Flat | 217 (18%) | 79% | +0.5% |
| Declining | 78 (6%) | 77% | +0.8% |

## Reading this

* Under the old rule, athletes called Declining went on to run a faster season best more often than anyone else. The word was wrong most of the time, because high schoolers usually get faster through a season.
* The chosen rule goes straight from Improving to Declining or back least often of the rules that look at recent races, one bad race can't make anyone Declining, and neither can an athlete be Declining while they're getting faster again.
* A trend describes the last few races. It is only a weak sign of what comes next: athletes called Declining still beat their season best later about half the time, and among athletes behind their pre-season best the trend doesn't tell who will catch up. The app shouldn't present it as a forecast.
