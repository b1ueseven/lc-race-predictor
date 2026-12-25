"""First race of the season in an event: a wider likely range, and a small shift for the 100 and 200.

The event models' ranges were measured mostly on races later in a season, when
the athlete's form is known. After months away the miss is about 1.6 times as
big, so those ranges held only about 63% of first races instead of 80%.

* Range: the 10th to 90th percentile of past misses on first races of a
  season, as a share of the prediction, by event and sex. Slower athletes vary
  more, so the share grows with (prediction / typical prediction) squared;
  without that it held 84% for the fastest third and 73% for the slowest.
* Shift (100 and 200 only): the prediction leans on the past year's best, and a
  best picked out of many races is harder to repeat than one from a single
  race. shift = b0 + b1 x girls + b2 x ln(races in the event in the past year),
  on the log of the time. The same shift didn't hold up for the 400 on a season
  it wasn't fitted on, and did nothing for the 800/1600, so those stay put.

Fitted on 10 high school teams by racepred/validation/season_openers.py; see
reports/season_openers_v1.md. season_opener_weights.json holds aggregate
numbers only, no athlete data.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from racepred.models import live

SHIFT_EVENTS = ("100m", "200m")
MAX_RACES = 12  # more races than this in the past year count as this many
SPEED_POWER = 2
SPEED_LIMITS = (0.8, 1.4)  # how far from typical the range keeps scaling

WEIGHTS_FILE = Path(__file__).with_name("season_opener_weights.json")


@lru_cache(maxsize=None)
def load_weights(path: Path = WEIGHTS_FILE) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def features(sex: str, n_races: int) -> list[float]:
    return [1.0, 1.0 if sex == "F" else 0.0, math.log(min(max(n_races, 1), MAX_RACES))]


def speed_scale(prediction: float, typical: float) -> float:
    lo, hi = SPEED_LIMITS
    return min(max(prediction / typical, lo), hi) ** SPEED_POWER


def adjust(event: str, sex: str, prediction: float, n_races: int, weights: dict | None = None) -> dict | None:
    """Prediction and range for a first race of the season, or None when the event has no fit.

    n_races: races in the event in the past year (at least 1).
    """
    w = (weights if weights is not None else live.get("season_opener") or load_weights()).get(event)
    if not w or sex not in w["range"]:
        return None
    scale = speed_scale(prediction, w["typical"][sex])
    if w.get("shift"):
        prediction *= math.exp(sum(a * b for a, b in zip(features(sex, n_races), w["shift"])))
    lo, hi = (q * scale for q in w["range"][sex])
    return {"prediction": prediction, "range_low": prediction * math.exp(lo),
            "range_high": prediction * math.exp(hi), "opener": True}
