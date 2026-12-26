"""Progress charts: an athlete's races in each event across every season, with the model's range.

For each event the athlete has raced, the chart gets:

* every race (on a fully automatic timing basis, so hand times sit where the model reads them),
* each season's best, which way its last races were going (improving, flat or declining) and how
  far the best was ahead of or behind the best before it (trends.py),
* the model's range over time: at each race day, what the app would have said going into that
  day (today's models replayed on the marks logged before it, as in "Prediction vs result"),
  plus today's Current Fitness range at the right-hand end.

Relay splits are left out; cross country races are their own events ("xc:5000m") with no range.
"""

from __future__ import annotations

from datetime import date

from . import predictions as P
from .race_dates import is_estimated
from .trends import season_trend


def _key(m) -> str:
    return f"xc:{m.event}" if m.venue == "xc" else m.event


def _vs_app(points: list[dict]) -> dict | None:
    """How races compared with the app's prediction going in. diff = actual - predicted."""
    if not points:
        return None
    diffs = [p["diff"] for p in points]
    return {"races": len(points), "faster": sum(d < 0 for d in diffs),
            "in_range": sum(bool(p["in_range"]) for p in points),
            "avg_miss": round(sum(abs(d) for d in diffs) / len(diffs), 2),
            "avg_diff": round(sum(diffs) / len(diffs), 2)}


def build(rows: list, marks: list[P.MarkIn], workouts: list[P.WorkoutIn], sex: str,
          seasons_info: dict[int, tuple[str, str, date]], today: date) -> dict:
    """rows: the athlete's Mark rows (for meet names and ids). marks/workouts: engine inputs.
    seasons_info: season id -> (display label, kind: "xc", "indoor" or "outdoor", first day)."""
    races = sorted((r for r in rows if r.kind == "race"), key=lambda r: (r.date, r.id))
    by_event: dict[str, list] = {}
    for r in races:
        by_event.setdefault(_key(r), []).append(r)

    # One replay of the model per race day (any event: a 200 changes the 400 range too), plus today.
    predicted = [e for e in by_event if e in P.PREDICTED_EVENTS]
    model_at: dict[date, dict[str, dict]] = {}
    if predicted:
        for d in sorted({r.date for r in races}):
            prior = [m for m in marks if m.date < d]
            if not prior:
                continue
            res = P.predict_all(prior, [w for w in workouts if w.date < d], sex, d)
            model_at[d] = {p["event"]: p for p in res["predictions"]}
        now = P.predict_all(marks, workouts, sex, today)
        now_by = {p["event"]: p for p in now["predictions"]}
    else:
        now_by = {}

    events = []
    for key, evr in by_event.items():
        points = []
        best_by_season: dict[int, dict] = {}
        for r in evr:
            m = P.MarkIn(r.date, r.event, r.mark, r.kind, r.venue, r.hand_timed, r.wind, r.season_id)
            pt = {"id": r.id, "date": r.date.isoformat(), "time": round(P._fat(m), 2), "mark": r.mark,
                  "hand_timed": r.hand_timed, "wind": r.wind, "indoor": r.venue == "indoor", "meet": r.meet,
                  "season_id": r.season_id, "estimated": is_estimated(r.notes)}
            points.append(pt)
            sb = best_by_season.get(r.season_id)
            if sb is None or pt["time"] < sb["time"]:
                best_by_season[r.season_id] = pt
        # Change is against the last season of the same kind (indoor vs indoor, outdoor vs outdoor).
        seasons = []
        prev: dict[str, float] = {}
        for sb in sorted(best_by_season.values(), key=lambda p: p["date"]):
            lab, kind, start = seasons_info[sb["season_id"]]
            trend = season_trend([r for r in evr if r.season_id == sb["season_id"]], evr, start)
            seasons.append({"season_id": sb["season_id"], "label": lab, "kind": kind,
                            "best": sb["time"], "best_date": sb["date"], "best_id": sb["id"],
                            "change": None if kind not in prev else round(sb["time"] - prev[kind], 2),
                            "trend": trend["trend"], "trend_pct": trend["trend_pct"], "coming_back": trend["coming_back"], "early": trend["early"],
                            "standing_pct": trend["pct"], "standing_from": trend["baseline_label"]})
            prev[kind] = sb["time"]
        # Actual vs the app: what the app predicted going into each race, and how the race compared.
        if key in P.PREDICTED_EVENTS:
            for pt in points:
                p = model_at.get(date.fromisoformat(pt["date"]), {}).get(key)
                if p is not None:
                    pt["predicted"] = p["prediction"]
                    pt["pred_low"], pt["pred_high"] = p["range_low"], p["range_high"]
                    pt["diff"] = round(pt["time"] - p["prediction"], 2)
                    pt["in_range"] = p["range_low"] <= pt["time"] <= p["range_high"]
        compared = [pt for pt in points if "diff" in pt]
        for s in seasons:
            sc = [pt for pt in compared if pt["season_id"] == s["season_id"]]
            s["vs_app"] = _vs_app(sc)
        band = []
        if key in P.PREDICTED_EVENTS:
            first = evr[0].date  # the chart starts at the athlete's first race in this event
            for d in sorted(model_at):
                p = model_at[d].get(key) if d >= first else None
                if p is not None:
                    band.append({"date": d.isoformat(), "predicted": p["prediction"],
                                 "low": p["range_low"], "high": p["range_high"]})
        now_p = now_by.get(key)
        events.append({
            "event": key, "races": len(points), "points": points, "seasons": seasons, "band": band,
            "vs_app": _vs_app(compared),
            "now": None if now_p is None else {"date": today.isoformat(), "predicted": now_p["prediction"],
                                               "low": now_p["range_low"], "high": now_p["range_high"]},
        })
    # Events the model covers first, then by number of races.
    events.sort(key=lambda e: (e["event"] not in P.PREDICTED_EVENTS, -e["races"]))
    return {"today": today.isoformat(), "events": events}
