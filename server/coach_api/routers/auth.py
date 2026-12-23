"""Sign up (creates a team and its head coach), log in, log out, coaches."""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Coach, CoachSettings, Membership, Team, TeamProfile
from ..schemas import CoachIn, Login, Me, Signup, TeamPatch, ThemeIn
from ..security import COOKIE, Ctx, current, hash_password, head_coach, make_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, coach_id: int) -> None:
    response.set_cookie(COOKIE, make_token(coach_id), httponly=True, samesite="lax",
                        secure=settings.cookie_secure, max_age=settings.token_hours * 3600, path="/")


def _theme(db: Session | None, coach_id: int) -> ThemeIn | None:
    row = db.get(CoachSettings, coach_id) if db is not None else None
    if row is None or not row.theme:
        return None
    try:
        return ThemeIn(**json.loads(row.theme))
    except (ValueError, TypeError):
        return None


def _me(ctx: Ctx, db: Session | None = None) -> Me:
    return Me(coach_id=ctx.coach.id, name=ctx.coach.name, email=ctx.coach.email, team_id=ctx.team_id,
              team_name=ctx.membership.team.name, role=ctx.membership.role,
              share_for_models=ctx.membership.team.share_for_models, theme=_theme(db, ctx.coach.id),
              team_logo=_logo(db, ctx.team_id))


def _logo(db: Session | None, team_id: int) -> int | None:
    row = db.get(TeamProfile, team_id) if db is not None else None
    if row is None or not row.logo_type:
        return None
    return int(row.updated_at.timestamp()) if row.updated_at else 1


def _local_only():
    if settings.auth_mode != "local":
        raise HTTPException(400, "Accounts are managed by the sign-in provider.")


@router.post("/signup", response_model=Me)
def signup(body: Signup, response: Response, db: Session = Depends(get_db)):
    _local_only()
    if settings.signup_code and not hmac.compare_digest(body.invite_code.strip(), settings.signup_code):
        raise HTTPException(403, "That invite code isn't right. Ask the app owner for one.")
    if db.scalar(select(Coach).where(Coach.email == body.email)):
        raise HTTPException(409, "An account with that email already exists.")
    team = Team(name=body.team_name.strip())
    coach = Coach(email=body.email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add_all([team, coach])
    db.flush()
    m = Membership(team_id=team.id, coach_id=coach.id, role="head")
    db.add(m)
    db.commit()
    _set_cookie(response, coach.id)
    return _me(Ctx(coach, m))


@router.post("/login", response_model=Me)
def login(body: Login, response: Response, db: Session = Depends(get_db)):
    _local_only()
    coach = db.scalar(select(Coach).where(Coach.email == body.email))
    if coach is None or not verify_password(body.password, coach.password_hash):
        raise HTTPException(401, "Wrong email or password.")
    m = db.scalars(select(Membership).where(Membership.coach_id == coach.id)).first()
    if m is None:
        raise HTTPException(403, "You don't have access to a team yet.")
    _set_cookie(response, coach.id)
    return _me(Ctx(coach, m))


@router.get("/signup-info")
def signup_info():
    return {"invite_required": bool(settings.signup_code)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me", response_model=Me)
def me(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    return _me(ctx, db)


@router.put("/theme", response_model=ThemeIn)
def save_theme(body: ThemeIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The coach's accent color and light/dark mode, saved to their account so it follows them."""
    row = db.get(CoachSettings, ctx.coach.id)
    if row is None:
        row = CoachSettings(coach_id=ctx.coach.id)
        db.add(row)
    row.theme = json.dumps(body.model_dump())
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return body


@router.patch("/team", response_model=Me)
def update_team(body: TeamPatch, ctx: Ctx = Depends(head_coach), db: Session = Depends(get_db)):
    team = db.get(Team, ctx.team_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(team, k, v)
    db.commit()
    db.refresh(ctx.membership)
    return _me(ctx, db)


@router.get("/coaches")
def list_coaches(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    rows = db.scalars(select(Membership).where(Membership.team_id == ctx.team_id)).all()
    return [{"id": m.coach.id, "name": m.coach.name, "email": m.coach.email, "role": m.role} for m in rows]


@router.post("/coaches")
def add_coach(body: CoachIn, ctx: Ctx = Depends(head_coach), db: Session = Depends(get_db)):
    """Head coach adds an assistant with a temporary password to share with them."""
    _local_only()
    coach = db.scalar(select(Coach).where(Coach.email == body.email))
    if coach is None:
        coach = Coach(email=body.email, name=body.name.strip(), password_hash=hash_password(body.password))
        db.add(coach)
        db.flush()
    else:
        teams = set(db.scalars(select(Membership.team_id).where(Membership.coach_id == coach.id)))
        if ctx.team_id in teams:
            raise HTTPException(409, "That coach is already on the team.")
        if teams:
            # Someone else set that account's password, so joining it to this team could let them in.
            raise HTTPException(409, "That email already has an account with another team. Use a different email.")
        # Removed from a team earlier: the temporary password just typed has to be the one that works.
        coach.name, coach.password_hash = body.name.strip(), hash_password(body.password)
    db.add(Membership(team_id=ctx.team_id, coach_id=coach.id, role=body.role))
    db.commit()
    return {"id": coach.id, "name": coach.name, "email": coach.email, "role": body.role}


@router.delete("/coaches/{coach_id}")
def remove_coach(coach_id: int, ctx: Ctx = Depends(head_coach), db: Session = Depends(get_db)):
    if coach_id == ctx.coach.id:
        raise HTTPException(400, "You can't remove yourself.")
    m = db.scalar(select(Membership).where(Membership.coach_id == coach_id,
                                           Membership.team_id == ctx.team_id))
    if m is None:
        raise HTTPException(404, "Coach not found.")
    db.delete(m)
    db.commit()
    return {"ok": True}
