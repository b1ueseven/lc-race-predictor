"""The team's track record: how the app's predictions have compared with real results.

Every logged race in an event the app predicts is checked against what the app says going into that
day, using only what was logged for earlier days (coach_inputs.replay, the same numbers as "Prediction
vs Result" on an athlete's page). Graduated and inactive athletes count too, so the record isn't
only the athletes who stayed.

* **Miss**: result minus prediction. Shown in seconds within one event, and as a share of the result
  when events are mixed, since 2 seconds is a lot in a 200 and little in a 1600.
* **In range**: the result landed inside the predicted range, which is built to hold 80% of races.
* **Moments**: how much the app had to go on. "opener" is the first race in the event that season,
  "later" any race after it, and "new" an event not raced in the past year, predicted from others.
* **Groups**: the same races by grade that school year, by boys and girls, and by speed. Speed is thirds of
  the team's races in each event and sex, by predicted time. Never by result: that would put an athlete's bad
  days in the slow group and make it look badly predicted. racepred.validation.by_group is the same test on
  ten high school teams.
* **Compare**: the app against another way of predicting, on the same races only: repeating the
  athlete's best of the past year, race results without the workouts, each coach formula, and the coach's
  locked predictions. Races alone counts only the races where workouts changed the prediction.
* **Saved ahead**: races where the app had stored a prediction before the race day
  (prediction_snapshots). Everything else is today's model looking back. These are listed with the stored
  prediction, not today's.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import coach_inputs as C
from . import predictions as P
from .models import Athlete, CoachFormula, CoachPick, Mark, PredictionSnapshot, Season, Workout
from .seasons import label, school_year

RANGE_PCT = 80      # share of races the predicted range is built to hold
RACES_SHOWN = 25    # races in each list on the page
CACHE_ATHLETES = 2000
MOMENTS = ("later", "opener", "new")
SPEEDS = ("fast", "middle", "slow")
SPEED_RACES = 9     # races in an event and sex before they are split into thirds

# Model replays by athlete, reused until that athlete's marks or workouts change. Only a speed-up:
# a new server starts empty and works them out again.
_cache: OrderedDict[str, dict[date, dict]] = OrderedDict()


def _model_cache(marks: list[P.MarkIn], workouts: list[P.WorkoutIn], sex: str) -> dict[date, dict]:
    key = hashlib.sha256(repr((P.model_version(), sex, marks, workouts)).encode()).hexdigest()
    found = _cache.pop(key, None)
    _cache[key] = found if found is not None else {}
    while len(_cache) > CACHE_ATHLETES:
        _cache.popitem(last=False)
    return _cache[key]


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _estimated(m: Mark) -> bool:
    return (m.notes or "").startswith("Date estimated")


def _moment(m: P.MarkIn, marks: list[P.MarkIn]) -> tuple[str, float | None]:
    """How much the app had to go on, and the athlete's best in the event over the year before."""
    earlier = [x for x in marks if x.kind == "race" and x.venue != "xc" and x.event == m.event and x.date < m.date]
    year = [P._fat(x) for x in earlier if x.date >= m.date - timedelta(days=P.LOOKBACK_DAYS)]
    if not year:
        return "new", None
    return ("later" if any(x.season_id == m.season_id for x in earlier) else "opener"), round(min(year), 2)


def _grade(grad_year: int | None, day: date) -> int | None:
    """Grade in the school year of `day`, or None when it isn't known or isn't high school."""
    grade = 12 - (grad_year - (school_year(day) + 1)) if grad_year else None
    return grade if grade in (9, 10, 11, 12) else None


def _set_speed(races: list[dict]) -> None:
    by = defaultdict(list)
    for r in races:
        by[r["event"], r["sex"]].append(r)
    for rows in by.values():
        if len(rows) >= SPEED_RACES:
            for i, r in enumerate(sorted(rows, key=lambda r: r["predicted"])):
                r["_speed"] = SPEEDS[i * 3 // len(rows)]


def _races_alone(marks: list[P.MarkIn], workouts: list[P.WorkoutIn], sex: str, m: P.MarkIn, predicted: float) -> float | None:
    """The prediction going into a race without any workouts, when workouts changed it."""
    start = m.date - timedelta(days=P.WORKOUT_LOOKBACK_DAYS)
    if not any(start <= w.date < m.date for w in workouts):
        return None
    cache = _model_cache(marks, [], sex)
    if m.date not in cache:
        cache[m.date] = C.model_before(marks, [], sex, m.date)
    alone = cache[m.date].get(m.event)
    return alone["prediction"] if alone and alone["prediction"] != predicted else None


def _load(db: Session, team_id: int):
    athletes = db.scalars(select(Athlete).where(Athlete.team_id == team_id).order_by(Athlete.id)).all()
    mine = select(Athlete.id).where(Athlete.team_id == team_id)
    by: dict[str, dict[int, list]] = {k: defaultdict(list) for k in ("marks", "workouts", "picks")}
    for name, table in (("marks", Mark), ("workouts", Workout), ("picks", CoachPick)):
        for row in db.scalars(select(table).where(table.athlete_id.in_(mine)).order_by(table.id)):
            by[name][row.athlete_id].append(row)
    return athletes, by


def _saved_ahead(db: Session, team_id: int, races: list[dict], marks: dict[int, Mark]) -> None:
    """Give each race the app's prediction stored before its race day, if there was one."""
    mine = select(Athlete.id).where(Athlete.team_id == team_id)
    first = db.scalar(select(func.min(PredictionSnapshot.as_of)).where(PredictionSnapshot.athlete_id.in_(mine)))
    if first is None:
        return
    # An estimated date can't show that a prediction came first.
    wanted = [r for r in races if r["_date"] > first and not r["estimated"]]
    if not wanted:
        return
    snaps = defaultdict(list)
    for s in db.execute(select(PredictionSnapshot.athlete_id, PredictionSnapshot.as_of, PredictionSnapshot.created_at,
                               PredictionSnapshot.payload)
                        .where(PredictionSnapshot.athlete_id.in_({r["athlete_id"] for r in wanted}))
                        .order_by(PredictionSnapshot.id)):
        snaps[s.athlete_id].append(s)
    for r in wanted:
        logged = _utc(marks[r["id"]].created_at)
        ahead = [s for s in snaps[r["athlete_id"]] if s.as_of < r["_date"] and _utc(s.created_at) < logged]
        got = ahead[-1].payload.get("predictions", {}).get(r["event"]) if ahead else None
        if got:
            error = round(r["actual"] - got[0], 2)
            r["_saved"] = {"predicted": got[0], "range_low": got[1], "range_high": got[2], "error": error,
                           "in_range": got[1] <= r["actual"] <= got[2],
                           "miss_pct": round(abs(error) / r["actual"] * 100, 1)}


def _summary(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {"races": 0, "avg_miss": None, "avg_miss_pct": None, "lean": None, "in_range_pct": None}
    return {"races": n,
            "avg_miss": round(sum(abs(r["error"]) for r in rows) / n, 2),
            "avg_miss_pct": round(sum(abs(r["error"]) / r["actual"] for r in rows) / n * 100, 1),
            "lean": round(sum(r["error"] for r in rows) / n, 2),
            "in_range_pct": round(sum(r["in_range"] for r in rows) / n * 100)}


def _compare(event: str, source: str, name: str, pairs: list[tuple[float, float]]) -> dict:
    """pairs: (app error, other error) for races where both had a prediction."""
    n = len(pairs)
    gaps = [abs(app) - abs(other) for app, other in pairs]
    return {"event": event, "source": source, "label": name, "races": n,
            "app_miss": round(sum(abs(a) for a, _ in pairs) / n, 2),
            "other_miss": round(sum(abs(o) for _, o in pairs) / n, 2),
            "app_closer": sum(g < -0.005 for g in gaps), "other_closer": sum(g > 0.005 for g in gaps)}


def _comparisons(rows: list[dict], names: dict[int, str]) -> list[dict]:
    out = []
    for event in P.PREDICTED_EVENTS:
        found: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for r in rows:
            if r["event"] != event:
                continue
            if r["_best"] is not None:
                found["best"].append((r["error"], r["actual"] - r["_best"]))
            if r["_alone"] is not None:
                found["no_workouts"].append((r["error"], r["actual"] - r["_alone"]))
            for f in r["_formulas"]:
                found[f"formula:{f['formula_id']}"].append((r["error"], f["error"]))
            if r["_pick"]:
                found["pick"].append((r["error"], r["_pick"]["error"]))
        labels = {"best": "Past Year's Best", "no_workouts": "Race Results Alone", "pick": "Your Predictions",
                  **{f"formula:{i}": n for i, n in names.items()}}
        order = ["best", "no_workouts", *(f"formula:{i}" for i in names), "pick"]
        out += [_compare(event, k, labels[k], found[k]) for k in order if found[k]]
    return out


def build(db: Session, team_id: int, today: date, season_id: int | None = None, sex: str | None = None,
          event: str | None = None) -> dict:
    athletes, by = _load(db, team_id)
    formulas = db.scalars(select(CoachFormula).where(CoachFormula.team_id == team_id, CoachFormula.active.is_(True))
                          .order_by(CoachFormula.target_event, CoachFormula.id)).all()
    marks_by_id: dict[int, Mark] = {}
    races, unpredicted = [], []
    for a in athletes:
        rows = [m for m in by["marks"][a.id] if m.date <= today]
        marks_by_id.update({m.id: m for m in rows})
        marks = [P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed, m.wind, m.season_id, m.id)
                 for m in rows]
        workouts = [P.WorkoutIn.from_row(w) for w in by["workouts"][a.id]]
        engine = {m.id: m for m in marks}
        checked = set()
        for r in C.replay(marks, workouts, a.sex, None, formulas, by["picks"][a.id],
                          _model_cache(marks, workouts, a.sex)):
            if r["predicted"] is None:
                continue
            m = marks_by_id[r["mark_id"]]
            checked.add(m.id)
            moment, best = _moment(engine[m.id], marks)
            races.append({"id": m.id, "athlete_id": a.id, "name": a.name, "sex": a.sex, "event": m.event,
                          "date": r["date"], "meet": m.meet, "estimated": _estimated(m), "wind": m.wind,
                          "actual": r["actual"], "predicted": r["predicted"], "range_low": r["range_low"],
                          "range_high": r["range_high"], "error": r["error"], "in_range": r["in_range"],
                          "miss_pct": round(abs(r["error"]) / r["actual"] * 100, 1),
                          "_date": m.date, "_season": m.season_id, "_moment": moment, "_best": best,
                          "_formulas": r["formulas"], "_pick": r["pick"], "_saved": None, "_speed": None,
                          "_grade": _grade(a.grad_year, m.date),
                          "_alone": _races_alone(marks, workouts, a.sex, engine[m.id], r["predicted"])})
        unpredicted += [{"event": m.event, "sex": a.sex, "_season": m.season_id} for m in rows
                        if m.kind == "race" and m.venue != "xc" and m.event in P.PREDICTED_EVENTS
                        and m.id not in checked]
    _saved_ahead(db, team_id, races, marks_by_id)
    _set_speed(races)

    with_races = {r["_season"] for r in races}
    seasons = [{"id": s.id, "label": label(s)} for s in db.scalars(
        select(Season).where(Season.team_id == team_id).order_by(Season.start_date.desc())) if s.id in with_races]

    def keep(r: dict, any_event: bool = False) -> bool:
        return ((season_id is None or r["_season"] == season_id) and (sex is None or r["sex"] == sex)
                and (any_event or event is None or r["event"] == event))

    every_event = [r for r in races if keep(r, any_event=True)]
    rows = [r for r in every_event if keep(r)]
    saved = [{**r, **r["_saved"]} for r in rows if r["_saved"]]
    latest = sorted(rows, key=lambda r: (r["_date"], r["id"]), reverse=True)
    biggest = sorted(rows, key=lambda r: abs(r["error"]) / r["actual"], reverse=True)

    def split(key: str, order: tuple) -> list[dict]:
        return [{"group": str(k), **_summary(got)} for k in order if (got := [r for r in rows if r[key] == k])]

    def public(items: list[dict]) -> list[dict]:
        return [{k: v for k, v in r.items() if not k.startswith("_")} for r in items[:RACES_SHOWN]]

    return {
        "range_pct": RANGE_PCT,
        "seasons": seasons,
        "overall": {**_summary(rows), "athletes": len({r["athlete_id"] for r in rows}),
                    "faster_pct": round(sum(r["error"] < 0 for r in rows) / len(rows) * 100) if rows else None},
        # Always every event, so the table still shows the rest when one is chosen.
        "events": [{"event": e, **_summary(got)} for e in P.PREDICTED_EVENTS
                   if (got := [r for r in every_event if r["event"] == e])],
        "moments": [{"moment": k, **_summary(got)} for k in MOMENTS if (got := [r for r in rows if r["_moment"] == k])],
        "groups": {"grade": split("_grade", (9, 10, 11, 12)), "sex": split("sex", ("M", "F")),
                   "speed": split("_speed", SPEEDS)},
        "compare": _comparisons(rows, {f.id: f.name for f in formulas}),
        "saved_ahead": _summary(saved),
        "estimated_dates": sum(r["estimated"] for r in rows),
        "not_predicted": sum(keep(r) for r in unpredicted),
        "races": {"latest": public(latest), "biggest": public(biggest),
                  "saved": public(sorted(saved, key=lambda r: (r["_date"], r["id"]), reverse=True))},
    }
