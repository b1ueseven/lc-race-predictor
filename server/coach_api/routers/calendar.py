"""Import meets from a calendar link, an .ics file or a pasted schedule (see calendar_import.py)."""

from __future__ import annotations

import re
from datetime import date as Date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import calendar_import as I
from ..coach_inputs import today_local
from ..db import get_db
from ..models import Meet, TeamCalendar, utcnow
from ..seasons import school_year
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


def _saved(cal: TeamCalendar | None) -> dict:
    return {"url": cal.url if cal else None,
            "imported_at": cal.imported_at.isoformat() if cal and cal.imported_at else None}


@router.get("")
def saved_calendar(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    return _saved(db.get(TeamCalendar, ctx.team_id))


@router.delete("")
def forget_calendar(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Forget the link. Meets already imported stay."""
    cal = db.get(TeamCalendar, ctx.team_id)
    if cal is not None:
        db.delete(cal)
        db.commit()
    return {"ok": True}


@router.post("/preview")
def preview(body: PreviewBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """What an import would do. Changes nothing."""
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
        rows = I.parse_ics(text) if I.is_ics(text) else I.parse_schedule(text, today)
    except I.CalendarError as err:
        raise HTTPException(422, str(err)) from None
    if not rows:
        raise HTTPException(422, "No meets with dates found. Copy the schedule so each meet's name and date are included.")
    rows = I.merge(rows)
    recent = [r for r in rows if school_year(r.date) >= school_year(today)]
    if len(recent) > I.MAX_ROWS:
        raise HTTPException(422, f"That calendar has more than {I.MAX_ROWS} events this school year.")
    return {"url": url, "older": len(rows) - len(recent), "rows": I.match(db, ctx.team_id, recent, today)}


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
