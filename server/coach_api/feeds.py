"""Hook for a licensed results feed (not connected yet).

A provider adapter implements ResultsFeed. ingest() matches its results to
roster athletes through Athlete.external_ids[provider] and upserts marks
keyed by (source="feed:<provider>", source_ref=<provider's result id>), so
re-running a sync never duplicates a race and a corrected time from the
provider updates the stored one. Coach-entered marks are never touched.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from .events import parse_event
from .models import Athlete, Mark
from .seasons import season_for
from .services import refresh


@dataclass
class FeedResult:
    result_id: str  # provider's stable id for this result
    athlete_external_id: str
    date: date
    event: str  # provider's event text, parsed with events.parse_event
    mark: float  # seconds
    venue: str = "outdoor"
    hand_timed: bool = False
    wind: float | None = None
    meet: str | None = None


class ResultsFeed(Protocol):
    provider: str

    def results_since(self, athlete_external_ids: list[str], since: date) -> Iterable[FeedResult]: ...


def ingest(db: Session, team_id: int, provider: str, results: Iterable[FeedResult]) -> dict:
    athletes = db.scalars(select(Athlete).where(Athlete.team_id == team_id)).all()
    by_ext = {a.external_ids.get(provider): a for a in athletes if a.external_ids.get(provider)}
    source = f"feed:{provider}"
    created = updated = unmatched = 0
    touched = set()
    for r in results:
        a = by_ext.get(r.athlete_external_id)
        if a is None:
            unmatched += 1
            continue
        event, relay = parse_event(r.event)
        fields = dict(date=r.date, event=event, mark=r.mark, kind="relay_split" if relay else "race",
                      venue=r.venue, hand_timed=r.hand_timed, wind=r.wind, meet=r.meet,
                      season_id=season_for(db, team_id, r.date, r.venue).id)
        m = db.scalar(select(Mark).where(Mark.source == source, Mark.source_ref == r.result_id))
        if m is None:
            db.add(Mark(athlete_id=a.id, source=source, source_ref=r.result_id, **fields))
            created += 1
        else:
            for k, v in fields.items():
                setattr(m, k, v)
            updated += 1
        touched.add(a)
    db.flush()
    for a in touched:
        refresh(db, a, f"feed:{provider}")
    db.commit()
    return {"created": created, "updated": updated, "unmatched": unmatched}
