"""Team home page: summary lists, banner and logo images, and the team's standards."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from .. import coach_inputs as C
from .. import team_home as H
from ..db import get_db
from ..events import EVENTS
from ..models import TeamBannerView, TeamProfile, TeamStandard
from ..security import Ctx, current

router = APIRouter(prefix="/team", tags=["team"])

# The browser shrinks photos before upload (web/lib/images.ts), so real uploads are a few
# hundred KB; this cap also stays under Vercel's 4.5 MB request limit.
MAX_IMAGE_BYTES = 2_500_000
KINDS = ("banner", "logo")


def image_type(data: bytes) -> str | None:
    """PNG, JPEG or WebP, judged by the file's first bytes (never by what the upload claims)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _profile(db: Session, team_id: int, create: bool = False) -> TeamProfile | None:
    row = db.get(TeamProfile, team_id)
    if row is None and create:
        row = TeamProfile(team_id=team_id, banner_position=50)
        db.add(row)
        db.flush()
    return row


def profile_out(row: TeamProfile | None, view: TeamBannerView | None = None) -> dict:
    if row is None:
        return {"tagline": None, "location": None, "has_banner": False, "has_logo": False,
                "banner_position": 50, "banner_x": 50.0, "banner_zoom": 1.0, "version": 0}
    return {"tagline": row.tagline, "location": row.location, "has_banner": bool(row.banner_type),
            "has_logo": bool(row.logo_type), "banner_position": view.y if view else row.banner_position,
            "banner_x": view.x if view else 50.0, "banner_zoom": view.zoom if view else 1.0,
            "version": int(row.updated_at.timestamp()) if row.updated_at else 0}


def _out(db: Session, team_id: int) -> dict:
    return profile_out(_profile(db, team_id), db.get(TeamBannerView, team_id))


def _set_view(db: Session, team_id: int, x: float = 50.0, y: float = 50.0, zoom: float = 1.0) -> None:
    view = db.get(TeamBannerView, team_id)
    if view is None:
        view = TeamBannerView(team_id=team_id)
        db.add(view)
    view.x, view.y, view.zoom = x, y, zoom


@router.get("/home")
def team_home(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    data = H.home(db, ctx.team_id, C.today_local())
    db.commit()  # current_season may have created this season's row
    return {"team": {"name": ctx.membership.team.name, **_out(db, ctx.team_id)}, **data}


class ProfilePatch(BaseModel):
    tagline: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    # The banner's focal point (0-100 across and down) and zoom (1 fills the banner, up to 3).
    banner_position: float | None = Field(default=None, ge=0, le=100)
    banner_x: float | None = Field(default=None, ge=0, le=100)
    banner_zoom: float | None = Field(default=None, ge=1, le=3)


@router.patch("/profile")
def update_profile(body: ProfilePatch, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    row = _profile(db, ctx.team_id, create=True)
    changes = body.model_dump(exclude_unset=True)
    for k in ("tagline", "location"):
        if k in changes:
            setattr(row, k, (changes[k] or "").strip() or None)
    view_keys = {"banner_position", "banner_x", "banner_zoom"}
    if view_keys & {k for k, v in changes.items() if v is not None}:
        old = profile_out(row, db.get(TeamBannerView, ctx.team_id))
        new = {k: changes[k] if changes.get(k) is not None else old[k] for k in view_keys}
        _set_view(db, ctx.team_id, new["banner_x"], new["banner_position"], new["banner_zoom"])
        row.banner_position = round(new["banner_position"])
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _out(db, ctx.team_id)


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(404, "Not found.")
    return kind


@router.put("/images/{kind}")
async def upload_image(kind: str, request: Request, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """Upload the banner or logo as the raw image body (PNG, JPEG or WebP)."""
    _kind(kind)
    data = await request.body()
    if not data:
        raise HTTPException(400, "Choose an image to upload.")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "That image is too large. Try one under 2.5 MB.")
    media = image_type(data)
    if media is None:
        raise HTTPException(415, "Use a PNG, JPEG or WebP image.")
    row = _profile(db, ctx.team_id, create=True)
    setattr(row, kind, data)
    setattr(row, f"{kind}_type", media)
    if kind == "banner":  # a new photo starts centred and unzoomed
        _set_view(db, ctx.team_id)
        row.banner_position = 50
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _out(db, ctx.team_id)


@router.delete("/images/{kind}")
def delete_image(kind: str, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    _kind(kind)
    row = _profile(db, ctx.team_id)
    if row is not None:
        setattr(row, kind, None)
        setattr(row, f"{kind}_type", None)
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
    return _out(db, ctx.team_id)


@router.get("/images/{kind}")
def get_image(kind: str, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The image, for the team's own coaches only. Links carry ?v=<version>, so the browser may keep it."""
    _kind(kind)
    row = db.scalar(select(TeamProfile).where(TeamProfile.team_id == ctx.team_id)
                    .options(undefer(getattr(TeamProfile, kind))))
    data = getattr(row, kind) if row is not None else None
    if not data:
        raise HTTPException(404, "No image yet.")
    return Response(content=bytes(data), media_type=getattr(row, f"{kind}_type"),
                    headers={"Cache-Control": "private, max-age=31536000, immutable"})


# ---- standards -------------------------------------------------------------

class StandardIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    event: str
    sex: str | None = None
    mark: float = Field(gt=0, lt=36000)

    @field_validator("event")
    @classmethod
    def _event(cls, v: str) -> str:
        if v not in EVENTS:
            raise ValueError("Unknown event.")
        return v

    @field_validator("sex")
    @classmethod
    def _sex(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in ("M", "F"):
            raise ValueError("Pick Boys, Girls, or both.")
        return v


def _standard_out(s: TeamStandard) -> dict:
    return {"id": s.id, "name": s.name, "event": s.event, "sex": s.sex, "mark": s.mark}


@router.get("/standards")
def list_standards(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    rows = db.scalars(select(TeamStandard).where(TeamStandard.team_id == ctx.team_id)
                      .order_by(TeamStandard.event, TeamStandard.id)).all()
    return [_standard_out(s) for s in rows]


@router.post("/standards")
def add_standard(body: StandardIn, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    s = TeamStandard(team_id=ctx.team_id, name=body.name.strip(), event=body.event, sex=body.sex, mark=body.mark)
    db.add(s)
    db.commit()
    return _standard_out(s)


@router.delete("/standards/{standard_id}")
def delete_standard(standard_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    s = db.get(TeamStandard, standard_id)
    if s is None or s.team_id != ctx.team_id:
        raise HTTPException(404, "Qualifying mark not found.")
    db.delete(s)
    db.commit()
    return {"ok": True}
