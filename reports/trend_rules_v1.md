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

## Starting at two races

The app's rule for athletes with exactly this many races so far, among those who raced the event again. With two races it's the second against the first.

| Races so far | Trend | Athletes | Same trend after the next race | Straight to the opposite | Faster season best later |
|---|---|---|---|---|---|
| 2 | Improving | 3,711 (60%) | 100% | 0% | 79% |
| 2 | Flat | 848 (14%) | 45% | 0% | 83% |
| 2 | Declining | 1,619 (26%) | 19% | 47% | 77% |
| 3 | Improving | 3,755 (81%) | 100% | 0% | 71% |
| 3 | Flat | 686 (15%) | 43% | 0% | 77% |
| 3 | Declining | 215 (5%) | 34% | 33% | 63% |
| 4 | Improving | 2,935 (89%) | 86% | 4% | 62% |
| 4 | Flat | 257 (8%) | 42% | 0% | 67% |
| 4 | Declining | 89 (3%) | 27% | 28% | 57% |

## Reading this

* Under the old rule, athletes called Declining went on to run a faster season best more often than anyone else. The word was wrong most of the time, because high schoolers usually get faster through a season.
* The chosen rule goes straight from Improving to Declining or back least often of the rules that look at recent races, one bad race can't make anyone with three or more races Declining, and neither can an athlete be Declining while they're getting faster again.
* Trends start at two races because many athletes race an event only two or three times before the end of a season (the coach's decision). An early Declining is weak: most are gone after the third race. An early Improving can't be undone by the third race, because of how the rule compares races, so its 100% says nothing about reliability.
* A trend describes the last few races. It is only a weak sign of what comes next: athletes called Declining still beat their season best later about half the time, and among athletes behind their pre-season best the trend doesn't tell who will catch up. The app shouldn't present it as a forecast.
