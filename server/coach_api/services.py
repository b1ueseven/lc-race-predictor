"""Shared helpers: team-scoped lookups and live prediction updates."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import predictions as P
from .models import Athlete, Mark, PredictionSnapshot, Workout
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
        [P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed, m.wind, m.season_id, m.id)
         for m in marks],
        [P.WorkoutIn(w.date, w.workout_type, w.distance_m, list(w.rep_times or []), w.fatigue)
         for w in workouts],
    )


def predict_athlete(db: Session, athlete: Athlete, as_of: date | None = None,
                    prediction_type: str = "Current Fitness", fatigue: int = 3) -> dict:
    marks, workouts = engine_inputs(db, athlete.id)
    return P.predict_all(marks, workouts, athlete.sex, as_of or date.today(), prediction_type, fatigue)


def refresh(db: Session, athlete: Athlete, trigger: str, season_id: int | None = None) -> dict:
    """Recompute after a change and keep a snapshot in the season's history.

    season_id: the season of the mark or workout that changed (default: today's by date).
    """
    today = date.today()
    result = predict_athlete(db, athlete, today)
    season_id = season_id or season_for(db, athlete.team_id, today).id
    db.add(PredictionSnapshot(athlete_id=athlete.id, season_id=season_id, as_of=today, trigger=trigger,
                              model_version=P.MODEL_VERSION, payload=_slim(result)))
    return result


def _slim(result: dict) -> dict:
    prof = result.get("profile") or {}
    return {
        "predictions": {p["event"]: [p["prediction"], p["range_low"], p["range_high"]]
                        for p in result["predictions"]},
        "own": [p["event"] for p in result["predictions"] if p["has_own_mark"]],
        "limiter": prof.get("limiter"),
        "biggest_gap": prof.get("biggest_gap"),
    }
