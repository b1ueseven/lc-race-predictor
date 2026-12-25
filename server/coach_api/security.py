"""Coach login.

Local mode: email + password stored here (scrypt hash); the API issues a
signed token in an httpOnly cookie (also accepted as a Bearer header).
Supabase mode: Supabase Auth issues the token; we verify it with the
project's JWT secret and match its subject to a coach row.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import terms
from .config import settings
from .db import get_db
from .demo import BLOCKED, ID_BASE, SESSION_COOKIE, demo_mode
from .models import Coach, CoachSecurity, Membership, utcnow

COOKIE = SESSION_COOKIE
DEVICE_COOKIE = "coach_device"
DEVICE_DAYS = 180
RESET_MINUTES = 60
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, salt_hex, digest_hex = stored.split("$")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=_N, r=_R, p=_P)
    return hmac.compare_digest(digest.hex(), digest_hex)


# Checked when an email has no account, so that answer takes as long as a wrong password.
NO_ACCOUNT_HASH = hash_password(secrets.token_hex(16))


def set_password(db: Session, coach: Coach, password: str, temporary: bool) -> int:
    """Save a new password and end the coach's logins everywhere. Returns the new session version."""
    coach.password_hash = hash_password(password)
    row = db.get(CoachSecurity, coach.id)
    if row is None:
        row = CoachSecurity(coach_id=coach.id, session_version=0)
        db.add(row)
    row.session_version += 1
    row.temporary = temporary
    row.updated_at = utcnow()
    return row.session_version


def make_device_token(coach_id: int) -> str:
    """Marks a browser that has logged in to this account (login_limit.py). It doesn't log anyone in."""
    payload = {"sub": str(coach_id), "jti": secrets.token_hex(16), "iss": "coach-device",
               "exp": datetime.now(timezone.utc) + timedelta(days=DEVICE_DAYS)}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def known_device(request: Request, coach_id: int) -> str | None:
    """This browser's id, if it has logged in to this coach's account before."""
    try:
        claims = jwt.decode(request.cookies.get(DEVICE_COOKIE, ""), settings.secret_key, algorithms=["HS256"],
                            issuer="coach-device")
        return claims["jti"] if claims["sub"] == str(coach_id) else None
    except (jwt.PyJWTError, KeyError):
        return None


def make_reset_token(coach_id: int, version: int) -> str:
    """For the link in a password reset email. It carries the session version, so any new password
    (this link's own included) stops it working."""
    payload = {"sub": str(coach_id), "v": version, "iss": "coach-reset",
               "exp": datetime.now(timezone.utc) + timedelta(minutes=RESET_MINUTES)}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def coach_from_reset_token(db: Session, token: str) -> Coach | None:
    """The coach a reset link is for, locked so one link can't be used twice at once. None if it's no longer good."""
    try:
        claims = jwt.decode(token, settings.secret_key, algorithms=["HS256"], issuer="coach-reset",
                            options={"require": ["exp", "iss", "sub"]})
        coach = db.scalar(select(Coach).where(Coach.id == int(claims["sub"])).with_for_update())
        version = claims["v"]
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    if coach is None:
        return None
    sec = db.get(CoachSecurity, coach.id)
    return coach if version == (sec.session_version if sec else 0) else None


def make_token(coach_id: int, version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(coach_id), "v": version, "iat": now, "exp": now + timedelta(hours=settings.token_hours),
               "iss": "coach-api"}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return request.cookies.get(COOKIE)


def _coach_from_token(db: Session, token: str) -> tuple[Coach, bool] | None:
    """The coach a token belongs to, and whether they still have a temporary password."""
    try:
        if settings.auth_mode == "supabase":
            claims = jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"],
                                audience="authenticated")
            coach = db.scalar(select(Coach).where(Coach.auth_subject == claims["sub"]))
            return (coach, False) if coach else None
        claims = jwt.decode(token, settings.secret_key, algorithms=["HS256"], issuer="coach-api")
        row = db.execute(select(Coach, CoachSecurity).outerjoin(CoachSecurity, CoachSecurity.coach_id == Coach.id)
                         .where(Coach.id == int(claims["sub"]))).first()
        if row is None:
            return None
        coach, sec = row
        if claims.get("v", 0) != (sec.session_version if sec else 0):
            return None  # the password changed after this login
        return coach, bool(sec and sec.temporary)
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def coach_from_request(request: Request, db: Session) -> tuple[Coach, bool] | None:
    token = _token_from(request)
    return _coach_from_token(db, token) if token else None


class Ctx:
    """The signed-in coach and the team they are working in."""

    def __init__(self, coach: Coach, membership: Membership, temporary_password: bool = False,
                 demo: bool = False):
        self.coach = coach
        self.membership = membership
        self.team_id = membership.team_id
        self.is_head = membership.role == "head"
        self.temporary_password = temporary_password
        self.demo = demo


def demo_ctx(request: Request, db: Session) -> Ctx:
    """A demo visitor: sees the demo team as its head coach would, and can't change anything."""
    if request.method not in ("GET", "HEAD"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, BLOCKED, headers={"X-Demo-Blocked": "1"})
    membership = db.get(Membership, ID_BASE + 1)
    return Ctx(membership.coach, membership, demo=True)


def signed_in(request: Request, demo: bool = Depends(demo_mode), db: Session = Depends(get_db)) -> Ctx:
    """The logged-in coach, even if they still have to replace a temporary password, or a demo visitor."""
    if demo:
        return demo_ctx(request, db)
    found = coach_from_request(request, db)
    if found is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")
    coach, temporary = found
    # A coach belongs to one team for now; the header picks one if they have several.
    wanted = request.headers.get("x-team-id")
    q = select(Membership).where(Membership.coach_id == coach.id)
    if wanted and wanted.isdigit():
        q = q.where(Membership.team_id == int(wanted))
    membership = db.scalars(q.order_by(Membership.id)).first()
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access to a team yet.")
    return Ctx(coach, membership, temporary)


def own_password(ctx: Ctx = Depends(signed_in)) -> Ctx:
    if ctx.temporary_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Choose your own password first.")
    return ctx


def current(ctx: Ctx = Depends(own_password), db: Session = Depends(get_db)) -> Ctx:
    if not ctx.demo and not terms.agreed(db, ctx.coach.id, ctx.team_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agree to the Terms of Use and Privacy Policy first.")
    return ctx


def _head(ctx: Ctx) -> Ctx:
    if not ctx.is_head:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the head coach can do that.")
    return ctx


def head_coach(ctx: Ctx = Depends(current)) -> Ctx:
    return _head(ctx)


def leaving_head_coach(ctx: Ctx = Depends(own_password)) -> Ctx:
    """For taking the team's data out: a head coach who won't agree to new terms still can."""
    return _head(ctx)
