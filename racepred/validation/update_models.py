"""Refit the high school models with the coach app's teams included, and keep only what holds up.

Fits everything that learns from high school races: the 800/1600 correction (hs_middle), the Next Season
800/1600 formulas (hs_next_season) and the first-race-of-the-season range (season_opener, 100-1600).
Each is fitted twice, on the season pages alone and with the app's teams added, and both are scored on the
same races from the season pages, always with the runner's own school left out of the fit. New weights are
written only for models that are no worse with the app's teams (within TOLERANCE).

The general 100/200/400 formulas and the 400/800/1600 college fits are not refitted here, and workouts are
not used yet.

Usage:
    python -m racepred.validation.update_models --db data/hs_athletic.db --export model-data.zip [--write]

After --write: raise MODEL_VERSION in server/coach_api/predictions.py, run the tests, and redo the public
numbers (docs/COACH_APP.md).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from racepred import models
from racepred.db import connect
from racepred.ingest import app_export
from racepred.models import hs_middle
from racepred.validation import hs_next_season, hs_seasons, season_openers

TOLERANCE = 0.005  # a refit may be this share worse before it is refused: smaller differences are noise
MODELS = Path(models.__file__).parent
LABELS = {"hs_middle": "800/1600 correction", "season_opener": "First race of the season",
          "hs_next_season": "Next Season 800/1600"}


def _fit_all(hist, info):
    cases = hs_seasons.build_cases(hist, info)
    hs_seasons.cross_validate(cases)
    return cases, season_openers.build(cases), hs_next_season.build_cases(hist, info)


def _misses(cases, openers, spring) -> dict[str, dict[tuple, float]]:
    """model -> race -> miss as a share of the time, every race predicted by a fit without that school."""
    out = defaultdict(dict)
    for c in cases:
        pred = c.hs if c.sb is not None and c.app is not None else c.opener
        if c.event in hs_middle.EVENTS and pred is not None:
            out["hs_middle"][(c.athlete, c.event, c.season, c.actual, c.n_prior)] = abs(pred - c.actual) / c.actual
    for r, pred, _, _ in season_openers.leave_one_team_out(openers):
        out["season_opener"][(r.athlete, r.event, r.season, r.actual)] = abs(pred - r.actual) / r.actual
    for case in hs_next_season.FEATURES:
        for event in hs_next_season.DIST:
            for sex in ("M", "F"):
                for c, miss in hs_next_season.held_out_cases(hs_next_season._subset(spring, event, sex, case), case):
                    out["hs_next_season"][(c.athlete, c.event, c.season, case)] = abs(miss) / c.sb
    return out


def compare(before, after) -> dict[str, tuple[int, float, float, bool]]:
    """model -> (races scored both ways, average miss % before, after, keep the refit?)"""
    old, new, out = _misses(*before), _misses(*after), {}
    for name in LABELS:
        both = sorted(old[name].keys() & new[name].keys())
        if not both:
            out[name] = (0, float("nan"), float("nan"), False)
            continue
        a, b = (100 * float(np.mean([m[name][k] for k in both])) for m in (old, new))
        out[name] = (len(both), a, b, b <= a * (1 + TOLERANCE))
    return out


def write(name: str, fitted, folder: Path = MODELS) -> None:
    cases, openers, spring = fitted
    path = folder / f"{name}_weights.json"
    if name == "hs_middle":
        hs_seasons.export_weights(cases, path)
    elif name == "season_opener":
        season_openers.export_weights(openers, path)
    else:
        hs_next_season.export_weights(hs_next_season.run(spring)[1], spring, path)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--export", type=Path, required=True, help="the app's export: a folder or the downloaded zip")
    ap.add_argument("--write", action="store_true", help="save the weights of every model that held up")
    ap.add_argument("--weights-dir", type=Path, default=MODELS)
    args = ap.parse_args(argv)
    pages = hs_seasons.load(connect(args.db))
    *merged, teams = app_export.merge(*pages, args.export)
    print(f"{len(teams)} app teams:")
    for t in teams:
        print(f"  {t.team}: {t.athletes} athletes ({t.matched} already in the data"
              f"{', a school already in the data' if t.same_school else ''}), {t.races} races, "
              f"{t.added:+d} after dropping duplicates")
    before, after = _fit_all(*pages), _fit_all(*merged)
    print("\nAverage miss on the same races, own school left out of the fit:")
    for name, (n, a, b, keep) in compare(before, after).items():
        print(f"  {LABELS[name]}: {n} races, {a:.3f}% before, {b:.3f}% with app teams -> "
              f"{'keep' if keep else 'not better, left as it was'}")
        if keep and args.write:
            write(name, after, args.weights_dir)
            print("    saved")


if __name__ == "__main__":
    main()
