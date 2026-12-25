"""De-identified data from every team, for fitting and testing the models.

Coaches only ever see their own team's roster. Model training, though,
uses every contributing team's marks and workouts so the models get more
accurate over time. Rows here carry no names, team athlete IDs, notes,
meet names or team names: each athlete and team gets a stable pseudonymous
key (an HMAC of the database id with TRAINING_KEY), and grad year is kept
because age matters to the models. The team key lets a model be tested on
schools it never learned from.

Get it from Team Settings as the model owner (MODEL_OWNER_EMAIL,
routers/training.py), or run:
    python -m coach_api.training --out data/training   (writes marks.csv, workouts.csv)

racepred.validation.update_models refits the models with it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import io
import os
import zipfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Athlete, Mark, Team, Workout
from .security import Ctx

MARK_COLS = ["team_key", "athlete_key", "sex", "grad_year", "date", "event", "mark", "kind", "venue", "hand_timed", "wind",
             "source"]
WORKOUT_COLS = ["team_key", "athlete_key", "sex", "grad_year", "date", "workout_type", "distance_m", "rep_times",
                "rest_min", "timing", "start", "fatigue", "effort"]


def _key(athlete_id: int, secret: str) -> str:
    return hmac.new(secret.encode(), str(athlete_id).encode(), hashlib.sha256).hexdigest()[:16]


def _team_key(team_id: int, secret: str) -> str:
    return hmac.new(secret.encode(), f"team:{team_id}".encode(), hashlib.sha256).hexdigest()[:16]


def is_model_owner(ctx: Ctx) -> bool:
    return bool(settings.model_owner_email) and not ctx.demo and ctx.is_head and not ctx.temporary_password \
        and ctx.coach.email.lower() == settings.model_owner_email


def _athletes(db: Session) -> dict[int, Athlete]:
    teams = select(Team.id).where(Team.share_for_models.is_(True))
    return {a.id: a for a in db.scalars(select(Athlete).where(Athlete.team_id.in_(teams))).all()}


def mark_rows(db: Session, secret: str):
    athletes = _athletes(db)
    for m in db.scalars(select(Mark).where(Mark.athlete_id.in_(list(athletes))).order_by(Mark.date)).all():
        a = athletes[m.athlete_id]
        yield {"team_key": _team_key(a.team_id, secret), "athlete_key": _key(a.id, secret), "sex": a.sex, "grad_year": a.grad_year,
               "date": m.date.isoformat(), "event": m.event, "mark": m.mark, "kind": m.kind, "venue": m.venue,
               "hand_timed": int(m.hand_timed), "wind": m.wind, "source": m.source.split(":")[0]}


def workout_rows(db: Session, secret: str):
    athletes = _athletes(db)
    for w in db.scalars(select(Workout).where(Workout.athlete_id.in_(list(athletes))).order_by(Workout.date)).all():
        a = athletes[w.athlete_id]
        yield {"team_key": _team_key(a.team_id, secret), "athlete_key": _key(a.id, secret), "sex": a.sex, "grad_year": a.grad_year,
               "date": w.date.isoformat(), "workout_type": w.workout_type, "distance_m": w.distance_m,
               "rep_times": ";".join(f"{t:g}" for t in w.rep_times or []), "rest_min": w.rest_min,
               "timing": w.timing, "start": w.start, "fatigue": w.fatigue, "effort": w.effort}


def _files(db: Session, secret: str):
    """(name, CSV text, rows) for each file in the export."""
    for name, cols, rows in (("marks", MARK_COLS, mark_rows(db, secret)),
                             ("workouts", WORKOUT_COLS, workout_rows(db, secret))):
        f, n = io.StringIO(newline=""), 0
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)
            n += 1
        yield name, f.getvalue(), n


def export(db: Session, out: Path, secret: str) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, text, n in _files(db, secret):
        (out / f"{name}.csv").write_text(text, newline="")
        counts[name] = n
    return counts


def export_zip(db: Session, secret: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text, _ in _files(db, secret):
            z.writestr(f"{name}.csv", text)
    return out.getvalue()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    secret = os.environ.get("TRAINING_KEY")
    if not secret:
        raise SystemExit("Set TRAINING_KEY (any long random string, kept the same between exports).")
    from .db import SessionLocal
    with SessionLocal() as db:
        print(export(db, args.out, secret))


if __name__ == "__main__":
    main()
