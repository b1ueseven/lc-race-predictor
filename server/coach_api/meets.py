"""Meet planner: predicted times for a meet's entries, and relay legs from the predictions.

Predictions come from the same models as the athlete page (predictions.py),
as of today for an upcoming meet, or as of the day before for a meet that
has happened (so results logged at the meet never leak into its own
prediction, and the page doubles as a "how close were we" check).

A championship meet uses Championship/Tapered where the model has it
(100/200/400) and Current Fitness elsewhere.

Relays: each leg's time is the athlete's prediction in the leg distance
(4x100 -> 100m, 4x200 -> 200m, 4x400 -> 400m, 4x800 -> 800m). Legs 2-4 get
an adjustment for the running start (seconds per leg, editable per relay;
negative means the relay runs slower than the open marks). The defaults in
RUNNING_START are measured on high school crews: see
racepred/validation/relay_gain.py and reports/relay_gain_v1.md. "Fill fastest" picks the
four fastest predicted athletes of the relay's sex; the coach changes the
order or any leg.

Event limit: an athlete may run at most EVENT_LIMIT events at a meet,
individual and relays together (NFHS and WIAA rule; a team can change it).
Going over is a warning, never an error, because rules allow listing more
relay names than will run. "Fill fastest" passes over athletes already at the
limit, so the app never puts anyone over it by itself.

Events without a model (hurdles, 3200, ...) show the season best and the
best mark of the past year instead of a prediction.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import coach_inputs as C
from . import predictions as P
from .events import EVENTS, event_name
from .models import Athlete, CoachPick, Mark, Meet, MeetEntry, MeetRelay, MeetRules, Workout

RELAYS = {"4x100": "100m", "4x200": "200m", "4x400": "400m", "4x800": "800m"}
# Median gain per leg 2-4 for HS crews that raced together 2+ times (reports/relay_gain_v1.md):
# 4x100 +0.71 (73 crews), 4x200 +0.51 (31), 4x400 +0.83 (23; A crews +0.58), 4x800 -0.96 (13).
RUNNING_START = {"4x100": 0.7, "4x200": 0.5, "4x400": 0.6, "4x800": -1.0}
LEGS = 4
EVENT_LIMIT = 4  # WIAA (Washington) and NFHS: four events, individual and/or relays, in total


def as_of(meet: Meet, today: date | None = None) -> date:
    """Predict from marks logged before the meet: today, or the day before a meet that has come."""
    today = today or C.today_local()
    return today if meet.date > today else meet.date - timedelta(days=1)


def team_inputs(db: Session, athlete_ids: list[int]):
    """engine_inputs for many athletes in two queries: {athlete_id: (marks, workouts)}."""
    out: dict[int, tuple[list, list]] = {i: ([], []) for i in athlete_ids}
    if not athlete_ids:
        return out
    for m in db.scalars(select(Mark).where(Mark.athlete_id.in_(athlete_ids))).all():
        out[m.athlete_id][0].append(P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed,
                                             m.wind, m.season_id))
    for w in db.scalars(select(Workout).where(Workout.athlete_id.in_(athlete_ids))).all():
        out[w.athlete_id][1].append(P.WorkoutIn(w.date, w.workout_type, w.distance_m,
                                                list(w.rep_times or []), w.fatigue))
    return out


class Planner:
    """Predictions for a team's athletes as of a meet, computed once per athlete."""

    def __init__(self, db: Session, meet: Meet, athletes: list[Athlete], today: date | None = None):
        self.meet = meet
        self.today = today or C.today_local()
        self.as_of = as_of(meet, self.today)
        self.athletes = {a.id: a for a in athletes}
        self.inputs = team_inputs(db, list(self.athletes))
        self._preds: dict[int, dict[str, dict]] = {}

    def predictions(self, athlete_id: int) -> dict[str, dict]:
        if athlete_id not in self._preds:
            a = self.athletes[athlete_id]
            marks, workouts = self.inputs[athlete_id]
            got = {p["event"]: {**p, "type": "Current Fitness"}
                   for p in P.predict_all(marks, workouts, a.sex, self.as_of)["predictions"]}
            if self.meet.championship:
                for p in P.predict_all(marks, workouts, a.sex, self.as_of, "Championship/Tapered")["predictions"]:
                    got[p["event"]] = {**p, "type": "Championship/Tapered"}
            self._preds[athlete_id] = got
        return self._preds[athlete_id]

    def _races(self, athlete_id: int, event: str, venue_ok=lambda v: v != "xc"):
        marks, _ = self.inputs[athlete_id]
        return [m for m in marks if m.kind == "race" and m.event == event and venue_ok(m.venue)]

    def season_best(self, athlete_id: int, event: str) -> float | None:
        """Best in the event this season (the season of the meet's venue), before the meet."""
        from .seasons import school_year
        year = school_year(self.meet.date)
        rows = [m for m in self._races(athlete_id, event, lambda v: v == self.meet.venue)
                if m.date < self.meet.date and school_year(m.date) == year]
        return round(min(P._fat(m) for m in rows), 2) if rows else None

    def year_best(self, athlete_id: int, event: str) -> float | None:
        start = self.as_of - timedelta(days=P.LOOKBACK_DAYS)
        rows = [m for m in self._races(athlete_id, event) if start <= m.date <= self.as_of]
        return round(min(P._fat(m) for m in rows), 2) if rows else None

    def result_race(self, athlete_id: int, event: str) -> P.MarkIn | None:
        """The athlete's best race in the event at this meet."""
        rows = [m for m in self._races(athlete_id, event) if m.date == self.meet.date]
        return min(rows, key=P._fat) if rows else None

    def result(self, athlete_id: int, event: str) -> float | None:
        race = self.result_race(athlete_id, event)
        return round(P._fat(race), 2) if race else None

    def pr_gain(self, athlete_id: int, event: str) -> float | None:
        """Seconds the result at this meet took off the athlete's earlier best; None if it wasn't a PR (see prs.py)."""
        got = self.result(athlete_id, event)
        earlier = [P._fat(m) for m in self._races(athlete_id, event) if m.date < self.meet.date]
        if got is None or not earlier or got >= round(min(earlier), 2):
            return None
        return round(min(earlier) - got, 2)

    def last_split(self, athlete_id: int, leg_event: str) -> dict | None:
        marks, _ = self.inputs[athlete_id]
        rows = [m for m in marks if m.kind == "relay_split" and m.event == leg_event and m.date <= self.as_of]
        if not rows:
            return None
        m = max(rows, key=lambda m: m.date)
        return {"mark": round(P._fat(m), 2), "date": m.date.isoformat()}

    def candidate(self, athlete_id: int, event: str) -> dict:
        """What the planner knows about one athlete in one event."""
        a = self.athletes[athlete_id]
        p = self.predictions(athlete_id).get(event)
        row = {"athlete_id": a.id, "name": a.name, "sex": a.sex, "grad_year": a.grad_year,
               "event_group": a.event_group, "predicted": None, "range_low": None, "range_high": None,
               "prediction_type": None, "has_own_mark": None,
               "season_best": self.season_best(a.id, event), "year_best": self.year_best(a.id, event)}
        if p:
            row.update(predicted=p["prediction"], range_low=p["range_low"], range_high=p["range_high"],
                       prediction_type=p["type"], has_own_mark=p["has_own_mark"])
        return row


def sort_key(row: dict):
    """Fastest first: the prediction, else the season best, else the past year's best; nothing last."""
    for k in ("predicted", "season_best", "year_best"):
        if row.get(k) is not None:
            return (0, row[k])
    return (1, row["name"])


def candidates(plan: Planner, event: str, sex: str | None = None) -> list[dict]:
    rows = [plan.candidate(i, event) for i, a in plan.athletes.items()
            if a.active and (sex is None or a.sex == sex)]
    return sorted(rows, key=sort_key)


def entry_rows(db: Session, plan: Planner, entries: list[MeetEntry]) -> list[dict]:
    picks = {}
    if entries:
        for p in db.scalars(select(CoachPick).where(
                CoachPick.athlete_id.in_({e.athlete_id for e in entries}),
                CoachPick.race_date == plan.meet.date)).all():
            picks[(p.athlete_id, p.event)] = p
    out = []
    for e in entries:
        if e.athlete_id not in plan.athletes:
            continue
        row = {"id": e.id, "event": e.event, **plan.candidate(e.athlete_id, e.event)}
        pick = picks.get((e.athlete_id, e.event))
        marks, _ = plan.inputs[e.athlete_id]
        row["pick"] = ({"id": pick.id, "mark": round(pick.mark, 2), "locked": C.pick_locked(pick, marks, plan.today)}
                       if pick else None)
        actual = plan.result(e.athlete_id, e.event)
        row["result"] = actual
        race = plan.result_race(e.athlete_id, e.event)
        row["result_wind"] = race.wind if race else None
        row["pr_gain"] = plan.pr_gain(e.athlete_id, e.event)
        row["pr"] = row["pr_gain"] is not None
        row["error"] = (round(actual - row["predicted"], 2)
                        if actual is not None and row["predicted"] is not None else None)
        row["in_range"] = (row["range_low"] <= actual <= row["range_high"]
                           if actual is not None and row["predicted"] is not None else None)
        out.append(row)
    order = {code: i for i, code in enumerate(EVENTS)}
    return sorted(out, key=lambda r: (order.get(r["event"], 99), r["sex"] != "M", *sort_key(r)))


def legs_of(relay: MeetRelay) -> list[int | None]:
    legs = list(relay.legs or [])[:LEGS]
    return legs + [None] * (LEGS - len(legs))


def relay_row(plan: Planner, relay: MeetRelay) -> dict:
    leg_event = RELAYS[relay.relay]
    legs, total, complete = [], 0.0, True
    for i, aid in enumerate(legs_of(relay)):
        if aid is None or aid not in plan.athletes:
            legs.append(None)
            complete = False
            continue
        c = plan.candidate(aid, leg_event)
        base = c["predicted"] if c["predicted"] is not None else c["season_best"] or c["year_best"]
        est = None if base is None else round(base - (relay.running_start if i > 0 else 0.0), 2)
        if est is None:
            complete = False
        else:
            total += est
        legs.append({**c, "leg_estimate": est, "last_split": plan.last_split(aid, leg_event)})
    return {"id": relay.id, "relay": relay.relay, "leg_event": leg_event, "sex": relay.sex, "squad": relay.squad,
            "running_start": relay.running_start, "legs": legs,
            "estimate": round(total, 2) if complete else None}


def fastest_legs(plan: Planner, relay: MeetRelay, skip: set[int]) -> list[int | None]:
    """The four fastest athletes of the relay's sex by predicted leg time, skipping those in `skip`."""
    leg_event = RELAYS[relay.relay]
    rows = [r for r in candidates(plan, leg_event, relay.sex)
            if r["athlete_id"] not in skip and sort_key(r)[0] == 0]
    picked = [r["athlete_id"] for r in rows[:LEGS]]
    return picked + [None] * (LEGS - len(picked))


def events_by_athlete(entries: list[MeetEntry], relays: list[MeetRelay]) -> dict[int, list[str]]:
    """The events (individual, then relays) each athlete is in at the meet."""
    order = {code: i for i, code in enumerate(EVENTS)}
    out: dict[int, list[str]] = {}
    for e in sorted(entries, key=lambda e: order.get(e.event, 99)):
        out.setdefault(e.athlete_id, []).append(event_name(e.event))
    for r in relays:
        for aid in {a for a in legs_of(r) if a is not None}:
            out.setdefault(aid, []).append(f"{r.relay} {r.squad}")
    return out


def event_limit(db: Session, team_id: int) -> int | None:
    rules = db.get(MeetRules, team_id)
    return EVENT_LIMIT if rules is None else rules.event_limit


def over_limit(plan: Planner, events: dict[int, list[str]], limit: int | None) -> list[dict]:
    """Athletes in more events than the limit, most events first."""
    if limit is None:
        return []
    rows = [{"athlete_id": aid, "name": plan.athletes[aid].name, "events": evs}
            for aid, evs in events.items() if len(evs) > limit and aid in plan.athletes]
    return sorted(rows, key=lambda r: (-len(r["events"]), r["name"]))
