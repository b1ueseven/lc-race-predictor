"""How wide the likely range is, by how fast the athlete is and how often they've raced the event.

The event models' ranges were measured over everyone together, as a fixed number of seconds or a few speed
tiers. Slower athletes vary more, even as a share of their time, so those ranges held about 62% of races for the
slowest third of girls in the 100 and 96% for the fastest boys in the 400, instead of 80% for both.

The low and high ends are separate, since a slower athlete's big improvements grow faster than their bad days:

    end = prediction x exp(q x (prediction / typical)^power x one)

`one` counts only for athletes with a single race in the event in the past year. The power is different for athletes
faster and slower than typical: the range grows quickly among slower athletes but barely shrinks among faster
ones, so one power for both left the fastest tenth's ranges too narrow (77%).

Two cases, fitted separately by event and sex:

* "in_season": the event has been raced this season.
* "new": it hasn't been raced in the past year, so the prediction comes from other events. No `one` here.

The first race of a season keeps its own range (season_opener). Only the range moves, never the prediction.

Fitted on 10 high school teams by racepred/validation/likely_range.py; see reports/likely_range_v1.md.
likely_range_weights.json holds aggregate numbers only, no athlete data. The nightly learning doesn't touch these:
nothing it saves is under "likely_range" (racepred.learning).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from racepred.models import live

SPEED_LIMITS = (0.8, 1.4)  # how far from typical the range keeps scaling

WEIGHTS_FILE = Path(__file__).with_name("likely_range_weights.json")


@lru_cache(maxsize=None)
def load_weights(path: Path = WEIGHTS_FILE) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def adjust(event: str, sex: str, prediction: float, case: str, n_races: int,
           weights: dict | None = None) -> tuple[float, float] | None:
    """(low, high) around a prediction, or None when the event has no fit for this case.

    n_races: races in the event in the past year.
    """
    if weights is None:
        weights = live.get("likely_range")  # validation only; an empty dict there means no fit at all
        weights = load_weights() if weights is None else weights
    w = weights.get(event, {}).get(case, {}).get(sex)
    if not w:
        return None
    lo, hi = SPEED_LIMITS
    ratio = min(max(prediction / w["typical"], lo), hi)
    low, high = (q * ratio ** (fast if ratio < 1 else slow) * (one if n_races == 1 else 1)
                 for q, fast, slow, one in (w["low"], w["high"]))
    return prediction * math.exp(low), prediction * math.exp(high)
