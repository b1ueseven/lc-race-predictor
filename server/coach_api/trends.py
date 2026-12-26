"""Two separate questions about a season in one event, behind every trend label in the app.

**Trend: which way are they heading lately?** The best of the last RECENT_RACES
races against the best race before those, in the same season:

* **Improving**: at least TREND_PCT faster.
* **Declining**: at least TREND_PCT slower, and the latest race isn't the
  fastest of the recent ones (that athlete is coming back, not slipping).
* **Flat**: everyone else. Those slower but coming back are also marked
  coming_back, so "2% Slower" under Flat explains itself.
* No label with fewer than TREND_RACES races: too early to call. With exactly
  two races, the second is compared with the first; with three, the last two
  are compared with the first.

Using the best of a few races means one bad day never makes anyone with three
or more races Declining. With two races it can: trends start there because many
athletes race an event only two or three times before the end of a season (the
coach's call), and most Declining labels at two races are gone after the third.
So a trend from two races is marked early, shown as "Early" beside it.
It goes by race order only, so estimated dates don't upset it.

**Standing: where are they against their earlier best?** The season best against
the best before the season (or, with no earlier mark, the season's first race).
An athlete can be behind last year's best and improving, or ahead of it and
declining, so standing never decides the label. The rule was picked by checking
several on real high school seasons (racepred/validation/trend_rules.py,
reports/trend_rules_v1.md).

The home page applies both to each athlete's main event this season, and the
Progress chart to every event and season. Times are on a fully automatic basis.
"""

from __future__ import annotations

from datetime import date

from .prs import event_key, fat

TREND_PCT = 0.5     # recent best at least this % faster (or slower) than earlier in the season
TREND_RACES = 2     # races in the event this season before there is a trend
EARLY_RACES = 2     # a trend from this few races is marked early
RECENT_RACES = 3    # how many races count as "lately"


def pct_change(new: float, base: float) -> float:
    return round((new - base) / base * 100, 2)


def direction(times: list[float]) -> tuple[str | None, float | None]:
    """(label, % change) for one season's times in one event, oldest first."""
    if len(times) < TREND_RACES:
        return None, None
    recent = min(RECENT_RACES, len(times) - 1)
    # Rounded as shown, so the label always matches the number beside it.
    pct = round(pct_change(min(times[-recent:]), min(times[:-recent])), 1)
    if pct <= -TREND_PCT:
        return "improving", pct
    # One recent race is always the fastest of itself, so it takes two to be coming back.
    coming_back = recent > 1 and times[-1] == min(times[-recent:])
    return ("declining" if pct >= TREND_PCT and not coming_back else "flat"), pct


def season_trend(races: list, history: list, season_start: date) -> dict:
    """Trend and standing for one event in one season. Whatever can't be said yet is None.

    races: the athlete's marks in that event this season. history: all their race marks.
    """
    races = sorted(races, key=lambda m: (m.date, m.id))
    times = [fat(m) for m in races]
    key = event_key(races[0])
    before = [fat(m) for m in history if event_key(m) == key and m.date < season_start]
    if before:
        base, base_label = min(before), "Pre-Season Best"
    elif len(races) >= 2:
        base, base_label = times[0], "First Race"
    else:
        base, base_label = None, None
    trend, trend_pct = direction(times)
    return {"trend": trend, "trend_pct": trend_pct,
            "early": trend is not None and len(times) <= EARLY_RACES,
            "coming_back": trend == "flat" and trend_pct >= TREND_PCT,
            "pct": None if base is None else round(pct_change(min(times), base), 1),
            "baseline": base, "baseline_label": base_label}
