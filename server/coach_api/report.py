"""One athlete's shareable report: a one-page summary for the athlete, family or college coaches.

The same report is shown to coaches inside the app (to preview, print or
save as a PDF) and to anyone holding a share link (routers/share.py). It
holds only what a coach chose to include (OPTIONS) and never the athlete's
team ID code, notes, workouts, mileage or the coach's own predictions.

Contents
* Header         name (full, or first name and last initial), Boys/Girls,
                 class year, event group, team, date
* Personal Records  best ever race in each event (hand times compared on a
                 FAT basis, shown as run), with date and meet
* Season Bests   the athlete's best in each event, season by season (the
                 latest SEASONS_SHOWN seasons with races)
* Projections    optional, off unless the coach turns it on: today's Current Fitness and Championship/Tapered
                 predictions with the likely range, for the events the athlete
                 has raced in the past year. Events raced without a model (hurdles,
                 3200) are named, so a missing one doesn't read as a judgment
* Furthest behind  optional: the event furthest behind the athlete's other events.
                 Compares current marks; not a forecast of improvement
* Coach's note   optional, written by the coach for this link
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from racepred.models.baseline_400 import InputError

from . import groups
from . import predictions as P
from .coach_inputs import today_local
from .events import EVENTS, event_name
from .models import Athlete, Mark, Season, Team
from .race_dates import is_estimated
from .seasons import label
from .services import engine_inputs

SEASONS_SHOWN = 6
NOTE_MAX = 600
# What a coach can choose to show. Defaults are the safer choice for a link that may be passed on.
OPTIONS = {
    "name": "initial",       # "full" or "initial" (first name and last initial)
    "meets": True,           # meet names next to personal records
    "projections": False,    # today's predicted times and ranges (can be slower than the athlete's PR)
    "opportunity": False,    # Furthest Behind Other Events (some coaches keep this in-house)
}
EVENT_ORDER = {code: i for i, code in enumerate(EVENTS)}


def clean_options(raw: dict | None) -> dict:
    """Known options only, with their defaults; anything else is dropped."""
    raw = raw or {}
    out = dict(OPTIONS)
    if raw.get("name") in ("full", "initial"):
        out["name"] = raw["name"]
    for key in ("meets", "projections", "opportunity"):
        if key in raw:
            out[key] = bool(raw[key])
    return out


def display_name(a: Athlete, style: str) -> str:
    if style == "initial" and a.last_name.strip():
        return f"{a.first_name.strip()} {a.last_name.strip()[0].upper()}."
    return a.name


def _key(m: Mark) -> str:
    return f"xc:{m.event}" if m.venue == "xc" else m.event


def _sort_key(key: str) -> tuple[int, int]:
    xc = key.startswith("xc:")
    code = key[3:] if xc else key
    return (1 if xc else 0, EVENT_ORDER.get(code, 999))


def _fat(m: Mark) -> float:
    if m.hand_timed and m.event in P.HAND_TO_FAT:
        return m.mark + P.HAND_TO_FAT[m.event]
    return m.mark


def _event_label(key: str) -> str:
    if key.startswith("xc:"):
        code = key[3:]
        return f"{code.replace('000m', 'K')} Cross Country"
    return event_name(key)


def _personal_records(marks: list[Mark], meets: bool) -> list[dict]:
    best: dict[str, Mark] = {}
    for m in marks:
        k = _key(m)
        if k not in best or _fat(m) < _fat(best[k]) or (_fat(m) == _fat(best[k]) and m.date < best[k].date):
            best[k] = m
    rows = []
    for k in sorted(best, key=_sort_key):
        m = best[k]
        rows.append({"event": k, "label": _event_label(k), "mark": m.mark, "hand_timed": m.hand_timed,
                     "wind": m.wind, "indoor": m.venue == "indoor", "date": m.date.isoformat(),
                     "estimated": is_estimated(m.notes),
                     "meet": (m.meet or None) if meets else None})
    return rows


def _season_bests(db: Session, marks: list[Mark]) -> list[dict]:
    by_season: dict[int, list[Mark]] = {}
    for m in marks:
        by_season.setdefault(m.season_id, []).append(m)
    if not by_season:
        return []
    seasons = db.scalars(select(Season).where(Season.id.in_(list(by_season)))
                         .order_by(Season.start_date.desc())).all()[:SEASONS_SHOWN]
    out = []
    for s in seasons:
        best: dict[str, Mark] = {}
        for m in by_season[s.id]:
            k = _key(m)
            if k not in best or _fat(m) < _fat(best[k]):
                best[k] = m
        out.append({"season": label(s), "kind": s.kind, "races": len(by_season[s.id]),
                    "bests": [{"event": k, "label": _event_label(k), "mark": best[k].mark,
                               "hand_timed": best[k].hand_timed, "wind": best[k].wind}
                              for k in sorted(best, key=_sort_key)]})
    return out


def _projections(db: Session, a: Athlete, as_of: date) -> tuple[list[dict], list[str]]:
    """Predicted times, and the names of events raced in the past year that have no model."""
    marks, workouts = engine_inputs(db, a.id)
    try:
        now = P.predict_all(marks, workouts, a.sex, as_of, "Current Fitness")
        taper = P.predict_all(marks, workouts, a.sex, as_of, "Championship/Tapered")
    except InputError:
        return [], []
    tapered = {p["event"]: p for p in taper["predictions"]}
    rows = []
    for p in now["predictions"]:
        if not p["has_own_mark"]:  # only events the athlete actually runs
            continue
        t = tapered.get(p["event"])
        rows.append({"event": p["event"], "label": event_name(p["event"]), "prediction": p["prediction"],
                     "range_low": p["range_low"], "range_high": p["range_high"],
                     "tapered": t["prediction"] if t else None})
    order = list(P.PREDICTED_EVENTS)
    return (sorted(rows, key=lambda r: order.index(r["event"]) if r["event"] in order else 99),
            [event_name(e) for e in now["unpredicted"]])


def _opportunity(db: Session, a: Athlete, as_of: date) -> dict | None:
    marks, workouts = engine_inputs(db, a.id)
    try:
        prof = P.predict_all(marks, workouts, a.sex, as_of, "Current Fitness")["profile"]
    except InputError:
        return None
    if not prof or not prof.get("limiter"):
        return None
    gap = prof.get("biggest_gap")
    return {"limiter": prof["limiter"], "event": event_name(f"{gap}m") if gap else None,
            "behind": prof.get("behind")}


def build(db: Session, a: Athlete, options: dict | None = None, note: str | None = None,
          as_of: date | None = None) -> dict:
    opts = clean_options(options)
    as_of = as_of or today_local()
    team = db.get(Team, a.team_id)
    races = db.scalars(select(Mark).where(Mark.athlete_id == a.id, Mark.kind == "race")
                       .order_by(Mark.date)).all()
    projections, unpredicted = _projections(db, a, as_of) if opts["projections"] else (None, [])
    return {
        "athlete": {"name": display_name(a, opts["name"]), "sex": "Girls" if a.sex == "F" else "Boys",
                    "grad_year": a.grad_year, "event_group": groups.for_athlete(db, a).label},
        "team": team.name if team else "",
        "as_of": as_of.isoformat(),
        "options": opts,
        "races": len(races),
        "first_race": races[0].date.isoformat() if races else None,
        "personal_records": _personal_records(races, opts["meets"]),
        "season_bests": _season_bests(db, races),
        "projections": projections,
        "unpredicted": unpredicted,
        "opportunity": _opportunity(db, a, as_of) if opts["opportunity"] else None,
        "note": (note or "").strip()[:NOTE_MAX] or None,
        "model_version": P.model_version(),
    }
