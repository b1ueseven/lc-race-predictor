"""Spreadsheet import endpoints (preview, then commit)."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import athletic, importer
from ..db import get_db
from ..models import Athlete
from ..seasons import chosen_season, label
from ..security import Ctx, current
from ..services import refresh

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
        db.flush()
        for athlete_id in result["athletes_changed"]:
            a = db.get(Athlete, athlete_id)
            if a and a.team_id == ctx.team_id:
                refresh(db, a, f"import:{kind}")
        db.commit()
    return result


# ---- Athletic.net season page, pasted ---------------------------------------

class SeasonPaste(BaseModel):
    text: str = Field(max_length=athletic.MAX_CHARS)
    kind: str
    year: int
    sex: str
    # Pasted name -> athlete id, "new" (add to roster) or "skip". Only needed for names that didn't match.
    choices: dict[str, int | str] = {}


@router.get("/athletic/seasons")
def athletic_seasons(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    choices = athletic.season_choices(date.today())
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
        p = athletic.plan(db, ctx.team_id, body.text, body.kind, body.year, body.sex, date.today())
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    return {k: v for k, v in p.items() if not k.startswith("_")}


@router.post("/athletic/commit")
def athletic_commit(body: SeasonPaste, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    try:
        result = athletic.save(db, ctx.team_id, ctx.coach.id, body.text, body.kind, body.year, body.sex,
                               body.choices, date.today())
    except ValueError as err:
        db.rollback()
        raise HTTPException(422, str(err)) from err
    db.flush()
    for athlete_id in result["athletes_changed"]:
        a = db.get(Athlete, athlete_id)
        if a and a.team_id == ctx.team_id:
            refresh(db, a, "import:athletic")
    db.commit()
    return result
