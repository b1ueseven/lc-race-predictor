"""Fit and test the first-race-of-the-season range and shift (racepred.models.season_opener).

A case is an athlete's first as-timed race of a season in an event they also
raced in the past year, the same races the Track Record page calls "first race
of the season". Each is predicted from earlier marks only.

Two tests, both on races the fit never saw:
* leave one team out (the 800/1600 high school correction is refitted without that team too)
* fit on the seasons before the last one, test on the last one

Usage:
    python -m racepred.validation.season_openers --db data/hs_athletic.db \
        [--out reports/season_openers_v1.md] [--weights-out racepred/models/season_opener_weights.json]
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models import hs_middle, season_opener
from racepred.validation import hs_seasons

EVENTS = hs_seasons.EVENTS
QUANTILES = (0.10, 0.90)
SHIFT_RIDGE = 0.3
HUBER = 0.03  # misses beyond 3% count less in the shift fit


@dataclass
class Opener:
    team: str
    sex: str
    event: str
    season: int
    actual: float
    pred: float  # the app's prediction before this correction
    low: float   # and its range
    high: float
    n_races: int
    athlete: str = ""

    @property
    def miss(self) -> float:
        return math.log(self.actual / self.pred)


def build(cases: list[hs_seasons.Case]) -> list[Opener]:
    """Openers with the app's prediction. Run hs_seasons.cross_validate(cases) first."""
    out = []
    for c in cases:
        if c.sb is not None or not c.n_year or c.app is None:
            continue
        shift = 0.0
        if c.event in hs_middle.EVENTS and c.opener is not None:
            shift = c.opener - c.app
            if abs(shift) > hs_middle.MAX_SHIFT * hs_seasons.opener_base(c):  # as hs_middle.adjust
                shift = 0.0
        out.append(Opener(c.team, c.sex, c.event, c.season, c.actual, c.app + shift, c.app_range[0] + shift,
                          c.app_range[1] + shift, c.n_year, c.athlete))
    return out


def fit_shift(rows: list[Opener]) -> list[float]:
    X = np.array([season_opener.features(r.sex, r.n_races) for r in rows])
    y = np.array([r.miss for r in rows])
    penalty = SHIFT_RIDGE * np.diag([0.0, 1.0, 1.0])
    w = np.zeros(X.shape[1])
    for _ in range(20):
        weight = 1 / np.maximum(1, np.abs(y - X @ w) / HUBER)
        Xw = X * weight[:, None]
        w = np.linalg.solve(Xw.T @ X + penalty, Xw.T @ y)
    return [round(float(v), 5) for v in w]


def fit(rows: list[Opener], shift_events=season_opener.SHIFT_EVENTS) -> dict:
    out = {}
    for event in EVENTS:
        got = [r for r in rows if r.event == event]
        if not got:
            continue
        w = {"shift": fit_shift(got) if event in shift_events else None, "typical": {}, "range": {}}
        for sex in ("M", "F"):
            mine = [r for r in got if r.sex == sex]
            if len(mine) < hs_seasons.MIN_FIT:
                continue
            typical = round(float(np.median([r.pred for r in mine])), 2)
            res = [(r.miss - (float(np.dot(season_opener.features(sex, r.n_races), w["shift"])) if w["shift"] else 0))
                   / season_opener.speed_scale(r.pred, typical) for r in mine]
            w["typical"][sex] = typical
            w["range"][sex] = [round(float(q), 5) for q in np.quantile(res, QUANTILES)]
        out[event] = w
    return out


def score(rows: list[Opener], weights: dict | None = None) -> list[tuple[Opener, float, float, float]]:
    """(race, prediction, low, high) with the correction, or as the app was when weights is None."""
    out = []
    for r in rows:
        got = season_opener.adjust(r.event, r.sex, r.pred, r.n_races, weights) if weights is not None else None
        out.append((r, got["prediction"], got["range_low"], got["range_high"]) if got
                   else (r, r.pred, r.low, r.high))
    return out


def leave_one_team_out(rows, shift_events=season_opener.SHIFT_EVENTS):
    out = []
    for team in sorted({r.team for r in rows}):
        w = fit([r for r in rows if r.team != team], shift_events)
        out += score([r for r in rows if r.team == team], w)
    return out


def summary(scored) -> dict:
    a = np.array([[r.actual, p, lo, hi] for r, p, lo, hi in scored])
    actual, p, lo, hi = a.T
    return {"n": len(a), "miss": float(np.mean(np.abs(actual - p) / actual) * 100),
            "lean": float(np.mean((actual - p) / actual) * 100),
            "hit": float(np.mean((actual >= lo) & (actual <= hi)) * 100),
            "width": float(np.mean((hi - lo) / p) * 100)}


def table(before, after) -> list[str]:
    out = ["| Event | Sex | Races | Avg miss, before | after | Lean, before | after | In range, before | after "
           "| Range width, before | after |", "|---|---|" + "---:|" * 9]
    groups = [(e, s) for e in EVENTS for s in ("M", "F")] + [("all", None)]
    for event, sex in groups:
        def pick(scored):
            return [x for x in scored if sex is None or (x[0].event == event and x[0].sex == sex)]
        if not pick(before):
            continue
        b, a = summary(pick(before)), summary(pick(after))
        out.append(f"| {event} | {({'M': 'boys', 'F': 'girls'}).get(sex, 'both')} | {b['n']} | {b['miss']:.2f}% | "
                   f"{a['miss']:.2f}% | {b['lean']:+.2f}% | {a['lean']:+.2f}% | {b['hit']:.0f}% | {a['hit']:.0f}% | "
                   f"{b['width']:.1f}% | {a['width']:.1f}% |")
    return out


def speed_check(before, after) -> list[str]:
    """Share in range for the fastest, middle and slowest third of each event and sex, by prediction."""
    third = {}
    for key in {(r.event, r.sex) for r, *_ in before}:
        group = sorted((r for r, *_ in before if (r.event, r.sex) == key), key=lambda r: r.pred)
        third.update({id(r): i * 3 // len(group) for i, r in enumerate(group)})
    out = ["| Predicted time | Races | In range, before | after |", "|---|---:|---:|---:|"]
    for t, name in enumerate(("fastest third", "middle third", "slowest third")):
        b, a = (summary([x for x in s if third[id(x[0])] == t]) for s in (before, after))
        out.append(f"| {name} | {b['n']} | {b['hit']:.0f}% | {a['hit']:.0f}% |")
    return out


def shift_check(rows) -> list[str]:
    last = max(r.season for r in rows)
    old, new = [r for r in rows if r.season < last], [r for r in rows if r.season == last]
    tests = [(score(rows), leave_one_team_out(rows, ()), leave_one_team_out(rows, EVENTS)),
             (score(new), score(new, fit(old, ())), score(new, fit(old, EVENTS)))]
    out = [f"| Event | Teams left out: no shift | with shift | {last} left out: no shift | with shift | Used |",
           "|---|---:|---:|---:|---:|---|"]
    for event in EVENTS:
        cells = [f"{summary([x for x in s if x[0].event == event])['miss']:.2f}%"
                 for _, none, shifted in tests for s in (none, shifted)]
        out.append(f"| {event} | {' | '.join(cells)} | {'yes' if event in season_opener.SHIFT_EVENTS else 'no'} |")
    return out


def report(rows: list[Opener]) -> str:
    last = max(r.season for r in rows)
    old, new = [r for r in rows if r.season < last], [r for r in rows if r.season == last]
    return "\n".join([
        "# First race of the season: range and shift",
        "",
        f"{len(rows)} first races of a season, {len({r.team for r in rows})} high school teams, "
        f"{min(r.season for r in rows)}-{last}. De-identified; same source and caveats as hs_seasons_v1.md.",
        "",
        "Miss, lean and width are shares of the time. Lean is result minus prediction: plus means athletes ran "
        "slower than predicted. The range is built to hold 80%.",
        "",
        "## Each team scored by a fit on the other teams",
        "",
        *table(score(rows), leave_one_team_out(rows)),
        "",
        *speed_check(score(rows), leave_one_team_out(rows)),
        "",
        f"## {last} scored by a fit on earlier seasons",
        "",
        *table(score(new), score(new, fit(old))),
        "",
        "The 800/1600 predictions here still use weights fitted with other teams' "
        f"{last} races, so for those events this checks the range only.",
        "",
        "## Where the shift helps",
        "",
        "Average miss with and without the shift. It is used only where it helps clearly in both tests.",
        "",
        *shift_check(rows),
        "",
    ])


def export_weights(rows: list[Opener], path: Path) -> None:
    note = (f"Fitted on {len(rows)} first races of a season from {len({r.team for r in rows})} high school teams' "
            "de-identified results; see reports/season_openers_v1.md.")
    path.write_text(json.dumps({**fit(rows), "_note": note}, indent=1) + "\n")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--weights-out", type=Path, help="write the app's weights here")
    args = ap.parse_args(argv)
    cases = hs_seasons.build_cases(*hs_seasons.load(connect(args.db)))
    hs_seasons.cross_validate(cases)
    rows = build(cases)
    text = report(rows)
    if args.out:
        args.out.write_text(text)
    if args.weights_out:
        export_weights(rows, args.weights_out)
    print(text)


if __name__ == "__main__":
    main()
