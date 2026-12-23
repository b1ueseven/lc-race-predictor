"""120/150/200/300 workout reps as a small nudge to the 100 and 200 predictions.

**The sizes here are guesses, not fitted**: no results data has workouts yet.
Refit them once a season of logged reps sits next to race results.

* Expected time: the all-out time for each rep distance that matches the
  race-based prediction, read off a smooth curve through the equivalent 100,
  200 and 400 (the models' own fitted conversions). On the 11 NRCD athletes
  with a 200, 300 and 400 in the same year, real 300s were within 0.5% of the
  curve at the median (3.3% average miss). There are no 120 or 150 races to
  check against.
* Pull: how far the prediction moves toward the rep. Shorter reps pull the 100
  more, longer ones the 200.
* Training reps (special endurance, speed endurance, acceleration) are often
  run at a controlled pace, and the pace isn't logged. A slow one says nothing
  about how fast the athlete can run, so they only count when they point to
  something faster. Time trials are all-out, so they count both ways.
* All the reps together can't move a prediction by more than MAX_SHIFT.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from racepred.models.baseline_400 import SPEED_CONVERSIONS, InputError

DISTANCES = (120, 150, 200, 300)
HAND_TO_FAT = 0.24

# GUESSES (see module docstring).
PULL = {
    "100m": {120: 0.12, 150: 0.09, 200: 0.06, 300: 0.03},
    "200m": {120: 0.05, 150: 0.08, 200: 0.12, 300: 0.10},
}
MAX_SHIFT = {"100m": 0.10, "200m": 0.20}  # seconds
# A rep further than this from the race marks is more likely a wrong distance, a typo or a running start.
MAX_GAP = 0.08


NO_CHANGE = "(no change: not faster than the other marks suggest)"


@dataclass(frozen=True)
class Rep:
    distance: int
    time: float  # as logged
    all_out: bool = False  # a time trial
    hand_timed: bool = True

    @property
    def fat(self) -> float:
        return self.time + (HAND_TO_FAT if self.hand_timed else 0.0)


def expected_time(distance: float, t100: float, t200: float, t400: float) -> float:
    """All-out time at a distance, from a smooth (log-log quadratic) curve through the 100, 200 and 400."""
    u = math.log2(distance / 200)
    slope = math.log(t400 / t100) / 2
    bend = math.log(t100 * t400 / t200 ** 2) / 2
    return t200 * math.exp(slope * u + bend * u * u)


def nudge(event: str, sex: str, t100: float, t200: float, reps) -> dict:
    """How far workout reps move a 100 or 200 prediction.

    t100, t200: the race-based prediction and its equivalent in the other event.
    Returns the shift in seconds, a note per rep, and warnings for reps left out.
    """
    mult, offset = SPEED_CONVERSIONS[sex][200]
    t400 = t200 * mult + offset
    prediction = t100 if event == "100m" else t200
    shift, notes, warnings = 0.0, [], []
    for rep in sorted(reps, key=lambda r: r.distance):
        if rep.distance not in DISTANCES:
            raise InputError(f"Workout rep distance must be one of {', '.join(map(str, DISTANCES))}.")
        if rep.time <= 0:
            raise InputError("Workout rep time must be a positive time in seconds.")
        gap = rep.fat / expected_time(rep.distance, t100, t200, t400) - 1
        name = f"{rep.distance} {'time trial' if rep.all_out else 'workout rep'}"
        if gap >= 0 and not rep.all_out:
            notes.append(f"{name} {rep.time:.2f} {NO_CHANGE}")
        elif abs(gap) > MAX_GAP:
            warnings.append(f"{name} {rep.time:.2f} is far {'faster' if gap < 0 else 'slower'} than the other marks "
                            "suggest, so it isn't counted. Check the distance and time.")
        else:
            shift += PULL[event][rep.distance] * gap * prediction
            notes.append(f"{name} {rep.time:.2f}{' (hand +0.24)' if rep.hand_timed else ''}")
    limit = MAX_SHIFT[event]
    return {"shift": max(-limit, min(limit, shift)), "notes": notes, "warnings": warnings}
