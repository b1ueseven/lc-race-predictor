"""Event profile: how each event compares with what the athlete's other events predict.

For each event the athlete has a mark in, every other event they have a
mark in gives an estimate ("athletes of this sex with your 200 typically
run X in the 400"). The estimates are blended, weighted by how well each
event predicts the other. The gap is the athlete's mark minus that
expected time:

* positive gap: the event is slower than the other events suggest (lagging)
* negative gap: the event is a relative strength

Gaps are also given in "typical spreads" (the gap divided by the usual
spread of athletes around the expected time), so a 0.3 s gap in the 100
and a 2 s gap in the 400 can be compared. An event is flagged as the
biggest gap only when it is at least one typical spread behind.

The relationships were fitted on NRCD college club season bests
(params/event_profile_v1.json, made by validation/profile_check.py).
What the gap does and does not predict is in reports/event_profile_v1.md:
it describes the athlete's marks now; it is not a training prescription.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from racepred.models.baseline_400 import SEXES, InputError

PARAMS = Path(__file__).resolve().parent.parent / "models" / "params" / "event_profile_v1.json"
EVENTS = ("60", "100", "200", "400", "800", "1600", "3200")
EVENT_LABELS = {"60": "60m (indoor)", "100": "100m", "200": "200m", "400": "400m", "800": "800m",
                "1600": "1600m (or 1500/mile)", "3200": "3200m (or 3000/2 mile/5000)"}
# The quality each event's gap points to (coach's labels), and the
# primary limiter when no event is flagged.
QUALITY = {"60": "Top-End Speed", "100": "Top-End Speed", "200": "Speed Endurance",
           "400": "Special Endurance", "800": "Special Endurance",
           "1600": "Aerobic Power", "3200": "Aerobic Endurance"}
BALANCED = "Balanced"
# When an event is behind its LONGER events rather than its shorter ones, the
# missing quality is on the speed side, so some events get a different label
# (coach's choice): a 400 behind the athlete's 800/1600 is Speed Endurance.
# An 800 stays Special Endurance either way.
QUALITY_BEHIND_LONGER = {"400": "Speed Endurance"}
# Next Season Potential gain for the 400 by which event is behind (None =
# balanced): the original model's values carried over (400 behind = its
# "Speed Endurance" 1.10 s; speed behind = its "Top-End Speed" 0.75 s;
# otherwise 0.90 s). Keyed by event, not label, because the 400 and 800
# share a label. Still guesses.
NEXT_SEASON_GAIN_400 = {"60": 0.75, "100": 0.75, "200": 0.75, "400": 1.10, "800": 0.90,
                        "1600": 0.90, "3200": 0.90, None: 0.90}
FLAG_AT = 1.0  # typical spreads behind before an event is called the biggest gap
MIN_RACES = 3  # below this, a PR may be one lucky or unlucky day


@lru_cache(maxsize=1)
def _fits():
    return json.loads(PARAMS.read_text())["fits"]


def expected_time(event, marks, sex):
    """Expected time in `event` from the athlete's other marks, with its typical spread."""
    fits = _fits()[sex].get(event, {})
    preds = []
    for other, mark in marks.items():
        if other == event or other not in fits or mark is None:
            continue
        mult, offset, spread, _n = fits[other]
        preds.append((offset + mult * mark, spread))
    if not preds:
        return None
    weights = [1 / s**2 for _, s in preds]
    value = sum(p * w for (p, _), w in zip(preds, weights)) / sum(weights)
    return value, min(s for _, s in preds)


def event_profile(marks, sex="M", races=None):
    """Compare each event with the others.

    marks: {"100": 11.2, "200": 22.9, "400": 51.5, ...} (best marks, seconds;
    60 is indoor). races: optional {"400": 1, ...} number of races behind each
    mark, used to warn when a PR rests on very few races.
    Returns {"events": [...], "biggest_gap": event or None, "behind": "shorter" or
    "longer" (which side the biggest gap is against),
    "limiter": quality label ("Balanced" when nothing is flagged), "notes": [...]}.
    """
    if sex not in SEXES:
        raise InputError(f"Sex must be one of {', '.join(SEXES)}.")
    marks = {e: m for e, m in marks.items() if m is not None}
    for e, m in marks.items():
        if e not in EVENTS:
            raise InputError(f"Unknown event for the profile: {e!r}")
        if m <= 0:
            raise InputError(f"{EVENT_LABELS[e]} must be a positive time in seconds.")
    rows = []
    for event in EVENTS:
        if event not in marks:
            continue
        exp = expected_time(event, marks, sex)
        if exp is None:
            continue
        expected, spread = exp
        gap = marks[event] - expected
        rows.append({"event": event, "mark": marks[event], "expected": expected,
                     "gap": gap, "spreads": gap / spread})
    notes = []
    if len(rows) < 2:
        notes.append("Enter marks in at least two events to compare them.")
        return {"events": rows, "biggest_gap": None, "limiter": None, "notes": notes}
    worst = max(rows, key=lambda r: r["spreads"])
    biggest = worst["event"] if worst["spreads"] >= FLAG_AT else None
    if biggest and races and races.get(biggest, MIN_RACES) < MIN_RACES:
        notes.append(f"The {EVENT_LABELS[biggest]} mark rests on {races[biggest]} race(s), so the gap "
                     "may be one off day rather than a real gap.")
    if biggest is None:
        notes.append("No event is more than a typical spread behind the others: the profile is balanced.")
    behind = _behind(biggest, marks, sex) if biggest else None
    if biggest is None:
        limiter = BALANCED
    elif behind == "longer" and biggest in QUALITY_BEHIND_LONGER:
        limiter = QUALITY_BEHIND_LONGER[biggest]
    else:
        limiter = QUALITY[biggest]
    return {"events": rows, "biggest_gap": biggest, "behind": behind, "limiter": limiter,
            "notes": notes}


def _behind(event, marks, sex):
    """Whether `event` lags mostly against shorter or longer events ("shorter"/"longer")."""
    order = EVENTS.index(event)
    spreads = {}
    for side, keep in (("shorter", lambda e: EVENTS.index(e) < order),
                       ("longer", lambda e: EVENTS.index(e) > order)):
        exp = expected_time(event, {e: m for e, m in marks.items() if e == event or keep(e)}, sex)
        if exp is not None:
            spreads[side] = (marks[event] - exp[0]) / exp[1]
    return max(spreads, key=spreads.get) if spreads else None
