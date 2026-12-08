"""Backtest the 200m model.

Scores racepred.models.model_200 on every outdoor 200 in the results
database (NRCD), and optionally on a team's own results from a CSV, using
only marks from the 365 days before each race. Also refits the 100->200
and 400->200 conversions so they can be compared with the constants in
the model.

The team CSV has columns athlete,sex,date,event,mark,hand (sex M/F, date
ISO, event 100/200/400, mark in seconds, hand 1 for hand/converted
times). Use anonymous athlete IDs; the file must stay out of the repo.
Hand times are used as earlier marks but not scored as targets.

Usage:
    python -m racepred.validation.backtest_200 --db data/results.db \
        [--team-csv team.csv] --out reports/model_200_v1.md
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models.model_200 import predict_200
from racepred.validation.backtest import load_history


def history_from_db(conn):
    hist = defaultdict(list)
    for aid, races in load_history(conn).items():
        for r in races:
            hist[f"nrcd:{aid}"].append((dt.date.fromisoformat(r["event_date"]),
                                        r["event_code"].removesuffix("m"), r["mark"],
                                        r["sex"], r["venue_type"], False))
    return hist


def history_from_csv(path: Path):
    hist = defaultdict(list)
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            hist[r["athlete"]].append((dt.date.fromisoformat(r["date"]), r["event"], float(r["mark"]),
                                       r["sex"], "outdoor", r.get("hand") == "1"))
    return hist


def build_cases(hist, lookback_days=365):
    cases = []
    for aid, races in hist.items():
        for day, event, actual, sex, venue, hand in races:
            if event != "200" or venue != "outdoor" or hand or sex not in ("M", "F"):
                continue
            prior = [r for r in races if r[0] < day and (day - r[0]).days <= lookback_days]
            by = defaultdict(list)
            for r in prior:
                by[r[1]].append(r)
            if not (by["200"] or by["100"] or by["400"]):
                continue
            twos = sorted(by["200"])
            case = {
                "athlete": aid, "sex": sex, "actual": actual,
                "pr_200": min((r[2] for r in twos), default=None),
                "recent_200": twos[-1][2] if twos else None,
                "pr_100": min((r[2] for r in by["100"]), default=None),
                "pr_400": min((r[2] for r in by["400"]), default=None),
            }
            res = predict_200(case["pr_100"], case["pr_200"], case["recent_200"], case["pr_400"],
                              sex=sex)
            case.update(pred=res["prediction"], low=res["range_low"], high=res["range_high"])
            cases.append(case)
    return cases


def fit_conversions(cases):
    rows = []
    for sex in ("M", "F"):
        for key in ("pr_100", "pr_400"):
            cs = [c for c in cases if c["sex"] == sex and c[key] and c["pr_200"] is None]
            if len(cs) < 10:
                continue
            x = np.array([c[key] for c in cs])
            y = np.array([c["actual"] for c in cs])
            b, a = np.polyfit(x, y, 1)
            keep = np.abs(y - (a + b * x)) <= 3
            b, a = np.polyfit(x[keep], y[keep], 1)
            rows.append((sex, key.removeprefix("pr_"), len(cs), b, a))
    return rows


def table(groups):
    lines = ["| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 200 (s) | Repeat 200 PR (s) | Inside 80% range |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, cs in groups.items():
        if not cs:
            continue
        err = [c["pred"] - c["actual"] for c in cs]
        last = [abs(c["recent_200"] - c["actual"]) for c in cs if c["recent_200"]]
        pr = [abs(c["pr_200"] - c["actual"]) for c in cs if c["pr_200"]]
        hit = np.mean([c["low"] <= c["actual"] <= c["high"] for c in cs])
        fmt = lambda v: f"{np.mean(v):.2f}" if v else ""
        lines.append(f"| {name} | {len(cs)} | {len({c['athlete'] for c in cs})} | "
                     f"{np.mean(np.abs(err)):.2f} | {np.mean(err):+.2f} | {fmt(last)} | {fmt(pr)} | {hit:.0%} |")
    return lines


def groups(cases):
    has = [c for c in cases if c["pr_200"]]
    return {
        "All": cases,
        "Has earlier 200": has,
        "No earlier 200": [c for c in cases if not c["pr_200"]],
        "Boys/men, has 200": [c for c in has if c["sex"] == "M"],
        "Girls/women, has 200": [c for c in has if c["sex"] == "F"],
    }


def report(nrcd, team):
    lines = ["# 200m model v1", "",
             "Each race is predicted from marks run in the 365 days before it. Outdoor 200s only; "
             "hand-timed races are not scored.", "",
             "## NRCD college club (where conversions and weights were fitted)", "",
             *table(groups(nrcd)), ""]
    if team:
        lines += ["## High school teams: two teams, boys and girls, 2024-2026 (not used for conversions or weights)", "",
                  *table(groups(team)), "",
                  "The 80% ranges were measured on these high school races, so their coverage here "
                  "is in-sample.", ""]
    lines += ["## Conversions refitted on NRCD", "",
              "| Sex | From | Races | Multiplier | Offset |", "|---|---|---:|---:|---:|"]
    for sex, src, n, b, a in fit_conversions(nrcd):
        lines.append(f"| {sex} | {src} | {n} | {b:.3f} | {a:+.2f} |")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Backtest the 200m model.")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    parser.add_argument("--team-csv", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    nrcd = build_cases(history_from_db(connect(args.db)))
    team = build_cases(history_from_csv(args.team_csv)) if args.team_csv else []
    text = report(nrcd, team)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
