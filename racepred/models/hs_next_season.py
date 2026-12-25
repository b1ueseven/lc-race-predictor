"""Next spring's 800m and 1600m season best, from cross country and last spring.

Fitted on de-identified Athletic.net pages from 10 high school teams (track
2023-2026, cross country 2022-2026); see racepred/validation/hs_next_season.py
and reports/hs_next_season_v1.md. Each formula is a straight line per event and
sex, scored by leaving one whole team out.

Three cases, picked by what the athlete has:

* "xc"       no race in the event last spring: season best = a + b x fall XC 5K
* "prev_xc"  last spring's best in the event and a fall XC 5K:
             season best = a + b x last spring best + c x fall XC 5K
* "prev"     last spring's best only (no XC that fall):
             season best = a + b x last spring best

"Fall XC 5K" is the athlete's best 5K cross country of the fall before the
spring; a 6K or 8K is converted to 5K with time x (5000 / distance)^1.07.
Ranges are the 10th and 90th percentile of the held-out misses, so about 80%
of real season bests landed inside them.

Weights are aggregate numbers only (no athlete data) in hs_next_season_weights.json.
"""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
from pathlib import Path

from racepred.models import live

EVENTS = ("800m", "1600m")
XC_DISTANCE = {"5000m": 5000.0, "6000m": 6000.0, "8000m": 8000.0}
XC_EXPONENT = 1.07
WEIGHTS_FILE = Path(__file__).with_name("hs_next_season_weights.json")


@lru_cache(maxsize=None)
def load_weights(path: Path = WEIGHTS_FILE) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def xc_5k(event: str, mark: float) -> float:
    """A 5K/6K/8K cross country time as a 5K time."""
    return mark * (5000.0 / XC_DISTANCE[event]) ** XC_EXPONENT


def target_season(as_of: dt.date) -> int:
    """The spring a Next Season prediction is for.

    From August through February that is the coming spring. Once the spring
    season has started (March to July) it is the spring after.
    """
    return as_of.year if as_of.month <= 2 else as_of.year + 1


def inputs(event: str, track: list[tuple[dt.date, str, float]], xc: list[tuple[dt.date, str, float]],
           season: int, as_of: dt.date) -> tuple[float | None, float | None]:
    """(last spring's best in the event, best XC 5K of the fall before `season`).

    `track` is (date, event, FAT seconds) and `xc` is (date, "5000m"/"6000m"/"8000m", seconds),
    both limited to races on or before `as_of`.
    """
    prev = [m for d, e, m in track if e == event and d.year == season - 1 and d.month <= 7 and d <= as_of]
    fall = [xc_5k(e, m) for d, e, m in xc
            if e in XC_DISTANCE and d.year == season - 1 and d.month >= 8 and d <= as_of]
    return (min(prev) if prev else None), (min(fall) if fall else None)


def predict(event: str, sex: str, track: list[tuple[dt.date, str, float]],
            xc: list[tuple[dt.date, str, float]], as_of: dt.date, weights: dict | None = None) -> dict | None:
    """Next spring's season best in `event`, or None when the athlete has neither input."""
    w = (weights if weights is not None else live.get("hs_next_season") or load_weights()).get(event, {}).get(sex)
    if not w or event not in EVENTS:
        return None
    season = target_season(as_of)
    prev, xc5 = inputs(event, track, xc, season, as_of)
    if prev is not None and xc5 is not None and "prev_xc" in w:
        case, x = "prev_xc", [1.0, prev, xc5]
    elif prev is not None and "prev" in w:
        case, x = "prev", [1.0, prev]
    elif xc5 is not None and "xc" in w:
        case, x = "xc", [1.0, xc5]
    else:
        return None
    m = w[case]
    pred = sum(a * b for a, b in zip(m["w"], x))
    return {
        "prediction": pred,
        "range_low": pred + m["lo"],
        "range_high": pred + m["hi"],
        "range_coverage": 0.80,
        "case": case,
        "season": season,
        "prev": prev,
        "xc_5k": xc5,
    }
