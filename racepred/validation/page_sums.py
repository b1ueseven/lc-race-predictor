"""Write what the season pages teach as sums the server can learn from (racepred.learning).

Run it after the season pages or the shipped weights change:

    python -m racepred.validation.page_sums --db data/hs_athletic.db

Only totals over each school's races, the spread of first-race misses, and short hashes of results are
written: no athletes, no school names, no races.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from racepred import learning as L
from racepred.db import connect
from racepred.validation import hs_next_season, hs_seasons


def build(hist, info) -> dict:
    cases = hs_seasons.build_cases(hist, info)
    hs_seasons.cross_validate(cases)
    out = {"last_season": max(c.season for c in cases), "pieces": {}, "openers": {}, "codes": []}
    for piece, found in L.pieces(cases, hs_next_season.build_cases(hist, info)).items():
        if len(found) < (hs_seasons.MIN_FIT if piece[0] == "hs_middle" else 50):
            continue  # as the fits themselves
        X, y = L._xy([r for _, _, r in found])
        ridge, everything = L.ridge_of(piece), L.Sums.of(X, y)
        resid = np.abs(X @ L.solve(everything, ridge) - y)
        cut = float(np.quantile(resid, 0.98))
        by_school = defaultdict(list)
        for i, (team, _, _) in enumerate(found):
            if resid[i] <= cut:
                by_school[team].append(i)
        out["pieces"]["/".join(piece)] = {
            "cut": cut, "schools": [L.Sums.of(X[i], y[i]).pack() for _, i in sorted(by_school.items())]}
    for (event, sex), found in L.opener_misses(cases).items():
        at = (np.arange(L.QUANTILE_POINTS) + 0.5) / L.QUANTILE_POINTS
        points = np.quantile([m for _, _, m in found], at)
        out["openers"][f"{event}/{sex}"] = {"n": len(found), "points": [round(float(p), 5) for p in points]}
    out["codes"] = [L.pack_codes(c) for _, c in sorted(L.team_codes(hist, info).items())]
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=L.SUMS_FILE)
    args = ap.parse_args(argv)
    args.out.write_text(json.dumps(build(*hs_seasons.load(connect(args.db)))) + "\n")
    print(f"{args.out}: {args.out.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
