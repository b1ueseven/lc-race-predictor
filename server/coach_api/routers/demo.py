"""Open and leave the demo team (demo.py). No account needed."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_app_db
from ..demo import DEMO_COOKIE, open_session
from ..security import COOKIE, coach_from_request

router = APIRouter(prefix="/demo", tags=["demo"])
HOURS = 12


def _open(request: Request, response: Response, db: Session) -> bool:
    """Show this browser the demo team, unless a coach is logged in here: then they keep their own team."""
    if coach_from_request(request, db) is not None:
        return False
    open_session().close()  # build it now, so the first page doesn't have to wait
    response.delete_cookie(COOKIE, path="/")  # an old login that no longer works
    response.set_cookie(DEMO_COOKIE, "1", httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=HOURS * 3600, path="/")
    return True


@router.post("/start")
def start(request: Request, response: Response, db: Session = Depends(get_app_db)):
    return {"demo": _open(request, response, db)}


# HEAD too, since link previews and link checkers often ask that way first.
@router.api_route("/open", methods=["GET", "HEAD"], include_in_schema=False)
def open_link(request: Request, db: Session = Depends(get_app_db)):
    """The page behind the plain link /demo (web/next.config.ts), so a texted link opens the demo with nothing to press."""
    response = RedirectResponse("/", 303)
    if not _open(request, response, db):
        response.headers["location"] = "/?demo=own-team"  # Home says why they see their own team
    return response


@router.post("/exit")
def leave(response: Response):
    response.delete_cookie(DEMO_COOKIE, path="/")
    return {"ok": True}
