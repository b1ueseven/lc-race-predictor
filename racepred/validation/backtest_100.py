"""Backtest the 100m model.

Scores racepred.models.model_100 on every outdoor 100 in the results
database (NRCD), and optionally on a team's own results from a CSV, using
only marks from the 365 days before each race. Also refits the
conversions and reports the noise floor (how much back-to-back 100s
differ) and the size of the wind effect where wind was recorded.

The team CSV has the same columns as for the 200m backtest:
athlete,sex,date,event,mark,hand (anonymous athlete IDs; keep the file out
of the repo). Hand-timed 100s are used as earlier marks with the +0.24 s
conversion but never scored as targets.

Usage:
    python -m racepred.validation.backtest_100 --db data/results.db \
        [--team-csv team.csv] --out reports/model_100_v1.md
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models.model_100 import HAND_TO_FAT, predict_100
from racepred.validation.backtest import load_history

# (date, event, mark, sex, venue, hand, wind)


def history_from_db(conn):
    hist = defaultdict(list)
    for aid, races in load_history(conn, events=("60m", "100m", "200m", "400m")).items():
        for r in races:
            hist[f"nrcd:{aid}"].append((dt.date.fromisoformat(r["event_date"]),
                                        r["event_code"].removesuffix("m"), r["mark"],
                                        r["sex"], r["venue_type"], False, r["wind_mps"]))
    return hist


def history_from_csv(path: Path):
    hist = defaultdict(list)
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            hist[r["athlete"]].append((dt.date.fromisoformat(r["date"]), r["event"], float(r["mark"]),
                                       r["sex"], "outdoor", r.get("hand") == "1", None))
    return hist


def build_cases(hist, lookback_days=365):
    cases = []
    for aid, races in hist.items():
        for day, event, actual, sex, venue, hand, wind in races:
            if event != "100" or venue != "outdoor" or hand or sex not in ("M", "F"):
                continue
            by = defaultdict(list)
            for r in races:
                if not (r[0] < day and (day - r[0]).days <= lookback_days):
                    continue
                if r[1] == "100" and r[4] != "outdoor":
                    continue  # the odd indoor 100 is not comparable
                mark = r[2] + HAND_TO_FAT if (r[1] == "100" and r[5]) else r[2]
                by[r[1]].append((r[0], mark))
            if not (by["100"] or by["200"] or by["60"]):
                continue
            ones = sorted(by["100"])
            case = {
                "athlete": aid, "sex": sex, "actual": actual, "wind": wind,
                "pr_100": min((m for _, m in ones), default=None),
                "recent_100": ones[-1][1] if ones else None,
                "pr_200": min((m for _, m in by["200"]), default=None),
                "pr_60": min((m for _, m in by["60"]), default=None),
                "pr_400": min((m for _, m in by["400"]), default=None),
            }
            res = predict_100(case["pr_100"], case["recent_100"], case["pr_200"], case["pr_60"],
                              case["pr_400"], sex=sex)
            case.update(pred=res["prediction"], low=res["range_low"], high=res["range_high"])
            cases.append(case)
    return cases


def fit_conversions(cases):
    rows = []
    for sex in ("M", "F"):
        for key in ("pr_200", "pr_60", "pr_400"):
            cs = [c for c in cases if c["sex"] == sex and c[key] and c["pr_100"] is None]
            if len(cs) < 10:
                continue
            x = np.array([c[key] for c in cs])
            y = np.array([c["actual"] for c in cs])
            b, a = np.polyfit(x, y, 1)
            keep = np.abs(y - (a + b * x)) <= 1.5
            b, a = np.polyfit(x[keep], y[keep], 1)
            rows.append((sex, key.removeprefix("pr_"), len(cs), b, a))
    return rows


def noise_floor(hist, max_gap_days=14):
    """Average gap between back-to-back electronic outdoor 100s, divided by sqrt(2)."""
    gaps = []
    for races in hist.values():
        ones = sorted((r[0], r[2]) for r in races
                      if r[1] == "100" and r[4] == "outdoor" and not r[5])
        for (d1, m1), (d2, m2) in zip(ones, ones[1:]):
            if 0 < (d2 - d1).days <= max_gap_days:
                gaps.append(abs(m2 - m1))
    return (len(gaps), float(np.mean(gaps)) / np.sqrt(2)) if gaps else (0, None)


def wind_effect(cases):
    """Slope of (actual - prediction) on recorded wind, s per m/s."""
    cs = [c for c in cases if c["wind"] is not None and c["pr_100"]]
    if len(cs) < 20:
        return len(cs), None
    b, _ = np.polyfit([c["wind"] for c in cs], [c["actual"] - c["pred"] for c in cs], 1)
    return len(cs), float(b)


def range_percentiles(cases):
    err = np.array([c["actual"] - c["pred"] for c in cases])
    return np.percentile(err, 10), np.percentile(err, 90)


def table(groups):
    lines = ["| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last 100 (s) | Repeat 100 PR (s) | Inside 80% range | Measured 10th / 90th pct (s) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, cs in groups.items():
        if not cs:
            continue
        err = [c["pred"] - c["actual"] for c in cs]
        last = [abs(c["recent_100"] - c["actual"]) for c in cs if c["recent_100"]]
        pr = [abs(c["pr_100"] - c["actual"]) for c in cs if c["pr_100"]]
        hit = np.mean([c["low"] <= c["actual"] <= c["high"] for c in cs])
        lo, hi = range_percentiles(cs)
        fmt = lambda v: f"{np.mean(v):.2f}" if v else ""
        lines.append(f"| {name} | {len(cs)} | {len({c['athlete'] for c in cs})} | "
                     f"{np.mean(np.abs(err)):.3f} | {np.mean(err):+.3f} | {fmt(last)} | {fmt(pr)} | "
                     f"{hit:.0%} | {lo:+.2f} / {hi:+.2f} |")
    return lines


def groups(cases):
    has = [c for c in cases if c["pr_100"]]
    no = [c for c in cases if not c["pr_100"]]
    return {
        "All": cases,
        "Boys/men, has 100": [c for c in has if c["sex"] == "M"],
        "Girls/women, has 100": [c for c in has if c["sex"] == "F"],
        "Boys/men, no earlier 100": [c for c in no if c["sex"] == "M"],
        "Girls/women, no earlier 100": [c for c in no if c["sex"] == "F"],
    }


def report(nrcd_hist, team_hist):
    nrcd = build_cases(nrcd_hist)
    lines = ["# 100m model v1", "",
             "Each race is predicted from marks run in the 365 days before it. Outdoor 100s only; "
             "hand-timed races are not scored. Avg error is in seconds.", "",
             "## NRCD college club (where conversions and weights were fitted)", "",
             *table(groups(nrcd)), ""]
    n, floor = noise_floor(nrcd_hist)
    if floor:
        lines.append(f"Noise floor (back-to-back 100s within 14 days, {n} pairs): about {floor:.2f} s.")
    n, slope = wind_effect(nrcd)
    if slope is not None:
        lines.append(f"Wind: {n} races have a reading. Each 1 m/s of tailwind made the race "
                     f"{-slope:.3f} s faster than predicted (too few readings to fit; the model "
                     "uses a published estimate instead).")
    lines.append("")
    if team_hist:
        team = build_cases(team_hist)
        lines += ["## High school teams: two teams, boys and girls, 2024-2026 (not used for conversions)", "",
                  *table(groups(team)), ""]
        n, floor = noise_floor(team_hist)
        if floor:
            lines.append(f"Noise floor ({n} pairs): about {floor:.2f} s. No wind readings in this data.")
        lines += ["", "The ranges with an earlier 100 were measured on these races, so their coverage "
                  "here is in-sample.", ""]
    lines += ["## Conversions refitted on NRCD", "",
              "| Sex | From | Races | Multiplier | Offset |", "|---|---|---:|---:|---:|"]
    for sex, src, n, b, a in fit_conversions(nrcd):
        lines.append(f"| {sex} | {src} | {n} | {b:.3f} | {a:+.2f} |")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Backtest the 100m model.")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    parser.add_argument("--team-csv", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    team = history_from_csv(args.team_csv) if args.team_csv else None
    text = report(history_from_db(connect(args.db)), team)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
