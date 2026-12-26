"""Roster, athlete profiles, race and workout logging, predictions and season history."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from racepred.models.baseline_400 import InputError

from .. import athlete_import as AI
from .. import coach_inputs as C
from .. import groups
from .. import predictions as P
from .. import progress as PG
from .. import prs as PR
from ..db import get_db
from ..events import EVENTS, KINDS, RELAY_LEGS, VENUES, XC_EVENTS, time_problem
from ..models import Athlete, CoachPick, Mark, Mileage, PredictionSnapshot, Season, Workout
from ..race_dates import is_estimated
from ..schemas import (
    AthleteIn, AthleteOut, AthletePatch, MarkIn, MarkOut, MileageIn, MileageOut, WorkoutIn, WorkoutOut,
)
from ..seasons import chosen_season, label, kind_by_date, school_year, season_for
from ..security import Ctx, current
from .coach import athlete_picks, team_formulas
from ..services import engine_inputs, get_athlete, live_summaries, predict_athlete, refresh

router = APIRouter(tags=["athletes"])


def _out(a: Athlete, g: groups.Group) -> dict:
    return {**AthleteOut.model_validate(a).model_dump(), "event_group": g.primary, "event_group_2": g.second,
            "event_group_picked": g.picked, "event_group_auto": g.auto}

WORKOUT_TYPES = [
    "Special endurance", "Speed endurance", "Acceleration / speed", "Tempo", "Distance intervals",
    "Flying 30 test", "150 time trial", "300 time trial", "Other time trial", "Relay split (practice)",
    "Goal-pace reps (300/400/600)", "1000m rep or time trial", "Repeat 800s", "Other",
]


@router.get("/meta")
def meta():
    return {
        "events": [{"code": c, "name": n, "group": g} for c, (n, _d, g) in EVENTS.items()],
        "venues": VENUES, "kinds": KINDS, "relay_legs": RELAY_LEGS, "xc_events": XC_EVENTS,
        "workout_types": WORKOUT_TYPES, "workout_rules": P.WORKOUT_RULES, "event_groups": groups.GROUPS, "prediction_types": P.PREDICTION_TYPES,
        "predicted_events": P.PREDICTED_EVENTS, "model_version": P.model_version(),
    }


def _default_season(db: Session, team_id: int, athlete_id: int | None = None) -> Season:
    """The season to open on: the one a coach picked as current; if none was picked (automatic),
    the athlete's latest race's season, else the season today falls in."""
    chosen = chosen_season(db, team_id)
    if chosen is not None:
        return chosen
    if athlete_id is not None:
        latest = db.scalars(select(Mark).where(Mark.athlete_id == athlete_id)
                            .order_by(Mark.date.desc(), Mark.id.desc()).limit(1)).first()
        if latest is not None:
            return db.get(Season, latest.season_id)
    return season_for(db, team_id, C.today_local())


def _season(s: Season) -> dict:
    return {"id": s.id, "name": s.name, "label": label(s), "kind": s.kind,
            "start_date": s.start_date, "end_date": s.end_date}


# ---- roster ---------------------------------------------------------------

@router.get("/athletes")
def list_athletes(include_inactive: bool = False, season_id: int | None = None, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    q = select(Athlete).where(Athlete.team_id == ctx.team_id)
    if not include_inactive:
        q = q.where(Athlete.active.is_(True))
    athletes = db.scalars(q.order_by(Athlete.last_name, Athlete.first_name)).all()
    snaps = live_summaries(db, athletes)
    season = db.get(Season, season_id) if season_id else _default_season(db, ctx.team_id)
    if season is None or season.team_id != ctx.team_id:
        raise HTTPException(404, "Season not found")
    db.commit()
    by_athlete: dict[int, list[Mark]] = {}
    rows = db.scalars(select(Mark).where(Mark.season_id == season.id, Mark.kind == "race")).all()
    for m in rows:
        by_athlete.setdefault(m.athlete_id, []).append(m)
    found = groups.for_athletes(db, athletes)
    return [{**_out(a, found[a.id]), "summary": snaps.get(a.id),
             "season_bests": P.season_bests(by_athlete.get(a.id, []))} for a in athletes]


@router.post("/athletes", response_model=AthleteOut)
def create_athlete(body: AthleteIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = Athlete(team_id=ctx.team_id, **body.model_dump(exclude={"event_group_2"}))
    db.add(a)
    db.flush()
    groups.set_second(db, a.id, body.event_group_2)
    db.commit()
    return _out(a, groups.for_athlete(db, a))


@router.get("/athletes/{athlete_id}")
def get_profile(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    counts: dict[int, int] = {}
    marks = db.scalars(select(Mark).where(Mark.athlete_id == a.id)).all()
    for m in marks:
        counts[m.season_id] = counts.get(m.season_id, 0) + 1
    new_prs = PR.new_prs(marks, C.today_local())
    current = _default_season(db, ctx.team_id, a.id)
    db.commit()
    # Every season the team has (so a newly added one can be picked), with this athlete's race count.
    seasons = db.scalars(select(Season).where(Season.team_id == ctx.team_id).order_by(Season.start_date.desc())).all()
    return {
        "athlete": _out(a, groups.for_athlete(db, a)),
        "seasons": [{**_season(s), "races": counts.get(s.id, 0)} for s in seasons],
        "current_season_id": current.id,
        "new_prs": new_prs,
    }


@router.patch("/athletes/{athlete_id}", response_model=AthleteOut)
def update_athlete(athlete_id: int, body: AthletePatch, ctx: Ctx = Depends(current),
                   db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    changes = body.model_dump(exclude_unset=True)
    if "event_group_2" in changes:
        groups.set_second(db, a.id, changes.pop("event_group_2"))
    for k, v in changes.items():
        setattr(a, k, v)
    if "sex" in changes:
        refresh(db, a, "athlete:sex")
    db.commit()
    return _out(a, groups.for_athlete(db, a))


@router.delete("/athletes/{athlete_id}")
def delete_athlete(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Permanently delete an athlete and everything logged for them."""
    a = get_athlete(db, ctx.team_id, athlete_id)
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/athletes/{athlete_id}/export")
def export_athlete(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Everything stored about one athlete (for a family's records request)."""
    a = get_athlete(db, ctx.team_id, athlete_id)
    marks = db.scalars(select(Mark).where(Mark.athlete_id == a.id).order_by(Mark.date)).all()
    workouts = db.scalars(select(Workout).where(Workout.athlete_id == a.id).order_by(Workout.date)).all()
    miles = db.scalars(select(Mileage).where(Mileage.athlete_id == a.id).order_by(Mileage.week_start)).all()
    snaps = db.scalars(select(PredictionSnapshot).where(PredictionSnapshot.athlete_id == a.id)).all()
    picks = db.scalars(select(CoachPick).where(CoachPick.athlete_id == a.id).order_by(CoachPick.race_date)).all()
    return {
        "athlete": _out(a, groups.for_athlete(db, a)),
        "marks": [MarkOut.model_validate(m).model_dump(mode="json") for m in marks],
        "workouts": [WorkoutOut.model_validate(w).model_dump(mode="json") for w in workouts],
        "mileage": [MileageOut.model_validate(m).model_dump(mode="json") for m in miles],
        "prediction_snapshots": [{"as_of": s.as_of.isoformat(), "trigger": s.trigger,
                                  "model_version": s.model_version, "payload": s.payload} for s in snaps],
        "coach_picks": [{"event": p.event, "race_date": p.race_date.isoformat(), "mark": p.mark, "meet": p.meet,
                         "notes": p.notes, "created_at": p.created_at.isoformat() if p.created_at else None}
                        for p in picks],
    }


# ---- predictions and history ----------------------------------------------

@router.get("/athletes/{athlete_id}/predictions")
def get_predictions(athlete_id: int, as_of: date | None = None, prediction_type: str = "Current Fitness",
                    fatigue: int = 3, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    if not 1 <= fatigue <= 5:
        raise HTTPException(422, "Fatigue must be between 1 and 5.")
    try:
        return predict_athlete(db, a, as_of, prediction_type, fatigue)
    except InputError as err:
        raise HTTPException(422, str(err)) from err


@router.get("/athletes/{athlete_id}/races")
def get_all_races(athlete_id: int, year: int | None = None, latest: bool = False, ctx: Ctx = Depends(current),
                  db: Session = Depends(get_db)):
    """Races grouped by season (newest season first), with each season's bests.

    With ``year``, only races dated in that calendar year are returned, so History can load one year at a time.
    ``latest=true`` means the newest year with races. ``years`` always lists every year with races (newest first) and how many, so the page can offer "More".
    A season that crosses New Year (indoor) shows up under both years; its bests still cover the whole season.
    """
    a = get_athlete(db, ctx.team_id, athlete_id)
    counts: dict[int, int] = {}
    for d in db.scalars(select(Mark.date).where(Mark.athlete_id == a.id)):
        counts[d.year] = counts.get(d.year, 0) + 1
    if latest:
        year = max(counts) if counts else None
        if year is None:
            return {"year": None, "years": [], "seasons": []}
    q = select(Mark).where(Mark.athlete_id == a.id)
    if year is not None:
        q = q.where(Mark.date >= date(year, 1, 1), Mark.date <= date(year, 12, 31))
    marks = db.scalars(q.order_by(Mark.date.desc(), Mark.id.desc())).all()
    by_season: dict[int, list[Mark]] = {}
    for m in marks:
        by_season.setdefault(m.season_id, []).append(m)
    seasons = db.scalars(select(Season).where(Season.id.in_(list(by_season)))
                         .order_by(Season.start_date.desc())).all() if by_season else []
    whole: dict[int, list[Mark]] = by_season
    if year is not None and by_season:  # bests over the whole season, not just this year's part of it
        whole = {}
        for m in db.scalars(select(Mark).where(Mark.athlete_id == a.id, Mark.season_id.in_(list(by_season)))):
            whole.setdefault(m.season_id, []).append(m)
    prs = PR.pr_races(db.scalars(select(Mark).where(Mark.athlete_id == a.id, Mark.kind == "race")).all())
    return {"year": year, "years": [{"year": y, "races": counts[y]} for y in sorted(counts, reverse=True)],
            "seasons": [{**_season(s),
                         "marks": [{**MarkOut.model_validate(m).model_dump(mode="json"), "pr": prs.get(m.id)}
                                   for m in by_season[s.id]],
                         "season_bests": P.season_bests(whole[s.id])}
                        for s in seasons if s.team_id == ctx.team_id]}


@router.get("/athletes/{athlete_id}/progress")
def get_progress(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Progress charts: every race per event across seasons, season bests, and the model's range over time."""
    a = get_athlete(db, ctx.team_id, athlete_id)
    rows = db.scalars(select(Mark).where(Mark.athlete_id == a.id)).all()
    seasons = db.scalars(select(Season).where(Season.team_id == ctx.team_id)).all()
    marks, workouts = engine_inputs(db, a.id)
    return PG.build(rows, marks, workouts, a.sex, {s.id: (label(s), s.kind, s.start_date) for s in seasons}, C.today_local())


@router.get("/athletes/{athlete_id}/history")
def get_history(athlete_id: int, season_id: int | None = None, ctx: Ctx = Depends(current),
                db: Session = Depends(get_db)):
    """One season: marks, workouts, mileage, season bests, prediction-before-each-race and snapshots."""
    a = get_athlete(db, ctx.team_id, athlete_id)
    season = db.get(Season, season_id) if season_id else _default_season(db, ctx.team_id, a.id)
    if season is None or season.team_id != ctx.team_id:
        raise HTTPException(404, "Season not found.")
    db.commit()
    marks = db.scalars(select(Mark).where(Mark.athlete_id == a.id, Mark.season_id == season.id)
                       .order_by(Mark.date.desc(), Mark.id.desc())).all()
    workouts = db.scalars(select(Workout).where(Workout.athlete_id == a.id, Workout.season_id == season.id)
                          .order_by(Workout.date.desc(), Workout.id.desc())).all()
    miles = [w for w in db.scalars(select(Mileage).where(Mileage.athlete_id == a.id)
                                   .order_by(Mileage.week_start.desc()))
             if kind_by_date(w.week_start) == season.kind and school_year(w.week_start) == school_year(season.start_date)]
    snaps = db.scalars(select(PredictionSnapshot).where(PredictionSnapshot.athlete_id == a.id,
                                                        PredictionSnapshot.season_id == season.id)
                       .order_by(PredictionSnapshot.id)).all()
    all_marks, all_workouts = engine_inputs(db, a.id)
    season_marks = [m for m in all_marks if m.season_id == season.id]
    formulas = team_formulas(db, ctx.team_id)
    timeline = C.replay(all_marks, all_workouts, a.sex, season.id, formulas, athlete_picks(db, a.id))
    guessed = {m.id for m in marks if is_estimated(m.notes)}
    timeline = [{**t, "estimated": t["mark_id"] in guessed} for t in timeline]
    return {
        "season": _season(season),
        "marks": [MarkOut.model_validate(m).model_dump(mode="json") for m in marks],
        "workouts": [WorkoutOut.model_validate(w).model_dump(mode="json") for w in workouts],
        "mileage": [MileageOut.model_validate(m).model_dump(mode="json") for m in miles],
        "season_bests": P.season_bests(season_marks),
        "timeline": timeline,
        "accuracy": C.accuracy(timeline, formulas),
        "snapshots": [{"created_at": s.created_at.isoformat(), "as_of": s.as_of.isoformat(),
                       "trigger": s.trigger, "model_version": s.model_version, **s.payload} for s in snaps],
    }


# ---- marks ------------------------------------------------------------------

def _validate_mark(body: MarkIn) -> None:
    try:
        body.check()
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    if body.venue == "xc" and body.event not in XC_EVENTS:
        raise HTTPException(422, f"Cross country races must be one of {', '.join(XC_EVENTS)}.")
    problem = time_problem(body.event, body.mark, body.kind == "relay_split")
    if problem:
        raise HTTPException(422, problem)
    _check_date(body.date, "race")


def _check_date(d: date, what: str) -> None:
    """A slip in the year would put it in a season of its own. One day's grace covers time zones ahead of the team's."""
    if d > C.today_local() + timedelta(days=1):
        raise HTTPException(422, f"That date is in the future. Log the {what} once it has happened.")
    if d.year < 2000:
        raise HTTPException(422, "Check the year in the date.")


@router.post("/athletes/{athlete_id}/marks")
def add_mark(athlete_id: int, body: MarkIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    _validate_mark(body)
    season = season_for(db, ctx.team_id, body.date, body.venue)
    m = Mark(athlete_id=a.id, season_id=season.id, entered_by=ctx.coach.id, source="manual",
             **body.model_dump())
    db.add(m)
    db.flush()
    result = refresh(db, a, f"mark:{m.id}", m.season_id)
    pr = PR.pr_races(db.scalars(select(Mark).where(Mark.athlete_id == a.id)).all()).get(m.id)
    db.commit()
    return {"mark": {**MarkOut.model_validate(m).model_dump(mode="json"), "pr": pr}, "predictions": result}


def _own_mark(db: Session, ctx: Ctx, mark_id: int) -> tuple[Mark, Athlete]:
    m = db.get(Mark, mark_id)
    if m is None:
        raise HTTPException(404, "Race not found.")
    return m, get_athlete(db, ctx.team_id, m.athlete_id)


@router.put("/marks/{mark_id}")
def update_mark(mark_id: int, body: MarkIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m, a = _own_mark(db, ctx, mark_id)
    _validate_mark(body)
    moved = body.date != m.date
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    if moved and is_estimated(m.notes):
        m.notes = None  # a coach's date is the real one
    m.season_id = season_for(db, ctx.team_id, body.date, body.venue).id
    result = refresh(db, a, f"mark-edit:{m.id}", m.season_id)
    db.commit()
    return {"mark": MarkOut.model_validate(m).model_dump(mode="json"), "predictions": result}


@router.delete("/marks/{mark_id}")
def delete_mark(mark_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m, a = _own_mark(db, ctx, mark_id)
    season_id = m.season_id
    db.delete(m)
    db.flush()
    result = refresh(db, a, f"mark-delete:{mark_id}", season_id)
    db.commit()
    return {"ok": True, "predictions": result}


# ---- workouts and mileage (optional) ---------------------------------------

@router.post("/athletes/{athlete_id}/workouts")
def add_workout(athlete_id: int, body: WorkoutIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    _check_date(body.date, "workout")
    season = season_for(db, ctx.team_id, body.date)
    w = Workout(athlete_id=a.id, season_id=season.id, entered_by=ctx.coach.id, **body.model_dump())
    db.add(w)
    db.flush()
    result = refresh(db, a, f"workout:{w.id}", w.season_id)
    db.commit()
    return {"workout": WorkoutOut.model_validate(w).model_dump(mode="json"), "predictions": result}


@router.delete("/workouts/{workout_id}")
def delete_workout(workout_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    w = db.get(Workout, workout_id)
    if w is None:
        raise HTTPException(404, "Workout not found.")
    a = get_athlete(db, ctx.team_id, w.athlete_id)
    season_id = w.season_id
    db.delete(w)
    db.flush()
    result = refresh(db, a, f"workout-delete:{workout_id}", season_id)
    db.commit()
    return {"ok": True, "predictions": result}


@router.put("/athletes/{athlete_id}/mileage", response_model=MileageOut)
def set_mileage(athlete_id: int, body: MileageIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    row = db.scalar(select(Mileage).where(Mileage.athlete_id == a.id, Mileage.week_start == body.week_start))
    if row is None:
        row = Mileage(athlete_id=a.id, **body.model_dump())
        db.add(row)
    else:
        for k, v in body.model_dump().items():
            setattr(row, k, v)
    db.commit()
    return row


# ---- one athlete's race history, pasted ---------------------------------------

class HistoryPaste(BaseModel):
    text: str = Field(max_length=AI.MAX_CHARS)
    skip_lines: list[int] = []  # lines of the paste the coach unticked in the preview


@router.post("/athletes/{athlete_id}/import/preview")
def import_history_preview(athlete_id: int, body: HistoryPaste, ctx: Ctx = Depends(current),
                           db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    try:
        p = AI.plan(db, a, body.text, C.today_local())
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    db.rollback()  # preview only: drop any season rows it created
    return AI.public(p)


@router.post("/athletes/{athlete_id}/import/commit")
def import_history_commit(athlete_id: int, body: HistoryPaste, ctx: Ctx = Depends(current),
                          db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    try:
        result = AI.save(db, a, ctx.coach.id, body.text, C.today_local(), set(body.skip_lines))
    except ValueError as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    predictions = refresh(db, a, "import:athlete")
    db.commit()
    return {**result, "predictions": predictions}
