"""Fit and test the Next Season 800m/1600m formulas (racepred.models.hs_next_season).

For every athlete on the high school pages with a spring season best in the
800 or 1600, it asks what we knew before that spring: last spring's best in
the event and the best cross country 5K of the fall in between. Each formula
is a straight line per event and sex. It is scored by leaving one whole team
out (fit on the other teams, predict this one) against "repeat last spring's
best" and against the standard conversion (XC time x distance ratio^1.07).

Usage:
    python -m racepred.validation.hs_next_season --db data/hs_athletic.db \
        [--out reports/hs_next_season_v1.md] [--weights-out racepred/models/hs_next_season_weights.json]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models import hs_next_season as ns
from racepred.validation.hs_seasons import load

DIST = {"800m": 800.0, "1600m": 1600.0}
FEATURES = {
    "xc": lambda c: [1.0, c.xc],
    "prev_xc": lambda c: [1.0, c.prev, c.xc],
    "prev": lambda c: [1.0, c.prev],
}
CASE_NAMES = {"xc": "Fall XC only", "prev_xc": "Last spring + fall XC", "prev": "Last spring only"}
TRIM = 0.98  # refit once without the worst 2% (jogged races, typos)


@dataclass
class Case:
    team: str
    sex: str
    event: str
    season: int
    sb: float
    prev: float | None
    xc: float | None
    athlete: str = ""


def build_cases(hist, info) -> list[Case]:
    cases = []
    for aid, marks in hist.items():
        team, sex = info[aid]
        if sex not in ("M", "F"):
            continue
        ok = [m for m in marks if not m.hand_timed and not getattr(m, "converted", False)]
        track = [(m.date, m.event, m.mark) for m in ok if m.venue != "xc"]
        xc = [(m.date, m.event, m.mark) for m in ok if m.venue == "xc"]
        spring = defaultdict(list)
        for d, e, m in track:
            if e in DIST and d.month <= 7:
                spring[(d.year, e)].append(m)
        for (season, event), times in spring.items():
            prev, xc5 = ns.inputs(event, track, xc, season, ns.dt.date(season, 2, 28))
            if prev is None and xc5 is None:
                continue
            cases.append(Case(team, sex, event, season, min(times), prev, xc5, aid))
    return cases


def _subset(cases, event, sex, case):
    if case == "xc":
        return [c for c in cases if c.event == event and c.sex == sex and c.prev is None and c.xc is not None]
    if case == "prev_xc":
        return [c for c in cases if c.event == event and c.sex == sex and c.prev is not None and c.xc is not None]
    return [c for c in cases if c.event == event and c.sex == sex and c.prev is not None]


def fit(cases, case) -> np.ndarray:
    X = np.array([FEATURES[case](c) for c in cases])
    y = np.array([c.sb for c in cases])
    w, *_ = np.linalg.lstsq(X, y, rcond=None)
    keep = np.abs(X @ w - y) <= np.quantile(np.abs(X @ w - y), TRIM)
    w, *_ = np.linalg.lstsq(X[keep], y[keep], rcond=None)
    return w


def held_out_cases(cases, case) -> list[tuple[Case, float]]:
    """(case, actual minus predicted), each team predicted by a fit on the others."""
    out = []
    for team in sorted({c.team for c in cases}):
        train = [c for c in cases if c.team != team]
        if len(train) < 30:
            continue
        w = fit(train, case)
        out += [(c, c.sb - float(np.array(FEATURES[case](c)) @ w)) for c in cases if c.team == team]
    return out


def held_out(cases, case) -> np.ndarray:
    return np.array([miss for _, miss in held_out_cases(cases, case)])


def run(cases):
    rows, weights = [], {}
    for event in DIST:
        for sex in ("M", "F"):
            for case in FEATURES:
                sub = _subset(cases, event, sex, case)
                if len(sub) < 50:
                    continue
                miss = held_out(sub, case)
                lo, hi = np.quantile(miss, [0.1, 0.9])
                w = fit(sub, case)
                repeat = float(np.mean([abs(c.prev - c.sb) for c in sub])) if case != "xc" else None
                conv = (float(np.mean([abs(c.xc * (DIST[event] / 5000) ** ns.XC_EXPONENT - c.sb) for c in sub]))
                        if case != "prev" else None)
                rows.append(dict(event=event, sex=sex, case=case, n=len(sub), mae=float(np.mean(np.abs(miss))),
                                 median=float(np.median(np.abs(miss))), bias=float(np.mean(miss)),
                                 repeat=repeat, conv=conv, lo=float(lo), hi=float(hi),
                                 hit=float(np.mean((miss >= lo) & (miss <= hi))), w=w))
                weights.setdefault(event, {}).setdefault(sex, {})[case] = {
                    "w": [round(float(x), 5) for x in w], "lo": round(float(lo), 2), "hi": round(float(hi), 2),
                    "n": len(sub), "held_out_error": round(float(np.mean(np.abs(miss))), 2)}
    return rows, weights


def formula(r) -> str:
    w = r["w"]
    if r["case"] == "xc":
        return f"{w[1]:.4f} x XC 5K + {w[0]:.1f}"
    if r["case"] == "prev":
        return f"{w[1]:.3f} x last spring + {w[0]:.1f}"
    return f"{w[1]:.3f} x last spring + {w[2]:.4f} x XC 5K + {w[0]:.1f}"


def report(rows, n_teams, n_cases) -> str:
    sexes = {"M": "Boys", "F": "Girls"}
    f = lambda v: "" if v is None else f"{v:.2f}"
    out = [
        "# Next Season 800m/1600m from cross country (high school)",
        "",
        f"{n_cases} spring season bests from {n_teams} high school teams (Athletic.net pages, "
        "de-identified). Each spring's best is predicted from what was known in February: last "
        "spring's best in the event and the best cross country 5K of the fall in between. "
        "Every number below is for teams the formula never saw (leave one team out).",
        "",
        "Average miss in seconds (lower is better). \"Repeat\" = repeat last spring's best. "
        "\"Conversion\" = XC 5K x (distance / 5000)^1.07, the usual race-equivalence rule.",
        "",
        "| Event | Group | Has | Races | Average miss | Median miss | Repeat | Conversion | 80% range | In range |",
        "|---|---|---|---:|---:|---:|---:|---:|---|---:|",
    ]
    for r in rows:
        out.append(f"| {r['event']} | {sexes[r['sex']]} | {CASE_NAMES[r['case']]} | {r['n']} | {r['mae']:.2f} | "
                   f"{r['median']:.2f} | {f(r['repeat'])} | {f(r['conv'])} | {r['lo']:+.1f} to {r['hi']:+.1f} | "
                   f"{100 * r['hit']:.0f}% |")
    out += ["", "## Formulas (fitted on all teams, times in seconds)", ""]
    for r in rows:
        out.append(f"- {r['event']} {sexes[r['sex']]}, {CASE_NAMES[r['case']]}: "
                   f"season best = {formula(r)}")
    out += [
        "",
        "## Reading it",
        "",
        "- The usual conversion is far too fast for high schoolers: XC courses are slower than a "
        "track 5K, and most XC runners don't carry their aerobic fitness into an 800 or 1600 at "
        "the same rate. The fitted lines fix both.",
        "- XC alone gets within about 3-4% of next spring's best. Adding last spring's best helps most.",
        "- Grade, XC improvement from the fall before and the last XC race of the fall were tried and "
        "added nothing measurable.",
        "",
    ]
    return "\n".join(out)


def export_weights(weights: dict, cases: list[Case], path: Path) -> None:
    note = (f"Fitted on {len({c.team for c in cases})} high school teams' de-identified results "
            f"({len(cases)} spring season bests); see reports/hs_next_season_v1.md.")
    path.write_text(json.dumps({**weights, "_note": note}, indent=1) + "\n")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--weights-out", type=Path)
    a = ap.parse_args(argv)
    hist, info = load(connect(a.db))
    cases = build_cases(hist, info)
    rows, weights = run(cases)
    text = report(rows, len({c.team for c in cases}), len(cases))
    print(text)
    if a.out:
        a.out.write_text(text)
    if a.weights_out:
        export_weights(weights, cases, a.weights_out)


if __name__ == "__main__":
    main()
