"""Limit on wrong passwords: MAX_TRIES per account in WINDOW seconds.

A try is counted before the password is checked, in one database statement,
so many guesses sent at once can't slip past the limit. The right password
clears the count.

Tries are counted by email, whether or not it has an account, so the answer
never shows which emails do. A browser that has logged in to the account
before is counted separately (OWASP's "device cookie"), so someone guessing
at a coach's password can't lock the coach out of their usual phone or
computer.

Tries aren't limited by IP address: the API sits behind the web app's proxy
and one school often shares an address.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import time

from fastapi import HTTPException
from sqlalchemy import case, delete
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from .config import settings
from .models import LoginTry

MAX_TRIES = 5
WINDOW = 15 * 60


def key(kind: str, value: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def start_try(db: Session, k: str) -> int:
    """Count one try and return how many are left after it. Raises 429 when there were none."""
    now = int(time.time())
    insert = (postgresql if db.get_bind().dialect.name == "postgresql" else sqlite).insert
    fresh = LoginTry.started <= now - WINDOW
    q = insert(LoginTry).values(key=k, tries=1, started=now)
    q = q.on_conflict_do_update(index_elements=[LoginTry.key], set_={
        "tries": case((fresh, 1), else_=LoginTry.tries + 1),
        "started": case((fresh, now), else_=LoginTry.started),
    }).returning(LoginTry.tries, LoginTry.started)
    tries, started = db.execute(q).one()
    db.commit()
    if tries > MAX_TRIES:
        wait = max(1, started + WINDOW - now)
        minutes = math.ceil(wait / 60)
        raise HTTPException(429, f"Too many wrong passwords. Try again in {minutes} minute{'' if minutes == 1 else 's'}.",
                            headers={"Retry-After": str(wait)})
    return MAX_TRIES - tries


def wrong(message: str, left: int) -> str:
    """The error for a wrong password, with a warning when few tries are left."""
    if left == 0:
        return f"{message} That was the last try for now. Wait {WINDOW // 60} minutes and try again."
    if left <= 2:
        return f"{message} {left} {'try' if left == 1 else 'tries'} left before a {WINDOW // 60}-minute wait."
    return message


def clear(db: Session, *keys: str) -> None:
    """Forget these tries, and any left over from past windows. The caller commits."""
    db.execute(delete(LoginTry).where(LoginTry.key.in_(keys) | (LoginTry.started <= int(time.time()) - WINDOW))
               .execution_options(synchronize_session=False))
