"""Team seasons: list them, add one ahead of time, and pick the team's current season."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import coach_inputs as C
from .. import seasons as S
from ..db import get_db
from ..models import Mark, PredictionSnapshot, Season, Workout
from ..security import Ctx, current

router = APIRouter(tags=["seasons"])


class NewSeason(BaseModel):
    kind: str
    year: int  # school year it starts in (Aug 1), as in seasons.season_bounds
    make_current: bool = False


class CurrentChoice(BaseModel):
    season_id: int | None = None  # None: automatic, by today's date


def _out(s: Season, races: int) -> dict:
    return {"id": s.id, "name": s.name, "label": S.label(s), "kind": s.kind,
            "start_date": s.start_date, "end_date": s.end_date, "races": races}


@router.get("/seasons")
def list_seasons(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The team's seasons (newest first), which one is current, and seasons that can still be added."""
    today = C.today_local()
    auto = S.season_for(db, ctx.team_id, today)
    chosen = S.chosen_season(db, ctx.team_id)
    db.commit()
    rows = db.scalars(select(Season).where(Season.team_id == ctx.team_id).order_by(Season.start_date.desc())).all()
    counts = dict(db.execute(select(Mark.season_id, func.count()).where(Mark.season_id.in_([r.id for r in rows]))
                             .group_by(Mark.season_id)).all())
    have = {r.name for r in rows}
    return {
        "seasons": [_out(r, counts.get(r.id, 0)) for r in rows],
        "current_season_id": (chosen or auto).id,
        "automatic": chosen is None,
        "automatic_season_id": auto.id,
        "can_add": [c for c in S.addable(today) if c["name"] not in have],
    }


@router.post("/seasons")
def add_season(body: NewSeason, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        season = S.get_or_create(db, ctx.team_id, body.kind, body.year)
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    if body.make_current:
        S.set_current(db, ctx.team_id, season.id)
    db.commit()
    return _out(season, 0)


@router.put("/seasons/current")
def choose_current(body: CurrentChoice, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    if body.season_id is not None:
        season = db.get(Season, body.season_id)
        if season is None or season.team_id != ctx.team_id:
            raise HTTPException(404, "Season not found")
    S.set_current(db, ctx.team_id, body.season_id)
    db.commit()
    return list_seasons(ctx, db)


@router.delete("/seasons/{season_id}")
def delete_season(season_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Remove a season that has nothing in it (e.g. one added by mistake)."""
    season = db.get(Season, season_id)
    if season is None or season.team_id != ctx.team_id:
        raise HTTPException(404, "Season not found")
    for model in (Mark, Workout, PredictionSnapshot):
        if db.scalar(select(func.count()).select_from(model).where(model.season_id == season_id)):
            raise HTTPException(409, "This season has races or workouts in it, so it can't be removed.")
    if S.chosen_season(db, ctx.team_id) is not None and S.chosen_season(db, ctx.team_id).id == season_id:
        S.set_current(db, ctx.team_id, None)
    db.delete(season)
    db.commit()
    return {"deleted": season_id}
