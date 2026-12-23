"""Import meets from a calendar link, an .ics file or a pasted schedule (see calendar_import.py)."""

from __future__ import annotations

import re
import secrets
from datetime import date as Date

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import calendar_check as K
from .. import calendar_import as I
from ..coach_inputs import today_local
from ..config import settings
from ..db import get_app_db, get_db
from ..models import CalendarCheck, Meet, TeamCalendar, utcnow
from ..security import Ctx, current

router = APIRouter(prefix="/calendar", tags=["calendar"])


class PreviewBody(BaseModel):
    text: str = Field(default="", max_length=I.MAX_BYTES)  # a link, an .ics file's text, or a pasted schedule
    saved: bool = False  # use the team's saved link instead


class RowBody(BaseModel):
    action: str = Field(pattern="^(add|link)$")
    name: str = Field(min_length=1, max_length=200)
    date: Date
    end_date: Date | None = None
    location: str | None = Field(default=None, max_length=200)
    uid: str | None = Field(default=None, max_length=300)
    venue: str = Field(default="outdoor", pattern="^(outdoor|indoor)$")
    championship: bool = False
    meet_id: int | None = None

    @model_validator(mode="after")
    def _link_needs_meet(self):
        if self.action == "link" and self.meet_id is None:
            raise ValueError("Choose which meet this is.")
        return self


class CommitBody(BaseModel):
    rows: list[RowBody] = Field(max_length=I.MAX_ROWS)
    url: str | None = Field(default=None, max_length=2000)  # keep this link for next time
    seen: list[str] = Field(default=[], max_length=I.MAX_ROWS)  # keys of the rows the coach reviewed


def _saved(cal: TeamCalendar | None) -> dict:
    return {"url": cal.url if cal else None,
            "imported_at": cal.imported_at.isoformat() if cal and cal.imported_at else None}


@router.get("")
def saved_calendar(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The saved link, and what the last check of it found that no coach has reviewed."""
    cal, check = db.get(TeamCalendar, ctx.team_id), db.get(CalendarCheck, ctx.team_id)
    if cal is None or check is None:
        return {**_saved(cal), "checked_at": None, "error": None, "news": []}
    return {**_saved(cal), "checked_at": check.checked_at.isoformat() if check.checked_at else None,
            "error": check.error, "news": check.news}


@router.get("/weekly")
def weekly(authorization: str = Header(default=""), db: Session = Depends(get_app_db)):
    """Check every saved calendar. Called by the host's scheduler (vercel.json), so there is no coach login.

    Outside the check hour it does nothing, and a calendar checked in the last few hours is skipped, so
    calling it by hand gains nothing. It never returns team data. With CRON_SECRET set, only the scheduler gets in.
    """
    if settings.cron_secret and not secrets.compare_digest(
            authorization.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(401, "Not allowed.")
    if K.is_check_time():
        K.check_all(db)
    return {"ok": True}


@router.post("/dismiss")
def dismiss(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Leave the meets as they are and don't raise these changes again."""
    check = db.get(CalendarCheck, ctx.team_id)
    if check is not None:
        K.reviewed(db, ctx.team_id, [n["key"] for n in check.news])
        db.commit()
    return {"ok": True}


@router.delete("")
def forget_calendar(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Forget the link. Meets already imported stay."""
    cal = db.get(TeamCalendar, ctx.team_id)
    check = db.get(CalendarCheck, ctx.team_id)
    for row in (cal, check):
        if row is not None:
            db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/preview")
def preview(body: PreviewBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """What an import would do. Changes no meets."""
    text, url, today = body.text.strip(), None, today_local()
    if body.saved:
        cal = db.get(TeamCalendar, ctx.team_id)
        if cal is None:
            raise HTTPException(404, "No calendar link is saved.")
        text = cal.url
    try:
        if re.fullmatch(r"(?:webcals?|https?)://\S+", text, re.I):
            url = I.clean_url(text)
            text = I.fetch(url)
        recent, older = I.read(text, today)
    except I.CalendarError as err:
        raise HTTPException(422, str(err)) from None
    rows = I.match(db, ctx.team_id, recent, today)
    if body.saved:
        K.record(db, ctx.team_id, rows)
        db.commit()
    return {"url": url, "older": older, "rows": rows}


@router.post("/commit")
def commit(body: CommitBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    today = today_local()
    added = updated = 0
    for r in body.rows:
        if r.action == "add":
            # Pressed twice, or another coach just imported the same calendar.
            again = db.scalar(select(Meet).where(Meet.team_id == ctx.team_id, Meet.name == r.name, Meet.date == r.date))
            if again is None:
                again = Meet(team_id=ctx.team_id, created_by=ctx.coach.id, name=r.name, date=r.date, venue=r.venue,
                             championship=r.championship, notes=I.notes_for(r.location, r.date, r.end_date))
                db.add(again)
                db.flush()
                added += 1
            I.remember(db, again, r.uid, r.name, r.date)
            continue
        meet = db.get(Meet, r.meet_id)
        if meet is None or meet.team_id != ctx.team_id:
            raise HTTPException(404, "Meet not found. Check the calendar again.")
        change = I.changes(meet, db.get(I.MeetCalendarRef, meet.id), r.name, r.date)
        if "date" in change and I.has_results(db, meet):
            del change["date"]
        if "date" in change:
            I.move_picks(db, meet, change["date"], today)
        for k, v in change.items():
            setattr(meet, k, v)
        updated += bool(change)
        I.remember(db, meet, r.uid, r.name, r.date)
    K.reviewed(db, ctx.team_id, body.seen)
    if body.url:
        try:
            url = I.clean_url(body.url)
        except I.CalendarError as err:
            raise HTTPException(422, str(err)) from None
        cal = db.get(TeamCalendar, ctx.team_id)
        if cal is None:
            cal = TeamCalendar(team_id=ctx.team_id)
            db.add(cal)
        cal.url, cal.imported_at = url, utcnow()
    db.commit()
    return {"added": added, "updated": updated, **_saved(db.get(TeamCalendar, ctx.team_id))}
