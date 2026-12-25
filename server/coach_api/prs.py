"""Which races were PRs: the one rule behind every PR mark in the app.

A race is a PR when it beats every race the athlete ran in that event on an
earlier day. A first-ever race isn't one. When an event was run twice in a day
(prelim and final), only the day's best can be the PR. Times are compared on a
fully automatic basis, so an 11.2 hand time doesn't "beat" an 11.35. Cross
country races are their own events, and relay splits never count.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import predictions as P
from .race_dates import is_estimated

NEW_PR_DAYS = 30  # how long a PR counts as new


def event_key(m) -> str:
    return f"xc:{m.event}" if m.venue == "xc" else m.event


def fat(m) -> float:
    return round(P._fat(m), 2)


def is_estimated(m) -> bool:
    """Was this race imported without its date? (Its order in the season is right, the day is a guess.)"""
    return (getattr(m, "notes", None) or "").startswith("Date estimated")


def pr_races(marks: list) -> dict[int, dict]:
    """One athlete's marks -> {mark id: {event, previous, improvement, current}} for the races that were PRs.

    ``current`` is true for the PR that still stands.
    """
    by_event: dict[str, list] = {}
    for m in marks:
        if m.kind == "race":
            by_event.setdefault(event_key(m), []).append(m)
    out: dict[int, dict] = {}
    for key, races in by_event.items():
        days: dict[date, list] = {}
        for m in races:
            days.setdefault(m.date, []).append(m)
        best, last = None, None
        for day in sorted(days):
            top = min(days[day], key=lambda m: (fat(m), m.id))
            if best is not None and fat(top) < best:
                out[top.id] = {"event": key, "previous": best, "improvement": round(best - fat(top), 2), "current": False}
                last = top.id
            best = fat(top) if best is None else min(best, fat(top))
        if last is not None:
            out[last]["current"] = True
    return out


def new_prs(marks: list, today: date) -> list[dict]:
    """The athlete's standing PRs set in the last NEW_PR_DAYS days, newest first."""
    found = pr_races(marks)
    rows = [{"id": m.id, "mark": m.mark, "hand_timed": m.hand_timed, "wind": m.wind, "date": m.date, "estimated": is_estimated(m.notes),
             "meet": m.meet, **found[m.id]}
            for m in marks if m.id in found and found[m.id]["current"]
            and today - timedelta(days=NEW_PR_DAYS) <= m.date <= today]
    return sorted(rows, key=lambda r: (r["date"], r["improvement"] / r["previous"]), reverse=True)
