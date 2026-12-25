"""Download every included team's de-identified results, to update the shared models (training.py)."""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..security import Ctx, head_coach
from ..training import export_zip, is_model_owner

router = APIRouter(prefix="/training", tags=["training"])


@router.get("/export")
def download(ctx: Ctx = Depends(head_coach), db: Session = Depends(get_db)):
    """Only for the coach named in MODEL_OWNER_EMAIL. To everyone else this page doesn't exist."""
    if not is_model_owner(ctx):
        raise HTTPException(404, "Not Found")
    secret = os.environ.get("TRAINING_KEY", "").strip()
    if not secret:
        raise HTTPException(503, "Set TRAINING_KEY on the server first (docs/DEPLOY.md).")
    return Response(export_zip(db, secret), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="gressen-model-data.zip"'})
