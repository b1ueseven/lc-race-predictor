"""FastAPI app. Run: uvicorn coach_api.main:app --reload (from the api/ folder)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import settings
from .db import init_db
from .routers import athletes, auth, imports


@asynccontextmanager
async def lifespan(_app):
    if settings.cookie_secure and settings.secret_key.startswith("dev-only"):
        raise RuntimeError("Set SECRET_KEY before running in production.")
    if os.environ.get("VERCEL") and settings.database_url.startswith("sqlite"):
        raise RuntimeError("Set DATABASE_URL to the Supabase connection string.")
    init_db()
    yield


app = FastAPI(title="Coach app API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(athletes.router)
app.include_router(imports.router)


@app.middleware("http")
async def no_store(request, call_next):
    # Athlete data must not sit in shared or browser caches.
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


@app.get("/health")
def health():
    return {"ok": True}
