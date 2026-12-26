"""Turn an athlete's logged marks into predictions and the "Furthest Behind Other Events" comparison.

This is the only place the web app talks to the prediction engine
(racepred). Everything is computed "as of" a date from the marks before
it, so the same function gives today's numbers and, replayed over past
dates, what the app would have predicted before each race.

How logged marks become model inputs (looking back one year from the date):

* PR             best race in the event in the past year
* Recent         most recent race in the event
* Relay split    most recent 4x400 split (400 model only)
* Hand times     sprint hand times get the standard conversion (+0.24 s
                 for 55-200, +0.14 s for 400) before they are used
* Workouts       optional, from the past 6 weeks. The most recent flying 30
                 (100/200 models) and 150/200/300 special endurance rep (400
                 model), best rep of the set; for the 400, a training rep
                 only counts when it is faster than the other marks suggest. The fastest 120, 150, 200 and
                 300 rep nudge the 100/200 (racepred.models.sprint_reps), and
                 the 400 too when the coach logged an effort level. Other logged workouts are kept
                 for future fitting but don't change predictions yet.
* Middle         every 400-5000 track race and XC 5K/6K/8K race in the past
                 year goes to the 800/1600 models, which weight them by date.

The first race of a season in an event is harder to call than the ones after
it, so until there is one the range is wider, and the 100/200 prediction moves
a little (racepred.models.season_opener). For every other race the range depends on how fast the athlete is
and whether they've raced the event more than once (racepred.models.likely_range).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache

from racepred.insight.profile import EVENT_LABELS, NEXT_SEASON_GAIN_400, event_profile
from racepred.models import (
    baseline_400, hs_middle, hs_next_season, likely_range, live, model_100, model_200, model_middle, season_opener, sprint_reps,
)
from racepred.models.model_middle import fmt_time
from racepred.models.baseline_400 import SPEED_CONVERSIONS, InputError, predict_400
from racepred.models.fitted_middle import FAMILY_OF

from .events import EVENTS

MODEL_VERSION = "2026-12-25b"


def model_version() -> str:
    """The code's version, plus the day the weights were learned when they come from the app's own teams."""
    return MODEL_VERSION + (f" +{live.label()}" if live.label() else "")


LOOKBACK_DAYS = 365
WORKOUT_LOOKBACK_DAYS = 42
HAND_TO_FAT = {"55m": 0.24, "60m": 0.24, "100m": 0.24, "200m": 0.24, "400m": 0.14}
PREDICTED_EVENTS = ("100m", "200m", "400m", "800m", "1600m")
PREDICTION_TYPES = ("Current Fitness", "Championship/Tapered", "Next Season Potential")
# Which prediction types each event's model supports (the rest are skipped with a note, not an error).
SUPPORTED_TYPES = {
    "100m": ("Current Fitness", "Championship/Tapered"),
    "200m": ("Current Fitness", "Championship/Tapered"),
    "400m": PREDICTION_TYPES,
    "800m": ("Current Fitness", "Next Season Potential"),
    "1600m": ("Current Fitness", "Next Season Potential"),
}
# Events that count toward the 1600 rather than having a prediction of their own.
MILE_EVENTS = ("1500m", "1600m", "mile")
# The other events that feed each sprint's model. The 800 and 1600 use every 400-5000m and XC race.
OTHER_EVENTS = {"100m": ("60m", "200m", "400m"), "200m": ("100m", "400m"), "400m": ("100m", "200m")}
# How far Championship/Tapered and each step of fatigue move a sprint, in seconds. Starting guesses, not fitted.
ADJUSTMENTS = {
    "100m": (model_100.TAPER_GAIN, model_100.FATIGUE_PER_POINT),
    "200m": (model_200.TAPER_GAIN, model_200.FATIGUE_PER_POINT),
    "400m": (baseline_400.TAPER_GAIN, baseline_400.FATIGUE_PER_POINT),
}
UNCHECKED = "Those amounts are estimates, not yet checked against results."
SEASON_OPENER_NOTE = "First race of the season in this event, so the range is wider"
SPECIAL_DISTANCES = (150, 200, 300)
# Workout types (from the workout log sheet) that count as special endurance reps.
SPECIAL_TYPES = {"special endurance", "150 time trial", "300 time trial", "other time trial"}
TIME_TRIAL_TYPES = {"150 time trial", "300 time trial", "other time trial"}
# Workout types whose 120/150/200/300 reps count toward the 100 and 200.
SPRINT_REP_TYPES = SPECIAL_TYPES | {"speed endurance", "acceleration / speed"}
# The same rules for the workout forms, which say as a coach types whether a workout can move a prediction.
WORKOUT_RULES = {
    "rep_types": sorted(SPRINT_REP_TYPES), "distances": list(sprint_reps.DISTANCES),
    "no_trust_effort": round(sprint_reps.NO_TRUST_EFFORT * 100), "days": WORKOUT_LOOKBACK_DAYS,
}


@dataclass
class MarkIn:
    date: date
    event: str
    mark: float
    kind: str = "race"
    venue: str = "outdoor"
    hand_timed: bool = False
    wind: float | None = None
    season_id: int | None = None
    id: int | None = None  # the logged mark this came from
    estimated: bool = False  # the date is an estimate from race order (race_dates.py)


@dataclass
class WorkoutIn:
    date: date
    workout_type: str
    distance_m: float | None
    rep_times: list
    fatigue: int | None = None
    timing: str | None = None
    start: str | None = None
    effort: float | None = None  # percent, 100 = all-out

    @classmethod
    def from_row(cls, w) -> WorkoutIn:
        """From a logged Workout row."""
        return cls(w.date, w.workout_type, w.distance_m, list(w.rep_times or []), w.fatigue, w.timing, w.start,
                   w.effort)


def _fat(m: MarkIn) -> float:
    """The mark on a fully automatic timing basis."""
    if m.hand_timed and m.event in HAND_TO_FAT:
        return m.mark + HAND_TO_FAT[m.event]
    return m.mark


def _window(items, as_of: date, days: int):
    start = as_of - timedelta(days=days)
    return [x for x in items if start <= x.date <= as_of]


def _middle_code(m: MarkIn) -> str | None:
    if m.kind != "race":
        return None
    code = f"xc:{m.event}" if m.venue == "xc" else m.event
    return code if code in FAMILY_OF else None


class Inputs:
    """Model inputs gathered from marks and workouts as of a date."""

    def __init__(self, marks: list[MarkIn], workouts: list[WorkoutIn], as_of: date):
        self.as_of = as_of
        self.marks = _window(marks, as_of, LOOKBACK_DAYS)
        self.races = [m for m in self.marks if m.kind == "race" and m.venue != "xc"]
        self.workouts = _window(workouts, as_of, WORKOUT_LOOKBACK_DAYS)

    def best(self, event) -> MarkIn | None:
        rows = [m for m in self.races if m.event == event]
        return min(rows, key=_fat) if rows else None

    def recent(self, event) -> MarkIn | None:
        rows = [m for m in self.races if m.event == event]
        return max(rows, key=lambda m: m.date) if rows else None

    def count(self, event) -> int:
        return sum(1 for m in self.races if m.event == event)

    def best_time(self, event) -> float | None:
        b = self.best(event)
        return _fat(b) if b else None

    def relay_400(self) -> float | None:
        rows = [m for m in self.marks if m.kind == "relay_split" and m.event == "400m"]
        return _fat(max(rows, key=lambda m: m.date)) if rows else None

    def _workouts(self, ok) -> list[tuple[WorkoutIn, float]]:
        """Matching workouts with the best rep of each, most recent first."""
        rows = sorted((w for w in self.workouts if w.rep_times and ok(w)), key=lambda w: w.date, reverse=True)
        return [(w, min(float(t) for t in w.rep_times)) for w in rows]

    def fly_30(self):
        rows = self._workouts(lambda w: w.distance_m == 30 and "fly" in (w.workout_type or "").lower())
        return rows[0] if rows else None

    def special(self):
        return self._workouts(lambda w: w.distance_m in SPECIAL_DISTANCES
                              and not w.effort and (w.workout_type or "").strip().lower() in SPECIAL_TYPES)

    def sprint_reps(self) -> list[sprint_reps.Rep]:
        """The best rep of each set. Running starts are left out, because they aren't comparable."""
        reps = []
        for w in self.workouts:
            kind = (w.workout_type or "").strip().lower()
            start = (w.start or "").lower()
            if (kind not in SPRINT_REP_TYPES or w.distance_m not in sprint_reps.DISTANCES or not w.rep_times
                    or "fly" in start or "rolling" in start):
                continue
            reps.append(sprint_reps.Rep(int(w.distance_m), min(float(t) for t in w.rep_times),
                                        time_trial=kind in TIME_TRIAL_TYPES,
                                        hand_timed=(w.timing or "").strip().lower() != "fat",
                                        effort=w.effort / 100 if w.effort else None, source=w))
        return reps

    def middle_races(self) -> list[model_middle.Race]:
        out = []
        for m in self.marks:
            code = _middle_code(m)
            if code:
                out.append(model_middle.Race(code, _fat(m), (self.as_of - m.date).days,
                                             "indoor" if m.venue == "indoor" else "outdoor"))
        return out

    def has_own_mark(self, event) -> bool:
        if event == "1600m":
            return any(m.event in MILE_EVENTS for m in self.races)
        return self.count(event) > 0

    def unpredicted(self) -> list[str]:
        """Track events raced in the past year that have no model yet, such as the hurdles and the 3200."""
        raced = {m.event for m in self.races} - {*PREDICTED_EVENTS, *MILE_EVENTS}
        return [e for e in EVENTS if e in raced]


def _profile(inp: Inputs, sex: str) -> dict | None:
    marks = {"60": inp.best_time("60m"), "100": inp.best_time("100m"), "200": inp.best_time("200m"),
             "400": inp.best_time("400m")}
    middle = model_middle.profile_marks(inp.middle_races())
    for fam in ("800", "1600", "3200"):
        if fam in middle:
            marks[fam] = middle[fam]
    marks = {k: v for k, v in marks.items() if v is not None}
    if not marks:
        return None
    races = {"60": inp.count("60m"), "100": inp.count("100m"), "200": inp.count("200m"),
             "400": inp.count("400m"), "800": inp.count("800m"),
             "1600": sum(inp.count(e) for e in ("1500m", "1600m", "mile")),
             "3200": sum(inp.count(e) for e in ("3000m", "3200m", "2mile", "5000m"))}
    prof = event_profile(marks, sex, races)
    prof["events"] = [{**r, "label": EVENT_LABELS[r["event"]]} for r in prof["events"]]
    return prof


def basis(event: str, inp: Inputs) -> dict | None:
    """The races behind a prediction, so a coach can tell a solid one from a thin one: how many in the past year and
    how long ago the last was. Races in the event itself, or in the events it is estimated from when there are none.
    None when it comes from something else, such as a relay split."""
    same = MILE_EVENTS if event == "1600m" else (event,)
    races = own = [m for m in inp.races if m.event in same]
    if not own:
        others = OTHER_EVENTS.get(event)
        races = [m for m in inp.races if m.event in others] if others else [m for m in inp.marks if _middle_code(m)]
    if not races:
        return None
    last = max(races, key=lambda m: m.date)
    return {"races": len(races), "own_event": bool(own), "days": (inp.as_of - last.date).days,
            "estimated": last.estimated}


def less_certain(p: dict) -> bool:
    """Fewer than two races in the event in the past year behind this prediction, so lists mark it."""
    b = p["basis"]
    return not (b and b["own_event"] and b["races"] >= 2)


def _pack(event, result, inputs_used, inp: Inputs) -> dict:
    return {
        "event": event,
        "prediction": round(result["prediction"], 2),
        "range_low": round(result["range_low"], 2),
        "range_high": round(result["range_high"], 2),
        "range_coverage": result["range_coverage"],
        "inputs_used": inputs_used,
        "warnings": result.get("warnings", []),
        "has_own_mark": inp.has_own_mark(event),
        "basis": basis(event, inp),
        "equivalents": {k: round(v, 2) for k, v in result.get("equivalents", {}).items()},
    }


def _fmt(label, value):
    return f"{label} {fmt_time(value)}"


def _hs_middle(event: str, res: dict, marks: list[MarkIn], sex: str, as_of: date) -> dict:
    """Apply the high school correction (with last fall's XC in the 800/1600) when it fits the athlete."""
    if sex not in ("M", "F"):
        return res
    races = [m for m in marks if m.kind == "race" and m.date <= as_of]
    track = [(m.date, m.event, _fat(m)) for m in races if m.venue != "xc"]
    xc = [(m.date, m.event, m.mark) for m in races if m.venue == "xc"]
    got = hs_middle.adjust(event, sex, res["prediction"], track, xc, as_of + timedelta(days=1))
    if got is None:
        return res
    pred, case, xc_used = got
    shift = pred - res["prediction"]
    note = f"High school correction ({case}" + (", with last fall's cross country" if xc_used else "") + ")"
    return {**res, "prediction": pred, "range_low": res["range_low"] + shift,
            "range_high": res["range_high"] + shift, "inputs_used": [*res["inputs_used"], note]}


def _by(shift: float, res: dict) -> dict:
    return {**res, **{k: res[k] + shift for k in ("prediction", "range_low", "range_high")}}


def range_case(event: str, inp: Inputs) -> tuple[str, int]:
    """("in_season", "opener" or "new", races in the event in the past year), which decide the range."""
    same = MILE_EVENTS if event == "1600m" else (event,)
    races = [m for m in inp.races if m.event in same]
    this_season = hs_middle.season_of(inp.as_of + timedelta(days=1))
    if not races:
        return "new", 0
    raced = any(hs_middle.season_of(m.date) == this_season for m in races)
    return ("in_season" if raced else "opener"), len(races)


def _range(event: str, res: dict, inp: Inputs, sex: str) -> dict:
    """The high school range: first race of the season (with its 100/200 shift), or by speed and races run."""
    if sex not in ("M", "F"):
        return res
    case, n = range_case(event, inp)
    if case == "opener":
        got = season_opener.adjust(event, sex, res["prediction"], n)
        return {**res, **got} if got else res
    ends = likely_range.adjust(event, sex, res["prediction"], case, n)
    return {**res, "range_low": ends[0], "range_high": ends[1]} if ends else res


def predict_all(marks: list[MarkIn], workouts: list[WorkoutIn], sex: str, as_of: date,
                prediction_type: str = "Current Fitness", fatigue: int = 3,
                hs_adjust: bool = True, counted: dict | None = None) -> dict:
    """Predictions for every event the athlete's marks support, plus the event profile.

    hs_adjust: apply the high school correction (racepred.models.hs_middle), the first-race-of-the-season
    one (racepred.models.season_opener), the range by speed (racepred.models.likely_range) and what was learned about workouts (racepred.learning). The
    validation turns it off to score the general models they are built on.
    counted: pass a dict to have it filled with the workouts behind each event's prediction.
    """
    if prediction_type not in PREDICTION_TYPES:
        raise InputError(f"Unknown prediction type: {prediction_type!r}")
    inp = Inputs(marks, workouts, as_of)
    out: dict = {"as_of": as_of.isoformat(), "prediction_type": prediction_type,
                 "model_version": model_version(), "predictions": [], "profile": None, "errors": [],
                 "notes": [], "unpredicted": inp.unpredicted()}
    skipped = [e for e in PREDICTED_EVENTS if prediction_type not in SUPPORTED_TYPES[e]]
    if skipped:
        out["notes"].append(f"{prediction_type} isn't available for the {_join(skipped)} yet.")
    profile = _profile(inp, sex)
    out["profile"] = profile
    fly = inp.fly_30()
    fly_t = fly[1] if fly else None
    fly_used = [_fmt("Flying 30 (workout, best rep)", fly_t)] if fly else []

    reps = inp.sprint_reps()
    scales = live.get("workouts") or {}

    @cache
    def plain(kind="Current Fitness", tired=3) -> dict[str, float]:
        """What the general models say from races alone."""
        res = predict_all(marks, [], sex, as_of, kind, tired, hs_adjust=False)
        return {p["event"]: p["prediction"] for p in res["predictions"]}

    def learned(event, result):
        """The sprints' share of the high school fits: how much workouts count, and the in-season correction."""
        scale = scales.get(event, 1.0)
        if scale != 1.0 and inp.workouts:
            alone = plain(prediction_type, fatigue).get(event)
            if alone is not None:
                result = _by((scale - 1) * (result["prediction"] - alone), result)
        if event in hs_middle.SPRINTS and prediction_type != "Next Season Potential" and inp.count(event):
            # Fitted on what races alone say, so it is worked out there and moves the prediction as it is.
            alone = plain().get(event)
            if alone is not None:
                base = {"prediction": alone, "range_low": alone, "range_high": alone, "inputs_used": []}
                got = _hs_middle(event, base, marks, sex, as_of)
                if got["inputs_used"]:
                    result = {**_by(got["prediction"] - alone, result),
                              "rep_notes": [*result.get("rep_notes", []), *got["inputs_used"]]}
        return result

    def add(event, result, used):
        if counted is not None:
            counted[event] = [r.source for r in result.get("reps_counted", [])]
            if fly and event in ("100m", "200m"):
                counted[event].append(fly[0])
        if hs_adjust:
            result = learned(event, result)
        if hs_adjust and prediction_type != "Next Season Potential":
            result = _range(event, result, inp, sex)
        used = [*used, *result.get("rep_notes", [])]
        if result.get("opener"):
            used = [*used, SEASON_OPENER_NOTE]
        out["predictions"].append(_pack(event, result, used, inp))

    def run(event, fn, used):
        if prediction_type not in SUPPORTED_TYPES[event]:
            return
        try:
            result = fn()
        except InputError as err:
            out["errors"].append({"event": event, "message": str(err)})
            return
        if result is not None:
            add(event, result, used)

    # 100m
    b100, r100 = inp.best("100m"), inp.recent("100m")
    used = [x for x in (
        b100 and _fmt("100 best" + (" (hand +0.24)" if b100.hand_timed else ""), _fat(b100)),
        r100 and _fmt("100 most recent", _fat(r100)),
        inp.best_time("200m") and _fmt("200 best", inp.best_time("200m")),
        inp.best_time("60m") and _fmt("60 best", inp.best_time("60m")),
        inp.best_time("400m") and _fmt("400 best", inp.best_time("400m")),
    ) if x] + fly_used
    run("100m", lambda: model_100.predict_100(
        pr_100=_fat(b100) if b100 else None, recent_100=_fat(r100) if r100 else None,
        pr_200=inp.best_time("200m"), pr_60=inp.best_time("60m"), pr_400=inp.best_time("400m"),
        fly_30=fly_t,
        pr_100_wind=b100.wind if b100 else None, recent_100_wind=r100.wind if r100 else None,
        fatigue=fatigue, prediction_type=prediction_type, sex=sex, reps=reps), used)

    # 200m
    r200 = inp.recent("200m")
    used = [x for x in (
        inp.best_time("200m") and _fmt("200 best", inp.best_time("200m")),
        r200 and _fmt("200 most recent", _fat(r200)),
        inp.best_time("100m") and _fmt("100 best", inp.best_time("100m")),
        inp.best_time("400m") and _fmt("400 best", inp.best_time("400m")),
    ) if x] + fly_used
    run("200m", lambda: model_200.predict_200(
        pr_100=inp.best_time("100m"), pr_200=inp.best_time("200m"),
        recent_200=_fat(r200) if r200 else None, pr_400=inp.best_time("400m"), fly_30=fly_t,
        fatigue=fatigue, prediction_type=prediction_type, sex=sex, reps=reps), used)

    # 400m (the original model with measured ranges; Next Season gain follows the profile)
    r400, relay = inp.recent("400m"), inp.relay_400()
    gain = NEXT_SEASON_GAIN_400[profile["biggest_gap"]] if profile and profile.get("limiter") else None
    used = [x for x in (
        inp.best_time("400m") and _fmt("400 best", inp.best_time("400m")),
        r400 and _fmt("400 most recent", _fat(r400)),
        relay and _fmt("4x400 split (most recent)", relay),
        inp.best_time("200m") and _fmt("200 best", inp.best_time("200m")),
        inp.best_time("100m") and _fmt("100 best", inp.best_time("100m")),
    ) if x]

    def with_rep(dist=None, time=None, controlled=False, fatigue=fatigue, prediction_type=prediction_type):
        return predict_400(inp.best_time("100m"), inp.best_time("200m"), inp.best_time("400m"),
                           _fat(r400) if r400 else None, relay, dist, time, fatigue, prediction_type, sex, gain,
                           controlled)

    def run_400():
        """Reps with an effort level first. Otherwise the most recent rep that counts, so a controlled
        session doesn't hide a fast one."""
        rated, skipped = [r for r in reps if r.effort is not None], None
        plain = with_rep(fatigue=3, prediction_type="Current Fitness") if rated else None
        if plain:
            t400 = plain["prediction"]
            mult, offset = SPEED_CONVERSIONS[sex][200]
            t200 = (t400 - offset) / mult
            mult, offset = model_200.CONVERSIONS[sex]["100"]
            got = sprint_reps.nudge("400m", sex, (t200 - offset) / mult, t200, rated, t400)
            result = with_rep()
            moved = {**result, "rep_notes": got["notes"], "reps_counted": got["counted"],
                     "warnings": result["warnings"] + got["warnings"],
                     **{k: result[k] + got["shift"] for k in ("prediction", "range_low", "range_high")}}
            if got["counted"]:
                return moved
            skipped = moved if got["notes"] or got["warnings"] else None
        for w, time in inp.special():
            dist = int(w.distance_m)
            result = with_rep(dist, time, (w.workout_type or "").strip().lower() not in TIME_TRIAL_TYPES)
            if result is None:
                continue
            note = _fmt(f"{dist} special endurance (workout, best rep)", time)
            if result["special_counted"]:
                return {**result, "rep_notes": [note],
                        "reps_counted": [sprint_reps.Rep(dist, time, source=w)]}
            skipped = skipped or {**result, "rep_notes": [f"{note} {sprint_reps.NO_CHANGE}"]}
        return skipped or with_rep()

    run("400m", run_400, used)

    # 800m / 1600m
    if prediction_type == "Current Fitness":
        races = inp.middle_races()
        if races:
            for event in ("800m", "1600m"):
                try:
                    res = model_middle.predict_middle(event, races, sex)
                except InputError as err:
                    out["errors"].append({"event": event, "message": str(err)})
                    continue
                if res is not None:
                    if hs_adjust:
                        res = _hs_middle(event, res, marks, sex, as_of)
                    add(event, res, res["inputs_used"])
    elif prediction_type == "Next Season Potential":
        for event in ("800m", "1600m"):
            res = _next_season_middle(event, marks, sex, as_of)
            if res is not None:
                # These come from last spring and the fall, which the inputs already say, not from the past year's races.
                out["predictions"].append({**_pack(event, res, res["inputs_used"], inp), "basis": None})
    out["notes"] = _setting_notes(prediction_type, fatigue, [p["event"] for p in out["predictions"]], gain) + out["notes"]
    return out


def _setting_notes(prediction_type: str, fatigue: int, events: list[str], gain_400: float | None) -> list[str]:
    """Where the chosen settings' numbers come from, and which are only estimates, for the events shown."""
    sprints = [e for e in PREDICTED_EVENTS if e in ADJUSTMENTS and e in events]
    amounts = lambda i, times=1: _join(  # noqa: E731
        (f"{ADJUSTMENTS[e][i] * times:.2f}{'' if n else ' seconds'} in the {e}" for n, e in enumerate(sprints)), "and")
    notes = []
    if prediction_type == "Championship/Tapered" and sprints:
        notes.append(f"Assumes a rested, peaked race, faster by {amounts(0)}. {UNCHECKED}")
    if prediction_type == "Next Season Potential" and events:
        text = "Next spring's likely season best, not a limit."
        if "800m" in events or "1600m" in events:
            text += (" The 800m and 1600m come from last spring and this fall's cross country, with formulas fitted on"
                     " high school results.")
        if "400m" in events and gain_400 is not None:
            text += (f" The 400m takes {gain_400:.2f} seconds off what the athlete's marks point to now. That amount is an estimate,"
                     " not yet checked against results.")
        notes.append(text)
    if fatigue != 3 and sprints:
        way = "slower" if fatigue > 3 else "faster"
        notes.append(f"Fatigue {fatigue} makes times {way} by {amounts(1, abs(fatigue - 3))}. {UNCHECKED}"
                     " It isn't saved or used on other pages.")
    return notes


def add_workout_effects(result: dict, marks: list[MarkIn], workouts: list[WorkoutIn], sex: str, as_of: date,
                        prediction_type: str = "Current Fitness", fatigue: int = 3) -> dict:
    """Say how much workouts moved each prediction: its "workouts" becomes None (no change), or the
    shift in seconds (negative = faster), the workout behind most of it, and how many counted.

    The shift is the prediction shown minus the one the same marks give with no workouts.
    """
    for p in result["predictions"]:
        p["workouts"] = None
    if not _window(workouts, as_of, WORKOUT_LOOKBACK_DAYS):
        return result

    def predict(ws, counted=None):
        res = predict_all(marks, ws, sex, as_of, prediction_type, fatigue, counted=counted)
        return {p["event"]: p["prediction"] for p in res["predictions"]}

    counted: dict[str, list[WorkoutIn]] = {}
    predict(workouts, counted)
    without = predict([])
    alone: dict[int, dict[str, float]] = {}
    for p in result["predictions"]:
        event, sources = p["event"], counted.get(p["event"], [])
        if not sources or event not in without:
            continue
        shift = round(p["prediction"] - without[event], 2)
        if not shift:
            continue
        for w in sources:
            if id(w) not in alone:
                alone[id(w)] = predict([w])
        main = max(sources, key=lambda w: (alone[id(w)][event] - without[event]) * (1 if shift > 0 else -1))
        p["workouts"] = {"shift": shift, "date": main.date.isoformat(), "distance_m": int(main.distance_m),
                         "count": len(sources)}
    # Until the sizes have been learned from logged workouts, they are guesses, and the page says so.
    result["workouts_estimated"] = not live.get("workouts") and any(p["workouts"] for p in result["predictions"])
    return result


def _join(items, word="or") -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


def _next_season_middle(event: str, marks: list[MarkIn], sex: str, as_of: date) -> dict | None:
    """Next spring's 800/1600 season best from last spring and the fall's cross country."""
    if sex not in ("M", "F"):
        return None
    races = [m for m in marks if m.kind == "race" and m.date <= as_of]
    track = [(m.date, m.event, _fat(m)) for m in races if m.venue != "xc"]
    xc = [(m.date, m.event, m.mark) for m in races if m.venue == "xc"]
    res = hs_next_season.predict(event, sex, track, xc, as_of)
    if res is None:
        return None
    season = res["season"]
    used = []
    if res["prev"] is not None:
        used.append(f"Spring {season - 1} {event} best {fmt_time(res['prev'])}")
    if res["xc_5k"] is not None:
        used.append(f"Fall {season - 1} cross country best (as 5K) {fmt_time(res['xc_5k'])}")
    used.append(f"Predicts the spring {season} season best (high school formula)")
    warnings = []
    if res["case"] == "xc":
        warnings.append(f"No {event} last spring, so this comes from cross country alone and the range is wider.")
    return {**res, "inputs_used": used, "warnings": warnings}


def season_bests(marks: list[MarkIn]) -> dict[str, float]:
    """Best race per event, as run. Compared on a FAT basis, so an 11.2 hand time doesn't beat an 11.35."""
    best: dict[str, MarkIn] = {}
    for m in marks:
        if m.kind != "race":
            continue
        key = f"xc:{m.event}" if m.venue == "xc" else m.event
        if key not in best or _fat(m) < _fat(best[key]):
            best[key] = m
    return {k: m.mark for k, m in best.items()}

