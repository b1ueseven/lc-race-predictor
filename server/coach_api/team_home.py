"""The team home page: who is improving, flat or declining, and who is closest to a PR or a standard.

Everything here reads marks the team has logged and today's predictions from
them; nothing is written and nothing feeds the models. Times are compared (and
shown) on a fully automatic basis, as on the meet page, so a hand time never
passes for a faster automatic one.

Definitions (shown to coaches on the page, keep them in step):

* An athlete's **main event** this season is the event they raced most in
  it (latest race breaks a tie). Cross country races count as their own
  events ("5K XC"), since course times don't compare with the track.
* **Improving, Flat, Declining**: their season best against their best before
  the season, by the rule in trends.py. When the last STALL_RACES races
  brought an improving athlete no new season best, the row says so; when a
  declining athlete's latest race was their season best, it says that.
* **Closest to a PR**: the app's most likely time (Current Fitness
  today) against their all-time best, in events they raced in the past
  year. Within PR_WINDOW_PCT, or predicted faster. The label compares the
  gap with the model's usual miss for that prediction (see pr_chance):
  "likely" when it is predicted under the PR by more than the usual miss,
  "possible" when it is at or under the PR by less than that, otherwise just
  the gap.
* **Standards**: the team's own qualifying or goal marks. Met means a
  season best at or under the mark; otherwise athletes are ranked by how
  far their most likely time (or season best, without one) is from it.
* **Event groups** (groups.py): the counts above for each group, and the area
  most of its athletes are furthest behind in (the athlete page's
  "Furthest Behind Other Events"). It compares today's marks; it
  doesn't forecast improvement. Athletes with fewer than GROUP_MIN_RACES
  races in their last year of racing are left out of these counts only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import groups
from .events import event_name
from .models import Athlete, Mark, Meet, MeetEntry, MeetRelay, Season, TeamStandard
from .prs import NEW_PR_DAYS, fat, pr_races
from .seasons import current_season, label
from .services import live_summaries
from .trends import TREND_PCT, TREND_RACES, pct_change as _pct, season_trend

STALL_RACES = 3       # races without a new season best before an improving athlete's row says so
PR_WINDOW_PCT = 1.5   # predicted within this % of the PR
STANDARD_WINDOW_PCT = 4.0
RECENT_PR_DAYS = NEW_PR_DAYS
SHARED_GAP_MIN = 3    # athletes furthest behind in the same area before it is shown for their group
GROUP_MIN_RACES = 2   # races in their last year of racing before an athlete counts in a group summary


def _key(m: Mark) -> str:
    return f"xc:{m.event}" if m.venue == "xc" else m.event


def key_name(key: str) -> str:
    if key.startswith("xc:"):
        d = key[3:]
        return f"{event_name(d).replace('000m', 'K')} XC"
    return event_name(key)


def _pick_season(db: Session, team_id: int, today: date, marks: list[Mark]) -> tuple[Season, str | None]:
    """The team's current season, or the latest season with races when the current one has none yet."""
    season = current_season(db, team_id, today)
    if not marks or any(m.season_id == season.id for m in marks):
        return season, None
    fallback = db.get(Season, max(marks, key=lambda m: m.date).season_id)
    return fallback, (f"No races logged in {label(season)} yet, so this shows {label(fallback)}, "
                      "your latest season with races.")


def _athlete(a: Athlete) -> dict:
    return {"athlete_id": a.id, "name": a.name, "sex": a.sex}


def pr_chance(pred: float, high: float, pr: float) -> str | None:
    """"likely", "possible" or None: does the predicted edge over the PR stand clear of the usual miss?

    The likely range holds 80% of results. For a bell-shaped miss, half of all
    results land within about half the distance from the prediction to the end
    of that range, so half that distance is the usual miss.
    """
    if pr - pred > (high - pred) / 2:
        return "likely"
    return "possible" if pred <= pr else None


def season_trends(athletes: dict[int, Athlete], marks: list[Mark], season: Season) -> dict[str, list[dict]]:
    """The improving, flat and declining lists for one season (see the module docstring)."""
    by_athlete: dict[int, list[Mark]] = defaultdict(list)
    for m in marks:
        by_athlete[m.athlete_id].append(m)
    out: dict[str, list[dict]] = {"improving": [], "flat": [], "declining": []}
    for aid, rows in by_athlete.items():
        a = athletes.get(aid)
        if a is None:
            continue
        in_season = [m for m in rows if m.season_id == season.id]
        if not in_season:
            continue
        counts: dict[str, list[Mark]] = defaultdict(list)
        for m in in_season:
            counts[_key(m)].append(m)
        key = max(counts, key=lambda k: (len(counts[k]), max(m.date for m in counts[k])))
        races = sorted(counts[key], key=lambda m: (m.date, m.id))
        sb_race = min(races, key=lambda m: (fat(m), m.date))
        since_sb = sum(1 for m in races if (m.date, m.id) > (sb_race.date, sb_race.id))
        t = season_trend(races, rows, season.start_date)
        if t is None or t["trend"] is None:
            continue
        row = {**_athlete(a), "event": key, "event_name": key_name(key), "season_best": fat(sb_race),
               "season_best_date": sb_race.date, "baseline": t["baseline"], "baseline_label": t["baseline_label"],
               "change": round(fat(sb_race) - t["baseline"], 2), "pct": t["pct"], "races": len(races),
               "races_since_best": since_sb, "last_race": races[-1].date,
               "recent": [fat(m) for m in races[-6:]]}
        if t["trend"] == "improving" and since_sb >= STALL_RACES:
            row["note"] = f"No new best in last {since_sb} races"
        elif t["trend"] == "declining" and since_sb == 0:
            row["note"] = "Season best in latest race"
        out[t["trend"]].append(row)
    out["improving"].sort(key=lambda r: r["pct"])
    for name in ("flat", "declining"):
        out[name].sort(key=lambda r: (-r["pct"], -r["races_since_best"]))
    return out


def closest_to_pr(athletes: dict[int, Athlete], marks: list[Mark], snaps: dict[int, dict]) -> list[dict]:
    prs: dict[tuple[int, str], Mark] = {}
    for m in marks:
        if m.venue == "xc":
            continue
        k = (m.athlete_id, m.event)
        if k not in prs or fat(m) < fat(prs[k]):
            prs[k] = m
    out = []
    for aid, snap in snaps.items():
        a = athletes.get(aid)
        if a is None or not snap:
            continue
        best = None
        for event in snap.get("own", []):
            pred = snap.get("predictions", {}).get(event)
            pr = prs.get((aid, event))
            if not pred or pr is None:
                continue
            pct = _pct(pred[0], fat(pr))
            if best is None or pct < best["pct"]:
                best = {**_athlete(a), "event": event, "event_name": key_name(event), "predicted": pred[0],
                        "range_low": pred[1], "range_high": pred[2], "pr": fat(pr), "pr_date": pr.date,
                        "gap": round(pred[0] - fat(pr), 2), "pct": pct,
                        "chance": pr_chance(pred[0], pred[2], fat(pr))}
        if best is not None and best["pct"] <= PR_WINDOW_PCT:
            out.append(best)
    order = {"likely": 0, "possible": 1, None: 2}
    out.sort(key=lambda r: (order[r["chance"]], r["pct"]))
    return out


def recent_prs(athletes: dict[int, Athlete], marks: list[Mark]) -> list[dict]:
    """PRs (see prs.py) set in the 30 days up to the team's latest race."""
    if not marks:
        return []
    start = max(m.date for m in marks) - timedelta(days=RECENT_PR_DAYS)
    by_athlete: dict[int, list[Mark]] = defaultdict(list)
    for m in marks:
        by_athlete[m.athlete_id].append(m)
    out = []
    for aid, rows in by_athlete.items():
        if aid not in athletes:
            continue
        found = pr_races(rows)
        for m in rows:
            if m.id in found and m.date >= start:
                pr = found[m.id]
                out.append({**_athlete(athletes[aid]), "event": pr["event"], "event_name": key_name(pr["event"]),
                            "mark": m.mark, "wind": m.wind, "date": m.date, "meet": m.meet, "improvement": pr["improvement"]})
    out.sort(key=lambda r: (r["date"], r["improvement"]), reverse=True)
    return out


def group_summary(found: dict[int, groups.Group], snaps: dict[int, dict], trends: dict[str, list],
                  prs: list) -> list[dict]:
    """Each event group as a whole. An athlete with two groups counts in both."""
    out = []
    for name in groups.GROUPS:
        ids = {aid for aid, g in found.items() if name in g.all}
        if not ids:
            continue
        limiters = [snap["limiter"] for aid, snap in snaps.items() if aid in ids and snap.get("limiter")]
        behind = Counter(x for x in limiters if x != "Balanced")
        top = max(behind.values(), default=0)
        shared = sorted(k for k, n in behind.items() if n == top) if top >= SHARED_GAP_MIN else []
        out.append({
            "name": name, "athletes": len(ids),
            **{t: sum(r["athlete_id"] in ids for r in rows) for t, rows in trends.items()},
            "recent_prs": sum(r["athlete_id"] in ids for r in prs),
            "compared": len(limiters),  # athletes with enough events to compare
            "gap": {"labels": shared, "athletes": top} if shared else None,
        })
    return out


def standards_view(db: Session, team_id: int, athletes: dict[int, Athlete], marks: list[Mark],
                   season: Season, snaps: dict[int, dict]) -> list[dict]:
    rows = db.scalars(select(TeamStandard).where(TeamStandard.team_id == team_id)
                      .order_by(TeamStandard.event, TeamStandard.sex, TeamStandard.id)).all()
    sb: dict[tuple[int, str], float] = {}
    for m in marks:
        if m.season_id == season.id and m.venue != "xc":
            k = (m.athlete_id, m.event)
            sb[k] = min(sb.get(k, fat(m)), fat(m))
    out = []
    for s in rows:
        met, close = [], []
        for aid, a in athletes.items():
            if s.sex and a.sex != s.sex:
                continue
            season_best = sb.get((aid, s.event))
            snap = snaps.get(aid) or {}
            pred = snap.get("predictions", {}).get(s.event) if s.event in snap.get("own", []) else None
            if season_best is not None and season_best <= s.mark:
                met.append({**_athlete(a), "season_best": season_best})
                continue
            ref = pred[0] if pred else season_best
            if ref is None:
                continue
            pct = _pct(ref, s.mark)
            if pct <= STANDARD_WINDOW_PCT:
                close.append({**_athlete(a), "season_best": season_best, "predicted": pred[0] if pred else None,
                              "gap": round(ref - s.mark, 2), "pct": pct})
        met.sort(key=lambda r: r["season_best"])
        close.sort(key=lambda r: r["pct"])
        out.append({"id": s.id, "name": s.name, "event": s.event, "event_name": key_name(s.event), "sex": s.sex,
                    "mark": s.mark, "met": met, "close": close})
    return out


def next_meet(db: Session, team_id: int, today: date) -> dict | None:
    """The team's soonest meet from today on, with how much of it is planned."""
    m = db.scalar(select(Meet).where(Meet.team_id == team_id, Meet.date >= today).order_by(Meet.date, Meet.id).limit(1))
    if m is None:
        return None

    def count(table) -> int:
        return db.scalar(select(func.count()).select_from(table).where(table.meet_id == m.id)) or 0
    return {"id": m.id, "name": m.name, "date": m.date, "days": (m.date - today).days, "venue": m.venue,
            "championship": m.championship, "entries": count(MeetEntry), "relays": count(MeetRelay)}


def home(db: Session, team_id: int, today: date) -> dict:
    athletes = {a.id: a for a in db.scalars(select(Athlete).where(Athlete.team_id == team_id,
                                                                     Athlete.active.is_(True))).all()}
    marks = db.scalars(select(Mark).where(Mark.athlete_id.in_(list(athletes) or [-1]),
                                          Mark.kind == "race")).all() if athletes else []
    season, note = _pick_season(db, team_id, today, marks)
    snaps = live_summaries(db, list(athletes.values()), today)
    trends = season_trends(athletes, marks, season)
    prs = recent_prs(athletes, marks)
    season_marks = [m for m in marks if m.season_id == season.id]
    closest = closest_to_pr(athletes, marks, snaps)
    found = groups.for_athletes(db, list(athletes.values()), marks)
    counted = {aid: g for aid, g in found.items() if g.races >= GROUP_MIN_RACES}
    for row in (*trends["improving"], *trends["flat"], *trends["declining"], *closest, *prs):  # lists narrowed to a group match its counts
        g = counted.get(row["athlete_id"])
        row["groups"] = g.all if g else []
    return {
        "season": {"id": season.id, "label": label(season)},
        "season_note": note,
        "next_meet": next_meet(db, team_id, today),
        "stats": {
            "athletes": len(athletes),
            "races": len(season_marks),
            "racing": len({m.athlete_id for m in season_marks}),
            **{t: len(rows) for t, rows in trends.items()},
            "recent_prs": len(prs),
        },
        **trends,
        "closest_pr": closest,
        "recent_prs": prs,
        "groups": group_summary(counted, snaps, trends, prs),
        "ungrouped": sum(1 for g in found.values() if not set(g.all) & set(groups.GROUPS)),
        "few_races": sum(1 for aid, g in found.items() if aid not in counted and set(g.all) & set(groups.GROUPS)),
        "standards": standards_view(db, team_id, athletes, marks, season, snaps),
        "definitions": {"improving_pct": TREND_PCT, "flat_races": TREND_RACES, "pr_window_pct": PR_WINDOW_PCT,
                        "standard_window_pct": STANDARD_WINDOW_PCT, "recent_pr_days": RECENT_PR_DAYS},
    }
