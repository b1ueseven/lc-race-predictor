"""Improving, Flat or Declining: the one rule behind every trend label and line color in the app.

* **Change**: the season best against the best before the season (or, with no
  earlier mark, against the first race of the season), as the percentage shown
  on the page. This one number decides the label, so an athlete with a bigger
  drop is never "Flat" next to a smaller one that is "Improving".
* **Improving**: at least TREND_PCT faster.
* **Declining**: TREND_RACES or more races this season, and at least TREND_PCT slower.
* **Flat**: TREND_RACES or more races this season, and in between.
* Otherwise there is no label yet: too few races to call.

The home page applies it to each athlete's main event this season, and the
Progress chart to every event and season. Times are on a fully automatic basis.
"""

from __future__ import annotations

from datetime import date

from .prs import event_key, fat

TREND_PCT = 0.5     # season best at least this % faster (or slower) than the baseline
TREND_RACES = 3     # races in the event before an athlete can count as flat or declining


def pct_change(new: float, base: float) -> float:
    return round((new - base) / base * 100, 2)


def season_trend(races: list, history: list, season_start: date) -> dict | None:
    """The trend for one event in one season, or None with nothing to compare against.

    races: the athlete's marks in that event this season. history: all their race marks.
    """
    races = sorted(races, key=lambda m: (m.date, m.id))
    key = event_key(races[0])
    best = min(fat(m) for m in races)
    before = [fat(m) for m in history if event_key(m) == key and m.date < season_start]
    if before:
        base, base_label = min(before), "Pre-Season Best"
    elif len(races) >= 2:
        base, base_label = fat(races[0]), "First Race"
    else:
        return None
    pct = round(pct_change(best, base), 1)  # as shown, so the label always matches the number
    if pct <= -TREND_PCT:
        trend = "improving"
    elif len(races) < TREND_RACES:
        trend = None
    else:
        trend = "declining" if pct >= TREND_PCT else "flat"
    return {"trend": trend, "pct": pct, "baseline": base, "baseline_label": base_label}
