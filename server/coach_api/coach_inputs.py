"""The coach's own numbers, shown beside the app's model: formulas and locked picks.

Coach formulas are a team's own conversions between events, in the form
target = multiplier x source mark + offset (e.g. 400 = 200 season best x 2
+ 4.5). They are computed from the athlete's logged races and never feed
the population models in predictions.py.

Coach picks are a coach's own predicted mark for an athlete in one event
on one race day. They lock when the race day has passed (in the team's
time zone) or a result in that event on that day has been logged, and are
then never changed, so they are a fair record of the coach's call.

replay() scores every source (model, each formula, the coach's pick)
against each race of a season, and accuracy() summarises how close each
has been.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import predictions as P
from .config import settings
from .demo import today_override

SOURCE_MARKS = {"season_best": "season best", "pr": "PR", "recent": "most recent"}


def today_local() -> date:
    """Today in the team's time zone (race days are local days). The demo team has its own day (demo.py)."""
    if (demo_day := today_override.get()) is not None:
        return demo_day
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(settings.team_timezone)).date()
    except Exception:  # noqa: BLE001  (no time zone data on the host: Pacific standard time)
        return (datetime.now(timezone.utc) - timedelta(hours=8)).date()


def _races(marks: list[P.MarkIn], event: str) -> list[P.MarkIn]:
    return [m for m in marks if m.kind == "race" and m.venue != "xc" and m.event == event]


def source_mark(marks: list[P.MarkIn], event: str, which: str, before: date, season_id: int | None,
                inclusive: bool = False) -> P.MarkIn | None:
    """The athlete's mark the formula starts from, using only races before the date.

    season_best: best race in the event in the given season
    pr:          best race in the event ever logged
    recent:      most recent race in the event
    inclusive:   also use races on the date itself (today's view; the replay excludes them)
    """
    rows = [m for m in _races(marks, event) if (m.date <= before if inclusive else m.date < before)]
    if which == "season_best":
        rows = [m for m in rows if m.season_id == season_id]
    if not rows:
        return None
    if which == "recent":
        return max(rows, key=lambda m: m.date)
    return min(rows, key=P._fat)


def describe(f) -> str:
    """'200 season best x 2 + 4.50' (the right-hand side of the formula)."""
    from .events import event_name
    text = f"{event_name(f.source_event)} {SOURCE_MARKS.get(f.source_mark, f.source_mark)}"
    if abs(f.multiplier - 1) > 1e-9:
        text += f" × {f.multiplier:g}"
    if abs(f.offset) > 1e-9:
        text += f" {'+' if f.offset > 0 else '−'} {abs(f.offset):.2f}"
    return text


def applies(f, sex: str) -> bool:
    return bool(f.active) and (f.sex is None or f.sex == sex)


def apply_formula(f, marks: list[P.MarkIn], before: date, season_id: int | None,
                  inclusive: bool = False) -> dict:
    src = source_mark(marks, f.source_event, f.source_mark, before, season_id, inclusive)
    row = {"formula_id": f.id, "name": f.name, "target_event": f.target_event, "formula": describe(f),
           "predicted": None, "source": None, "missing": None}
    if src is None:
        from .events import event_name
        what = "season" if f.source_mark == "season_best" else "logged"
        row["missing"] = f"No {event_name(f.source_event)} race {what} yet."
        return row
    value = f.multiplier * P._fat(src) + f.offset
    if value <= 0:
        row["missing"] = "The formula gives a time below zero."
        return row
    row["predicted"] = round(value, 2)
    row["source"] = {"event": src.event, "mark": round(P._fat(src), 2), "date": src.date.isoformat(),
                     "which": f.source_mark}
    return row


def pick_locked(pick, marks: list[P.MarkIn], today: date | None = None) -> bool:
    today = today or today_local()
    if pick.race_date < today:
        return True
    return any(m.date == pick.race_date for m in _races(marks, pick.event))


def pick_result(pick, marks: list[P.MarkIn]) -> P.MarkIn | None:
    """The race the pick was for (fastest in that event that day, if several rounds)."""
    rows = [m for m in _races(marks, pick.event) if m.date == pick.race_date]
    return min(rows, key=P._fat) if rows else None


def model_before(marks: list[P.MarkIn], workouts: list[P.WorkoutIn], sex: str, day: date) -> dict[str, dict]:
    """The app's Current Fitness predictions going into a day, by event, from what was logged before it."""
    prior = [m for m in marks if m.date < day]
    if not prior:
        return {}
    res = P.predict_all(prior, [w for w in workouts if w.date < day], sex, day)
    return {p["event"]: p for p in res["predictions"]}


def replay(marks: list[P.MarkIn], workouts: list[P.WorkoutIn], sex: str, season_id: int | None,
           formulas: list, picks: list, model_cache: dict[date, dict] | None = None) -> list[dict]:
    """For each race in the season: the model, each coach formula and the coach's pick, vs the result.

    The model and formulas are replayed on the marks logged before the race
    (today's models and today's formula definitions). Picks are what the
    coach locked in. A race appears when at least one source had a number.
    Times are compared on a fully automatic timing basis.

    season_id:   None replays every season (each formula still uses the race's own season)
    model_cache: model_before() by race day; days already in it aren't worked out again
    """
    formulas = [f for f in formulas if applies(f, sex)]
    pick_by = {(p.event, p.race_date): p for p in picks}
    model_cache = {} if model_cache is None else model_cache
    rows = []
    for m in sorted(marks, key=lambda m: (m.date, P._fat(m))):
        if (season_id is not None and m.season_id != season_id) or m.kind != "race" or m.venue == "xc":
            continue
        actual = round(P._fat(m), 2)
        row = {"mark_id": m.id, "date": m.date.isoformat(), "event": m.event, "actual": actual, "wind": m.wind, "predicted": None,
               "range_low": None, "range_high": None, "error": None, "in_range": None,
               "formulas": [], "pick": None}
        if m.event in P.PREDICTED_EVENTS:
            if m.date not in model_cache:
                model_cache[m.date] = model_before(marks, workouts, sex, m.date)
            pred = model_cache[m.date].get(m.event)
            if pred is not None:
                row.update(predicted=pred["prediction"], range_low=pred["range_low"],
                           range_high=pred["range_high"], error=round(actual - pred["prediction"], 2),
                           in_range=pred["range_low"] <= actual <= pred["range_high"])
        for f in formulas:
            if f.target_event != m.event:
                continue
            fr = apply_formula(f, marks, m.date, m.season_id)
            if fr["predicted"] is not None:
                row["formulas"].append({"formula_id": f.id, "name": f.name, "predicted": fr["predicted"],
                                        "error": round(actual - fr["predicted"], 2)})
        p = pick_by.get((m.event, m.date))
        if p is not None:
            row["pick"] = {"pick_id": p.id, "predicted": round(p.mark, 2), "error": round(actual - p.mark, 2),
                           "created_at": p.created_at.isoformat() if p.created_at else None}
        if row["predicted"] is not None or row["formulas"] or row["pick"]:
            rows.append(row)
    return rows


def accuracy(rows: list[dict], formulas: list) -> list[dict]:
    """How close each source has been over the replayed races, per event (like with like).

    avg_miss: average distance from the result, in seconds
    bias:     average of result minus prediction (negative: athletes ran faster than it said)
    closest:  races where this source was the closest, among races with two or more sources
    """
    out = []
    for event in dict.fromkeys(r["event"] for r in rows):
        out += [{"event": event, **x} for x in _accuracy([r for r in rows if r["event"] == event], formulas)]
    return out


def _accuracy(rows: list[dict], formulas: list) -> list[dict]:
    names = {f.id: f.name for f in formulas}
    errors: dict[str, list[float]] = {}
    labels: dict[str, str] = {}
    closest: dict[str, int] = {}
    for r in rows:
        entries = []
        if r["error"] is not None:
            entries.append(("model", "Predicted", r["error"]))
        for fr in r["formulas"]:
            entries.append((f"formula:{fr['formula_id']}", names.get(fr["formula_id"], fr["name"]), fr["error"]))
        if r["pick"]:
            entries.append(("pick", "Your Prediction", r["pick"]["error"]))
        for key, label, err in entries:
            errors.setdefault(key, []).append(err)
            labels[key] = label
        if len(entries) >= 2:
            best = min(abs(e[2]) for e in entries)
            for key, _label, err in entries:
                if abs(abs(err) - best) < 0.005:
                    closest[key] = closest.get(key, 0) + 1
    order = ["model"] + [k for k in errors if k.startswith("formula:")] + ["pick"]
    out = []
    for key in order:
        errs = errors.get(key)
        if not errs:
            continue
        out.append({"source": key, "label": labels[key], "races": len(errs),
                    "avg_miss": round(sum(abs(e) for e in errs) / len(errs), 2),
                    "bias": round(sum(errs) / len(errs), 2), "closest": closest.get(key, 0)})
    return out
