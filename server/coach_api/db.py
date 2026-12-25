"""Database engine and session."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from .config import settings
from .demo import demo_mode, open_session


class Base(DeclarativeBase):
    pass


def normalize_url(url: str) -> str:
    """Accept the plain postgres:// string Supabase shows and use the psycopg 3 driver."""
    url = url.strip().strip('"').strip("'")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str):
    url = normalize_url(url)
    kwargs = {}
    if url.startswith("postgresql"):
        # Serverless functions + Supabase's transaction pooler (port 6543): no client-side
        # pool, and no prepared statements (they don't survive a pooled connection).
        kwargs["poolclass"] = NullPool
        kwargs["connect_args"] = {"prepare_threshold": None}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        path = url.removeprefix("sqlite:///")
        if path and path != ":memory:" and not url.startswith("sqlite://:"):
            try:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            except OSError:  # read-only file system (e.g. a serverless host without DATABASE_URL)
                pass
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        sqlite_setup(engine)
    return engine


def sqlite_setup(engine) -> None:
    """Foreign keys on, and real transactions so savepoints (used by imports) roll back properly."""
    @event.listens_for(engine, "connect")
    def _connect(dbapi_conn, _):
        dbapi_conn.isolation_level = None
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    @event.listens_for(engine, "begin")
    def _begin(conn):
        conn.exec_driver_sql("BEGIN")


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_app_db():
    """The app's database, whoever is asking: logging in, signing up, shared report links, scheduled jobs."""
    _look_for_weights()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _look_for_weights() -> None:
    from .live_models import look  # here, because it needs the tables, which need this file
    look()


def get_db(demo: bool = Depends(demo_mode)):
    """The database for this visitor: the app's own, or for someone looking at the demo team, the demo's (demo.py)."""
    _look_for_weights()
    db = open_session() if demo else SessionLocal()
    try:
        yield db
    finally:
        db.close()


INIT_LOCK_ID = 7_314_001  # any constant: serialises table creation across server instances


def init_db(bind=None) -> None:
    """Create missing tables. Safe when several server instances start at once."""
    from . import models  # noqa: F401  (register tables)
    bind = bind or engine
    if bind.dialect.name != "postgresql":
        Base.metadata.create_all(bind=bind)
        return
    with bind.begin() as conn:
        # Held until this transaction ends, so a second instance waits here and
        # then finds the tables already made instead of racing to create them.
        conn.exec_driver_sql(f"SELECT pg_advisory_xact_lock({INIT_LOCK_ID})")
        Base.metadata.create_all(bind=conn)
