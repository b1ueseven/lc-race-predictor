"""The coach's own numbers: team formulas and locked picks (see coach_inputs.py).

Shown beside the app's model; nothing here changes the population models.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import coach_inputs as C
from ..db import get_db
from ..models import Coach, CoachFormula, CoachPick, utcnow
from ..schemas import FormulaIn, FormulaOut, PickIn
from ..seasons import current_season, label
from ..security import Ctx, current
from ..services import engine_inputs, get_athlete

router = APIRouter(tags=["coach"])


# ---- formulas (team settings) -------------------------------------------------

def _formula_out(f: CoachFormula) -> dict:
    return {**FormulaOut.model_validate(f).model_dump(), "formula": C.describe(f)}


def _default_name(body: FormulaIn) -> str:
    from ..events import event_name
    return f"{event_name(body.target_event)} from {event_name(body.source_event)} {C.SOURCE_MARKS[body.source_mark]}"


def team_formulas(db: Session, team_id: int) -> list[CoachFormula]:
    return db.scalars(select(CoachFormula).where(CoachFormula.team_id == team_id)
                      .order_by(CoachFormula.target_event, CoachFormula.id)).all()


@router.get("/formulas")
def list_formulas(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    return [_formula_out(f) for f in team_formulas(db, ctx.team_id)]


@router.post("/formulas")
def create_formula(body: FormulaIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    data = body.model_dump()
    data["name"] = data["name"].strip() or _default_name(body)
    f = CoachFormula(team_id=ctx.team_id, created_by=ctx.coach.id, **data)
    db.add(f)
    db.commit()
    return _formula_out(f)


def _own_formula(db: Session, ctx: Ctx, formula_id: int) -> CoachFormula:
    f = db.get(CoachFormula, formula_id)
    if f is None or f.team_id != ctx.team_id:
        raise HTTPException(404, "Formula not found.")
    return f


@router.put("/formulas/{formula_id}")
def update_formula(formula_id: int, body: FormulaIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    f = _own_formula(db, ctx, formula_id)
    data = body.model_dump()
    data["name"] = data["name"].strip() or _default_name(body)
    for k, v in data.items():
        setattr(f, k, v)
    f.updated_at = utcnow()
    db.commit()
    return _formula_out(f)


@router.delete("/formulas/{formula_id}")
def delete_formula(formula_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    db.delete(_own_formula(db, ctx, formula_id))
    db.commit()
    return {"ok": True}


# ---- picks (per athlete) --------------------------------------------------------

def _pick_out(db: Session, p: CoachPick, marks) -> dict:
    coach = db.get(Coach, p.entered_by) if p.entered_by else None
    result = C.pick_result(p, marks)
    actual = round(C.P._fat(result), 2) if result else None
    return {"id": p.id, "event": p.event, "race_date": p.race_date.isoformat(), "mark": round(p.mark, 2),
            "meet": p.meet, "notes": p.notes, "entered_by": coach.name if coach else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            "locked": C.pick_locked(p, marks), "result": actual, "result_wind": result.wind if result else None,
            "error": round(actual - p.mark, 2) if actual is not None else None}


def athlete_picks(db: Session, athlete_id: int) -> list[CoachPick]:
    return db.scalars(select(CoachPick).where(CoachPick.athlete_id == athlete_id)
                      .order_by(CoachPick.race_date.desc(), CoachPick.event)).all()


@router.get("/athletes/{athlete_id}/coach")
def coach_view(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Today's coach formula numbers for this athlete, and every pick made for them."""
    a = get_athlete(db, ctx.team_id, athlete_id)
    marks, _ = engine_inputs(db, a.id)
    today = C.today_local()
    season = current_season(db, ctx.team_id, today)
    db.commit()
    formulas = [C.apply_formula(f, marks, today, season.id, inclusive=True)
                for f in team_formulas(db, ctx.team_id) if C.applies(f, a.sex)]
    return {"today": today.isoformat(), "season": label(season), "formulas": formulas,
            "picks": [_pick_out(db, p, marks) for p in athlete_picks(db, a.id)]}


@router.post("/athletes/{athlete_id}/picks")
def create_pick(athlete_id: int, body: PickIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    marks, _ = engine_inputs(db, a.id)
    if body.race_date < C.today_local():
        raise HTTPException(422, "Predictions are for upcoming races. That race day has passed.")
    if db.scalar(select(CoachPick).where(CoachPick.athlete_id == a.id, CoachPick.event == body.event,
                                         CoachPick.race_date == body.race_date)):
        raise HTTPException(409, "There is already a prediction for this event on that day. Change that one instead.")
    p = CoachPick(athlete_id=a.id, entered_by=ctx.coach.id, **body.model_dump())
    if C.pick_locked(p, marks):
        raise HTTPException(422, "A result in this event on that day is already logged, so the prediction would be locked.")
    db.add(p)
    db.commit()
    return _pick_out(db, p, marks)


def _own_pick(db: Session, ctx: Ctx, pick_id: int):
    p = db.get(CoachPick, pick_id)
    if p is None:
        raise HTTPException(404, "Prediction not found.")
    a = get_athlete(db, ctx.team_id, p.athlete_id)
    marks, _ = engine_inputs(db, a.id)
    if C.pick_locked(p, marks):
        raise HTTPException(409, "This prediction is locked: the race has happened.")
    return p, a, marks


@router.put("/picks/{pick_id}")
def update_pick(pick_id: int, body: PickIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    p, a, marks = _own_pick(db, ctx, pick_id)
    if body.race_date < C.today_local():
        raise HTTPException(422, "Predictions are for upcoming races. That race day has passed.")
    clash = db.scalar(select(CoachPick).where(CoachPick.athlete_id == a.id, CoachPick.event == body.event,
                                              CoachPick.race_date == body.race_date, CoachPick.id != p.id))
    if clash:
        raise HTTPException(409, "There is already a prediction for this event on that day.")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    if C.pick_locked(p, marks):
        raise HTTPException(422, "A result in this event on that day is already logged, so the prediction would be locked.")
    p.entered_by = ctx.coach.id
    p.updated_at = utcnow()
    db.commit()
    return _pick_out(db, p, marks)


@router.delete("/picks/{pick_id}")
def delete_pick(pick_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    p, _a, _m = _own_pick(db, ctx, pick_id)
    db.delete(p)
    db.commit()
    return {"ok": True}
