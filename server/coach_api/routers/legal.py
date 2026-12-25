"""The wording coaches agree to, readable by anyone (terms.py). Nothing here until it is switched on."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import terms

router = APIRouter(prefix="/legal", tags=["legal"])


@router.get("/{doc}")
def read(doc: str):
    if terms.VERSION is None or doc not in terms.DOCS:
        raise HTTPException(404, "Not found.")
    return {"version": terms.VERSION, "text": terms.text(doc)}
