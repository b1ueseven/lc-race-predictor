"""How often does the teammate with the faster predicted time actually win? Sets the meet page's "too close to call".

Two entries are compared by the gap between their predicted times next to how much the two predictions usually
miss together: gap / sqrt(width1^2 + width2^2), where width is the whole likely range (racepred's 80% range).
This replays every race the way the coach app predicts it (earlier races only), pairs
teammates who raced the same event within DAYS days, and counts how often the predicted order held.

Season pages have no meet dates, so most pairs didn't run in the same race. Two athletes in one race share the
weather and the track, so real head to heads should hold a little more often than this, not less.

    python -m racepred.validation.close_calls --db data/hs_athletic.db --out reports/close_calls_v1.md
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from math import hypot
from pathlib import Path

from racepred.db import connect
from racepred.validation.hs_seasons import load
from server.coach_api.predictions import MODEL_VERSION, PREDICTED_EVENTS, predict_all

DAYS = 7
BINS = (0, .05, .1, .15, .2, .25, .3, .4, .5, .75, 1, 99)
CLOSE = 0.2  # the same number as TOO_CLOSE in web/lib/close.ts


def _athlete(job) -> list[tuple]:
    team, sex, marks = job
    out = []
    for t in marks:
        if t.venue == "xc" or t.event not in PREDICTED_EVENTS or t.hand_timed or t.converted:
            continue
        prior = [m for m in marks if m.date < t.date]
        got = {p["event"]: p for p in predict_all(prior, [], sex, t.date)["predictions"]} if prior else {}
        if p := got.get(t.event):
            out.append((team, sex, t.event, t.date, t.mark, p["prediction"], p["range_high"] - p["range_low"]))
    return out


def pairs(rows: list[tuple]) -> list[tuple[str, float, float]]:
    """(event, closeness, 1 if the predicted order held, 0 if not, half for a tie)."""
    groups = defaultdict(list)
    for who, rs in enumerate(rows):
        for team, sex, event, day, *rest in rs:
            groups[team, sex, event].append((who, day, *rest))
    out = []
    for (_, _, event), rs in groups.items():
        for (a, d1, t1, p1, w1), (b, d2, t2, p2, w2) in combinations(rs, 2):
            if a == b or abs((d1 - d2).days) > DAYS or p1 == p2:
                continue
            out.append((event, abs(p1 - p2) / hypot(w1, w2), .5 if t1 == t2 else float((p1 < p2) == (t1 < t2))))
    return out


def report(got) -> str:
    share = lambda g: f"{len(g):,} | {sum(x[2] for x in g) / len(g):.0%}" if g else "0 | "  # noqa: E731
    lines = ["# Too close to call", "",
             f"Written by `python -m racepred.validation.close_calls` with model version {MODEL_VERSION}: teammates who",
             f"raced the same event within {DAYS} days of each other. Closeness is the gap between their predicted",
             "times divided by the two likely ranges' widths combined (square root of the sum of squares).", "",
             "| Closeness | Pairs | Faster predicted athlete ran faster |", "|---|---:|---:|"]
    lines += [f"| {lo} to {hi if hi < 99 else 'more'} | {share([x for x in got if lo <= x[1] < hi])} |"
              for lo, hi in zip(BINS, BINS[1:])]
    lines += ["", f"The meet page says \"too close to call\" below {CLOSE}:", "",
              "| Event | Close pairs | Held | Other pairs | Held |", "|---|---:|---:|---:|---:|"]
    for e in (*PREDICTED_EVENTS, None):
        g = [x for x in got if e in (None, x[0])]
        lines.append(f"| {e or '**All**'} | {share([x for x in g if x[1] < CLOSE])} | {share([x for x in g if x[1] >= CLOSE])} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default="data/hs_athletic.db")
    ap.add_argument("--out", default="reports/close_calls_v1.md")
    a = ap.parse_args()
    hist, info = load(connect(a.db))
    jobs = [(*info[i], marks) for i, marks in hist.items() if info[i][1] in ("M", "F")]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(_athlete, jobs, chunksize=20))
    text = report(pairs(rows))
    Path(a.out).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
