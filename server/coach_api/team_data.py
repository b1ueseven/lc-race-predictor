"""Everything stored about one team: download it, or delete it for good.

The download walks the tables themselves, so a table added later is in it without anyone remembering to add it:
any table with a team_id, athlete_id, meet_id or workout_id belongs to a team. Left out: passwords, report link
addresses (anyone holding one can open the report) and the banner and logo, which the team already has.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile

from sqlalchemy import LargeBinary, Table, delete, select
from sqlalchemy.orm import Session

from . import live_models
from .db import Base
from .models import Athlete, Coach, Meet, Membership, Season, Team, Workout

OWNERS = ("team_id", "athlete_id", "meet_id", "workout_id")
SKIP_TABLES = {"memberships"}  # in coaches.csv, with names
SKIP_COLUMNS = {("share_links", "token")}
# File names in the app's words, where the table's own name isn't.
FILES = {"marks": "races", "coach_picks": "coach-predictions", "team_standards": "qualifying-marks",
         "prediction_snapshots": "saved-predictions", "share_links": "shared-reports", "terms_agreements": "agreements", "workout_efforts": "workout-effort"}

README = """{team}: everything stored in Gressen on {day}

Each .csv file opens in Excel, Google Sheets or Numbers. Times are in seconds.
Rows in different files go together by athlete_id, workout_id and meet_id.

Not included: passwords, the web addresses of shared reports, and the team's banner photo and logo.

This file has student information in it. Keep it somewhere only people allowed to see it can open.
"""


def owner_column(table: Table) -> str | None:
    if table.name in SKIP_TABLES:
        return None
    return next((c for c in OWNERS if c in table.c), None)


def _cell(value):
    """One value as a spreadsheet should show it. Typed text that looks like a formula is kept as text."""
    if isinstance(value, list) and not any(isinstance(v, (list, dict)) for v in value):
        return "; ".join("" if v is None else str(v) for v in value)
    if isinstance(value, (list, dict)):
        return json.dumps(value, default=str)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _csv(header: list[str], rows) -> str:
    out = io.StringIO(newline="")
    w = csv.writer(out)
    w.writerow(header)
    w.writerows([_cell(v) for v in row] for row in rows)
    return "\ufeff" + out.getvalue()  # the mark Excel needs to read accents


def files(db: Session, team: Team):
    """(file name, text) for each file. Tables with nothing in them are left out."""
    athletes = {a.id: a.name for a in db.scalars(select(Athlete).where(Athlete.team_id == team.id))}
    seasons = {i: name for i, name in db.execute(select(Season.id, Season.name).where(Season.team_id == team.id))}
    coaches = db.execute(select(Coach, Membership.role).join(Membership, Membership.coach_id == Coach.id)
                         .where(Membership.team_id == team.id).order_by(Coach.name)).all()
    by = {c.id: c.name for c, _ in coaches}
    yield "team.csv", _csv(["name", "included_in_model_training", "created_at"],
                           [[team.name, team.share_for_models, team.created_at]])
    yield "coaches.csv", _csv(["name", "email", "role", "created_at"],
                              [[c.name, c.email, role, c.created_at] for c, role in coaches])
    ours = {
        "team_id": lambda c: c == team.id,
        "athlete_id": lambda c: c.in_(select(Athlete.id).where(Athlete.team_id == team.id)),
        "meet_id": lambda c: c.in_(select(Meet.id).where(Meet.team_id == team.id)),
        "workout_id": lambda c: c.in_(select(Workout.id).join(Athlete, Athlete.id == Workout.athlete_id)
                                      .where(Athlete.team_id == team.id)),
    }
    # Ids shown as names, in a column next to them.
    names = {"athlete_id": ("athlete", athletes.get), "season_id": ("season", seasons.get),
             "current_season_id": ("current_season", seasons.get), "entered_by": ("entered_by_name", by.get),
             "created_by": ("created_by_name", by.get),
             "legs": ("leg_names", lambda legs: [athletes.get(i) for i in legs or []])}
    for table in Base.metadata.sorted_tables:
        column = owner_column(table)
        if column is None:
            continue
        cols = [c for c in table.c if c.name != "team_id" and not isinstance(c.type, LargeBinary)
                and (table.name, c.name) not in SKIP_COLUMNS]
        rows = db.execute(select(*cols).where(ours[column](table.c[column])).order_by(*table.primary_key)).all()
        if not rows:
            continue
        header, out = [], [[] for _ in rows]
        for i, c in enumerate(cols):
            header.append(c.name)
            for r, o in zip(rows, out):
                o.append(r[i])
            if c.name in names:
                label, name = names[c.name]
                header.append(label)
                for r, o in zip(rows, out):
                    o.append(name(r[i]))
        yield f"{FILES.get(table.name, table.name.replace('_', '-'))}.csv", _csv(header, out)


def export_zip(db: Session, team: Team, day: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README.format(team=team.name, day=day))
        for name, text in files(db, team):
            z.writestr(name, text)
    return out.getvalue()


def file_name(team: Team, day: str) -> str:
    return f"{re.sub(r'[^A-Za-z0-9]+', '-', team.name).strip('-') or 'Team'}-Gressen-{day}.zip"


def forget_coaches(db: Session) -> None:
    """Delete coach accounts that aren't on any team. What they logged stays with the team, without their name."""
    db.execute(delete(Coach).where(~select(Membership.id).where(Membership.coach_id == Coach.id).exists()))


def delete_team(db: Session, team_id: int) -> None:
    """Delete the team, its athletes, everything logged and its coaches' accounts. The caller commits.

    What the models learned from it stays, as totals. If that can't be saved, nothing is deleted.
    """
    live_models.keep_team(db, team_id)
    # Athletes first: a season can't be deleted while races are still in it.
    db.execute(delete(Athlete).where(Athlete.team_id == team_id))
    db.execute(delete(Team).where(Team.id == team_id))
    forget_coaches(db)
