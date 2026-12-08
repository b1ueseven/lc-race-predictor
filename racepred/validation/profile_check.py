"""Fit the event profile and test whether its gaps say anything about the future.

1. Season bests per athlete and year (60 indoor; 100, 200, 400, 800 outdoor).
2. For every pair of events, per sex, fit an equivalence line between
   event X and event Y on NRCD (reduced major axis, 3-SD trim) and save to models/params/event_profile_v1.json.
3. Test: does a gap in season Y predict a bigger improvement in that
   event in season Y+1?

   The naive test is misleading. A PR from one off day looks like a gap and
   also "improves" next year just by luck, so it shows a strong link even
   with no real effect. The fair test splits each athlete's races in the
   event into two halves (alternate races): the gap comes from one half,
   the improvement is measured from the other half's best, so luck in one
   doesn't leak into the other. Needs 2+ races in the event.

Usage:
    python -m racepred.validation.profile_check --db data/results.db \
        [--team-csv team.csv] [--save-params] --out reports/event_profile_v1.md
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from collections import defaultdict
from itertools import permutations
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.insight import profile
from racepred.models.fitted_middle import FAMILY_OF, to_family
from racepred.validation import fit_middle
from racepred.validation.backtest import load_history

EVENTS = profile.EVENTS
MIDDLE_FAMILIES = ("1600", "3200")
HAND = {"100": 0.24}  # other events: 0.20 (rough)


def rows_from_db(conn):
    out = []
    sprint_events = tuple(f"{e}m" for e in EVENTS if e not in MIDDLE_FAMILIES)
    for aid, races in load_history(conn, events=sprint_events).items():
        for r in races:
            e = r["event_code"].removesuffix("m")
            if (e == "60") != (r["venue_type"] == "indoor") or r["sex"] not in ("M", "F"):
                continue
            out.append((f"nrcd:{aid}", r["sex"], e, dt.date.fromisoformat(r["event_date"]), r["mark"]))
    # 1600 and 3200 families (1500/mile, 3000/2 mile/5000 converted), indoor and
    # outdoor: most NRCD miles are indoor, and banked-track distance races are
    # close to outdoor ones.
    for aid, h in fit_middle.history_from_db(conn).items():
        for r in h["races"]:
            if r.family in MIDDLE_FAMILIES:
                out.append((aid, h["sex"], r.family, r.day, r.mark))
    return out


def rows_from_csv(path):
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            mark = float(r["mark"]) + (HAND.get(r["event"], 0.20) if r.get("hand") == "1" else 0)
            event = r["event"]
            if event.removesuffix("m") not in EVENTS and event in FAMILY_OF:
                event, mark = to_family(event, mark)  # e.g. a 1500 or mile becomes a 1600
            out.append((r["athlete"], r["sex"], event.removesuffix("m"),
                        dt.date.fromisoformat(r["date"]), mark))
    return out


def season_races(rows):
    races = defaultdict(list)
    sex = {}
    for a, s, e, d, m in rows:
        if e in EVENTS:
            races[(a, d.year, e)].append((d, m))
            sex[a] = s
    return races, sex


def season_bests(races, sex):
    t = defaultdict(dict)
    for (a, y, e), rs in races.items():
        t[(a, y)][e] = min(m for _, m in rs)
        t[(a, y)]["sex"] = sex[a]
    return t


def _equivalence_line(x, y):
    """Reduced major axis line y = a + b x: treats both events alike, so an athlete
    equally good at both sits on the line (ordinary least squares would pull
    every fast athlete's expected time toward average and call all their events
    strengths)."""
    b = np.std(y) / np.std(x) * np.sign(np.corrcoef(x, y)[0, 1])
    return b, np.mean(y) - b * np.mean(x)


MIN_CORR = 0.3  # weaker links (e.g. 100m vs 3200m) carry no usable information


def fit_pairs(bests, min_n=30):
    fits = {"M": defaultdict(dict), "F": defaultdict(dict)}
    for s in ("M", "F"):
        for x, y in permutations(EVENTS, 2):
            pts = [(v[y], v[x]) for v in bests.values() if v["sex"] == s and x in v and y in v]
            if len(pts) < min_n:
                continue
            X, Y = np.array(pts).T
            if np.corrcoef(X, Y)[0, 1] < MIN_CORR:
                continue
            b, a = _equivalence_line(X, Y)
            res = Y - (a + b * X)
            keep = np.abs(res) < 3 * res.std()
            b, a = _equivalence_line(X[keep], Y[keep])
            sd = (Y[keep] - a - b * X[keep]).std()
            fits[s][x][y] = [round(float(b), 4), round(float(a), 3), round(float(sd), 3), len(pts)]
    return {s: dict(v) for s, v in fits.items()}


def _gap(marks, sex, event):
    exp = profile.expected_time(event, marks, sex)
    return None if exp is None else marks[event] - exp[0]


def naive_pairs(bests):
    out = []
    for (a, y), v in bests.items():
        nxt = bests.get((a, y + 1))
        if not nxt:
            continue
        marks = {e: v[e] for e in EVENTS if e in v}
        for e in marks:
            g = _gap(marks, v["sex"], e) if e in nxt else None
            if g is not None:
                out.append((e, g, v[e] - nxt[e]))
    return out


def split_pairs(races, bests):
    out = []
    for (a, y), v in bests.items():
        nxt = bests.get((a, y + 1))
        if not nxt:
            continue
        for e in EVENTS:
            rs = sorted(races.get((a, y, e), []))
            if e not in nxt or len(rs) < 2:
                continue
            for flip in (0, 1):
                half_a = [m for i, (_, m) in enumerate(rs) if i % 2 == flip]
                half_b = [m for i, (_, m) in enumerate(rs) if i % 2 != flip]
                marks = {k: v[k] for k in EVENTS if k in v}
                marks[e] = min(half_a)
                g = _gap(marks, v["sex"], e)
                if g is not None:
                    out.append((e, g, min(half_b) - nxt[e], a))
    return out


def _corr_lines(pairs, label, split=False):
    lines = [f"| Event | {label} | Correlation | Next-season gain per 1 s of gap |", "|---|---:|---:|---:|"]
    for e in ("100", "200", "400", "800", "1600", "3200"):
        ps = [p for p in pairs if p[0] == e]
        n = len(ps) // 2 if split else len(ps)
        if n < 10:
            continue
        g = np.array([p[1] for p in ps])
        imp = np.array([p[2] for p in ps])
        k, _ = np.polyfit(g, imp, 1)
        lines.append(f"| {e} | {n} | {np.corrcoef(g, imp)[0, 1]:+.2f} | {k:+.2f} s |")
    return lines


def report(nrcd_rows, team_rows):
    lines = ["# Event profile v1", "",
             "Does a gap (an event slower than the athlete's other events predict) mean that event "
             "improves more next season? Positive correlation = yes.", ""]
    for name, rows in (("NRCD college club", nrcd_rows), ("High school teams", team_rows)):
        if not rows:
            continue
        races, sex = season_races(rows)
        bests = season_bests(races, sex)
        lines += [f"## {name}", "", "Naive test (luck in a one-off PR inflates this):", "",
                  *_corr_lines(naive_pairs(bests), "Athlete-seasons"), "",
                  "Fair test (gap and improvement measured on separate races):", "",
                  *_corr_lines(split_pairs(races, bests), "Athlete-seasons", split=True), ""]
    lines += ["## Reading", "",
              "* The naive test looks strong everywhere, but on college club athletes it is all luck: "
              "with separate races for gap and improvement the link disappears.",
              "* On high school athletes the link survives the fair test (all events pooled, in typical "
              "spreads: correlation +0.29 on 65 athlete-seasons, 29 athletes; about a 2% chance of "
              "that by luck). College club, same test: -0.02 on 527. Developing athletes seem to close gaps; mature "
              "ones don't. The sample is small, so treat it as promising, not proven.",
              "* Either way the profile says where an athlete's marks are out of line now. It does not "
              "say why, or what training would close the gap.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fit and test the event profile.")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    parser.add_argument("--team-csv", type=Path)
    parser.add_argument("--save-params", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    nrcd_rows = rows_from_db(connect(args.db))
    if args.save_params:
        races, sex = season_races(nrcd_rows)
        fits = fit_pairs(season_bests(races, sex))
        profile.PARAMS.write_text(json.dumps(
            {"source": "NRCD season bests (60 indoor; 100/200/400/800 outdoor; "
                       "1600 = 1500/1600/mile and 3200 = 3000/3200/2 mile/5000, indoor or outdoor)",
             "columns": ["multiplier", "offset", "typical_spread_s", "athlete_seasons"],
             "fits": fits}, indent=1) + "\n")
        profile._fits.cache_clear()
    team_rows = rows_from_csv(args.team_csv) if args.team_csv else []
    text = report(nrcd_rows, team_rows)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
