"""Count the data behind the models, and check the live predictions, for the public front page.

Every number the front page states about data or accuracy comes from the report this writes
(reports/public_numbers.md), so it can be checked and redone when the data or the models change.

* **A result counts once, and only if it was used**: it was a race the models were fitted or scored on,
  or an earlier race by the same athlete that went into one of those predictions. Races that were loaded
  but never used (athletes with a single race, field events, odd cross country distances) are left out.
* **High school** (racepred.ingest.athletic_season): each race is predicted by exactly what the coach app
  serves, from the athlete's earlier races only, then compared with the result.
* **College club** (National Running Club Database, racepred.ingest.nrcd): races the 100/200 conversions and
  the 800/1600 models were fitted on, and the 400 model was tested on.

An athlete is one person per source. The sources can't be matched to each other, so somebody who ran for one
of the high schools and later for a college club would count in both.

Usage:
    python -m racepred.validation.public_numbers --hs data/hs_athletic.db --nrcd data/results.db \
        --out reports/public_numbers.md
"""

from __future__ import annotations

import argparse
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from racepred.db import connect
from racepred.models.fitted_middle import FAMILY_OF, SANE, to_family
from racepred.validation.hs_seasons import EVENTS, _fat, load
from server.coach_api.predictions import LOOKBACK_DAYS, MODEL_VERSION, predict_all

SPRINT_INPUTS = {"60m", "100m", "200m", "400m", "800m"}


@dataclass
class Scored:
    event: str
    actual: float
    predicted: float
    low: float
    high: float
    season_best: float | None  # before this race; None the first time in the event that season


@dataclass
class Used:
    races: int
    athletes: int
    first: dt.date
    last: dt.date


def high_school(conn) -> tuple[Used, int, list[Scored]]:
    hist, info = load(conn)
    scored: list[Scored] = []
    used, athletes, days = 0, 0, []
    for aid, marks in hist.items():
        sex = info[aid][1]
        if sex not in ("M", "F"):
            continue
        last, by_day = None, {}
        for t in marks:
            if t.venue == "xc" or t.event not in EVENTS or t.hand_timed or t.converted:
                continue
            prior = [m for m in marks if m.date < t.date]
            if not prior:
                continue
            if t.date not in by_day:
                by_day[t.date] = {p["event"]: p for p in predict_all(prior, [], sex, t.date)["predictions"]}
            p = by_day[t.date].get(t.event)
            if p is None:
                continue
            same = [_fat(m) for m in prior if m.venue != "xc" and m.event == t.event and m.date.year == t.date.year]
            scored.append(Scored(t.event, t.mark, p["prediction"], p["range_low"], p["range_high"],
                                 min(same, default=None)))
            last = t.date
        if last is not None:
            mine = [m.date for m in marks if m.date <= last]
            used += len(mine)
            athletes += 1
            days += (min(mine), last)
    return Used(used, athletes, min(days), max(days)), len({t for t, _ in info.values()}), scored


def college_club(conn) -> tuple[Used, int]:
    rows = conn.execute(
        """
        SELECT r.result_id, r.athlete_id, r.event_code, r.event_date, r.mark, m.venue_type
        FROM result r JOIN athlete a USING (athlete_id) JOIN meet m ON m.meet_id = r.meet_id
        WHERE r.status = 'ok' AND r.mark IS NOT NULL AND r.relay_leg IS NULL AND a.sex IN ('M', 'F')
          AND m.venue_type IN ('outdoor', 'indoor', 'xc')
        ORDER BY r.athlete_id, r.event_date
        """).fetchall()
    by_athlete = defaultdict(list)
    for rid, aid, code, day, mark, venue in rows:
        if code in SPRINT_INPUTS or code in FAMILY_OF:
            by_athlete[aid].append((dt.date.fromisoformat(day), code, mark, venue, rid))
    used: dict[int, dt.date] = {}
    athletes, targets = set(), 0
    for aid, races in by_athlete.items():
        for day, code, mark, venue, rid in races:
            sprint = code == "400m" or (code in ("100m", "200m") and venue == "outdoor")
            middle = False
            if FAMILY_OF.get(code) in ("800", "1600"):
                family, time = to_family(code, mark)
                middle = SANE[family][0] <= time <= SANE[family][1]
            if not sprint and not middle:
                continue
            inputs = SPRINT_INPUTS if sprint else FAMILY_OF
            prior = {r[4]: r[0] for r in races if r[0] < day and (day - r[0]).days <= LOOKBACK_DAYS and r[1] in inputs}
            if prior:
                targets += 1
                athletes.add(aid)
                used |= prior | {rid: day}
    return Used(len(used), len(athletes), min(used.values()), max(used.values())), targets


def _row(name: str, g: list[Scored]) -> str:
    n = len(g)
    return (f"| {name} | {n:,} | {sum(abs(s.actual - s.predicted) for s in g) / n:.2f} | "
            f"{sum(abs(s.actual - s.predicted) / s.actual for s in g) / n:.1%} | "
            f"{sum(s.low <= s.actual <= s.high for s in g) / n:.0%} |")


def _versus(name: str, g: list[Scored]) -> str:
    app, best = (sum(abs(s.actual - x(s)) for s in g) / len(g) for x in (lambda s: s.predicted, lambda s: s.season_best))
    return f"| {name} | {len(g):,} | {app:.2f} | {best:.2f} |"


def report(hs: Used, teams: int, scored: list[Scored], club: Used, targets: int) -> str:
    head = ["| Races | Number | Average miss (s) | Average miss (share of time) | In the likely range |",
            "|---|---:|---:|---:|---:|"]
    again = [s for s in scored if s.season_best is not None]
    return "\n".join([
        "# Numbers on the public front page",
        "",
        f"Written by `python -m racepred.validation.public_numbers` with model version {MODEL_VERSION}. "
        "How things are counted is explained at the top of that file.",
        "",
        "## Data behind the models",
        "",
        "| Source | Results used | Athletes | Teams | From | To |",
        "|---|---:|---:|---:|---|---|",
        f"| High school | {hs.races:,} | {hs.athletes:,} | {teams} | {hs.first} | {hs.last} |",
        f"| College club (NRCD) | {club.races:,} | {club.athletes:,} | | {club.first} | {club.last} |",
        f"| Both | {hs.races + club.races:,} | {hs.athletes + club.athletes:,} | | | |",
        "",
        f"{targets:,} of the college club races were fitted or scored; the rest were earlier races used to predict them.",
        "",
        "## The live predictions against high school results",
        "",
        "What the coach app would have said before each race, from earlier races only. The range is built to hold 80%.",
        "",
        *head,
        _row("All", scored),
        _row("Already raced the event that season", again),
        _row("First time in the event that season", [s for s in scored if s.season_best is None]),
        *(_row(e, [s for s in scored if s.event == e]) for e in EVENTS),
        "",
        "## Against repeating the season best",
        "",
        "Races where the athlete had already raced the event that season. Average miss in seconds.",
        "",
        "| Event | Races | App | Repeating the season best |",
        "|---|---:|---:|---:|",
        *(_versus(e, [s for s in again if s.event == e]) for e in EVENTS),
        "",
        "These are the same ten teams the high school correction and the first-race ranges were fitted on. Scored "
        "on teams left out of the fit, the average misses in the last table are 0.24 s for the 100, 0.48 s for the 200, "
        "1.01 s for the 400, 3.37 s for the 800 and 6.12 s for the 1600 (hs_seasons_v1.md), and 79% of first "
        "races land in range (season_openers_v1.md).",
        "",
    ])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hs", type=Path, required=True)
    ap.add_argument("--nrcd", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    text = report(*high_school(connect(args.hs)), *college_club(connect(args.nrcd)))
    print(text)
    if args.out:
        args.out.write_text(text)


if __name__ == "__main__":
    main()
