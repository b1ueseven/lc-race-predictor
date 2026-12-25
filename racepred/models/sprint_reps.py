"""120/150/200/300 workout reps as a small nudge to the 100, 200 and 400 predictions.

**The sizes here are guesses, not fitted**: the season pages have no workouts.
The coach app scales them by what its teams' results show, once there are
enough races after logged workouts (racepred.learning).

* Expected time: the all-out time for each rep distance that matches the
  race-based prediction, read off a smooth curve through the equivalent 100,
  200 and 400 (the models' own fitted conversions). On the 11 NRCD athletes
  with a 200, 300 and 400 in the same year, real 300s were within 0.5% of the
  curve at the median (3.3% average miss). There are no 120 or 150 races to
  check against.
* Pull: how far the prediction moves toward the rep. Shorter reps pull the 100
  more, longer ones the 200.
* Effort (optional): how hard the rep was, as a percent of the athlete's top
  speed for that distance. The all-out time is worked out as time x effort, so
  a 17.5 at 90% counts like a 15.75. The easier the rep, the less the estimate
  is trusted: full pull at 100%, none at 75% or below. (Told to run at 90%,
  field-sport athletes averaged 89% but ranged from 82% to 97%, PMC6162480.) Under 100% a rep can
  only help, because reps, rest and fatigue also slow a controlled session. At
  100% it counts both ways.
* No effort logged: training reps (special endurance, speed endurance, acceleration) are often
  run at a controlled pace, and the pace isn't logged. A slow one says nothing
  about how fast the athlete can run, so they only count when they point to
  something faster. Time trials are all-out, so they count both ways.
* The 400 only uses reps with an effort here. Reps without one keep the
  original model's conversions (baseline_400.SPECIAL_ENDURANCE).
* All the reps together can't move a prediction by more than MAX_SHIFT.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from racepred.models.baseline_400 import SPEED_CONVERSIONS, InputError

DISTANCES = (120, 150, 200, 300)
HAND_TO_FAT = 0.24

# GUESSES (see module docstring).
PULL = {
    "100m": {120: 0.12, 150: 0.09, 200: 0.06, 300: 0.03},
    "200m": {120: 0.05, 150: 0.08, 200: 0.12, 300: 0.10},
    "400m": {150: 0.08, 200: 0.12, 300: 0.18},
}
MAX_SHIFT = {"100m": 0.10, "200m": 0.20, "400m": 0.40}  # seconds
# A rep further than this from the race marks is more likely a wrong distance, a typo or a running start.
MAX_GAP = 0.08
NO_TRUST_EFFORT = 0.75  # effort at which a rep stops counting
EFFORT_LIMITS = (0.5, 1.0)

NO_CHANGE = "(no change: not faster than the other marks suggest)"


@dataclass(frozen=True)
class Rep:
    distance: int
    time: float  # as logged
    time_trial: bool = False
    hand_timed: bool = True
    effort: float | None = None  # 0.9 = 90% of top speed for the distance; None = not logged
    source: object = field(default=None, compare=False)  # the workout it came from, for the caller's use

    @property
    def all_out(self) -> bool:
        return self.time_trial if self.effort is None else self.effort >= 1

    @property
    def all_out_time(self) -> float:
        """Electronic time the rep is worth at full effort (as run when no effort is logged)."""
        return (self.time + (HAND_TO_FAT if self.hand_timed else 0.0)) * (self.effort or 1.0)

    @property
    def trust(self) -> float:
        if self.effort is None:
            return 1.0
        return max(0.0, (self.effort - NO_TRUST_EFFORT) / (1 - NO_TRUST_EFFORT))


def expected_time(distance: float, t100: float, t200: float, t400: float) -> float:
    """All-out time at a distance, from a smooth (log-log quadratic) curve through the 100, 200 and 400."""
    u = math.log2(distance / 200)
    slope = math.log(t400 / t100) / 2
    bend = math.log(t100 * t400 / t200 ** 2) / 2
    return t200 * math.exp(slope * u + bend * u * u)


def _check(rep: Rep) -> None:
    if rep.distance not in DISTANCES:
        raise InputError(f"Workout rep distance must be one of {', '.join(map(str, DISTANCES))}.")
    if rep.time <= 0:
        raise InputError("Workout rep time must be a positive time in seconds.")
    if rep.effort is not None and not EFFORT_LIMITS[0] <= rep.effort <= EFFORT_LIMITS[1]:
        raise InputError("Workout effort must be between 50% and 100%.")


def nudge(event: str, sex: str, t100: float, t200: float, reps, t400: float | None = None) -> dict:
    """How far workout reps move a 100, 200 or 400 prediction.

    t100, t200, t400: the race-based prediction and its equivalents in the
    other events (t400 is worked out from t200 when it isn't given). At each
    distance the rep that helps most is used, or the fastest if none helps.
    Returns the shift in seconds, a note per distance, warnings for reps left
    out, and the reps that counted.
    """
    if t400 is None:
        mult, offset = SPEED_CONVERSIONS[sex][200]
        t400 = t200 * mult + offset
    prediction = {"100m": t100, "200m": t200, "400m": t400}[event]
    shift, notes, warnings, counted = 0.0, [], [], []
    by_distance: dict[int, list[tuple[float, float, Rep]]] = {}
    for rep in reps:
        _check(rep)
        if rep.distance not in PULL[event]:
            continue
        gap = rep.all_out_time / expected_time(rep.distance, t100, t200, t400) - 1
        if rep.trust and (gap < -MAX_GAP or (rep.all_out and gap > MAX_GAP)):
            warnings.append(f"{_describe(rep)} is far {'faster' if gap < 0 else 'slower'} than the "
                            "other marks suggest, so it isn't counted. Check the distance, time and effort.")
            continue
        pull = PULL[event][rep.distance] * rep.trust * gap * prediction
        by_distance.setdefault(rep.distance, []).append((min(pull, 0.0), rep.all_out_time, rep))
        by_distance[rep.distance].sort(key=lambda x: x[:2])
    for distance in sorted(by_distance):
        pull, all_out_time, rep = by_distance[distance][0]
        text = _describe(rep)
        if pull == 0 and rep.all_out:
            pull = PULL[event][distance] * (all_out_time / expected_time(distance, t100, t200, t400) - 1) * prediction
        if rep.trust == 0:
            notes.append(f"{text} (no change: too easy to compare with a race)")
        elif pull == 0 and not rep.all_out:
            notes.append(f"{text} {NO_CHANGE}")
        else:
            counted.append(rep)
            shift += pull
            notes.append(f"{text}{' (hand +0.24)' if rep.hand_timed else ''}")
    limit = MAX_SHIFT[event]
    return {"shift": max(-limit, min(limit, shift)), "notes": notes, "warnings": warnings, "counted": counted}


def _describe(rep: Rep) -> str:
    kind = "time trial" if rep.time_trial else "workout rep"
    effort = f" at {rep.effort:.0%} effort" if rep.effort is not None else ""
    return f"{rep.distance} {kind} {rep.time:.2f}{effort}"
