"""The nightly model update and its status (live_models.py)."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .. import live_models
from ..config import settings
from ..db import get_app_db, get_db
from ..security import Ctx, current

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/nightly")
def nightly(authorization: str = Header(default=""), db: Session = Depends(get_app_db)):
    """Learn from the day's new results. Called by the host's scheduler (vercel.json), so there is no coach login.

    A second call within the day does nothing, so calling it by hand gains nothing, and it never returns
    data. With CRON_SECRET set, only the scheduler gets in.
    """
    if settings.cron_secret and not secrets.compare_digest(
            authorization.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(401, "Not allowed.")
    live_models.run(db)
    return {"ok": True}


@router.get("/status")
def status(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    return live_models.status(db)
