"""Fit and test the likely range by speed and races run (racepred.models.likely_range).

Predictions come from racepred.validation.by_group: each team's from weights that never saw it, with the ranges the
event models had before. Only the ranges are fitted here, for races in an event already run this season and
for events not raced in the past year.

Two tests, both on races the range fit never saw:
* leave one team out
* fit on the seasons before the last one, test on the last one

A piece (event and case) is used only if it scores better on both. The score is the usual one for the 10th and 90th
percentile (pinball loss), which rewards ranges that are both narrow and right as often as they say.

Usage:
    python -m racepred.validation.likely_range --hs data/hs_athletic.db \
        [--out reports/likely_range_v1.md] [--weights-out racepred/models/likely_range_weights.json]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models import likely_range as model

EVENTS = ("100m", "200m", "400m", "800m", "1600m")
CASES = {"in_season": "Already raced it this season", "new": "Not raced in the past year"}
QUANTILES = (0.10, 0.90)
POWERS = np.arange(0, 5.01, 0.25)
ONE = np.arange(0.8, 2.01, 0.1)
MIN_FIT = 60


def pinball(error: np.ndarray, end: np.ndarray, q: float) -> np.ndarray:
    return np.maximum(q * (error - end), (q - 1) * (error - end))


def fit_end(error, ratio, single, q: float) -> list[float]:
    """[size, power faster than typical, power slower, one]: a grid search over one of the last three at a time,
    three rounds, with the size taken as the quantile of the scaled errors."""
    def solve(params):
        fast, slow, one = params
        scale = ratio ** np.where(ratio < 1, fast, slow) * np.where(single, one, 1.0)
        # Weighted by scale, so this is the quantile that minimizes the loss on the unscaled errors.
        scaled = error / scale
        order = np.argsort(scaled)
        share = np.cumsum(scale[order]) / scale.sum()
        size = scaled[order][np.searchsorted(share, q)]
        return pinball(error, size * scale, q).mean(), float(size)

    grids = (POWERS, POWERS, ONE if single.any() and not single.all() else (1.0,))
    best = [1.0, 1.0, 1.0]
    for _ in range(3):
        for i, grid in enumerate(grids):
            best[i] = min((float(v) for v in grid), key=lambda v: solve([*best[:i], v, *best[i + 1:]])[0])  # noqa: B023
    return [round(solve(best)[1], 5), *(round(v, 2) for v in best)]


def fit(races) -> dict:
    out: dict = {}
    by = defaultdict(list)
    for r in races:
        if r.case in CASES:
            by[r.event, r.case, r.sex].append(r)
    for (event, case, sex), mine in sorted(by.items()):
        if len(mine) < MIN_FIT:
            continue
        pred = np.array([r.predicted for r in mine])
        typical = round(float(np.median(pred)), 2)
        ratio = np.clip(pred / typical, *model.SPEED_LIMITS)
        error = np.log(np.array([r.actual for r in mine]) / pred)
        single = np.array([r.n_case == 1 for r in mine])
        low, high = (fit_end(error, ratio, single, q) for q in QUANTILES)
        out.setdefault(event, {}).setdefault(case, {})[sex] = {"typical": typical, "low": low, "high": high}
    return out


def apply(races, weights: dict) -> list:
    out = []
    for r in races:
        ends = model.adjust(r.event, r.sex, r.predicted, r.case, r.n_case, weights) if r.case in CASES else None
        out.append(replace(r, low=round(ends[0], 2), high=round(ends[1], 2)) if ends else r)
    return out


def leave_one_team_out(races) -> list:
    shipped = model.load_weights()
    out = []
    for team in sorted({r.team for r in races}):
        w = used(fit([r for r in races if r.team != team]), shipped)
        out += apply([r for r in races if r.team == team], w)
    return out


def used(weights: dict, shipped: dict) -> dict:
    """Only the pieces the app uses. Before there is a weights file, all of them."""
    if not shipped:
        return weights
    return {e: {c: w for c, w in cases.items() if c in shipped.get(e, {})} for e, cases in weights.items()}


# ---- report ------------------------------------------------------------------------

def loss(races) -> float:
    e, lo, hi = np.array([[np.log(r.actual / r.predicted), np.log(r.low / r.predicted), np.log(r.high / r.predicted)]
                          for r in races]).T
    return float((pinball(e, lo, QUANTILES[0]) + pinball(e, hi, QUANTILES[1])).mean() * 100)


def score(races) -> tuple[float, float]:
    """(share in range, average width as a share of the prediction), in percent."""
    return (float(np.mean([r.low <= r.actual <= r.high for r in races]) * 100),
            float(np.mean([(r.high - r.low) / r.predicted for r in races]) * 100))


def tests(races) -> dict[str, tuple[list, list]]:
    """Name -> (races before, races after)."""
    last = max(r.season for r in races)
    old, new = [r for r in races if r.season < last], [r for r in races if r.season == last]
    loto = []
    for team in sorted({r.team for r in races}):
        loto += apply([r for r in races if r.team == team], fit([r for r in races if r.team != team]))
    return {"Teams left out": (races, loto), f"{last} left out": (new, apply(new, fit(old)))}


def keep(done) -> list[tuple[str, str]]:
    return [(e, c) for e in EVENTS for c in CASES
            if all(loss([r for r in after if (r.event, r.case) == (e, c)])
                   < loss([r for r in before if (r.event, r.case) == (e, c)]) for before, after in done.values())]


def table(done, groups) -> list[str]:
    names = list(done)
    out = ["| Races | Number | " + " | ".join(f"{n}: in range before | after | width before | after" for n in names) + " |",
           "|---|---:|" + "---:|" * (4 * len(names))]
    for label, pick in groups:
        cells, count = [], None
        for before, after in done.values():
            b, a = [r for r in before if pick(r)], [r for r in after if pick(r)]
            count = count or len(b)
            if not b:
                cells += ["-"] * 4
                continue
            (hb, wb), (ha, wa) = score(b), score(a)
            cells += [f"{hb:.0f}%", f"{ha:.0f}%", f"{wb:.1f}%", f"{wa:.1f}%"]
        out.append(f"| {label} | {count or 0:,} | " + " | ".join(cells) + " |")
    return out


def report(races, done, kept) -> str:
    from racepred.validation.by_group import SEXES, SPEEDS
    final = {n: (b, [a if (a.event, a.case) in kept else r for r, a in zip(sorted(b, key=_key), sorted(x, key=_key))])
             for n, (b, x) in done.items()}
    mine = lambda r: r.case in CASES  # noqa: E731
    pieces = ["| Event | Case | Number | " + " | ".join(f"{n}: loss before | after" for n in done) + " | Used |",
              "|---|---|---:|" + "---:|" * (2 * len(done)) + "---|"]
    for e in EVENTS:
        for c, name in CASES.items():
            pick = lambda rows: [r for r in rows if (r.event, r.case) == (e, c)]  # noqa: B023,E731
            cells = [f"{loss(pick(x)):.3f}" for pair in done.values() for x in pair]
            pieces.append(f"| {e} | {name} | {len(pick(races)):,} | {' | '.join(cells)} | {'yes' if (e, c) in kept else 'no'} |")
    return "\n".join([
        "# Likely range by speed and races run", "",
        "Written by `python -m racepred.validation.likely_range`; how it works is explained at the top of that file. "
        "Ten high school teams, 2023-2026, de-identified. The range is built to hold 80%. Width is a share of the "
        "predicted time. Predictions themselves don't change.", "",
        "## Which pieces are used", "", "Lower loss is better. Used only when better in both tests.", "", *pieces, "",
        "## Everyone these ranges cover", "",
        *table(final, [("All", mine), *((n, lambda r, c=c: r.case == c) for c, n in CASES.items())]), "",
        "## Speed", "", *table(final, [(s, lambda r, s=s: mine(r) and r.speed == s) for s in SPEEDS]), "",
        "## Races in the event in the past year", "",
        *table(final, [(n, lambda r, a=a, b=b: mine(r) and a <= r.n_case <= b)
                       for n, a, b in (("None", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3 to 5", 3, 5), ("6 or more", 6, 999))]), "",
        "## Event, boys and girls, and speed", "",
        *table(final, [(f"{e}, {SEXES[s].lower()}, {sp.lower()}",
                        lambda r, e=e, s=s, sp=sp: mine(r) and (r.event, r.sex, r.speed) == (e, s, sp))
                       for e in EVENTS for s in SEXES for sp in SPEEDS]), "",
    ])


def _key(r) -> tuple:
    return r.athlete, r.event, r.season, r.actual, r.predicted, r.n_case, r.n_year


def export_weights(races, kept, path: Path) -> None:
    fitted = fit(races)
    out = {e: {c: fitted[e][c] for c in CASES if (e, c) in kept} for e in EVENTS}
    note = (f"Fitted on {sum((r.event, r.case) in kept for r in races)} races from {len({r.team for r in races})} high "
            "school teams' de-identified results; see reports/likely_range_v1.md.")
    path.write_text(json.dumps({**{e: w for e, w in out.items() if w}, "_note": note}, indent=1) + "\n")


def main(argv=None) -> None:
    from racepred.validation import by_group
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hs", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--weights-out", type=Path, help="write the app's weights here")
    args = ap.parse_args(argv)
    races, _ = by_group.run(connect(args.hs), ranges=False)
    done = tests(races)
    kept = keep(done)
    text = report(races, done, kept)
    if args.out:
        args.out.write_text(text)
    if args.weights_out:
        export_weights(races, kept, args.weights_out)
    print(text)


if __name__ == "__main__":
    main()
