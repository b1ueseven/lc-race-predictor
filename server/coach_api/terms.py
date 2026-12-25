"""The Terms of Use and Privacy Policy a coach agrees to, and the record of who agreed to which version.

Off until VERSION is set. To turn it on: put the approved wording in legal/terms.md and legal/privacy.md, and set
VERSION to the day it takes effect. A test refuses wording that still has [brackets] in it. While it's on:

* a new team can't be created without agreeing;
* every other coach is asked once, the next time they open Gressen, and again whenever VERSION changes;
* a team's data is always in the models, so the switch on Team Settings goes away. A team that had opted out is
  included once its head coach agrees, and the page they agree on says so.

A head coach who doesn't agree can still download or delete the team. Edit the wording only together with VERSION:
each record keeps a hash of the exact text that was agreed to, and the text itself is in the git history.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Coach, Membership, TermsAgreement

VERSION: str | None = None  # "2027-02-01": the day this wording takes effect
FOLDER = Path(__file__).with_name("legal")
DOCS = ("terms", "privacy")


def text(doc: str) -> str:
    return (FOLDER / f"{doc}.md").read_text(encoding="utf-8")


def digest() -> str:
    return hashlib.sha256("\0".join(text(d) for d in DOCS).encode()).hexdigest()


def agreed(db: Session, coach_id: int, team_id: int) -> bool:
    """Whether this coach has nothing left to agree to."""
    return VERSION is None or db.scalar(select(TermsAgreement.id).where(
        TermsAgreement.coach_id == coach_id, TermsAgreement.team_id == team_id,
        TermsAgreement.version == VERSION).limit(1)) is not None


def check(version: str) -> None:
    """Refuse unless the coach agreed to the wording in use now."""
    if VERSION is None or version == VERSION:
        return
    if version:
        raise HTTPException(409, "The Terms of Use have changed. Reload the page to see the new ones.")
    raise HTTPException(422, "Agree to the Terms of Use and Privacy Policy to continue.")


def record(db: Session, coach: Coach, m: Membership) -> None:
    """Save that this coach agreed, which for a head coach also puts the team's data in the models. The caller commits."""
    if VERSION is None or agreed(db, coach.id, m.team_id):
        return
    db.add(TermsAgreement(team_id=m.team_id, coach_id=coach.id, coach_name=coach.name, role=m.role,
                          version=VERSION, digest=digest()))
    if m.role == "head":
        m.team.share_for_models = True
