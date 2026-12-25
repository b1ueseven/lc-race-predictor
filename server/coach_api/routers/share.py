"""Shareable athlete reports: the coach's preview, share links, and the public link itself.

Coaches (logged in, own team only):
  GET    /athletes/{id}/report       preview with chosen options (also for print / PDF)
  GET    /athletes/{id}/shares       this athlete's links
  POST   /athletes/{id}/shares       make a link (who it's for, options, note, days until it expires)
  DELETE /shares/{id}                turn a link off (it stops working at once)
  GET    /shares                     every link the team has made
  POST   /shares/turn-off-all        turn off every link the team has

Anyone with a link (no login):
  GET    /share/{token}              the report, or 404 when the link is off, expired or unknown
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import report as R
from ..db import get_app_db, get_db
from ..models import Athlete, Coach, ShareLink, utcnow
from ..security import Ctx, current
from ..services import get_athlete

router = APIRouter(tags=["share"])

EXPIRY_DAYS = (7, 30, 90, 365)
DEFAULT_DAYS = 30
GONE = "This report link isn't available. It may have been turned off or expired. Ask the coach for a new one."


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes; they were stored as UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _status(link: ShareLink, athlete: Athlete | None, now: datetime) -> str:
    if link.revoked_at is not None:
        return "off"
    if link.expires_at is not None and _aware(link.expires_at) <= now:
        return "expired"
    if athlete is None or not athlete.active:
        return "inactive"
    return "on"


def _out(link: ShareLink, athlete: Athlete, db: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    by = db.get(Coach, link.created_by) if link.created_by else None
    return {
        "id": link.id, "athlete_id": link.athlete_id, "athlete_name": athlete.name, "token": link.token,
        "path": f"/r/{link.token}", "label": link.label, "options": R.clean_options(link.options),
        "note": link.note, "created_by": by.name if by else None,
        "created_at": _aware(link.created_at).isoformat() if link.created_at else None,
        "expires_at": _aware(link.expires_at).isoformat() if link.expires_at else None,
        "revoked_at": _aware(link.revoked_at).isoformat() if link.revoked_at else None,
        "views": link.views or 0,
        "last_viewed_at": _aware(link.last_viewed_at).isoformat() if link.last_viewed_at else None,
        "status": _status(link, athlete, now),
    }


class ReportOptions(BaseModel):
    name: str = R.OPTIONS["name"]
    meets: bool = True
    projections: bool = False
    opportunity: bool = False


class ShareIn(BaseModel):
    label: str = Field("", max_length=100)
    note: str = Field("", max_length=R.NOTE_MAX)
    days: int = DEFAULT_DAYS
    options: ReportOptions = ReportOptions()


# ---- coaches ----------------------------------------------------------------

@router.get("/athletes/{athlete_id}/report")
def preview(athlete_id: int, name: str = R.OPTIONS["name"], meets: bool = True, projections: bool = False,
            opportunity: bool = False, note: str = "", ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    return R.build(db, a, {"name": name, "meets": meets, "projections": projections,
                           "opportunity": opportunity}, note)


@router.get("/athletes/{athlete_id}/shares")
def athlete_shares(athlete_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    links = db.scalars(select(ShareLink).where(ShareLink.athlete_id == a.id)
                       .order_by(ShareLink.id.desc())).all()
    now = utcnow()
    return [_out(link, a, db, now) for link in links]


@router.post("/athletes/{athlete_id}/shares")
def create_share(athlete_id: int, body: ShareIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    a = get_athlete(db, ctx.team_id, athlete_id)
    if not a.active:
        raise HTTPException(422, "This athlete is inactive. Make them active again to share their report.")
    if body.days not in EXPIRY_DAYS:
        raise HTTPException(422, f"Links can last {', '.join(map(str, EXPIRY_DAYS))} days.")
    link = ShareLink(team_id=ctx.team_id, athlete_id=a.id, token=secrets.token_urlsafe(24),
                     label=body.label.strip() or None, note=body.note.strip() or None,
                     options=R.clean_options(body.options.model_dump()), created_by=ctx.coach.id,
                     expires_at=utcnow() + timedelta(days=body.days))
    db.add(link)
    db.commit()
    return _out(link, a, db)


def _own_link(db: Session, ctx: Ctx, link_id: int) -> ShareLink:
    link = db.get(ShareLink, link_id)
    if link is None or link.team_id != ctx.team_id:
        raise HTTPException(404, "Link not found.")
    return link


@router.delete("/shares/{link_id}")
def turn_off(link_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    link = _own_link(db, ctx, link_id)
    if link.revoked_at is None:
        link.revoked_at = utcnow()
    db.commit()
    return _out(link, db.get(Athlete, link.athlete_id), db)


@router.get("/shares")
def team_shares(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    rows = db.execute(select(ShareLink, Athlete).join(Athlete, Athlete.id == ShareLink.athlete_id)
                      .where(ShareLink.team_id == ctx.team_id).order_by(ShareLink.id.desc())).all()
    now = utcnow()
    return [_out(link, a, db, now) for link, a in rows]


@router.post("/shares/turn-off-all")
def turn_off_all(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    now = utcnow()
    links = db.scalars(select(ShareLink).where(ShareLink.team_id == ctx.team_id,
                                               ShareLink.revoked_at.is_(None))).all()
    for link in links:
        link.revoked_at = now
    db.commit()
    return {"turned_off": len(links)}


# ---- anyone with the link -------------------------------------------------------

@router.get("/share/{token}")
def open_share(token: str, response: Response, db: Session = Depends(get_app_db)):
    # Tell search engines to stay away, and send no referrer if the page links out.
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    link = db.scalar(select(ShareLink).where(ShareLink.token == token)) if 16 <= len(token) <= 64 else None
    athlete = db.get(Athlete, link.athlete_id) if link else None
    now = utcnow()
    if link is None or athlete is None or athlete.team_id != link.team_id or _status(link, athlete, now) != "on":
        raise HTTPException(404, GONE, headers={"X-Robots-Tag": "noindex, nofollow"})
    link.views = (link.views or 0) + 1
    link.last_viewed_at = now
    db.commit()
    return {**R.build(db, athlete, link.options, link.note),
            "expires_at": _aware(link.expires_at).isoformat() if link.expires_at else None}
