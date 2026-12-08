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

from .config import settings
from .db import get_db
from .models import Coach, Membership

COOKIE = "coach_session"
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


def make_token(coach_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(coach_id), "iat": now, "exp": now + timedelta(hours=settings.token_hours),
               "iss": "coach-api"}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return request.cookies.get(COOKIE)


def _coach_from_token(db: Session, token: str) -> Coach | None:
    try:
        if settings.auth_mode == "supabase":
            claims = jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"],
                                audience="authenticated")
            return db.scalar(select(Coach).where(Coach.auth_subject == claims["sub"]))
        claims = jwt.decode(token, settings.secret_key, algorithms=["HS256"], issuer="coach-api")
        return db.get(Coach, int(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


class Ctx:
    """The signed-in coach and the team they are working in."""

    def __init__(self, coach: Coach, membership: Membership):
        self.coach = coach
        self.membership = membership
        self.team_id = membership.team_id
        self.is_head = membership.role == "head"


def current(request: Request, db: Session = Depends(get_db)) -> Ctx:
    token = _token_from(request)
    coach = _coach_from_token(db, token) if token else None
    if coach is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")
    # A coach belongs to one team for now; the header picks one if they have several.
    wanted = request.headers.get("x-team-id")
    q = select(Membership).where(Membership.coach_id == coach.id)
    if wanted and wanted.isdigit():
        q = q.where(Membership.team_id == int(wanted))
    membership = db.scalars(q.order_by(Membership.id)).first()
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access to a team yet.")
    return Ctx(coach, membership)


def head_coach(ctx: Ctx = Depends(current)) -> Ctx:
    if not ctx.is_head:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the head coach can do that.")
    return ctx
