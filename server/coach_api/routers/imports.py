"""Spreadsheet import endpoints (preview, then commit)."""

from __future__ import annotations

import json
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import athletic, fix_dates, importer
from .. import meet_results as MR
from .. import coach_inputs as C
from ..db import get_db
from ..seasons import chosen_season, label
from ..security import Ctx, current
from ..services import refresh_many

router = APIRouter(prefix="/imports", tags=["imports"])
MAX_BYTES = 10 * 1024 * 1024


async def _read(file: UploadFile) -> bytes:
    content = await file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 10 MB.")
    return content


def _kind(kind: str) -> str:
    if kind not in importer.FIELDS:
        raise HTTPException(422, f"Import type must be one of {', '.join(importer.FIELDS)}.")
    return kind


@router.post("/preview")
async def preview(kind: str = Form(...), file: UploadFile = File(...), sheet: str | None = Form(None),
                  ctx: Ctx = Depends(current)):
    content = await _read(file)
    try:
        sheets, chosen, headers, rows = importer.read_table(file.filename or "", content, sheet, _kind(kind))
    except importer.ImportError_ as err:
        raise HTTPException(422, str(err)) from err
    sample = [[None if c is None else str(c) for c in r] for r in rows[:10]]
    return {"sheets": sheets, "sheet": chosen, "headers": headers, "row_count": len(rows),
            "sample": sample, "fields": list(importer.FIELDS[kind]),
            "suggested": importer.suggest_mapping(kind, headers)}


@router.post("/commit")
async def commit(kind: str = Form(...), file: UploadFile = File(...), mapping: str = Form(...),
                 sheet: str | None = Form(None), dry_run: bool = Form(False),
                 ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    content = await _read(file)
    try:
        cols = {k: (int(v) if v is not None else None) for k, v in json.loads(mapping).items()}
    except (ValueError, TypeError, AttributeError) as err:
        raise HTTPException(422, "Bad column mapping.") from err
    try:
        _, _, headers, rows = importer.read_table(file.filename or "", content, sheet, _kind(kind))
        result = importer.commit(db, ctx.team_id, ctx.coach.id, kind, headers, rows, cols, dry_run)
    except importer.ImportError_ as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    if not dry_run:
        refresh_many(db, ctx.team_id, result["athletes_changed"], f"import:{kind}")
        db.commit()
    return result


# ---- Athletic.net season page, pasted ---------------------------------------

class SeasonPaste(BaseModel):
    text: str = Field(max_length=athletic.MAX_CHARS)
    kind: str
    year: int
    sex: str  # M, F, or auto to go by the roster (preview only)
    # Pasted name -> athlete id, "new" (add to roster) or "skip". Only needed for names that didn't match.
    choices: dict[str, int | str] = {}


@router.get("/athletic/seasons")
def athletic_seasons(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    choices = athletic.season_choices(C.today_local())
    for c in choices:
        c["label"] = label(c["name"])
    chosen = chosen_season(db, ctx.team_id)
    if chosen is not None and any(c["name"] == chosen.name for c in choices):
        for c in choices:
            c["default"] = c["name"] == chosen.name
    return choices


@router.post("/athletic/preview")
def athletic_preview(body: SeasonPaste, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        p = athletic.plan(db, ctx.team_id, body.text, body.kind, body.year, body.sex, C.today_local())
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    return {k: v for k, v in p.items() if not k.startswith("_")}


@router.post("/athletic/commit")
def athletic_commit(body: SeasonPaste, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    if body.sex == "auto":
        raise HTTPException(422, "Choose boys or girls.")
    try:
        result = athletic.save(db, ctx.team_id, ctx.coach.id, body.text, body.kind, body.year, body.sex,
                               body.choices, C.today_local())
    except ValueError as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    refresh_many(db, ctx.team_id, result["athletes_changed"], "import:athletic")
    db.commit()
    return result


# ---- one meet's results, pasted ---------------------------------------------

class MeetPaste(BaseModel):
    text: str = Field(max_length=MR.MAX_CHARS)
    date: date
    meet: str | None = Field(default=None, max_length=200)
    venue: Literal["outdoor", "indoor", "xc"] = "outdoor"
    skip: list[tuple[int, str, float]] = []  # (athlete id, event, time) the coach unticked


@router.post("/meet/preview")
def meet_preview(body: MeetPaste, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        p = MR.plan(db, ctx.team_id, body.text, body.date, body.venue, C.today_local())
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    db.rollback()  # preview only: drop a season row it may have created
    return MR.public(p)


@router.post("/meet/commit")
def meet_commit(body: MeetPaste, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        result = MR.save(db, ctx.team_id, ctx.coach.id, body.text, body.date, (body.meet or "").strip() or None,
                         body.venue, C.today_local(), {(a, e, m) for a, e, m in body.skip})
    except ValueError as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    refresh_many(db, ctx.team_id, result["athletes_changed"], "import:meet")
    db.commit()
    return result


# ---- estimated dates --------------------------------------------------------

class RealDate(BaseModel):
    mark_ids: list[int] = Field(min_length=1, max_length=fix_dates.MAX_AT_ONCE)
    date: date
    meet: str | None = Field(default=None, max_length=200)


@router.get("/dates")
def estimated_dates(season_id: int | None = None, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    return fix_dates.overview(db, ctx.team_id, season_id, C.today_local())


@router.post("/dates")
def set_real_date(body: RealDate, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        changed = fix_dates.set_date(db, ctx.team_id, body.mark_ids, body.date, (body.meet or "").strip() or None,
                                     C.today_local())
    except ValueError as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    refresh_many(db, ctx.team_id, changed, "dates")
    db.commit()
    return {"fixed": len(set(body.mark_ids)), "athletes": len(changed)}
