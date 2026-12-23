"""Meet planner: meets, their entries with predicted times, and relay legs (see meets.py)."""

from __future__ import annotations

from datetime import date as Date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import meets as M
from ..db import get_db
from ..events import EVENTS
from ..models import Athlete, Meet, MeetCalendarRef, MeetEntry, MeetRelay, MeetRules
from ..schemas import _sex
from ..security import Ctx, current

router = APIRouter(tags=["meets"])


class MeetBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    date: Date
    venue: str = "outdoor"
    championship: bool = False
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("venue")
    @classmethod
    def _venue(cls, v):
        if v not in ("outdoor", "indoor"):
            raise ValueError("Venue must be outdoor or indoor.")
        return v


class EntriesBody(BaseModel):
    event: str
    athlete_ids: list[int] = Field(max_length=500)

    @field_validator("event")
    @classmethod
    def _event(cls, v):
        if v not in EVENTS:
            raise ValueError(f"Unknown event {v!r}.")
        return v


class RelayBody(BaseModel):
    relay: str
    sex: str
    squad: str = Field(default="A", min_length=1, max_length=10)
    running_start: float | None = Field(default=None, ge=-10, le=5)

    @field_validator("relay")
    @classmethod
    def _relay(cls, v):
        if v not in M.RELAYS:
            raise ValueError("Relay must be 4x100, 4x200, 4x400 or 4x800.")
        return v

    _v_sex = field_validator("sex")(classmethod(lambda cls, v: _sex(v)))


class EventLimitBody(BaseModel):
    event_limit: int | None = Field(ge=1, le=20)  # null: no limit


class RelayPatch(BaseModel):
    legs: list[int | None] | None = Field(default=None, max_length=M.LEGS)
    squad: str | None = Field(default=None, min_length=1, max_length=10)
    running_start: float | None = Field(default=None, ge=-10, le=5)


def _meet(db: Session, ctx: Ctx, meet_id: int) -> Meet:
    m = db.get(Meet, meet_id)
    if m is None or m.team_id != ctx.team_id:
        raise HTTPException(404, "Meet not found.")
    return m


def _relay(db: Session, meet: Meet, relay_id: int) -> MeetRelay:
    r = db.get(MeetRelay, relay_id)
    if r is None or r.meet_id != meet.id:
        raise HTTPException(404, "Relay not found.")
    return r


def _team_athletes(db: Session, team_id: int) -> list[Athlete]:
    return db.scalars(select(Athlete).where(Athlete.team_id == team_id)
                      .order_by(Athlete.last_name, Athlete.first_name)).all()


def _meet_out(m: Meet, entries: int = 0, relays: int = 0) -> dict:
    return {"id": m.id, "name": m.name, "date": m.date.isoformat(), "venue": m.venue,
            "championship": m.championship, "notes": m.notes, "entries": entries, "relays": relays}


@router.get("/meets")
def list_meets(ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    meets = db.scalars(select(Meet).where(Meet.team_id == ctx.team_id).order_by(Meet.date.desc())).all()
    ids = [m.id for m in meets]
    ec: dict[int, int] = {}
    rc: dict[int, int] = {}
    if ids:
        for mid in db.scalars(select(MeetEntry.meet_id).where(MeetEntry.meet_id.in_(ids))).all():
            ec[mid] = ec.get(mid, 0) + 1
        for mid in db.scalars(select(MeetRelay.meet_id).where(MeetRelay.meet_id.in_(ids))).all():
            rc[mid] = rc.get(mid, 0) + 1
    return {"today": M.C.today_local().isoformat(),
            "meets": [_meet_out(m, ec.get(m.id, 0), rc.get(m.id, 0)) for m in meets]}


@router.post("/meets")
def create_meet(body: MeetBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = Meet(team_id=ctx.team_id, created_by=ctx.coach.id, **body.model_dump())
    db.add(m)
    db.commit()
    return _meet_out(m)


@router.put("/meets/{meet_id}")
def update_meet(meet_id: int, body: MeetBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    db.commit()
    return _meet_out(m)


@router.put("/event-limit")
def set_event_limit(body: EventLimitBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The team's limit on events per athlete at a meet, for every meet."""
    rules = db.get(MeetRules, ctx.team_id)
    if rules is None:
        rules = MeetRules(team_id=ctx.team_id)
        db.add(rules)
    rules.event_limit = body.event_limit
    db.commit()
    return {"event_limit": rules.event_limit}


@router.delete("/meets/{meet_id}")
def delete_meet(meet_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    for model in (MeetEntry, MeetRelay):  # explicit, for databases without foreign key cascades
        for row in db.scalars(select(model).where(model.meet_id == m.id)).all():
            db.delete(row)
    db.execute(delete(MeetCalendarRef).where(MeetCalendarRef.meet_id == m.id))
    db.delete(m)
    db.commit()
    return {"ok": True}


def _plan(db: Session, ctx: Ctx, m: Meet) -> M.Planner:
    return M.Planner(db, m, _team_athletes(db, ctx.team_id))


@router.get("/meets/{meet_id}")
def meet_plan(meet_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    """The meet with every entry's predicted time and every relay's legs and estimate."""
    m = _meet(db, ctx, meet_id)
    plan = _plan(db, ctx, m)
    entries = db.scalars(select(MeetEntry).where(MeetEntry.meet_id == m.id)).all()
    relays = db.scalars(select(MeetRelay).where(MeetRelay.meet_id == m.id)
                        .order_by(MeetRelay.relay, MeetRelay.sex.desc(), MeetRelay.squad, MeetRelay.id)).all()
    events = M.events_by_athlete(entries, relays)
    limit = M.event_limit(db, ctx.team_id)
    rows = M.entry_rows(db, plan, entries)
    for r in rows:
        r["events_at_meet"] = len(events.get(r["athlete_id"], []))
    relay_rows = [M.relay_row(plan, r) for r in relays]
    for r in relay_rows:
        for leg in r["legs"]:
            if leg:
                leg["events_at_meet"] = len(events.get(leg["athlete_id"], []))
    return {**_meet_out(m, len(entries), len(relays)), "as_of": plan.as_of.isoformat(),
            "today": plan.today.isoformat(), "upcoming": m.date >= plan.today,
            "entries": rows, "relay_teams": relay_rows,
            "relay_defaults": M.RUNNING_START, "event_limit": limit,
            "over_limit": M.over_limit(plan, events, limit)}


@router.get("/meets/{meet_id}/candidates")
def meet_candidates(meet_id: int, event: str, sex: str | None = None, ctx: Ctx = Depends(current),
                    db: Session = Depends(get_db)):
    """Every active athlete (of one sex, if given) ranked by predicted time in the event."""
    m = _meet(db, ctx, meet_id)
    if event not in EVENTS:
        raise HTTPException(422, f"Unknown event {event!r}.")
    plan = _plan(db, ctx, m)
    entered = set(db.scalars(select(MeetEntry.athlete_id).where(MeetEntry.meet_id == m.id,
                                                                MeetEntry.event == event)).all())
    rows = M.candidates(plan, event, _sex(sex) if sex else None)
    return [{**r, "entered": r["athlete_id"] in entered} for r in rows]


@router.post("/meets/{meet_id}/entries")
def add_entries(meet_id: int, body: EntriesBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    own = {a.id for a in _team_athletes(db, ctx.team_id)}
    have = set(db.scalars(select(MeetEntry.athlete_id).where(MeetEntry.meet_id == m.id,
                                                             MeetEntry.event == body.event)).all())
    added = 0
    for aid in dict.fromkeys(body.athlete_ids):
        if aid not in own:
            raise HTTPException(404, "Athlete not found.")
        if aid not in have:
            db.add(MeetEntry(meet_id=m.id, athlete_id=aid, event=body.event))
            added += 1
    db.commit()
    return {"added": added}


@router.delete("/meets/{meet_id}/entries/{entry_id}")
def remove_entry(meet_id: int, entry_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    e = db.get(MeetEntry, entry_id)
    if e is None or e.meet_id != m.id:
        raise HTTPException(404, "Entry not found.")
    db.delete(e)
    db.commit()
    return {"ok": True}


@router.post("/meets/{meet_id}/relays")
def add_relay(meet_id: int, body: RelayBody, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    start = body.running_start if body.running_start is not None else M.RUNNING_START[body.relay]
    r = MeetRelay(meet_id=m.id, relay=body.relay, sex=body.sex, squad=body.squad.strip(),
                  legs=[None] * M.LEGS, running_start=start)
    db.add(r)
    db.commit()
    return {"id": r.id}


@router.patch("/meets/{meet_id}/relays/{relay_id}")
def update_relay(meet_id: int, relay_id: int, body: RelayPatch, ctx: Ctx = Depends(current),
                 db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    r = _relay(db, m, relay_id)
    if body.legs is not None:
        athletes = {a.id: a for a in _team_athletes(db, ctx.team_id)}
        legs = list(body.legs) + [None] * (M.LEGS - len(body.legs))
        chosen = [a for a in legs if a is not None]
        if len(chosen) != len(set(chosen)):
            raise HTTPException(422, "An athlete can run only one leg of a relay.")
        for aid in chosen:
            if aid not in athletes:
                raise HTTPException(404, "Athlete not found.")
            if athletes[aid].sex != r.sex:
                raise HTTPException(422, f"{athletes[aid].name} isn't on the {'girls' if r.sex == 'F' else 'boys'} team.")
        r.legs = legs
    if body.squad is not None:
        r.squad = body.squad.strip()
    if body.running_start is not None:
        r.running_start = body.running_start
    db.commit()
    return {"ok": True}


@router.post("/meets/{meet_id}/relays/{relay_id}/fill")
def fill_relay(meet_id: int, relay_id: int, skip_other_relays: bool = False, ctx: Ctx = Depends(current),
               db: Session = Depends(get_db)):
    """Put the four fastest predicted athletes on the relay, fastest first.

    Always skips athletes on another squad of the same relay (they can't run it twice);
    skip_other_relays also skips athletes on any other relay at this meet. Athletes
    already in the team's limit of other events are passed over and named in `at_limit`.
    """
    m = _meet(db, ctx, meet_id)
    r = _relay(db, m, relay_id)
    others = db.scalars(select(MeetRelay).where(MeetRelay.meet_id == m.id, MeetRelay.id != r.id)).all()
    skip = {a for o in others if skip_other_relays or (o.relay == r.relay and o.sex == r.sex)
            for a in M.legs_of(o) if a is not None}
    plan = _plan(db, ctx, m)
    limit = M.event_limit(db, ctx.team_id)
    entries = db.scalars(select(MeetEntry).where(MeetEntry.meet_id == m.id)).all()
    full = {a for a, evs in M.events_by_athlete(entries, others).items() if limit is not None and len(evs) >= limit}
    r.legs = M.fastest_legs(plan, r, skip | full)
    db.commit()
    # Only name athletes who would have made this relay without the limit.
    fastest = M.fastest_legs(plan, r, skip)
    return {"legs": r.legs, "event_limit": limit,
            "at_limit": [plan.athletes[a].name for a in fastest if a in full]}


@router.delete("/meets/{meet_id}/relays/{relay_id}")
def remove_relay(meet_id: int, relay_id: int, ctx: Ctx = Depends(current), db: Session = Depends(get_db)):
    m = _meet(db, ctx, meet_id)
    db.delete(_relay(db, m, relay_id))
    db.commit()
    return {"ok": True}
