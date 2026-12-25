"""FastAPI app. Run: uvicorn coach_api.main:app --reload (from the server/ folder)."""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .config import settings
from .db import init_db
from .routers import (
    athletes, auth, calendar, coach, demo, founding, imports, legal, meets, models, practices, seasons, share, team, team_data,
    track_record,
)

log = logging.getLogger("coach_api")
# A setup problem found at startup. The server keeps running so /health can
# say what is wrong (with no secrets) instead of every request failing blank.
startup_problem: str | None = None


def _safe(err: Exception) -> str:
    """The error's type and message, with the database URL and its password removed."""
    text = f"{type(err).__name__}: {err}"
    url = settings.database_url
    secrets_ = [url]
    if "@" in url and ":" in url.split("@")[0]:
        secrets_.append(url.split("@")[0].rsplit(":", 1)[1])
    for secret in secrets_:
        if secret:
            text = text.replace(secret, "***")
    return text[:500]


def check_setup() -> str | None:
    """Return a plain description of the first setup problem, or None."""
    on_vercel = bool(os.environ.get("VERCEL"))
    if settings.cookie_secure and settings.secret_key.startswith("dev-only"):
        return "SECRET_KEY is not set in the project's environment variables."
    if on_vercel and settings.database_url.startswith("sqlite"):
        return "DATABASE_URL is not set in the project's environment variables."
    if on_vercel and "[YOUR-PASSWORD]" in settings.database_url:
        return "DATABASE_URL still contains [YOUR-PASSWORD]: replace it with the database password."
    try:
        init_db()
    except Exception as err:  # noqa: BLE001  (report any database failure)
        return "Could not connect to the database. " + _safe(err)
    return None


@asynccontextmanager
async def lifespan(_app):
    global startup_problem, _last_check
    startup_problem = check_setup()
    _last_check = time.monotonic()
    if startup_problem:
        log.error("Setup problem: %s", startup_problem)
    yield


app = FastAPI(title="Gressen API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(founding.router)
app.include_router(athletes.router)
app.include_router(imports.router)
app.include_router(coach.router)
app.include_router(seasons.router)
app.include_router(team.router)
app.include_router(team_data.router)
app.include_router(meets.router)
app.include_router(practices.router)
app.include_router(calendar.router)
app.include_router(share.router)
app.include_router(track_record.router)
app.include_router(models.router)
app.include_router(legal.router)
app.include_router(demo.router)


RETRY_SECONDS = 15
_last_check = 0.0


def _recheck() -> None:
    """After a startup problem, try again (at most every RETRY_SECONDS) so a fixed or
    passing problem clears without waiting for the instance to be replaced."""
    global startup_problem, _last_check
    now = time.monotonic()
    if startup_problem and now - _last_check >= RETRY_SECONDS:
        _last_check = now
        startup_problem = check_setup()


@app.middleware("http")
async def no_store(request, call_next):
    _recheck()
    if startup_problem and request.url.path != "/health":
        response = JSONResponse({"detail": "The server isn't set up yet: " + startup_problem}, status_code=503)
    else:
        response = await call_next(request)
    # Athlete data must not sit in shared or browser caches.
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


@app.get("/health")
def health():
    if startup_problem:
        return JSONResponse({"ok": False, "problem": startup_problem}, status_code=503)
    return {"ok": True}
