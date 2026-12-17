"""800m and 1600m (1500m, mile) predictions from an athlete's race marks.

A thin layer over the fitted models in models/fitted_middle.py: it takes
the marks a coach enters, converts them to event families, and returns a
prediction, a measured 80% range and equivalent times.

Inputs are race marks only, each with how long ago it was run. Workout
inputs for middle distance (goal-pace 300/400/600 reps, 1000s, repeat
800s, weekly mileage) will be added as optional refinements once the team
has logged them alongside races, so they can be fitted rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from racepred.models.baseline_400 import SEXES, InputError
from racepred.models.fitted_middle import (
    FAMILIES, FAMILY_OF, LOOKBACK_DAYS, OTHER_INPUTS, SANE, Marks, from_family, load_default, to_family,
)

TARGET_EVENTS = {"800m": "800", "1500m": "1600", "1600m": "1600", "mile": "1600"}
EVENT_NAMES = {"400m": "400m", "800m": "800m", "1500m": "1500m", "1600m": "1600m", "mile": "Mile",
               "3000m": "3000m", "3200m": "3200m", "2mile": "2 Mile", "5000m": "5000m",
               "xc:5000m": "5K cross country", "xc:6000m": "6K cross country",
               "xc:8000m": "8K cross country"}
RANGE_COVERAGE = 0.80


def fmt_time(seconds: float) -> str:
    """52.31, 2:05.40, 15:29.70 (as coaches write times)."""
    if seconds < 60:
        return f"{seconds:.2f}"
    m, s = divmod(seconds, 60)
    return f"{int(m)}:{s:05.2f}"


@dataclass
class Race:
    event: str  # event code, e.g. "800m", "mile", "3200m"
    mark: float  # seconds
    days_ago: int = 0
    venue: str = "outdoor"  # or "indoor"


@lru_cache(maxsize=None)
def _model(family: str):
    return load_default(family)


def _check(races, sex, target_event):
    if sex not in SEXES:
        raise InputError(f"Sex must be one of {', '.join(SEXES)}.")
    if target_event not in TARGET_EVENTS:
        raise InputError(f"Unknown event for the middle-distance model: {target_event!r}")
    for r in races:
        if r.event not in FAMILY_OF:
            raise InputError(f"Unsupported event: {r.event!r}")
        if r.mark is None or r.mark <= 0:
            raise InputError(f"{EVENT_NAMES[r.event]} must be a positive time.")
        if r.days_ago < 0:
            raise InputError("Days ago can't be negative.")


def predict_middle(target_event: str, races: list[Race], sex: str = "M",
                   target_indoor: bool = False) -> dict | None:
    """Predict an 800m, 1500m, 1600m or mile time in seconds.

    races: the athlete's marks from the past year in any of 400m, 800m,
    1500m, 1600m, mile, 3000m, 3200m, 2 mile, 5000m, or cross country
    5K/6K/8K (marks older than a year are ignored). Returns None when no usable mark is entered.
    """
    _check(races, sex, target_event)
    family = TARGET_EVENTS[target_event]
    warnings = []
    recent = [r for r in races if r.days_ago <= LOOKBACK_DAYS]
    if len(recent) < len(races):
        warnings.append("Marks older than a year are not used.")
    converted = []
    for r in recent:
        fam, eq = to_family(r.event, r.mark)
        lo, hi = SANE[fam]
        if not lo <= eq <= hi:
            warnings.append(f"{fmt_time(r.mark)} is an unusual {EVENT_NAMES[r.event]} time; check it.")
        converted.append((r, fam, eq))

    same = sorted((x for x in converted if x[1] == family), key=lambda x: x[0].days_ago)
    others = {}
    for fam in OTHER_INPUTS[family]:
        eqs = [eq for _, f, eq in converted if f == fam]
        if eqs:
            others[fam] = min(eqs)
    marks = Marks(sex, [(r.days_ago, eq, r.venue) for r, _, eq in same], others, target_indoor,
                  target_event, same[0][0].event if same else None)
    result = _model(family).predict(marks)
    if result is None:
        return None

    pred = result["prediction"]
    to_target = (lambda t: from_family(family, t, target_event)) if family == "1600" else (lambda t: t)
    used = [f"{EVENT_NAMES[r.event]} {fmt_time(r.mark)}" for r, _, _ in converted
            if r.event in FAMILIES[family] or FAMILY_OF[r.event] in others]
    equivalents = {}
    if family == "1600":
        equivalents = {EVENT_NAMES[e]: from_family("1600", pred, e) for e in FAMILIES["1600"]}
    if family == "1600" and not same and set(others) == {"400"}:
        warnings.append("A 400 alone says little about the 1600 (about 30 s average error when tested). "
                        "Add an 800 or 3200 if there is one.")
    if not same:
        warnings.append(f"No {EVENT_NAMES[target_event]}-type race entered, so this comes from other "
                        "events only and the range is wider.")
    return {
        "prediction": to_target(pred),
        "range_low": to_target(result["range_low"]),
        "range_high": to_target(result["range_high"]),
        "range_coverage": RANGE_COVERAGE,
        "equivalents": equivalents,
        "inputs_used": used,
        "warnings": warnings,
        "profile_marks": profile_marks(races),
    }


def profile_marks(races: list[Race]) -> dict:
    """Best marks per profile event (400, 800, 1600 and 3200 families) for the event profile."""
    best = {}
    for r in races:
        if r.days_ago > LOOKBACK_DAYS:
            continue
        fam, eq = to_family(r.event, r.mark)
        if fam != "xc":  # courses differ too much to compare with track events
            best[fam] = min(best.get(fam, eq), eq)
    return best
