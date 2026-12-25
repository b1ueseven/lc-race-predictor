"""Keep the models learning from every included team, with nothing for anyone to do.

Once a night the scheduler (vercel.json) calls run(). If any included team's races or workouts changed, it
refits with racepred.learning, which keeps only the pieces that pass its accuracy check, and saves the
result in model_updates. Every server then picks up the newest row (load) and predictions use it.

It always starts over from the season-page sums plus what is in the database now, so a team that opts out,
or an athlete who is deleted, is gone from the models after the next run. A deleted team is different: keep_team
adds its influence to kept_totals first, and every run counts those totals too.

A row counts only for the season pages and method it was made with (learning.base_id): after a release that
changes those, the shipped weights are used until the next run.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from racepred import learning
from racepred.models import live
from racepred.validation.hs_seasons import usable

from . import db as dbmod
from . import predictions as P
from .models import Athlete, KeptTotals, Mark, ModelUpdate, Team, Workout

log = logging.getLogger("coach_api")
AGAIN_AFTER = timedelta(hours=20)  # a call sooner than this after the last check does nothing
LOOK_EVERY = 300.0                 # seconds between a server's looks for newer weights
KEEP = 30                          # updates kept
_looked: float | None = None


def _utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _latest(db: Session) -> ModelUpdate | None:
    return db.scalars(select(ModelUpdate).where(ModelUpdate.base == learning.base_id())
                      .order_by(ModelUpdate.id.desc()).limit(1)).first()


def gather(db: Session):
    """(athlete -> races, athlete -> (team, sex), athlete -> workouts) for the teams that haven't opted out.

    Races as on the season pages: no relay legs or indoor races, and only events and times the fits can use.
    """
    teams = select(Team.id).where(Team.share_for_models.is_(True))
    info = {a: (str(t), sex) for a, t, sex in db.execute(
        select(Athlete.id, Athlete.team_id, Athlete.sex).where(Athlete.team_id.in_(teams))) if sex in ("M", "F")}
    mine = select(Athlete.id).where(Athlete.team_id.in_(teams))
    hist: dict[int, list] = defaultdict(list)
    q = select(Mark).where(Mark.athlete_id.in_(mine), Mark.kind == "race", Mark.venue != "indoor")
    for m in db.scalars(q.order_by(Mark.date, Mark.id)):
        if m.athlete_id in info and usable(("xc:" if m.venue == "xc" else "") + m.event, m.mark):
            x = P.MarkIn(m.date, m.event, m.mark, venue=m.venue, hand_timed=m.hand_timed, wind=m.wind)
            x.converted = False
            hist[m.athlete_id].append(x)
    workouts: dict[int, list] = defaultdict(list)
    for w in db.scalars(select(Workout).where(Workout.athlete_id.in_(mine)).order_by(Workout.date, Workout.id)):
        if w.athlete_id in info and w.rep_times:
            workouts[w.athlete_id].append(P.WorkoutIn.from_row(w))
    return dict(hist), {a: info[a] for a in info if a in hist}, dict(workouts)


def _general(marks, workouts, sex: str, day: date) -> dict[str, float]:
    res = P.predict_all(marks, workouts, sex, day, hs_adjust=False)
    return {p["event"]: p["prediction"] for p in res["predictions"]}


def run(db: Session, now: datetime | None = None) -> bool:
    """Check for new results and refit if there are any. True when new weights were saved."""
    now = now or datetime.now(timezone.utc)
    last = _latest(db)
    if last is not None and now - _utc(last.checked_at) < AGAIN_AFTER:
        return False
    kept = db.scalar(select(KeptTotals.totals).where(KeptTotals.version == learning.KEPT_VERSION))
    hist, info, workouts = gather(db)
    data = hashlib.sha256(repr((P.MODEL_VERSION, sorted(info.items()), sorted(hist.items()),
                                sorted(workouts.items()), kept)).encode()).hexdigest()
    if last is not None and last.data == data:
        last.checked_at = now
        db.commit()
        return False
    got = learning.learn(hist, info, workouts, _general, kept)
    db.add(ModelUpdate(base=learning.base_id(), data=data, weights=got.weights, report=got.report,
                       created_at=now, checked_at=now))
    db.flush()
    keep = select(ModelUpdate.id).order_by(ModelUpdate.id.desc()).limit(KEEP)
    db.execute(delete(ModelUpdate).where(ModelUpdate.id.not_in(list(db.scalars(keep)))))
    db.commit()
    load(db)
    return True


def keep_team(db: Session, team_id: int) -> None:
    """Before a team is deleted: add its influence on the models to the kept totals. The caller commits.

    A team that opted out isn't in the models, so nothing of it is kept.
    """
    if not db.scalar(select(Team.share_for_models).where(Team.id == team_id)):
        return
    row = db.scalar(select(KeptTotals).where(KeptTotals.version == learning.KEPT_VERSION).with_for_update())
    last = _latest(db)
    totals = learning.keep(row.totals if row else None, str(team_id), *gather(db), _general, last.weights if last else None)
    if not totals:
        return
    if row is None:
        db.add(KeptTotals(version=learning.KEPT_VERSION, totals=totals))
    else:
        row.totals = totals
    db.flush()


def load(db: Session) -> None:
    row = _latest(db)
    live.use(row.weights if row else None, _utc(row.created_at).date().isoformat() if row else None)


def look() -> None:
    """Pick up newer weights now and then. Whatever goes wrong, predictions carry on with what they have."""
    global _looked
    now = time.monotonic()
    if _looked is not None and now - _looked < LOOK_EVERY:
        return
    _looked = now
    try:
        with dbmod.SessionLocal() as db:
            load(db)
    except Exception:
        log.exception("Couldn't load the learned model weights")


def status(db: Session) -> dict:
    """For Team Settings: when the models last learned and how close workouts are to counting. No team data."""
    row = _latest(db)
    if row is None:
        return {"checked_at": None, "updated_at": None, "races": 0, "workouts": {}}
    return {"checked_at": _utc(row.checked_at).isoformat(), "updated_at": _utc(row.created_at).isoformat(),
            "races": row.report["races"],
            "workouts": {e: {"races": w["races"], "needed": w["needed"], "used": w["used"]}
                         for e, w in row.report["workouts"].items()}}
