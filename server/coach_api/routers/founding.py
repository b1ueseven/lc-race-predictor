"""Requesting a founding team spot, setting up from an approved link, and the owner's page (founding.py)."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import founding as F
from ..coach_inputs import today_local
from ..db import get_app_db, get_db
from ..models import Coach, FoundingRequest, FoundingSettings, FoundingTeam, Membership, Team, utcnow
from ..schemas import FoundingAsk, FoundingLink, FoundingPatch, FoundingSetup, Me
from ..security import Ctx, current
from .auth import _local_only, new_team, start_session

router = APIRouter(prefix="/founding", tags=["founding"])


def owner(ctx: Ctx = Depends(current)) -> Ctx:
    if not F.is_owner(ctx):
        raise HTTPException(404, "Not found.")
    return ctx


# ---- coaches -----------------------------------------------------------------

@router.post("/requests")
def ask(body: FoundingAsk, db: Session = Depends(get_app_db)):
    """Ask for a spot. Asking again with the same email changes nothing, and the answer doesn't say so."""
    _local_only()
    o = F.offer(db)
    if not o.open:
        raise HTTPException(403, "Requests aren't open right now.")
    waitlist = F.taken(db) >= o.spots
    if db.scalar(select(FoundingRequest.id).where(FoundingRequest.email == body.email)) is None:
        if db.scalar(select(func.count()).select_from(FoundingRequest)) >= F.MAX_WAITING:
            raise HTTPException(503, "We can't take more requests right now. Please try again later.")
        r = FoundingRequest(team_name=body.team_name.strip(), name=body.name.strip(), email=body.email)
        db.add(r)
        try:
            db.commit()
        except IntegrityError:  # sent twice at once
            db.rollback()
        else:
            F.tell_owner(db, r, waitlist)
    return {"waitlist": waitlist}


def _approved(db: Session, token: str) -> FoundingRequest:
    r = db.scalar(select(FoundingRequest).where(FoundingRequest.token == token))
    if r is None:
        raise HTTPException(404, "This link doesn't work anymore. If you already set up your team, log in.")
    return r


@router.post("/link")
def open_link(body: FoundingLink, db: Session = Depends(get_app_db)):
    """Who a set-up link is for. The token comes in the body, so it stays out of server logs."""
    r = _approved(db, body.token)
    return {"team_name": r.team_name, "name": r.name, "email": r.email, "free_months": r.free_months}


@router.post("/setup", response_model=Me)
def set_up(body: FoundingSetup, request: Request, response: Response, db: Session = Depends(get_app_db)):
    """Create the approved coach's team. The request is deleted, so the link works once."""
    _local_only()
    F.offer(db, lock=True)
    r = _approved(db, body.token)
    m = new_team(db, body.team_name, body.name, r.email, body.password, body.terms_version)
    today = today_local()
    db.add(FoundingTeam(team_id=m.team_id, started_on=today, free_until=F.add_months(today, r.free_months)))
    db.delete(r)
    db.commit()
    return start_session(request, response, m, db)


# ---- the owner -----------------------------------------------------------------

def _view(db: Session) -> dict:
    o = F.offer(db)
    rows = db.scalars(select(FoundingRequest).order_by(FoundingRequest.created_at, FoundingRequest.id)).all()
    have = set(db.scalars(select(Coach.email).where(Coach.email.in_([r.email for r in rows]))))
    teams = db.execute(select(FoundingTeam, Team.name).join(Team, Team.id == FoundingTeam.team_id)
                       .order_by(FoundingTeam.started_on, FoundingTeam.team_id)).all()
    heads: dict[int, str] = {}
    for team_id, name in db.execute(select(Membership.team_id, Coach.name).join(Coach, Coach.id == Membership.coach_id)
                                    .where(Membership.role == "head", Membership.team_id.in_([t.team_id for t, _ in teams]))
                                    .order_by(Membership.id)):
        heads.setdefault(team_id, name)
    out = [{"id": r.id, "team_name": r.team_name, "name": r.name, "email": r.email, "created_at": r.created_at,
            "has_account": r.email in have, "token": r.token, "free_months": r.free_months, "emailed": r.emailed}
           for r in rows]
    return {
        "open": o.open, "spots": o.spots, "free_months": o.free_months, "taken": F.taken(db),
        "waiting": [r for r in out if not r["token"]],
        "approved": [r for r in out if r["token"]],
        "teams": [{"team_id": t.team_id, "name": name, "coach": heads.get(t.team_id), "started_on": t.started_on,
                   "free_until": t.free_until} for t, name in teams],
    }


@router.get("")
def overview(_: Ctx = Depends(owner), db: Session = Depends(get_db)):
    return _view(db)


def _locked_offer(db: Session) -> FoundingSettings:
    """The saved offer, made on first use, held until commit."""
    insert = (postgresql if db.get_bind().dialect.name == "postgresql" else sqlite).insert
    db.execute(insert(FoundingSettings).values(id=1, open=False, spots=10, free_months=24).on_conflict_do_nothing())
    return F.offer(db, lock=True)


@router.patch("")
def change_offer(body: FoundingPatch, _: Ctx = Depends(owner), db: Session = Depends(get_db)):
    o = _locked_offer(db)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(o, k, v)
    db.commit()
    return _view(db)


def _request(db: Session, request_id: int) -> FoundingRequest:
    r = db.get(FoundingRequest, request_id)
    if r is None:
        raise HTTPException(404, "That request is gone. It may have been declined, or the team is already set up.")
    return r


@router.post("/requests/{request_id}/approve")
def approve(request_id: int, _: Ctx = Depends(owner), db: Session = Depends(get_db)):
    o = _locked_offer(db)
    r = _request(db, request_id)
    if r.token is None:
        if db.scalar(select(Coach.id).where(Coach.email == r.email)):
            raise HTTPException(409, f"{r.email} already has an account, so it can't start another team.")
        if F.taken(db) >= o.spots:
            raise HTTPException(409, "Every spot is taken. Add spots to approve more teams.")
        r.token, r.approved_at, r.free_months = secrets.token_urlsafe(24), utcnow(), o.free_months
        db.commit()
        if F.send_link(r):
            r.emailed = True
            db.commit()
    return _view(db)


@router.delete("/requests/{request_id}")
def decline(request_id: int, _: Ctx = Depends(owner), db: Session = Depends(get_db)):
    """Decline a request, or take back an approved spot that hasn't been used. Deletes what the coach typed."""
    _locked_offer(db)
    db.delete(_request(db, request_id))
    db.commit()
    return _view(db)
