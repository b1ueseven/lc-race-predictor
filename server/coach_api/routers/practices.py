"""Log one workout for many athletes at once.

A practice is not a table of its own. Each athlete's set is an ordinary Workout
row, and the rows logged together share a source of "practice:<id>". The browser
makes the id, so sending the same practice again after a lost connection
replaces it instead of saving it twice. Editing works the same way.
"""

from __future__ import annotations

import re
from datetime import date as Date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import groups
from .. import predictions as P
from ..db import get_db
from ..models import Athlete, Workout
from ..schemas import WorkoutIn
from ..seasons import season_for
from ..security import Ctx, current
from ..services import refresh_many
from .athletes import WORKOUT_TYPES, _check_date

router = APIRouter(prefix="/practices", tags=["practices"])

PREFIX = "practice:"
RECENT = 8  # practices offered to repeat or fix
SHARED = ("workout_type", "description", "rest_min", "timing", "start", "effort", "notes")


class SetIn(BaseModel):
    distance_m: float | None = Field(default=None, gt=0, le=20000)
    rep_times: list[float] = Field(default_factory=list, max_length=40)

    @field_validator("rep_times")
    @classmethod
    def _positive(cls, v):
        if any(t <= 0 for t in v):
            raise ValueError("Rep times must be more than zero.")
        return v


class RunnerIn(BaseModel):
    athlete_id: int
    sets: list[SetIn] = Field(min_length=1, max_length=20)  # one per rep distance


class PracticeIn(BaseModel):
    date: Date
    workout_type: str = Field(min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=200)  # what they ran, e.g. "3x300"
    rest_min: float | None = Field(default=None, ge=0)
    timing: str | None = Field(default=None, max_length=20)
    start: str | None = Field(default=None, max_length=40)
    effort: float | None = Field(default=None, ge=50, le=100)
    notes: str | None = Field(default=None, max_length=2000)
    athletes: list[RunnerIn] = Field(min_length=1, max_length=400)


def _source(practice_id: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{16,32}", practice_id):
        raise HTTPException(422, "That isn't a practice id.")
    return PREFIX + practice_id


def _rows(db: Session, team_id: int, source: str) -> list[Workout]:
    return list(db.scalars(select(Workout).join(Athlete, Athlete.id == Workout.athlete_id)
                           .where(Workout.source == source, Athlete.team_id == team_id)).all())


def _recent(db: Session, team_id: int) -> list[dict]:
    newest = db.execute(select(Workout.source, Workout.date).join(Athlete, Athlete.id == Workout.athlete_id)
                        .where(Athlete.team_id == team_id, Workout.source.startswith(PREFIX))
                        .group_by(Workout.source, Workout.date)
                        .order_by(Workout.date.desc(), Workout.source).limit(RECENT)).all()
    out = {source: None for source, _ in newest}
    rows = db.scalars(select(Workout).join(Athlete, Athlete.id == Workout.athlete_id)
                      .where(Athlete.team_id == team_id, Workout.source.in_(list(out))).order_by(Workout.id)).all()
    for w in rows:
        p = out[w.source]
        if p is None:
            p = out[w.source] = {"id": w.source.removeprefix(PREFIX), "date": w.date.isoformat(),
                                 **{k: getattr(w, k) for k in SHARED}, "sets": []}
        p["sets"].append({"athlete_id": w.athlete_id, "distance_m": w.distance_m, "rep_times": w.rep_times or []})
    return [p for p in out.values() if p]


@router.get("")
def practice_page(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The names to tick and the latest practices. No predictions here, so it opens fast at the track."""
    athletes = db.scalars(select(Athlete).where(Athlete.team_id == ctx.team_id)
                          .order_by(Athlete.last_name, Athlete.first_name)).all()
    found = groups.for_athletes(db, athletes)
    return {
        "athletes": [{"id": a.id, "first_name": a.first_name, "last_name": a.last_name, "name": a.name, "sex": a.sex,
                      "grad_year": a.grad_year, "groups": found[a.id].all, "active": a.active} for a in athletes],
        "workout_types": WORKOUT_TYPES,
        "workout_rules": P.WORKOUT_RULES,
        "recent": _recent(db, ctx.team_id),
    }


@router.put("/{practice_id}")
def save_practice(practice_id: str, body: PracticeIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Save a practice, replacing what was saved under the same id."""
    source = _source(practice_id)
    _check_date(body.date, "workout")
    ids = [r.athlete_id for r in body.athletes]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "An athlete is listed twice.")
    ours = set(db.scalars(select(Athlete.id).where(Athlete.team_id == ctx.team_id, Athlete.id.in_(ids))).all())
    if ours != set(ids):  # never reveal another team's athletes
        raise HTTPException(404, "Athlete not found. Reload the page to get the current roster.")

    before = _rows(db, ctx.team_id, source)
    touched = ours | {w.athlete_id for w in before}
    if before:
        db.execute(delete(Workout).where(Workout.id.in_([w.id for w in before])))
    season = season_for(db, ctx.team_id, body.date)
    shared = body.model_dump(include=set(SHARED))
    for runner in body.athletes:
        for s in runner.sets:
            # WorkoutIn keeps these rows to the same rules as a workout logged on the athlete's page.
            row = WorkoutIn(date=body.date, distance_m=s.distance_m, rep_times=s.rep_times, **shared)
            db.add(Workout(athlete_id=runner.athlete_id, season_id=season.id, entered_by=ctx.coach.id,
                           source=source, **row.model_dump()))
    refresh_many(db, ctx.team_id, sorted(touched), source)
    db.commit()
    return {"id": practice_id, "athletes": len(ids)}


@router.delete("/{practice_id}")
def delete_practice(practice_id: str, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    source = _source(practice_id)
    rows = _rows(db, ctx.team_id, source)
    if not rows:
        raise HTTPException(404, "Workout not found.")
    touched = {w.athlete_id for w in rows}
    db.execute(delete(Workout).where(Workout.id.in_([w.id for w in rows])))
    refresh_many(db, ctx.team_id, sorted(touched), f"practice-delete:{practice_id}")
    db.commit()
    return {"ok": True}
