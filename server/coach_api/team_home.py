"""The team home page: who is improving, flat or declining, and who is closest to a PR or a standard.

Everything here reads marks the team has logged and today's predictions from
them; nothing is written and nothing feeds the models. Times are compared (and
shown) on a fully automatic basis, as on the meet page, so a hand time never
passes for a faster automatic one.

Definitions (shown to coaches on the page, keep them in step):

* An athlete's **main event** this season is the event they raced most in
  it (latest race breaks a tie). Cross country races count as their own
  events ("5K XC"), since course times don't compare with the track.
* **Improving, Flat, Declining**: which way their last few races are going
  against earlier this season, by the rule in trends.py. How far the season
  best is ahead of or behind their pre-season best is a separate number, shown
  beside it, and never decides the list.
* **This Week** (this_week): what changed in the last WEEK_DAYS days: new PRs,
  athletes whose trend turned Declining with this week's races, and athletes
  who raced this season but not in the last IDLE_DAYS days. With no races this
  week it covers the team's last week of racing, until IDLE_DAYS have passed.
  Races with estimated dates can't be placed in a week, so they're left out
  and counted.
* **Closest to a PR**: the app's most likely time (Current Fitness
  today) against their all-time best, in events they raced in the past
  year. Only a predicted time clearly under the PR makes the list, judged
  against the model's usual miss for that prediction (see pr_chance):
  "likely" when it is under by more than the usual miss, "possible" when it
  is under by more than half of it. Most of a team is predicted about even
  with their PR, so everyone else is left out.
* **Standards**: the team's own qualifying or goal marks. Met means a
  season best at or under the mark; otherwise athletes are ranked by how
  far their most likely time (or season best, without one) is from it.
* **Event groups** (groups.py): the counts above for each group, and the area
  most of its athletes are furthest behind in (the athlete page's
  "Furthest Behind Other Events"). It compares today's marks; it
  doesn't forecast improvement. Athletes with fewer than GROUP_MIN_RACES
  races in their last year of racing are left out of these counts only.
* **Need more races** (need_races): athletes with fewer than EVENT_MIN_RACES
  track races in any one event in the past year, so whatever is predicted for
  them is less certain, or there is nothing to predict from. Cross country
  doesn't count. Athletes a coach put only in a group like "Throws" are left out.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import groups
from .events import event_name
from .models import Athlete, Mark, Meet, MeetEntry, MeetRelay, Season, TeamStandard
from .predictions import LOOKBACK_DAYS, MILE_EVENTS
from .prs import NEW_PR_DAYS, fat, pr_races
from .race_dates import is_estimated
from .seasons import current_season, label
from .services import live_summaries
from .trends import RECENT_RACES, TREND_PCT, TREND_RACES, direction, pct_change as _pct, season_trend

WEEK_DAYS = 7
IDLE_DAYS = 21        # this long without a race, while the team is racing, is "not lately"
STANDARD_WINDOW_PCT = 4.0
RECENT_PR_DAYS = NEW_PR_DAYS
SHARED_GAP_MIN = 3    # athletes furthest behind in the same area before it is shown for their group
GROUP_MIN_RACES = 2   # races in their last year of racing before an athlete counts in a group summary

EVENT_MIN_RACES = 2   # races in one event in the past year before its predictions have enough behind them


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
    """"likely", "possible" or None: how clear of the usual miss is the predicted edge over the PR?

    The likely range holds 80% of results. For a bell-shaped miss, half of all
    results land within about half the distance from the prediction to the end
    of that range, so half that distance is the usual miss. By the same
    reckoning "likely" is about a 75% chance or better and "possible" about 63%;
    closer to the PR than that is near a coin flip.
    """
    usual_miss = (high - pred) / 2
    if pr - pred > usual_miss:
        return "likely"
    return "possible" if pr - pred > usual_miss / 2 else None


def main_event_races(athletes: dict[int, Athlete], marks: list[Mark], season: Season) -> dict[int, tuple[str, list[Mark]]]:
    """Each athlete's main event this season (see the module docstring) and their races in it, oldest first."""
    by_athlete: dict[int, dict[str, list[Mark]]] = defaultdict(lambda: defaultdict(list))
    for m in marks:
        if m.season_id == season.id and m.athlete_id in athletes:
            by_athlete[m.athlete_id][_key(m)].append(m)
    out = {}
    for aid, counts in by_athlete.items():
        key = max(counts, key=lambda k: (len(counts[k]), max(m.date for m in counts[k])))
        out[aid] = (key, sorted(counts[key], key=lambda m: (m.date, m.id)))
    return out


def season_trends(athletes: dict[int, Athlete], marks: list[Mark], season: Season,
                  main: dict[int, tuple[str, list[Mark]]]) -> dict[str, list[dict]]:
    """The improving, flat and declining lists for one season (see the module docstring)."""
    by_athlete: dict[int, list[Mark]] = defaultdict(list)
    for m in marks:
        by_athlete[m.athlete_id].append(m)
    out: dict[str, list[dict]] = {"improving": [], "flat": [], "declining": []}
    for aid, (key, races) in main.items():
        t = season_trend(races, by_athlete[aid], season.start_date)
        if t["trend"] is None:
            continue
        sb_race = min(races, key=lambda m: (fat(m), m.date))
        out[t["trend"]].append({
            **_athlete(athletes[aid]), "event": key, "event_name": key_name(key), "season_best": fat(sb_race),
            "season_best_date": sb_race.date, "baseline": t["baseline"], "baseline_label": t["baseline_label"],
            "pct": t["pct"], "trend_pct": t["trend_pct"], "coming_back": t["coming_back"], "early": t["early"], "races": len(races), "last_race": races[-1].date,
            "times": [fat(m) for m in races]})
    out["improving"].sort(key=lambda r: (r["trend_pct"], r["pct"]))
    for name in ("flat", "declining"):
        out[name].sort(key=lambda r: (-r["trend_pct"], -r["pct"]))
    return out


def this_week(athletes: dict[int, Athlete], marks: list[Mark], season: Season, today: date,
              main: dict[int, tuple[str, list[Mark]]], trends: dict[str, list[dict]], prs: list[dict]) -> dict | None:
    """What changed in the last week of racing (see the module docstring), or None when the team isn't racing."""
    raced = [m for m in marks if m.season_id == season.id and m.date <= today and m.athlete_id in athletes]
    dated = [m for m in raced if not is_estimated(m.notes)]
    if not dated:
        return None
    end = max(m.date for m in dated)
    if (today - end).days > IDLE_DAYS:
        return None
    current = (today - end).days < WEEK_DAYS
    if current:
        end = today
    start = end - timedelta(days=WEEK_DAYS - 1)

    latest: dict[int, Mark] = {}
    for m in raced:
        if m.athlete_id not in latest or (m.date, m.id) > (latest[m.athlete_id].date, latest[m.athlete_id].id):
            latest[m.athlete_id] = m
    unknown = {aid for aid, m in latest.items() if is_estimated(m.notes)}

    turned = []
    for row in trends["declining"]:
        races = main[row["athlete_id"]][1]
        if row["athlete_id"] in unknown or not start <= races[-1].date <= end:
            continue
        if direction([fat(m) for m in races if m.date < start])[0] != "declining":
            turned.append(row)
    idle = [{**_athlete(athletes[aid]), "event": _key(m), "event_name": key_name(_key(m)), "last_race": m.date, "meet": m.meet,
             "days": (today - m.date).days}
            for aid, m in latest.items() if aid not in unknown and (end - m.date).days > IDLE_DAYS]
    return {
        "start": start, "end": end, "current": current,
        "new_prs": sorted((r for r in prs if start <= r["date"] <= end and not r["estimated"]), key=lambda r: r["pct"]),
        "declining": turned,
        "idle": sorted(idle, key=lambda r: (r["days"], r["name"])),
        "unknown_dates": len(unknown),
    }


def closest_to_pr(athletes: dict[int, Athlete], marks: list[Mark], snaps: dict[int, dict]) -> list[dict]:
    prs: dict[tuple[int, str], Mark] = {}
    for m in marks:
        if m.venue == "xc":
            continue
        k = (m.athlete_id, m.event)
        if k not in prs or fat(m) < fat(prs[k]):
            prs[k] = m
    order = {"likely": 0, "possible": 1}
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
            chance = pr_chance(pred[0], pred[2], fat(pr))
            if chance is None:
                continue
            if best is None or (order[chance], pct) < (order[best["chance"]], best["pct"]):
                best = {**_athlete(a), "event": event, "event_name": key_name(event), "predicted": pred[0],
                        "range_low": pred[1], "range_high": pred[2], "pr": fat(pr), "pr_date": pr.date,
                        "gap": round(pred[0] - fat(pr), 2), "pct": pct,
                        "chance": chance}
        if best is not None:
            out.append(best)
    out.sort(key=lambda r: (order[r["chance"]], r["pct"]))
    return out


def need_races(athletes: dict[int, Athlete], marks: list[Mark], found: dict[int, groups.Group], today: date) -> list[dict]:
    """Athletes with too few races for a solid prediction (see the module docstring), most recently raced first."""
    recent: dict[int, list[Mark]] = defaultdict(list)
    ever = {m.athlete_id for m in marks}
    for m in marks:
        if today - timedelta(days=LOOKBACK_DAYS) <= m.date <= today:
            recent[m.athlete_id].append(m)
    out = []
    for aid, a in athletes.items():
        g = found[aid].all
        if g and not set(g) & set(groups.GROUPS):
            continue
        track = sorted((m for m in recent[aid] if m.venue != "xc"), key=lambda m: (m.date, m.id), reverse=True)
        counts = Counter("1600m" if m.event in MILE_EVENTS else m.event for m in track)
        if max(counts.values(), default=0) >= EVENT_MIN_RACES:
            continue
        out.append({**_athlete(a), "groups": g, "races": len(track), "events": [event_name(m.event) for m in track],
                    "last_race": track[0].date if track else None,
                    "estimated": bool(track) and is_estimated(track[0].notes),
                    "xc_races": len(recent[aid]) - len(track), "raced_before": aid in ever})
    out.sort(key=lambda r: (-(r["last_race"] or date.min).toordinal(), -r["xc_races"], r["name"]))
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
                            "mark": m.mark, "wind": m.wind, "date": m.date, "meet": m.meet, "improvement": pr["improvement"],
                            "pct": round(-pr["improvement"] / pr["previous"] * 100, 1), "estimated": is_estimated(m.notes)})
    out.sort(key=lambda r: (-r["date"].toordinal(), r["pct"]))  # newest first, then the biggest drop for the event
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
    main = main_event_races(athletes, marks, season)
    trends = season_trends(athletes, marks, season, main)
    prs = recent_prs(athletes, marks)
    week = None if note else this_week(athletes, marks, season, today, main, trends, prs)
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
        "this_week": week,
        "last_race": max((m.date for m in marks), default=None),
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
        "need_races": need_races(athletes, marks, found, today),
        "groups": group_summary(counted, snaps, trends, prs),
        "ungrouped": sum(1 for g in found.values() if not set(g.all) & set(groups.GROUPS)),
        "few_races": sum(1 for aid, g in found.items() if aid not in counted and set(g.all) & set(groups.GROUPS)),
        "standards": standards_view(db, team_id, athletes, marks, season, snaps),
        "definitions": {"trend_pct": TREND_PCT, "trend_races": TREND_RACES, "recent_races": RECENT_RACES, "idle_days": IDLE_DAYS,
                        "standard_window_pct": STANDARD_WINDOW_PCT, "recent_pr_days": RECENT_PR_DAYS},
    }
