"""Settings, read from environment variables.

DATABASE_URL   SQLAlchemy URL. Default: a local SQLite file. In production
               this is the Supabase Postgres connection string.
SECRET_KEY     Signs login tokens in local auth mode. Must be set in production.
AUTH_MODE      "local" (accounts stored in this database) or "supabase"
               (Supabase Auth issues the tokens; set SUPABASE_JWT_SECRET).
SIGNUP_CODE    Invite code needed to set up a new team (unset: open sign-up).
TEAM_TIMEZONE  Time zone that decides when a race day has passed (coach picks
               lock then). Default America/Los_Angeles.
CRON_SECRET    When set, the weekly calendar check only answers a scheduler that
               sends it (Vercel does so by itself).
MODEL_OWNER_EMAIL  The one head coach who can download every included team's
               de-identified results to update the models (unset: nobody).
OWNER_EMAIL    The login email of whoever runs Gressen. That coach alone gets the
               Founding Teams page (unset: nobody).
COOKIE_SECURE  "1" in production so the login cookie is only sent over HTTPS
               (the default on Vercel).
RESEND_API_KEY, EMAIL_FROM, APP_URL  Email to coaches (mailer.py): the Resend
               key, the sender ("Gressen <hello@example.com>") and the web
               app's address for links. Unset: no email, no reset by email.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get(
        "DATABASE_URL", "sqlite:///./data/coach.db"))
    secret_key: str = field(default_factory=lambda: os.environ.get("SECRET_KEY", "dev-only-secret-change-me-in-production-0000"))
    auth_mode: str = field(default_factory=lambda: os.environ.get("AUTH_MODE", "local"))
    supabase_jwt_secret: str = field(default_factory=lambda: os.environ.get("SUPABASE_JWT_SECRET", ""))
    cookie_secure: bool = field(default_factory=lambda: os.environ.get(
        "COOKIE_SECURE", "1" if os.environ.get("VERCEL") else "0") == "1")
    # When set, creating a new team needs this code (head coaches added by a
    # head coach don't). Unset: anyone can set up a team.
    signup_code: str = field(default_factory=lambda: os.environ.get("SIGNUP_CODE", "").strip())
    team_timezone: str = field(default_factory=lambda: os.environ.get("TEAM_TIMEZONE", "America/Los_Angeles"))
    cron_secret: str = field(default_factory=lambda: os.environ.get("CRON_SECRET", "").strip())
    model_owner_email: str = field(default_factory=lambda: os.environ.get("MODEL_OWNER_EMAIL", "").strip().lower())
    owner_email: str = field(default_factory=lambda: os.environ.get("OWNER_EMAIL", "").strip().lower())
    token_hours: int = field(default_factory=lambda: int(os.environ.get("TOKEN_HOURS", "12")))
    resend_api_key: str = field(default_factory=lambda: os.environ.get("RESEND_API_KEY", "").strip())
    email_from: str = field(default_factory=lambda: os.environ.get("EMAIL_FROM", "").strip())
    app_url: str = field(default_factory=lambda: os.environ.get("APP_URL", "").strip().rstrip("/"))


settings = Settings()
