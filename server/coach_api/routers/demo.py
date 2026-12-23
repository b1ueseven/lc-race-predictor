"""Open and leave the demo team (demo.py). No account needed."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_app_db
from ..demo import DEMO_COOKIE, open_session
from ..security import COOKIE, coach_from_request

router = APIRouter(prefix="/demo", tags=["demo"])
HOURS = 12


@router.post("/start")
def start(request: Request, response: Response, db: Session = Depends(get_app_db)):
    """Show this browser the demo team, unless a coach is logged in here: then they keep their own team."""
    if coach_from_request(request, db) is not None:
        return {"demo": False}
    open_session().close()  # build it now, so the first page doesn't have to wait
    response.delete_cookie(COOKIE, path="/")  # an old login that no longer works
    response.set_cookie(DEMO_COOKIE, "1", httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=HOURS * 3600, path="/")
    return {"demo": True}


@router.post("/exit")
def leave(response: Response):
    response.delete_cookie(DEMO_COOKIE, path="/")
    return {"ok": True}
