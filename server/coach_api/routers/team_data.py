"""Download or delete everything stored about a team (team_data.py). Head coaches only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import login_limit
from .. import team_data as T
from ..coach_inputs import today_local
from ..config import settings
from ..db import get_db
from ..models import Coach, Membership, Team
from ..schemas import TeamDelete
from ..security import COOKIE, DEVICE_COOKIE, Ctx, leaving_head_coach, verify_password
from .auth import _local_only

router = APIRouter(prefix="/team", tags=["team"])
CHUNK = 256 * 1024


@router.get("/export")
def download(ctx: Ctx = Depends(leaving_head_coach), db: Session = Depends(get_db)):
    team, day = db.get(Team, ctx.team_id), today_local().isoformat()
    data = T.export_zip(db, team, day)
    # In pieces, because the host limits the size of a response sent whole.
    return StreamingResponse((data[i:i + CHUNK] for i in range(0, len(data), CHUNK)), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{T.file_name(team, day)}"'})


def _same(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


@router.post("/delete")
def delete(body: TeamDelete, response: Response, ctx: Ctx = Depends(leaving_head_coach), db: Session = Depends(get_db)):
    """Permanently delete the team. Needs its name typed out and the head coach's password."""
    _local_only()
    if not _same(body.team_name, ctx.membership.team.name):
        raise HTTPException(422, "That doesn't match your team's name.")
    if settings.owner_email and db.scalar(select(Coach.id).join(Membership, Membership.coach_id == Coach.id)
                                          .where(Membership.team_id == ctx.team_id, Coach.email == settings.owner_email)):
        raise HTTPException(409, "This team has the account that runs Gressen, so it can't be deleted here.")
    limit_key = login_limit.key("change", str(ctx.coach.id))
    left = login_limit.start_try(db, limit_key)
    if not verify_password(body.password, ctx.coach.password_hash):
        raise HTTPException(400, login_limit.wrong("Your password isn't right.", left))
    login_limit.clear(db, limit_key)
    T.delete_team(db, ctx.team_id)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(DEVICE_COOKIE, path="/")
    return {"ok": True}
