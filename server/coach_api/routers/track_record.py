"""The team's track record page: the app's predictions against real results (see track_record.py)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import coach_inputs as C
from .. import track_record as T
from ..db import get_db
from ..models import Season
from ..security import Ctx, current

router = APIRouter(tags=["track record"])


@router.get("/track-record")
def track_record(season_id: int | None = None, sex: Literal["M", "F"] | None = None,
                 event: Literal["100m", "200m", "400m", "800m", "1600m"] | None = None,
                 ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    if season_id is not None:
        season = db.get(Season, season_id)
        if season is None or season.team_id != ctx.team_id:
            raise HTTPException(404, "Season not found.")
    return T.build(db, ctx.team_id, C.today_local(), season_id, sex, event)
