"""High school correction for every event the app predicts, with last fall's cross country in the 800m and 1600m.

Fitted on de-identified Athletic.net season pages from 10 high school teams
(track 2023-2026, cross country 2022-2026); see racepred/validation/hs_seasons.py
and reports/hs_seasons_v1.md. Scored by leaving one whole team out, it beat the
general middle-distance model and both "repeat" baselines.

Two cases:

* In season (the athlete already has a race in the event this spring):
  season best + weights x [1, girls, model - SB, last - SB, last season - SB,
  has last season, races so far / 8, has XC, XC - SB, XC growth].
* Season opener, 800 and 1600 only (no race in the event yet this spring): start from last
  season's best in the event, or, with no track history, from last fall's cross
  country time converted to the event; weights x [1, girls, model - base,
  XC only, has XC, XC - base, XC growth].

"XC" is the best 5K/6K/8K of the most recent fall (within 330 days), converted
with time x (distance ratio)^1.07; "XC growth" is its change from the fall
before. Once there is a spring race in the event, XC gets almost no weight.

The 100, 200 and 400 use only the in-season case. Their first race of a season has its own shift and range
(season_opener).

Weights are fitted on the share of the base time and stored in
hs_middle_weights.json (aggregate numbers only, no athlete data). Once the app's
own teams have been learned from, their weights take over (racepred.models.live).
"""

from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from racepred.models import live

EVENTS = ("800m", "1600m")
SPRINTS = ("100m", "200m", "400m")
XC_DISTANCE = {"5000m": 5000.0, "6000m": 6000.0, "8000m": 8000.0}
TARGET_DISTANCE = {"800m": 800.0, "1600m": 1600.0}
XC_EXPONENT = 1.07
XC_MAX_DAYS = 330
MAX_SHIFT = 0.10  # never move the general model by more than 10% of the base time

WEIGHTS_FILE = Path(__file__).with_name("hs_middle_weights.json")


@lru_cache(maxsize=None)
def load_weights(path: Path = WEIGHTS_FILE) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def xc_equivalent(event: str, mark: float, target: str) -> float:
    return mark * (TARGET_DISTANCE[target] / XC_DISTANCE[event]) ** XC_EXPONENT


def xc_inputs(xc: list[tuple[dt.date, str, float]], target: str, day: dt.date) -> tuple[float | None, float | None]:
    """(best XC of the most recent fall, change from the fall before), as target-distance times.

    `xc` is (date, event such as "5000m", seconds) for cross country races before `day`.
    """
    if target not in TARGET_DISTANCE:
        return None, None
    by_fall = defaultdict(list)
    for date, event, mark in xc:
        if event in XC_DISTANCE and date < day and (day - date).days <= XC_MAX_DAYS + 365:
            by_fall[date.year].append(xc_equivalent(event, mark, target))
    recent = [y for y in by_fall if (day - dt.date(y, 11, 30)).days <= XC_MAX_DAYS]
    if not recent:
        return None, None
    y = max(recent)
    best = min(by_fall[y])
    return best, (best - min(by_fall[y - 1])) if by_fall.get(y - 1) else None


def xc_features(xc: float | None, growth: float | None, base: float) -> list[float]:
    has = xc is not None
    return [1.0 if has else 0.0, (xc - base) if has else 0.0,
            growth if has and growth is not None else 0.0]


def inseason_features(sex: str, sb: float, app: float | None, last: float, prev_best: float | None,
                      n_prior: int, xc: float | None, growth: float | None) -> list[float]:
    has_prev = prev_best is not None
    return [
        1.0,
        1.0 if sex == "F" else 0.0,
        (app - sb) if app is not None else 0.0,
        last - sb,
        (prev_best - sb) if has_prev else 0.0,
        1.0 if has_prev else 0.0,
        min(n_prior, 8) / 8,
        *xc_features(xc, growth, sb),
    ]


def opener_base(prev_best: float | None, xc: float | None) -> float | None:
    return prev_best if prev_best is not None else xc


def opener_features(sex: str, app: float | None, prev_best: float | None, xc: float | None,
                    growth: float | None) -> list[float]:
    base = opener_base(prev_best, xc)
    return [
        1.0,
        1.0 if sex == "F" else 0.0,
        (app - base) if app is not None else 0.0,
        0.0 if prev_best is not None else 1.0,
        *xc_features(xc, growth, base),
    ]


def season_of(day: dt.date) -> int:
    """The spring track season a date belongs to (August onward looks ahead to next spring)."""
    return day.year if day.month <= 7 else day.year + 1


def adjust(event: str, sex: str, app: float, track: list[tuple[dt.date, str, float]],
           xc: list[tuple[dt.date, str, float]], day: dt.date, weights: dict | None = None):
    """HS prediction for `event` on `day`, or None when no fitted case applies.

    `track` is (date, event, FAT seconds) for track races before `day`; `xc` as in xc_inputs.
    Returns (prediction, case, xc_used).
    """
    w = (weights if weights is not None else live.get("hs_middle") or load_weights()).get(event)
    if not w:
        return None
    season = season_of(day)
    same = sorted((d, m) for d, e, m in track if e == event and d < day and season_of(d) == season)
    prev = [m for d, e, m in track if e == event and season_of(d) == season - 1]
    prev_best = min(prev) if prev else None
    x, growth = xc_inputs(xc, event, day)
    if same and "in_season" in w:
        sb = min(m for _, m in same)
        f = inseason_features(sex, sb, app, same[-1][1], prev_best, len(same), x, growth)
        base, coef, case = sb, w["in_season"], "in season"
    elif opener_base(prev_best, x) is not None and "opener" in w:
        base = opener_base(prev_best, x)
        f = opener_features(sex, app, prev_best, x, growth)
        coef, case = w["opener"], "season opener"
    else:
        return None
    pred = base + sum(a * b for a, b in zip(f, coef))
    if abs(pred - app) > MAX_SHIFT * base:
        return None
    return pred, case, x is not None
