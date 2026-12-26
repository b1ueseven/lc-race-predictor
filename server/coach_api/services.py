"""Shared helpers: team-scoped lookups and live prediction updates."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import coach_inputs as C
from . import predictions as P
from .models import Athlete, Mark, PredictionSnapshot, Workout
from .race_dates import is_estimated
from .seasons import season_for


def get_athlete(db: Session, team_id: int, athlete_id: int) -> Athlete:
    a = db.get(Athlete, athlete_id)
    if a is None or a.team_id != team_id:  # never reveal another team's athletes
        raise HTTPException(404, "Athlete not found.")
    return a


def engine_inputs(db: Session, athlete_id: int):
    marks = db.scalars(select(Mark).where(Mark.athlete_id == athlete_id)).all()
    workouts = db.scalars(select(Workout).where(Workout.athlete_id == athlete_id)).all()
    return (
        [P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed, m.wind, m.season_id, m.id,
                  is_estimated(m.notes)) for m in marks],
        [P.WorkoutIn.from_row(w) for w in workouts],
    )


def predict_athlete(db: Session, athlete: Athlete, as_of: date | None = None,
                    prediction_type: str = "Current Fitness", fatigue: int = 3) -> dict:
    marks, workouts = engine_inputs(db, athlete.id)
    args = (marks, workouts, athlete.sex, as_of or C.today_local(), prediction_type, fatigue)
    return P.add_workout_effects(P.predict_all(*args), *args)


def refresh(db: Session, athlete: Athlete, trigger: str, season_id: int | None = None) -> dict:
    """Recompute after a change and keep a snapshot in the season's history.

    season_id: the season of the mark or workout that changed (default: today's by date).
    """
    today = C.today_local()
    result = predict_athlete(db, athlete, today)
    season_id = season_id or season_for(db, athlete.team_id, today).id
    db.add(PredictionSnapshot(athlete_id=athlete.id, season_id=season_id, as_of=today, trigger=trigger,
                              model_version=P.model_version(), payload=_slim(result)))
    return result


def team_inputs(db: Session, athlete_ids: list[int]):
    """engine_inputs for many athletes in two queries: {athlete_id: (marks, workouts)}."""
    out: dict[int, tuple[list, list]] = {i: ([], []) for i in athlete_ids}
    if not athlete_ids:
        return out
    for m in db.scalars(select(Mark).where(Mark.athlete_id.in_(athlete_ids))).all():
        out[m.athlete_id][0].append(P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed,
                                             m.wind, m.season_id))
    for w in db.scalars(select(Workout).where(Workout.athlete_id.in_(athlete_ids))).all():
        out[w.athlete_id][1].append(P.WorkoutIn.from_row(w))
    return out


def live_summaries(db: Session, athletes: list[Athlete], as_of: date | None = None) -> dict[int, dict]:
    """Each athlete's predictions as of today, in the snapshot's shape, for lists of athletes.

    Worked out fresh, not read from the last snapshot: predictions move with the calendar (days since
    the last race, marks passing a year old), so a snapshot from weeks ago would disagree with the
    athlete's own page. Athletes with nothing logged are left out.
    """
    as_of = as_of or C.today_local()
    inputs = team_inputs(db, [a.id for a in athletes])
    return {a.id: _slim(P.predict_all(*inputs[a.id], a.sex, as_of)) for a in athletes if any(inputs[a.id])}


def refresh_many(db: Session, team_id: int, athlete_ids: list[int], trigger: str) -> None:
    """refresh() for every athlete an import touched, with a handful of queries in all."""
    db.flush()
    athletes = db.scalars(select(Athlete).where(Athlete.team_id == team_id, Athlete.id.in_(athlete_ids))).all()
    if not athletes:
        return
    today = C.today_local()
    season_id = season_for(db, team_id, today).id
    inputs = team_inputs(db, [a.id for a in athletes])
    for a in athletes:
        db.add(PredictionSnapshot(athlete_id=a.id, season_id=season_id, as_of=today, trigger=trigger,
                                  model_version=P.model_version(),
                                  payload=_slim(P.predict_all(*inputs[a.id], a.sex, today))))


def _slim(result: dict) -> dict:
    prof = result.get("profile") or {}
    return {
        "predictions": {p["event"]: [p["prediction"], p["range_low"], p["range_high"]]
                        for p in result["predictions"]},
        "own": [p["event"] for p in result["predictions"] if p["has_own_mark"]],
        "less_certain": [p["event"] for p in result["predictions"] if P.less_certain(p)],
        "limiter": prof.get("limiter"),
        "biggest_gap": prof.get("biggest_gap"),
    }
