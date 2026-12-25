"""Sign up (creates a team and its head coach), log in, log out, passwords, coaches."""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import founding, login_limit
from ..config import settings
from ..db import get_app_db, get_db
from ..demo import DEMO_COOKIE, demo_today
from ..models import Coach, CoachSecurity, CoachSettings, Membership, Team, TeamProfile
from ..schemas import CoachIn, Login, Me, PasswordChange, PasswordReset, Signup, TeamPatch, ThemeIn
from ..security import (
    COOKIE, DEVICE_COOKIE, DEVICE_DAYS, NO_ACCOUNT_HASH, Ctx, current, hash_password, head_coach, known_device,
    make_device_token, make_token, set_password, signed_in, verify_password,
)
from ..training import is_model_owner

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, coach_id: int, version: int = 0) -> None:
    response.set_cookie(COOKIE, make_token(coach_id, version), httponly=True, samesite="lax",
                        secure=settings.cookie_secure, max_age=settings.token_hours * 3600, path="/")
    response.delete_cookie(DEMO_COOKIE, path="/")


def _remember_device(request: Request, response: Response, coach_id: int) -> None:
    if known_device(request, coach_id) is None:
        response.set_cookie(DEVICE_COOKIE, make_device_token(coach_id), httponly=True, samesite="lax",
                            secure=settings.cookie_secure, max_age=DEVICE_DAYS * 86400, path="/")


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
              share_for_models=ctx.membership.team.share_for_models, model_owner=is_model_owner(ctx), theme=_theme(db, ctx.coach.id),
              team_logo=_logo(db, ctx.team_id), temporary_password=ctx.temporary_password,
              owner=founding.is_owner(ctx), founding_until=founding.free_until(db, ctx.team_id),
              demo_today=demo_today() if ctx.demo else None)


def _logo(db: Session | None, team_id: int) -> int | None:
    row = db.get(TeamProfile, team_id) if db is not None else None
    if row is None or not row.logo_type:
        return None
    return int(row.updated_at.timestamp()) if row.updated_at else 1


def _local_only():
    if settings.auth_mode != "local":
        raise HTTPException(400, "Accounts are managed by the sign-in provider.")


def new_team(db: Session, team_name: str, name: str, email: str, password: str) -> Membership:
    """A new team with its head coach. The caller commits."""
    if db.scalar(select(Coach).where(Coach.email == email)):
        raise HTTPException(409, "An account with that email already exists.")
    team = Team(name=team_name.strip())
    coach = Coach(email=email, name=name.strip(), password_hash=hash_password(password))
    m = Membership(team=team, coach=coach, role="head")
    db.add(m)
    db.flush()
    return m


def start_session(request: Request, response: Response, m: Membership, db: Session) -> Me:
    """Log in the head coach of a team that was just made."""
    _set_cookie(response, m.coach_id)
    _remember_device(request, response, m.coach_id)
    return _me(Ctx(m.coach, m), db)


@router.post("/signup", response_model=Me)
def signup(body: Signup, request: Request, response: Response, db: Session = Depends(get_app_db)):
    _local_only()
    if founding.offer(db).open:
        raise HTTPException(403, "New teams start by requesting a spot.")
    if settings.signup_code and not hmac.compare_digest(body.invite_code.strip(), settings.signup_code):
        raise HTTPException(403, "That invite code isn't right. Ask whoever invited you for a new one.")
    m = new_team(db, body.team_name, body.name, body.email, body.password)
    db.commit()
    return start_session(request, response, m, db)


@router.post("/login", response_model=Me)
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_app_db)):
    _local_only()
    coach = db.scalar(select(Coach).where(Coach.email == body.email))
    sec = db.get(CoachSecurity, coach.id) if coach else None
    version = sec.session_version if sec else 0
    device = known_device(request, coach.id) if coach else None
    # With the version in the key, a new password also starts a new count on the coach's own devices.
    limit_key = login_limit.key("device", f"{device}:{version}") if device else login_limit.key("email", body.email)
    left = login_limit.start_try(db, limit_key)
    ok = verify_password(body.password, coach.password_hash if coach else NO_ACCOUNT_HASH)
    if coach is None or not ok:
        raise HTTPException(401, login_limit.wrong("Wrong email or password.", left))
    login_limit.clear(db, limit_key)
    db.commit()
    m = db.scalars(select(Membership).where(Membership.coach_id == coach.id)).first()
    if m is None:
        raise HTTPException(403, "You don't have access to a team yet.")
    _set_cookie(response, coach.id, version)
    _remember_device(request, response, coach.id)
    return _me(Ctx(coach, m, bool(sec and sec.temporary)), db)


@router.put("/password", response_model=Me)
def change_password(body: PasswordChange, response: Response, ctx: Ctx = Depends(signed_in),
                    db: Session = Depends(get_db)):
    """Change your own password. Logs you out everywhere except here."""
    _local_only()
    limit_key = login_limit.key("change", str(ctx.coach.id))
    left = login_limit.start_try(db, limit_key)
    if not verify_password(body.current_password, ctx.coach.password_hash):
        raise HTTPException(400, login_limit.wrong("Your current password isn't right.", left))
    login_limit.clear(db, limit_key)
    if body.new_password == body.current_password:
        db.commit()
        raise HTTPException(422, "Choose a password that's different from your current one.")
    version = set_password(db, ctx.coach, body.new_password, temporary=False)
    db.commit()
    _set_cookie(response, ctx.coach.id, version)
    ctx.temporary_password = False
    return _me(ctx, db)


@router.get("/signup-info")
def signup_info(db: Session = Depends(get_app_db)):
    """How a new team gets in right now. founding is set while coaches can request a spot."""
    o = founding.offer(db)
    offer = {"spots": o.spots, "free_months": o.free_months, "full": founding.taken(db) >= o.spots} if o.open else None
    return {"invite_required": bool(settings.signup_code), "founding": offer}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me", response_model=Me)
def me(ctx: Ctx = Depends(signed_in), db: Session = Depends(get_db)):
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
        coach = Coach(email=body.email, name=body.name.strip())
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
        coach.name = body.name.strip()
    set_password(db, coach, body.password, temporary=True)
    login_limit.clear(db, login_limit.key("email", coach.email))
    db.add(Membership(team_id=ctx.team_id, coach_id=coach.id, role=body.role))
    db.commit()
    return {"id": coach.id, "name": coach.name, "email": coach.email, "role": body.role}


@router.put("/coaches/{coach_id}/password")
def reset_password(coach_id: int, body: PasswordReset, ctx: Ctx = Depends(head_coach), db: Session = Depends(get_db)):
    """Head coach gives a coach who forgot their password a new temporary one. Logs that coach out."""
    _local_only()
    if coach_id == ctx.coach.id:
        raise HTTPException(400, "Use Change Password for your own account.")
    m = db.scalar(select(Membership).where(Membership.coach_id == coach_id, Membership.team_id == ctx.team_id))
    if m is None:
        raise HTTPException(404, "Coach not found.")
    set_password(db, m.coach, body.password, temporary=True)
    login_limit.clear(db, login_limit.key("email", m.coach.email))
    db.commit()
    return {"ok": True}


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
