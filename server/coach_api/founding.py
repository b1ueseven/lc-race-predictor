"""Founding teams: the first teams to sign up, free for a set time.

* A coach **requests a spot** (founding_requests). The app's owner (OWNER_EMAIL) approves it, which makes a
  set-up link and holds a spot. The coach sets up the team from the link, and the team is recorded with the
  day its free time ends (founding_teams).
* **Spots taken** are founding teams plus approved coaches who haven't set up yet. Once every spot is taken
  nothing more can be approved, so waiting requests are the waitlist until a spot opens or the owner adds more.
* The owner's own team carries the founding mark too, but takes no spot and has no end date (no founding_teams row).
* Teams that joined by invite code aren't founding teams and take no spot.
* The number of spots and the free time are settings (founding_settings). A new free time applies to
  coaches approved after the change; everyone else keeps what they were promised.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import mailer
from .config import settings
from .models import Coach, FoundingRequest, FoundingSettings, FoundingTeam, Membership, utcnow

MAX_WAITING = 500  # requests kept at once, so a flood of fake ones can't fill the database
NOTICES_A_DAY = 20  # emails to the owner about new requests, so that flood can't use up the email plan either


def is_owner(ctx) -> bool:
    return bool(settings.owner_email) and not ctx.demo and ctx.coach.email == settings.owner_email


def offer(db: Session, lock: bool = False) -> FoundingSettings:
    """The current offer. lock: hold it until commit, so two changes at once can't both take the last spot."""
    row = db.get(FoundingSettings, 1, with_for_update=lock)
    return row or FoundingSettings(id=1, open=False, spots=10, free_months=24)


def held(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(FoundingRequest).where(FoundingRequest.token.is_not(None)))


def taken(db: Session) -> int:
    return held(db) + db.scalar(select(func.count()).select_from(FoundingTeam))


def free_until(db: Session, team_id: int) -> date | None:
    row = db.get(FoundingTeam, team_id)
    return row.free_until if row else None


def is_founding(db: Session, team_id: int) -> bool:
    """Whether the team carries the founding mark: it took a spot, or the owner is on it."""
    if db.get(FoundingTeam, team_id):
        return True
    return bool(settings.owner_email) and db.scalar(
        select(Membership.id).join(Coach, Coach.id == Membership.coach_id)
        .where(Membership.team_id == team_id, Coach.email == settings.owner_email)) is not None


def add_months(d: date, months: int) -> date:
    year, month = divmod(d.year * 12 + d.month - 1 + months, 12)
    return date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1]))


def length(months: int) -> str:
    n, unit = (months // 12, "year") if months % 12 == 0 else (months, "month")
    return f"{n} {unit}{'' if n == 1 else 's'}"


# ---- emails ------------------------------------------------------------------

def _line(text: str) -> str:
    """What a stranger typed, on one line."""
    return " ".join(text.split())


def tell_owner(db: Session, r: FoundingRequest, waitlist: bool) -> None:
    """Email the owner about a new request. Quiet after NOTICES_A_DAY; the page lists them all."""
    since = utcnow() - timedelta(days=1)
    today = db.scalar(select(func.count()).select_from(FoundingRequest).where(FoundingRequest.created_at > since))
    if not settings.owner_email or not mailer.ready() or today > NOTICES_A_DAY:
        return
    team, did = _line(r.team_name), "joined the waitlist" if waitlist else "requested a spot"
    mailer.send(settings.owner_email, mailer.message(
        f"{team} {did}", f"{team} {did}", [f"{_line(r.name)} ({r.email}) {did} as a founding team."],
        button=("Review Requests", mailer.app_link("/founding"))))


def send_link(r: FoundingRequest) -> bool:
    """Email an approved coach their set-up link. False: the owner has to send it."""
    return mailer.ready() and mailer.send(r.email, mailer.message(
        "Your Gressen spot is ready", "Your founding team spot is ready",
        [f"Hi {_line(r.name)},",
         f"Set up your team to get started. Founding teams use Gressen free for {length(r.free_months)}."],
        button=("Set Up Your Team", mailer.app_link(f"/join#{r.token}")),
        after=["The link is only for you, and it works once."]))
